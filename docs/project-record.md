# AJ Netweb platform — project record

A running record of every release. For each: what changed, why, the decisions behind it, and what
is still open. Add a section with every pull request. Newest first.

Repositories:
- `ajnetworksa/aj-netweb-addon`: add-ons, the UI kit and the docs (this repo)
- `ajnetworksa/alexa_bridge`: old home of the Alexa Matter Bridge (since 1.2.1 it lives in this repo, `alexa_matter_bridge/`)

Versions at the time of writing:

| Product | Version |
|---|---|
| Dashboard Suite + UI kit | 3.24.0 |
| Prayer & Adhan | 1.4.6 |
| Intercom & Door Station | 1.16.0 |
| CCTV & NVR Studio | 1.6.0 |
| Room & Guest Pass Studio | 1.6.1 |
| Remote Access | 1.5.5 |
| Alexa Matter Bridge | 1.2.2 (in this repo) |

---

## Intercom 1.16.0 + Dashboard 3.24.0 – door station on the dashboard for every user (local)

**Asked for:** use the intercom and the cameras from the dashboard (live view and controls), never the add-on pages:
clients' panels run locked-down kiosk dashboards.

**Done:** the Intercom add-on creates one Home Assistant camera per door station (all brands) (`camera.ajnetweb_<station>`,
Generic Camera integration, stream = the add-on's loopback RTSP, picture = last station photo, nothing secret
inside) and lists them in `sensor.ajnetweb_doorbell` `cameras`. New card `custom:ajnetweb-intercom-card`: live video
through HA's own WebRTC (any user), sound, Talk, Answer / Hang up, Open (tap twice), EN/AR. The strategy adds it to
Home → Access, Security → Door station and the doorbell popup; `camera.ajnetweb_*` stay out of the camera rows.
Camera tiles open a new AJ Netweb full-screen viewer (live, next/previous, back button) instead of HA's dialog;
live tiles are AJ Netweb camera cards with `live: true` instead of HA picture-entity.

