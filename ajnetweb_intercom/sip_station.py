"""
SIP side of the "smart station" (H26B face terminal) door stations.

The station's own SIP stack on port 5060 answers anyone with no password. After "Secure this station" the
legacy stack is off and the station's Home Assistant service registers to THIS add-on (a small SIP registrar,
TCP port SIP_PORT) with a random username + password per station. Calls then only run through the add-on:

- the station rings  -> it sends INVITE to the add-on -> ring event (180 Ringing, answered when someone watches);
- live view / talk  -> go2rtc runs sip_relay.py (exec source); the relay asks this process over a Unix socket
  to start a call, and this process publishes the station's RTP (H.264 + G.711 µ-law) to go2rtc over RTSP.
  The talk relay sends the browser's microphone (A-law from go2rtc) back, converted to µ-law RTP.

Only plain TCP SIP (this firmware has no TLS). Passwords live in /data/smartstation_secrets.json (0600), never in
the browser, panels or logs.
"""
import hashlib
import json
import logging
import os
import random
import re
import secrets
import socket
import struct
import threading
import time
import urllib.parse

log = logging.getLogger("ajnetweb_intercom.sip")

SIP_PORT = int(os.environ.get("AJN_SIP_PORT", "5070"))
REALM = "ajnetweb"
RELAY_SOCKET = "/tmp/ajn-sip-relay.sock"
RTP_PORTS = (41000, 41099)          # add-on side RTP (documented for the door-station VLAN rule)
SECRETS_FILE = os.path.join(os.environ.get("ADDON_DATA_DIR", "/data"), "smartstation_secrets.json")
CALL_TIMEOUT = 8
DIRECT_SIP_PORT = 5060             # the station's own (password-less) SIP stack


# ------------------------------------------------------------------ secrets (one SIP account per station)
_secrets_lock = threading.Lock()


