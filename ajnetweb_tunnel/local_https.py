"""Local HTTPS: open Home Assistant at home as https://<random>.lan.<domain> with a real certificate.

Browsers only allow the microphone (intercom talk-back) on https pages. With this, every house gets a
trusted https address on the LAN without any set-up:

- the key is made here and never leaves /data/local_https; the AJ Netweb server gets only a CSR;
- the server points the name at this house's LAN IP (public DNS, DNS-only) and gets a Let's Encrypt
  certificate for it; we fetch the chain and serve it from the add-on's nginx (container port 8443);
- on first success the add-on maps host port 443 to it (8443 when 443 is taken) and restarts once;
- renews by itself when a third of the lifetime is left; follows LAN IP changes;
- publishes sensor.ajnetweb_local_https (state on/off, attribute url) for the other AJ add-ons.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone

DIR = "/data/local_https"
NGX_DIR = "/tmp/ajn-lh"
CONTAINER_PORT = "8443/tcp"
SENSOR = "sensor.ajnetweb_local_https"
SYNC_EVERY = 6 * 3600
TICK = 300
POLL = 30
PRIVATE = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "fc00::/7", "fe80::/10")

_trusted: dict[str, bool] = {}
_lock = threading.Lock()
_status: dict = {"enabled": False, "status": "starting"}


def status() -> dict:
    with _lock:
        return dict(_status)


def _set(**kw) -> None:
    with _lock:
        _status.update(kw)


def _path(name: str) -> str:
    return os.path.join(DIR, name)


def _load_state() -> dict:
    try:
        with open(_path("state.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_state(st: dict) -> None:
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    tmp = _path("state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, _path("state.json"))


def _ossl(*args: str, data: str | None = None) -> str:
    r = subprocess.run(["openssl", *args], input=data, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"openssl {args[0]}: {(r.stderr or '').strip()[:200]}")
    return r.stdout


# ---------------------------------------------------------------- key, CSR, certificate
def ensure_key() -> str:
    key = _path("key.pem")
    if not os.path.exists(key):
        os.makedirs(DIR, mode=0o700, exist_ok=True)
        tmp = key + ".tmp"
        _ossl("ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", tmp)
        os.chmod(tmp, 0o600)
        os.replace(tmp, key)
    return key


def make_csr(key: str, name: str) -> str:
    return _ossl("req", "-new", "-key", key, "-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}")


def _pub(args: list[str], data: str | None = None) -> str:
    return "".join(_ossl(*args, data=data).split())


def cert_matches(chain: str, key: str, name: str) -> bool:
    """The chain's leaf is for our key and our name."""
    try:
        if _pub(["x509", "-noout", "-pubkey"], chain) != _pub(["pkey", "-pubout", "-in", key]):
            return False
        sans = _ossl("x509", "-noout", "-ext", "subjectAltName", data=chain)
        return f"DNS:{name}" in sans.replace(" ", "").split(",") or f"DNS:{name}" in sans.split()
    except (RuntimeError, OSError):
        return False


