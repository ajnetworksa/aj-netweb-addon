# Home Assistant Add-on: AJ Netweb Intercom & Door Station Studio

## Quick Start Guide

1. **Install Add-on**:
   - Add this repository to your Home Assistant Add-on Store: `https://github.com/ajnetworksa/aj-netweb-addon`
   - Select **AJ Netweb Intercom & Door Station Studio** and click **Install**.

2. **Configure Door Station**:
   - Under the add-on **Configuration** tab (or in the Ingress Web UI **Settings** tab):
     - **host**: Enter your Door Station's LAN IP address (e.g. `192.168.1.60`).
     - **username** & **password**: Enter your admin credentials.
     - **brand**: Choose `auto`, `hikvision`, or `dahua`. Any other brand: add it in the Studio → Devices →
       *Add door station* → brand **Other brand (RTSP + Home Assistant)** (see "Door stations of other brands").
     - Customize door labels (**door_1_name** and **door_2_name**).
     - Start the add-on.

3. **Door Release & Chime**:
   - Open **Door Station** from the Home Assistant sidebar.
   - Press **Open** next to a door to open it for a few seconds.
   - When a visitor rings, the page chimes, shows the call and keeps a photo under **Visitors**.

---

## Tabs and the Manage button

| Tab | What it is for | Shown |
|---|---|---|
| **Live** | picture, Listen, Talk, open the doors, recent activity | always |
| **Visitors** | photos of everyone who rang | always |
| **Passes** | guest PINs, cards and QR codes on the door station | after **Manage** |
| **Rooms** | calls and announcements between the screens in the house | always |
| **Scanner** | finds door stations, indoor screens and access terminals on the network (by model: DS-KV/KD/KB, DS-KH, DS-K1T/K1A, DS-K2, Dahua VTO/VTH/ASI/ASC) | after **Manage** |
| **Settings** | door stations, indoor screens, door names, what happens when someone rings | after **Manage** |

**Manage** (top right) shows the set-up tabs; **Done** hides them again – useful on a wall tablet or a family phone.
Colours follow the dashboard appearance (⋯ → Appearance on the dashboard).

---

## Reading a card at the door

For a key fob or card without a printed number:
1. **Manage** → **Passes**.
2. Press **Read card at the door**, then hold the card in front of the selected door station's reader (60 s).
3. The number goes into **Card or QR number**. Fill in the rest and press **Create pass**.

Works with Hikvision door stations and access terminals (ISAPI *CaptureCardInfo*; older stations use their card
issuing mode). Other brands: type the card number.

---

## Dynamic Mobile Push Notifications (Hik-Connect / DMSS Engine)

The add-on features an automated, zero-maintenance notification system modeled after commercial apps like **Hik-Connect** and **Dahua DMSS**:

### Key Advantages:
- **No Hardcoded Device Entity IDs**: Dynamically discovers every active iOS & Android mobile companion app registered in Home Assistant in real time.
- **Rich Actionable Lock-Screen Buttons**:
  - `🔓 Unlock Main Gate`: Instantly opens relay 1 right from your lock screen.
  - `🔓 Unlock Pedestrian Door`: Instantly opens relay 2. After an unlock the notification is cleared on every phone.
  - `📹 Live View` (and tapping the notification): opens the dashboard (option `dashboard_path`, else the AJ Netweb
    dashboard), where the doorbell popup shows the picture and the Open buttons. The add-on page is not used: it is
    for administrators only.
- **Live Visitor Photo Attached**: the snapshot is copied to Home Assistant's `/local/ajnetweb_intercom/` folder under a random name (the last 20 are kept) and attached to the push notification. Note: Home Assistant serves `/local/` without a login, so anyone who is given such a link can open that picture.
- **Critical Audio Chime**: Bypasses silent switches and Do Not Disturb on iOS and Android so you never miss a visitor.
- **Zero YAML Automations Required**: A built-in Home Assistant WebSocket listener intercepts lock-screen action button taps (`mobile_app_notification_action`) and fires the door relay automatically.

