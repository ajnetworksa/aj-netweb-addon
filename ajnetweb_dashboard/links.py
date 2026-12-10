"""
Links (Studio tab): "this switch controls that dimmer" without writing automations by hand.

Each link becomes one normal Home Assistant automation `automation.ajnetweb_link_<id>` (alias "AJ Netweb link - …"),
rewritten on every save, so it also works when the Studio is closed and shows up in HA's automation list.
When a device is replaced, "Replace a device" swaps the entity in every link and rewrites the automations.

Sources:
- on/off entities (switch.*, light.*, input_boolean.*, binary_sensor.*) - "follow" (targets copy on/off) or
  "toggle" (each change toggles the targets);
- event.* entities of buttons / scene switches (Zigbee2MQTT, ZHA, Tuya, …) - "remote": press = toggle,
  double = full brightness, hold / up / down = dim, on / off = on / off.

Zigbee2MQTT direct binding (switch talks to the dimmer itself, works when Home Assistant is down) is offered on top:
bind_request() builds the Zigbee2MQTT bridge request; it is published with mqtt.publish.
"""
import re
import secrets
from typing import Any, Dict, List, Optional, Tuple

AUTOMATION_PREFIX = "ajnetweb_link_"
SOURCE_DOMAINS = ("switch", "light", "input_boolean", "binary_sensor", "event", "fan")
TARGET_DOMAINS = ("light", "switch", "fan", "cover", "input_boolean")
MODES = ("follow", "toggle", "remote")
ENTITY_RE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
ID_RE = re.compile(r"^[a-z0-9]{4,16}$")
MAX_LINKS = 200

# event_type words of common buttons / scene switches -> what the link does
PRESS = ("single", "press", "toggle", "click", "single_click", "short_press", "1_single", "pressed", "button_1_single")
DOUBLE = ("double", "double_click", "double_press", "2_single")
UP = ("hold", "long", "long_press", "brightness_move_up", "brightness_step_up", "brightness_up", "up", "rotate_right",
      "hold_up")
DOWN = ("brightness_move_down", "brightness_step_down", "brightness_down", "down", "rotate_left", "hold_down")
ON = ("on", "turn_on", "on_press")
OFF = ("off", "turn_off", "off_press")


def default_mode(source: str) -> str:
    return "remote" if source.startswith("event.") else "follow"


def clean(links: Any, existing_ids: Optional[set] = None) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """(links to store, error). Every field is checked; unknown fields are dropped."""
    if not isinstance(links, list):
        return [], "links must be a list"
    if len(links) > MAX_LINKS:
        return [], f"at most {MAX_LINKS} links"
    out, seen = [], set()
    for i, raw in enumerate(links, 1):
        if not isinstance(raw, dict):
            return [], f"link {i}: not an object"
        lid = str(raw.get("id") or "").strip().lower() or secrets.token_hex(4)
        if not ID_RE.match(lid) or lid in seen:
            lid = secrets.token_hex(4)
        seen.add(lid)
        source = str(raw.get("source") or "").strip()
        if not ENTITY_RE.match(source) or source.split(".")[0] not in SOURCE_DOMAINS:
            return [], f"link {i}: choose the switch or button that controls it"
        targets = []
        for t in raw.get("targets") or []:
            t = str(t).strip()
            if not ENTITY_RE.match(t) or t.split(".")[0] not in TARGET_DOMAINS:
                return [], f"link {i}: '{t}' cannot be controlled (lights, switches, fans, covers)"
            if t != source and t not in targets:
                targets.append(t)
        if not targets:
            return [], f"link {i}: choose at least one light or device to control"
        mode = str(raw.get("mode") or default_mode(source))
        if mode not in MODES:
            return [], f"link {i}: unknown mode"
        if mode == "remote" and not source.startswith("event."):
            mode = "toggle"
        if mode == "follow" and source.startswith("event."):
            mode = "remote"
        button = re.sub(r"[^a-z0-9_]", "", str(raw.get("button") or "").lower())[:20]
        name = re.sub(r"[\r\n]", " ", str(raw.get("name") or "")).strip()[:60] or f"{source} → {targets[0]}"
        step = raw.get("dim_step", 20)
        try:
            step = max(5, min(50, int(step)))
        except (TypeError, ValueError):
            step = 20
        out.append({"id": lid, "name": name, "source": source, "targets": targets, "mode": mode,
                    "sync_back": bool(raw.get("sync_back")) and mode == "follow"
                    and source.split(".")[0] in ("switch", "light", "input_boolean", "fan"),
                    "button": button, "dim_step": step, "enabled": raw.get("enabled", True) is not False})
    return out, None


