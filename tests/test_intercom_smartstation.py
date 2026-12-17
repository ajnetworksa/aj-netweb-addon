"""Smart-station door stations: SIP registrar with password, ring, live call published to go2rtc, security checks."""
import hashlib
import re
import socket
import threading
import time

import pytest


@pytest.fixture
def sip(load_addon_module, monkeypatch, tmp_path):
    m = load_addon_module("ajnetweb_intercom", "sip_station")
    monkeypatch.setattr(m, "SECRETS_FILE", str(tmp_path / "secrets.json"))
    return m


@pytest.fixture
def ss(load_addon_module):
    return load_addon_module("ajnetweb_intercom", "intercom_smartstation")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def read_msg(conn, timeout=3):
    conn.settimeout(timeout)
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += conn.recv(4096)
    head, rest = buf.split(b"\r\n\r\n", 1)
    m = re.search(rb"(?i)content-length:\s*(\d+)", head)
    cl = int(m.group(1)) if m else 0
    while len(rest) < cl:
        rest += conn.recv(4096)
    return (head + b"\r\n\r\n" + rest[:cl]).decode()


def register(conn, user, password=None, nonce=None):
    auth = ""
    if nonce:
        ha1 = hashlib.md5(f"{user}:ajnetweb:{password}".encode()).hexdigest()
        ha2 = hashlib.md5(b"REGISTER:sip:127.0.0.1").hexdigest()
        resp = hashlib.md5(f"{ha1}:{nonce}:{ha2}".encode()).hexdigest()
        auth = (f'Authorization: Digest username="{user}", realm="ajnetweb", nonce="{nonce}", '
                f'uri="sip:127.0.0.1", response="{resp}"\r\n')
    conn.sendall((f"REGISTER sip:127.0.0.1 SIP/2.0\r\nVia: SIP/2.0/TCP 127.0.0.1:5999;branch=z9hG4bK1\r\n"
                  f"From: <sip:{user}@127.0.0.1>;tag=a\r\nTo: <sip:{user}@127.0.0.1>\r\nCall-ID: reg1\r\n"
                  f"CSeq: {2 if nonce else 1} REGISTER\r\nContact: <sip:{user}@127.0.0.1:5999;transport=tcp>\r\n"
                  f"Expires: 300\r\n{auth}Content-Length: 0\r\n\r\n").encode())
    return read_msg(conn)


@pytest.fixture
def running(sip, monkeypatch):
    port = free_port()
    monkeypatch.setattr(sip, "SIP_PORT", port)
    rings = []
    srv = sip.SipServer(on_ring=rings.append, station_host=lambda sid: "127.0.0.1")
    threading.Thread(target=srv.serve, daemon=True).start()
    time.sleep(0.2)
    return srv, port, rings


def test_wrong_or_missing_password_is_refused(sip, running):
    srv, port, _ = running
    acc = sip.account_for("door_1")
    c = socket.create_connection(("127.0.0.1", port))
    r = register(c, acc["username"])
    assert r.startswith("SIP/2.0 401")
    nonce = re.search(r'nonce="([^"]+)"', r).group(1)
    assert register(c, acc["username"], "wrong", nonce).startswith("SIP/2.0 401")
    assert not srv.registered("door_1")
    # anything else from an unregistered connection is forbidden (no open door through us)
    c.sendall(b"INVITE sip:x@127.0.0.1 SIP/2.0\r\nVia: SIP/2.0/TCP 1.2.3.4;branch=z9hG4bKx\r\nFrom: <sip:a@b>;tag=1\r\n"
              b"To: <sip:x@127.0.0.1>\r\nCall-ID: c1\r\nCSeq: 1 INVITE\r\nContent-Length: 0\r\n\r\n")
    assert read_msg(c).startswith("SIP/2.0 403")


