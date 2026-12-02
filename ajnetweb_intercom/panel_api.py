"""
Wall-panel route of the Door Station add-on (INTEGRATION.md C13): /api/panel/* on port 8091.

Everything else on 8091 answers only the ingress proxy and the HA machine. /api/panel/* answers the LAN, but only
with "Authorization: Bearer <the panel's own Home Assistant token>":
- the token is checked by Home Assistant itself (websocket auth + auth/current_user); the add-on never stores it,
  only a hash for a short cache;
- what the user may do comes from Room Access (sensor.ajnetweb_room_access users.<id>.features, C2):
  door_station (default on), intercom (default on), open_doors (default all doors); admins may do everything;
- too many wrong tokens from one address -> 429 for a while;
- panels get station names and "can talk", never addresses, passwords, RTSP links or card numbers.
"""
import hashlib
import re
import time

API_VERSION = 1
TOKEN_TTL = 120            # seconds a checked token is trusted before HA is asked again
FAIL_TTL = 30
MAX_FAILS = 10             # wrong tokens per address per window
FAIL_WINDOW = 300
MAX_BODY = 64 * 1024       # SDP offers are a few kB
NAME_RE = re.compile(r"[^\w .,'()&-]+", re.UNICODE)


def bearer(header: str):
    if not header or not header.startswith("Bearer "):
        return None
    tok = header[7:].strip()
    return tok if 20 <= len(tok) <= 4096 and " " not in tok else None


class PanelAuth:
    """Token -> HA user, with a short cache and a per-address limit on wrong tokens.

    verify(token) -> {"id", "name", "is_admin"} or None; called without any lock held.
    """

    def __init__(self, verify, clock=time.monotonic):
        self.verify = verify
        self.clock = clock
        self._ok = {}       # sha256(token) -> (user, until)
        self._bad = {}      # sha256(token) -> until
        self._fails = {}    # address -> [times]

    def _blocked(self, ip: str, now: float) -> bool:
        times = [t for t in self._fails.get(ip, []) if now - t < FAIL_WINDOW]
        self._fails[ip] = times
        return len(times) >= MAX_FAILS

    def check(self, header: str, ip: str):
        """(user or None, http status): 200 ok, 401 no/wrong token, 429 too many wrong tokens."""
        now = self.clock()
        if self._blocked(ip, now):
            return None, 429
        tok = bearer(header)
        if not tok:
            return None, 401
        key = hashlib.sha256(tok.encode()).hexdigest()
        hit = self._ok.get(key)
        if hit and hit[1] > now:
            return hit[0], 200
        if self._bad.get(key, 0) > now:
            self._fails.setdefault(ip, []).append(now)
            return None, 401
        user = self.verify(tok)
        if not user or not user.get("id"):
            self._bad[key] = now + FAIL_TTL
            self._fails.setdefault(ip, []).append(now)
            return None, 401
        user = {"id": str(user["id"]), "name": str(user.get("name") or "Panel")[:60],
                "is_admin": bool(user.get("is_admin"))}
        self._ok[key] = (user, now + TOKEN_TTL)
        if len(self._ok) > 500:                                 # keep the cache small
            self._ok = {k: v for k, v in self._ok.items() if v[1] > now}
        return user, 200


def permissions(user: dict, room_access_users: dict, doors) -> dict:
    """What this panel user may do: {door_station, intercom, open_doors: [door numbers]}."""
    doors = [int(d) for d in doors]
    if user.get("is_admin"):
        return {"door_station": True, "intercom": True, "open_doors": doors}
    entry = (room_access_users or {}).get(user["id"])
    if entry is None:                                           # C2 readers also match the display name
        name = (user.get("name") or "").strip().lower()
        entry = next((v for k, v in (room_access_users or {}).items() if str(k).strip().lower() == name), None)
    f = (entry or {}).get("features") or {}
    door_station = f.get("door_station") is not False
    allowed = f.get("open_doors")
    open_doors = [d for d in doors if d in allowed] if isinstance(allowed, list) else doors
    return {"door_station": door_station, "intercom": f.get("intercom") is not False,
            "open_doors": open_doors if door_station else []}


def display_id(user: dict) -> str:
    return "panel_" + re.sub(r"[^a-zA-Z0-9]", "", user["id"])[:40]


def clean_name(raw, fallback: str) -> str:
    name = NAME_RE.sub("", str(raw or "")).strip()[:60]
    return name or fallback


def public_display(d: dict) -> dict:
    """A display as panels see it (no IP address)."""
    return {"id": d.get("id"), "name": d.get("name"), "room": d.get("room") or d.get("name"),
            "device_type": d.get("device_type"), "status": d.get("status"),
            "can_call": d.get("device_type") != "hardware_panel"}


def event_for_panel(ev: dict, me: str, perms: dict, calls: dict):
    """The version of a broadcast event this panel may receive, or None.

    calls: active room calls {call_id: {from_id, to_id, ...}} (to check who is part of a call).
    """
    kind = ev.get("event")
    door, talk = perms.get("door_station"), perms.get("intercom")
    if kind == "ring" and door:
        return {"event": "ring", "station": ev.get("station"), "station_id": ev.get("station_id"),
                "snapshot": ev.get("snapshot")}
    if kind == "door_call" and door:
        return {k: ev.get(k) for k in ("event", "state", "station", "station_id", "since", "by")}
    if kind == "door_unlocked" and door:
        return {"event": "door_unlocked", "door": ev.get("door"), "name": ev.get("name")}
    if not talk:
        return None
    if kind == "intercom_incoming_call" and ev.get("to_id") == me:
        return {k: ev.get(k) for k in ("event", "call_id", "from_id", "from_name", "to_id", "to_name",
                                       "call_type", "sdp_offer")}
    if kind in ("intercom_call_answered", "intercom_ice_candidate") and ev.get("to_id") == me:
        keep = ("event", "call_id", "from_id", "to_id",
                "sdp_answer" if kind == "intercom_call_answered" else "candidate")
        return {k: ev.get(k) for k in keep}
    if kind == "intercom_call_ended":
        call = calls.get(ev.get("call_id")) or ev
        if me in (call.get("from_id"), call.get("to_id")):
            return {"event": kind, "call_id": ev.get("call_id"), "reason": ev.get("reason")}
        return None
    if kind == "intercom_broadcast":
        return {k: ev.get(k) for k in ("event", "from_name", "message", "audio_data", "timestamp")}
    if kind == "intercom_display_updated":
        return {"event": kind, "displays": [public_display(d) for d in ev.get("displays") or []]}
    return None


def other_side(call: dict, me: str):
    """The other participant of a room call, or None when this panel is not in it."""
    if not call:
        return None
    if call.get("from_id") == me:
        return call.get("to_id")
    if call.get("to_id") == me:
        return call.get("from_id")
    return None
