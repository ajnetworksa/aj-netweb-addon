"""
Generic door station: any brand that streams RTSP (Akuvox, 2N, DoorBird, Reolink, ONVIF doorbells, ...).

What it needs (all set in the Studio, stored in /data/intercom_devices.json):
- rtsp_url        live video (+ two-way audio when the station supports the standard RTSP/ONVIF backchannel).
                  Write it without the password: username/password of the station are added here.
- snapshot_url    optional HTTP(S) still image (basic or digest login with the same username/password);
                  else camera_entity (a Home Assistant camera.*) is used for stills.
- ring_entity     optional Home Assistant entity that means "someone rang": binary_sensor/input_boolean
                  turning on, or any new state of an event.* entity (DoorBird, Reolink, UniFi, ... already
                  make one). Without it the station has live view, talk and doors, but no ring.
- door_1_action / door_2_action
                  how to open that door: a Home Assistant entity (lock.* unlock, switch.* / input_boolean.*
                  on, button.* / input_button.* press, script.* run) or an HTTP(S) address
                  ("POST https://..." for a POST, plain address = GET, same login as above).
- answer_url / hangup_url   optional HTTP(S) addresses the station offers for call control.

Nothing here is ever sent to a wall panel; panels only get the station's name and whether it can talk.
"""
import ajn_tls
import logging
import re
import urllib.parse

log = logging.getLogger("ajnetweb_intercom.generic")

try:
    import requests
    from requests.auth import HTTPBasicAuth, HTTPDigestAuth
except ImportError:  # unit tests without requests
    requests = None

ENTITY_RE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
DOOR_DOMAINS = {"lock": "unlock", "switch": "turn_on", "input_boolean": "turn_on", "button": "press",
                "input_button": "press", "script": "turn_on"}
RING_DOMAINS = ("binary_sensor", "event", "input_boolean", "sensor")
RING_ON_STATES = ("on", "ringing", "pressed", "ring", "detected")
URL_FIELDS = ("rtsp_url", "snapshot_url", "answer_url", "hangup_url")


# ------------------------------------------------------------------ validation (Studio save)
def _split_userinfo(url: str):
    """(url without user:password@, user, password) - passwords are kept in the password field only."""
    p = urllib.parse.urlsplit(url)
    if not p.username and not p.password:
        return url, "", ""
    host = p.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    netloc = host + (f":{p.port}" if p.port else "")
    return urllib.parse.urlunsplit((p.scheme, netloc, p.path, p.query, p.fragment)), \
        urllib.parse.unquote(p.username or ""), urllib.parse.unquote(p.password or "")


def _url_ok(url: str, schemes) -> bool:
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return p.scheme in schemes and bool(p.hostname) and len(url) <= 500 and not any(c in url for c in "\r\n ")


def door_action_ok(action: str) -> bool:
    if not action:
        return True
    if action.upper().startswith("POST "):
        action = action[5:].strip()
    if action.startswith(("http://", "https://")):
        return _url_ok(action, ("http", "https"))
    return bool(ENTITY_RE.match(action)) and action.split(".")[0] in DOOR_DOMAINS


def clean_settings(payload: dict, existing: dict = None) -> tuple:
    """(fields to store, error or None) for a generic station from the Studio form."""
    existing = existing or {}
    out, user, pwd = {}, "", ""
    for key in URL_FIELDS:
        val = str(payload.get(key) or "").strip()
        if not val:
            out[key] = ""
            continue
        schemes = ("rtsp", "rtsps") if key == "rtsp_url" else ("http", "https")
        if not _url_ok(val, schemes):
            return None, f"{key}: must be a {'/'.join(schemes)}:// address"
        val, u, p = _split_userinfo(val)
        user, pwd = user or u, pwd or p
        out[key] = val
    if not out["rtsp_url"]:
        return None, "rtsp_url is required for a generic door station"
    for key in ("door_1_action", "door_2_action"):
        val = str(payload.get(key) or "").strip()
        if val.upper().startswith("POST "):
            val = "POST " + val[5:].strip()
        if not door_action_ok(val):
            return None, f"{key}: use lock./switch./button./input_button./script. or an http(s) address"
        if val:
            bare = val[5:] if val.startswith("POST ") else val
            if bare.startswith("http"):
                stripped, u, p = _split_userinfo(bare)
                user, pwd = user or u, pwd or p
                val = ("POST " if val.startswith("POST ") else "") + stripped
        out[key] = val
    for key, domains in (("ring_entity", RING_DOMAINS), ("camera_entity", ("camera",))):
        val = str(payload.get(key) or "").strip()
        if val and not (ENTITY_RE.match(val) and val.split(".")[0] in domains):
            return None, f"{key}: must be one of {', '.join(d + '.*' for d in domains)}"
        out[key] = val
    out["two_way_audio"] = bool(payload.get("two_way_audio", existing.get("two_way_audio", True)))
    return {"fields": out, "username": user, "password": pwd}, None


