"""
Per-panel features in the Room Access matrix (INTEGRATION.md C2 addition, O12).

Beside its rooms, each non-admin user (= a wall panel's user, or a family member's phone) may get a `features`
object in sensor.ajnetweb_room_access -> users.<id>.features. A key that is missing means "today's behaviour"
(see C2): readers fill the default themselves, so only the keys the installer actually set are published.

    cameras:       "all" | "rooms" | "none" | [camera entity ids]
    door_station:  true | false            doorbell popup + door station page
    open_doors:    [door numbers]          which doors this user may open (the Intercom add-on's input_buttons)
    intercom:      true | false            two-way talk / room-to-room calls (later)
    notifications: "all" | "rooms" | "none"
    scenes:        "rooms" | "all" | [scene / script entity ids]   (O19; missing = scenes of its rooms + label aj_show
                   on AJ Panel; automations are never shown)
"""
from __future__ import annotations

import re

CAMERA_CHOICES = ("all", "rooms", "none")
NOTIFY_CHOICES = ("all", "rooms", "none")
DOORS = (1, 2)
MAX_CAMERAS = 64
_CAMERA_ID = re.compile(r"camera\.[a-z0-9_]{1,120}")
SCENE_CHOICES = ("rooms", "all")
MAX_SCENES = 100
_SCENE_ID = re.compile(r"(?:scene|script)\.[a-z0-9_]{1,120}")


def clean(raw) -> dict:
    """Only valid keys and values; everything else is dropped (never an error, never stored as-is)."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    cams = raw.get("cameras")
    if isinstance(cams, str) and cams in CAMERA_CHOICES:
        out["cameras"] = cams
    elif isinstance(cams, list):
        ids = []
        for c in cams:
            if isinstance(c, str) and _CAMERA_ID.fullmatch(c) and c not in ids:
                ids.append(c)
        out["cameras"] = ids[:MAX_CAMERAS]
    for key in ("door_station", "intercom"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    doors = raw.get("open_doors")
    if isinstance(doors, list):
        out["open_doors"] = sorted({d for d in doors if isinstance(d, int) and not isinstance(d, bool) and d in DOORS})
    scenes = raw.get("scenes")
    if isinstance(scenes, str) and scenes in SCENE_CHOICES:
        out["scenes"] = scenes
    elif isinstance(scenes, list):
        ids = []
        for sc in scenes:
            if isinstance(sc, str) and _SCENE_ID.fullmatch(sc) and sc not in ids:
                ids.append(sc)
        out["scenes"] = ids[:MAX_SCENES]
    notes = raw.get("notifications")
    if isinstance(notes, str) and notes in NOTIFY_CHOICES:
        out["notifications"] = notes
    return out


def user_entry(areas: list, home: str | None, features: dict) -> dict | None:
    """One users.<id> value for the sensor, or None when the user has no rule at all (= whole home, defaults)."""
    entry = {}
    if areas:
        entry["areas"] = list(areas)
        if home:
            entry["home"] = home
    if features:
        entry["features"] = dict(features)
    return entry or None