**Decisions:** HA camera instead of opening the add-on page to non-admins (the page is the installer's tool);
thumbnails come from the station's photo so open dashboards never keep the station in a call; a camera deleted by
the user is not recreated.

**Open:** Talk through HA's WebRTC depends on HA's go2rtc taking the browser's audio to our RTSP back-channel – to be
tested on site (the card says so when it can't; the add-on page always can). NVR channels reach the dashboard only
with CCTV option `ha_camera_entities` (off by default, so existing HA camera integrations get no duplicates).

---

## Intercom 1.14.0 – smart stations without the HA module (local, merged from the "Tuya / AI door stations" draft)

**Asked for:** a local draft (Intercom "1.11.0 – Tuya / AI door stations", `intercom_tuya.py`) was tested on a live
station and conflicted with main; merge it into the current code, locally only.

**Found on the live station (999-1 / AI_363-V14 / H26B-V291.7551000):** answers use `"code": "success"`;
`/api/device/DeviceInfo` gives model/serial/software; the Home Assistant module is **not installed**
(`GetCapabilities` → `installed: false`), so the station cannot register to the add-on; passage records carry
`Talk` / `Card` / `Illegal card` / `Face`; no HTTP door open.

**Done:** smart-station client understands those answers; direct SIP to the station's port 5060 when it cannot
register; ring/card/face from passage records; Secure adapts (PBX off, 5060 stays, router rule); auto-detect no
longer guesses Hikvision for unknown hosts; brand `tuya` = `smartstation`. The draft is kept in
`_ajn_build/tuya-draft-2026-12-15/` and in `git stash`.

**Open:** door open on this firmware (DTMF code unknown – test on site); vendor firmware with the HA module.

---

## Security review 2026-12-12 (Adhan 1.4.6, CCTV 1.6.0, Dashboard 3.23.1, Intercom 1.13.0, Room & Guest Pass 1.6.1, Remote Access 1.5.5)

**Asked for:** fix the review findings in order: licensing off on customer installs, stored XSS, TLS verify off,
licence copies, SECURITY.md, README.

**Done:**
- `tools/check_license_build.py`: CI fails when an add-on copy of `ajn_license.py` / `ajn_headers.py` / `ajn_tls.py`
  differs from `licensing/`; the image workflow fails a release while `PUBLIC_KEY` is empty.
- XSS: `esc()` in the guest portal (script moved to `guest.js`) and the Room Access page; remaining interpolations in
  CCTV / Intercom / Adhan escaped; `escapeHtml(0)` no longer returns "". CSP + nosniff + Referrer-Policy on every page
  (`ajn_headers.py`; the activation page's inline script allowed by hash; tunnel page script → `status.js`).
- Print welcome card no longer sends the guest link to api.qrserver.com.
- TLS: `ajn_tls.py` pins device certificates on first use (requests adapter + urllib handler), refuses changes,
  *Trust new certificate* button (`POST /api/devices/retrust`) in CCTV and Intercom.
- `SECURITY.md`; README lists Alexa Matter Bridge in this repository.

**Decisions:** loopback connections keep no certificate check (Intercom → HA websocket on 127.0.0.1, Remote Access →
local HA, HA MJPEG camera → 127.0.0.1:8098 over http): the traffic never leaves the machine and HA's certificate is
for its public name. Device pins are per host:port; a reset device needs one click.

**Open (owner):** create the signing key (`ajn-license.py keygen --install`), put the Remote Access root CA
certificate in `licensing/root_ca.pem`, `sync`, rebuild, bump – until then releases are blocked by design. Next:
prebuilt images with `image:` in config.json. Split Intercom server.py / app.js by feature when next touched.

---

## Remote Access 1.5.4 – no more 400 Bad Request

**Asked for:** after a fresh Pi install the tunnel connected but the remote address answered *400 Bad Request*.

**Found:** the remote proxy always sent `X-Forwarded-For`; Home Assistant answers 400 to that header from a proxy that
is not in `trusted_proxies` (fresh `configuration.yaml`). `local https: HTTP Error 404` = the platform server does not
have the Local HTTPS endpoint yet (platform PRs #5–#7 not merged/deployed).

**Done:** forwarded headers only when HA trusts the add-on (checked at start and every ~5 min, nginx reloaded on
change); one log line instead of a 404 every 10 min.

**Decision:** working remote access beats real visitor IPs; the warning tells the owner what is lost without the
`http:` lines (IP bans would hit everyone).

---

## INTEGRATION O19 + O20 – scenes per user, door monitor (Room & Guest Pass 1.6.0, Dashboard 3.23.0, Intercom 1.12.1)

**Asked for:** the new open items from AJ Panel 0.14: O19 (Scenes column in Room Access), O20 (door station without a
ring: does `/door/webrtc` work outside a call, is `/door/snapshot` cheap every 1–5 s).

**Done:** `features.scenes: rooms | all | [scene/script ids]` in the matrix, the sensor and the dashboard strategy;
`/door/webrtc` confirmed call-independent; `/door/snapshot` cached 1 s across panels; `stations[].snapshot`
(`live` / `last_event`).

**Open:** O1, O2, O3, O7, O15, O17 (rest of the music card), O6 decision.

---

## Intercom 1.12.0 – smart stations (SIP face terminals), Secure button

**Asked for:** support the vendor's new face-terminal door station (test report of 2026-12-10), several stations at
once, and a security check – anyone on the LAN could watch the camera and send DTMF over SIP.

**Found:** the station runs an auto-answer SIP stack on 5060 (TCP+UDP) with no authentication (video, audio, DTMF);
no RTSP; web API on HTTP with a default password; built-in Asterisk with default accounts; vendor app protocol on
8189/8089 (OpenDoor without a password, from the panel app). Its firmware has a Home Assistant service that can
register to a SIP server with a password and publish to MQTT.

**Done:** brand `smartstation` (`intercom_smartstation.py`), SIP registrar + call bridge (`sip_station.py`, TCP 5070,
digest auth, one random account per station in `/data/smartstation_secrets.json` 0600), go2rtc exec relay
(`sip_relay.py`) that publishes the call to go2rtc's local RTSP (127.0.0.1:18554) and carries talk back (A-law →
µ-law), **Secure** button with checks (5060/15060 answer test, 8189 warning, entity discovery).

**Decisions:** the add-on itself is the SIP server (no Asterisk to install); the network rule (door-station VLAN) is
documented as the real fix because the firmware has no SIP TLS; unlock goes through the station's MQTT lock entity,
not DTMF (DTMF never moved the relay in the test).

**Open:** on-site test with the first station (registration, ring INVITE, media, MQTT entity names);
guest passes / face enrolment through `Accounts/*` once its API shape is known without probing.

---

## Intercom 1.11.0 – talk-back, brand detection, card reading

**Asked for:** talk gave "WebRTC negotiation error (503) … needs go2rtc"; a Hikvision DS-KV9503 showed "DAHUA VTO";
"Punch on outdoor reader" did nothing.

**Found / done:**
- HA's built-in go2rtc now listens on a Unix socket inside the HA container with a password (API port 11984 only with
  `debug_ui`) – add-ons cannot reach it. The add-on ships go2rtc 1.9.15 (pinned, SHA-256 checked in the Dockerfile),
  started and restarted by `server.py`: API 127.0.0.1:11985 + random basic-auth password, RTSP/SRTP/RTMP servers off
  (SRTP's default 8443 would clash with local HTTPS), WebRTC :18556, ICE = STUN + Remote Access TURN
  (`ajnetweb/web_rtc.yaml`). Fallback: go2rtc add-on on :1984.
- Auto brand detection accepted any station as Dahua (the Dahua client fills placeholder names). Dahua now needs a real
  serial; DS-K… / Hikvision names stay Hikvision; `/api/status` gets `login_ok`, header shows "login failed".
- Card read: selected station, ISAPI `GET /ISAPI/AccessControl/CaptureCardInfo?format=json`, fallback to `issueCards`
  + alert-stream card event; non-Hikvision → clear 400 message.
- Tests: `tests/test_intercom_station_fixes.py`.

- UI: shared kit `ajnetweb-ui/src/look/ajn-ui.css` + `ajn-ui.js` (toast/confirm), rules
  `ajnetweb-ui/docs/07-ui-rules.md`, golden rule 13, copies via `tools/sync_ui_kit.py`, `tests/test_ui_kit.py`. Intercom is
  the first page on it (header, tabs, Passes, Rooms list, wording, no alert()); other pages follow.
- Security: removed a hard-coded fallback login from `www/app.js` (copy-RTSP button, since v1.3.8) – the owner must
  change that password on the devices that use it (it is in the public git history).

**Open:** test on the lab Pi (talk to the KV9503, card read on KV/KD and a DS-K1T); the vendor smart station.

---

## Scanner types (Intercom 1.10.4, CCTV 1.5.3)

**Asked for:** a Hikvision DS-KV9503-WBE1 (and access control) showed as "IP Camera" in the Scanner.

**Done:** model rules for every Hikvision intercom/access family (DS-KV/KD/KS door stations, DS-KB doorbells, DS-KH indoor,
DS-K1T/K1A/K1F terminals, DS-K2 controllers) and Dahua (VTO, VTH, ASI/ASA, ASC); identical in both add-ons; tests with
17 models (`tests/test_scanner_classify.py`).

**Open:** the vendor "smart station" (app id 7551000) still needs its own type – waiting for the probe log.

---

## Integration check fixes (Room & Guest Pass 1.5.1, Remote Access 1.5.1, Dashboard 3.20.1, CCTV 1.5.2, Intercom 1.10.3)

**Asked for:** fix the issues of the integration check 2026-12-08.

**Done:**
1. Room & Guest Pass: a failed Home Assistant call no longer becomes an empty user list - the last known users/areas
   are kept and nothing is published until they were read once (retry after 30 s). Before, every panel and limited
   dashboard could see the whole home for up to 5 min after an HA restart. Tests added.
2. Remote Access `audio.py`: `ajcast` counts as the sharing receiver (C10); platform alert text "AJ Cast / AriaCast".
3. Crash reason: new panel field `crash_info` (AJ Panel 0.13.4) passed through; the platform alert shows it.
4. O5: agent `PANEL_FIELDS` + `ha`, `room_access` (private), `zigbee_serial`, `crash_info`; platform alert
   `health_audio_panel_ha` for panels whose Home Assistant sign-in fails.
5. Dashboard: the room without an area is "عام" in Arabic (`i18n.js` key `general`), bundle rebuilt.
6. INTEGRATION.md: C17 response fields `reason`, `dns_error`; versions.
7. Lint: unused `global` / locals removed (no behaviour change).

---

## Docs for every add-on, "Scanner" name (Intercom 1.10.2, CCTV 1.5.1)

**Asked for:** put the two `configuration.yaml` warnings of Remote Access (trusted proxy, `web_rtc` include) in the
README; a rule that every new feature goes into the add-on's README and documentation; check all add-ons' docs;
rename "SADP Scanner" to "Scanner".

**Done:**
- Remote Access README: features, the required `configuration.yaml` block and what each warning means; DOCS
  troubleshooting: both warnings, "Cannot reach api…" (Home Assistant's DNS must not be an add-on on the same host),
  local HTTPS DNS-rebind message.
- Checked every add-on against its CHANGELOG and updated what was missing: Intercom (every brand, wall panels, talk
  needs https), CCTV (`ha_camera_entities`, Scanner), Room & Guest Pass (Panel features, guest port 8297), Prayer &
  Adhan (iqamah, Jumu'ah, Quran, pre-cooling, dua must differ, looping speakers), Dashboard (13 themes, cards, per
  person rules), Alexa Matter Bridge (repository address; new `DOCS.md`).
- AGENTS.md golden rule 12 + release checklist: README **and** DOCS in the same change; test that every add-on has both.
- "SADP Scanner" → "Scanner" in Intercom and CCTV (menu, buttons, messages, store text); the discovery code is unchanged.

**Open:** door stations from the Chinese vendor – waiting for models and protocols.

---

## Remote Access 1.5.0 + Intercom 1.10.1 – local HTTPS at home, clear "talk needs https" message

**Asked for:** two-way talk with the door station (and Advanced Camera Card before) needs https; does our add-on
have the same problem, and fix it automatically for every house, with automatic renewal.

**Checked:** yes - browsers give the microphone only to secure pages (`https` or `localhost`). Over
`http://<ip>` at home the intercom page could listen but not talk (one path showed a vague error, the room-call path
went listen-only silently). The add-on ↔ door station side (go2rtc, ISAPI) is not affected. AJ Panel is not affected
either: its call screen keeps the page inside the app (aj-audio).

**Done:**
- Remote Access 1.5.0: per-house `https://<random>.lan.<domain>` (INTEGRATION C17). Key + CSR made on the Pi (openssl,
  key stays in `/data/local_https`), the control plane points the name at the LAN IP and gets a Let's Encrypt
  certificate (DNS-01). The add-on's nginx serves it on container port 8443, mapped once to host 443 (8443 when 443 is
  in use; the owner's own mapping is kept), LAN sources only, real client IP to HA when HA trusts the proxy. Renews at
  a third of the lifetime, follows IP changes, `sensor.ajnetweb_local_https`, card on the sidebar page, telemetry
  `local_https`. Option `local_https` (default on). Tests: `tests/test_tunnel_local_https.py`.
- Intercom 1.10.1: banner "Talk needs the secure address (https). Listening only for now." (EN/AR) with an
  **Open the secure address** button to the same page on the local https address; `GET api/local_https`.

**Decisions:** random names (no client names in public DNS / certificate logs); the house keeps its key; port
mapping changed by the add-on only once, then the owner decides; no automatic change of HA's `internal_url`
(a router with DNS-rebind protection would break it).

**Open:** test on the lab Pi (first issuance, port mapping + restart, Companion app internal URL, talk-back from a
phone at home); sites with DNS-rebind-protecting routers need the router setting.

---

## Remote Access 1.4.3 – Home Assistant's port in the telemetry

**Asked for:** the lab Pi was re-installed; Home Assistant OS installed since 2026.8 listens on port 80, not 8123.

**Checked:** the add-ons read the real port (`bashio::core.port`, Supervisor `/core/info`), so Remote Access, Intercom
and Adhan work on port 80. Only the platform's site page built the local link as `http://<ip>:8123`.

**Done:** telemetry `core` also carries `port` and `ssl` (additive); the platform uses them (fallback 8123 for older
agents). AJ Panel 0.13.2 finds the port itself (aj-audio BUG-040).

---

## Prayer & Adhan 1.4.3 – no second adhan when the dua is the same file

**Asked for:** the adhan still played again after it finished (log: two "Played azan2.mp3" ~3 min apart at every
prayer, each followed by the 1.4.2 stop).

**Found:** not a loop – the Studio's "Dua after adhan" was set to the adhan file itself, so `play_adhan()` played it
again as the dua. The 1.4.2 stop worked both times.

**Done:** the dua is skipped (warning in the log) when it is the same file as the adhan. Owner: set the dua to
"— none —" or a real dua recording.

---

## Dashboard Suite 3.20.0 – Room Access panel features on the dashboard (O14)

**Asked for:** INTEGRATION.md O14 – the AJ Netweb dashboard should apply C2 `features` like the AJ Panel app.

**Done:** `strategy/dashboard.js`: `accessRule()` / `userFeatures()` (sensor wins over the Studio `room_access`, id then
name), `doorHelpersBlocked()`. Cameras `none` / list / `all` (whole-house model built only when needed) / default rooms;
`door_station: false` → no doorbell popup, no doorbell in the bell, open/answer helpers excluded from the model;
`open_doors` → doorbell card option `doors` + other doors' helpers excluded; `notifications` `none` / `all` / rooms.
Admins and users without features: unchanged. `intercom` has nothing to switch on the dashboard. Doorbell card: new
option `doors`. Tests: `ajnetweb-ui/test/features.test.mjs` (real strategy on `dev/sample-house.json`, 8 cases), run in
CI (`node --test`). Bundle built with the pinned esbuild 0.24.2.

**Open:** look at it with a restricted user in the lab (phone + Companion app).

---

## Prayer & Adhan 1.4.2 – the adhan no longer starts over on wall panels

**Asked for:** the adhan repeated again after it finished (site on DLNA wall panels, directly from HA).

**Found:** 1.4.1's `finish_plain` stopped a plain player only while HA showed it playing our file. The panels'
Judian renderer (`com.judian.jdmediarender`) sends HA no state updates, so HA kept "idle" – or the silent track AJ
Panel's `DlnaMetaBridge` pushes for the song display – and the add-on left the looping player alone. (AJ Panel's
bridge itself only sends Play/Pause to follow Music Assistant; it does not restart the adhan.)

**Done:** `player.py` – at the end every plain player is stopped (pause if it cannot stop) unless HA shows other
media **and** heard from the player after the adhan started (`last_updated`); a player HA does not show playing gets
4 s extra before the stop; then `_watch` checks the players every 2 s for 3 minutes and stops one that plays our file
again (ends at once when a new playback starts, ignores other media). Tests: `tests/test_adhan_player.py`.

**Open:** confirm at the next prayers on the lab panels (log line `stopped media_player.… after the adhan`).

---

## Remote Access 1.4.2 – the server's certificate is always checked

**Asked for:** remove the "no certificate check when the server is an IP address" path (found while the lab Pi could
not reach the new platform at `192.168.8.202`).

**Done:** `run.sh` (`curl -k` for IP servers, `http://` allowed), `agent.py` (`CERT_NONE` for IP/localhost on the
command channel) and `features.py` `ServerConn` (backups/transfers) no longer skip checks; curl is limited to HTTPS
(`--proto =https`). `server` must be a name: IP addresses, `localhost`, `http://` and paths are refused with a message
on the add-on page. The frpc "route to the LAN IP" shortcut is gone (frpc always verified the server anyway).
Tests: `tests/test_tunnel_tls.py`.

**Decisions:** no option to switch checks off, not even for the lab – a lab platform needs a real certificate
(Let's Encrypt via Cloudflare DNS) and the name resolving on the LAN.

---

## Alexa Matter Bridge 1.2.2 – starts again

**Asked for:** the add-on stopped right after start with `[fatal] SUPERVISOR_TOKEN is missing - homeassistant_api
must be enabled` (it is enabled).

**Done:** `run.sh` started with `#!/usr/bin/env bash`; the 3.22 base image (since 1.2.1) runs the start command
with an empty environment unless it goes through s6's `with-contenv`, so the token never arrived. Now
`#!/usr/bin/with-contenv bash` like the other add-ons (helpers and the page server inherit it from `run.sh`).

**Open:** confirm on the lab Pi (start, page opens, devices appear).

---

## Intercom 1.10.0 – door calls for wall panels, door stations of every brand (C13)

**Asked for:** panels can only reach Home Assistant with their own login, and HA has no route for "answer this door
call" – check it; then make answering, talking and room calls work for wall panels, for **every** kind of door
station (the lab has a Hikvision).

**Checked:** HA's camera WebRTC commands (`camera/webrtc/offer`, `/candidate`, `/get_client_config`) work for any
user with read permission on the camera (HA checks entity permissions on them), and HA's built-in go2rtc passes the
RTSP audio back-channel. But that only covers stations with standard RTSP talk-back: Hikvision needs ISAPI audio,
which HA's own camera stream doesn't add, and HA has no answer/hang-up action at all. Room-to-room calls need
signalling HA cannot carry for non-admin users. So:

**Done:**
- `intercom_generic.py`: door station type *Other brand (RTSP + Home Assistant)* – RTSP live/talk (credentials added
  from the username/password fields, never stored inside addresses), stills by HTTP address or HA camera, ring from
  an HA entity (`event.*` any new state, `binary_sensor`/`input_boolean` turning on, watched with
  `subscribe_trigger`), doors via `lock`/`switch`/`input_boolean`/`button`/`input_button`/`script` or HTTP(S),
  optional answer/hang-up addresses. Studio form fields + validation.
- Every configured station has its own event listener thread (before: only the first); ring snapshot from the
  ringing station.
- `door_call.py`: call state ringing → answered (by whom) → idle; `station_call()` per brand (Hikvision ISAPI call
  signal, Dahua hang up, generic addresses); helpers `input_button.ajnetweb_call_answer` / `_hangup` (pressed by any
  user, heard on `call_service` with the user from the event context); sensor attributes `call`, `call_buttons`.
  `/api/call/action` uses the same state.
- `panel_api.py` + `/api/panel/*` on 8091: the only LAN-reachable route; HA checks the panel's own token
  (websocket `auth` + `auth/current_user`, hash cached 2 min, 10 wrong tokens per address → 429 for 5 min);
  permissions from Room Access `features` (`door_station`, `open_doors`, `intercom`; missing = allowed, admins all).
  Door snapshot, WebRTC offer → go2rtc answer (video + talk, all brands), answer/reject/hang up, open; room calls
  with the caller id taken from the token; per-panel event stream (card numbers, IPs, other panels' calls never sent).
- Tests: `tests/test_intercom_door_calls.py` (generic settings and client, call state per brand, token cache and
  lockout, permissions, event filter, real HTTP server: LAN still 403 outside `/api/panel`, token checks, Room Access
  limits, door call, room call, event stream). Studio form checked at 1280 px and 390 px.

**Decisions:**
- Door audio/video for panels goes through the add-on's go2rtc stream (all brands, ISAPI for Hikvision), not HA's
  camera WebRTC (no Hikvision talk-back). Plain camera viewing stays on HA `camera_proxy` (C12).
- After an answer the sensor state returns to `idle` (state values unchanged); the new `call` attribute carries
  "answered", so other screens close their popup.
- `intercom` and `door_station` default to allowed when Room Access sets nothing (same as the other features).

**Open:** test with the lab Hikvision (ISAPI talk-back through go2rtc from Android 8.1) and one ONVIF doorbell;
AJ Panel side (O13): WebRTC library with `armeabi-v7a`; HA 2026.11 reports slow ICE answers for non-browser
WebRTC clients on HA's built-in go2rtc – watch for it.

---

## CCTV 1.5.0, Intercom 1.9.0, Room & Guest Pass 1.5.0 – what wall panels need (O9–O12)

**Asked for:** (1) security report: CCTV (:8098) and Door Station (:8091) answer the LAN without a login, so anyone on
the Wi-Fi could watch cameras and open doors; (2) the add-on side of the new AJ Panel features in `INTEGRATION.md`
(cameras C12, door station C13, notifications C14, per-panel features C2 – O9 to O12).

**Done:**
- Security: checked on current code by running both servers and calling every endpoint (snapshot, MJPEG, unlock,
  intercom, settings, GET/HEAD/POST) from a LAN address: all `403`; only the ingress proxy (172.30.32.2) and the HA
  machine itself (127.0.0.1) are answered. Fixed since CCTV 1.2.0 / Intercom 1.5.0 – the report describes older
  versions; changelogs now say so. Residual, documented: doorbell snapshots in `/local/ajnetweb_intercom/` are
  served by HA without login (random 96-bit names, last 20 kept – needed for phone push images).
- O9 CCTV: option `ha_camera_entities` (default off) → `ha_cameras.py` creates one HA MJPEG config entry per channel
  pointing at `http://127.0.0.1:8098/api/{mjpeg,snapshot}/<unique_id>` (no password stored), sets the device area
  from the channel name only when empty, removes only its own entries (tracked in `/data/ha_cameras.json`).
  Panels read `camera_proxy` with their own token. Tests: `tests/test_cctv_ha_cameras.py` (fake HA config flow).
- O10 Intercom: `last_visitors` (max 10, `{at, station, snapshot}`) on `sensor.ajnetweb_doorbell`, persisted in
  `/data/intercom/last_visitors.json`. Docs: door helper instead of `rest_command`; wrong port 8097 → 8091.
- O12 Room Access: `panel_features.py` + matrix column *Panel features* (cameras all/rooms/none/picked, door station, open
  doors, intercom, notifications) → `users.<id>.features`; a user with only features is published without `areas`
  (both readers – AJ Panel `Dash.roomAccess()` and the dashboard strategy – treat that as whole home). Names in the
  matrix are escaped now. Tests: `tests/test_room_access_features.py`; page checked at 1280 px and 390 px.

**Decisions:** O11 – no `sensor.ajnetweb_notifications`; add-ons use HA persistent notifications with ids
`ajnetweb_<slug>_…`, rings come from `last_visitors`, alarms from their sensors (no duplicate notification system).
Camera entities are opt-in so sites that already have the NVR in HA don't get duplicates.

**Open:** test `ha_camera_entities` on a real HA (MJPEG config flow + device area); the AJ Netweb dashboard does not
read `features` yet; the panel side (O13) in aj-audio.

---

## Remote Access 1.4.1 – status page ping

**Asked for:** the Remote Access page shows "Ping: …" and Server Ping "—" (demo site, tunnel connected).

**Done:** `features.hub_latency()` dialled `state.tunnel.server_addr` (public hub name from activation), but `run.sh`
points frpc at the LAN IP when the `server` option is a LAN address, so from inside the network the ping never
connected (NAT loopback) while the tunnel worked. New `tunnel_target()` reads `serverAddr`/`serverPort` from the
rendered `frpc.toml`; fallback = the API host (`SERVER_CONN`), and one log line says which addresses failed. Network
diagnostics `hub_tcp_ms` uses the same target. The agent clears a ping older than 5 min and retries a failing ping
every 30 s (was every 10 s, each failure blocking the status loop). Tests: `tests/test_tunnel_ping.py`.

---

## Prayer & Adhan 1.4.1 – adhan no longer loops

**Asked for:** once the adhan finishes it starts again.

**Done:** `player.py` – plain speakers (no Music Assistant, no announce feature; e.g. DLNA renderers, which often
default to loop mode) got `play_media` and nothing else, so repeat mode replayed the file. Now: `repeat_set off`
before playing (old value restored afterwards), and `finish_plain()` stops the player once the file is over
(position near the end or restarted near 0, max 15 s grace); it leaves a player alone that now plays something else.
Music Assistant and announce speakers are unchanged (they end and resume by themselves). `ha.py watch_states()`
ignores restored / unavailable→back / attribute-only state changes, so the *play now* input_button no longer fires
on every HA restart. Tests: `tests/test_adhan_player.py`.

**Open:** Quran-after-Fajr (`play_media()`, normal playback) still respects the player's repeat setting on purpose.

---

## Alexa Matter Bridge 1.2.1 – moved into this repository

**Asked for:** keep the Alexa bridge with the other AJ Netweb add-ons; it is how Alexa controls Home Assistant.

**Done:** `alexa_matter_bridge/` = the newest bridge (1.2.0 from `alexa_bridge` PRs #4/#5: voice commands, real
pairing fixes) + port fix: its page ran on **8095 on the host network – Music Assistant's port**; now 8285. Its test
moved to `tests/test_alexa_voice.py`. The older local copy (1.1.2) that was briefly committed here as 1.1.3 is replaced;
it is kept outside git in the workspace archive.

**Decisions:** slug stays `alexa_matter_bridge`. Sites on the old repository move with backup → install from this
repository → restore (CHANGELOG). Ports of all AJ add-ons are listed in the workspace `INTEGRATION.md`.

**Open:** bring it to the `ajnetweb_` conventions (config.json, build.json, licence check, CI images) – it is not in
the CI add-on list yet; close PRs #4/#5 in `alexa_bridge` and archive that repository.

---

## Room & Guest Pass Studio 1.4.1 – guest portal port

**Asked for:** the add-on would not start on the test box: "port 8097 is already in use".

**Done:** host port of the guest portal 8097 → **8297** (not 8098: CCTV Studio's page runs there on the host network) (container port unchanged); guest links follow the port
set in *Configuration → Network* (Supervisor `/addons/self/info`), so a clash can be fixed in the UI.

**Decisions:** 8097 belongs to Music Assistant's stream server, which AJ wall panels need on every site. Ports of all
AJ projects are listed in the workspace's `INTEGRATION.md` (Ports) – check it before giving an add-on a port.

**Open:** none.

---

## Music Assistant in each person's colours, music setup (Dashboard Suite 3.19.0)

**Asked for:** theme Music Assistant like the rest of the add-on, per user; Music Assistant is the music system;
how to play music from it (Spotify, YouTube Music, others) and set up what can be set up from our add-on.

**Done:**
- `custom:ajnetweb-music-browser-card` on the Music page: Music Assistant's library (favourites, playlists,
  radio, albums, artists, songs, search) as tiles in the dashboard's own design; tap to play on the chosen
  speaker. Data from MA's integration services and HA's media browser. Strategy option `music_library`.
- `custom:ajnetweb-music-library-card`: Music Assistant's own app, repainted with the person's appearance;
  opened full screen by the library's *Music Assistant* button (for its settings and music sources).
- Studio → Music tab (`music_setup.py`): live checks, install/start Music Assistant, connect it to HA,
  speakers count, YouTube Music helper add-on, and a guide per music service.
- Preview: `dev/fake-ma.html` stands in for Music Assistant (same colour variables); `?ma=0` hides it.

**Decisions:**
- *Our own library cards first, MA's app second.* Mukto saw that MA's app with our colours still looks like
  MA (its layout, fonts, shapes). The everyday browsing is therefore our card; MA's app is only for settings.
- *Theme through the dashboard, not the sidebar.* Music Assistant opens through HA ingress, which is the same
  web address as the dashboard, so our card can add a stylesheet to it. It sets Music Assistant's own colour
  variables (Vuetify `--v-theme-*`, Tailwind tokens) for both its modes. Nothing in Music Assistant changes;
  opened from the sidebar it keeps its own look. Patching HA's sidebar frame would break on HA updates (rule 2).
- *Ingress session the way HA does it:* `supervisor/api` `/addons/<slug>/info` and `/ingress/session`, which HA
  allows for normal users because Music Assistant sets `panel_admin: false`; validated every minute.
- *Music services are a guide, not automated:* every service needs the client's own login (OAuth, cookies),
  and Music Assistant has no API we may use for that without the client's token.
- *Recommended for GCC clients:* Spotify or Apple Music (easy logins) plus Radio Browser (Quran and local
  stations, free). YouTube Music works but needs a cookie that expires and a helper add-on. Anghami is not supported.

**Open:** check the repaint against a real Music Assistant (2.10) on a client system, phone and wall tablet; if
Music Assistant renames its colour variables in a later release, update `musicAssistantCss()`.

---

## Bubble and Pastel themes (Dashboard Suite 3.18.0)

**Asked for:** cards and looks inspired by https://jlnbln.gumroad.com/: his Rounded-Bubble theme and his
2026 Black Minimalist dashboard (near-black, pastel accents).

**Done:**
- `ajnetweb_dashboard/themes.py`: `rounded_bubble` (AJ Netweb Bubble, light + dark) and `pastel_minimal`
  (AJ Netweb Pastel, dark), documented in `ajnetweb-ui/docs/04-themes-branding.md`.

**Decisions:**
- Our own colour values built on `_mode()`; nothing from his YAML was used.
- His "7 custom colours" are already covered by our 10 per-person palettes, so no new palettes.
- Both themes in one PR because they edit the same lines of `themes.py`.

---

## Room card indicators (Dashboard Suite 3.17.0)

**Asked for:** cards inspired by https://jlnbln.gumroad.com/; his Custom Room Card's indicator icons.

**Done:**
- `ajnetweb-ui/src/cards/area.js`: one `_indicators()` list for the photo and tile styles; presence dot on
  the room icon (replaces the motion pill); new auto indicators (unlocked lock, open shades, fan, vacuum);
  `indicators:` option for the installer's own entities, `indicators: false` to hide.
- Sample villa: living-room presence sensor and a bedroom fan.

**Decisions:**
- Our own code; nothing from the store was used.
- The tile style skips indicators its quick buttons already show (AC, shades, fan).
- No Studio option yet: `indicators` is set in *My cards* or by hand; the generator adds the automatic ones.

---

## Appliance card (Dashboard Suite 3.16.0)

**Asked for:** cards inspired by https://jlnbln.gumroad.com/ ("lets get all card and add you magic touch
then its ours"); this one follows his free Washing Machine Cards (with a 3D printer version).

**Done:**
- New `ajnetweb-ui/src/cards/appliance.js` (`custom:ajnetweb-appliance-card`), documented in
  `ajnetweb-ui/docs/03-cards-reference.md`. Status from any entity (brand state words, on/off, a timer) or
  from power draw; progress from a % sensor or the timer; time left from minutes, a timestamp or the timer.
- Sample villa: dryer, dishwasher and printer sensors for the preview.

**Decisions:**
- Our own code; the store's files carry no licence for commercial use and were not used.
- Program steps the card can't say better itself (Rinse, Spin, ...) are shown next to "Washing".

**Open:** not placed by the generator yet (could join "Today at home" or the status card).

---

## Person card (Dashboard Suite 3.15.0)

**Asked for:** "https://jlnbln.gumroad.com/ check the cards from here ... lets implement it here", then
"lets get all card and add you magic touch then its ours".

**Done:**
- New `ajnetweb-ui/src/cards/person.js` (`custom:ajnetweb-person-card`), small and big sizes, documented in
  `ajnetweb-ui/docs/03-cards-reference.md`. Phone battery found from `person.attributes.source`
  (`sensor.<tracker>_battery_level` / `_battery`, charging from `_battery_state`).
- Preview: `?cards=` replaces the sample "My cards"; sample villa has trackers, batteries and a zone.

**Decisions:**
- The store's items (Julian / jlnbln) carry no licence that allows commercial use, so nothing was copied:
  the cards are our own code, with his designs used only as visual inspiration.
- Version 3.15.0: the upgrade PRs took 3.8.0-3.14.0 on main first.

**Open:** next from the same review: appliance card (washer / dryer / 3D printer), room card indicator
icons, a Rounded-Bubble style, a Pastel Minimal theme. The person card is not placed by the generator yet.

---

## Alarm pack (Dashboard Suite 3.14.0) and voice through Alexa (Alexa bridge 1.2.0)

**Asked for:** items 8 and 12 of the upgrade list: an alarm pack with Alexa arming, and voice control through
Alexa instead of a local Arabic voice assistant.

**Done:**
- `ajnetweb_dashboard/alarm.py` + Studio tab *Alarm*: existing panel or our own (HA `manual` platform as a YAML
  package), sensors per arm mode, alerts automation (sirens, critical push, lights), arming scripts
  `script.ajnetweb_alarm_arm_<mode>` labelled for Alexa. Endpoints `GET /api/alarm`, `POST /api/alarm/apply`;
  project key `alarm`; strategy option `alarm` when a source is chosen. Tests in `tests/test_alarm.py`.
- `alexa_bridge` 1.2.0: *Voice commands* section (house modes, scenes, ACs, pre-cooling, adhan, alarm arming)
  with the sentence to say; the untouched old default excluded list no longer blocks scripts and scenes.

**Decisions:**
- *"Both" sources* (Mukto's card defaulted to the recommended option): villas with a panel keep it; others get ours.
- *HA's manual alarm in a package*, not a template helper: documented, stable, supports code and delays.
- *No disarm by voice or script*, ever. Arming scripts only for modes the panel arms without a code.
- *Matter has no alarm, mode-select or "play" device for Alexa*, so modes, scenes, arming and adhan controls
  reach Alexa as switches.

**Open:** house modes still arm the first alarm found; when a villa has two panels, pick it in House modes.

## Water card (Dashboard Suite 3.12.0)

**Asked for:** item 11 of the upgrade list: water tank and irrigation card (the watchdog blueprint already
existed, the dashboard showed nothing).

**Done:**
- `cards/water.js`: tanks (level gauge, litres when a capacity is set), booster pump, watering zones with last
  watered and Run / Stop; `waterEntities()` finds them by name. New `water` insight (default on) and strategy
  option `water`.
- `ajnetweb_dashboard/water.py`: the timed watering script (open, wait, close; parallel, 1-120 min), created
  by Deploy when zones exist. Tests in `tests/test_water.py`; preview mocks (`?water=0` hides them).

**Decisions:**
- *Timer inside HA, not in the browser:* a closed tablet or phone must never leave a valve open.
- *Found by name*, like the AC share: HA has no device class for tank level or irrigation.
- *Main shut-off, leak and gas valves are never zones.*
- *The old insights default still means "all"*, so existing projects get the new card when it applies.

**Open:** schedules (watering days and times) are left to HA automations or the irrigation controller's app.

## Studio: photo framing, save as scene, finger drag (Dashboard Suite 3.11.0)

**Asked for:** item 10 of the upgrade list: Studio upgrades (photo upload and crop, scene capture, drag to
reorder rooms).

**Done:**
- Photo upload and mouse drag already existed. Added a crop dialog (4:3, drag + zoom, 400-1600 px JPEG) and
  pointer-event drag on the ⋮⋮ grip for touch screens in every sortable list.
- `ajnetweb_dashboard/scenes.py`: what a scene stores per domain (light brightness and colour, cover position,
  climate mode and setpoint, fan speed, speaker volume), save through `/api/config/scene/config/<id>` (the
  scene editor's API), then put the new entity in the room's area. Endpoints `GET /api/room/now?area=` and
  `POST /api/room/scene`. Tests in `tests/test_scenes.py`.

**Decisions:**
- *Real HA scenes in scenes.yaml*, not our own store: they work from automations, Alexa and HA's scene editor.
- *Scene ids `ajnetweb_<area>_<name>`*: saving the same name in the same room again updates it.
- *Speakers and switches are unticked by default*; unavailable devices can't be ticked.
- *Gates and garage doors are never offered* (they are in the access group, not covers).

**Open:** nothing.

## Wall panel setup (Dashboard Suite 3.10.0)

**Asked for:** item 9 of the upgrade list: set up a wall tablet by QR code instead of typing URLs.

**Done:**
- `ajnetweb_dashboard/wall_panels.py`: Wall Panel URLs (browser and `homeassistant://navigate/...`), QR codes
  as SVG (segno, installed in the image), Fully Kiosk tablets from the registries, and the profile calls
  (`fully_kiosk.set_config` startURL, `fully_kiosk.load_url`, motion switch, screensaver timer and
  brightness, screen-off timer 0).
- Studio tab *Wall panels*; endpoints `GET /api/wall_panels?base=` and `POST /api/wall_panels/apply`;
  project key `wall_panel_profile`. Tests in `tests/test_wall_panels.py`.

**Decisions:**
- *HA's Fully Kiosk integration, not Fully's own provisioning QR*: its actions are public and update-proof,
  and the installer sees each step's result. Fully's settings-file keys are not documented well enough.
- *QR codes are made in the add-on*, not in the browser bundle, so nothing is added to the card suite.
- *The address defaults to HA's internal URL* (then external); the installer can override it per scan.

**Open:** confirm on a real tablet that `startURL` is the key Fully accepts through `set_config`.

## Notifications in the header (Dashboard Suite 3.9.0)

**Asked for:** item 7 of the upgrade list: a notification centre in the dashboard (doorbell, alarm, water
leak, gate left open) with history.

**Done:**
- `cards/notifications.js`: logbook-based list (doorbell rings, alarm changes, safety on, doors/gates opened),
  grouped by day, new entries marked; `custom:ajnetweb-notifications-card`.
- Header bell with a count of new entries; opens the list in the shared sheet (`openCardSheet` in
  `cards/appearance.js`, which now also passes more-info on). Strategy fills the entities; `notifications: false`.
- Preview: `logbook/get_events` mock.

**Decisions:**
- *HA's logbook, not our own store:* every user may read it, it covers time the dashboard was closed, and
  nothing new is stored on the device.
- *"New" per person per browser* (localStorage): no admin-only API is needed.
- *Windows left out* of openings: too noisy; doors, gates and garages only.
- *The "Right now" card stays* for what is wrong at this moment; the bell is for what happened.

**Open:** "gate left open for N minutes" as its own entry (needs a duration rule).

---

## Iqamah, Jumu'ah, per-prayer speakers, Quran after Fajr (Prayer & Adhan 1.4.0)

**Asked for:** item 5 of the upgrade list: per-zone adhan, Iqamah reminder, Friday Jumu'ah settings, Quran after Fajr.

**Done:**
- Per-prayer `speakers` and `iqamah` minutes; `iqamah_lead` phone reminder and optional `iqamah_file`.
- `jumuah`: adhan at home on/off, own audio, reminder before, Surat Al-Kahf reminder; Dhuhr named Jumu'ah on Fridays.
- `quran_after_fajr`: file or http(s) stream, delay, volume, speakers; waits for the adhan and dua to finish and
  uses normal `play_media` (not an announcement).
- Settings are cleaned on save (media players only, bounded iqamah, http(s) URLs, HH:MM time); tests in
  `tests/test_adhan_settings.py`.

**Decisions:** no iqamah on Fridays (the khutbah sets the time); Friday follows the add-on's local time zone.

**Open:** show the iqamah time on the dashboard prayer card.

---

## Electricity bill estimate and AC share (Dashboard Suite 3.8.0)

**Asked for:** item 6 of the upgrade list: an energy card for SEC/DEWA bills with the AC share.

**Done:**
- Energy card: kWh this month, bill so far and projected month end (cost sensor if HA has one, otherwise a
  tiered tariff estimate), and the AC share of today's use from AC meters.
- Tariffs `sec` and `dewa` (`TARIFFS` in `cards/energy.js`), `auto` = SEC when HA's country is SA; own tiers in YAML.
- Strategy option `energy_tariff`, Studio select, preview `?cost=0` to see the estimate.

**Decisions:**
- *HA's cost sensor wins* over our estimate: it can carry the client's exact tariff.
- *No auto tariff in the UAE*: Dubai, Abu Dhabi and Sharjah have different utilities; the installer picks.
- *Estimates exclude meter and fixed fees* (they depend on the breaker size); the label says "est.".

**Open:** check the tariff figures against a current SEC and DEWA bill; ADDC/SEWA presets if needed.

---

## AC pre-cooling before prayers (Prayer & Adhan 1.3.0)

**Asked for:** item 4 of the upgrade list: "cool the majlis 30 minutes before Maghrib", summer/winter profiles.

**Done:**
- `ajnetweb_adhan/precool.py`: rules (prayers, minutes before, ACs, mode, summer and optional winter
  temperature, only when home, only in Ramadan), summer months, and the per-AC decision.
- The scheduler starts each rule before its prayers with `climate.set_temperature` (mode + temperature);
  helper `input_boolean.aj_netweb_precool`, event `ajnetweb_precool_started`, runs and skips in History.
- Studio tab *AC pre-cooling* with *Run now*; tests in `tests/test_precool.py`.

**Decisions:**
- *In the Prayer & Adhan add-on*, because it already has the prayer times and a scheduler.
- *Never override the family:* an AC already cooler, or in fan/dry, is left alone; pre-cooling never turns an AC off.
- *Independent of the adhan switch*, so a family can pre-cool without playing the adhan.

**Open:** a toggle for `input_boolean.aj_netweb_precool` on the dashboard prayer card; expose it to Alexa
with the other house controls.

---

## Release automation and beta/stable channels (no add-on version change)

**Asked for:** item 1 of the upgrade list: release automation with beta/stable channels and ready-made images.

**Done:**
- `.github/workflows/addon-images.yml` replaces `remote-access-image.yml` and covers every add-on: when a
  version changes on `main` or `beta` it builds amd64 + aarch64 images to `ghcr.io/ajnetworksa/{arch}-addon-<add-on>`
  (Remote Access compiled, as before). On `main` it also tags `<add-on>-v<version>` and publishes a GitHub
  release with the changelog section.
- `tools/release.py bump` sets the version everywhere it lives and opens the changelog entry.
- CI *versions* job: a pull request that changes an add-on without bumping its version fails.
- `docs/releasing.md`: the flow, the two channels and how to switch an add-on to the images.

**Decisions:**
- *Channels are branches* (`main` stable, `beta` via `…/aj-netweb-addon#beta`), so pilot sites just use a
  different repository URL and promotion is a merge.
- *A version is built once and never overwritten*, so stable gets the exact image pilot sites tested.
- *No `image` line added yet*: Home Assistant would fail to install until the images exist and are public.

**Open:**
- Create the `beta` branch, run the workflow once, make the packages public, then add `image` to each
  add-on's `config.json` (one add-on first).

---

## One look for every add-on (Dashboard Suite 3.7.0, Prayer 1.2.0, Intercom 1.8.0, CCTV 1.4.0, Room Access 1.4.0)

**Asked for:** "once the user chooses the appearance it should affect the other add-ons also, like door or
CCTV, so it will look one system".

**Done:**
- New `ajnetweb-ui/src/look/addon-look.js`, built to `ajnetweb_*/www/ajnetweb-look.js` (CI checks the copies).
  Inside HA (ingress, same origin) it reads the person's `ajnetweb_appearance`, the dashboard's strategy
  options and the theme list from the HA window, and sets each page's own CSS variables on `<body>`
  (a per-page map in `data-vars`), plus the wallpaper.
- The Studios' own colour pickers are hidden while it applies, with a note (English / Arabic).
- A few fixed dark shades in CCTV / Intercom / Room Access fixed for light themes.

**Decisions:**
- Reading the HA window (`home-assistant` element's `hass`) is the only way an add-on page can know who
  is logged in; it is wrapped so a page outside HA, or a future HA change, just keeps the add-on's own look.
- Remote Access left out (its page ships with the agent; not changed without being asked).
- The guest page of Room Access is not themed (guests are not HA users).

**Open:** the CCTV / Intercom video areas stay black on light themes (on purpose, for video).

---

## Personal appearance fix (Dashboard Suite 3.6.1)

**Asked for:** "if I try to change the appearance it doesn't work".

**Done:**
- The strategy now completes `hass` before building: if `hass.user` or the theme list is not there yet
  (HA builds strategy dashboards before they arrive), it fetches them with `auth/current_user` and
  `frontend/get_themes`. Before, the person's theme and wallpaper were dropped and room-scoped users
  could get the whole house on a cold start.
- The strategy has `shouldRegenerate`: rebuild when the registries, the user, the theme list or dark
  mode change (newer HA asks the strategy; older HA ignores it, the fetch above covers it).
- Preview: `?late=1` builds the dashboard without user and themes, like a cold start.

**Decisions:** fetch instead of waiting, so it works on every HA version.

**Open:** none.

---

## Doorbell popup on the wall panels (Dashboard Suite 3.6.0, Intercom 1.7.0)

**Asked for:** "doorbell popups on the wall panels".

**Done:**
- Intercom 1.7.0 publishes `sensor.ajnetweb_doorbell` (ringing for 60 s, doors / snapshot / camera) and
  creates `input_button.ajnetweb_open_door_N` helpers; a press (any source) opens that door.
- UI kit: `custom:ajnetweb-doorbell-card` watcher on every page → full-screen popup with live camera,
  tap-twice Open buttons, Dismiss, auto-close, chime, Fully Kiosk screen wake, Arabic RTL.
- Kiosk rule `doorbell` (who gets the popup) in the Studio; tests for the sensor payload and press mapping.

**Decisions:**
- *A sensor, not an event:* HA lets only admins subscribe to custom events; every user can read states.
- *input_button helpers to open:* any user may press a helper, the add-on (admin token) sees the
  `call_service` event. No add-on port is exposed to the browser, and the same helper works for Alexa,
  tiles and automations.
- *Live view with `camera_proxy_stream`* (HA's own signed MJPEG stream) instead of WebRTC: works for every
  camera and every browser, no extra component. Two-way talk stays in the Intercom page.

**Open:** test on a real Hikvision/Dahua station: ring → popup latency, MJPEG load on cheap tablets,
sound autoplay in the Companion app.

## PR #10 + #11 — House modes (Dashboard Suite 3.5.0)

**Asked for:** house modes (home, away, night) in the installer dashboard, wired through the Alexa bridge
(product plan item 8).

**Done:**
- Studio → **House modes**: Home / Away / Night / Guests with per-mode lights, AC, shades, music & TV, alarm
  and a scene to run; a list of lights no mode turns off; Alexa on/off. Saved in `project.json` (`house_modes`).
- Apply (and Deploy) writes `input_select.ajnetweb_house_mode`, `script.ajnetweb_mode_<mode>` and
  `automation.ajnetweb_house_modes` through HA's own APIs (input_select collection, script/automation config
  API, label and entity registries). Scripts of modes switched off are removed.
- `custom:ajnetweb-modes-card` and a new `modes` band (Home and Wall Panel, after the header).
- Tests: `tests/test_house_modes.py` (runs with the automatic checks).

**Decisions:**
- *The helper is the single source of truth, one automation does the work.* The dashboard, Alexa (via the
  scripts) and any automation only change the mode; the automation applies it. Nothing depends on the
  add-on running.
- *Scripts for Alexa*, not the input_select: Matterbridge exposes an input_select as a Matter mode-select,
  which Alexa can't drive; scripts become on/off switches ("turn on Away mode").
- *Entity lists from discovery at Apply time*, so gates and garage doors (the `access` group) are never closed
  by a mode and the Studio's excluded devices and hidden rooms are respected. Cost: Apply again after
  adding devices.
- *Not on restart:* the automation ignores the change from `unavailable` when HA starts, so a restart never
  re-arms the alarm or switches lights off.
- *Never disarm by default:* a mode that disarms can be triggered by voice without Alexa's PIN.

**Open:**
- Not tested on a real HA yet (tested with a fake HA, the preview and the Studio locally).
- Ramadan mode and adhan zones per mode (product plan item 8 mentions both).
- Alarm panels that need a code to arm: the mode can't arm them (no code is stored).
- `alexa_bridge`: `setup-matterbridge.sh` writes the plugin config to `/data/matterbridge/AlexaBridge/` with
  keys matterbridge-hass doesn't know (`exposeLabel`, `excludedPrefixes`); Matterbridge reads
  `/data/.matterbridge/matterbridge-hass.config.json` (`filterByLabel`, `entityBlackList`). So the label
  filter only works where it was set in the Matterbridge UI. The bridge UI's label list and expose buttons use
  REST endpoints HA doesn't have. Needs its own fix.

---

## PR #7 — Edit the dashboard without YAML (Dashboard Suite 3.4.0)

**Asked for:** "something still feels missing, and the dashboard feels YAML-based if it needs editing".

**Done:**
- Studio → **Layout** tab: drag-and-drop block order and visibility for Home and Wall Panel, top-row cards,
  room order, rename and photo upload, room style, camera choice and order, live preview + Apply.
- **My cards**: a native HA dashboard (`ajnetweb-cards`) edited with HA's visual editor. Its first page is
  merged into Home/Wall Panel, its other pages become extra pages; *Edit my cards* in the ⋯ menu for admins.
- Room tiles show the area photo.
- Follow-up ("do all, add temperature graphs per room, and instructions for other AI"):
  - Graph card (room temperature history) on the Climate page, room pages and the room sheet.
  - *Today at home* band: agenda, energy, all-room temperatures.
  - `AGENTS.md` (read by Codex, Cursor and others), `CLAUDE.md` (imports it), and `docs/ai-guide.md`
    (decision ladder for changing a client dashboard: HA settings → Studio → My cards, never take control).
- Follow-up ("merge 2 or more amps; each room's device only controls its room unless given permission;
  will new devices like Tuya show by themselves?"):
  - Music card *Also play in*: link / unlink speakers and amp zones, *Everywhere*, *Ungroup*.
  - Room & Guest Pass Studio 1.3.0 publishes the matrix (`sensor.ajnetweb_room_access`) with a new
    *Device room* per user; the strategy builds restricted users' dashboards from their rooms only and
    puts a room tablet's own room first.
  - New devices: already automatic (the strategy reads the registries on every load); added an Installer
    list of devices without a room and a playbook section.

**Decisions:**
- *HA's own visual editor for custom cards*, instead of building our own card editor. Every HA and HACS
  card works, it's familiar to installers, and it is stored in HA (backed up with HA).
- *Merge, don't replace:* the generated dashboard keeps following the house; the custom cards are read
  with `lovelace/config` (no admin needed to read) each time the dashboard is built.
- *Room names and photos go to the HA area registry*, so every other card and app sees the same names.
- *Graphs drawn by us (SVG)*, not HA's history-graph or ApexCharts: one look in every theme, no HACS
  dependency, works for non-admin users (history API).
- *Energy from HA's Energy settings and statistics*, so the numbers match HA's own Energy page.
- *Room access through a published sensor*, not by editing dashboards: the strategy dashboard has no stored
  views to edit, the rules apply live, and any number of users works. Honest limit: HA has no per-entity
  permissions for logged-in users, so this is "only what you see"; where it must be enforced, room passes
  (server-side 403) are the tool.
- *Publishing continues when the add-on is unlicensed*: the sensor only ever restricts, so stopping it
  would widen access.
- *Grouping with `media_player.join`*, HA's standard action, so it works for MA, Sonos and others alike.
- *AI rules in `AGENTS.md`*, the file most AI tools read; `CLAUDE.md` only imports it, so there is one copy.

**Open:** test on a real HA that non-admin users see the merged cards; photo upload from the Companion
app on iOS; energy card with a real Energy setup (single-meter grid layout of newer HA versions).

## AC pre-cooling — Dashboard Suite 3.3.1 (October 2026)

**Asked for:** an AC pre-cooling feature that starts cooling before occupants arrive.

**Done:**
- New bundled blueprint `ajnetweb_dashboard/blueprints/ac_precool_on_arrival.yaml`, listed in the Studio's
  Blueprints section and installed with the others.
- Trigger: a chosen person enters an approach zone while coming from away. Cools only units that are off and
  in a warm room; switches them off again if nobody gets home within the give-up time.

**Decisions:**
- Built as a blueprint, like the balcony AC protector, so installers set it up per villa in HA's own UI
  with no new add-on options or dashboard changes.
- Approach zone instead of the Proximity integration: it works with only the Companion app and a zone,
  and the radius directly sets how early cooling starts (about 1 km per minute of driving).
- The arrival check ignores leaving home (Home usually sits inside the approach zone).

**Open:**
- Schedule-based pre-cooling (e.g. before school pick-up) and a dashboard button/card for it.

## PR #6 — Organised layout, Flux-style rooms, Right now card (Dashboard Suite 3.3.0)

See `ajnetweb_dashboard/CHANGELOG.md` 3.3.0.

## PR #5 — Themes, personal appearance, kiosk menu, licensing, add-on updates (October 2026)

**Asked for:** better themes (native blur, liquid glass, popular market styles), gradient colours, colours
each person can change from their profile, updates to the add-ons where needed, and documentation and
records of everything.

**Done:**
- Five new themes in `ajnetweb_dashboard/themes.py`: Liquid Glass (light/dark), Native Blur (light/dark),
  Aurora (dark), Desert Dusk (light/dark), Material You (light/dark). 11 themes in total.
- **Personal appearance** (`ajnetweb-ui/src/core/appearance.js`, `cards/appearance.js`):
  - Each person picks a theme, one of 10 colour gradients and a gradient wallpaper from a palette button
    in the header.
  - Saved per HA user with `frontend/set_user_data` (key `ajnetweb_appearance`).
  - The strategy applies the person's theme and wallpaper when it builds the views; the cards apply the
    colour live.
- Studio → Design: default palette, personal on/off, wallpaper. The strategy editor has the same options.
- All themes: dialogs and menus are now opaque (`card-background-color`, `ha-dialog-surface-background`)
  even when cards are glass.
- Gradient accents: music play button, progress and volume, header title, nav bar, current prayer.
- Remote Access 1.2.5: frp client 0.71.0 → 0.71.1 (upstream patch; checksum check unchanged).
- Add-on check:
  - Every add-on is on the latest HA base image (3.24).
  - Alexa Bridge is pinned to the latest stable Matterbridge 3.10.14 and matterbridge-hass 1.5.0, so no
    change was needed.
- **Kiosk & ⋯ menu** (follow-up request: "I will lock it with kiosk"):
  - A ⋯ *More* button in the bottom bar holds the pages that don't fit, the appearance picker, profile,
    reload, HA settings, Studio and exit kiosk.
  - Each item, plus hiding HA's header and sidebar, has a per-user rule (everyone, admins, non-admins,
    nobody or named people), set in Studio → Design → *Kiosk & menu*.
  - The strategy writes `kiosk_mode` for the kiosk-mode plugin. kiosk-mode reads the generated dashboard
    config (`lovelace.config`); I checked its source.
- **Proprietary licensing** (request: "only I should be able to make those work"):
  - Offline Ed25519-signed licence keys, bound to the HA Install ID (`core.uuid`), with products and an
    optional expiry.
  - One key activates every AJ Netweb add-on on that HA (stored in `/config/.ajnetweb/license.key`).
  - Each add-on checks it (`ajn_license.py`). When locked, its pages show the activation screen, its API
    answers 402 and background work stops (adhan, doorbell events). Existing sites get a 14-day grace
    period after updating.
  - The Dashboard add-on publishes `sensor.ajnetweb_license`; the UI kit verifies the signed key in the
    browser (noble-ed25519) and caches the last valid one per browser.
  - Owner tool `tools/license/ajn-license.py`: keygen, issue (with a licences.csv register), inspect, sync.
  - Proprietary `LICENSE` file. The owner guide is `licensing/README.md`.
  - Not enforced until the owner creates the key pair and commits `licensing/public_key.txt`.
  - CCTV now maps the config folder (to read the Install ID).
  - Versions: Adhan 1.1.0, CCTV 1.3.0, Intercom 1.6.0, Sharing 1.2.0.
- **Remote Access = licence authority** (follow-up: "all apps should ask Remote Access; no separate key per app"):
  - Remote Access 1.3.0 signs a "green signal" every 10 minutes (`/config/.ajnetweb/remote_access.json`,
    valid 72 h) with its device key, attaching the client certificate issued by the AJ Netweb CA.
  - The other add-ons verify the chain to the pinned root CA (`licensing/root_ca.pem`), CN = Install ID,
    the signature, status and expiry.
  - It follows the subscription (suspended → lock, certificate revoked → signal withdrawn) and tolerates
    30 days offline.
  - The offline licence keys stay as a fallback. A heartbeat `entitlement` (AJN1) is stored for the
    browser check.
  - Works with the current server unchanged.
- **Remote Access closed-source build:**
  - `AJN_COMPILE=true` compiles the agent with Nuitka 4.2.2 (no docstrings or asserts, no `.py` in
    the image).
  - The workflow `.github/workflows/remote-access-image.yml` publishes compiled images to GHCR.
  - The steps to switch the add-on to images and move the source to a private repo are in
    `docs/remote-access-closed-source.md`.
  - Compilation was verified locally. The full image build runs in Actions, because the sandbox can't
    pull the HA base image.
- Docs: `04-themes-branding.md` rewritten (themes, market comparison, personal appearance, variables, the
  glass rule), options in `02`, card in `03`, playbook checks, `recommended-services.md`, this record.

**Decisions:**
- *Per-person storage = HA's own user-data store*, not an add-on database. It works without our
  add-on, needs no admin rights and follows the user to every device. HA's own profile theme is per browser
  only, which is why we didn't rely on it.
- *Wallpaper through the view `background` option* (a CSS string; checked in the HA frontend source,
  `hui-view-background.ts`), not card-mod.
- *No card-mod and no copied community theme.* We matched the popular looks (iOS/Liquid Glass, Graphite,
  Material, mesh gradients) with our own variables.

- *Kiosk rules resolved in the strategy*, not in the cards. The dashboard is generated per user, so a
  user's generated config only contains what they may see.

- *Offline signed licences instead of an online licence server* for the add-ons: villas often have weak
  internet, and nothing can be "switched off" by an outage. Revocation works through expiry dates.
  Remote Access keeps its online activation.
- *No "hidden secret key" in the code.* A secret inside client software can be extracted. The protection
  rests on the per-device key that never leaves the device, the CA key on the server, and short-lived
  signals bound to the Install ID.
- *Licensing ships disabled* (no public key or root CA in the repo) so that merging can't lock any site by accident.
  The owner enables it by committing their own public key. The private key never touches the repo or
  this session.

**Open / to verify on real hardware:**
- Licensing: generate the real key pair and commit the public key; test activation on a real HA;
  add the same check to Alexa Bridge (other repo); consider a private repo plus pre-built images.
- kiosk-mode with a strategy dashboard on a real HA (expected to work: kiosk-mode reads the generated
  config). Exiting kiosk as installer: log in as admin, or use the Fully Kiosk PIN.
- Blur cost on cheap Android tablets with Liquid Glass and Aurora (Material, Bento and OLED are the fallbacks).
- The wallpaper follows the device light/dark mode only after a reload.

## PR #4 — Music, prayer times, Prayer & Adhan add-on, product plan

**Asked for:** a native music player (YouTube, Spotify), an adhan app integrated in the dashboard, and a
professional plan.

**Done:**
- `custom:ajnetweb-music-card` built on **Music Assistant**:
  - Search across every provider added to Music Assistant, plus favourites and room chips.
  - Move music between rooms (`transfer_queue`) and drag to set the volume.
  - The *Media* page became **Music**.
- `custom:ajnetweb-prayer-card`: next prayer, countdown, times, Hijri date and adhan controls. Without the
  add-on it reads the native Islamic Prayer Times sensors.
- New add-on **Prayer & Adhan** 1.0.0 (`ajnetweb_adhan/`):
  - One-click Islamic Prayer Times setup.
  - Plays the adhan on chosen speakers: Music Assistant announcement, announce-capable speakers, or plain
    `play_media`.
  - Pauses TVs, restores volumes, separate Fajr adhan and dua.
  - Per-prayer offsets and volumes, phone reminders, Ramadan suhoor reminder, Hijri date.
  - Helpers for the dashboard, an event, and history.
- `docs/product-plan.md`: positioning, packages, backlog, roadmap, definition of done.

**Decisions:** Music Assistant instead of our own music server, because it handles provider changes.
We ship no adhan audio (copyright); the client uploads it. The old `adhan_smart_mute` blueprint is marked legacy.

**Caveats:** YouTube Music in Music Assistant is beta. Spotify needs Premium.

## PR #3 — Touch fix and team documentation (v3.0.1)

- Fixed: in the Companion app the room sheet opened and closed at once. The phone's synthetic "ghost click"
  hit the new backdrop. Fixed by swallowing that one click, closing only on a full backdrop tap, and
  ignoring stray `popstate` events.
- Team playbook `ajnetweb-ui/docs/01–06`: project steps, the five customisation levels, cards reference,
  themes, wall panels, developer guide.
- `npm run preview`: runs the real strategy and cards against a sample house, for screenshots and design work.

## PR #2 — Premium UI kit and dashboard strategy (v3.0.0)

- New UI kit (`ajnetweb-ui/`): vanilla Web Components, no Lit, no card-mod, public HA APIs only.
  - Device tiles: tap, drag to dim, hold for details.
  - Room cards with photos, and a room sheet.
  - Camera tiles, header, actions and a floating nav bar.
- The dashboard became a **strategy** (`strategy: custom:ajnetweb`): HA builds it live from
  areas/floors/devices, so new devices appear without a redeploy. The Studio only stores options.
- Decision: our own kit instead of forking HACS cards (Mushroom, Bubble, button-card). It stays upgradable,
  and there is one source for every client.

## PR #1 — Security and reliability fixes across add-ons

- **CCTV 1.2.0 and Intercom 1.5.0:**
  - Host-network ports were open on the LAN without login. They now answer ingress only.
  - Passwords are redacted in responses, and settings are kept in `ui_settings.json`.
  - Intercom: visitor photos get random names, and paths and cameras are detected instead of hard-coded
    per site. go2rtc is registered automatically.
- **Sharing 1.1.0:**
  - Guest links work: dedicated port 8097.
  - Deadlock fixed.
  - The guest PIN is enforced with a lockout.
  - Services are allow-listed.
  - Dashboard sync matches rooms exactly and takes a backup first.
- **Remote Access 1.2.4:** the diagnostic console had a shell injection (`uptime; …`). Commands now run
  without a shell, with per-command rules.
- **Alexa Bridge 1.1.0** (other repo):
  - Config written where Matterbridge reads it.
  - Connects through the Supervisor proxy.
  - Expose/hide works through entity labels.
  - QR pairing, backup/restore.
  - Status UI moved to port 8095.

## Before PR #1 (history)

- October 2026: Dashboard 2.0 (responsive generator and installer studio).
- Intercom 1.0–1.4: calling, unlock, WebRTC talk.
- CCTV 1.0–1.1: NVR wall, PTZ, playback.
- Sharing 1.0: room matrix, QR passes.
- Remote Access 1.2.x: frp tunnel, telemetry.
- Dashboard 1.x: blueprints, 5 themes.

---

## How to keep this record

For every PR, add a section at the top with: **Asked for**, **Done**, **Decisions**, **Open**.
Update the version table. Keep each add-on's `CHANGELOG.md` for the details; this file is the overview
for the team and for clients' project files.