def fake_rtsp():
    """Minimal go2rtc RTSP endpoint: accepts ANNOUNCE/SETUP/RECORD and collects interleaved frames."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = {"methods": [], "frames": []}

    def run():
        c, _ = srv.accept()
        buf = b""
        c.settimeout(5)
        try:
            while True:
                data = c.recv(65535)
                if not data:
                    return
                buf += data
                while buf:
                    if buf[:1] == b"$":
                        if len(buf) < 4:
                            break
                        n = int.from_bytes(buf[2:4], "big")
                        if len(buf) < 4 + n:
                            break
                        got["frames"].append((buf[1], buf[4:4 + n]))
                        buf = buf[4 + n:]
                        continue
                    if b"\r\n\r\n" not in buf:
                        break
                    head, rest = buf.split(b"\r\n\r\n", 1)
                    m = re.search(rb"Content-Length:\s*(\d+)", head)
                    cl = int(m.group(1)) if m else 0
                    buf = rest[cl:]
                    method = head.split(b" ", 1)[0].decode()
                    got["methods"].append(method)
                    cseq = re.search(rb"CSeq:\s*(\d+)", head).group(1).decode()
                    c.sendall(f"RTSP/1.0 200 OK\r\nCSeq: {cseq}\r\nSession: s1\r\n\r\n".encode())
        except OSError:
            return
    threading.Thread(target=run, daemon=True).start()
    return f"rtsp://127.0.0.1:{srv.getsockname()[1]}/abc", got


def test_ring_then_live_call_publishes_station_media(sip, running):
    srv, port, rings = running
    acc = sip.account_for("door_1")
    st = socket.create_connection(("127.0.0.1", port))
    nonce = re.search(r'nonce="([^"]+)"', register(st, acc["username"])).group(1)
    assert register(st, acc["username"], acc["password"], nonce).startswith("SIP/2.0 200")
    assert srv.registered("door_1")

    # someone presses the call button: the station calls the add-on
    station_rtp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    station_rtp.bind(("127.0.0.1", 0))
    sp = station_rtp.getsockname()[1]
    sdp = (f"v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=-\r\nc=IN IP4 127.0.0.1\r\nt=0 0\r\nm=audio {sp} RTP/AVP 0\r\n"
           f"m=video {sp} RTP/AVP 96\r\na=fmtp:96 packetization-mode=1;profile-level-id=640028\r\n")
    st.sendall((f"INVITE sip:ajn@127.0.0.1 SIP/2.0\r\nVia: SIP/2.0/TCP 127.0.0.1:5999;branch=z9hG4bK2\r\n"
                f"From: <sip:{acc['username']}@127.0.0.1>;tag=st\r\nTo: <sip:ajn@127.0.0.1>\r\nCall-ID: ring1\r\n"
                f"CSeq: 1 INVITE\r\nContact: <sip:{acc['username']}@127.0.0.1:5999;transport=tcp>\r\n"
                f"Content-Type: application/sdp\r\nContent-Length: {len(sdp)}\r\n\r\n{sdp}").encode())
    assert read_msg(st).startswith("SIP/2.0 100")
    assert read_msg(st).startswith("SIP/2.0 180")
    time.sleep(0.2)
    assert rings == ["door_1"] and srv.ringing("door_1")

    out, got = fake_rtsp()
    call = srv.start_call("door_1", out)
    ok = read_msg(st)
    assert ok.startswith("SIP/2.0 200") and "c=IN IP4" in ok
    assert got["methods"][:4] == ["ANNOUNCE", "SETUP", "SETUP", "RECORD"]

    # station media reaches go2rtc unchanged (video on channel 0)
    video_port = int(re.search(r"m=video (\d+)", ok).group(1))
    pkt = bytes([0x80, 96, 0, 1]) + b"\x00" * 8 + b"\x65hello"
    station_rtp.sendto(pkt, ("127.0.0.1", video_port))
    for _ in range(30):
        if got["frames"]:
            break
        time.sleep(0.05)
    assert got["frames"] and got["frames"][0] == (0, pkt)

    # hanging up sends BYE inside the dialog
    call.hangup()
    bye = read_msg(st)
    assert bye.startswith("BYE ") and "Call-ID: ring1" in bye


def test_check_finds_the_open_sip_hole(sip):
    """A station that answers anyone with 200 OK is reported (and hung up on)."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    seen = []

    def station():
        c, _ = srv.accept()
        req = read_msg(c)
        seen.append(req.split(" ", 1)[0])
        cid = re.search(r"Call-ID: (\S+)", req).group(1)
        c.sendall(f"SIP/2.0 200 OK\r\nCall-ID: {cid}\r\nCSeq: 1 INVITE\r\nTo: <sip:999@x>;tag=z\r\n"
                  f"Content-Length: 0\r\n\r\n".encode())
        seen.append(read_msg(c).split(" ", 1)[0])
    threading.Thread(target=station, daemon=True).start()
    assert sip.sip_answers_without_password("127.0.0.1", srv.getsockname()[1]) is True
    time.sleep(0.2)
    assert seen == ["INVITE", "BYE"]
    assert sip.sip_answers_without_password("127.0.0.1", free_port()) is False


