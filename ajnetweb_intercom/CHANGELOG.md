# Changelog - AJ Netweb Intercom & Door Station Studio

## 1.16.1 - Door bell rings at once; cameras for every door station
- **Fix:** pressing the call button on a smart station without the vendor's Home Assistant module rang nowhere: the
  add-on only saw the call later as a "Talk" passage record. *Secure this station* now lets the station's own SIP
  client sign in to the add-on with a password (TCP 5070), so a visitor's call rings in Home Assistant at once
  (popup, phones, Intercom card) and can be answered with video and talk. The add-on's own calls to the station
  (live view, door open) still go to its port 5060. **Press *Secure this station* again** on existing stations.
- Every door station gets its Home Assistant camera now (Hikvision, Dahua and RTSP stations too, not only smart
  stations); a station with its own *Camera entity* set in the add-on keeps that one.
- Every station's live stream is written into go2rtc's own (private) settings file, so it is there after every go2rtc
  start; go2rtc restarts once when stations are added or changed.

## 1.16.0 - Door station on the dashboard for every user
- **New:** every smart station gets a normal Home Assistant camera, `camera.ajnetweb_<station>` (Generic Camera
  integration, entry *AJ Netweb · <station>*), so every user can watch it on the dashboard, not only administrators on
  the add-on page. Video = the add-on's local stream (127.0.0.1 only), picture = the station's last photo; no address,
  login or password goes into Home Assistant. The call runs only while someone watches. Deleted cameras are not
  created again.
- `sensor.ajnetweb_doorbell` has a new attribute `cameras` = `[{station, name, camera}]` (INTEGRATION.md C13); on a
  ring the camera of the station that rang is the popup's camera.
- Station pictures for Home Assistant are cached for a second, so open dashboards don't hammer the station.
- Needs AJ Netweb Dashboard Suite 3.24.0 for the new Intercom card.

## 1.15.4 - Door open no longer rings again; notifications open the dashboard
- **Fix:** opening the door (from the add-on, the dashboard or the phone notification) started a new ring on smart
  stations. The station writes every call as a "Talk" record, also the short call the add-on makes to send the door
  code, and the live view / talk calls. Talk records during our own call and for 30 s after it are no longer rings.
- Phone notifications: tapping the notification or **Live View** opens the dashboard (doorbell popup with picture and
  Open buttons) instead of the add-on page, which only administrators can open. The duplicate *Open Dashboard* button
  is gone, and the notification is cleared on every phone after **Unlock**.

## 1.15.3 - Smart-station live video and talk start (go2rtc exec rule)
- **Fix:** live video and talk never started on smart stations: go2rtc (1.9.12 and newer) refuses `exec` sources
  sent through its API, and the SIP-call stream of these stations is one. The stations' streams are now written into
  go2rtc's own config file (go2rtc restarts once when a new smart station appears), and go2rtc's exec module may
  only start the add-on's Python (`allow_paths`).
- The *Quick pictures* button is hidden for smart stations (they only keep the last visitor's photo, no live picture).

## 1.15.2 - Station dialog scrolls
- **Fix:** the Add / Edit door station dialog could not be scrolled on smaller screens, so the last fields and
  *Save Station* were out of reach. Long dialogs now scroll inside the window.
- Smart stations: the RTSP port field is hidden (these stations have no RTSP); clearer hint text.

## 1.15.1 - Smart stations found with their own login; clear login errors
- Auto-detect tries the smart-station login with the station's own user and password first: some firmware answers
  an empty login with an error page, so the station was not recognised and the page said "not connected".
- Login errors say why: *no web password saved for this station* (stations added from the Scanner) or the
  station's own message, also in the log.
- Checked on a live station (192.168.8.61): login, DeviceInfo, SIP number 999 answers with H.264 video
  (`profile-level-id=42000a; packetization-mode=0`) and G.711 audio.

## 1.15.0 - Smart stations: door open by DTMF, names on face and card events, refused cards
- **Door open on smart stations without a door entity:** *Open* (page, panels, `input_button.ajnetweb_open_door_1`)
  sends the station's DTMF code (default `1`, setting *Door open code*) as SIP INFO and RTP telephone-event – during
  the current call, or over a short call made just for it. The station accepts the code; the relay still has to be
  confirmed on site with a lock connected. A Home Assistant lock / button set for the door still wins.
- **Live video fix:** the direct SIP call now dials the station's number (setting *Station SIP number*, default
  `999` = building number) instead of a made-up name.
