"""Remote Access 1.5.0: local HTTPS - key stays here, certificate fetched, nginx + port set up, renewal."""

import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="openssl CLI needed")
NAME = "k3x9mq2p7a.lan.example.net"


class FakeServer:
    def __init__(self):
        self.ca = ec.generate_private_key(ec.SECP256R1())
        self.calls = []
        self.mode = "issue"          # issue | pending | off
        self.days = 90
        self.cert = None

    def sign(self, csr_pem: str, days: int, start: datetime | None = None) -> str:
        csr = x509.load_pem_x509_csr(csr_pem.encode())
        sans = csr.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        start = start or datetime.now(timezone.utc) - timedelta(minutes=1)
        cert = (x509.CertificateBuilder().subject_name(csr.subject)
                .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fake CA")]))
                .public_key(csr.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(start).not_valid_after(start + timedelta(days=days))
                .add_extension(sans, False).sign(self.ca, hashes.SHA256()))
        return cert.public_bytes(serialization.Encoding.PEM).decode()

    def __call__(self, method, path, body=None, timeout=30):
        assert (method, path) == ("POST", "/api/v1/agent/local-https")
        self.calls.append(dict(body))
        if self.mode == "off":
            return {"enabled": False}
        out = {"enabled": True, "name": NAME, "status": "none", "cert": self.cert}
        if body.get("csr"):
            assert "PRIVATE" not in body["csr"]
            if self.mode == "pending":
                out["status"] = "pending"
            else:
                self.cert = out["cert"] = self.sign(body["csr"], self.days)
                out["status"] = "issued"
        elif self.cert:
            out["status"] = "issued"
        return out


class FakeSupervisor:
    def __init__(self):
        self.calls = []
        self.port = None
        self.states = {}

    def __call__(self, method, path, body=None, **kw):
        self.calls.append((method, path, body))
        if path == "/network/info":
            return {"interfaces": [{"primary": True, "ipv4": {"address": ["192.168.8.5/24"]}}]}
        if path == "/core/info":
            return {"port": 80, "ssl": False}
        if path == "/addons/self/info":
            return {"network": {"8443/tcp": self.port}}
        if path.startswith("/core/api/states/"):
            self.states[path.rsplit("/", 1)[1]] = body
            return {}
        return {}


@pytest.fixture
def lh(load_addon_module, monkeypatch, tmp_path):
    m = load_addon_module("ajnetweb_tunnel", "local_https")
    monkeypatch.setattr(m, "DIR", str(tmp_path / "data"))
    monkeypatch.setattr(m, "NGX_DIR", str(tmp_path / "ngx"))
    monkeypatch.setattr(m, "reload_nginx", lambda log: None)
    monkeypatch.setattr(m, "ha_trusts_proxy", lambda up: True)
    monkeypatch.setattr(m, "dns_points_here", lambda name, ip: True)
    monkeypatch.setattr(m, "port_busy", lambda ip, p: p == 443)
    m._status.clear()
    return m


def run(lh, srv, sup, enabled=True, now=1000.0):
    logs = []
    return lh.tick(srv, sup, enabled, logs.append, now=now), logs


def test_first_run_gets_name_then_certificate_and_opens_a_port(lh, tmp_path):
    srv, sup = FakeServer(), FakeSupervisor()
    wait, _ = run(lh, srv, sup)
    assert wait == 1 and srv.calls[-1] == {"ip": "192.168.8.5"}          # learns its name first
    wait, logs = run(lh, srv, sup)
    assert "csr" in srv.calls[-1] and srv.calls[-1]["ip"] == "192.168.8.5"
    key = (tmp_path / "data" / "key.pem").read_text()
    assert "PRIVATE KEY" in key and (tmp_path / "data" / "key.pem").stat().st_mode & 0o077 == 0
    conf = (tmp_path / "ngx" / "local-https.conf").read_text()
    assert "listen 8443 ssl" in conf and "proxy_pass http://homeassistant:80" in conf
    assert "X-Forwarded-For $remote_addr" in conf and "deny all" in conf
    # 443 is taken in this house -> 8443 mapped once, add-on restarted
    assert ("POST", "/addons/self/options", {"network": {"8443/tcp": 8443}}) in sup.calls
    assert ("POST", "/addons/self/restart", None) in sup.calls
    st = lh.status()
    assert st["status"] == "active" and st["url"] == f"https://{NAME}:8443"
    sensor = sup.states["sensor.ajnetweb_local_https"]
    assert sensor["state"] == "on" and sensor["attributes"]["url"] == f"https://{NAME}:8443"

    # after the restart: port is mapped, nothing is re-mapped, no new certificate
    sup2 = FakeSupervisor()
    sup2.port = 8443
    n = len(srv.calls)
    run(lh, srv, sup2, now=2000.0)
    assert len(srv.calls) == n and not any(c[1] == "/addons/self/restart" for c in sup2.calls)


def test_owner_choice_of_port_is_kept(lh):
    srv, sup = FakeServer(), FakeSupervisor()
    run(lh, srv, sup)
    run(lh, srv, sup)
    sup2 = FakeSupervisor()            # owner removed the port again later
    run(lh, srv, sup2, now=1e9)
    assert not any(c[1] == "/addons/self/options" for c in sup2.calls)
    assert lh.status()["status"] == "no_port"


def test_pending_polls_then_installs(lh):
    srv, sup = FakeServer(), FakeSupervisor()
    srv.mode = "pending"
    run(lh, srv, sup)
    wait, _ = run(lh, srv, sup)
    assert wait == lh.POLL and lh.status()["status"] == "pending"
    sent = srv.calls[-1]["csr"]
    wait, _ = run(lh, srv, sup, now=1030.0)
    assert "csr" not in srv.calls[-1]              # no resend while the server works on it
    srv.cert = srv.sign(sent, 90)
    run(lh, srv, sup, now=1060.0)
    assert lh.status()["status"] == "active"


def test_renews_when_a_third_is_left(lh, tmp_path):
    srv, sup = FakeServer(), FakeSupervisor()
    sup.port = 443
    run(lh, srv, sup)
    run(lh, srv, sup)
    chain = (tmp_path / "data" / "fullchain.pem").read_text()
    assert not lh.renew_due(chain)
    old = srv.sign(srv.calls[-1]["csr"], 90, start=datetime.now(timezone.utc) - timedelta(days=61))
    assert lh.renew_due(old)
    (tmp_path / "data" / "fullchain.pem").write_text(old)
    run(lh, srv, sup, now=5000.0)
    assert "csr" in srv.calls[-1]
    assert not lh.renew_due((tmp_path / "data" / "fullchain.pem").read_text())


def test_ip_change_is_reported(lh, tmp_path):
    srv, sup = FakeServer(), FakeSupervisor()
    sup.port = 443
    run(lh, srv, sup)
    run(lh, srv, sup)
    st = json.loads((tmp_path / "data" / "state.json").read_text())
    st["ip"] = "192.168.1.50"
    (tmp_path / "data" / "state.json").write_text(json.dumps(st))
    n = len(srv.calls)
    run(lh, srv, sup, now=3000.0)
    assert len(srv.calls) == n + 1 and srv.calls[-1]["ip"] == "192.168.8.5"


def test_switched_off_and_not_offered(lh, tmp_path):
    srv, sup = FakeServer(), FakeSupervisor()
    sup.port = 443
    run(lh, srv, sup)
    run(lh, srv, sup)
    assert (tmp_path / "ngx" / "local-https.conf").exists()
    run(lh, srv, sup, enabled=False)
    assert not (tmp_path / "ngx" / "local-https.conf").exists()
    assert sup.states["sensor.ajnetweb_local_https"]["state"] == "off"
    srv2 = FakeServer()
    srv2.mode = "off"
    run(lh, srv2, sup, now=9e9)
    assert lh.status()["status"] == "unavailable"


def test_untrusted_proxy_strips_forwarded_header(lh):
    conf = lh.nginx_conf("https://homeassistant:8123", trusted_proxy=False)
    assert 'X-Forwarded-For ""' in conf and "proxy_ssl_verify off" in conf
    assert "allow 192.168.0.0/16" in conf and "allow 0.0.0.0" not in conf


def test_foreign_certificate_is_not_installed(lh, tmp_path):
    srv, sup = FakeServer(), FakeSupervisor()
    run(lh, srv, sup)
    other = ec.generate_private_key(ec.SECP256R1())
    csr = (x509.CertificateSigningRequestBuilder()
           .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NAME)]))
           .add_extension(x509.SubjectAlternativeName([x509.DNSName(NAME)]), False)
           .sign(other, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode())
    srv.cert = srv.sign(csr, 90)
    srv.mode = "pending"
    run(lh, srv, sup)
    assert not (tmp_path / "data" / "fullchain.pem").exists()
