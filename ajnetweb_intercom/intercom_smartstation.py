"""
"Smart station" door stations (H26B face terminals, app id 7551000): web API on HTTP 80, SIP, no RTSP.

- Ring:        the station calls the add-on's SIP registrar after "Secure this station" (sip_station.py);
               otherwise a new "Talk" entry in its passage records (read every few seconds); optionally a Home
               Assistant entity from the station's MQTT service (ring_entity). Cards and faces come from the
               passage records too ("Card", "Illegal card", "Face").
- Live / talk: SIP call through the add-on, published to the add-on's go2rtc (sip_relay.py exec source).
               Stations whose firmware has no Home Assistant service (GetCapabilities: home_assistant
               installed false - seen on 999-1 / AI_363-V14 / H26B-V291) cannot register; the add-on then
               calls their SIP port 5060 directly (no password on this firmware - VLAN rule required).
- Door:        door_1_action (Home Assistant lock/button made by the station's MQTT service), else DTMF during
               a live call is NOT used - it was never seen to move the relay.
- Snapshot:    latest image of the station's passage records, or camera_entity.

secure() turns off what answers without a password (legacy SIP client on 5060, built-in PBX) and points the
station's Home Assistant service at this add-on with a random SIP password. Nothing here is sent to panels.
"""
import logging
import os
import re
import threading
import time

from intercom_generic import GenericIntercomClient

log = logging.getLogger("ajnetweb_intercom.smartstation")

try:
    import requests
except ImportError:  # unit tests
    requests = None

API = "/api"
PYTHON = "/usr/bin/python3"
SIP_REGISTRAR_PORT = int(os.environ.get("AJN_SIP_PORT", "5070"))   # sip_station.SIP_PORT (no import: keeps this module light)
OK_CODES = (None, 0, "0", 200, "200", "OK", "ok", "success")
POLL_SEC = 4                     # passage records: how often they are read for ring / card / face
RECORD_CACHE = 60


