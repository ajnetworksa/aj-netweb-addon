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
    # unknown station, Dahua answers only with placeholders -> not a Dahua either
    _, brand = srv._connect_door_station({"host": "192.0.2.6", "brand": "auto", "name": "Onvif H26B"})
    assert brand == "hikvision"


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
    assert 'srtp:\n  listen: ""' in cfg and 'rtsp:\n  listen: ""' in cfg     # no clash with 8443 / 8554
    assert '"turn:t.example.net:3478?transport=udp"' in cfg and 'credential: "a/b+c="' in cfg
