"""
Security headers for every page and API answer of an AJ Netweb add-on.

CANONICAL COPY: licensing/ajn_headers.py - each add-on folder holds a copy (Docker builds only see their own folder);
`python3 tools/check_license_build.py --fix` rewrites the copies, CI fails when one differs.

Content-Security-Policy: scripts only from the add-on itself (no inline code, no other sites), so a name or text that
slipped through unescaped cannot run; images/media also from blob:/data: (snapshots, QR codes, live video); the page may
only be framed by Home Assistant itself (ingress). The licence activation page has one inline script: it is allowed by
its SHA-256 hash, nothing else inline is.
"""
import base64
import hashlib
import re


def _activation_hashes():
    try:
        import ajn_license
        page = ajn_license.ACTIVATION_PAGE
    except Exception:  # noqa: BLE001 - an add-on without licensing still gets the headers
        return []
    return ["'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
            for s in re.findall(r"<script>(.*?)</script>", page, re.S)]


CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' " + " ".join(_activation_hashes()),
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "media-src 'self' blob:",
    "connect-src 'self'",
    "font-src 'self' data:",
    "frame-src 'self'",
    "frame-ancestors 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
]).replace("'self' ;", "'self';")

HEADERS = (
    ("Content-Security-Policy", CSP),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "same-origin"),
)


def add(handler) -> None:
    """Call from the request handler's end_headers() before super().end_headers()."""
    for k, v in HEADERS:
        handler.send_header(k, v)
