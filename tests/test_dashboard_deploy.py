"""Dashboard Suite deploy: the result is read back from HA and the default dashboard can be set for everyone."""
import pytest


@pytest.fixture
def eng(load_addon_module):
    return load_addon_module("ajnetweb_dashboard", "dashboard_engine")


class FakeSession:
    def __init__(self, panels=None, system=None, fail_set=False):
        self.panels = panels
        self.system = system
        self.fail_set = fail_set
        self.calls = []

    def call(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if cmd == "frontend/set_system_data" and self.fail_set:
            raise self.err("unauthorized - admin only")
        return None

    def try_call(self, cmd, default=None, **kw):
        self.calls.append((cmd, kw))
        if cmd == "get_panels":
            return self.panels
        if cmd == "frontend/get_system_data":
            return self.system
        return default


def test_verify_reports_missing_panel(eng):
    meta = {"show_in_sidebar": True, "require_admin": False}
    ok = eng.DashboardEngine._verify_dashboard(FakeSession(panels={"ajnetweb-home": {}}), "ajnetweb-home", meta)
    assert ok[0]["ok"] is True
    missing = eng.DashboardEngine._verify_dashboard(FakeSession(panels={"lovelace": {}}), "ajnetweb-home", meta)
    assert missing[0]["ok"] is False and "Restart Home Assistant" in missing[0]["detail"]
    # older HA without get_panels: no false alarm
    assert eng.DashboardEngine._verify_dashboard(FakeSession(panels=None), "ajnetweb-home", meta) == []


def test_verify_warns_admin_only(eng):
    meta = {"show_in_sidebar": False, "require_admin": True}
    steps = eng.DashboardEngine._verify_dashboard(FakeSession(panels={"x-y": {}}), "x-y", meta)
    assert any("Admins only" in (s["detail"] or "") for s in steps)


def test_default_dashboard_keeps_other_system_values(eng):
    s = FakeSession(system={"value": {"default_panel": "lovelace", "other": 1}})
    step = eng.DashboardEngine._set_default_dashboard(s, "ajnetweb-home")
    assert step["ok"] is True
    sent = [kw for cmd, kw in s.calls if cmd == "frontend/set_system_data"][0]
    assert sent == {"key": "core", "value": {"default_panel": "ajnetweb-home", "other": 1}}


def test_default_dashboard_failure_explains_manual_way(eng):
    s = FakeSession(system=None, fail_set=True)
    s.err = eng.HAError
    step = eng.DashboardEngine._set_default_dashboard(s, "ajnetweb-home")
    assert step["ok"] is False and "Set as default" in step["detail"]


def test_card_suite_version_changes_with_bundle(eng, tmp_path, monkeypatch):
    f = tmp_path / "suite.js"
    f.write_text("a")
    monkeypatch.setattr(eng, "LOCAL_CARD_SUITE", str(f))
    v1 = eng.card_suite_version()
    f.write_text("b")
    assert eng.card_suite_version() != v1 and v1.startswith(eng.ADDON_VERSION)


def test_default_for_all_is_off_for_old_projects(eng):
    assert eng.DEFAULT_PROJECT["default_for_all"] is False
