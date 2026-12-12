"""
Hikvision Video Intercom & Door Station ISAPI Client
Supports Remote Door Release, Call Status Monitoring, Event Long-Polling & Snapshots.
"""

import ajn_tls
import logging
import re
import threading
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
import time

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

try:
    import requests
    from requests.auth import HTTPBasicAuth, HTTPDigestAuth
except ImportError:
    requests = None

log = logging.getLogger("intercom.hikvision")


class HikvisionIntercomClient:
    def __init__(self, host: str, port: int = 80, rtsp_port: int = 554,
                 username: str = "admin", password: str = "", timeout: int = 8):
        self.host = host.strip()
        self.port = int(port or 80)
        self.rtsp_port = int(rtsp_port or 554)
        self.username = username.strip()
        self.password = password
        self.timeout = timeout
        proto = "https" if self.port in (443, 8443) else "http"
        self.base_url = f"{proto}://{self.host}:{self.port}"
        self._session = None
        self._lock = threading.Lock()
        self._checked_protocol = False
        self._working_snapshot_path = None

    def _get_session(self):
        if self._session is None:
            self._session = requests.Session()
            self._session.auth = HTTPDigestAuth(self.username, self.password)
            adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16)
            self._session.mount("http://", adapter)
            # self-signed device certificate: pinned on first use instead of "verify off" (ajn_tls)
            ajn_tls.pin_session(self._session, pool_connections=16, pool_maxsize=16)
        return self._session

    def _request(self, method: str, path: str, data=None, json=None, headers=None, timeout=None, stream=False):
        to = timeout or self.timeout
        hdrs = headers or {}

        # Auto-detect protocol if default port 80 might redirect to HTTPS (common on Hikvision Villa stations)
        if not self._checked_protocol and self.port == 80:
            self._checked_protocol = True
            try:
                s = self._get_session()
                probe = s.request("GET", f"http://{self.host}:80/ISAPI/System/deviceInfo", timeout=2, allow_redirects=False)
                if probe.status_code in (301, 302, 307, 308):
                    loc = probe.headers.get("Location", "")
                    if "https://" in loc:
                        log.info("Hikvision door station at %s requires HTTPS; auto-upgraded base_url", self.host)
                        self.base_url = f"https://{self.host}:443"
            except Exception:
                pass

        sess = self._get_session()
        url = f"{self.base_url}{path}"

        try:
            resp = sess.request(method, url, data=data, json=json, headers=hdrs, timeout=to, stream=stream)

            # Upgrade if redirected to HTTPS
            if resp.status_code in (301, 302, 307, 308) and "https://" in resp.headers.get("Location", ""):
                self.base_url = f"https://{self.host}:443"
                url = f"{self.base_url}{path}"
                resp = sess.request(method, url, data=data, json=json, headers=hdrs, timeout=to, stream=stream)

            if resp.status_code == 401:
                # Try Basic auth without permanently corrupting session auth
                try:
                    resp_b = sess.request(method, url, data=data, json=json, headers=hdrs,
                                          timeout=to, stream=stream,
                                          auth=HTTPBasicAuth(self.username, self.password))
                    if resp_b.status_code in (200, 204):
                        return resp_b
                except Exception:
                    pass
            return resp
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError) as ce:
            # If HTTP failed, fallback to HTTPS once
            if self.base_url.startswith("http://"):
                try:
                    self.base_url = f"https://{self.host}:443"
                    url = f"{self.base_url}{path}"
                    return sess.request(method, url, data=data, json=json, headers=hdrs, timeout=to, stream=stream)
                except Exception:
                    pass
            log.warning("Hikvision intercom request failed (%s %s): %s", method, path, ce)
            raise
        except Exception as e:
            log.warning("Hikvision intercom request failed (%s %s): %s", method, path, e)
            raise

    def get_device_info(self) -> dict:
        """Fetch model, serial number, and firmware version."""
        if hasattr(self, "_cached_device_info") and self._cached_device_info:
            return self._cached_device_info

        res = {
            "brand": "Hikvision",
            "model": "Unknown Intercom",
            "serial": "Unknown",
            "firmware": "Unknown",
            "device_name": "Hikvision Door Station",
        }
        try:
            resp = self._request("GET", "/ISAPI/System/deviceInfo", timeout=3)
            if resp.status_code == 200:
                root = ET.fromstring(resp.text)
                for elem in root.iter():
                    if "}" in elem.tag:
                        elem.tag = elem.tag.split("}", 1)[1]
                res["model"] = root.findtext("model") or res["model"]
                res["serial"] = root.findtext("serialNumber") or res["serial"]
                res["firmware"] = root.findtext("firmwareVersion") or res["firmware"]
                res["device_name"] = root.findtext("deviceName") or res["device_name"]
                self._cached_device_info = res
        except Exception as e:
            log.error("Failed to query Hikvision device info: %s", e)
        return res

    def get_call_status(self) -> dict:
        """
        Check current call status (idle, ring, onCall).
        """
        try:
            resp = self._request("GET", "/ISAPI/VideoIntercom/callStatus?format=json", timeout=2)
            if resp.status_code == 200:
                data = resp.json()
                status = (data.get("CallStatus") or {}).get("status", "idle")
                return {"status": status, "raw": data}
        except Exception:
            pass

        # XML fallback
        try:
            resp = self._request("GET", "/ISAPI/VideoIntercom/callStatus", timeout=2)
            if resp.status_code == 200 and "<status>" in resp.text:
                m = re.search(r"<status>(.*?)</status>", resp.text)
                if m:
                    return {"status": m.group(1).strip()}
        except Exception:
            pass

        return {"status": "idle"}

    def unlock_door(self, door_id: int = 1) -> bool:
        """
        Trigger electric strike / relay release for specified door.
        door_id: 1 (Main Gate / Door 1) or 2 (Pedestrian / Door 2)
        """
        xml = """<?xml version="1.0" encoding="UTF-8"?>
<RemoteControlDoor version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
    <cmd>open</cmd>
</RemoteControlDoor>"""
        try:
            resp = self._request("PUT", f"/ISAPI/AccessControl/RemoteControl/door/{door_id}",
                                  data=xml, headers={"Content-Type": "application/xml"}, timeout=5)
            if resp.status_code in (200, 204):
                log.info("Hikvision Door %s successfully unlocked via ISAPI.", door_id)
                return True
        except Exception as e:
            log.error("Hikvision door %s unlock failed: %s", door_id, e)
        return False

    def call_signal(self, cmd_type: str = "hangUp") -> bool:
        """
        Interact with call signal:
        cmd_type: 'answer' | 'reject' | 'hangUp' | 'request' | 'cancel'
        """
        if cmd_type == "dial":
            cmd_type = "request"
        payload = {"CallSignal": {"cmdType": cmd_type}}
        try:
            resp = self._request("PUT", "/ISAPI/VideoIntercom/callSignal?format=json",
                                  json=payload, timeout=4)
            if resp.status_code in (200, 204):
                return True
        except Exception as e:
            log.error("Hikvision call signal failed (%s): %s", cmd_type, e)

        # Fallback XML attempt
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<CallSignal version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">
<cmdType>{cmd_type}</cmdType>
</CallSignal>"""
        try:
            resp = self._request("PUT", "/ISAPI/VideoIntercom/callSignal",
                                  data=xml, headers={"Content-Type": "application/xml"}, timeout=4)
            return resp.status_code in (200, 204)
        except Exception:
            pass
        return False

    def set_issue_cards_mode(self, enabled: bool = True) -> bool:
        """
        Put door station into / out of RFID Card Learning / Issuing mode.
        When enabled, physical reader on outdoor station beeps and waits for card punch.
        """
        val = "true" if enabled else "false"
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<IssueCards version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">
<enabled>{val}</enabled>
</IssueCards>"""
        try:
            resp = self._request("PUT", "/ISAPI/VideoIntercom/issueCards",
                                  data=xml, headers={"Content-Type": "application/xml"}, timeout=5)
            if resp.status_code in (200, 204):
                log.info("Hikvision outdoor card issuing mode set to %s.", val)
                return True
        except Exception as e:
            log.error("Failed to set issueCards mode to %s: %s", val, e)
        return False

    def capture_card(self, timeout: float = 20) -> str | None:
        """Wait for a card on the station's reader and return its number (ISAPI CaptureCardInfo).
        Supported by access terminals (DS-K1T…) and most villa door stations with a card reader."""
        try:
            resp = self._request("GET", "/ISAPI/AccessControl/CaptureCardInfo?format=json", timeout=timeout)
            if resp.status_code == 200:
                card = ((resp.json() or {}).get("CardInfo") or {}).get("cardNo")
                return (str(card).strip() or None) if card else None
            if resp.status_code in (403, 404, 501):
                raise NotImplementedError(f"HTTP {resp.status_code}")
        except NotImplementedError:
            raise
        except Exception as e:  # timeout = nobody presented a card yet
            log.debug("CaptureCardInfo: %s", e)
        return None

    def get_issue_cards_mode(self) -> bool:
        """Query if door station is currently in card issuing / learning mode."""
        try:
            resp = self._request("GET", "/ISAPI/VideoIntercom/issueCards", timeout=3)
            if resp.status_code == 200 and "<enabled>true</enabled>" in resp.text:
                return True
        except Exception:
            pass
        return False

    def get_snapshot(self) -> bytes | None:
        """Fetch real-time camera snapshot from door station."""
        candidate_paths = [
            "/ISAPI/Streaming/channels/101/picture",
            "/ISAPI/System/Video/inputs/channels/1/picture",
            "/ISAPI/Streaming/channels/1/picture",
        ]
        if self._working_snapshot_path:
            paths = [self._working_snapshot_path] + [p for p in candidate_paths if p != self._working_snapshot_path]
        else:
            paths = candidate_paths

        for path in paths:
            try:
                resp = self._request("GET", path, timeout=4)
                if resp.status_code == 200 and resp.content and resp.content.startswith(b"\xff\xd8"):
                    self._working_snapshot_path = path
                    return resp.content
            except Exception:
                continue
        return None

    def get_rtsp_url(self) -> str:
        """Build standard RTSP URL for door station camera."""
        user = urllib.parse.quote(self.username, safe="")
        pwd = urllib.parse.quote(self.password, safe="")
        return f"rtsp://{user}:{pwd}@{self.host}:{self.rtsp_port}/Streaming/Channels/101"

    def listen_alert_stream(self, event_callback):
        """
        Persistent background listener for /ISAPI/Event/notification/alertStream.
        Invokes event_callback(event_type, details) when rings or door releases occur.
        Uses a dedicated urllib digest opener to prevent nonce desynchronization across concurrent threads.
        """
        import urllib.request
        import ssl

        if not hasattr(self, "_alert_stream_logged"):
            log.info("Hikvision alertStream event listener active (monitoring doorbell ring & RFID card punches)")
            self._alert_stream_logged = True
        else:
            log.debug("Hikvision alertStream polling cycle active")
        url = f"{self.base_url}/ISAPI/Event/notification/alertStream"

        passman = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        passman.add_password(None, url, self.username, self.password)
        authhandler = urllib.request.HTTPDigestAuthHandler(passman)

        https_handler = ajn_tls.PinnedHTTPSHandler()     # same pinned certificate as the API session

        opener = urllib.request.build_opener(authhandler, https_handler)

        try:
            resp = opener.open(url, timeout=90)
            if resp.getcode() != 200:
                log.warning("alertStream returned HTTP %s", resp.getcode())
                time.sleep(5)
                return

            buf = ""
            while True:
                line = resp.readline()
                if not line:
                    break
                line_str = line.decode("utf-8", errors="replace")
                buf += line_str
                if "</EventNotificationAlert>" in buf:
                    # Parse event block
                    m_type = re.search(r"<eventType>(.*?)</eventType>", buf)
                    m_state = re.search(r"<eventState>(.*?)</eventState>", buf)
                    m_sub = re.search(r"<subEventType>(.*?)</subEventType>", buf)
                    m_card = re.search(r"<(?:cardNo|cardNumber)>(.*?)</(?:cardNo|cardNumber)>", buf)

                    ev_type = m_type.group(1) if m_type else "unknown"
                    ev_state = m_state.group(1) if m_state else "active"
                    sub_type = m_sub.group(1) if m_sub else ""
                    card_num = m_card.group(1).strip() if m_card else None

                    # Map event
                    event_name = None
                    if "videocall" in ev_type.lower() or "bell" in ev_type.lower():
                        event_name = "ring"
                    elif "accesscontroller" in ev_type.lower() or "door" in ev_type.lower():
                        event_name = "door_unlocked"
                    elif "tamper" in ev_type.lower():
                        event_name = "tamper"
                    elif card_num:
                        event_name = "card_swiped"

                    if event_name:
                        payload = {
                            "event": event_name,
                            "type": ev_type,
                            "state": ev_state,
                            "sub_type": sub_type,
                            "timestamp": datetime.utcnow().isoformat() + "Z",
                        }
                        if card_num:
                            payload["card_no"] = card_num
                        event_callback(payload)
                    buf = ""
        except Exception as e:
            log.warning("Hikvision alertStream disconnected: %s. Reconnecting in 5s...", e)
            time.sleep(5)

    # ---------------------------------------------------------------- Access Control & Guest QR / PIN Credentials
    # Supported terminals: DS-K1T502, DS-K1T671, DS-K1T673, DS-K1T321, DS-K1T342, and all MinMoe series
    def create_guest_credential(self, employee_no: str, name: str, card_no: str,
                                pin: str = None, valid_from: str = None, valid_to: str = None,
                                door_no: int = 1) -> dict:
        """
        Directly provisions a guest credential (User + PIN + optical QR Card) onto the terminal via ISAPI.
        Eliminates the need to use Hik-Partner Pro or web browser configuration.
        """
        from datetime import datetime, timedelta

        # Format timestamps to YYYY-MM-DDTHH:MM:SS
        if not valid_from:
            valid_from = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if not valid_to:
            valid_to = (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%S")

        valid_from = valid_from[:19]
        valid_to = valid_to[:19]

        user_payload = {
            "UserInfo": {
                "employeeNo": str(employee_no),
                "name": str(name)[:32],
                "userType": "normal",
                "closeDelayEnabled": False,
                "Valid": {
                    "enable": True,
                    "beginTime": valid_from,
                    "endTime": valid_to,
                    "timeType": "local",
                },
                "doorRight": "1",
                "RightPlan": [
                    {
                        "doorNo": int(door_no),
                        "planTemplateNo": "1",
                    }
                ],
                "maxOpenDoorTime": 0,
            }
        }
        if pin and str(pin).strip():
            user_payload["UserInfo"]["password"] = str(pin).strip()

        # Step 1: Push UserInfo to terminal
        user_ok = False
        user_msg = "OK"
        try:
            r = self._request("POST", "/ISAPI/AccessControl/UserInfo/Record?format=json", json=user_payload, timeout=6)
            if r.status_code in (200, 204):
                user_ok = True
            else:
                # If user exists, modify it
                mod_r = self._request("PUT", "/ISAPI/AccessControl/UserInfo/Modify?format=json", json=user_payload, timeout=6)
                if mod_r.status_code in (200, 204):
                    user_ok = True
                else:
                    user_msg = r.text[:200]
        except Exception as e:
            user_msg = str(e)
            log.warning("Terminal user creation error: %s", e)

        # Step 2: Push CardInfo (Virtual Card / Optical QR Code Token)
        card_ok = False
        card_msg = "OK"
        if card_no:
            card_payload = {
                "CardInfo": {
                    "employeeNo": str(employee_no),
                    "cardNo": str(card_no).strip(),
                    "cardType": "normalCard",
                }
            }
            try:
                r_card = self._request("POST", "/ISAPI/AccessControl/CardInfo/Record?format=json", json=card_payload, timeout=6)
                if r_card.status_code in (200, 204):
                    card_ok = True
                else:
                    # If exists, try modify
                    mod_c = self._request("PUT", "/ISAPI/AccessControl/CardInfo/Modify?format=json", json=card_payload, timeout=6)
                    if mod_c.status_code in (200, 204):
                        card_ok = True
                    else:
                        card_msg = r_card.text[:200]
            except Exception as e:
                card_msg = str(e)
                log.warning("Terminal card creation error: %s", e)

        return {
            "ok": user_ok,
            "employee_no": employee_no,
            "name": name,
            "card_no": card_no,
            "pin": pin,
            "door_no": door_no,
            "valid_from": valid_from,
            "valid_to": valid_to,
            "user_synced": user_ok,
            "card_synced": card_ok,
            "user_msg": user_msg,
            "card_msg": card_msg,
        }

    def delete_guest_credential(self, employee_no: str, card_no: str = None) -> bool:
        """Removes user and virtual card credentials from the terminal."""
        if card_no:
            try:
                c_del = {"CardInfoDelCond": {"CardNoList": [{"cardNo": str(card_no)}]}}
                self._request("PUT", "/ISAPI/AccessControl/CardInfo/Delete?format=json", json=c_del, timeout=5)
            except Exception as e:
                log.debug("Card delete notice: %s", e)

        try:
            u_del = {"UserInfoDelCond": {"EmployeeNoList": [{"employeeNo": str(employee_no)}]}}
            resp = self._request("PUT", "/ISAPI/AccessControl/UserInfo/Delete?format=json", json=u_del, timeout=5)
            return resp.status_code in (200, 204)
        except Exception as e:
            log.warning("Failed to delete user %s from terminal: %s", employee_no, e)
            return False

    def list_terminal_users(self, max_results: int = 30) -> list:
        """Fetches active user records directly from terminal ISAPI."""
        try:
            cond = {
                "UserInfoSearchCond": {
                    "searchID": "ajn_query",
                    "searchResultPosition": 0,
                    "maxResults": max_results,
                }
            }
            resp = self._request("POST", "/ISAPI/AccessControl/UserInfo/Search?format=json", json=cond, timeout=6)
            if resp.status_code == 200:
                data = resp.json()
                return (data.get("UserInfoSearch") or {}).get("UserInfo") or []
        except Exception as e:
            log.debug("Failed to list terminal users: %s", e)
        return []

    def list_terminal_cards(self, max_results: int = 30) -> list:
        """Fetches active card records directly from terminal ISAPI."""
        try:
            cond = {
                "CardInfoSearchCond": {
                    "searchID": "ajn_card_query",
                    "searchResultPosition": 0,
                    "maxResults": max_results,
                }
            }
            resp = self._request("POST", "/ISAPI/AccessControl/CardInfo/Search?format=json", json=cond, timeout=6)
            if resp.status_code == 200:
                data = resp.json()
                return (data.get("CardInfoSearch") or {}).get("CardInfo") or []
        except Exception as e:
            log.debug("Failed to list terminal cards: %s", e)
        return []

