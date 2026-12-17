"""
Live door-station video for every Home Assistant user: one HA camera per door station.

Only administrators can open the add-on page, so the dashboard (phones, wall panels, the AJ Netweb Intercom card)
needs a normal Home Assistant camera. The add-on creates one with HA's own Generic Camera integration:

- stream:  rtsp://127.0.0.1:18554/ajn_<station>   our go2rtc. It listens on the host's loopback only (the add-on runs
           on the host network, like Home Assistant), so nothing new is reachable from the LAN. HA's own go2rtc turns
           it into WebRTC for the browser; the SIP call to the station starts only while someone watches.
- picture: http://127.0.0.1:<port>/api/snapshot?station_id=<station>   the station's snapshot (smart stations: the last
           visitor photo). Thumbnails never start a SIP call, so open dashboards don't keep a smart station busy.

No passwords or station addresses go into Home Assistant. The entity is camera.ajnetweb_<station> (INTEGRATION.md
registry, owner: Intercom). If someone deletes the camera in HA, the add-on does not create it again.
"""
import json
import logging
import os
import re
import threading

log = logging.getLogger("ajnetweb.intercom.camera")

STORE = "/data/ha_cameras.json"
RTSP_URL = "rtsp://127.0.0.1:18554/{stream}"


class CameraSetupError(Exception):
    pass


def slug(text: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]", "_", str(text or "door").lower())).strip("_") or "door"


def entity_id_for(station_id: str) -> str:
    return f"camera.ajnetweb_{slug(station_id)}"


def stream_source(stream_name: str) -> str:
    return RTSP_URL.format(stream=stream_name)


def still_url(port: int, station_id: str) -> str:
    return f"http://127.0.0.1:{int(port)}/api/snapshot?station_id={station_id}"


class Cameras:
    """rest(method, path, body, timeout) -> dict | list | None   (HA REST through the Supervisor, path after /api)
    ws(command, **params) -> result | None                         (HA WebSocket command)"""

    def __init__(self, rest, ws, port: int, store: str = STORE):
        self.rest, self.ws, self.port, self.store = rest, ws, port, store
        self.lock = threading.Lock()

    # -- small JSON store: {station id: {"entry_id", "entity_id", "removed"}}
    def load(self) -> dict:
        try:
            with open(self.store, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self, data: dict):
        try:
            os.makedirs(os.path.dirname(self.store) or ".", exist_ok=True)
            with open(self.store, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError as e:
            log.warning("Could not save %s: %s", self.store, e)

    def known(self) -> dict:
        """{station id: entity id} of the cameras that exist."""
        return {sid: r["entity_id"] for sid, r in self.load().items()
                if isinstance(r, dict) and r.get("entity_id") and not r.get("removed")}

    # -- one station
    def ensure(self, dev: dict, stream_name: str):
        """The station's camera entity id, created when missing. None: HA not reachable, or removed by the user."""
        sid = dev.get("id")
        if not sid:
            return None
        with self.lock:
            data = self.load()
            rec = data.get(sid) if isinstance(data.get(sid), dict) else {}
            if rec.get("removed"):
                return None
            entries = self.rest("GET", "/config/config_entries/entry?domain=generic", None, 10)
            if not isinstance(entries, list):
                return None                                   # HA not reachable yet: try again later
            ids = {e.get("entry_id") for e in entries if isinstance(e, dict)}
            if rec.get("entry_id"):
                if rec["entry_id"] in ids:
                    return rec.get("entity_id")
                log.info("Camera of door station %s was removed in Home Assistant - not creating it again", sid)
                data[sid] = {**rec, "removed": True}
                self.save(data)
                return None
            entry_id = self._create(stream_name, sid)
            entity = self._name_entity(entry_id, sid, dev.get("name") or sid)
            data[sid] = {"entry_id": entry_id, "entity_id": entity}
            self.save(data)
            log.info("Home Assistant camera %s created for door station %s", entity, dev.get("name") or sid)
            return entity

    def _create(self, stream_name: str, sid: str) -> str:
        flow = self.rest("POST", "/config/config_entries/flow", {"handler": "generic", "show_advanced_options": False}, 15)
        if not isinstance(flow, dict) or not flow.get("flow_id"):
            raise CameraSetupError("Home Assistant did not start the Generic Camera set-up")
        fid = flow["flow_id"]
        base = {"stream_source": stream_source(stream_name), "still_image_url": still_url(self.port, sid)}
        # HA opens the stream once to test it (one short call to the station)
        step = self.rest("POST", f"/config/config_entries/flow/{fid}",
                         {**base, "advanced": {"framerate": 2, "verify_ssl": False, "rtsp_transport": "tcp"}}, 120)
        if step is None:                                      # older HA: the same fields without the section
            step = self.rest("POST", f"/config/config_entries/flow/{fid}",
                             {**base, "framerate": 2, "verify_ssl": False, "rtsp_transport": "tcp",
                              "authentication": "basic", "limit_refetch_to_url_change": False}, 120)
        if isinstance(step, dict) and step.get("step_id") == "user_confirm" and not step.get("errors"):
            step = self.rest("POST", f"/config/config_entries/flow/{fid}", {"confirmed_ok": True}, 30)
        if isinstance(step, dict) and step.get("type") == "create_entry":
            res = step.get("result")
            entry_id = res.get("entry_id") if isinstance(res, dict) else res
            if entry_id:
                return entry_id
        self.rest("DELETE", f"/config/config_entries/flow/{fid}", None, 10)
        errs = (step or {}).get("errors") if isinstance(step, dict) else None
        raise CameraSetupError(f"Home Assistant refused the camera ({errs or 'no answer'})")

    def _name_entity(self, entry_id: str, sid: str, name: str) -> str:
        """camera.ajnetweb_<station>, named like the station; the entry title says where it comes from."""
        self.ws("config_entries/update", entry_id=entry_id, title=f"AJ Netweb · {name}")
        reg = self.ws("config/entity_registry/list") or []
        current = next((e.get("entity_id") for e in reg if isinstance(e, dict) and e.get("config_entry_id") == entry_id
                        and str(e.get("entity_id", "")).startswith("camera.")), None)
        want = entity_id_for(sid)
        if current and current != want:
            if self.ws("config/entity_registry/update", entity_id=current, new_entity_id=want, name=name) is None:
                return current                               # the id is taken: keep HA's own
        elif current:
            self.ws("config/entity_registry/update", entity_id=current, name=name)
        return want
