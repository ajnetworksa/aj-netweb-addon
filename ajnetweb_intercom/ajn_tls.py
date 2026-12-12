"""
Certificate pinning for cameras, NVRs and door stations (trust on first use).

CANONICAL COPY: licensing/ajn_tls.py - copies in ajnetweb_cctv and ajnetweb_intercom
(`python3 tools/check_license_build.py --fix` rewrites them; CI fails when one differs).

These devices use self-signed certificates, so a normal certificate check always fails and "verify off" lets anyone
on the LAN pretend to be the device and collect its admin password. Instead: the first https connection to a device
remembers the SHA-256 fingerprint of its certificate (/data/tls_pins.json); every later connection must show the
same certificate, otherwise it is refused with "certificate changed". After a real change (factory reset, firmware
update, new device on the same address) the installer presses "Trust new certificate" in the add-on page, which
forgets the old fingerprint (forget()).

Plain http devices are not affected (nothing to pin).
"""
import functools
import hashlib
import http.client
import json
import logging
import os
import socket
import ssl
import threading
import urllib.parse
import urllib.request

log = logging.getLogger("ajnetweb.tls")

PIN_FILE = os.path.join(os.environ.get("ADDON_DATA_DIR", "/data"), "tls_pins.json")
_lock = threading.Lock()
_changed = {}          # "host:port" -> fingerprint the device shows now (refused)


class CertificateChanged(Exception):
    def __init__(self, hostport: str):
        super().__init__(f"{hostport}: certificate changed - if the device was reset or replaced, press "
                         "'Trust new certificate' in the add-on page")
        self.hostport = hostport


def _load() -> dict:
    try:
        with open(PIN_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    tmp = PIN_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, PIN_FILE)


def _unverified_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE        # the fingerprint below is the check
    return ctx


def fingerprint_of(der: bytes) -> str:
    return hashlib.sha256(der).hexdigest()


def fetch_fingerprint(host: str, port: int, timeout: float = 5) -> str:
    with socket.create_connection((host, port), timeout=timeout) as raw:
        with _unverified_context().wrap_socket(raw, server_hostname=host) as s:
            return fingerprint_of(s.getpeercert(binary_form=True))


def _key(host: str, port: int) -> str:
    return f"{host}:{port}"


def pin_for(host: str, port: int, timeout: float = 5) -> str:
    """Known fingerprint, or the device's current one remembered now (first use)."""
    key = _key(host, port)
    with _lock:
        pins = _load()
        if key in pins:
            return pins[key]
    fp = fetch_fingerprint(host, port, timeout)
    with _lock:
        pins = _load()
        if key not in pins:
            pins[key] = fp
            _save(pins)
            log.info("Certificate of %s remembered (first connection, SHA-256 %s…)", key, fp[:16])
        return pins[key]


def check(host: str, port: int, der: bytes) -> None:
    """Accept this certificate only if it is the pinned one (or the first one ever seen for host:port)."""
    key = _key(host, port)
    seen = fingerprint_of(der)
    with _lock:
        pins = _load()
        if key not in pins:
            pins[key] = seen
            _save(pins)
            log.info("Certificate of %s remembered (first connection, SHA-256 %s…)", key, seen[:16])
            return
        want = pins[key]
        if seen == want:
            _changed.pop(key, None)
            return
        if _changed.get(key) != seen:
            log.warning("Refusing %s: its certificate changed (was %s…, now %s…). If the device was reset or "
                        "replaced, press 'Trust new certificate' in the add-on page.", key, want[:16], seen[:16])
        _changed[key] = seen
    raise CertificateChanged(key)


def changed_hosts() -> dict:
    """{"host:port": new fingerprint} of devices refused since the add-on started (for the page)."""
    return dict(_changed)


def changed_for_host(host: str) -> bool:
    return any(k.rsplit(":", 1)[0] == host for k in _changed)


def forget(host: str) -> int:
    """'Trust new certificate': forget every pin of this host; the next connection remembers the new one."""
    with _lock:
        pins = _load()
        gone = [k for k in pins if k.rsplit(":", 1)[0] == host]
        for k in gone:
            pins.pop(k)
        _save(pins)
        for k in [k for k in _changed if k.rsplit(":", 1)[0] == host]:
            _changed.pop(k)
    if gone:
        log.info("Certificate of %s forgotten - the next connection trusts the device's current certificate", host)
    return len(gone)


def _host_port(url: str):
    p = urllib.parse.urlsplit(url)
    return p.hostname, p.port or (443 if p.scheme == "https" else 80)


# ------------------------------------------------------------------ requests
try:
    import requests
    from requests.adapters import HTTPAdapter

    class PinAdapter(HTTPAdapter):
        """Every https connection through this adapter must show the device's pinned certificate.
        Mount it on "https://" of a session that talks to one device (pools: HTTPAdapter's own arguments)."""

        def send(self, request, **kw):
            host, port = _host_port(request.url)
            kw["verify"] = False                  # the fingerprint replaces the CA check
            fp = pin_for(host, port)              # first use: remembered now; after "Trust new": the new one
            pool_kw = self.poolmanager.connection_pool_kw
            if pool_kw.get("assert_fingerprint") != fp:
                pool_kw["assert_fingerprint"] = fp
                pool_kw["cert_reqs"] = "CERT_NONE"
                self.poolmanager.clear()
            try:
                return super().send(request, **kw)
            except requests.exceptions.SSLError as e:
                if "ingerprint" not in str(e):
                    raise
                try:
                    check(host, port, _peer_der(host, port))   # records the new fingerprint for the page
                except OSError:
                    pass
                raise CertificateChanged(_key(host, port)) from None

    def pin_session(session, **adapter_kw) -> None:
        """Make a requests.Session pin every https device it talks to (http stays as it is)."""
        session.verify = False
        session.mount("https://", PinAdapter(**adapter_kw))

    def request(method: str, url: str, **kw):
        """requests.request() with pinning for https URLs (one-off calls, e.g. a door's HTTP URL)."""
        with requests.Session() as s:
            pin_session(s)
            return s.request(method, url, **kw)
except ImportError:  # pragma: no cover - add-ons without requests
    requests = None


def _peer_der(host: str, port: int) -> bytes:
    with socket.create_connection((host, port), timeout=5) as raw:
        with _unverified_context().wrap_socket(raw, server_hostname=host) as s:
            return s.getpeercert(binary_form=True)


# ------------------------------------------------------------------ urllib (long-poll event streams)
class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        check(self.host, self.port or 443, self.sock.getpeercert(binary_form=True))


class PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self):
        super().__init__(context=_unverified_context())

    def https_open(self, req):
        return self.do_open(functools.partial(_PinnedHTTPSConnection, context=self._context), req)
