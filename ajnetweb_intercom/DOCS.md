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
   - Click **UNLOCK** to trigger your electric gate or door strike.
   - When a visitor presses the doorbell, your browser will chime, show an incoming call banner, and save a photo in the Visitor Gallery.

---

## View Mode vs. Editor Mode (Kiosk & Wall Panel Safety)

To ensure household members, guests, or wall-mount touch panels cannot accidentally alter device configurations, delete stations, or modify access passes, the interface features a dual-mode engine:

### 🔒 View Mode (Default / Operator / Kiosk)
- **Visible Elements**:
  - Live Video Stream & Fast Snapshot monitor.
  - Momentary Door & Gate Release buttons (Main Gate & Pedestrian Door).
  - High-resolution Visitor Snapshot Gallery.
  - Inter-room display communication.
  - Multi-station switcher pills (view feeds across multiple door stations).
- **Hidden / Restricted Elements**:
  - Scanner tab (finds Hikvision, Dahua and ONVIF devices). It tells door stations (DS-KV/KD, VTO), doorbells (DS-KB),
    indoor displays (DS-KH, VTH), access control terminals (DS-K1T/K1A, ASI) and controllers (DS-K2, ASC) apart from
    cameras by their model; access terminals and controllers are added like a door station (door open).
  - Access Passes & QR Code / PIN provisioning tab.
  - Hardware Settings, Device Adoption, Manual Station Add/Edit/Delete buttons.
  - RFID reader enrollment triggers.

### ✏️ Editor Mode (Administrator)
- Clicking the **Mode Toggle** in the top header switches instantly to **Editor Mode**.
- Unlocks full access to:
  - Network discovery and one-click station adoption.
  - Adding, editing, and deleting door stations and indoor touch displays.
  - Issuing temporary or permanent MinMoe QR codes and keypad PIN passes.
  - Hardware RFID learning mode and outdoor reader activation.
  - Mobile push notification engine settings.

Mode preferences are persisted in your browser's local storage.

---

## Two-Way Audio Architecture & Future-Proofing Analysis

### The Challenge of In-Browser Two-Way Audio
Commercial video doorbells from **Hikvision** (DS-KV8113, DS-KD8003, MinMoe access terminals) and **Dahua** (VTO2202, VTO2111) do not accept simple browser HTTP POST audio streams or standard browser WebRTC connections directly over plain HTTP.

Their speaker and microphone interfaces operate via:
1. **RTSP Backchannel (RFC 3984 / RFC 7798)**: Audio streamed from client to camera over RTP backchannel (`#backchannel=1`) encoded in **G.711u (PCMU)**, **G.711a (PCMA)**, or **G.722**.
2. **Hikvision ISAPI TwoWayAudio channel**: `/ISAPI/System/TwoWayAudio/channels/1/openDataChannel`, which requires persistent multipart chunked streaming with proprietary Hikvision audio headers and G.711 transcoding.
3. **Hikvision Private SDK**: Native C binary protocol over port 8000 (`NET_DVR_StartVoiceCom_MR_V30`).

### Architectural Comparison

| Feature | **AJ Netweb Intercom Studio** | **Advanced Camera Card (go2rtc)** | **hikvision-doorbell (MQTT)** |
| :--- | :--- | :--- | :--- |
| **Primary Focus** | Access control, RFID provisioning, door relays, mobile push, multi-device management | Real-time video/audio streaming engine & WebRTC player | Event bridge to Home Assistant via MQTT |
| **Two-Way Audio** | Inter-display WebRTC & audio listen | Real-time WebRTC microphone to camera RTSP backchannel | SIP PBX or Asterisk bridge required |
| **Audio Latency** | Sub-250ms (Display to Display) | **Sub-150ms** (Browser to Camera Speaker) | Variable depending on SIP setup |
| **Door Relays (1 & 2)**| Native 1-click momentary pulse | Requires HA service call scripts | Relies on MQTT switch topics |
| **RFID / Card Learning** | **Built-in outdoor reader hardware punch learning** | Not available | Not available |
| **QR / PIN Pass Issuer** | **Direct MinMoe ISAPI memory push** | Not available | Not available |
| **Device Discovery** | **Built-in Scanner** | Manual RTSP URL configuration | Manual IP entry |
| **Cloud-Free Push** | **Dynamic iOS & Android Companion App Push** | Standard HA automation needed | Standard HA automation needed |

### Recommended Future-Proof Architecture: The Perfect Pair
For the ultimate smart home intercom experience, the industry-standard architecture is:
1. **AJ Netweb Intercom Studio**: Acts as the centralized hardware manager, handling ISAPI access control, electric strike releases, visitor snapshots, zero-cloud mobile alerts, and RFID card enrollment.
2. **Advanced Camera Card (`go2rtc`)**: Handles the live video stream and WebRTC two-way audio talkback. Because `go2rtc` specializes in media transcoding, it bridges browser audio (Opus) directly into Hikvision/Dahua RTSP backchannels (`rtsp://admin:pass@IP:554/Streaming/Channels/101#backchannel=1`).