def automation_id(link: Dict[str, Any]) -> str:
    return AUTOMATION_PREFIX + link["id"]


def _event_types(words, button: str) -> List[str]:
    return [f"{button}_{w}" for w in words] if button else list(words)


def automation(link: Dict[str, Any]) -> Dict[str, Any]:
    """The Home Assistant automation for one link (config API format)."""
    src, targets = link["source"], link["targets"]
    lights = [t for t in targets if t.startswith("light.")]
    target = {"entity_id": targets}
    on = {"action": "homeassistant.turn_on", "target": target}
    off = {"action": "homeassistant.turn_off", "target": target}
    toggle = {"action": "homeassistant.toggle", "target": target}
    ignore = ["unavailable", "unknown"]
    conf: Dict[str, Any] = {
        "id": automation_id(link),
        "alias": f"AJ Netweb link - {link['name']}",
        "description": "Made by AJ Netweb Dashboard Studio (Links tab). Change it there - edits here are replaced.",
        "mode": "queued", "max": 10,
    }
    if link["mode"] == "follow":
        triggers = [{"trigger": "state", "entity_id": src, "to": "on", "not_from": ignore, "id": "on"},
                    {"trigger": "state", "entity_id": src, "to": "off", "not_from": ignore, "id": "off"}]
        options = [{"conditions": [{"condition": "trigger", "id": "on"}], "sequence": [on]},
                   {"conditions": [{"condition": "trigger", "id": "off"}], "sequence": [off]}]
        if link.get("sync_back"):
            # the dimmer was changed elsewhere (app, voice, dashboard): the switch shows the same state
            triggers.append({"trigger": "state", "entity_id": targets, "to": ["on", "off"],
                             "not_from": ignore, "id": "back"})
            any_on = " or ".join(f"is_state('{t}', 'on')" for t in targets)
            options += [
                {"conditions": [{"condition": "trigger", "id": "back"},
                                {"condition": "template", "value_template": "{{ " + any_on + " }}"},
                                {"condition": "state", "entity_id": src, "state": "off"}],
                 "sequence": [{"action": "homeassistant.turn_on", "target": {"entity_id": src}}]},
                {"conditions": [{"condition": "trigger", "id": "back"},
                                {"condition": "template", "value_template": "{{ not (" + any_on + ") }}"},
                                {"condition": "state", "entity_id": src, "state": "on"}],
                 "sequence": [{"action": "homeassistant.turn_off", "target": {"entity_id": src}}]},
            ]
        conf["triggers"] = triggers
        conf["actions"] = [{"choose": options}]
    elif link["mode"] == "toggle":
        conf["triggers"] = [{"trigger": "state", "entity_id": src, "not_from": ignore, "not_to": ignore}]
        if src.startswith("binary_sensor."):
            conf["triggers"][0]["to"] = "on"
            conf["triggers"][0].pop("not_to")
        conf["actions"] = [toggle]
    else:  # remote: event entity, the event type decides
        b = link.get("button") or ""
        et = "{{ trigger.to_state.attributes.event_type | default('') | string | lower }}"

        def is_one_of(words):
            return {"condition": "template",
                    "value_template": "{{ (trigger.to_state.attributes.event_type | default('') | string | lower) in "
                                      + repr(_event_types(words, b)) + " }}"}
        step = int(link.get("dim_step") or 20)
        dim = lights or targets
        options = [
            {"conditions": [is_one_of(ON)], "sequence": [on]},
            {"conditions": [is_one_of(OFF)], "sequence": [off]},
            {"conditions": [is_one_of(DOUBLE)],
             "sequence": [{"action": "light.turn_on", "target": {"entity_id": dim}, "data": {"brightness_pct": 100}}]
             if lights else [on]},
            {"conditions": [is_one_of(UP)],
             "sequence": [{"action": "light.turn_on", "target": {"entity_id": dim},
                           "data": {"brightness_step_pct": step}}] if lights else [on]},
            {"conditions": [is_one_of(DOWN)],
             "sequence": [{"action": "light.turn_on", "target": {"entity_id": dim},
                           "data": {"brightness_step_pct": -step}}] if lights else [off]},
            {"conditions": [is_one_of(PRESS)], "sequence": [toggle]},
        ]
        conf["triggers"] = [{"trigger": "state", "entity_id": src, "not_from": ignore, "not_to": ignore}]
        conf["variables"] = {"event_type": et}
        conf["actions"] = [{"choose": options}]
    return conf


