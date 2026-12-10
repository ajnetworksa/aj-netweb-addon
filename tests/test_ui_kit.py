"""UI rules (ajnetweb-ui/docs/07-ui-rules.md): one shared kit, identical copies, loaded by the pages that use it."""
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT / "ajnetweb-ui/src/look"
PAGES = sorted(p.parent.parent.name for p in ROOT.glob("ajnetweb_*/www/index.html"))
ON_KIT = ["ajnetweb_intercom"]          # pages that load the kit (add each page as it moves over)


@pytest.mark.parametrize("addon", PAGES)
@pytest.mark.parametrize("name", ["ajn-ui.css", "ajn-ui.js"])
def test_copies_are_identical(addon, name):
    copy = ROOT / addon / "www" / name
    assert copy.exists() and copy.read_bytes() == (KIT / name).read_bytes(), \
        f"{addon}/www/{name} differs - run python3 tools/sync_ui_kit.py"


@pytest.mark.parametrize("addon", ON_KIT)
def test_page_loads_the_kit_and_uses_no_alerts(addon):
    www = ROOT / addon / "www"
    html = (www / "index.html").read_text(encoding="utf-8")
    assert 'href="ajn-ui.css"' in html and 'src="ajn-ui.js"' in html
    assert html.index('href="ajn-ui.css"') > html.index('href="style.css"'), "load the kit after the page's own CSS"
    js = "\n".join(p.read_text(encoding="utf-8") for p in www.glob("*.js") if not p.name.startswith(("ajn-", "ajnetweb-")))
    assert "alert(" not in js.replace("window.alert = ", ""), "use ajn.toast() instead of alert() (UI rules §4)"