---

## Home Assistant Automations & REST Integration (Optional)

### 1. Open a door from an automation
Press the door's helper - it works for every user, Alexa and automations, and Room Access decides which wall
panels may use it:
```yaml
action: input_button.press
target:
  entity_id: input_button.ajnetweb_open_door_1   # _2 = second door
```
Advanced: Home Assistant itself (same machine) may also call the add-on directly. Port 8091 answers only Home
Assistant and the sidebar - every other device on the network gets "403":
```yaml
rest_command:
  unlock_main_gate:
    url: "http://127.0.0.1:8091/api/unlock?door=1"
    method: GET
```

### 2. Doorbell popup on the dashboard (AJ Netweb Dashboard Suite 3.6.0+)
- On a ring, `sensor.ajnetweb_doorbell` turns `ringing` for 60 seconds. Every screen with the AJ Netweb
  dashboard open shows a full-screen popup: the live door camera and **Open** buttons (tap twice).
- Each door gets a helper, `input_button.ajnetweb_open_door_1` / `_2`. Pressing it opens the door, so you can
  also put it on any dashboard, give it to Alexa, or use it in automations ("open the gate when the car
  arrives"). Anyone with a Home Assistant login can press it, just like the lock-screen button.
- The camera shown is the add-on option `doorbell_camera_entity`, else the first door-like camera.
- Who sees the popup: Dashboard Studio → Design → Kiosk & menu → *Doorbell popup*.

### 2b. Door station on the dashboard for every user (AJ Netweb Intercom card)
The add-on page is for administrators only. So that everyone (phones, wall panels) can watch and answer:
- For every **door station** (smart stations, Hikvision, Dahua, RTSP stations) the add-on creates a normal Home
  Assistant camera, **`camera.ajnetweb_<station>`**,
  with Home Assistant's own *Generic Camera* integration (Settings → Devices & services → Generic Camera, entry
  *AJ Netweb · <station>*). Its video is the add-on's local stream (`rtsp://127.0.0.1:18554/…`, only reachable on the
  Home Assistant machine) and its picture is the station's current snapshot (smart stations: the last visitor
  photo). No address, login or password goes into it. A station with its own *Camera entity* keeps that one.
  Home Assistant opens the stream once while creating it (one short call to the station).
- The call to the station runs only while someone watches; picture thumbnails never start a call.
- `sensor.ajnetweb_doorbell` attribute `cameras` lists them: `[{station, name, camera}]`. On a ring, the camera of the
  station that rang is the popup's camera.
- The AJ Netweb dashboard shows them with the **AJ Netweb Intercom card** (Home → *Access*, Security → *Door
  station*, and inside the doorbell popup): live video, sound, **Talk**, **Answer / Hang up** and **Open** (tap twice).
  In your own dashboards: `type: custom:ajnetweb-intercom-card` (see the cards reference of the Dashboard Suite).
- Delete the camera in Home Assistant and the add-on will not create it again.
- Talk from the card goes through Home Assistant's WebRTC; when the station side does not take audio that way, the
  card says *Talking is not available on this door station yet* and keeps the video. Talking always works on the
  add-on page.

| Log message | What to do |
|---|---|
| *live camera for the dashboard not created yet: … (stream_io_error / timeout)* | the station did not answer the test call: check it is online and its SIP number (Settings → the station); the add-on tries again by itself |
| *Camera of door station … was removed in Home Assistant - not creating it again* | nothing to do. To get it back, remove the station in the add-on and add it again |

### 3. Last visitors (wall panels)
`sensor.ajnetweb_doorbell` carries `last_visitors`: the last 10 rings, newest first, each `{at, station, snapshot}`.
Every Home Assistant user can read it, so AJ wall panels show who rang without an admin login. No door codes or PINs
are ever in it.

