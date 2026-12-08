"""Intercom 1.10.0: door calls for wall panels and door stations of any brand (INTEGRATION.md C13)."""

import json
import os
import threading
import urllib.error
import urllib.request

import pytest


# ------------------------------------------------------------------ generic door stations
@pytest.fixture
def gen(load_addon_module):
    return load_addon_module("ajnetweb_intercom", "intercom_generic")


def test_generic_settings_move_passwords_out_of_addresses(gen):
    out, err = gen.clean_settings({"rtsp_url": "rtsp://admin:s3cr%40t@192.168.8.60:554/live",  # secret-scan: allow (fake test login)
                                   "snapshot_url": "http://192.168.8.60/snap.jpg",
                                   "door_1_action": "POST http://cam:pw@192.168.8.60/relay?n=1",
                                   "door_2_action": "lock.side_gate", "ring_entity": "event.front_door_ding",
                                   "camera_entity": "camera.front"})
    assert err is None
    f = out["fields"]
    assert f["rtsp_url"] == "rtsp://192.168.8.60:554/live" and out["username"] == "admin"
    assert out["password"] == "s3cr@t"
    assert f["door_1_action"] == "POST http://192.168.8.60/relay?n=1" and f["door_2_action"] == "lock.side_gate"
    assert "pw" not in json.dumps(f) and "s3cr" not in json.dumps(f)


@pytest.mark.parametrize("bad", [
    {"rtsp_url": ""}, {"rtsp_url": "http://x/live"}, {"rtsp_url": "rtsp://x/a b"},
    {"rtsp_url": "rtsp://x/l", "door_1_action": "light.porch"},
    {"rtsp_url": "rtsp://x/l", "ring_entity": "switch.bell"},
    {"rtsp_url": "rtsp://x/l", "snapshot_url": "ftp://x/s.jpg"},
])
def test_generic_settings_refuse_bad_values(gen, bad):
    assert gen.clean_settings(bad)[1]


def test_ring_detection(gen):
    assert gen.is_ring("event.door_ding", "2026-11-29T10:00:00", "2026-11-29T10:05:00")
    assert not gen.is_ring("event.door_ding", "x", "unavailable")
    assert gen.is_ring("binary_sensor.bell", "off", "on")
    assert not gen.is_ring("binary_sensor.bell", "on", "on") and not gen.is_ring("binary_sensor.bell", "on", "off")


class FakeHA:
    def __init__(self):
        self.calls = []

    def call_service(self, domain, service, entity_id):
        self.calls.append((domain, service, entity_id))
        return True

    def camera_image(self, entity_id):
        return b"\xff\xd8" + b"0" * 2000

    def watch_entity(self, entity_id, callback):
        callback("off", "on")
        callback("on", "off")


def test_generic_client(gen):
    ha = FakeHA()
    cl = gen.GenericIntercomClient({"rtsp_url": "rtsp://192.168.8.60/live", "username": "admin",
                                    "password": "p@ss", "door_1_action": "lock.gate",
                                    "door_2_action": "input_button.relay2", "camera_entity": "camera.front",
                                    "ring_entity": "binary_sensor.bell"}, ha=ha)
    assert cl.get_rtsp_url() == "rtsp://admin:p%40ss@192.168.8.60/live" and cl.can_talk()  # secret-scan: allow (fake test login)
    assert cl.unlock_door(1) and cl.unlock_door(2)
    assert ha.calls == [("lock", "unlock", "lock.gate"), ("input_button", "press", "input_button.relay2")]
    assert cl.get_snapshot().startswith(b"\xff\xd8")
    assert cl.call_action("answer") is True                     # no call control configured: nothing to do
    rings = []
    cl.listen_ring(rings.append)
    assert rings == [{"event": "ring", "source": "binary_sensor.bell"}]


# ------------------------------------------------------------------ call state + every brand
@pytest.fixture
def dc(load_addon_module):
    return load_addon_module("ajnetweb_intercom", "door_call")


def test_call_state(dc):
    c = dc.next_state(dc.idle(), "ring", station="Main gate")
    assert c["state"] == "ringing" and c["station"] == "Main gate"
    a = dc.next_state(c, "answer", by="Majlis panel")
    assert a["state"] == "answered" and a["by"] == "Majlis panel" and a["station"] == "Main gate"
    assert dc.next_state(a, "answer", by="Kitchen") == a        # first answer keeps the call
    assert dc.next_state(a, "hangup") == dc.idle() == dc.next_state(c, "reject")


