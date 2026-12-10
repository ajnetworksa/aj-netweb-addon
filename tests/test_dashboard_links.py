"""Dashboard Studio Links: switch -> dimmer links become one HA automation each; replace a device; Zigbee binding."""
import json

import pytest


@pytest.fixture
def links(load_addon_module):
    return load_addon_module("ajnetweb_dashboard", "links")


def test_clean_checks_every_field(links):
    out, err = links.clean([{"source": "switch.hall", "targets": ["light.hall_dimmer", "light.hall_dimmer"],
                             "name": "Hall\nswitch", "sync_back": True, "evil": 1}])
    assert err is None
    lk = out[0]
    assert lk["targets"] == ["light.hall_dimmer"] and lk["mode"] == "follow" and lk["sync_back"] is True
    assert "\n" not in lk["name"] and "evil" not in lk and len(lk["id"]) == 8
    assert links.clean([{"source": "sensor.temp", "targets": ["light.a"]}])[1]
    assert links.clean([{"source": "switch.a", "targets": []}])[1]
    assert links.clean([{"source": "switch.a", "targets": ["script.x"]}])[1]
    assert links.clean([{"source": "switch.a; rm", "targets": ["light.a"]}])[1]
    # an event source is always a remote, an on/off source never is
    assert links.clean([{"source": "event.btn", "targets": ["light.a"], "mode": "follow"}])[0][0]["mode"] == "remote"
    assert links.clean([{"source": "switch.a", "targets": ["light.a"], "mode": "remote"}])[0][0]["mode"] == "toggle"


def test_follow_automation_with_sync_back(links):
    lk = links.clean([{"id": "abcd1234", "source": "switch.hall", "targets": ["light.dim"], "sync_back": True,
                       "name": "Hall"}])[0][0]
    a = links.automation(lk)
    assert a["id"] == "ajnetweb_link_abcd1234" and a["alias"] == "AJ Netweb link - Hall"
    ids = [t["id"] for t in a["triggers"]]
    assert ids == ["on", "off", "back"]
    opts = a["actions"][0]["choose"]
    assert opts[0]["sequence"][0] == {"action": "homeassistant.turn_on", "target": {"entity_id": ["light.dim"]}}
    # back: only changes the switch when it differs (no loop)
    assert {"condition": "state", "entity_id": "switch.hall", "state": "off"} in opts[2]["conditions"]
    json.dumps(a)   # must be plain JSON for the config API


def test_remote_automation_dims_lights_and_filters_button(links):
    lk = links.clean([{"source": "event.scene_switch_action", "targets": ["light.a"], "button": "1",
                       "dim_step": 15}])[0][0]
    a = links.automation(lk)
    text = json.dumps(a)
    assert "'1_single'" in text and "'1_hold'" in text and "'single'" not in text
    assert '"brightness_step_pct": 15' in text and '"brightness_step_pct": -15' in text
    assert a["triggers"][0]["not_to"] == ["unavailable", "unknown"]


def test_toggle_from_binary_sensor_only_on_press(links):
    lk = links.clean([{"source": "binary_sensor.button", "targets": ["switch.fan"]}])[0][0]
    assert lk["mode"] == "follow"
    lk = links.clean([{"source": "binary_sensor.button", "targets": ["switch.fan"], "mode": "toggle"}])[0][0]
    a = links.automation(lk)
    assert a["triggers"][0]["to"] == "on" and a["actions"] == [{"action": "homeassistant.toggle",
                                                                "target": {"entity_id": ["switch.fan"]}}]


def test_replace_entity_everywhere(links):
    ls = links.clean([{"source": "switch.old", "targets": ["light.a"]},
                      {"source": "switch.b", "targets": ["light.a", "light.c"]}])[0]
    out, n = links.replace_entity(ls, "light.a", "light.new")
    assert n == 2 and out[0]["targets"] == ["light.new"] and out[1]["targets"] == ["light.new", "light.c"]
    assert ls[0]["targets"] == ["light.a"]          # input untouched


def test_zigbee_bind_requests(links):
    lk = links.clean([{"source": "switch.sw", "targets": ["light.dim"]}])[0][0]
    ents = [{"entity_id": "switch.sw", "device_id": "d1"}, {"entity_id": "light.dim", "device_id": "d2"}]
    devs = [{"id": "d1", "identifiers": [["mqtt", "zigbee2mqtt_0x00158D0001A2B3C4"]]},
            {"id": "d2", "identifiers": [["mqtt", "zigbee2mqtt_0x00124b0022334455"]]}]
    reqs, err = links.bind_requests(lk, ents, devs)
    assert err is None and reqs[0]["topic"] == "zigbee2mqtt/bridge/request/device/bind"
    assert json.loads(reqs[0]["payload"]) == {"from": "0x00158d0001a2b3c4", "to": "0x00124b0022334455",
                                              "clusters": ["genOnOff", "genLevelCtrl"]}
    devs[0]["identifiers"] = [["zha", "aa:bb"]]
    assert links.bind_requests(lk, ents, devs)[1]               # not Zigbee2MQTT -> clear message
    assert links.bind_requests(lk, ents, devs, base_topic="a b")[1]


class FakeClient:
    connected = True

    def __init__(self):
        self.calls = []

    def rest(self, method, path, body=None):
        self.calls.append((method, path, body))
        return 200, {}

    def rest_get(self, path, default=None):
        return [{"entity_id": "switch.hall", "state": "off", "attributes": {"friendly_name": "Hall switch"}},
                {"entity_id": "light.dim", "state": "on",
                 "attributes": {"friendly_name": "Hall dimmer", "supported_color_modes": ["brightness"]}},
                {"entity_id": "automation.x", "state": "on", "attributes": {"id": "ajnetweb_link_abcd1234"}}]


@pytest.fixture
def eng(load_addon_module, tmp_path, monkeypatch):
    m = load_addon_module("ajnetweb_dashboard", "dashboard_engine")
    monkeypatch.setattr(m, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(m, "PROJECT_FILE", str(tmp_path / "project.json"))
    e = m.DashboardEngine.__new__(m.DashboardEngine)
    e.client = FakeClient()
    return e


def test_save_links_writes_and_removes_automations(eng):
    res = eng.save_links([{"id": "abcd1234", "source": "switch.hall", "targets": ["light.dim"], "name": "Hall"}])
    assert res["ok"]
    assert eng.client.calls[-1][:2] == ("POST", "/core/api/config/automation/config/ajnetweb_link_abcd1234")
    info = eng.links_info()
    assert info["links"][0]["active"] == "on" and info["links"][0]["missing"] == []
    assert any(e["entity_id"] == "light.dim" and e["dimmable"] for e in info["entities"])
    # a normal project save from another tab never overwrites the links
    eng.save_project({"links": [], "title": "x"})
    assert eng.load_project()["links"][0]["id"] == "abcd1234"
    res = eng.save_links([])
    assert ("DELETE", "/core/api/config/automation/config/ajnetweb_link_abcd1234", None) in eng.client.calls
    assert eng.load_project()["links"] == []


def test_replace_device_rewrites_links(eng):
    eng.save_links([{"id": "abcd1234", "source": "switch.hall", "targets": ["light.dim"]}])
    assert eng.replace_in_links("light.dim", "switch.x")["ok"] is False      # different kind
    res = eng.replace_in_links("light.dim", "light.new_dimmer")
    assert res["ok"] and res["changed"] == 1
    assert eng.load_project()["links"][0]["targets"] == ["light.new_dimmer"]