def replace_entity(links: List[Dict[str, Any]], old: str, new: str) -> Tuple[List[Dict[str, Any]], int]:
    """Swap a replaced device's entity everywhere; returns (links, how many links changed)."""
    changed = 0
    out = []
    for link in links:
        link = dict(link)
        hit = False
        if link["source"] == old:
            link["source"], hit = new, True
        if old in link["targets"]:
            link["targets"] = [new if t == old else t for t in link["targets"]]
            hit = True
        if hit:
            changed += 1
        out.append(link)
    return out, changed


def links_using(links: List[Dict[str, Any]], entity_id: str) -> List[str]:
    return [lk["name"] for lk in links if lk["source"] == entity_id or entity_id in lk["targets"]]


# ------------------------------------------------------------------ Zigbee2MQTT direct binding
def z2m_ieee(device: Dict[str, Any]) -> str:
    """IEEE address of a Zigbee2MQTT device from its HA device-registry entry ('' when not Zigbee2MQTT)."""
    for ident in device.get("identifiers") or []:
        if isinstance(ident, (list, tuple)) and len(ident) == 2 and ident[0] == "mqtt":
            m = re.match(r"^zigbee2mqtt_(0x[0-9a-fA-F]{16})$", str(ident[1]))
            if m:
                return m.group(1).lower()
    return ""


def bind_requests(link: Dict[str, Any], entity_registry: List[Dict[str, Any]],
                  device_registry: List[Dict[str, Any]], base_topic: str = "zigbee2mqtt",
                  unbind: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """(mqtt.publish service data list, error) to bind the source device to every target device directly."""
    dev_of = {e.get("entity_id"): e.get("device_id") for e in entity_registry}
    devices = {d.get("id"): d for d in device_registry}

    def ieee(entity_id):
        return z2m_ieee(devices.get(dev_of.get(entity_id)) or {})
    src = ieee(link["source"])
    if not src:
        return [], "the switch is not a Zigbee2MQTT device - use the Home Assistant link (it already works)"
    if not re.match(r"^[A-Za-z0-9_/-]{1,60}$", base_topic or ""):
        return [], "invalid Zigbee2MQTT base topic"
    reqs = []
    for t in link["targets"]:
        dst = ieee(t)
        if not dst:
            return [], f"{t} is not a Zigbee2MQTT device"
        if dst == src:
            continue
        reqs.append({"topic": f"{base_topic}/bridge/request/device/{'unbind' if unbind else 'bind'}",
                     "payload": f'{{"from": "{src}", "to": "{dst}", "clusters": ["genOnOff", "genLevelCtrl"]}}'})
    return reqs, None if reqs else "nothing to bind"
