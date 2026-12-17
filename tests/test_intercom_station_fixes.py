"""Intercom 1.11.0: brand auto-detection, card capture, own go2rtc config."""
import os

import pytest


@pytest.fixture
def srv(load_addon_module, monkeypatch, tmp_path):
    real = os.makedirs
    monkeypatch.setattr(os, "makedirs", lambda p, *a, **k: real(
        str(tmp_path / str(p).lstrip("/")) if str(p).startswith("/data") else p, *a, **k))
    m = load_addon_module("ajnetweb_intercom", "server")
    monkeypatch.setattr(os, "makedirs", real)
    monkeypatch.setattr(m.SmartStationClient, "probe", staticmethod(lambda *a, **k: False))
    return m


class _Fake:
    def __init__(self, *a, serial="Unknown", model="Unknown Intercom", **k):
        self.serial, self.model = serial, model

    def get_device_info(self):
        return {"serial": self.serial, "model": self.model}


def test_wrong_password_hikvision_is_not_called_dahua(srv, monkeypatch):
    monkeypatch.setattr(srv, "HikvisionIntercomClient", lambda *a, **k: _Fake())
    monkeypatch.setattr(srv, "DahuaIntercomClient", lambda *a, **k: _Fake(model="VTO Door Station"))
    _, brand = srv._connect_door_station({"host": "192.0.2.5", "brand": "auto", "name": "Hikvision DS-KV9503-WBE1"})
    assert brand == "hikvision"
    # unknown station, Dahua answers only with placeholders -> not a Dahua either, and no blind Hikvision guess
    # (it filled the log with alertStream 401 every few seconds)
    client, brand = srv._connect_door_station({"host": "192.0.2.6", "brand": "auto", "name": "Onvif H26B"})
    assert client is None and brand is None


def test_real_dahua_still_detected(srv, monkeypatch):
    monkeypatch.setattr(srv, "HikvisionIntercomClient", lambda *a, **k: _Fake())
    monkeypatch.setattr(srv, "DahuaIntercomClient", lambda *a, **k: _Fake(serial="7G0ABC123", model="VTO2202F"))
    _, brand = srv._connect_door_station({"host": "192.0.2.7", "brand": "auto", "name": "Door"})
    assert brand == "dahua"


def test_card_capture_reports_the_card(srv, monkeypatch):
    sent = []
    monkeypatch.setattr(srv, "broadcast_sse", sent.append)

    class C:
        calls = 0

        def capture_card(self, timeout=20):
            C.calls += 1
            return None if C.calls == 1 else "1234567890"
    srv._card_enroll_active = True
    srv._card_capture_worker(C(), seconds=5)
    assert {"event": "card_swiped", "card_no": "1234567890", "source": "enroll"} in sent
    assert sent[-1] == {"event": "card_enroll_stopped"} and srv._card_enroll_active is False


def test_card_capture_falls_back_to_issue_mode(srv, monkeypatch):
    monkeypatch.setattr(srv, "broadcast_sse", lambda e: None)
    modes = []

    class Old:
        def capture_card(self, timeout=20):
            raise NotImplementedError("HTTP 404")

        def set_issue_cards_mode(self, on):
            modes.append(on)
            srv._card_enroll_active = False if not on else srv._card_enroll_active
            return True
    srv._card_enroll_active = True
    monkeypatch.setattr(srv.time, "sleep", lambda s: setattr(srv, "_card_enroll_active", False))
    srv._card_capture_worker(Old(), seconds=5)
    assert modes == [True, False]


def test_own_go2rtc_config(srv, tmp_path, monkeypatch):
    (tmp_path / "ajnetweb").mkdir()
    (tmp_path / "ajnetweb" / "web_rtc.yaml").write_text(
        'ice_servers:\n  - url:\n      - "turn:t.example.net:3478?transport=udp"\n'
        '    username: "123:site"\n    credential: "a/b+c="\n')
    monkeypatch.setattr(srv, "HA_CONFIG_DIR", str(tmp_path))
    cfg = srv.go2rtc_config_text()
    assert 'listen: "127.0.0.1:11985"' in cfg and f'password: "{srv._go2rtc["password"]}"' in cfg
    assert 'srtp:\n  listen: ""' in cfg and 'rtsp:\n  listen: "127.0.0.1:18554"' in cfg  # local only, no clash
    assert '"turn:t.example.net:3478?transport=udp"' in cfg and 'credential: "a/b+c="' in cfg