### 4. Answering a door call (any screen, any brand)
- Two more helpers: `input_button.ajnetweb_call_answer` and `input_button.ajnetweb_call_hangup`. Pressing them
  answers / ends the call on the station that rang (Hikvision: ISAPI call signal; Dahua: hang up; other brands:
  their answer/hang-up address if you set one, otherwise talking simply starts with the live audio).
- `sensor.ajnetweb_doorbell` attribute `call` = `{state, station, since, by}`: `ringing`, `answered` (with the
  name of the person who answered) or `idle`. After an answer the sensor itself goes back to `idle`, so the popup
  closes on every other screen. An answered call ends by itself after 5 minutes.

### 5. Native Event Bus Hooks
- `ajnetweb_doorbell_ring`: Dispatched on doorbell button press (ideal for smart speaker chimes or flashing smart lights).
- `ajnetweb_door_unlocked`: Dispatched on electric strike release with door ID, label, and trigger source.

## Door stations of other brands

Hikvision and Dahua have their own modules (ring, doors, cards, call signal). Every other door station with an
RTSP camera works through **Other brand (RTSP + Home Assistant)**:

| Field | What to enter |
|---|---|
| RTSP video address | the station's RTSP stream, **without** the password (username and password above are added) |
| Snapshot address / HA camera | an HTTP snapshot address (same login), or a `camera.*` entity for still pictures |
| Ring comes from | the doorbell entity its Home Assistant integration already makes: an `event.*` (any new event = ring) or a `binary_sensor.*` / `input_boolean.*` that turns on |
| Open door 1 / 2 with | a `lock.*` (unlock), `switch.*` / `input_boolean.*` (turn on), `button.*` / `input_button.*` (press), `script.*`, or an HTTP address (`POST http://…` for a POST) |
| Answer / Hang-up address | optional, if the station has HTTP call control |
| Two-way audio over RTSP | on when the station supports the standard RTSP/ONVIF audio back-channel (most ONVIF Profile T doorbells, Akuvox, Dahua-made OEMs); switch off if the station misbehaves when talking |

If you paste an address with `user:password@` in it, the add-on moves the login into the username/password fields;
addresses are stored without passwords. Every station rings on its own now (not only the first one).

## Smart stations (face terminals with SIP)

Face-terminal door stations whose web page has a *Home Assistant* menu (vendor software `H26B…7551000`). They have
no RTSP; video, talk and ring go over SIP through this add-on. Several stations work at the same time.

Also sold as **Tuya / Smart Life "AI" door stations** (tested: model 999-1, firmware AI_363-V14, software
H26B-V291.7551000). What works depends on the firmware:

| Firmware | Live view / talk | Ring | Door open | Secure |
|---|---|---|---|---|
| with the Home Assistant module | SIP through the add-on, with a password | SIP call to the add-on | MQTT lock entity | full lock-down (below) |
| **without** it (`GetCapabilities`: `home_assistant installed: false`) | the station's own SIP port 5060 (no password), dialling the *Station SIP number* (default 999) | after **Secure**: at once – the station's own SIP client signs in to this add-on with a password (TCP 5070) and its call rings here; before that only a `Talk` passage record after the call | DTMF code over SIP (*Door open code*, default 1) – confirm the relay on site | built-in PBX off; SIP client signs in here; 5060 must be limited on the router |

Face and card events work on both, with names from the station's people list: face → Home Assistant event
`ajnetweb_access_granted` (`person`, `method`), known card → `ajnetweb_card_swiped` (`person`), unknown card
(`Illegal card`) → `ajnetweb_access_denied`. Card numbers are not written to the log.

In the Live tab smart stations open in **Video mode** (live video and sound through the add-on); *Quick pictures*
only shows the last visitor's picture on these stations. If the video does not start, the message under the picture
says why (for example the station does not answer on SIP 5060, or go2rtc is not running).

**Set up**

1. Add the station (Scanner or *+ Add Door Station Manually*), brand **Smart station**, its IP, and its **web login**
   (change the factory password on the station first).