- **Face and card events with names:** the station's people list (read every 5 minutes) turns user ids and card
  numbers into names: *Ahmed came in (face)*, *Card used: Ahmed*. New Home Assistant events
  `ajnetweb_access_granted` (face) and `ajnetweb_access_denied` (unknown card, `Illegal card` record).
- A call the station writes twice into its records rings only once.
- Card numbers are no longer written to the add-on log.

## 1.14.1 - Live video in the page through WebRTC (smart stations start in video)
- **Fix:** smart stations showed "Connecting to video feed…" forever in the Live tab: the page only showed still
  pictures (smart stations have no live picture, only the last visitor's). **Video mode** now plays the station's real
  stream through the add-on's go2rtc (WebRTC; a SIP call for smart stations, RTSP for the others), and smart stations
  start in video. If the video cannot start, the page says why and falls back to pictures.
- The station list reports the detected brand (auto-detect), so the page knows a station is a smart station.
- Removed a lab STUN address that was built into the page.

## 1.14.0 - Smart stations without the Home Assistant module; passage-record events; no blind Hikvision guess
- Smart stations (also sold as Tuya / Smart Life "AI" door stations: 999-1, firmware AI_363-V14, software
  H26B-V291.7551000) whose firmware **has no Home Assistant module** (`GetCapabilities`: `home_assistant`
  `installed: false`) now work too: live view and talk call the station's own SIP port 5060 directly. **Secure**
  detects these stations, turns off the built-in PBX, leaves the SIP port on (it is the only way to the picture) and
  says to allow it only from Home Assistant on the router / door-station VLAN.
- Ring, card and face events from the station's **passage records** (`Talk`, `Card`, `Illegal card`, `Face`),
  read every 4 s; the ring is skipped when the station already rings through the add-on's SIP registrar or an
  MQTT ring entity.
- Model, serial and software version from the station's `DeviceInfo` page; its `"code": "success"` answers are
  understood.
- **Auto-detect no longer guesses Hikvision** for a station that answers neither Hikvision ISAPI, Dahua CGI nor the
  smart-station API (a Hikvision model name still counts as Hikvision): it logs one line and starts no listener,
  instead of `alertStream … HTTP Error 401` / `Connection refused` every few seconds.
- Brand `tuya` (from an earlier local draft) is read as `smartstation`.

## 1.13.0 - Device certificates pinned; escaped page text; security headers
- **Security:** https door stations (Hikvision, Dahua, other brands' door URLs, the Hikvision event stream) were
  connected with certificate checks off. The add-on now remembers each station's certificate on the first connection
  and refuses a different one ("Certificate changed" badge, *Trust new certificate* button after a reset or
  replacement).
- Visitor details, activity texts, push device names and error texts are escaped before they are shown.
- Every page and answer now carries a Content-Security-Policy (scripts only from the add-on itself, no inline code,
  page only inside Home Assistant), `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

## 1.12.1 - Door snapshot shared between panels; monitor mode confirmed
- `/api/panel/door/snapshot` is shared between panels for 1 s: many panels polling every 1–5 s cost one station
  request a second (INTEGRATION.md O20).
- `/api/panel/info` stations carry `snapshot: live | last_event` – smart stations only have the last visitor's picture,
  panels use `door/webrtc` there. `door/webrtc` works without a ring (monitor + talk-back) – documented.

## 1.12.0 - Smart stations (SIP face terminals) with a Secure button
- New brand **Smart station** (face terminals with SIP and no RTSP, vendor software H26B…7551000), found by
  auto-detect too. Live picture, talk, ring and door work through the add-on; any number of stations.
- **Secure** button per station: random SIP password per station (kept in the add-on only), the station's Home
  Assistant service registers to the add-on (TCP 5070) and to your MQTT broker, the old SIP client on port 5060
  (video and audio for anyone, no password) and the built-in phone server are switched off, then the add-on checks
  that 5060/15060 no longer answer and warns about the vendor port 8189. Lock and doorbell entities are found
  automatically.
- go2rtc's RTSP listener is on 127.0.0.1:18554 (local only) for the smart-station calls.
- New ports: TCP 5070 (SIP from door stations), UDP 41000–41099 (call media). Documentation: network rules for
  door stations and troubleshooting.
- **Needs an on-site test** on the first station (the station was offline while this was built).

## 1.11.0 - Talk-back works again, right brand, card reading
- **Fixed: live audio and talk-back** ("WebRTC negotiation error (503) … needs go2rtc"). Home Assistant's built-in
  go2rtc no longer offers its API to add-ons (since its 2026 security update), so the add-on now brings its own
  go2rtc 1.9.15: API only inside this Home Assistant (127.0.0.1, random password at every start), media on port
  **18556**. With AJ Netweb Remote Access it also uses the AJ Netweb relay, so talk-back works on mobile data.
  The go2rtc add-on (port 1984) still works as a fallback.
- **Fixed: a Hikvision station shown as "Dahua VTO".** When the Hikvision login failed (e.g. wrong password), the
  automatic brand check wrongly accepted the station as a Dahua. A Dahua now has to answer with its serial number,
  and DS-K… / Hikvision models stay Hikvision. The header now says **"login failed – check the username and
  password"** instead of "Online" when the station does not accept the login.
- **Fixed: "Punch on outdoor reader".** It used the first station instead of the selected one, and an ISAPI call
  many models do not have. It now asks the selected Hikvision station to read one card (ISAPI CaptureCardInfo, the
  older card issuing mode as fallback) and fills in the number. Other brands get a clear message.
- **Security: removed a password from the page code.** The "copy RTSP" button had a fixed fallback login written into
  the page (and copied a station's address with its login to the clipboard). The button is gone; station passwords
  never reach the browser.
- **Simpler, cleaner page** (first page on the shared AJ Netweb UI kit, `ajn-ui.css`):
  - header: name, one status line, sound / notifications / **Manage** (was "View Mode / Editor Mode"); the colour
    picker is gone – colours follow the dashboard appearance;
  - tabs: **Live, Visitors, Passes, Rooms, Scanner, Settings**;
  - **Passes**: one form (guest, door, valid for, PIN, card with **Read card at the door**) and the list of passes,
    each showing whether it is on the door station;
  - plain words everywhere (Open, Listen, Talk, Announce…), no emoji, no invented example devices or status lines
    (the Rooms tab lists the indoor screens you added); messages instead of browser pop-ups.
## 1.10.4 - Scanner knows access control and all Hikvision door stations
- The Scanner recognises every Hikvision intercom family by its model (DS-KV… door stations such as DS-KV9503-WBE1,
  DS-KD…, DS-KB… doorbells, DS-KH… indoor displays), Hikvision access control terminals (DS-K1T…, DS-K1A…) and
  controllers (DS-K2…), and Dahua VTO / VTH / ASI / ASC. Before, models outside a short list showed as "IP Camera".
  Access terminals and controllers are added like door stations (door open over ISAPI).

## 1.10.3 - Code clean-up
- Code clean-up in the Scanner and the event sender (no change in behaviour).

## 1.10.2 - Scanner name, docs
- The device finder is now simply called **Scanner** (menu, buttons and messages). It still finds Hikvision, Dahua
  and ONVIF devices the same way.
- README and Documentation brought up to date with the features of the last releases.

## 1.10.1 - Clear message when talk needs https
- Browsers only allow the microphone on https pages. When the intercom page is opened over plain http (e.g.
  `http://<ip>` at home), it now says so at the top - "Talk needs the secure address (https). Listening only for
  now." (English/Arabic) - instead of a vague error or silently going listen-only.
- With AJ Netweb Remote Access 1.5.0 the message has an **Open the secure address** button that opens the same
  page on the home's own https address (`sensor.ajnetweb_local_https`). New endpoint `GET api/local_https`.
- Calls between rooms still connect without https (listening only) and show the same message.

## 1.10.0 - Door calls for wall panels, door stations of every brand
- **Door stations of any brand**: new type *Other brand (RTSP + Home Assistant)* – live view and talk over RTSP,
  ring from the doorbell entity its HA integration makes (`event.*` / `binary_sensor.*`), doors opened through a
  `lock`/`switch`/`button`/`script` entity or an HTTP address. Passwords pasted inside addresses are moved to the
  password field; addresses are stored without them.
- **Every door station rings**, not only the first one; the ring snapshot comes from the station that rang.
- **Answer / end a door call from any screen**: new helpers `input_button.ajnetweb_call_answer` and
  `input_button.ajnetweb_call_hangup`; `sensor.ajnetweb_doorbell` attribute `call` shows ringing / answered (by
  whom) / idle. Answering closes the popup on every other screen.
- **Wall panels** (AJ Panel) get their own route `/api/panel/*` on port 8091, checked with the panel's own Home
  Assistant token and the Room Access *Panel features*: door video + talk-back for every brand, answer, open,
  room-to-room calls and a filtered event stream. Everything else on 8091 stays closed to the network.
- The Studio's live view uses the same code; error messages no longer include internal details.
- Studio: the station form fits on a phone.

## 1.9.0 - last visitors for wall panels
- `sensor.ajnetweb_doorbell` has a new attribute **`last_visitors`**: the last 10 rings, newest first
  (`at`, `station`, `snapshot`). Every Home Assistant user can read it, so AJ wall panels show "who rang" without
  an admin login. Kept across restarts; never contains door codes or PINs.
- Docs: opening a door from an automation now uses the door helper (`input_button.ajnetweb_open_door_1`); the
  `rest_command` example pointed at port 8097 (Music Assistant) - it is 8091.
- Security check: port 8091 answers only Home Assistant and the sidebar (ingress) - every other device on the
  network gets "403", so nobody on the Wi-Fi can open doors or watch the door camera (since 1.5.0). Sites on an
  older version: update.

## 1.8.0
- The Studio follows the person's AJ Netweb dashboard appearance (theme, colour, wallpaper), like every
  AJ Netweb add-on. Its own colour picker is hidden while it does, with a note saying where to change it.
  Opened outside Home Assistant (for example a kiosk tablet URL) it keeps its own look.

## 1.7.0
- **Doorbell popup on the AJ Netweb dashboard.** On a ring the add-on publishes `sensor.ajnetweb_doorbell`
  (state `ringing` for 60 s; doors, snapshot and camera as attributes). Dashboard Suite 3.6.0 shows a
  full-screen camera + Open popup on every panel and phone. A custom event alone wasn't enough: only admin
  users may subscribe to custom events, a sensor every user can read.
- **Open-door helpers:** `input_button.ajnetweb_open_door_1` (and `_2` when the second door has a name),
  created and named automatically. Pressing one opens that door - from the popup, a dashboard tile, Alexa,
  a scene or an automation. Opening is logged in the visitor history as "(dashboard)".
- Lock-screen actions and dashboard opens share one code path.

## 1.6.1
- Licence page: only asks for something when something is needed. With licensing not switched on, or when
  licensed through AJ Netweb Remote Access, it just shows the status (no licence key box or Activate button).

## 1.6.0
- **AJ Netweb licence:** this add-on now needs this Home Assistant to be licensed by AJ Netweb, normally
  through **AJ Netweb Remote Access** (no key to enter), or with an offline licence key (see `licensing/README.md`). Existing installations keep
  working for 14 days after updating; the add-on page shows the Install ID and an Activate box.
  Developer builds without a public key are not affected.

## 1.5.0
- **Security:** port 8091 (host network) was open to the LAN, so anyone on Wi-Fi could unlock doors.
  The studio now only answers Home Assistant ingress.
- **Privacy:** visitor photos for notifications were published under `/local` (no login needed) with
  guessable names (`latest_ring.jpg`). They now get random names and only the latest 20 are kept.
- Fixed: notification links pointed to one specific installation (`/67bcea52_ajnetweb_intercom`) and to
  `/ajnetweb`. The add-on path and the AJ Netweb dashboard are now detected automatically
  (or set `dashboard_path`).
- Fixed: snapshot fallback used camera ids from one site (`camera.192_168_8_2`). New option
  `doorbell_camera_entity`, otherwise door/gate cameras are detected automatically.
- Fixed: the WebRTC config contained an installer's LAN STUN server (`192.168.8.214`). New optional
  `stun_server` option instead.
- Fixed: live audio/talk asked go2rtc for a stream (`doorbell_live`) that was never created. The door
  station is now registered with go2rtc automatically (RTSP + ISAPI two-way audio on Hikvision), and both
  the built-in go2rtc and the go2rtc add-on are supported.
- Fixed: snapshots were written to the unmounted `/config/www`.
- Same settings fixes as CCTV (password placeholder, `ui_settings.json`), passwords redacted in responses.
- The server no longer silently moves to another port when 8091 is busy (ingress can't follow it).

## 1.4.4
- **Native Two-Way WebRTC Audio & Microphone Backchannel**:
  - Integrated zero-latency WebRTC live audio monitoring and bidirectional microphone backchannel directly into the addon UI.
  - "Listen to Audio": connects directly to local `go2rtc` engine via RTCPeerConnection, streaming outdoor door station microphone to browser/phone speakers.
  - "Talk to Door": captures browser microphone, packages Opus audio track, and bridges into Hikvision RTSP backchannel (`#backchannel=1`), broadcasting user voice out of the outdoor station speaker.
  - Built-in WebRTC proxy endpoint `/api/webrtc` in `server.py` routing directly to local `go2rtc` instance (`127.0.0.1:1984`) for seamless traversal across Ingress and local networks.

## 1.4.3
- **Calling-Style Mobile Push Notifications**:
  - Doorbell rings deliver continuous alarm stream audio (`alarm_stream: True`, `importance: "high"`, `priority: "high"`) waking Android and iOS screens with incoming call ringback.
  - Custom vibration pattern, persistent/sticky banner, red LED notification alert, and iOS critical chime (`doorbell_chime.wav`).
  - Corrected Ingress external link deep-action: tapping "Answer / Live View" now points directly to valid ingress path `/67bcea52_ajnetweb_intercom` and adds "Open Dashboard" shortcut (`/ajnetweb`).
  - High-reliability visitor snapshot engine: falls back to Home Assistant camera proxy (`/core/api/camera_proxy/camera.192_168_8_2`) if camera ISAPI client is busy, mirroring to both `/config/www` and `/homeassistant/www` with `0o644` permissions.
- **Kiosk View Mode vs Administrator Editor Mode**:
  - Operator/View mode hides credential provisioning, hardware learning, and device editing to prevent accidental alterations on wall tablets.
  - Dedicated "Outdoor Reader Hardware Learning Mode" moved cleanly into Credentials & Passes tab away from live view stream.

## 1.4.2
- **Room-to-Room Inter-Display Calling & Villa Broadcast System**:
  - **Direct Room-to-Room Calling (1-to-1)**: Call from one wall display/tablet to another (e.g. Master Bedroom to Kitchen or Majlis to Living Room) with full-screen calling dialog, telephone warble chime, and two-way audio.
  - **Villa All-Call Public Address (PA Broadcast)**: Broadcast audio chimes and voice announcements to all connected wall displays simultaneously ("Dinner is ready", "Guests in Majlis", "School bus has arrived") with automated Text-to-Speech playback.
  - **Indoor Display Directory & Auto-Discovery**: Real-time room directory listing active displays with online pulse badges, room identity assignment, and status controls (`Available`, `Do Not Disturb`, `Auto-Answer`).
  - **Physical Indoor Station Bridge (Hikvision DS-KH & Dahua VTH)**: Dial and ring physical wall-mounted indoor intercom monitors installed throughout the property via ISAPI/CGI.
  - **Full-Screen Calling Overlay**: Interactive modal with telephone ringback audio, animated audio waveforms, live call duration timer, mic mute toggle, and in-call gate unlock shortcut.

## 1.1.0
- **Direct Terminal ISAPI Credential & Guest Key Provisioning**:
  - Direct local ISAPI provisioning for Hikvision MinMoe and Access Control Terminals (`DS-K1T502DBWX-CQR`, `DS-K1T671TMFW`, `DS-K1T673TDGX`, `DS-K1T321MFWX`, `DS-K1T342DWX`).
  - **Eliminates Hik-Partner Pro & Web GUI Logins**: Installers and homeowners can issue guest credentials directly from the add-on interface without opening Hik-Partner Pro or logging into terminal IP addresses.
  - **Optical QR Code Generation**: Generates scannable QR tokens that are immediately verified by terminal cameras/scanners to unlock doors.
  - **Keypad PIN Management**: Provisions 4- to 8-digit temporary PIN codes directly to terminal hardware for entry on physical keypads and touchscreens via `#PIN#`.
  - **Interactive Guest Pass Modal**: Digital guest pass badge with real-time SVG QR code, large PIN badge, 1-click WhatsApp/SMS sharing, clipboard copy, and printable card.
  - **Automated Background Pruning Daemon**: Automatically deletes expired user and card credentials from the physical terminal memory every 60 seconds, keeping terminal storage clean.

## 1.0.1
- **Dynamic Hik-Connect / DMSS Mobile Push Notification Engine**:
  - Automatically discovers all active iOS & Android mobile companion apps registered in Home Assistant on the fly via Supervisor API.
  - Zero hardcoded entities: when customers delete/reinstall apps or buy new phones/tablets, notifications work immediately without modifying any YAML scripts or automations.
  - Actionable rich push payload: includes high-resolution visitor photo attachment, critical sound (bypasses silent/Do Not Disturb), and instant lock-screen action buttons (`🔓 Unlock Main Gate`, `🔓 Unlock Pedestrian Door`, `📹 View Camera`).
- **Native Lock-Screen Action Interceptor**:
  - Built-in Home Assistant WebSocket listener subscribes to `mobile_app_notification_action`.
  - Tapping "🔓 Unlock" on any phone lock screen triggers the door strike relay immediately without writing custom HA automations.
- **Snapshot Mirroring to Home Assistant Web Server**:
  - Automatically mirrors visitor snapshots to `/config/www/ajnetweb_intercom/latest_ring.jpg` and `/local/` for fast, authenticated remote rendering on iOS and Android.
- **Web Push & Browser Notifications**:
  - Desktop and mobile PWA browser notifications with 1-click permission toggle in header and settings.
- **Settings UI Upgrades**:
  - Real-time mobile device discovery inspector with active status chips.
  - 1-click "Send Test Ring & Push to All Devices" button for fast installer verification.

## 1.0.0
- Initial release of AJ Netweb Intercom & Door Station Studio for Home Assistant.
- Dual-brand native integration for Hikvision Video Intercom (ISAPI) and Dahua / Amcrest VTO Door Stations (CGI/RPC).
- Real-time persistent event monitoring stream for Doorbell Ring, Door Open/Close, and Tamper Alarms.
- Live synthesized Ding-Dong doorbell chime in browser using HTML5 Web Audio API.
- Instant electric strike remote door release (Relay 1 / Main Gate and Relay 2 / Pedestrian Door).
- Automated visitor photo capture on doorbell ring with gallery view and click-to-enlarge modal.
- REST API for Home Assistant automations (`/api/unlock?door=1`).
- Future-proof event dispatch to Home Assistant event bus (`ajnetweb_doorbell_ring`, `ajnetweb_door_unlocked`).
- Full Ingress UI with Cyber Cyan, Emerald Night, Tactical Amber, Crimson Alert, Titanium Slate, and custom color picker themes.