def _gmt(v: str) -> datetime:
    return datetime.strptime(" ".join(v.split()), "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)


def cert_dates(chain: str) -> tuple[datetime, datetime]:
    out = dict(line.split("=", 1) for line in _ossl("x509", "-noout", "-startdate", "-enddate", data=chain).splitlines()
               if "=" in line)
    return _gmt(out["notBefore"]), _gmt(out["notAfter"])


def renew_due(chain: str | None, now: datetime | None = None) -> bool:
    if not chain:
        return True
    try:
        nb, na = cert_dates(chain)
    except (RuntimeError, KeyError, ValueError):
        return True
    return (now or datetime.now(timezone.utc)) >= na - (na - nb) / 3


def installed_chain() -> str | None:
    try:
        with open(_path("fullchain.pem"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


# ---------------------------------------------------------------- nginx
def nginx_conf(upstream: str, trusted_proxy: bool) -> str:
    ssl_opts = "proxy_ssl_verify off; proxy_ssl_server_name off;" if upstream.startswith("https") else ""
    if trusted_proxy:      # Home Assistant trusts this add-on: give it the real LAN client address
        fwd = ("proxy_set_header X-Forwarded-For $remote_addr;\n        proxy_set_header X-Forwarded-Proto https;\n"
               "        proxy_set_header X-Forwarded-Host $host;")
    else:                  # an untrusted X-Forwarded-For makes Home Assistant answer 400: never pass one
        fwd = "proxy_set_header X-Forwarded-For \"\";"
    allow = "\n    ".join(f"allow {c};" for c in PRIVATE)
    return f"""# Managed by AJ Netweb Remote Access (local HTTPS) - rewritten automatically
server {{
    listen 8443 ssl;
    server_name _;
    ssl_certificate {_path('fullchain.pem')};
    ssl_certificate_key {_path('key.pem')};
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:ajnlh:1m;
    # home network only: this port is never meant for the internet
    {allow}
    deny all;
    client_max_body_size 0;
    location / {{
        proxy_pass {upstream};
        {ssl_opts}
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        {fwd}
        proxy_set_header X-Real-IP "";
        proxy_buffering off;
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }}
}}
"""


def _write_if_changed(path: str, text: str, mode: int = 0o644) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    return True


def reload_nginx(log) -> None:
    r = subprocess.run(["nginx", "-s", "reload", "-c", "/tmp/ajn-nginx.conf"], capture_output=True, text=True,
                       timeout=20)
    if r.returncode != 0:
        log(f"local https: nginx reload failed: {(r.stderr or '').strip()[:200]}")


def remove_conf(log) -> None:
    p = os.path.join(NGX_DIR, "local-https.conf")
    if os.path.exists(p):
        os.remove(p)
        reload_nginx(log)


# ---------------------------------------------------------------- Home Assistant side
def lan_ip(supervisor) -> str | None:
    net = supervisor("GET", "/network/info") or {}
    itfs = net.get("interfaces") or []
    for itf in sorted(itfs, key=lambda x: not x.get("primary")):
        for a in ((itf.get("ipv4") or {}).get("address") or []):
            ip = str(a).split("/")[0]
            if ip and not ip.startswith(("127.", "169.254.", "172.30.")):
                return ip
    return None


def upstream(supervisor) -> str:
    core = supervisor("GET", "/core/info") or {}
    try:
        port = int(core.get("port") or 8123)
    except (TypeError, ValueError):
        port = 8123
    return f"{'https' if core.get('ssl') else 'http'}://homeassistant:{port}"


def ha_trusts_proxy(up: str) -> bool:
    """Home Assistant answers 400 to a forwarded header from a proxy it does not trust."""
    import ssl  # noqa: PLC0415
    import urllib.error  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415
    ctx = ssl._create_unverified_context() if up.startswith("https") else None  # noqa: S323 - local hop only
    req = urllib.request.Request(f"{up}/manifest.json", headers={"X-Forwarded-For": "198.51.100.7"})
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:  # noqa: S310
            _trusted[up] = r.status == 200
    except urllib.error.HTTPError as e:
        _trusted[up] = e.code != 400 and _trusted.get(up, False)
    except OSError:
        pass                          # Home Assistant restarting: keep the last answer
    return _trusted.get(up, False)


def dns_points_here(name: str, ip: str) -> bool | None:
    """False when the name does not resolve to our LAN IP here (e.g. a router blocking private answers)."""
    try:
        return ip in {a[4][0] for a in socket.getaddrinfo(name, 443, socket.AF_INET)}
    except OSError:
        return False


def port_busy(ip: str, port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(2)
    try:
        s.connect((ip, port))
        return True
    except ConnectionRefusedError:
        return False
    except OSError:
        return True
    finally:
        s.close()


def host_port(supervisor) -> int | None:
    info = supervisor("GET", "/addons/self/info") or {}
    v = (info.get("network") or {}).get(CONTAINER_PORT)
    try:
        return int(v) if v else None
    except (TypeError, ValueError):
        return None


def map_port_once(supervisor, ip: str, st: dict, log) -> int | None:
    """First success only: map host 443 (or 8443) to us and restart. Afterwards the owner's choice stands."""
    if st.get("port_auto_done"):
        return None
    for p in (443, 8443):
        if not port_busy(ip, p):
            st["port_auto_done"] = p
            _save_state(st)
            log(f"local https: using port {p} on the house network; restarting once to open it")
            supervisor("POST", "/addons/self/options", {"network": {CONTAINER_PORT: p}})
            supervisor("POST", "/addons/self/restart")
            return p
    st["port_auto_done"] = -1
    _save_state(st)
    log("local https: ports 443 and 8443 are both in use - set a port under this app's Network settings")
    return None


def url_for(name: str, port: int | None) -> str | None:
    if not (name and port):
        return None
    return f"https://{name}" + ("" if port == 443 else f":{port}")


def publish(supervisor, s: dict) -> None:
    on = bool(s.get("url")) and s.get("status") == "active"
    attrs = {"friendly_name": "AJ Netweb local HTTPS", "icon": "mdi:lock" if on else "mdi:lock-off",
             "url": s.get("url"), "expires": s.get("not_after"), "dns_ok": s.get("dns_ok"),
             "detail": s.get("message")}
    try:
        supervisor("POST", f"/core/api/states/{SENSOR}", {"state": "on" if on else "off", "attributes": attrs})
    except Exception:  # noqa: BLE001 - Home Assistant restarting: next tick posts again
        pass


# ---------------------------------------------------------------- one pass
def tick(server, supervisor, enabled: bool, log, now: float | None = None) -> float:
    """Returns seconds until the next pass."""
    now = now or time.time()
    st = _load_state()
    if not enabled:
        remove_conf(log)
        _set(enabled=False, status="off", url=None, message="Switched off in the configuration")
        publish(supervisor, status())
        return TICK
    ip = lan_ip(supervisor)
    if not ip:
        _set(enabled=True, status="waiting", message="No LAN address yet")
        return 60
    key = ensure_key()
    chain = installed_chain()
    name = st.get("name")
    need = not name or not chain or not cert_matches(chain, key, name) or renew_due(chain)
    pending = st.get("pending")
    due = (now >= st.get("next_sync", 0)) or ip != st.get("ip") or (need and (pending or now >= st.get("retry_at", 0)))
    if due:
        body = {"ip": ip}
        if need and name and not pending and now >= st.get("retry_at", 0):
            body["csr"] = make_csr(key, name)
        resp = server("POST", "/api/v1/agent/local-https", body) or {}
        if not resp.get("enabled"):
            st.update(next_sync=now + SYNC_EVERY, pending=False)
            _save_state(st)
            remove_conf(log)
            _set(enabled=False, status="unavailable", url=None,
                 message=resp.get("reason") or "Not offered by the AJ Netweb server")
            publish(supervisor, status())
            return TICK
        if resp.get("name") and resp["name"] != name:
            st["name"] = name = resp["name"]
            _save_state(st)
            return 1                       # ask again right away, now with a CSR for this name
        st.update(ip=ip if not resp.get("dns_error") else st.get("ip"), next_sync=now + SYNC_EVERY)
        got = resp.get("cert")
        if got and got != chain and cert_matches(got, key, name):
            _write_if_changed(_path("fullchain.pem"), got, 0o644)
            chain = got
            log(f"local https: certificate for {name} installed (valid until {resp.get('not_after')})")
        state_ = resp.get("status")
        st["pending"] = state_ == "pending"
        if state_ == "error" or resp.get("retry_after"):
            wait = int(resp.get("retry_after") or 3600)
            st["retry_at"] = now + wait
            st["pending"] = False
            log(f"local https: {resp.get('error') or 'certificate not issued yet'} - trying again in {wait // 60} min")
        _save_state(st)
        _set(server_status=state_, server_error=resp.get("error"))
    ok_cert = bool(chain and name and cert_matches(chain, key, name))
    if ok_cert:
        up = upstream(supervisor)
        if _write_if_changed(os.path.join(NGX_DIR, "local-https.conf"), nginx_conf(up, ha_trusts_proxy(up))):
            reload_nginx(log)
        port = host_port(supervisor)
        if port is None:
            port = map_port_once(supervisor, ip, st, log)   # restarts the add-on when it maps a port
        nb, na = cert_dates(chain)
        dns_ok = dns_points_here(name, ip)
        msg = None if dns_ok else ("This network's DNS does not return the house address for the name. "
                                   f"Allow private answers for {name.split('.', 1)[1]} in the router.")
        if not port:
            msg = "No port open for it: set one under this app's Network settings (443 recommended)"
        _set(enabled=True, status="active" if port else "no_port", name=name, url=url_for(name, port), port=port,
             not_after=na.isoformat(), dns_ok=dns_ok, message=msg, ip=ip)
    else:
        _set(enabled=True, status="pending" if st.get("pending") else "waiting", name=name, url=None,
             message=status().get("server_error") or "Getting the certificate…", ip=ip)
    publish(supervisor, status())
    return POLL if st.get("pending") else TICK


def loop(server, supervisor, enabled_fn, log) -> None:
    time.sleep(20)
    while True:
        try:
            wait = tick(server, supervisor, enabled_fn(), log)
        except Exception as e:  # noqa: BLE001 - never take the agent down
            if getattr(e, "code", None) == 404 or "HTTP Error 404" in str(e):
                # the AJ Netweb server is older than this agent: say it once, ask again every 6 h
                if _status.get("status") != "unsupported":
                    log("local https: the AJ Netweb server does not offer it yet (server update needed) - "
                        "remote access is not affected")
                _set(status="unsupported", message="The AJ Netweb server does not offer local HTTPS yet")
                wait = 6 * 3600
            else:
                log(f"local https: {e}")
                _set(status="error", message=str(e)[:200])
                wait = 600
        time.sleep(wait)