def slug(text: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", (text or "").lower())).strip("_")


class SmartStationError(Exception):
    pass


class SmartStationClient(GenericIntercomClient):
    brand = "smartstation"

    def __init__(self, dev: dict, ha=None, sip=None, timeout: int = 5):
        super().__init__(dev, ha=ha, timeout=timeout)
        self.host = (dev.get("host") or "").strip()
        self.http_port = int(dev.get("http_port", 80) or 80)
        self.username = dev.get("username") or "admin"
        self.password = dev.get("password") or ""
        self.sip = sip
        self.session = requests.Session() if requests else None
        self._logged_in = 0.0
        self._people = None

    # -- web API
    def _url(self, path: str) -> str:
        return f"http://{self.host}:{self.http_port}{API}{path}"

    def login(self) -> None:
        if not self.session:
            raise SmartStationError("requests missing")
        if not self.password:
            raise SmartStationError("no web password saved for this station - enter it in the station's settings")
        try:
            r = self.session.post(self._url("/login"), json={"username": self.username, "password": self.password},
                                  timeout=self.timeout)
        except requests.RequestException as e:
            raise SmartStationError(f"station not reachable: {type(e).__name__}") from None
        try:
            body = r.json()
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        if r.status_code != 200 or not self.session.cookies.get("session_id") or body.get("ok") is False \
                or ("ok" not in body and body.get("code") not in OK_CODES):
            why = body.get("message") or body.get("code") or f"HTTP {r.status_code}"
            log.warning("Smart station %s: login refused (%s) - check user and password", self.host, why)
            raise SmartStationError(f"login refused ({why}) - check the station's web user and password")
        self._logged_in = time.time()

    def api(self, method: str, path: str, body=None):
        if time.time() - self._logged_in > 600:
            self.login()
        for attempt in (1, 2):
            try:
                if method == "GET":
                    r = self.session.get(self._url(path), timeout=self.timeout)
                else:
                    r = self.session.post(self._url(path), json=body if body is not None else {}, timeout=self.timeout)
            except requests.RequestException as e:
                raise SmartStationError(f"station not reachable: {type(e).__name__}") from None
            if r.status_code in (401, 403) and attempt == 1:
                self.login()
                continue
            if r.status_code != 200:
                raise SmartStationError(f"{path}: HTTP {r.status_code}")
            try:
                data = r.json()
            except ValueError:
                return r.content
            failed = isinstance(data, dict) and (data.get("ok") is False or (
                "ok" not in data and data.get("code") not in OK_CODES))
            if failed:
                raise SmartStationError(f"{path}: {data.get('msg') or data.get('message') or data.get('code')}")
            return data.get("data", data) if isinstance(data, dict) else data
        raise SmartStationError(f"{path}: login refused")

    @staticmethod
    def probe(host: str, port: int = 80, timeout: int = 3, username: str = "", password: str = "") -> bool:
        """Is this a smart station? /api/login answers JSON with a "code" (with the real login when we have it:
        some firmware answers an empty login with a plain error page)."""
        if requests is None:
            return False
        for creds in ([(username, password)] if username else []) + [("", "")]:
            try:
                r = requests.post(f"http://{host}:{port}{API}/login",
                                  json={"username": creds[0], "password": creds[1]}, timeout=timeout)
            except requests.RequestException:
                return False
            try:
                body = r.json()
            except ValueError:
                continue
            if isinstance(body, dict) and ("code" in body or "ok" in body):
                return True
        return False

    # -- interface used by the server
    def get_device_info(self) -> dict:
        # DeviceInfo: [{"label": "Type:", "value": "999-1"}, {"label": "Serial:", …}, {"label": "Software Ver.:", …}]
        try:
            rows = self.api("GET", "/device/DeviceInfo") or []
            labels = {str(r.get("label") or "").rstrip(":").strip(): str(r.get("value") or "")
                      for r in rows if isinstance(r, dict)}
            if labels:
                return {"model": labels.get("Type") or "Smart station",
                        "serial": labels.get("Serial") or self.host, "brand": "smartstation",
                        "firmware": labels.get("Software Ver.") or labels.get("Firmware Ver.") or ""}
        except SmartStationError:
            pass
        try:
            cfg = self.api("GET", "/device/ThirdPartyPlatform/HomeAssistant/GetConfig") or {}
        except SmartStationError as e:
            log.warning("Smart station %s: %s", self.host, e)
            return {"model": "Smart station", "serial": "Unknown", "brand": "smartstation", "firmware": ""}
        return {"model": cfg.get("device_model") or "Smart station",
                "serial": cfg.get("device_identifier") or cfg.get("device_id") or self.host,
                "brand": "smartstation", "firmware": cfg.get("software_version") or ""}

    def get_call_status(self) -> dict:
        sid = self.dev.get("id")
        if self.sip and sid and self.sip.ringing(sid):
            return {"state": "ringing"}
        if self.sip and sid and self.sip.active_call(sid):
            return {"state": "talking"}
        return {"state": "idle"}

    def can_talk(self) -> bool:
        # registered (secured) or, on firmware without the HA service, the station's own SIP port
        return bool(self.sip and self.dev.get("id"))

    def ha_service_available(self) -> bool:
        """False when the firmware has no Home Assistant service (vendor module not installed)."""
        try:
            caps = self.api("GET", "/device/ThirdPartyPlatform/GetCapabilities")
        except SmartStationError as e:
            return "not_installed" not in str(e) and "capability" not in str(e)
        items = caps if isinstance(caps, list) else (caps or {}).get("platforms") or (caps or {}).get("list") or [caps]
        for it in items:
            if isinstance(it, dict) and str(it.get("id") or "").lower() in ("home_assistant", "homeassistant"):
                return bool(it.get("installed", True))
        return True

    def go2rtc_sources(self) -> list:
        sid = self.dev["id"]
        # go2rtc 1.9.12+ refuses exec sources sent through its API: these go into its config file (server.py
        # go2rtc_config_text), and its exec module may only start this interpreter (allow_paths)
        return [f"exec:{PYTHON} -I /app/sip_relay.py video {sid} {{output}}#killsignal=15#killtimeout=3",
                f"exec:{PYTHON} -I /app/sip_relay.py talk {sid}#backchannel=1#audio=alaw/8000"]

    def get_rtsp_url(self) -> str:
        return ""                       # no RTSP on this firmware

    def get_snapshot(self):
        img = super().get_snapshot()    # camera_entity, if set
        if img:
            return img
        try:
            recs = self.api("POST", "/device/PassageRecordManager/GetPassageRecordList", {})
        except SmartStationError:
            return None
        items = recs.get("list") if isinstance(recs, dict) else recs
        for rec in items or []:
            name = rec.get("image") or rec.get("imagePath") or rec.get("snapshot") if isinstance(rec, dict) else None
            if name:
                try:
                    data = self.api("GET", f"/device/PassageRecordManager/GetImage?image={requests.utils.quote(name)}")
                except SmartStationError:
                    return None
                return data if isinstance(data, (bytes, bytearray)) and data[:2] == b"\xff\xd8" else None
        return None

    def unlock_door(self, door_id: int = 1) -> bool:
        """A Home Assistant lock / button set for the door wins. Otherwise DTMF over SIP: the station accepts the
        code (default "1") as SIP INFO and RTP telephone-event during a call. If no call is up, a short call is
        made just for the code. Relay movement still to be confirmed on site."""
        if self.dev.get(f"door_{int(door_id)}_action"):
            return super().unlock_door(door_id)
        sid = self.dev.get("id")
        if not self.sip or not sid:
            return False
        code = re.sub(r"[^0-9*#]", "", str(self.dev.get("dtmf_code") or "1"))[:4] or "1"
        call = self.sip.active_call(sid)
        own = call is None
        try:
            if own:
                call = self.sip.start_call(sid, None)        # control call, no picture
                time.sleep(0.5)
            for digit in code:
                call.send_dtmf(digit)
                time.sleep(0.25)
            log.info("Smart station %s: door %s open code sent over SIP", self.host, door_id)
            return True
        except (OSError, ConnectionError) as e:
            log.warning("Smart station %s: door open over SIP failed: %s", self.host, e)
            return False
        finally:
            if own and call:
                time.sleep(1.0)
                call.hangup()

    def call_action(self, action: str) -> bool:
        sid = self.dev.get("id")
        if action in ("reject", "hangup") and self.sip and sid:
            self.sip.reject_ring(sid)
            call = self.sip.active_call(sid)
            if call:
                call.hangup()
        return True

    def records(self) -> list:
        try:
            data = self.api("POST", "/device/PassageRecordManager/GetPassageRecordList", {})
        except SmartStationError:
            return []
        rows = data.get("list") if isinstance(data, dict) else data
        return [r for r in rows or [] if isinstance(r, dict)]

    def people(self) -> dict:
        """{"by_id": {user id: name}, "by_card": {16-digit card: name}} from UserManager, cached 5 minutes."""
        now = time.time()
        if self._people and now - self._people[0] < 300:
            return self._people[1]
        out = {"by_id": {}, "by_card": {}}
        try:
            data = self.api("POST", "/device/UserManager", {})
        except SmartStationError:
            data = None
        users = data.get("list") if isinstance(data, dict) else data
        for u in users or []:
            if not isinstance(u, dict):
                continue
            name = str(u.get("name") or "").strip() or f"User {u.get('employeeID') or u.get('id')}"
            out["by_id"][str(u.get("id"))] = name
            for c in (u.get("credentials") or {}).get("cards") or []:
                if isinstance(c, dict) and c.get("value"):
                    out["by_card"][str(c["value"]).strip().zfill(16)] = name
        self._people = (now, out)
        return out

    @staticmethod
    def record_event(rec: dict, people: dict = None):
        """Passage record -> event dict for the server (None = not interesting).
        Modes seen: Talk, Face (name = user id), Card (name = card number), Illegal card (unknown card)."""
        people = people or {"by_id": {}, "by_card": {}}
        mode = str(rec.get("mode") or "").strip().lower()
        who = str(rec.get("name") or "").strip()
        if "talk" in mode or "call" in mode:
            return {"event": "ring", "source": "passage_records"}
        if "illegal" in mode:
            return {"event": "access_denied", "method": "card", "card_no": who, "source": "passage_records"}
        if "card" in mode:
            return {"event": "card_swiped", "card_no": who, "method": "card",
                    "person": people["by_card"].get(who.zfill(16), ""), "source": "passage_records"}
        if "face" in mode:
            return {"event": "access_granted", "method": "face",
                    "person": people["by_id"].get(who, f"User {who}" if who else "Unknown person"),
                    "source": "passage_records"}
        return None

    def listen_ring(self, event_callback):
        """Blocks. Passage records: ring (unless the SIP registrar already rings), cards and faces;
        plus the MQTT ring entity when one is set."""
        if self.dev.get("ring_entity") and self.ha:
            threading.Thread(target=super().listen_ring, args=(event_callback,), daemon=True).start()
        key = lambda r: (r.get("time") or "", r.get("image") or "", r.get("mode") or "")  # noqa: E731
        seen = [key(r) for r in self.records()][:RECORD_CACHE]          # old records are not new events
        log.info("Smart station %s: reading passage records every %ss", self.host, POLL_SEC)
        while True:
            time.sleep(POLL_SEC)
            fresh = []
            for rec in self.records():
                k = key(rec)
                if k not in seen:
                    seen.insert(0, k)
                    fresh.append(rec)
            del seen[RECORD_CACHE:]
            people = self.people() if any("talk" not in str(r.get("mode", "")).lower() for r in fresh) else None
            rang = set()
            for rec in reversed(fresh):
                ev = self.record_event(rec, people)
                if not ev:
                    continue
                if ev["event"] == "ring":
                    # the station sometimes writes one call twice (same time, same picture)
                    if rec.get("time") in rang:
                        continue
                    rang.add(rec.get("time"))
                if ev["event"] == "ring" and self.sip and self.sip.busy_with(self.dev.get("id")):
                    log.info("Smart station %s: call record from our own call (live view / talk / door open) - "
                             "not a visitor", self.host)
                    continue
                if ev["event"] == "ring" and (self.dev.get("ring_entity") or
                                              (self.sip and self.sip.registered(self.dev.get("id")))):
                    continue                    # the SIP registrar / ring entity already rang
                try:
                    event_callback(ev)
                except Exception as e:  # noqa: BLE001 - one bad event must not stop the listener
                    log.warning("Smart station %s event: %s", self.host, e)

    # -- "Secure this station"
    def ha_service_config(self, name: str, account: dict, my_ip: str, mqtt: dict) -> dict:
        return {
            "schema_version": 1,
            "service_enabled": True,
            "device_name": f"AJ {name}"[:40],
            "remote_unlock_enabled": True,
            "locks": [{"id": 1, "name": self.dev.get("door_1_name") or "Door", "exposed": True,
                       "remote_unlock_enabled": True}],
            "mqtt": ({"enabled": True, "broker_host": my_ip, "broker_port": int(mqtt.get("port") or 1883),
                      "username": mqtt["username"], "password": mqtt["password"],
                      "client_id": f"ajn-{slug(name)}"[:23], "keep_alive_sec": 60,
                      "discovery_prefix": "homeassistant", "base_topic": f"ajnetweb/{slug(name) or 'door'}"}
                     if mqtt.get("username") and mqtt.get("password") else {"enabled": False}),
            "sync": {"door_state": True, "doorbell_event": True, "unlock_result": True, "access_record": True,
                     "person_id": True, "person_name": True, "call_state": True, "call_record": True},
            "sip": {"enabled": True, "mode": "server_register", "transport": "tcp",
                    "target_user": "ajn", "target_host": my_ip, "target_port": self.sip_port,
                    "registrar_host": my_ip, "registrar_port": self.sip_port,
                    "username": account["username"], "auth_username": account["username"],
                    "password": account["password"], "domain": my_ip, "realm": "ajnetweb",
                    "proxy_host": my_ip, "proxy_port": self.sip_port, "register_expires": 300,
                    "call_timeout_sec": 60, "incoming_calls_enabled": True, "outgoing_calls_enabled": True,
                    "video_enabled": True, "video_stream": "main", "rtp_start_port": 40000, "rtp_end_port": 40031},
        }

    sip_port = 5070
    mode = "registered"               # after secure(): "registered" (password) or "direct" (no HA service)

    def secure(self, name: str, account: dict, my_ip: str, mqtt: dict) -> list:
        """Lock the station down; returns steps [{"step", "ok", "detail"}]. Never logs or returns passwords."""
        steps = []

        def step(label, fn):
            try:
                detail = fn()
                steps.append({"step": label, "ok": True, "detail": detail or ""})
                return True
            except SmartStationError as e:
                steps.append({"step": label, "ok": False, "detail": str(e)})
                return False

        if not step("Sign in to the station", lambda: self.login()):
            return steps
        if not self.ha_service_available():
            # firmware without the vendor's Home Assistant module: nothing can register, so the open SIP port
            # is the only way to the picture - turn off what is not needed and say what must be done on the router
            steps.append({"step": "Home Assistant service of the station", "ok": None,
                          "detail": "not in this firmware (vendor module not installed) - live view uses the "
                                    "station's own SIP port; ask the vendor for firmware with the module"})
            step("Turn off the built-in PBX (default accounts)",
                 lambda: self.api("POST", "/device/sip-server/settings/set", {"enabled": False}) and None)
            # the door bell: the station's own SIP client signs in to this add-on with a password, so a visitor's
            # call reaches Home Assistant at once (without it only a "Talk" record shows up, after the call)
            step("Door bell: the station's SIP client signs in to this add-on",
                 lambda: self.api("POST", "/device/SipManager/SetClientConfig", {
                     "enabled": True, "serverAddress": my_ip, "serverPort": int(SIP_REGISTRAR_PORT),
                     "username": account["username"], "password": account["password"], "domain": my_ip,
                     "transport": "TCP", "dtmfCodes": ["1", "2", "3", "4"]}) and None)
            self.mode = "direct"
            return steps
        self.mode = "registered"
        step("Home Assistant service: SIP account on this add-on" + (" + MQTT" if mqtt.get("username") else ""),
             lambda: self.api("POST", "/device/ThirdPartyPlatform/HomeAssistant/SetConfig",
                              self.ha_service_config(name, account, my_ip, mqtt)) and None)
        step("Turn off the open SIP client (port 5060)",
             lambda: self.api("POST", "/device/SipManager/SetClientConfig", {
                 "enabled": False, "serverAddress": "", "serverPort": 5062, "username": "", "password": "",
                 "domain": "", "transport": "UDP", "dtmfCodes": ["1", "2", "3", "4"]}) and None)
        step("Turn off the built-in PBX (default accounts)",
             lambda: self.api("POST", "/device/sip-server/settings/set", {"enabled": False}) and None)
        if not mqtt.get("username"):
            steps.append({"step": "MQTT (door open + events)", "ok": None,
                          "detail": "no MQTT login given - add one so the door can be opened from Home Assistant"})
        return steps

    def ha_status(self) -> dict:
        try:
            st = self.api("GET", "/device/ThirdPartyPlatform/HomeAssistant/GetStatus") or {}
        except SmartStationError as e:
            return {"error": str(e)}
        return {k: st.get(k) for k in ("process_state", "mqtt_state", "sip_state", "last_error_code")}

    def guess_entities(self, states: list, name: str) -> dict:
        """Entities the station's MQTT discovery made: {"door_1_action", "ring_entity"} (only what exists)."""
        prefix = slug(f"AJ {name}")
        out = {}
        for st in states or []:
            eid = st.get("entity_id", "")
            dom, obj = eid.split(".", 1) if "." in eid else ("", "")
            if not obj.startswith(prefix):
                continue
            if dom in ("lock", "button") and "door_1_action" not in out:
                out["door_1_action"] = eid
            elif dom in ("event", "binary_sensor") and ("bell" in obj or "ring" in obj or "call" in obj) \
                    and "ring_entity" not in out:
                out["ring_entity"] = eid
        return out