def test_station_call_for_each_brand(dc):
    class Hik:
        sent = []

        def call_signal(self, cmd):
            self.sent.append(cmd)
            return True

    class Dahua:
        hung = 0

        def hang_up(self):
            Dahua.hung += 1
            return True

    hik = Hik()
    assert dc.station_call(hik, "hikvision", "answer") and dc.station_call(hik, "hikvision", "hangup")
    assert hik.sent == ["answer", "hangUp"]
    assert dc.station_call(Dahua(), "dahua", "answer") and Dahua.hung == 0
    assert dc.station_call(Dahua(), "dahua", "reject") and Dahua.hung == 1
    assert dc.station_call(object(), "other", "hangup") is True and dc.station_call(None, "x", "answer") is False


def test_call_buttons(dc, load_addon_module):
    ev = {"domain": "input_button", "service": "press",
          "service_data": {"entity_id": ["input_button.ajnetweb_call_answer"]}}
    assert dc.pressed_call_actions(ev) == ["answer"]
    assert dc.pressed_call_actions(dict(ev, service="reload")) == []
    bell = load_addon_module("ajnetweb_intercom", "doorbell")
    attrs = bell.sensor_payload({}, False)["attributes"]
    assert attrs["call"]["state"] == "idle"
    assert attrs["call_buttons"] == {a: f"input_button.{o}" for a, o in dc.CALL_BUTTONS.items()}


# ------------------------------------------------------------------ panel route rules
@pytest.fixture
def pa(load_addon_module):
    return load_addon_module("ajnetweb_intercom", "panel_api")


def test_token_cache_and_lockout(pa):
    now = [0.0]
    seen = []

    def verify(tok):
        seen.append(tok)
        return {"id": "u1", "name": "Majlis", "is_admin": False} if tok == "good" * 10 else None

    auth = pa.PanelAuth(verify, clock=lambda: now[0])
    assert auth.check("Bearer " + "good" * 10, "10.0.0.5")[1] == 200
    assert auth.check("Bearer " + "good" * 10, "10.0.0.5")[0]["name"] == "Majlis" and len(seen) == 1   # cached
    assert auth.check("", "10.0.0.5") == (None, 401) and auth.check("Basic abc", "10.0.0.5") == (None, 401)
    for i in range(pa.MAX_FAILS):
        assert auth.check(f"Bearer wrong-token-number-{i:04d}", "10.0.0.9")[1] == 401
    assert auth.check("Bearer " + "good" * 10, "10.0.0.9")[1] == 429                   # this address waits
    assert auth.check("Bearer " + "good" * 10, "10.0.0.5")[1] == 200                   # others are fine
    now[0] = pa.TOKEN_TTL + 1
    auth.check("Bearer " + "good" * 10, "10.0.0.5")
    assert seen.count("good" * 10) == 2                                                 # asked HA again


def test_permissions(pa):
    users = {"u1": {"areas": ["majlis"], "features": {"door_station": True, "open_doors": [2], "intercom": False}},
             "kids": {"features": {"door_station": False}}}
    assert pa.permissions({"id": "u1", "name": "x"}, users, [1, 2]) == {
        "door_station": True, "intercom": False, "open_doors": [2]}
    assert pa.permissions({"id": "zz", "name": "Kids"}, users, [1, 2]) == {           # matched by display name
        "door_station": False, "intercom": True, "open_doors": []}
    assert pa.permissions({"id": "new", "name": "n"}, users, [1]) == {                # no rule = defaults
        "door_station": True, "intercom": True, "open_doors": [1]}
    assert pa.permissions({"id": "kids", "name": "a", "is_admin": True}, users, [1, 2])["open_doors"] == [1, 2]


