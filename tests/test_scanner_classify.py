"""Scanner: intercom, access control and camera models get the right type (Intercom + CCTV share the rules)."""
import pytest

CASES = [
    ("DS-KV9503-WBE1", "door_station", "Villa Door Station"),
    ("DS-KV8113-WME1(C)", "door_station", "Villa Door Station"),
    ("DS-KD8003-IME1", "door_station", "Villa Door Station"),
    ("DS-KB6003-WIP", "door_station", "Video Doorbell"),
    ("DS-KH6320-WTE1", "indoor_station", "Indoor Touch Display"),
    ("DS-K1T341CMF", "door_station", "Access Control Terminal"),
    ("DS-K1T671TM-3XF", "door_station", "Access Control Terminal"),
    ("DS-K1A802AMF-B", "door_station", "Access Control Terminal"),
    ("DS-K2604T", "door_station", "Access Controller"),
    ("DHI-VTO2202F-P", "door_station", "Villa Door Station"),
    ("DHI-VTH5321GW-W", "indoor_station", "Indoor Touch Display"),
    ("DHI-ASI7213Y-V3", "door_station", "Access Control Terminal"),
    ("DS-7608NXI-K2", "nvr", "Network Video Recorder (NVR)"),
    ("DS-7616NI-K2/16P", "nvr", "Network Video Recorder (NVR)"),
    ("DS-2CD2143G2-I", "camera", "IP Surveillance Camera"),
    ("DS-2DE4425IW-DE", "camera", "IP Surveillance Camera"),
    ("DS-2CD2387G2-LU", "camera", "IP Surveillance Camera"),
]


@pytest.mark.parametrize("addon", ["ajnetweb_intercom", "ajnetweb_cctv"])
@pytest.mark.parametrize("model,key,label", CASES)
def test_classify(load_addon_module, addon, model, key, label):
    mod = load_addon_module(addon, "device_discovery")
    assert mod.classify_device(model) == (key, label)