def test_accounts_are_random_unique_and_private(sip):
    a, b = sip.account_for("a"), sip.account_for("b")
    assert a["username"] != b["username"] and len(a["password"]) >= 20
    assert sip.account_for("a") == a
    import os
    import stat
    assert stat.S_IMODE(os.stat(sip.SECRETS_FILE).st_mode) == 0o600
    sip.forget_account("a")
    assert sip.account_for("a", create=False) == {}


def test_alaw_to_ulaw_keeps_silence_and_sign(sip):
    # G.711 reference values: A-law 0xD5 = +8, 0x55 = -8, 0xAA = +32256 (loudest)
    assert sip.ALAW_TO_ULAW[0xD5] == 0xFE and sip.ALAW_TO_ULAW[0x55] == 0x7E
    assert sip.ALAW_TO_ULAW[0xAA] == 0x80 and sip.ALAW_TO_ULAW[0x2A] == 0x00
    assert len(sip.ALAW_TO_ULAW) == 256


def test_station_config_points_sip_at_the_addon_and_hides_nothing_in_steps(ss):
    c = ss.SmartStationClient({"id": "door_1", "host": "192.0.2.9", "door_1_name": "Gate"})
    cfg = c.ha_service_config("Main Gate", {"username": "ajn1234", "password": "secret-pw"}, "192.0.2.5",
                              {"username": "door", "password": "mq"})
    assert cfg["sip"]["mode"] == "server_register" and cfg["sip"]["registrar_host"] == "192.0.2.5"
    assert cfg["sip"]["registrar_port"] == 5070 and cfg["sip"]["transport"] == "tcp"
    assert cfg["mqtt"]["enabled"] and cfg["mqtt"]["base_topic"] == "ajnetweb/main_gate"
    no_mqtt = c.ha_service_config("Main Gate", {"username": "u", "password": "p"}, "192.0.2.5", {})
    assert no_mqtt["mqtt"] == {"enabled": False}

    calls = []

    class FakeApi(ss.SmartStationClient):
        def login(self):
            calls.append("login")

        def api(self, method, path, body=None):
            calls.append(path)
            return {}
    steps = FakeApi({"id": "door_1", "host": "192.0.2.9"}).secure(
        "Main Gate", {"username": "ajn1", "password": "secret-pw"}, "192.0.2.5", {})
    assert "/device/SipManager/SetClientConfig" in calls and "/device/sip-server/settings/set" in calls
    assert "secret-pw" not in repr(steps)


def test_entities_from_station_mqtt_are_found(ss):
    c = ss.SmartStationClient({"id": "d", "host": "h"})
    states = [{"entity_id": "lock.aj_main_gate_gate"}, {"entity_id": "event.aj_main_gate_doorbell"},
              {"entity_id": "lock.other_door"}]
    assert c.guess_entities(states, "Main Gate") == {"door_1_action": "lock.aj_main_gate_gate",
                                                     "ring_entity": "event.aj_main_gate_doorbell"}


def test_go2rtc_sources_use_the_relay_not_passwords(ss):
    c = ss.SmartStationClient({"id": "door_1", "host": "h", "password": "webpw"})
    srcs = c.go2rtc_sources()
    assert srcs[0].startswith("exec:/usr/bin/python3 -I /app/sip_relay.py video door_1 {output}")
    assert "#backchannel=1" in srcs[1] and all("webpw" not in s for s in srcs)


def test_live_station_answers_are_understood(ss):
    """Answers as seen on a live 999-1 / AI_363-V14 / H26B-V291.7551000 station."""
    c = ss.SmartStationClient({"id": "d", "host": "192.0.2.9"})
    calls = {}

    class R:
        def __init__(self, body):
            self.status_code, self._b, self.headers, self.content = 200, body, {"content-type": "application/json"}, b""

        def json(self):
            return self._b

    def get(url, timeout=None):
        return R(calls[url.split("/api", 1)[1]])
    c.session.get = get
    c._logged_in = 9e18
    calls["/device/DeviceInfo"] = {"code": "success", "data": [
        {"label": "Type:", "value": "999-1"}, {"label": "Serial:", "value": "SN123"},
        {"label": "Software Ver.:", "value": "H26B-V291.7551000"}]}
    info = c.get_device_info()
    assert info["model"] == "999-1" and info["serial"] == "SN123" and info["firmware"].startswith("H26B")
    calls["/device/ThirdPartyPlatform/GetCapabilities"] = {"code": "success", "data": [
        {"id": "home_assistant", "installed": False, "configurable": False}]}
    assert c.ha_service_available() is False
    calls["/device/ThirdPartyPlatform/GetCapabilities"] = {"code": "success", "data": [
        {"id": "home_assistant", "installed": True}]}
    assert c.ha_service_available() is True


