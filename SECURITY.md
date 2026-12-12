# Security – AJ Netweb add-ons

What each add-on protects, against whom, what it logs, and how to back up or remove it. Report a problem to AJ
Netweb support (not in a public issue).

## Supported versions

| Part | Supported |
|---|---|
| Home Assistant | 2024.11 or newer (the Dashboard Suite checks this); OS / Supervised installs with the Supervisor |
| Add-ons | the newest version of each add-on in this repository; fixes are not back-ported |
| Browsers | current Chrome, Edge, Safari, Firefox and the Home Assistant Companion app |

## Who we defend against

| Attacker | Example | Main defence |
|---|---|---|
| A guest or visitor on the home Wi-Fi | opens add-on ports, guesses a guest link | add-on pages only through Home Assistant ingress (admin sign-in); CCTV `:8098` and Intercom `:8091` answer only ingress and the HA machine (403 for the LAN); guest links are 256-bit random tokens, expire, and only reach the guest API |
| Someone on the internet | scans the remote address | Remote Access edge: TLS, WAF, rate limits, tenant gate; Home Assistant's own sign-in and IP bans behind it; the house only connects out (no open port) |
| A device on the LAN pretending to be a camera, NVR or door station | collects the device admin password | device certificates pinned on first use (`ajn_tls.py`); a changed certificate is refused until the installer presses *Trust new certificate* |
| Text an attacker controls (device names, guest names, audit details) | script injection into an add-on page | every value is escaped before it goes into a page; Content-Security-Policy on every page: scripts only from the add-on itself (`ajn_headers.py`) |
| A copied licence or Remote Access signal | runs the add-ons on another house | licences signed with AJ Netweb's Ed25519 key and bound to the Install ID; Remote Access signal signed by the device key, chained to the pinned AJ Netweb root CA, expires after 72 h |

Not in scope: someone with admin rights in Home Assistant, physical access to the Home Assistant machine, or a
compromised router.

## Door unlock (Intercom & Door Station)

- Doors open from: the add-on page (HA admin through ingress), `input_button.ajnetweb_open_door_<n>` (any HA user –
  restrict with Room & Guest Pass *Open doors*), wall panels through `/api/panel/door/open` with **their own HA token**
  (checked by Home Assistant; only the doors in the panel's `open_doors`; 10 wrong tokens → 5 minutes blocked).
- Panels and phones never receive station addresses, passwords, RTSP links, card numbers or PINs.
- Smart-station face terminals: their SIP port 5060 answers anyone with no password (vendor firmware). **Secure this
  station** turns it off and connects the station to the add-on's SIP registrar (digest password per station), then
  checks that 5060/15060 no longer answer. The vendor app port 8189 may open the door without a password – block it
  on the router. Best practice for every site: door stations in their own network (VLAN) that only Home Assistant
  can reach – see the Intercom documentation.
- Door-station passwords are stored in the add-on's `/data` only.

## CCTV

- The live wall, recordings and PTZ are only reachable through ingress; the LAN gets 403 on `:8098`.
- Optional HA camera entities (`ha_camera_entities`) point at `http://127.0.0.1:8098/…`: only Home Assistant itself
  can reach them, no camera password is stored in Home Assistant.
- NVR / camera passwords are stored in the add-on's `/data` only; https devices are pinned (see above).

## Remote access

- The house opens an outgoing tunnel (frp) with a client certificate made on the house; the private key never
  leaves Remote Access's `/data`. The server certificate is always checked (since 1.4.2).
- Installer actions (support login, backups, updates) are listed on the Remote Access sidebar page and can be turned
  off by the owner.
- Home Assistant should trust the add-on as a proxy (`http: use_x_forwarded_for / trusted_proxies 172.30.33.0/24`)
  so it sees real visitor addresses and IP bans work; without it remote access still works (since 1.5.4), but every
  remote visitor looks like the add-on.
- Local HTTPS at home: the key stays on the house; only a certificate request leaves it; the port answers private
  addresses only.

## Guest passes (Room & Guest Pass)

- A pass is a random 256-bit token in the link / QR code. It works only on the guest port, only for the rooms of the
  pass, only for the device types allowed for guests (lights, climate, covers, switches by default) in them, until it expires or is revoked. A pass PIN locks after
  wrong tries.
- The QR code is drawn in the page (never sent to an outside QR service: the link is the key).
- Every guest action is written to the audit log (actor, action, entity, room, time).

## Licensing

- Developer builds (empty `PUBLIC_KEY` and `ROOT_CA_PEM` in `licensing/ajn_license.py`) enforce nothing. Releases are
  built only with the public key set (`tools/check_license_build.py --release` in the image workflow). Only public
  material is in this repository; the signing key stays offline with AJ Netweb.
- New installations get 14 days, then the add-on pages show the activation screen and the API answers 402.

## What is logged

| Where | What | Not logged |
|---|---|---|
| Add-on logs (Supervisor) | start-up, device connections, errors, door opened (station, door), licence state | passwords, tokens, PINs, card numbers, guest links |
| Room & Guest Pass audit log (`/data/sharing/access_audit.json`) | guest and user actions: who, what, which device, room, time | the pass token |
| Intercom | last visitors (time, station, snapshot under a random `/local/ajnetweb_intercom/…` name, last 20 kept) | audio, video recordings |
| Remote Access | installer actions, tunnel state; the edge keeps access logs without query strings | Home Assistant traffic content |

## Backups and uninstalling

- Home Assistant backups include each add-on's `/data` (device passwords, SIP accounts, pins, guest passes). Keep
  backups as private as the house: protect them with the backup password / encryption key.
- Uninstalling an add-on removes its `/data`. These stay in the Home Assistant config and are removed by hand when no
  longer wanted: `/config/.ajnetweb/` (licence, Remote Access signal), `/config/www/ajnetweb*` and
  `/config/www/ajnetweb_intercom/` (dashboard files, visitor snapshots), `/config/ajnetweb/web_rtc.yaml`, the
  `automation.ajnetweb_link_*` automations and the `input_button.ajnetweb_*` helpers.
- Remote Access: deactivate the site in the AJ Netweb admin panel too, so its certificate and DNS name are revoked.