def is_ring(entity_id: str, old_state: str, new_state: str) -> bool:
    """Does this state change of the ring entity mean a ring?"""
    if not new_state or new_state in ("unavailable", "unknown"):
        return False
    if entity_id.startswith("event."):
        return new_state != old_state                       # event entities: state = time of the last event
    return new_state.lower() in RING_ON_STATES and (old_state or "").lower() not in RING_ON_STATES


# ------------------------------------------------------------------ client
class GenericIntercomClient:
    """Same methods the server uses on the Hikvision/Dahua clients, built from the station's settings.

    ha: adapter with call_service(domain, service, entity_id) -> bool, camera_image(entity_id) -> bytes|None,
        watch_entity(entity_id, callback(old, new)) (blocks while connected).
    """

    brand = "generic"

    def __init__(self, dev: dict, ha=None, timeout: int = 5):
        self.dev = dict(dev)
        self.ha = ha
        self.timeout = timeout
        self.host = dev.get("host") or urllib.parse.urlsplit(dev.get("rtsp_url") or "").hostname or ""
        self.username = dev.get("username") or ""
        self.password = dev.get("password") or ""

    # -- helpers
    def _with_login(self, url: str) -> str:
        if not url or not self.username:
            return url
        p = urllib.parse.urlsplit(url)
        if p.username:
            return url
        cred = urllib.parse.quote(self.username, safe="")
        if self.password:
            cred += ":" + urllib.parse.quote(self.password, safe="")
        return urllib.parse.urlunsplit((p.scheme, f"{cred}@{p.netloc}", p.path, p.query, p.fragment))

    def _http(self, method: str, url: str):
        if requests is None:
            return None
        try:
            # https door URLs: the station's certificate is pinned on first use (ajn_tls), not "verify off"
            r = ajn_tls.request(method, url, timeout=self.timeout)
            if r.status_code == 401 and self.username:
                r = ajn_tls.request(method, url, timeout=self.timeout, auth=HTTPDigestAuth(self.username, self.password))
                if r.status_code == 401:
                    r = ajn_tls.request(method, url, timeout=self.timeout,
                                        auth=HTTPBasicAuth(self.username, self.password))
            return r
        except ajn_tls.CertificateChanged as e:
            log.warning("Generic station: %s", e)
            return None
        except Exception as e:  # noqa: BLE001 - any network error = failed action
            log.warning("Generic station HTTP %s %s failed: %s", method, urllib.parse.urlsplit(url).hostname, e)
            return None

    def _run_action(self, action: str) -> bool:
        if not action:
            return False
        method = "GET"
        if action.startswith("POST "):
            method, action = "POST", action[5:]
        if action.startswith(("http://", "https://")):
            r = self._http(method, action)
            return bool(r is not None and r.status_code < 300)
        domain = action.split(".")[0]
        if self.ha and domain in DOOR_DOMAINS:
            return bool(self.ha.call_service(domain, DOOR_DOMAINS[domain], action))
        return False

    # -- the interface the server uses
    def get_device_info(self) -> dict:
        return {"model": self.dev.get("model") or "Door station", "serial": self.dev.get("id") or "generic",
                "brand": "generic", "firmware": ""}

    def get_call_status(self) -> dict:
        return {"state": "idle"}

    def get_rtsp_url(self) -> str:
        return self._with_login(self.dev.get("rtsp_url") or "")

    def can_talk(self) -> bool:
        return bool(self.dev.get("rtsp_url")) and self.dev.get("two_way_audio", True) is not False

    def get_snapshot(self):
        if self.dev.get("snapshot_url"):
            r = self._http("GET", self.dev["snapshot_url"])
            if r is not None and r.status_code == 200 and r.content[:2] == b"\xff\xd8":
                return r.content
        if self.ha and self.dev.get("camera_entity"):
            return self.ha.camera_image(self.dev["camera_entity"])
        return None

    def unlock_door(self, door_id: int = 1) -> bool:
        return self._run_action(self.dev.get(f"door_{int(door_id)}_action") or "")

    def call_action(self, action: str) -> bool:
        """answer | reject | hangup. Stations without call control: nothing to do, the talk path is the stream."""
        url = self.dev.get("answer_url") if action == "answer" else self.dev.get("hangup_url")
        return self._run_action(url) if url else True

    def listen_ring(self, event_callback):
        """Blocks while watching ring_entity; calls event_callback({"event": "ring"}) on each ring."""
        ent = self.dev.get("ring_entity")
        if not ent or not self.ha:
            raise RuntimeError("no ring entity")

        def changed(old, new):
            if is_ring(ent, old, new):
                event_callback({"event": "ring", "source": ent})

        self.ha.watch_entity(ent, changed)
