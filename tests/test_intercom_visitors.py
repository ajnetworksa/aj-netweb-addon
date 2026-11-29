"""Intercom: last_visitors on sensor.ajnetweb_doorbell (INTEGRATION.md C13)."""

from datetime import datetime, timedelta, timezone


def test_last_visitors_newest_first_and_capped(load_addon_module):
    d = load_addon_module("ajnetweb_intercom", "doorbell")
    t0 = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    v = []
    for i in range(14):
        v = d.add_visitor(v, t0 + timedelta(minutes=i), "Main gate", f"ring_{i}.jpg" if i % 2 else None)
    assert len(v) == d.LAST_VISITORS_MAX == 10
    assert v[0]["at"] == (t0 + timedelta(minutes=13)).isoformat()
    assert v[0]["snapshot"] == "/local/ajnetweb_intercom/ring_13.jpg" and v[1]["snapshot"] is None
    assert set(v[0]) == {"at", "station", "snapshot"}


def test_sensor_always_carries_last_visitors(load_addon_module):
    d = load_addon_module("ajnetweb_intercom", "doorbell")
    v = d.add_visitor([], datetime(2026, 11, 29, tzinfo=timezone.utc), "Gate", "a.jpg")
    idle = d.sensor_payload({}, False, last_visitors=v)
    ring = d.sensor_payload({}, True, "a.jpg", "camera.gate", "Gate", last_visitors=v)
    assert idle["state"] == "idle" and idle["attributes"]["last_visitors"] == v
    assert ring["attributes"]["last_visitors"] == v
    assert d.sensor_payload({}, False)["attributes"]["last_visitors"] == []


def test_visitors_from_disk_are_cleaned(load_addon_module):
    d = load_addon_module("ajnetweb_intercom", "doorbell")
    raw = [{"at": "2026-11-29T10:00:00+00:00", "station": "Gate", "snapshot": "/local/ajnetweb_intercom/x.jpg",
            "pin": "1234"},
           {"at": "2026-11-29T09:00:00+00:00", "snapshot": "http://evil.example/x.jpg"},
           "junk", {"station": "no time"}]
    out = d.clean_visitors(raw)
    assert out == [{"at": "2026-11-29T10:00:00+00:00", "station": "Gate", "snapshot": "/local/ajnetweb_intercom/x.jpg"},
                   {"at": "2026-11-29T09:00:00+00:00", "station": None, "snapshot": None}]
    assert d.clean_visitors("not a list") == []