def test_panels_only_get_their_events(pa):
    allow = {"door_station": True, "intercom": True}
    me = "panel_u1"
    assert pa.event_for_panel({"event": "card_swiped", "card_no": "123456"}, me, allow, {}) is None
    ring = pa.event_for_panel({"event": "ring", "station": "Gate", "snapshot_url": "api/x", "card_no": "1"},
                              me, allow, {})
    assert ring == {"event": "ring", "station": "Gate", "station_id": None, "snapshot": None}
    assert pa.event_for_panel({"event": "ring"}, me, {"door_station": False, "intercom": True}, {}) is None
    offer = {"event": "intercom_incoming_call", "call_id": "c1", "from_id": "panel_u2", "to_id": me,
             "sdp_offer": "v=0", "ip": "10.0.0.2"}
    assert pa.event_for_panel(offer, me, allow, {})["sdp_offer"] == "v=0"
    assert "ip" not in pa.event_for_panel(offer, me, allow, {})
    assert pa.event_for_panel(dict(offer, to_id="panel_u3"), me, allow, {}) is None     # someone else's call
    calls = {"c1": {"from_id": "panel_u2", "to_id": me}}
    assert pa.event_for_panel({"event": "intercom_call_ended", "call_id": "c1"}, me, allow, calls)
    assert pa.event_for_panel({"event": "intercom_call_ended", "call_id": "c9"}, me, allow, calls) is None
    disp = pa.event_for_panel({"event": "intercom_display_updated",
                               "displays": [{"id": "d", "name": "Majlis", "ip": "10.0.0.7"}]}, me, allow, {})
    assert "ip" not in disp["displays"][0]
    assert pa.other_side(calls["c1"], me) == "panel_u2" and pa.other_side(calls["c1"], "panel_x") is None


