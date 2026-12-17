"""
Doorbell on the dashboard: what the intercom publishes to Home Assistant so every wall panel and phone
can show a ring, and how a tap on "Open" comes back.

- sensor.ajnetweb_doorbell: state "ringing" for RING_SHOW_SEC after a ring, then "idle". Every logged-in
  user can read states (custom events can only be subscribed to by admins), so the dashboard watches this.
- input_button.ajnetweb_open_door_<n>: one helper per door. Any user may press a helper; the add-on sees
  the press (call_service event) and opens that door. Works from the popup, a tile, Alexa or automations.
- attribute last_visitors (INTEGRATION.md C13): the last LAST_VISITORS_MAX rings, newest first, as
  {at, station, snapshot} - readable by every user, so wall panels can show "who rang" without an admin token.
  No door codes, card numbers or PINs ever go into it.
- attribute call / call_buttons (C13, door_call.py): state of the current door call and the helpers that
  answer / end it.
- attribute cameras (C13): [{station, name, camera}] - the Home Assistant camera of each door station that has one
  (ha_camera.py), for the AJ Netweb Intercom card. Entity ids only, never addresses or logins.
"""
from datetime import datetime, timezone

SENSOR = "sensor.ajnetweb_doorbell"
RING_SHOW_SEC = 60
DOORS = (1, 2)
LAST_VISITORS_MAX = 10


def button_id(door: int) -> str:
    """Object id of the open-door helper (input_button.<id>)."""
    return f"ajnetweb_open_door_{door}"


def door_names(cfg: dict) -> dict:
    """{door number: name} for the doors this site uses (door 2 only when it has a name)."""
    out = {1: (cfg.get("door_1_name") or "Main Gate").strip() or "Main Gate"}
    if (cfg.get("door_2_name") or "").strip():
        out[2] = cfg["door_2_name"].strip()
    return out


def add_visitor(visitors: list, at: datetime, station: str = None, snapshot: str = None) -> list:
    """New last_visitors list with this ring on top (max LAST_VISITORS_MAX)."""
    item = {"at": at.isoformat(), "station": station or None,
            "snapshot": f"/local/ajnetweb_intercom/{snapshot}" if snapshot else None}
    return ([item] + [v for v in (visitors or []) if isinstance(v, dict)])[:LAST_VISITORS_MAX]


def clean_visitors(raw) -> list:
    """last_visitors read back from disk: only the three public fields, newest first, capped."""
    out = []
    for v in raw if isinstance(raw, list) else []:
        if isinstance(v, dict) and isinstance(v.get("at"), str):
            snap = v.get("snapshot")
            out.append({"at": v["at"][:40], "station": (str(v["station"])[:80] if v.get("station") else None),
                        "snapshot": snap if isinstance(snap, str) and snap.startswith("/local/ajnetweb_intercom/")
                        else None})
    return out[:LAST_VISITORS_MAX]


def sensor_payload(cfg: dict, ringing: bool, snapshot: str = None, camera: str = None,
                   station: str = None, now: datetime = None, last_visitors: list = None,
                   call: dict = None, cameras: list = None) -> dict:
    """Body for POST /api/states/sensor.ajnetweb_doorbell."""
    now = now or datetime.now(timezone.utc)
    attrs = {
        "friendly_name": "Doorbell",
        "icon": "mdi:doorbell-video" if ringing else "mdi:doorbell",
        "doors": [{"door": n, "name": name, "button": f"input_button.{button_id(n)}"}
                  for n, name in door_names(cfg).items()],
        "show_seconds": RING_SHOW_SEC,
        "last_visitors": list(last_visitors or [])[:LAST_VISITORS_MAX],
        "call": call or {"state": "idle", "station": None, "since": None, "by": None},
        "call_buttons": {"answer": "input_button.ajnetweb_call_answer", "hangup": "input_button.ajnetweb_call_hangup"},
        # live camera of each door station in Home Assistant (ha_camera.py): the AJ Netweb Intercom card reads it
        "cameras": [{"station": str(c["station"])[:80], "name": str(c.get("name") or c["station"])[:80],
                     "camera": c["camera"]} for c in (cameras or [])
                    if isinstance(c, dict) and c.get("station") and str(c.get("camera", "")).startswith("camera.")],
    }
    if ringing:
        attrs["rang_at"] = now.isoformat()
        if snapshot:
            attrs["snapshot"] = f"/local/ajnetweb_intercom/{snapshot}"
        if camera:
            attrs["camera"] = camera
        if station:
            attrs["station"] = station
    return {"state": "ringing" if ringing else "idle", "attributes": attrs}


def pressed_doors(event_data: dict) -> list:
    """Doors to open for a call_service event (input_button.press on our helpers), else []."""
    if (event_data or {}).get("domain") != "input_button" or event_data.get("service") != "press":
        return []
    ids = (event_data.get("service_data") or {}).get("entity_id") or []
    if isinstance(ids, str):
        ids = [ids]
    return [n for n in DOORS if f"input_button.{button_id(n)}" in ids]