2. In Home Assistant create a user for the station's MQTT (Settings → People → Users, *not* an administrator). The
   **Mosquitto broker** add-on must run; it accepts Home Assistant users.
3. Press **Secure** next to the station, enter that MQTT login, press **Secure now**. The add-on:
   - creates a random SIP account for this station (kept in the add-on only, never shown);
   - switches the station's Home Assistant service on: SIP *server_register* to this add-on (TCP 5070) and MQTT to
     your broker (door open, door state, doorbell and access events);
   - turns **off** the station's old SIP client on port 5060 (answers anyone with video and audio, no password) and
     its built-in phone server (default accounts);
   - waits until the station has signed in, then **checks** that ports 5060 and 15060 no longer answer a call without
     a password, and warns when the vendor app port 8189 is open;
   - finds the lock and doorbell entities the station made in Home Assistant and uses them for *Open door* and ring.
     Press **Secure** again a minute later if they were not there yet, or pick them in the station's settings.
4. The station shows **Secured** when it is signed in to the add-on.

**Network (the strongest protection – do it on every site)**

Put door stations in their own network (VLAN / guest network) and allow only:

| From → To | Port | Why |
|---|---|---|
| Home Assistant → station | TCP 80 | web API (set-up, snapshots) |
| station → Home Assistant | TCP 5070 | SIP registration and calls (with password) |
| station ↔ Home Assistant | UDP 41000–41099 (add-on) / 40000–40031 (station) | live video and talk |
| station → Home Assistant | TCP 1883 | MQTT (door open, events) |

Block everything else, in particular other devices → station 5060, 15060, 8189, 8089 (UDP), 9527, 15555, and the
station's internet access. This firmware has **no SIP encryption**: the password stops strangers calling the station,
it does not hide the picture on a shared network.

| Secure shows | What to do |
|---|---|
| ✕ *Sign in to the station – login refused* | wrong web password in the station's settings |
| ✕ *Station signed in to this add-on – not yet* | the station cannot reach TCP 5070 on Home Assistant: allow it on the router / VLAN |
| ✕ *Port 5060 / 15060 … still answers* | the firmware keeps it open: block it on the router / VLAN |
| ✕ *Port 5060 answers calls without a password* (station without the HA module) | needed for live view: allow 5060 only from the Home Assistant address on the router / VLAN; ask the vendor for firmware with the Home Assistant module |
| Log: *no Hikvision ISAPI, Dahua CGI or smart-station API answered* | wrong IP, brand or login – the station gets no listener until fixed |
| • *Vendor app port 8189 open* | block it unless the vendor's panel app is used |
| ✕ *MQTT broker – nothing answers on …:1883* | install / start the Mosquitto broker add-on |
| Log: *Door station … wrong SIP password from …* | someone (or an old station config) tries to register: press **Secure** again |

## Wall panels: door calls and room calls (`/api/panel`)

Port 8091 stays closed to the network, **except** `/api/panel/*`, which every request must call with
`Authorization: Bearer <the panel's own Home Assistant token>`. Home Assistant checks the token; wrong tokens from
one address are blocked for 5 minutes after 10 tries. What a panel may do comes from **Room & Guest Pass → Room
Access → Panel features** (`door_station`, `open_doors`, `intercom`; not set = allowed; admins = everything).
Panels never receive station addresses, passwords, RTSP links or card numbers.

