"""One Home Assistant camera per smart station: created once through the Generic Camera flow, no logins in it."""
import pytest


@pytest.fixture
def cam(load_addon_module):
    return load_addon_module("ajnetweb_intercom", "ha_camera")


class FakeHA:
    def __init__(self, sections=True, refuse=False):
        self.entries, self.calls, self.ws_calls = [], [], []
        self.sections, self.refuse = sections, refuse
        self.reg = []

    def rest(self, method, path, body=None, timeout=6):
        self.calls.append((method, path, body))
        if method == "GET" and path.startswith("/config/config_entries/entry"):
            return list(self.entries)
        if method == "POST" and path == "/config/config_entries/flow":
            return {"flow_id": "f1", "step_id": "user", "type": "form"}
        if method == "POST" and path == "/config/config_entries/flow/f1":
            if "confirmed_ok" in body:
                self.entries.append({"entry_id": "e1", "domain": "generic"})
                self.reg.append({"entity_id": "camera.127_0_0_1", "config_entry_id": "e1"})
                return {"type": "create_entry", "result": {"entry_id": "e1"}}
            if self.refuse:
                return {"type": "form", "step_id": "user", "errors": {"base": "stream_io_error"}}
            if "advanced" in body and not self.sections:
                return None                                   # older HA: 400 malformed
            return {"type": "form", "step_id": "user_confirm"}
        return {}

    def ws(self, command, **params):
        self.ws_calls.append((command, params))
        if command == "config/entity_registry/list":
            return list(self.reg)
        return {}


@pytest.mark.parametrize("sections", [True, False])
def test_creates_camera_once_without_logins(cam, tmp_path, sections):
    ha = FakeHA(sections=sections)
    c = cam.Cameras(ha.rest, ha.ws, 8091, store=str(tmp_path / "c.json"))
    dev = {"id": "door_1", "name": "Gate", "host": "192.0.2.9", "password": "webpw", "username": "admin"}
    assert c.ensure(dev, "ajn_door_1") == "camera.ajnetweb_door_1"
    step = next(b for m, p, b in ha.calls if p == "/config/config_entries/flow/f1" and b and "stream_source" in b)
    assert step["stream_source"] == "rtsp://127.0.0.1:18554/ajn_door_1"
    assert step["still_image_url"] == "http://127.0.0.1:8091/api/snapshot?station_id=door_1"
    assert "webpw" not in str(ha.calls) + str(ha.ws_calls) and "192.0.2.9" not in str(ha.calls)
    upd = [p for cmd, p in ha.ws_calls if cmd == "config/entity_registry/update"]
    assert upd and upd[0]["new_entity_id"] == "camera.ajnetweb_door_1" and upd[0]["name"] == "Gate"
    n = len(ha.calls)
    assert c.ensure(dev, "ajn_door_1") == "camera.ajnetweb_door_1"        # second time: nothing new
    assert not any(p == "/config/config_entries/flow" for _, p, _ in ha.calls[n:])
    assert c.known() == {"door_1": "camera.ajnetweb_door_1"}


def test_removed_camera_is_not_created_again(cam, tmp_path):
    ha = FakeHA()
    c = cam.Cameras(ha.rest, ha.ws, 8091, store=str(tmp_path / "c.json"))
    dev = {"id": "door_1", "name": "Gate"}
    c.ensure(dev, "ajn_door_1")
    ha.entries.clear()                                         # the user deleted it in HA
    assert c.ensure(dev, "ajn_door_1") is None
    assert c.ensure(dev, "ajn_door_1") is None
    assert sum(1 for _, p, _ in ha.calls if p == "/config/config_entries/flow") == 1
    assert c.known() == {}


def test_refused_flow_is_cancelled_and_reported(cam, tmp_path):
    ha = FakeHA(refuse=True)
    c = cam.Cameras(ha.rest, ha.ws, 8091, store=str(tmp_path / "c.json"))
    with pytest.raises(cam.CameraSetupError, match="stream_io_error"):
        c.ensure({"id": "door_1"}, "ajn_door_1")
    assert ("DELETE", "/config/config_entries/flow/f1", None) in ha.calls
    assert c.known() == {}


def test_ha_not_reachable_tries_later(cam, tmp_path):
    c = cam.Cameras(lambda *a, **k: None, lambda *a, **k: None, 8091, store=str(tmp_path / "c.json"))
    assert c.ensure({"id": "door_1"}, "ajn_door_1") is None
    assert c.load() == {}


def test_doorbell_sensor_lists_station_cameras(load_addon_module):
    db = load_addon_module("ajnetweb_intercom", "doorbell")
    body = db.sensor_payload({}, False, cameras=[{"station": "door_1", "name": "Gate", "camera": "camera.ajnetweb_door_1"},
                                                 {"station": "x", "camera": "rtsp://admin:pw@192.0.2.9/"}])
    assert body["attributes"]["cameras"] == [{"station": "door_1", "name": "Gate", "camera": "camera.ajnetweb_door_1"}]
    assert db.sensor_payload({}, False)["attributes"]["cameras"] == []