#### Recommended `go2rtc.yaml` Configuration for Hikvision Door Station:
```yaml
streams:
  front_doorbell:
    - rtsp://admin:YourPassword@192.168.1.60:554/Streaming/Channels/101#backchannel=1
    - ffmpeg:front_doorbell#audio=opus
```

#### Advanced Camera Card Lovelace Configuration:
```yaml
type: custom:advanced-camera-card
cameras:
  - camera_entity: camera.door_station
    live_provider: go2rtc
    go2rtc:
      stream: front_doorbell
    menu:
      buttons:
        microphone:
          mode: momentary
```

---

## Outdoor RFID Reader Learning Mode (Hardware Punch)

When issuing access passes for keycards, fobs, or stickers without visible printed serial numbers:
1. Switch the add-on to **Editor Mode**.
2. Open the **Access Passes & QR** tab.
3. Scroll to **Outdoor Reader Hardware Learning Mode**.
4. Click **🎴 Activate Outdoor Reader (Punch Card to Enroll)**.
5. Walk up to the outdoor door station and swipe your card against the reader.
6. The door station beeps, captures the Mifare 13.56MHz or EM 125kHz UID, and sends it directly to the add-on via ISAPI.
7. The captured card number is automatically inserted into the guest pass creation form!

---

## Dynamic Mobile Push Notifications (Hik-Connect / DMSS Engine)

The add-on features an automated, zero-maintenance notification system modeled after commercial apps like **Hik-Connect** and **Dahua DMSS**:

### Key Advantages:
- **No Hardcoded Device Entity IDs**: Dynamically discovers every active iOS & Android mobile companion app registered in Home Assistant in real time.
- **Rich Actionable Lock-Screen Buttons**:
  - `🔓 Unlock Main Gate`: Instantly opens relay 1 right from your lock screen.
  - `🔓 Unlock Pedestrian Door`: Instantly opens relay 2.
  - `📹 View Live Camera`: Deep-links directly to the Door Station video feed.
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

## Wall panels: door calls and room calls (`/api/panel`)

Port 8091 stays closed to the network, **except** `/api/panel/*`, which every request must call with
`Authorization: Bearer <the panel's own Home Assistant token>`. Home Assistant checks the token; wrong tokens from
one address are blocked for 5 minutes after 10 tries. What a panel may do comes from **Room & Guest Pass → Room
Access → Panel features** (`door_station`, `open_doors`, `intercom`; not set = allowed; admins = everything).
Panels never receive station addresses, passwords, RTSP links or card numbers.

| Call | What it does |
|---|---|
| `GET /api/panel/info` | who the panel is, what it may do, doors, stations (`talk` = live audio both ways), ICE servers, current call |
| `GET /api/panel/events` | server-sent events for this panel only: `hello`, `ring`, `door_call`, `door_unlocked`, room-call events addressed to it, all-call broadcasts, display list. While connected the panel is listed as an intercom display |
| `GET /api/panel/door/snapshot?station_id=` | still picture of a door station |
| `POST /api/panel/door/webrtc?station_id=` | body = WebRTC offer (`application/sdp`, all candidates included), answer = SDP: live video **and** talk-back, through go2rtc (Hikvision via ISAPI audio, others via RTSP back-channel) |
| `POST /api/panel/door/call` | `{"action": "answer" \| "reject" \| "hangup"}` |
| `POST /api/panel/door/open` | `{"door": 1}` – only doors the panel may open |
| `GET /api/panel/intercom/displays` · `POST /api/panel/intercom/status` | other displays (no IP addresses) · set this panel's name, room, `available`/`busy`/`dnd` |
| `POST /api/panel/intercom/call` · `answer` · `ice` · `hangup` | room-to-room calls; the caller id always comes from the token |

The token travels like the panel's normal Home Assistant traffic (plain HTTP on the LAN unless HA uses HTTPS), so
treat the villa Wi-Fi as trusted or put panels on their own VLAN.

## Live view and talk-back (go2rtc)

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

## Licence

This add-on works only on a Home Assistant activated by AJ Netweb. Normally there is nothing to do here:
when **AJ Netweb Remote Access** is activated on this Home Assistant, it licenses every AJ Netweb add-on
automatically. Sites without Remote Access: open the add-on (or Dashboard Studio → Licence), copy the
**Install ID**, send it to AJ Netweb and paste the licence key you receive. Without either, the add-on runs
for 14 days, then shows the activation screen only.
