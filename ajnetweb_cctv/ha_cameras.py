"""
CCTV channels as Home Assistant camera entities (INTEGRATION.md C12, option `ha_camera_entities`).

Why: wall panels and phones must see cameras with their OWN Home Assistant login - never an open URL and never an
NVR password. HA's MJPEG integration gives exactly that: one `camera.*` entity per channel, read through HA's
`camera_proxy` / `camera_proxy_stream` with the user's token; areas, labels (`aj_hide`) and Room Access apply.

How: for every channel the add-on creates an MJPEG config entry whose URLs point at this add-on's own endpoints on
127.0.0.1:8098 (`/api/mjpeg/<unique_id>`, `/api/snapshot/<unique_id>`). Home Assistant runs on the host network, so
only it (and the ingress proxy) can reach them - the LAN gets 403 - and no camera password is stored in HA.
The entries this add-on made are remembered in STATE_FILE; nothing else in HA is ever changed or deleted.
Areas: a new camera goes into the HA area whose name appears in the channel name ("Majlis Cam" -> Majlis), only when
its device has no area yet - the installer's choice always wins.
"""
from __future__ import annotations

import json
import logging
import os
import re

log = logging.getLogger("cctv.ha_cameras")

STATE_FILE = "/data/ha_cameras.json"
BASE = "http://127.0.0.1:{port}/api"


def desired(channels: list, port: int) -> dict:
    """{unique_id: {name, mjpeg_url, still_image_url}} for the channels that should exist in HA."""
    out = {}
    for ch in channels or []:
        uid = str(ch.get("unique_id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", uid):
            continue
        base = BASE.format(port=port)
        out[uid] = {"name": (str(ch.get("name") or uid))[:60],
                    "mjpeg_url": f"{base}/mjpeg/{uid}", "still_image_url": f"{base}/snapshot/{uid}"}
    return out


_WORDS = re.compile("[^0-9a-z\u0600-\u06ff]+")   # keep latin letters, digits, Arabic


def _norm(text: str) -> str:
    return _WORDS.sub(" ", (text or "").lower()).strip()


def match_area(name: str, areas: list) -> str | None:
    """area_id whose name (or id) appears as a word in the camera name; the longest match wins."""
    low = " " + _norm(name) + " "
    best, best_len = None, 0
    for a in areas or []:
        for label in (a.get("name"), (a.get("area_id") or "").replace("_", " ")):
            lab = _norm(label)
            if len(lab) >= 3 and f" {lab} " in low and len(lab) > best_len:
                best, best_len = a.get("area_id"), len(lab)
    return best


def load_state(path: str = STATE_FILE) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict, path: str = STATE_FILE) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def _create(rest, want: dict) -> str | None:
    """Run HA's MJPEG config flow; returns the new entry_id (None = not created this time)."""
    flow = rest("POST", "/config/config_entries/flow", {"handler": "mjpeg", "show_advanced_options": False})
    if not isinstance(flow, dict) or not flow.get("flow_id"):
        log.warning("MJPEG integration not available in Home Assistant: %s", flow)
        return None
    res = rest("POST", f"/config/config_entries/flow/{flow['flow_id']}", {
        "name": want["name"], "mjpeg_url": want["mjpeg_url"], "still_image_url": want["still_image_url"],
        "username": "", "password": "", "verify_ssl": False})
    if isinstance(res, dict) and res.get("type") == "create_entry":
        return (res.get("result") or {}).get("entry_id")
    if isinstance(res, dict) and res.get("type") == "form":       # e.g. cannot_connect: channel offline now
        rest("DELETE", f"/config/config_entries/flow/{flow['flow_id']}", None)
    log.info("Camera %s not added yet: %s", want["name"], (res or {}).get("errors") or (res or {}).get("reason"))
    return None


def _place_in_area(ws, entry_id: str, name: str) -> None:
    devices = ws("config/device_registry/list") or []
    dev = next((d for d in devices if entry_id in (d.get("config_entries") or [])), None)
    if not dev or dev.get("area_id"):
        return
    area = match_area(name, ws("config/area_registry/list") or [])
    if area:
        ws("config/device_registry/update", device_id=dev["id"], area_id=area)


def sync(channels: list, enabled: bool, rest, ws, port: int = 8098, state_path: str = STATE_FILE) -> dict:
    """Bring HA's camera entities in line with the channels. rest(method, path, body) -> json|None (HA REST via
    the Supervisor proxy, path after /api); ws(command, **params) -> result|None. Returns the new state."""
    state = load_state(state_path)
    want = desired(channels, port) if enabled else {}
    existing = {e.get("entry_id") for e in (rest("GET", "/config/config_entries/entry?domain=mjpeg", None) or [])
                if isinstance(e, dict)}
    # forget entries the installer deleted in HA (they come back on the next sync if the channel still exists)
    state = {uid: eid for uid, eid in state.items() if eid in existing}
    for uid in [u for u in state if u not in want]:                  # channel gone or option switched off
        if rest("DELETE", f"/config/config_entries/entry/{state[uid]}", None) is not None:
            log.info("Removed camera entity for %s", uid)
            state.pop(uid)
    for uid, w in want.items():
        if uid in state:
            continue
        eid = _create(rest, w)
        if eid:
            state[uid] = eid
            log.info("Added camera entity for %s (%s)", w["name"], uid)
            try:
                _place_in_area(ws, eid, w["name"])
            except Exception as e:  # noqa: BLE001 - the area is a convenience
                log.debug("area for %s: %s", uid, e)
    save_state(state, state_path)
    return state
