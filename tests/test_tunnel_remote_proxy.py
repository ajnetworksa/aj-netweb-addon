"""Remote Access: no "400 Bad Request" when Home Assistant does not trust the add-on as a proxy; quiet 404."""
import os
import re
import subprocess

import pytest

RUN_SH = os.path.join(os.path.dirname(__file__), "..", "ajnetweb_tunnel", "run.sh")


def render(tmp_path, trust: str) -> str:
    src = open(RUN_SH).read().splitlines()
    start = next(i for i, ln in enumerate(src) if ln.startswith("render_nginx() {"))
    eof = next(i for i in range(start, len(src)) if src[i] == "EOF")
    end = next(i for i in range(eof, len(src)) if src[i] == "}")
    fn = tmp_path / "fn.sh"
    fn.write_text("\n".join(src[start:end + 1]))
    (tmp_path / "trust").write_text(trust + "\n")
    conf = tmp_path / "ngx.conf"
    subprocess.run(["bash", "-c", f"source {fn}; render_nginx"], check=True, env={
        "PATH": os.environ["PATH"], "HA_SCHEME": "http", "HA_PORT": "8123", "LOCAL_PORT": "18123",
        "PROXY_TRUST_FILE": str(tmp_path / "trust"), "NGX_CONF": str(conf)})
    return conf.read_text()


def remote_block(conf: str) -> str:
    return conf[conf.index("listen 127.0.0.1:18123"):]


def test_trusted_proxy_passes_the_visitor_address(tmp_path):
    block = remote_block(render(tmp_path, "yes"))
    assert "proxy_set_header X-Forwarded-For $http_x_real_ip;" in block
    assert "proxy_set_header X-Forwarded-Proto https;" in block


@pytest.mark.parametrize("trust", ["no", "unknown", ""])
def test_untrusted_proxy_sends_no_forwarded_header(tmp_path, trust):
    block = remote_block(render(tmp_path, trust))
    assert re.search(r'X-Forwarded-For "";', block) and "$http_x_real_ip" not in block


def test_local_https_404_is_said_once(load_addon_module, monkeypatch):
    lh = load_addon_module("ajnetweb_tunnel", "local_https")
    logs, sleeps = [], []

    class Err(Exception):
        code = 404

    def tick(*a):
        raise Err("HTTP Error 404: Not Found")
    monkeypatch.setattr(lh, "tick", tick)

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) > 3:
            raise KeyboardInterrupt
    monkeypatch.setattr(lh.time, "sleep", sleep)
    with pytest.raises(KeyboardInterrupt):
        lh.loop(None, None, lambda: True, logs.append)
    assert len(logs) == 1 and "server update needed" in logs[0]
    assert sleeps[1:] == [6 * 3600] * 3 and lh.status()["status"] == "unsupported"
