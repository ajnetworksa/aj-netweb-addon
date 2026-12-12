# Changelog - AJ Netweb CCTV & NVR Studio

## 1.6.0 - Device certificates pinned; security headers
- **Security:** https NVRs and cameras were connected with certificate checks off, so a device on the network could
  pretend to be the NVR and collect its password. The add-on now remembers each device's certificate on the first
  connection and refuses a different one ("Certificate changed" badge, *Trust new certificate* button after a reset or
  replacement).
- Device names, recording details and error texts are escaped before they are shown.
- Every page and answer now carries a Content-Security-Policy (scripts only from the add-on itself, no inline code,
  page only inside Home Assistant), `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

## 1.5.5 - Version Bumped
- Shared UI kit files (ajn-ui.css, ajn-ui.js) added to the page.

## 1.5.4 - Version Bumped
- Version bump; rebuilt UI bundle.

## 1.5.3 - Scanner tells intercoms apart from cameras
- The Scanner shows Hikvision / Dahua door stations, indoor displays and access control terminals as what they are
  instead of "IP Camera" (same rules as the Intercom add-on).

## 1.5.2 - Code clean-up
- Code clean-up in the Scanner (no change in behaviour).

## 1.5.1 - Scanner name, docs
- The device finder is now simply called **Scanner** (menu, buttons and messages). It still finds Hikvision, Dahua
  and ONVIF devices the same way.
- README and Documentation brought up to date with the features of the last releases.

## 1.5.0 - cameras for wall panels and phones
- **New option `ha_camera_entities`** (off by default): every channel becomes a Home Assistant camera (`camera.*`,
  HA's MJPEG integration pointing at this add-on on 127.0.0.1). AJ wall panels, the AJ Netweb dashboard and phones
  show cameras with each person's own Home Assistant login; no camera password is stored outside the add-on.
  New cameras go into the area named in the channel name (never overriding the installer's choice); channels
  removed in the Studio, or the option switched off, remove only the cameras the add-on created.
- Security check: port 8098 answers only Home Assistant and the sidebar (ingress) - every other device on the
  network gets "403" for snapshots, live video, PTZ and settings (since 1.2.0). Sites on an older version: update.

## 1.4.0
- The Studio follows the person's AJ Netweb dashboard appearance (theme, colour, wallpaper), like every
  AJ Netweb add-on. Its own colour picker is hidden while it does, with a note saying where to change it.
  Opened outside Home Assistant it keeps its own look.

## 1.3.1
- Licence page: only asks for something when something is needed. With licensing not switched on, or when
  licensed through AJ Netweb Remote Access, it just shows the status (no licence key box or Activate button).

## 1.3.0
- **AJ Netweb licence:** this add-on now needs this Home Assistant to be licensed by AJ Netweb, normally
  through **AJ Netweb Remote Access** (no key to enter), or with an offline licence key (see `licensing/README.md`). Existing installations keep
  working for 14 days after updating; the add-on page shows the Install ID and an Activate box.
  Developer builds without a public key are not affected.
- The add-on now maps the Home Assistant config folder (needed to read the Install ID).

## 1.2.0
- **Security:** the studio runs on the host network, so port 8098 was open to the whole LAN with full NVR
  control and no login. It now only answers Home Assistant ingress.
- **Security:** device passwords are no longer returned by the save and adopt endpoints.
- Fixed: saving settings in the UI could replace the real password with the `••••••••` placeholder.
- Fixed: UI settings were written to `/data/options.json`, which the Supervisor rewrites on every start
  (changes were lost). They are now kept in `/data/ui_settings.json`.
- Faster: re-connecting devices no longer freezes the UI, and viewers of the same camera share one NVR
  snapshot request (less load on the NVR with several wall panels open).

## 1.0.0
- Initial release of AJ Netweb CCTV & NVR Studio.
- Dual-brand native support: Hikvision (ISAPI) and Dahua / Amcrest (CGI / RPC).
- Auto-detection engine for NVR model, channels, and capabilities.
- Live Multi-Camera Grid Wall with 1x1, 2x2, 3x3, and 4x4 responsive layouts.
- Low-latency live video streaming via native MJPEG and high-speed snapshots.
- Full virtual PTZ controller:
  - 8-directional D-Pad virtual joystick.
  - Optical Zoom In/Out, Focus Near/Far.
  - Variable PTZ speed slider (1 to 8).
  - 16 hardware preset positions with one-click jump and save.
  - Direct viewport touch/mouse drag-to-steer.
- NVR Historical Recordings Studio:
  - Date picker and channel filtering.
  - Interactive 24-hour visual timeline bar with colored continuous vs motion event blocks.
  - Time scrubber needle with exact timestamp hover.
  - Recording clip catalog with duration and playback launcher.
- Integrated Home Assistant Ingress web interface with dark mode.
