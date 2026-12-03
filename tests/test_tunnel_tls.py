"""Remote Access 1.4.2: the server's certificate is always checked (the agent runs commands it gets from there)."""

import ssl
import subprocess

import pytest

RUN_SH = "ajnetweb_tunnel/run.sh"


@pytest.mark.parametrize("server", ["192.168.8.202", "https://api.example.org", "localhost"])
def test_agent_always_checks_the_certificate(load_addon_module, monkeypatch, server):
    monkeypatch.setenv("AJN_SERVER_RESOLVED", server)
    agent = load_addon_module("ajnetweb_tunnel", "agent")
    ctx = agent._get_ssl_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert agent._get_server_url("/api/v1/x").startswith("https://")


def test_large_transfers_check_the_certificate(load_addon_module, tmp_path):
    features = load_addon_module("ajnetweb_tunnel", "features")
    conn = features.ServerConn("192.168.8.202", data_dir=str(tmp_path))._conn(5)
    assert conn._context.verify_mode == ssl.CERT_REQUIRED and conn._context.check_hostname


def _server_check(value: str) -> str:
    """Run the address check of run.sh with a fake die_soft."""
    src = open(RUN_SH, encoding="utf-8").read().splitlines()
    start = next(i for i, line in enumerate(src) if line.startswith("# The server is always reached"))
    end = [i for i, line in enumerate(src[start:], start) if line == "fi"][1]
    block = "\n".join(src[start:end + 1])
    script = f'die_soft() {{ echo "REFUSED"; }}\nSERVER="$1"\n{block}\necho "ok:$SERVER"\n'
    return subprocess.run(["bash", "-c", script, "x", value], capture_output=True, text=True).stdout.splitlines()[0]


@pytest.mark.parametrize("value,expected", [
    ("api.ajnetweb.dpdns.org", "ok:api.ajnetweb.dpdns.org"),
    ("https://api.example.org/", "ok:api.example.org"),
    ("api.example.org:8443", "ok:api.example.org:8443"),
    ("192.168.8.202", "REFUSED"), ("https://10.0.0.5:443", "REFUSED"), ("localhost", "REFUSED"),
    ("[::1]:443", "REFUSED"), ("http://api.example.org", "REFUSED"), ("api.example.org/x", "REFUSED"),
])
def test_server_address_rules(value, expected):
    assert _server_check(value) == expected


def test_no_insecure_curl_left():
    import re
    sh = open(RUN_SH, encoding="utf-8").read()
    assert not re.search(r"(^|[\s(\"'])(-k|--insecure)([\s)\"']|$)", sh, re.M) and "--proto =https" in sh
