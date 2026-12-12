"""Room Access: per-panel features in sensor.ajnetweb_room_access (INTEGRATION.md C2 addition, O12)."""

import pytest


@pytest.fixture
def feats(load_addon_module):
    return load_addon_module("ajnetweb_sharing", "panel_features")


def test_clean_keeps_only_valid_values(feats):
    raw = {"cameras": ["camera.gate", "camera.gate", "camera.BAD", "sensor.x", 5], "door_station": True,
           "open_doors": [1, 2, 3, "1", True], "intercom": "yes", "notifications": "rooms", "pin": "1234"}
    assert feats.clean(raw) == {"cameras": ["camera.gate"], "door_station": True, "open_doors": [1, 2],
                                "notifications": "rooms"}
    assert feats.clean({"cameras": "all", "intercom": False, "open_doors": []}) == {
        "cameras": "all", "intercom": False, "open_doors": []}
    assert feats.clean({"cameras": "everything", "notifications": "some"}) == {}
    assert feats.clean("junk") == {} and feats.clean(None) == {}


def test_user_entry_shapes(feats):
    assert feats.user_entry([], None, {}) is None                                  # whole home, defaults
    assert feats.user_entry(["majlis"], "majlis", {}) == {"areas": ["majlis"], "home": "majlis"}
    assert feats.user_entry([], None, {"cameras": "none"}) == {"features": {"cameras": "none"}}   # no "areas" key


@pytest.fixture
def server(load_addon_module, monkeypatch, tmp_path):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "test")
    import os
    real_makedirs = os.makedirs                      # the server creates /data/sharing on import (CI has no /data)
    monkeypatch.setattr(os, "makedirs", lambda p, *a, **k: real_makedirs(
        str(tmp_path / str(p).lstrip("/")) if str(p).startswith("/data") else p, *a, **k))
    srv = load_addon_module("ajnetweb_sharing", "server")
    monkeypatch.setattr(os, "makedirs", real_makedirs)
    monkeypatch.setattr(srv, "refresh_ha_metadata", lambda force=False: None)
    monkeypatch.setattr(srv, "_ha_cache", {
        "users": [{"id": "u_panel", "is_admin": False}, {"id": "u_kid", "is_admin": False},
                  {"id": "u_admin", "is_admin": True}, {"id": "u_plain", "is_admin": False}],
        "areas": [{"area_id": "majlis"}, {"area_id": "kitchen"}], "states": {}, "last_fetched": 1e18,
        "complete": True})
    sent = {}
    monkeypatch.setattr(srv, "ha_rest_call", lambda path, method="GET", data=None: sent.update(path=path, data=data) or {})
    return srv, sent


def test_publish_adds_features_without_breaking_rooms(server, monkeypatch):
    srv, sent = server
    monkeypatch.setattr(srv, "load_user_permissions", lambda: {
        "u_panel": {"allowed_areas": ["majlis"], "home_area": "majlis",
                    "features": {"cameras": "rooms", "open_doors": [1], "door_station": True}},
        "u_kid": {"allowed_areas": [], "features": {"cameras": "none", "notifications": "none"}},
        "u_admin": {"allowed_areas": ["kitchen"], "features": {"cameras": "none"}},
        "u_plain": {"allowed_areas": ["gone_area"]}})
    res = srv.publish_room_access()
    users = sent["data"]["attributes"]["users"]
    assert users == {
        "u_panel": {"areas": ["majlis"], "home": "majlis",
                    "features": {"cameras": "rooms", "door_station": True, "open_doors": [1]}},
        "u_kid": {"features": {"cameras": "none", "notifications": "none"}}}   # whole home, but no cameras
    assert res["restricted_users"] == 2 and sent["data"]["state"] == "2"


def test_failed_ha_call_never_lifts_room_limits(server, monkeypatch):
    """Integration check 2026-12-08 #1: HA not answering must not publish users={} (= whole home for everyone)."""
    srv, sent = server
    monkeypatch.setattr(srv, "load_user_permissions", lambda: {"u_panel": {"allowed_areas": ["majlis"]}})
    srv._ha_cache["complete"] = False                         # users/areas never read (start-up, HA restarting)
    res = srv.publish_room_access()
    assert res["ok"] is False and "data" not in sent


def test_refresh_keeps_last_known_users_and_areas(load_addon_module, monkeypatch, tmp_path):
    import os
    monkeypatch.setenv("SUPERVISOR_TOKEN", "test")
    real_makedirs = os.makedirs
    monkeypatch.setattr(os, "makedirs", lambda p, *a, **k: real_makedirs(
        str(tmp_path / str(p).lstrip("/")) if str(p).startswith("/data") else p, *a, **k))
    srv = load_addon_module("ajnetweb_sharing", "server")
    monkeypatch.setattr(os, "makedirs", real_makedirs)
    good = {"config/area_registry/list": [{"area_id": "majlis"}], "config/device_registry/list": [],
            "config/entity_registry/list": [], "config/auth/list": [{"id": "u1", "group_ids": []}]}
    monkeypatch.setattr(srv, "ha_ws_call", lambda t, *a, **k: good.get(t))
    monkeypatch.setattr(srv, "ha_rest_call", lambda *a, **k: [])
    monkeypatch.setattr(srv, "_ha_cache", {"last_fetched": 0})
    srv.refresh_ha_metadata(force=True)
    assert srv._ha_cache["complete"] and srv._ha_cache["users"][0]["id"] == "u1"
    monkeypatch.setattr(srv, "ha_ws_call", lambda t, *a, **k: None)          # Home Assistant restarting
    monkeypatch.setattr(srv, "ha_rest_call", lambda *a, **k: None)
    srv.refresh_ha_metadata(force=True)
    assert srv._ha_cache["users"][0]["id"] == "u1" and srv._ha_cache["areas"] == [{"area_id": "majlis"}]
    assert srv._ha_cache["complete"]


def test_scenes_feature(feats):
    """O19: scenes per panel/user - rooms | all | [scene / script ids]; anything else is dropped."""
    assert feats.clean({"scenes": "all"}) == {"scenes": "all"}
    assert feats.clean({"scenes": "rooms"}) == {"scenes": "rooms"}
    assert feats.clean({"scenes": "none"}) == {}
    assert feats.clean({"scenes": ["scene.good_night", "script.movie", "automation.x", "scene.good_night", 3]}) == \
        {"scenes": ["scene.good_night", "script.movie"]}
    assert feats.clean({"scenes": []}) == {"scenes": []}