def test_passage_records_become_events(ss):
    ev = ss.SmartStationClient.record_event
    people = {"by_id": {"2": "Ahmed"}, "by_card": {"0000000008455560": "Ahmed"}}
    assert ev({"mode": "Talk"})["event"] == "ring"
    card = ev({"mode": "Card", "name": "0000000008455560"}, people)
    assert card["event"] == "card_swiped" and card["person"] == "Ahmed"
    assert ev({"mode": "Card", "name": "8455560"}, people)["person"] == "Ahmed"          # padded to 16 digits
    denied = ev({"mode": "Illegal card", "name": "123"})
    assert denied["event"] == "access_denied" and denied["method"] == "card"
    face = ev({"mode": "Face", "name": "2 "}, people)
    assert face == {"event": "access_granted", "method": "face", "person": "Ahmed", "source": "passage_records"}
    assert ev({"mode": "Face", "name": "7"})["person"] == "User 7"
    assert ev({"mode": "Password"}) is None


def test_people_names_from_user_manager(ss):
    c = ss.SmartStationClient({"id": "d", "host": "h"})
    c.api = lambda m, p, b=None: [
        {"id": 1, "name": "", "employeeID": "1", "credentials": {"faces": [{}], "cards": []}},
        {"id": 2, "name": "Ahmed", "employeeID": "2",
         "credentials": {"cards": [{"value": "0000000008455560"}]}}]
    p = c.people()
    assert p["by_id"] == {"1": "User 1", "2": "Ahmed"} and p["by_card"] == {"0000000008455560": "Ahmed"}
    c.api = lambda *a, **k: (_ for _ in ()).throw(AssertionError("cached"))
    assert c.people() is p


def test_secure_without_ha_service_keeps_live_view(ss):
    calls = []

    class S(ss.SmartStationClient):
        def login(self):
            pass

        def ha_service_available(self):
            return False

        def api(self, method, path, body=None):
            calls.append((path, body))
            return {}
    c = S({"id": "d", "host": "h"})
    steps = c.secure("Gate", {"username": "u", "password": "p"}, "192.0.2.5", {})
    assert c.mode == "direct"
    assert any(p == "/device/sip-server/settings/set" for p, _ in calls)
    # the station's own SIP client is switched ON (never off - it is the only live view) and signs in to the add-on,
    # so a visitor's call rings in Home Assistant at once
    cfg = next(b for p, b in calls if p == "/device/SipManager/SetClientConfig")
    assert cfg["enabled"] is True and cfg["transport"] == "TCP"
    assert (cfg["serverAddress"], cfg["serverPort"], cfg["username"], cfg["password"]) == ("192.0.2.5", 5070, "u", "p")
    assert any("not in this firmware" in (s["detail"] or "") for s in steps)
    assert all("p" != s["detail"] for s in steps)


def test_station_signed_in_for_rings_is_still_called_on_5060(sip, tmp_path):
    """A station whose own client signs in only for rings ("client" mode): our calls go to its port 5060."""
    acc = sip.account_for("door_1")
    srv = sip.SipServer(station_host=lambda sid: "127.0.0.1")
    srv.regs["door_1"] = {"conn": None, "contact": "sip:x@127.0.0.1:1;transport=tcp", "addr": ("127.0.0.1", 1)}
    used = []
    srv._direct_link = lambda sid: used.append(sid) or (_ for _ in ()).throw(ConnectionError("no station here"))
    assert not sip.calls_direct("door_1")
    sip.set_account_mode("door_1", "client")
    assert sip.calls_direct("door_1") and sip.account_for("door_1") == {**acc, "mode": "client"}
    with pytest.raises(ConnectionError):
        srv.start_call("door_1", None)
    assert used == ["door_1"]


