"""
Door calls (INTEGRATION.md C13): answering, rejecting and ending a call from a door station, for every brand.

- Helpers input_button.ajnetweb_call_answer / ajnetweb_call_hangup: any logged-in user (wall panel, phone,
  dashboard) may press them; the add-on sees the press and tells the ringing door station. Same pattern as the
  open-door helpers.
- Attribute "call" of sensor.ajnetweb_doorbell: {state, station, since, by} - state "ringing" | "answered" |
  "idle"; "by" = display name of the HA user that answered. The sensor state itself stays ringing/idle
  (an answered call is no longer ringing, so other screens close their popup).
- Wall panels can do the same through /api/panel/door/call (panel_api.py), which also checks Room Access.
"""
from datetime import datetime, timezone

ACTIONS = ("answer", "reject", "hangup")
CALL_BUTTONS = {"answer": "ajnetweb_call_answer", "hangup": "ajnetweb_call_hangup"}
CALL_BUTTON_NAMES = {"answer": "Answer door call", "hangup": "End door call"}
CALL_MAX_SEC = 300          # an answered call ends by itself after 5 minutes


def idle() -> dict:
    return {"state": "idle", "station": None, "since": None, "by": None}


def next_state(call: dict, action: str, station: str = None, by: str = None, now: datetime = None) -> dict:
    """The call after an event: "ring" or one of ACTIONS."""
    now = (now or datetime.now(timezone.utc)).isoformat()
    call = dict(call or idle())
    if action == "ring":
        return {"state": "ringing", "station": station, "since": now, "by": None}
    if action == "answer":
        if call["state"] == "answered":
            return call                                   # second answer: first one keeps the call
        return {"state": "answered", "station": station or call.get("station"), "since": now, "by": by}
    if action in ("reject", "hangup"):
        return idle()
    raise ValueError(action)


def station_call(client, brand: str, action: str) -> bool:
    """Send answer/reject/hangup to the door station. Stations without call control: True (nothing to do)."""
    if action not in ACTIONS:
        raise ValueError(action)
    if client is None:
        return False
    if brand == "hikvision" and hasattr(client, "call_signal"):
        return bool(client.call_signal({"answer": "answer", "reject": "reject", "hangup": "hangUp"}[action]))
    if brand == "dahua" and hasattr(client, "hang_up"):
        return True if action == "answer" else bool(client.hang_up())
    if hasattr(client, "call_action"):
        return bool(client.call_action(action))
    return True


def pressed_call_actions(event_data: dict) -> list:
    """["answer"] / ["hangup"] for a call_service event pressing our helpers, else []."""
    if (event_data or {}).get("domain") != "input_button" or event_data.get("service") != "press":
        return []
    ids = (event_data.get("service_data") or {}).get("entity_id") or []
    if isinstance(ids, str):
        ids = [ids]
    return [a for a, oid in CALL_BUTTONS.items() if f"input_button.{oid}" in ids]
