"""Device certificates are pinned on first use; a changed certificate is refused until 'Trust new certificate'."""
import datetime
import ssl
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests  # noqa: F401 - imported before the add-on modules so the test loader keeps one copy
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def self_signed(tmp_path, name):
    key = ec.generate_private_key(ec.SECP256R1())
    subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subj).issuer_name(subj).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30)).sign(key, hashes.SHA256()))
    c, k = tmp_path / f"{name}.crt", tmp_path / f"{name}.key"
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    k.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    return str(c), str(k)


class Hello(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"device")

    def log_message(self, *a):
        pass


@pytest.fixture
def device(tmp_path):
    """A local https 'device' whose certificate can be swapped (factory reset, or someone pretending)."""
    srv = HTTPServer(("127.0.0.1", 0), Hello)
    srv.socket = _ctx(tmp_path, "first").wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield {"url": f"https://127.0.0.1:{srv.server_address[1]}/",
           "swap": lambda name: setattr(srv.socket, "_context", _ctx(tmp_path, name))}
    srv.shutdown()


def _ctx(tmp_path, name):
    crt, key = self_signed(tmp_path, name)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    return ctx


@pytest.fixture
def tls(load_addon_module, monkeypatch, tmp_path):
    m = load_addon_module("ajnetweb_intercom", "ajn_tls")
    monkeypatch.setattr(m, "PIN_FILE", str(tmp_path / "pins.json"))
    m._changed.clear()
    return m


def test_requests_pin_refuse_and_retrust(tls, device):
    url = device["url"]
    assert tls.request("GET", url, timeout=5).text == "device"          # first use: remembered
    assert tls.request("GET", url, timeout=5).text == "device"          # same certificate: fine
    device["swap"]("attacker")
    with pytest.raises(tls.CertificateChanged):
        tls.request("GET", url, timeout=5)
    assert tls.changed_for_host("127.0.0.1")
    assert tls.forget("127.0.0.1") == 1 and not tls.changed_for_host("127.0.0.1")
    assert tls.request("GET", url, timeout=5).text == "device"          # trusted again (new certificate)


def test_long_lived_session_follows_retrust(tls, device):
    s = tls.requests.Session()
    tls.pin_session(s, pool_connections=4, pool_maxsize=4)
    assert s.get(device["url"], timeout=5).status_code == 200
    device["swap"]("reset")
    with pytest.raises(tls.CertificateChanged):
        s.get(device["url"], timeout=5)
    tls.forget("127.0.0.1")
    assert s.get(device["url"], timeout=5).status_code == 200          # no restart needed


def test_urllib_event_stream_is_pinned(tls, device):
    opener = urllib.request.build_opener(tls.PinnedHTTPSHandler())
    assert opener.open(device["url"], timeout=5).read() == b"device"
    device["swap"]("other")
    with pytest.raises(tls.CertificateChanged):
        opener.open(device["url"], timeout=5)


def test_plain_http_is_untouched(tls):
    assert tls._host_port("http://10.0.0.5/x") == ("10.0.0.5", 80)