def test_secure_smart_station_reports_each_step(srv, monkeypatch):
    class Client:
        brand = "smartstation"

        def secure(self, name, account, my_ip, mqtt):
            assert account["password"] and my_ip == "192.0.2.5" and mqtt == {"username": "door", "password": "mq"}
            return [{"step": "Sign in to the station", "ok": True, "detail": ""}]

        def guess_entities(self, states, name):
            return {"door_1_action": "lock.aj_gate_gate"}

    dev = {"id": "door_9", "name": "Gate", "host": "192.0.2.9", "brand": "smartstation"}
    saved = {}
    monkeypatch.setattr(srv, "resolve_door_station", lambda sid: (Client(), "smartstation", dev))
    monkeypatch.setattr(srv.sip_station, "local_ip_towards", lambda h: "192.0.2.5")
    monkeypatch.setattr(srv.sip_station, "account_for", lambda sid: {"username": "ajn1", "password": "pw"})
    monkeypatch.setattr(srv.sip_station, "port_open", lambda h, p, timeout=2.0: p == 1883)
    monkeypatch.setattr(srv.sip_station, "sip_answers_without_password", lambda h, p: p == 15060)
    monkeypatch.setattr(srv.SIP, "registered", lambda sid: True)
    monkeypatch.setattr(srv, "ha_ws_command", lambda cmd, **k: [{"entity_id": "lock.aj_gate_gate"}])
    monkeypatch.setattr(srv, "load_intercom_devices", lambda: {"door_stations": [dict(dev)], "indoor_stations": []})
    monkeypatch.setattr(srv, "save_intercom_devices", lambda d: saved.update(d))
    res = srv.secure_smart_station("door_9", "door", "mq")
    steps = {s["step"]: s for s in res["steps"]}
    assert res["ok"] and res["secured"] is False                       # 15060 still answers -> warning
    assert steps["Port 5060 no longer answers calls without a password"]["ok"] is True
    assert steps["Port 15060 no longer answers calls without a password"]["ok"] is False
    assert saved["door_stations"][0]["door_1_action"] == "lock.aj_gate_gate"
    assert "mq" not in repr(res) and "pw" not in repr(res).replace("passwords", "")
    assert srv.secure_smart_station("door_9", "door", "")["ok"] is False   # half an MQTT login is refused


def test_door_snapshot_is_shared_between_panels(srv, monkeypatch):
    """O20: panels poll /door/snapshot every 1-5 s; one station request per second however many panels."""
    calls = []

    class Client:
        def get_snapshot(self):
            calls.append(1)
            return b"\xff\xd8jpeg"
    monkeypatch.setattr(srv, "resolve_door_station", lambda sid: (Client(), "hikvision", {"id": "door_1"}))
    srv._snap_cache.clear()
    for _ in range(5):
        assert srv.cached_door_snapshot("door_1") == b"\xff\xd8jpeg"
    assert len(calls) == 1
    srv._snap_cache["door_1"] = (0, b"old")
    srv.cached_door_snapshot("door_1")
    assert len(calls) == 2


def test_smart_station_streams_are_in_the_go2rtc_config(srv, monkeypatch):
    """go2rtc 1.9.12+ refuses exec sources through its API: smart-station streams go into its config file,
    and its exec module may only start the add-on's python."""
    monkeypatch.setattr(srv, "_door_stations_list", [
        {"id": "door_9", "name": "Gate", "host": "192.0.2.9", "brand": "smartstation", "password": "webpw"},
        {"id": "door_1", "name": "Hik", "host": "192.0.2.1", "brand": "hikvision"}])
    cfg = srv.go2rtc_config_text()
    assert 'exec:\n  allow_paths:\n    - "/usr/bin/python3"' in cfg
    assert "streams:\n  ajn_door_9:\n" in cfg and "ajn_door_1" not in cfg
    assert "sip_relay.py video door_9 {output}" in cfg and "#backchannel=1" in cfg
    assert "webpw" not in cfg
    assert srv._go2rtc["streams"] == {"ajn_door_9"}


def test_rtsp_stations_are_in_the_go2rtc_config_too(srv, monkeypatch):
    """Every connected door station has its stream in go2rtc's own file, so its Home Assistant camera works after
    every go2rtc start; Hikvision gets the ISAPI talk back-channel."""
    class Hik:
        def get_rtsp_url(self):
            return "rtsp://admin:pw@192.0.2.1:554/Streaming/Channels/101"
    dev = {"id": "door_1", "name": "Hik", "host": "192.0.2.1", "brand": "hikvision", "username": "admin", "password": "pw"}
    monkeypatch.setattr(srv, "_door_stations_list", [dev])
    monkeypatch.setattr(srv, "_door_clients", {"door_1": {"client": Hik(), "brand": "hikvision", "device": dev}})
    cfg = srv.go2rtc_config_text()
    assert "streams:\n  ajn_door_1:\n" in cfg
    assert '"rtsp://admin:pw@192.0.2.1:554/Streaming/Channels/101"' in cfg and '"isapi://admin:pw@192.0.2.1:80/"' in cfg
    assert srv.camera_station_devices()["ajn_door_1"][2] == "hikvision"
