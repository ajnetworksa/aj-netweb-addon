"""Remote Access audio telemetry (integration check 2026-12-08 #2-#4, INTEGRATION C1/C7/C10)."""


def test_aj_cast_counts_as_the_sharing_receiver(load_addon_module):
    audio = load_addon_module("ajnetweb_tunnel", "audio")
    st = audio._provider_state([{"domain": "ajcast", "available": True}], "ajcast", "ariacast_receiver")
    assert st == {"present": True, "domain": "ajcast", "available": True}


def test_new_panel_fields_are_sent(load_addon_module):
    audio = load_addon_module("ajnetweb_tunnel", "audio")
    for f in ("ha", "room_access", "zigbee_serial", "crash_info"):
        assert f in audio.PANEL_FIELDS
    assert "room_access" in audio.PRIVATE_FIELDS          # room names only with the owner's consent
