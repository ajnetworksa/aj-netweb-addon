# AJ Netweb Intercom & Door Station Studio for Home Assistant

Video intercom and door station page for Home Assistant: Hikvision, Dahua, smart-station face terminals (SIP) and any door station with RTSP. Live picture and two-way talk, open the doors, doorbell alerts on phones and wall panels, guest passes (PIN, card, QR) and calls between rooms.

![Door Station](https://raw.githubusercontent.com/ajnetworksa/aj-netweb-addon/main/ajnetweb_intercom/icon.png)

## Features

- **Device certificates pinned**: https door stations are trusted on first use; a changed certificate is refused until you press *Trust new certificate*.
- **Every brand**: Hikvision Villa & Modular Video Intercoms (ISAPI), Dahua / Amcrest VTO Door Stations (CGI/RPC), and any other door station with RTSP (*Other brand*: ring from a Home Assistant entity, doors via an entity or HTTP, talk over the RTSP back-channel).
- **Smart stations / Tuya AI door stations (face terminals with SIP, no RTSP)**: live picture, talk, ring and door through the add-on, with
  a **Secure** button that turns off the station's SIP port that answers anyone and connects it to the add-on with
  its own random password. Needs the Mosquitto broker for opening the door from Home Assistant. Allow TCP **5070**
  and UDP **41000–41099** from the door stations to Home Assistant (see Documentation).
- **Any number of door stations**: each rings, streams and opens its doors on its own.
- **📟 AJ wall panels**: ring popup, answer and talk, open doors and room-to-room calls on AJ Panel wall panels, each panel with its own Home Assistant login and the rights set in Room & Guest Pass.
- **Last visitors**: the newest visitor photos for the dashboard and wall panels.
- **Door station on the dashboard for everyone**: each smart station gets a Home Assistant camera
  (`camera.ajnetweb_<station>`), shown with the AJ Netweb Intercom card: live video, talk, answer and open.
- **Manage / Done**: set-up tabs (Passes, Scanner, Settings) only after pressing Manage – safe on wall tablets and family phones.
- **Read card at the door**: hold a card or key fob in front of a Hikvision station's reader to put its number into a guest pass.
- **Guest passes**: PIN, card or QR code for one door and a limited time, saved on the Hikvision door station or access terminal (DS-K1T…).
- **Two doors**: Momentary electric strike pulse for Door 1 (Main Gate) and Door 2 (Pedestrian Door).
- **📱 Dynamic Mobile Push Notifications**: Zero-YAML notifications modeled after Hik-Connect and DMSS. Discovers all active mobile companion apps, sends critical alerts, and attaches live visitor photos with lock-screen unlock buttons.
- **🔍 Built-in Scanner**: Auto-discovers IP intercoms, indoor stations, and NVRs on your local network.
- **🎙️ Two-way audio** (own go2rtc built in since 1.11.0, port 18556): talk to the door station through go2rtc (built into Home Assistant), and room-to-room calls between displays. Browsers need **https** for the microphone: use the secure home address from AJ Netweb Remote Access 1.5.0+ (the page offers it when opened over http).
- **Customizable Cyber Themes**: 5 curated themes, custom hex accent color picker, and pure OLED black mode.

## Configuration

In Home Assistant, navigate to **Settings** → **Add-ons** → **AJ Netweb Intercom & Door Station Studio** → **Configuration**:

```yaml
brand: auto                  # auto | hikvision | dahua
host: 192.168.1.60          # IP address of your Door Station
http_port: 80               # HTTP port
rtsp_port: 554              # RTSP port
username: admin             # Door station username
password: YourSecretPassword
door_1_name: Main Gate      # Relay 1 label
door_2_name: Pedestrian Door # Relay 2 label
auto_snapshot_on_ring: true # Auto snapshot when bell rings
ha_notify_on_ring: true     # Dispatch HA automation event
push_notify_mode: all_mobile_devices
critical_push_sound: true
```

All settings can also be modified directly within the Ingress Web UI!