# ------------------------------------------------------------------ the real server over HTTP
@pytest.fixture
def server(load_addon_module, monkeypatch, tmp_path):
    real_makedirs = os.makedirs                      # the server creates /data/intercom on import (CI has no /data)
    monkeypatch.setattr(os, "makedirs", lambda p, *a, **k: real_makedirs(
        str(tmp_path / str(p).lstrip("/")) if str(p).startswith("/data") else p, *a, **k))
    srv = load_addon_module("ajnetweb_intercom", "server")
    monkeypatch.setattr(os, "makedirs", real_makedirs)
    users = {"t" * 40: {"id": "u1", "name": "Majlis panel", "is_admin": False},
             "k" * 40: {"id": "u2", "name": "Kids panel", "is_admin": False}}
    monkeypatch.setattr(srv, "PANEL_AUTH", srv.panel_api.PanelAuth(users.get))
    monkeypatch.setattr(srv, "room_access_users", lambda: {"u2": {"features": {"door_station": False,
                                                                                "intercom": False}}})
    monkeypatch.setattr(srv, "ALLOWED_CLIENTS", set())          # every caller counts as "on the LAN"
    monkeypatch.setattr(srv.LICENSE, "allowed", lambda: True)
    opened = []
    monkeypatch.setattr(srv, "unlock_from_ha", lambda door, source: opened.append((door, source)) or True)
    monkeypatch.setattr(srv, "publish_doorbell", lambda *a, **k: None)
    monkeypatch.setattr(srv, "go2rtc_base", lambda: None)
    httpd = srv.ThreadedHTTPServer(("127.0.0.1", 0), srv.IntercomRequestHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield srv, f"http://127.0.0.1:{httpd.server_address[1]}", opened
    httpd.shutdown()


def call(base, path, token=None, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, (json.loads(e.read() or b"{}") if e.headers.get("Content-Type", "").startswith(
            "application/json") else {})


def test_lan_stays_closed_but_panels_with_a_token_get_in(server):
    srv, base, opened = server
    assert call(base, "/api/status")[0] == 403                  # the Studio API is still closed to the LAN
    assert call(base, "/api/unlock", body={"door": 1})[0] == 403
    assert call(base, "/api/panel/info")[0] == 401               # no token
    assert call(base, "/api/panel/info", "x" * 40)[0] == 401     # token HA does not know
    st, info = call(base, "/api/panel/info", "t" * 40)
    assert st == 200 and info["user"]["name"] == "Majlis panel" and info["display_id"] == "panel_u1"
    assert info["allow"] == {"door_station": True, "intercom": True, "open_doors": [1]}
    assert "password" not in json.dumps(info) and "rtsp" not in json.dumps(info)
    assert call(base, "/api/panel/door/open", "t" * 40, {"door": 1}) == (200, {"ok": True, "door": 1})
    assert call(base, "/api/panel/door/open", "t" * 40, {"door": 2})[0] == 403    # door 2 has no name here
    assert opened == [(1, "panel Majlis panel")]


def test_room_access_limits_a_panel(server):
    _, base, opened = server
    assert call(base, "/api/panel/door/open", "k" * 40, {"door": 1})[0] == 403
    assert call(base, "/api/panel/door/call", "k" * 40, {"action": "answer"})[0] == 403
    assert call(base, "/api/panel/intercom/displays", "k" * 40)[0] == 403
    assert opened == []


def test_door_call_answer_and_hangup(server):
    srv, base, _ = server
    srv.set_door_call(srv.door_call.next_state(srv.door_call.idle(), "ring", station="Main gate"))
    st, res = call(base, "/api/panel/door/call", "t" * 40, {"action": "answer"})
    assert st == 200 and res["call"]["state"] == "answered" and res["call"]["by"] == "Majlis panel"
    assert call(base, "/api/panel/door/call", "t" * 40, {"action": "dance"})[0] == 400
    assert call(base, "/api/panel/door/call", "t" * 40, {"action": "hangup"})[1]["call"]["state"] == "idle"


def test_room_call_between_two_panels(server):
    srv, base, _ = server
    with srv._state_lock:
        srv._connected_displays["panel_u3"] = {"id": "panel_u3", "name": "Kitchen", "device_type": "ajpanel",
                                               "status": "available", "last_seen": 9e18}
    st, res = call(base, "/api/panel/intercom/call", "t" * 40, {"to_id": "panel_u3", "sdp_offer": "v=0"})
    assert st == 200
    cid = res["call_id"]
    assert srv._active_intercom_calls[cid]["from_id"] == "panel_u1"       # caller id comes from the token
    assert call(base, "/api/panel/intercom/answer", "t" * 40, {"call_id": cid})[0] == 403   # caller can't answer
    assert call(base, "/api/panel/intercom/call", "t" * 40, {"to_id": "panel_nobody"})[0] == 404
    assert call(base, "/api/panel/intercom/hangup", "t" * 40, {"call_id": cid})[1]["status"] == "ended"
    assert cid not in srv._active_intercom_calls


def test_event_stream_sends_only_what_the_panel_may_see(server):
    import http.client
    import time
    srv, base, _ = server
    conn = http.client.HTTPConnection(base[7:], timeout=5)
    conn.request("GET", "/api/panel/events", headers={"Authorization": "Bearer " + "t" * 40})
    resp = conn.getresponse()
    assert resp.status == 200

    def next_event():
        while True:
            line = resp.fp.readline().decode().strip()
            if line.startswith("data: "):
                return json.loads(line[6:])

    hello = next_event()
    assert hello["event"] == "hello" and hello["display_id"] == "panel_u1"
    for _ in range(50):                                          # listed as a callable display while connected
        if "panel_u1" in srv._connected_displays:
            break
        time.sleep(0.02)
    assert srv._connected_displays["panel_u1"]["device_type"] == "ajpanel"
    srv.broadcast_sse({"event": "card_swiped", "card_no": "998877"})
    srv.broadcast_sse({"event": "intercom_incoming_call", "call_id": "x", "to_id": "panel_other", "sdp_offer": "s"})
    srv.broadcast_sse({"event": "ring", "station": "Main gate", "card_no": "1"})
    ev = next_event()
    while ev["event"] == "intercom_display_updated":            # its own arrival in the display list
        assert all("ip" not in d for d in ev["displays"])
        ev = next_event()
    assert ev == {"event": "ring", "station": "Main gate", "station_id": None, "snapshot": None}
    conn.close()


@pytest.mark.parametrize("sensor,expected", [
    ({"state": "on", "attributes": {"url": "https://k3x9.lan.example.net"}}, "https://k3x9.lan.example.net"),
    ({"state": "on", "attributes": {"url": "https://k3x9.lan.example.net:8443"}}, "https://k3x9.lan.example.net:8443"),
    ({"state": "off", "attributes": {"url": "https://k3x9.lan.example.net"}}, None),
    ({"state": "on", "attributes": {"url": "javascript:alert(1)"}}, None),
    ({"state": "on", "attributes": {"url": "http://k3x9.lan.example.net"}}, None),
    ({"state": "on", "attributes": {"url": "https://x.example.net/\"><script>"}}, None),
    (None, None),
])
def test_secure_home_address_for_the_talk_hint(load_addon_module, monkeypatch, tmp_path, sensor, expected):
    real_makedirs = os.makedirs                      # CI has no /data
    monkeypatch.setattr(os, "makedirs", lambda p, *a, **k: real_makedirs(
        str(tmp_path / str(p).lstrip("/")) if str(p).startswith("/data") else p, *a, **k))
    srv = load_addon_module("ajnetweb_intercom", "server")
    monkeypatch.setattr(os, "makedirs", real_makedirs)
    monkeypatch.setattr(srv, "_ha_rest", lambda method, path, *a, **k: sensor)
    assert srv.local_https_url() == expected