def load_secrets() -> dict:
    try:
        with open(SECRETS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_secrets(data: dict) -> None:
    fd = os.open(SECRETS_FILE + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(SECRETS_FILE + ".tmp", SECRETS_FILE)


def account_for(station_id: str, create: bool = True) -> dict:
    """{"username", "password"} of the station's SIP account (created on first use)."""
    with _secrets_lock:
        data = load_secrets()
        acc = data.get(station_id)
        if not acc and create:
            used = {a.get("username") for a in data.values() if isinstance(a, dict)}
            user = ""
            while not user or user in used:
                user = f"ajn{random.randint(1000, 9999)}"
            acc = {"username": user, "password": secrets.token_urlsafe(18)}
            data[station_id] = acc
            save_secrets(data)
        return dict(acc or {})


def set_account_mode(station_id: str, mode: str) -> None:
    """"client": the station's own SIP client (the password-less 5060 stack) signs in with this account, only so its
    rings reach the add-on - calls to the station still go to its port 5060 (that stack answers them reliably)."""
    with _secrets_lock:
        data = load_secrets()
        if isinstance(data.get(station_id), dict) and data[station_id].get("mode") != mode:
            data[station_id]["mode"] = mode
            save_secrets(data)


def calls_direct(station_id: str) -> bool:
    return account_for(station_id, create=False).get("mode") == "client"


def forget_account(station_id: str) -> None:
    with _secrets_lock:
        data = load_secrets()
        if data.pop(station_id, None) is not None:
            save_secrets(data)


# ------------------------------------------------------------------ SIP message helpers
def parse_message(raw: str) -> dict:
    head, _, body = raw.partition("\r\n\r\n")
    lines = head.split("\r\n")
    first = lines[0]
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers.setdefault(k.strip().lower(), []).append(v.strip())
    msg = {"first": first, "headers": headers, "body": body}
    if first.startswith("SIP/2.0"):
        parts = first.split(" ", 2)
        msg["status"] = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    else:
        msg["method"] = first.split(" ", 1)[0].upper()
    cseq = (headers.get("cseq") or [""])[0].split()
    msg["cseq_num"] = int(cseq[0]) if cseq and cseq[0].isdigit() else 0
    msg["cseq_method"] = cseq[1].upper() if len(cseq) > 1 else ""
    return msg


def hdr(msg: dict, name: str, default: str = "") -> str:
    return (msg["headers"].get(name.lower()) or [default])[0]


def build(first: str, headers: list, body: str = "") -> bytes:
    lines = [first] + [f"{k}: {v}" for k, v in headers]
    lines.append(f"Content-Length: {len(body.encode())}")
    return ("\r\n".join(lines) + "\r\n\r\n" + body).encode()


def response_to(req: dict, status: str, extra: list = None, body: str = "", to_tag: str = "") -> bytes:
    to = hdr(req, "to")
    if to_tag and ";tag=" not in to:
        to += f";tag={to_tag}"
    headers = [("Via", v) for v in req["headers"].get("via", [])]
    headers += [("From", hdr(req, "from")), ("To", to), ("Call-ID", hdr(req, "call-id")),
                ("CSeq", hdr(req, "cseq")), ("Server", "AJ Netweb Intercom")]
    return build(f"SIP/2.0 {status}", headers + (extra or []), body)


def digest_ok(auth: str, method: str, password: str, username: str, nonce: str) -> bool:
    """RFC 2617 digest (MD5, with or without qop=auth) for the station's REGISTER."""
    if not auth.lower().startswith("digest "):
        return False
    p = dict((m.group(1).lower(), m.group(2) if m.group(2) is not None else m.group(3))
             for m in re.finditer(r'(\w+)=(?:"([^"]*)"|([^,\s]+))', auth[7:]))
    if p.get("username") != username or p.get("nonce") != nonce or p.get("realm") != REALM:
        return False
    ha1 = hashlib.md5(f"{username}:{REALM}:{password}".encode()).hexdigest()
    ha2 = hashlib.md5(f"{method}:{p.get('uri', '')}".encode()).hexdigest()
    if p.get("qop"):
        expect = hashlib.md5(f"{ha1}:{nonce}:{p.get('nc', '')}:{p.get('cnonce', '')}:{p['qop']}:{ha2}"
                             .encode()).hexdigest()
    else:
        expect = hashlib.md5(f"{ha1}:{nonce}:{ha2}".encode()).hexdigest()
    return secrets.compare_digest(expect, p.get("response", ""))


def sdp_offer(my_ip: str, audio_port: int, video_port: int) -> str:
    # session-level c= is required by the station (else "400 Bad SDP")
    return (f"v=0\r\no=ajn {int(time.time())} 1 IN IP4 {my_ip}\r\ns=ajnetweb\r\nc=IN IP4 {my_ip}\r\nt=0 0\r\n"
            f"m=audio {audio_port} RTP/AVP 0 101\r\na=rtpmap:0 PCMU/8000\r\na=rtpmap:101 telephone-event/8000\r\n"
            f"a=fmtp:101 0-16\r\na=sendrecv\r\n"
            f"m=video {video_port} RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\n"
            f"a=fmtp:96 packetization-mode=1;profile-level-id=42e01e\r\na=recvonly\r\n")


def sdp_media(sdp: str) -> dict:
    """{"ip", "audio": port, "video": port, "video_fmtp"} from the station's answer."""
    out = {"ip": "", "audio": 0, "video": 0, "video_fmtp": "packetization-mode=1"}
    kind = None
    for line in sdp.splitlines():
        if line.startswith("c=IN IP4 ") and (not out["ip"] or kind):
            out["ip"] = line[9:].strip()
        elif line.startswith("m="):
            kind, port = line[2:].split()[:2]
            if kind in ("audio", "video") and port.isdigit():
                out[kind] = int(port)
        elif line.startswith("a=fmtp:96 ") and kind == "video":
            out["video_fmtp"] = line[10:].strip()
    return out


# ------------------------------------------------------------------ G.711 A-law -> µ-law (talk path)
def _alaw_to_linear(a: int) -> int:
    a ^= 0x55
    t = (a & 0x0F) << 4
    seg = (a & 0x70) >> 4
    if seg == 0:
        t += 8
    elif seg == 1:
        t += 0x108
    else:
        t = (t + 0x108) << (seg - 1)
    return t if a & 0x80 else -t


def _linear_to_ulaw(pcm: int) -> int:
    bias, clip = 0x84, 32635
    sign = 0x80 if pcm < 0 else 0
    pcm = min(abs(pcm), clip) + bias
    exp, mask = 7, 0x4000
    while exp > 0 and not pcm & mask:
        exp -= 1
        mask >>= 1
    mant = (pcm >> (exp + 3)) & 0x0F
    return ~(sign | (exp << 4) | mant) & 0xFF


ALAW_TO_ULAW = bytes(_linear_to_ulaw(_alaw_to_linear(i)) for i in range(256))


# ------------------------------------------------------------------ RTSP publisher (to go2rtc's exec {output})
class RtspPublisher:
    """ANNOUNCE + RECORD over TCP-interleaved RTSP; RTP packets from the station are forwarded as they are."""

    def __init__(self, url: str, video_fmtp: str):
        self.url = url
        p = urllib.parse.urlsplit(url)
        if p.hostname not in ("127.0.0.1", "localhost") or not p.port:
            raise ValueError("RTSP output must be local")
        self.sock = socket.create_connection((p.hostname, p.port), timeout=5)
        self.cseq = 0
        self.session = ""
        sdp = ("v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=ajnetweb\r\nc=IN IP4 127.0.0.1\r\nt=0 0\r\n"
               f"m=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=fmtp:96 {video_fmtp}\r\na=control:trackID=0\r\n"
               "m=audio 0 RTP/AVP 0\r\na=rtpmap:0 PCMU/8000\r\na=control:trackID=1\r\n")
        self._req("ANNOUNCE", url, [("Content-Type", "application/sdp")], sdp)
        for track in (0, 1):
            self._req("SETUP", f"{url}/trackID={track}",
                      [("Transport", f"RTP/AVP/TCP;unicast;interleaved={track * 2}-{track * 2 + 1};mode=record")])
        self._req("RECORD", url, [])
        self.sock.settimeout(None)
        self.lock = threading.Lock()

    def _req(self, method: str, url: str, headers: list, body: str = ""):
        self.cseq += 1
        lines = [f"{method} {url} RTSP/1.0", f"CSeq: {self.cseq}", "User-Agent: ajnetweb"]
        if self.session:
            lines.append(f"Session: {self.session}")
        lines += [f"{k}: {v}" for k, v in headers]
        if body:
            lines.append(f"Content-Length: {len(body.encode())}")
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n" + body).encode())
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("go2rtc closed the RTSP connection")
            data += chunk
        head = data.split(b"\r\n\r\n", 1)[0].decode("latin1")
        if " 200 " not in head.split("\r\n", 1)[0] + " ":
            raise ConnectionError(f"go2rtc refused {method}: {head.splitlines()[0]}")
        m = re.search(r"^Session:\s*([^;\r\n]+)", head, re.M | re.I)
        if m:
            self.session = m.group(1).strip()

    def send(self, channel: int, packet: bytes) -> bool:
        try:
            with self.lock:
                self.sock.sendall(b"$" + bytes([channel]) + struct.pack(">H", len(packet)) + packet)
            return True
        except OSError:
            return False

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ------------------------------------------------------------------ calls
class Call:
    """One SIP dialog with a station (outgoing, or the station's own ring we answered)."""

    def __init__(self, server, station_id: str, conn, my_ip: str):
        self.server = server
        self.station_id = station_id
        self.conn = conn
        self.my_ip = my_ip
        self.call_id = secrets.token_hex(8) + "@" + my_ip
        self.from_tag = secrets.token_hex(4)
        self.to_tag = ""
        self.cseq = 1
        self.remote_uri = ""
        self.from_hdr = ""
        self.to_hdr = ""
        self.inbound = None              # the station's INVITE when we answer its ring
        self.media = {}
        self.audio_sock = self.video_sock = None
        self.publisher = None
        self.answered = threading.Event()
        self.failed = ""
        self.closed = False
        self.seq = random.randint(0, 65535)
        self.ts = random.randint(0, 2 ** 31)
        self.ssrc = random.randint(1, 2 ** 31)

    def open_rtp(self):
        for port in range(RTP_PORTS[0], RTP_PORTS[1] - 2, 4):
            a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            v = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                a.bind(("0.0.0.0", port))
                v.bind(("0.0.0.0", port + 2))
                self.audio_sock, self.video_sock = a, v
                return
            except OSError:
                a.close()
                v.close()
        raise OSError("no free RTP port in 41000-41099")

    def start_rtp_forwarding(self):
        def pump(sock, channel):
            sock.settimeout(1.0)
            while not self.closed:
                try:
                    pkt, addr = sock.recvfrom(65535)
                except socket.timeout:
                    continue
                except OSError:
                    return
                if addr[0] != self.media.get("ip") and addr[0] != self.server.station_host(self.station_id):
                    continue              # only the station's own media
                if self.publisher and not self.publisher.send(channel, pkt):
                    self.hangup()
                    return
        threading.Thread(target=pump, args=(self.video_sock, 0), daemon=True).start()
        threading.Thread(target=pump, args=(self.audio_sock, 2), daemon=True).start()

    def send_talk(self, alaw: bytes):
        """Browser microphone (A-law from go2rtc) -> µ-law RTP to the station, 20 ms per packet."""
        if not self.media.get("audio") or not self.audio_sock:
            return
        ulaw = alaw.translate(ALAW_TO_ULAW)
        for i in range(0, len(ulaw), 160):
            chunk = ulaw[i:i + 160]
            pkt = struct.pack(">BBHII", 0x80, 0, self.seq & 0xFFFF, self.ts & 0xFFFFFFFF, self.ssrc) + chunk
            self.seq += 1
            self.ts += len(chunk)
            try:
                self.audio_sock.sendto(pkt, (self.media["ip"], self.media["audio"]))
            except OSError:
                return

    def send_dtmf(self, digit: str):
        """SIP INFO (application/dtmf-relay) and RTP telephone-event PT 101 - the station accepts both."""
        body = f"Signal={digit}\r\nDuration=160\r\n"
        self._in_dialog("INFO", [("Content-Type", "application/dtmf-relay")], body)
        self.send_rtp_dtmf(digit)

    def send_rtp_dtmf(self, digit: str):
        events = {**{str(i): i for i in range(10)}, "*": 10, "#": 11}
        if digit not in events or not self.media.get("audio") or not self.audio_sock:
            return
        ts = self.ts & 0xFFFFFFFF
        for i, (end, dur) in enumerate([(0, 160), (0, 320), (0, 480), (1, 640), (1, 640), (1, 640)]):
            payload = struct.pack(">BBH", events[digit], (0x80 if end else 0) | 10, dur)
            pkt = struct.pack(">BBHII", 0x80, (0x80 if i == 0 else 0) | 101, self.seq & 0xFFFF, ts, self.ssrc) + payload
            self.seq += 1
            try:
                self.audio_sock.sendto(pkt, (self.media["ip"], self.media["audio"]))
            except OSError:
                return
            time.sleep(0.02)
        self.ts += 640

    def _in_dialog(self, method: str, extra: list = None, body: str = ""):
        if self.inbound:
            # dialog the station opened: its From/To swap for our requests
            frm, to, uri = self.to_hdr, self.from_hdr, self.remote_uri
        else:
            frm, to, uri = self.from_hdr, self.to_hdr, self.remote_uri
        self.cseq += 1
        headers = [("Via", f"SIP/2.0/TCP {self.my_ip}:{SIP_PORT};branch=z9hG4bK{secrets.token_hex(6)};rport"),
                   ("Max-Forwards", "70"), ("From", frm), ("To", to), ("Call-ID", self.call_id),
                   ("CSeq", f"{self.cseq} {method}"), ("User-Agent", "AJ Netweb Intercom")]
        self.server.send(self.conn, build(f"{method} {uri} SIP/2.0", headers + (extra or []), body))

    def hangup(self):
        if self.closed:
            return
        self.closed = True
        try:
            if self.answered.is_set():
                self._in_dialog("BYE")
        except OSError:
            pass
        for s in (self.audio_sock, self.video_sock):
            if s:
                s.close()
        if self.publisher:
            self.publisher.close()
        self.server.call_ended(self)


class SipServer:
    """Registrar for the secured stations + call control. One instance per add-on (thread-safe)."""

    def __init__(self, on_ring=None, station_host=None, station_sip_user=None):
        self.on_ring = on_ring or (lambda station_id: None)
        self._station_host = station_host or (lambda station_id: "")
        # number the station answers on its own SIP port: its building number (999 by default on these stations)
        self._station_sip_user = station_sip_user or (lambda station_id: "999")
        self.lock = threading.Lock()
        self.regs = {}            # station_id -> {"conn", "contact", "addr", "expires"}
        self.nonces = {}          # conn id -> nonce
        self.calls = {}           # call_id -> Call
        self.pending = {}         # station_id -> (conn, INVITE msg) while the station rings
        self.waiters = {}         # (call_id, cseq) -> [event, response]
        self.direct = {}          # station_id -> {"conn", "contact", "addr"}: firmware without the HA service
        self.last_call = {}       # station_id -> time our last call with it started or ended


    def station_host(self, station_id: str) -> str:
        return self._station_host(station_id)

    # -- transport
    def send(self, conn, data: bytes):
        with self.lock:
            conn.sendall(data)

    def serve(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", SIP_PORT))
        srv.listen(16)
        log.info("Door-station SIP registrar listening on TCP %s", SIP_PORT)
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=self._reader, args=(conn, addr), daemon=True).start()

    def _reader(self, conn, addr):
        buf = b""
        conn.settimeout(600)
        try:
            while True:
                chunk = conn.recv(65535)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 262144:
                    break                                   # nonsense / flood
                while b"\r\n\r\n" in buf:
                    head, rest = buf.split(b"\r\n\r\n", 1)
                    m = re.search(rb"(?im)^(?:content-length|l)\s*:\s*(\d+)", head)
                    cl = int(m.group(1)) if m else 0
                    if len(rest) < cl:
                        break
                    raw = (head + b"\r\n\r\n" + rest[:cl]).decode("utf-8", "replace")
                    buf = rest[cl:]
                    if head.strip():
                        self._handle(conn, addr, parse_message(raw))
                buf = buf.lstrip(b"\r\n")                   # keep-alive CRLFs
        except (OSError, ValueError) as e:
            log.debug("SIP connection %s closed: %s", addr[0], e)
        finally:
            with self.lock:
                for sid, reg in list(self.regs.items()):
                    if reg["conn"] is conn:
                        self.regs.pop(sid, None)
                for sid, d in list(self.direct.items()):
                    if d["conn"] is conn:
                        self.direct.pop(sid, None)
            try:
                conn.close()
            except OSError:
                pass

    # -- requests from stations
    def _station_for_user(self, username: str):
        for sid, acc in load_secrets().items():
            if isinstance(acc, dict) and acc.get("username") == username:
                return sid, acc
        return None, None

    def _station_for_conn(self, conn):
        with self.lock:
            for sid, reg in list(self.regs.items()) + list(self.direct.items()):
                if reg["conn"] is conn:
                    return sid
        return None

    def _direct_link(self, station_id: str) -> dict:
        """TCP link to the station's own SIP port (stations whose firmware cannot register: no password there,
        so the door-station VLAN rule is what protects it)."""
        with self.lock:
            d = self.direct.get(station_id)
        if d:
            return d
        host = self.station_host(station_id)
        if not host:
            raise ConnectionError("unknown door station")
        conn = socket.create_connection((host, DIRECT_SIP_PORT), timeout=5)
        conn.settimeout(None)
        user = re.sub(r"[^0-9A-Za-z_.-]", "", str(self._station_sip_user(station_id) or "999")) or "999"
        d = {"conn": conn, "contact": f"sip:{user}@{host}:{DIRECT_SIP_PORT};transport=tcp",
             "addr": (host, DIRECT_SIP_PORT), "expires": float("inf"), "username": ""}
        with self.lock:
            self.direct[station_id] = d
        threading.Thread(target=self._reader, args=(conn, d["addr"]), daemon=True).start()
        log.info("Door station %s: no SIP registration - calling its SIP port %s directly", station_id,
                 DIRECT_SIP_PORT)
        return d

    def _station_for_peer(self, msg, addr):
        """A registered station may open a second TCP connection for its call: same account, same address."""
        m = re.search(r"sip:([^@;>]+)@", hdr(msg, "from"))
        user = m.group(1) if m else ""
        with self.lock:
            for sid, reg in self.regs.items():
                if reg.get("username") == user and reg["addr"][0] == addr[0] and reg["expires"] > time.time():
                    return sid
        return None

    def _handle(self, conn, addr, msg):
        if "status" in msg:
            key = (hdr(msg, "call-id"), msg["cseq_num"])
            w = self.waiters.get(key)
            if w and msg["status"] >= 200:
                w[1] = msg
                w[0].set()
            return
        method = msg["method"]
        if method == "REGISTER":
            return self._register(conn, addr, msg)
        sid = self._station_for_conn(conn) or self._station_for_peer(msg, addr)
        if not sid:
            # only registered (authenticated) stations may do anything else
            self.send(conn, response_to(msg, "403 Forbidden"))
            return
        if method == "OPTIONS":
            self.send(conn, response_to(msg, "200 OK"))
        elif method == "INVITE":
            self.send(conn, response_to(msg, "100 Trying"))
            tag = secrets.token_hex(4)
            msg["_to_tag"] = tag
            self.send(conn, response_to(msg, "180 Ringing", to_tag=tag))
            with self.lock:
                self.pending[sid] = (conn, msg)
            log.info("Door station %s is calling (ring)", sid)
            threading.Thread(target=self.on_ring, args=(sid,), daemon=True).start()
        elif method in ("CANCEL", "BYE"):
            self.send(conn, response_to(msg, "200 OK"))
            cid = hdr(msg, "call-id")
            with self.lock:
                p = self.pending.get(sid)
                if p and hdr(p[1], "call-id") == cid:
                    self.pending.pop(sid, None)
                    if method == "CANCEL":
                        conn.sendall(response_to(p[1], "487 Request Terminated", to_tag=p[1]["_to_tag"]))
                call = self.calls.get(cid)
            if call:
                call.answered.clear()                     # the station hung up: no BYE back
                call.hangup()
        elif method == "ACK":
            pass
        else:
            self.send(conn, response_to(msg, "200 OK" if method == "INFO" else "501 Not Implemented"))

    def _register(self, conn, addr, msg):
        m = re.search(r"sip:([^@;>]+)@", hdr(msg, "to"))
        username = m.group(1) if m else ""
        sid, acc = self._station_for_user(username)
        nonce = self.nonces.get(id(conn))
        auth = hdr(msg, "authorization")
        if not sid or not nonce or not digest_ok(auth, "REGISTER", acc["password"], acc["username"], nonce):
            if auth and sid:
                log.warning("Door station %s: wrong SIP password from %s", sid, addr[0])
            nonce = secrets.token_hex(16)
            self.nonces[id(conn)] = nonce
            self.send(conn, response_to(msg, "401 Unauthorized",
                                        [("WWW-Authenticate", f'Digest realm="{REALM}", nonce="{nonce}", algorithm=MD5')],
                                        to_tag=secrets.token_hex(4)))
            return
        expires = 300
        em = re.search(r"expires=(\d+)", hdr(msg, "contact")) or re.match(r"(\d+)", hdr(msg, "expires", "300"))
        if em:
            expires = int(em.group(1))
        contact = re.search(r"<([^>]+)>", hdr(msg, "contact"))
        with self.lock:
            if expires == 0:
                self.regs.pop(sid, None)
            else:
                self.regs[sid] = {"conn": conn, "contact": contact.group(1) if contact else f"sip:{username}@{addr[0]}",
                                  "addr": addr, "expires": time.time() + expires, "username": username}
        self.send(conn, response_to(msg, "200 OK", [("Contact", f"{hdr(msg, 'contact')};expires={expires}"),
                                                    ("Expires", str(expires))], to_tag=secrets.token_hex(4)))
        if expires:
            log.info("Door station %s registered from %s", sid, addr[0])

    # -- status for the UI
    def registered(self, station_id: str) -> bool:
        with self.lock:
            reg = self.regs.get(station_id)
            return bool(reg and reg["expires"] > time.time())

    def ringing(self, station_id: str) -> bool:
        with self.lock:
            return station_id in self.pending

    # -- calls
    def _wait(self, call_id: str, cseq: int, timeout: float):
        ev = threading.Event()
        self.waiters[(call_id, cseq)] = [ev, None]
        ev.wait(timeout)
        return self.waiters.pop((call_id, cseq), [None, None])[1]

    def start_call(self, station_id: str, rtsp_output, allow_direct: bool = True) -> Call:
        """Answer the station's ring if it rings, else call it; publish its media to go2rtc."""
        with self.lock:
            reg = self.regs.get(station_id)
            pending = self.pending.pop(station_id, None)
        if reg and not pending and allow_direct and calls_direct(station_id):
            reg = None                       # signed in only for its rings: our own calls go to its port 5060
        if not reg:
            if not allow_direct:
                raise ConnectionError("the door station is not registered - press 'Secure this station' again")
            reg = self._direct_link(station_id)
        conn = pending[0] if pending else reg["conn"]
        my_ip = conn.getsockname()[0]
        call = Call(self, station_id, conn, my_ip)
        with self.lock:
            self.last_call[station_id] = time.time()
        call.open_rtp()
        a_port, v_port = call.audio_sock.getsockname()[1], call.video_sock.getsockname()[1]
        offer = sdp_offer(my_ip, a_port, v_port)
        if pending:
            inv = pending[1]
            call.inbound = inv
            call.call_id = hdr(inv, "call-id")
            call.from_hdr, call.to_hdr = hdr(inv, "from"), hdr(inv, "to") + f";tag={inv['_to_tag']}"
            cm = re.search(r"<([^>]+)>", hdr(inv, "contact"))
            call.remote_uri = cm.group(1) if cm else reg["contact"]
            call.media = sdp_media(inv["body"])
            with self.lock:
                self.calls[call.call_id] = call
            self.send(conn, response_to(inv, "200 OK", [("Contact", f"<sip:ajn@{my_ip}:{SIP_PORT};transport=tcp>"),
                                                        ("Content-Type", "application/sdp")], offer,
                                        to_tag=inv["_to_tag"]))
        else:
            call.remote_uri = reg["contact"]
            call.from_hdr = f"<sip:ajn@{my_ip}>;tag={call.from_tag}"
            call.to_hdr = f"<{reg['contact'].split(';')[0]}>"
            with self.lock:
                self.calls[call.call_id] = call
            headers = [("Via", f"SIP/2.0/TCP {my_ip}:{SIP_PORT};branch=z9hG4bK{secrets.token_hex(6)};rport"),
                       ("Max-Forwards", "70"), ("From", call.from_hdr), ("To", call.to_hdr),
                       ("Call-ID", call.call_id), ("CSeq", f"{call.cseq} INVITE"),
                       ("Contact", f"<sip:ajn@{my_ip}:{SIP_PORT};transport=tcp>"),
                       ("Allow", "INVITE, ACK, BYE, CANCEL, INFO, OPTIONS"), ("User-Agent", "AJ Netweb Intercom"),
                       ("Content-Type", "application/sdp")]
            self.send(conn, build(f"INVITE {call.remote_uri} SIP/2.0", headers, offer))
            resp = self._wait(call.call_id, call.cseq, CALL_TIMEOUT)
            if not resp or resp["status"] != 200:
                call.hangup()
                raise ConnectionError(f"the door station did not answer ({resp['first'] if resp else 'timeout'})")
            tm = re.search(r";tag=([^;\s]+)", hdr(resp, "to"))
            call.to_hdr = hdr(resp, "to") if tm else call.to_hdr
            cm = re.search(r"<([^>]+)>", hdr(resp, "contact"))
            if cm:
                call.remote_uri = cm.group(1)
            call.media = sdp_media(resp["body"])
            ack = [("Via", f"SIP/2.0/TCP {my_ip}:{SIP_PORT};branch=z9hG4bK{secrets.token_hex(6)};rport"),
                   ("Max-Forwards", "70"), ("From", call.from_hdr), ("To", call.to_hdr),
                   ("Call-ID", call.call_id), ("CSeq", f"{call.cseq} ACK")]
            self.send(conn, build(f"ACK {call.remote_uri} SIP/2.0", ack))
        if not call.media.get("ip"):
            call.media["ip"] = reg["addr"][0]
        call.answered.set()
        if rtsp_output is None:
            return call                      # control call (door open by DTMF): no picture needed
        try:
            call.publisher = RtspPublisher(rtsp_output, call.media.get("video_fmtp") or "packetization-mode=1")
        except (OSError, ValueError, ConnectionError):
            call.hangup()
            raise
        call.start_rtp_forwarding()
        log.info("Live call with door station %s started", station_id)
        return call

    def busy_with(self, station_id: str, quiet: float = 30.0) -> bool:
        """True while we have a call with this station, and for `quiet` seconds after it: the station writes every
        call (also ours: live view, talk, door open by DTMF) as a "Talk" passage record, which is not a visitor."""
        with self.lock:
            if any(c.station_id == station_id and not c.closed for c in self.calls.values()):
                return True
            return time.time() - self.last_call.get(station_id, 0) < quiet

    def active_call(self, station_id: str):
        with self.lock:
            return next((c for c in self.calls.values() if c.station_id == station_id and not c.closed), None)

    def call_ended(self, call: Call):
        with self.lock:
            self.calls.pop(call.call_id, None)
            self.last_call[call.station_id] = time.time()
        log.info("Live call with door station %s ended", call.station_id)

    def reject_ring(self, station_id: str):
        with self.lock:
            p = self.pending.pop(station_id, None)
        if p:
            self.send(p[0], response_to(p[1], "486 Busy Here", to_tag=p[1]["_to_tag"]))

    # -- relay socket (go2rtc exec children: sip_relay.py)
    def serve_relay(self):
        try:
            os.unlink(RELAY_SOCKET)
        except OSError:
            pass
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(RELAY_SOCKET)
        os.chmod(RELAY_SOCKET, 0o600)
        srv.listen(8)
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=self._relay_client, args=(conn,), daemon=True).start()

    def _relay_client(self, conn):
        call = None
        try:
            line = b""
            while not line.endswith(b"\n") and len(line) < 2048:
                ch = conn.recv(1)
                if not ch:
                    return
                line += ch
            req = json.loads(line)
            sid = str(req.get("station") or "")
            if req.get("mode") == "video":
                call = self.start_call(sid, str(req.get("output") or ""))
                conn.sendall(b"ok\n")
                while not call.closed:
                    if not conn.recv(1024):            # relay killed by go2rtc = nobody watches any more
                        break
            elif req.get("mode") == "talk":
                conn.sendall(b"ok\n")
                while True:
                    data = conn.recv(1600)
                    if not data:
                        break
                    active = self.active_call(sid)
                    if active:
                        active.send_talk(data)
        except (OSError, ValueError, ConnectionError) as e:
            log.warning("Door station live call: %s", e)
            try:
                conn.sendall(f"error {e}\n".encode())
            except OSError:
                pass
        finally:
            if call:
                call.hangup()
            conn.close()


# ------------------------------------------------------------------ checks used by "Secure this station"
def sip_answers_without_password(host: str, port: int, timeout: float = 4.0) -> bool:
    """Does the station answer a plain INVITE with 200 OK (the open hole)? Hangs up at once if it does."""
    try:
        s = socket.create_connection((host, port), timeout=timeout)
    except OSError:
        return False
    me = s.getsockname()[0]
    cid, tag = secrets.token_hex(8), secrets.token_hex(4)
    sdp = sdp_offer(me, 9, 9)                           # discard ports: no media is wanted
    inv = build(f"INVITE sip:999@{host}:{port} SIP/2.0", [
        ("Via", f"SIP/2.0/TCP {me}:5099;branch=z9hG4bK{secrets.token_hex(6)}"), ("Max-Forwards", "70"),
        ("From", f"<sip:check@{me}>;tag={tag}"), ("To", f"<sip:999@{host}>"), ("Call-ID", cid),
        ("CSeq", "1 INVITE"), ("Contact", f"<sip:check@{me}:5099;transport=tcp>"),
        ("Content-Type", "application/sdp")], sdp)
    answered = False
    try:
        s.sendall(inv)
        deadline = time.time() + timeout
        buf = b""
        while time.time() < deadline:
            s.settimeout(max(0.1, deadline - time.time()))
            chunk = s.recv(8192)
            if not chunk:
                break
            buf += chunk
            m = re.search(rb"SIP/2\.0 (\d{3})", buf)
            if m and int(m.group(1)) >= 200:
                answered = m.group(1) == b"200"
                if answered:
                    to = re.search(rb"(?im)^To:\s*(.*)$", buf)
                    bye_to = to.group(1).decode("latin1").strip() if to else f"<sip:999@{host}>"
                    s.sendall(build(f"BYE sip:999@{host}:{port} SIP/2.0", [
                        ("Via", f"SIP/2.0/TCP {me}:5099;branch=z9hG4bK{secrets.token_hex(6)}"),
                        ("Max-Forwards", "70"), ("From", f"<sip:check@{me}>;tag={tag}"), ("To", bye_to),
                        ("Call-ID", cid), ("CSeq", "2 BYE")]))
                break
    except OSError:
        pass
    finally:
        s.close()
    return answered


def port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def local_ip_towards(host: str) -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((host, 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()