| Call | What it does |
|---|---|
| `GET /api/panel/info` | who the panel is, what it may do, doors, stations (`talk` = live audio both ways; `snapshot` = `live` or `last_event`), ICE servers, current call |
| `GET /api/panel/events` | server-sent events for this panel only: `hello`, `ring`, `door_call`, `door_unlocked`, room-call events addressed to it, all-call broadcasts, display list. While connected the panel is listed as an intercom display |
| `GET /api/panel/door/snapshot?station_id=` | still picture of a door station; shared between panels for 1 s, so polling every 1–5 s is cheap. Smart stations (`snapshot: last_event`) only have the last visitor's picture – use `door/webrtc` for live |
| `POST /api/panel/door/webrtc?station_id=` | body = WebRTC offer (`application/sdp`, all candidates included), answer = SDP: live video **and** talk-back, through go2rtc (Hikvision via ISAPI audio, others via RTSP back-channel). Works with or without a ring (monitor mode); smart stations open a SIP call while someone watches |
| `POST /api/panel/door/call` | `{"action": "answer" \| "reject" \| "hangup"}` |
| `POST /api/panel/door/open` | `{"door": 1}` – only doors the panel may open |
| `GET /api/panel/intercom/displays` · `POST /api/panel/intercom/status` | other displays (no IP addresses) · set this panel's name, room, `available`/`busy`/`dnd` |
| `POST /api/panel/intercom/call` · `answer` · `ice` · `hangup` | room-to-room calls; the caller id always comes from the token |

The token travels like the panel's normal Home Assistant traffic (plain HTTP on the LAN unless HA uses HTTPS), so
treat the villa Wi-Fi as trusted or put panels on their own VLAN.

## Live view and talk-back (go2rtc)

Smart stations: go2rtc starts the call through the add-on only while someone watches (local RTSP 127.0.0.1:18554,
not reachable from the network) and hangs up when the last viewer leaves.

The add-on runs its own **go2rtc** for live video and two-way audio (Home Assistant's built-in go2rtc cannot be used
by add-ons any more). Nothing to set up:
- its API answers only inside this Home Assistant, with a new random password at every start;
- video and audio go over port **18556** (TCP and UDP) on the Home Assistant machine – keep it free;
- with AJ Netweb Remote Access it uses the AJ Netweb relay, so talking also works on mobile data.

| Message | What to do |
|---|---|
| *The live view service (go2rtc) is starting or stopped* | wait a few seconds; if it stays, restart the add-on and look for `go2rtc` lines in its log |
| Header shows *login failed* | the station refused the username/password: fix them under Settings → the station |
| *Reading a card on the station works with Hikvision…* | that brand cannot read a card for us: type the card number |

## Talking from a phone or computer needs https

Browsers only give a page the microphone when it is opened over **https** (or on the same machine). Opened as
`http://192.168.x.x`, the intercom page can show the video and play the visitor's voice, but you cannot talk back;
the page then says *"Talk needs the secure address (https). Listening only for now."*

- **At home:** use the secure home address from **AJ Netweb Remote Access 1.5.0+** (sidebar page *Secure address at
  home*, `https://<code>.lan.<AJ Netweb domain>`). The message on the intercom page has an **Open the secure address**
  button. In the Home Assistant app set it as the *Internal connection URL*.
- **Away:** the remote address (`https://<your-home>.<AJ Netweb domain>`) is already https.
- **AJ wall panels** are not affected: their call screen runs inside the app as a secure page.
- The door station side (go2rtc, ISAPI, RTSP back-channel) does not need https.

## Device certificates (https devices)

Cameras, NVRs and door stations use self-signed certificates. The add-on remembers each device's certificate the
first time it connects over https and refuses the device when it later shows a different one – otherwise anything on
the network could pretend to be the device and collect its admin password.

| You see | What to do |
|---|---|
| Badge **Certificate changed** on a device, log `Refusing <ip>:<port>: its certificate changed` | If you reset, updated or replaced the device: press **Trust new certificate**. If not, do not trust it – check what is on that address. |

Plain http devices are not affected.

## Licence

This add-on works only on a Home Assistant activated by AJ Netweb. Normally there is nothing to do here:
when **AJ Netweb Remote Access** is activated on this Home Assistant, it licenses every AJ Netweb add-on
automatically. Sites without Remote Access: open the add-on (or Dashboard Studio → Licence), copy the
**Install ID**, send it to AJ Netweb and paste the licence key you receive. Without either, the add-on runs
for 14 days, then shows the activation screen only.