def test_direct_sip_call_without_registration(sip, monkeypatch):
    """No HA service: the add-on calls the station's own SIP port and publishes the call like a registered one."""
    st = socket.socket()
    st.bind(("127.0.0.1", 0))
    st.listen(1)
    monkeypatch.setattr(sip, "DIRECT_SIP_PORT", st.getsockname()[1])
    srv = sip.SipServer(station_host=lambda sid: "127.0.0.1")
    seen = []

    def station():
        c, _ = st.accept()
        inv = read_msg(c)
        seen.append(inv.split(" ", 2)[:2])
        cid = re.search(r"Call-ID: (\S+)", inv).group(1)
        sdp = "v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 40000 RTP/AVP 0\r\nm=video 40002 RTP/AVP 96\r\n"
        c.sendall((f"SIP/2.0 200 OK\r\nCall-ID: {cid}\r\nCSeq: 1 INVITE\r\nTo: <sip:door@127.0.0.1>;tag=s\r\n"
                   f"Content-Type: application/sdp\r\nContent-Length: {len(sdp)}\r\n\r\n{sdp}").encode())
        seen.append(read_msg(c).split(" ", 1)[0])
        seen.append(read_msg(c).split(" ", 1)[0])
    threading.Thread(target=station, daemon=True).start()
    out, got = fake_rtsp()
    call = srv.start_call("door_1", out)
    time.sleep(0.2)
    assert seen[0] == ["INVITE", f"sip:999@127.0.0.1:{st.getsockname()[1]};transport=tcp"]
    assert seen[1] == "ACK" and got["methods"][0] == "ANNOUNCE"
    assert not srv.registered("door_1")                                # direct is not "secured"
    call.hangup()
    time.sleep(0.2)
    assert seen[2] == "BYE"
    with pytest.raises(ConnectionError):
        srv.start_call("door_2", out, allow_direct=False)


def test_door_open_sends_dtmf_over_a_short_call(sip, ss, monkeypatch):
    st = socket.socket()
    st.bind(("127.0.0.1", 0))
    st.listen(1)
    monkeypatch.setattr(sip, "DIRECT_SIP_PORT", st.getsockname()[1])
    srv = sip.SipServer(station_host=lambda sid: "127.0.0.1", station_sip_user=lambda sid: "999")
    got = []

    def station():
        c, _ = st.accept()
        inv = read_msg(c)
        cid = re.search(r"Call-ID: (\S+)", inv).group(1)
        sdp = "v=0\r\nc=IN IP4 127.0.0.1\r\nm=audio 40000 RTP/AVP 0 101\r\nm=video 40002 RTP/AVP 96\r\n"
        c.sendall((f"SIP/2.0 200 OK\r\nCall-ID: {cid}\r\nCSeq: 1 INVITE\r\nTo: <sip:999@127.0.0.1>;tag=s\r\n"
                   f"Content-Type: application/sdp\r\nContent-Length: {len(sdp)}\r\n\r\n{sdp}").encode())
        for _ in range(3):
            got.append(read_msg(c))
    threading.Thread(target=station, daemon=True).start()
    c = ss.SmartStationClient({"id": "door_1", "host": "127.0.0.1", "dtmf_code": "1"}, sip=srv)
    assert c.unlock_door(1) is True
    time.sleep(0.3)
    assert got[0].startswith("ACK ")
    assert got[1].startswith("INFO ") and "Signal=1" in got[1] and "application/dtmf-relay" in got[1]
    assert got[2].startswith("BYE ")                       # the short call is hung up again


def test_door_entity_wins_over_dtmf(ss):
    c = ss.SmartStationClient({"id": "d", "host": "h", "door_1_action": "lock.aj_gate"})
    c._run_action = lambda a: a == "lock.aj_gate"
    assert c.unlock_door(1) is True


def test_missing_password_is_said_plainly(ss):
    """Stations added from the Scanner have no password yet: say so instead of a bare "login failed"."""
    c = ss.SmartStationClient({"id": "d", "host": "192.0.2.9", "username": "admin", "password": ""})
    with pytest.raises(ss.SmartStationError, match="no web password"):
        c.login()


def test_our_own_calls_do_not_ring(ss, sip, monkeypatch):
    """The station writes every call as a "Talk" record - also ours (door open by DTMF, live view, talk). Those must
    not ring again; a visitor's call when we have not called the station still rings."""
    srv = sip.SipServer()
    srv.last_call["door_1"] = time.time()                 # we just opened the door with a short call
    c = ss.SmartStationClient({"id": "door_1", "host": "192.0.2.9", "brand": "smartstation", "password": "x"})
    c.sip = srv
    batches = [[], [{"time": "2026-12-17 13:57:39", "mode": "Talk", "image": ""}],
               [{"time": "2026-12-17 13:59:00", "mode": "Talk", "image": ""}]]
    monkeypatch.setattr(c, "records", lambda: batches[0])
    events = []

    def step(_s):
        if len(batches) == 1:
            raise SystemExit
        batches.pop(0)
        if len(batches) == 1:                             # the second record comes a minute later
            srv.last_call["door_1"] = time.time() - 60
    monkeypatch.setattr(ss.time, "sleep", step)
    with pytest.raises(SystemExit):
        c.listen_ring(events.append)
    assert [e["event"] for e in events] == ["ring"]       # only the later, real visitor
    assert srv.busy_with("door_1") is False
