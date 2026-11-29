"""CCTV: channels as HA camera entities for panels (INTEGRATION.md C12)."""

import pytest


class FakeHA:
    def __init__(self, offline=()):
        self.entries, self.flows, self.devices, self.offline, self.n = {}, {}, [], set(offline), 0
        self.areas = [{"area_id": "majlis", "name": "Majlis"}, {"area_id": "living_room", "name": "Living room"},
                      {"area_id": "gate", "name": "Gate"}]

    def rest(self, method, path, body):
        if method == "GET" and path.startswith("/config/config_entries/entry"):
            return [{"entry_id": e, "domain": "mjpeg"} for e in self.entries]
        if method == "POST" and path == "/config/config_entries/flow":
            self.n += 1
            self.flows[f"f{self.n}"] = body
            return {"flow_id": f"f{self.n}", "type": "form", "step_id": "user"}
        if method == "POST" and path.startswith("/config/config_entries/flow/"):
            fid = path.rsplit("/", 1)[1]
            uid = body["mjpeg_url"].rsplit("/", 1)[1]
            assert body["password"] == "" and body["mjpeg_url"].startswith("http://127.0.0.1:8098/api/mjpeg/")
            if uid in self.offline:
                return {"type": "form", "errors": {"base": "cannot_connect"}}
            eid = f"e{len(self.entries) + 1}_{uid}"
            self.entries[eid] = body
            self.devices.append({"id": f"d_{eid}", "config_entries": [eid], "area_id": None})
            self.flows.pop(fid, None)
            return {"type": "create_entry", "result": {"entry_id": eid}}
        if method == "DELETE" and path.startswith("/config/config_entries/flow/"):
            self.flows.pop(path.rsplit("/", 1)[1], None)
            return {}
        if method == "DELETE" and path.startswith("/config/config_entries/entry/"):
            self.entries.pop(path.rsplit("/", 1)[1], None)
            return {"require_restart": False}
        raise AssertionError((method, path))

    def ws(self, command, **p):
        if command == "config/device_registry/list":
            return self.devices
        if command == "config/area_registry/list":
            return self.areas
        if command == "config/device_registry/update":
            next(d for d in self.devices if d["id"] == p["device_id"])["area_id"] = p["area_id"]
            return {}
        raise AssertionError(command)


@pytest.fixture
def hc(load_addon_module):
    return load_addon_module("ajnetweb_cctv", "ha_cameras")


CHS = [{"unique_id": "dev1_1", "name": "Majlis Cam"}, {"unique_id": "dev1_2", "name": "Living Room PTZ"},
       {"unique_id": "dev1_3", "name": "Back yard"}]


def test_creates_one_entity_per_channel_with_area(hc, tmp_path):
    ha, st = FakeHA(), str(tmp_path / "s.json")
    state = hc.sync(CHS, True, ha.rest, ha.ws, 8098, st)
    assert set(state) == {"dev1_1", "dev1_2", "dev1_3"} and len(ha.entries) == 3
    areas = {d["config_entries"][0].split("_", 1)[1]: d["area_id"] for d in ha.devices}
    assert areas == {"dev1_1": "majlis", "dev1_2": "living_room", "dev1_3": None}
    assert all(not b["username"] and not b["password"] for b in ha.entries.values())
    hc.sync(CHS, True, ha.rest, ha.ws, 8098, st)                     # idempotent
    assert len(ha.entries) == 3 and not ha.flows


def test_installer_area_wins_and_offline_channel_retries(hc, tmp_path):
    ha, st = FakeHA(offline={"dev1_2"}), str(tmp_path / "s.json")
    state = hc.sync(CHS, True, ha.rest, ha.ws, 8098, st)
    assert "dev1_2" not in state and not ha.flows                    # abandoned flow cleaned up
    ha.offline.clear()
    assert "dev1_2" in hc.sync(CHS, True, ha.rest, ha.ws, 8098, st)


def test_removed_channels_option_off_and_deleted_in_ha(hc, tmp_path):
    ha, st = FakeHA(), str(tmp_path / "s.json")
    hc.sync(CHS, True, ha.rest, ha.ws, 8098, st)
    state = hc.sync(CHS[:2], True, ha.rest, ha.ws, 8098, st)          # channel 3 removed in the studio
    assert set(state) == {"dev1_1", "dev1_2"} and len(ha.entries) == 2
    ha.entries.pop(state["dev1_1"])                                   # installer deleted one in HA
    state = hc.sync(CHS[:2], True, ha.rest, ha.ws, 8098, st)
    assert len(ha.entries) == 2                                       # re-created once
    ha.entries["foreign"] = {"mjpeg_url": "http://other/cam"}         # someone else's MJPEG camera
    assert hc.sync(CHS, False, ha.rest, ha.ws, 8098, st) == {}        # option off: ours removed ...
    assert list(ha.entries) == ["foreign"]                            # ... never anything else


def test_bad_ids_skipped_and_arabic_area_names(hc):
    assert hc.desired([{"unique_id": "../x", "name": "a"}, {"unique_id": "d_1", "name": "b"}], 8098) == {
        "d_1": {"name": "b", "mjpeg_url": "http://127.0.0.1:8098/api/mjpeg/d_1",
                "still_image_url": "http://127.0.0.1:8098/api/snapshot/d_1"}}
    assert hc.match_area("كاميرا المجلس", [{"area_id": "majlis", "name": "المجلس"}]) == "majlis"
    assert hc.match_area("Gatehouse", [{"area_id": "gate", "name": "Gate"}]) is None   # whole words only
