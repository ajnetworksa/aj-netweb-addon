"""Security review 2026-12-12: CSP on every page, escaped names in the guest portal and the Room Access page."""
import base64
import hashlib
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
ADDONS = ["ajnetweb_adhan", "ajnetweb_cctv", "ajnetweb_dashboard", "ajnetweb_intercom", "ajnetweb_sharing"]


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def test_shared_copies_are_identical():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "check_license_build.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("addon", ADDONS)
def test_every_handler_sends_the_headers(addon):
    src = read(addon, "server.py")
    assert "import ajn_headers" in src and "ajn_headers.add(self)" in src


def test_csp_allows_only_the_activation_script(load_addon_module):
    lic = load_addon_module("ajnetweb_sharing", "ajn_license")
    hdr = load_addon_module("ajnetweb_sharing", "ajn_headers")
    script = re.search(r"<script>(.*?)</script>", lic.ACTIVATION_PAGE, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    script_src = next(d for d in hdr.CSP.split("; ") if d.startswith("script-src"))
    assert script_src == f"script-src 'self' 'sha256-{digest}'"
    assert "'unsafe-inline'" not in script_src and "frame-ancestors 'self'" in hdr.CSP
    assert "object-src 'none'" in hdr.CSP


@pytest.mark.parametrize("page", [
    ("ajnetweb_adhan", "www", "index.html"), ("ajnetweb_cctv", "www", "index.html"),
    ("ajnetweb_dashboard", "www", "index.html"), ("ajnetweb_intercom", "www", "index.html"),
    ("ajnetweb_sharing", "www", "index.html"), ("ajnetweb_sharing", "www", "guest.html"),
    ("ajnetweb_tunnel", "www", "index.html")])
def test_pages_have_no_inline_code(page):
    """The CSP forbids inline scripts and handlers: a page that still had one would stop working."""
    html = read(*page)
    assert not re.search(r"<script>(?!\s*</script>)", html)
    assert not re.search(r"\son(click|load|change|input|submit|error)=", html)


def test_guest_portal_escapes_home_assistant_text():
    js = read("ajnetweb_sharing", "www", "guest.js")
    for raw in ("${r.name}", "${c.name}", "${l.name}", "${cv.name}", "${s.name}", "${title}", "${msg}",
                "${cv.state}", "${mode}"):
        assert raw not in js, raw
    assert "${esc(r.name)}" in js and "CSS.escape(entId)" in js


def test_room_access_page_escapes_passes_audit_and_errors():
    js = read("ajnetweb_sharing", "www", "app.js")
    for raw in ("${p.name}", "${p.guest_name}", "${item.actor", "${item.details", "${item.entity_id",
                "${a.name}", "${roomNames}", "${err.message}", "${d.message}"):
        assert raw not in js, raw
    assert "api.qrserver.com" not in js          # the guest link holds the pass token: never to an outside service


def test_tunnel_page_has_headers_in_every_location():
    sh = read("ajnetweb_tunnel", "run.sh")
    block = sh[sh.index("allow 172.30.32.2;"):sh.index("listen 127.0.0.1:${LOCAL_PORT}")]
    assert block.count("${sec_headers}") == 2
