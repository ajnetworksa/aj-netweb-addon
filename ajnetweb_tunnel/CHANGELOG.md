# Changelog

## 1.5.5 - Security headers on the sidebar page
- The AJ Netweb sidebar page carries a Content-Security-Policy, `nosniff` and `Referrer-Policy`; its script moved
  out of the page (`status.js`).

## 1.5.4 - No more 400 Bad Request on the remote address
- **Fix:** when `configuration.yaml` had no `http: use_x_forwarded_for / trusted_proxies` lines (for example right after
  a fresh install), every visit to the remote address got **400 Bad Request**. The add-on now checks whether Home
  Assistant trusts it as a proxy and only then passes the visitor's address; otherwise it passes none, so remote
  access works anyway. It re-checks every ~5 minutes and switches by itself when you add the lines.
- The log warning now says that remote access works but Home Assistant cannot see the visitors' addresses.
- `local https: HTTP Error 404` every 10 minutes is replaced by one line: the AJ Netweb server does not offer local
  HTTPS yet (server update needed); asked again every 6 hours.

## 1.5.3 - Version Bumped
- Shared UI kit files (ajn-ui.css, ajn-ui.js) added to the page.

## 1.5.2 - Version Bumped
- Version bump; rebuilt UI bundle.

## 1.5.1 - AJ Cast and panel status in the health checks
- AJ Cast counts as the "Play my phone" receiver - no more false "AriaCast Receiver is missing" alert on sites that
  run AJ Cast.
- AJ wall panels report more to your installer: their Home Assistant connection (so a panel whose sign-in was
  rejected raises an alert), the Zigbee bridge serial set-up, the short reason of the last crash (AJ Panel 0.13.4+)
  and, only with installer management allowed, their room limits.

## 1.5.0 - Local HTTPS at home
- **New: a secure https address at home, set up by itself.** Browsers only allow the microphone on https pages,
  so the intercom could not talk back when Home Assistant was opened as `http://<ip>` at home. Each activated home
  now gets `https://<code>.lan.<AJ Netweb domain>` with a real certificate:
  - the key is made on this Home Assistant and never leaves it; AJ Netweb only signs a request for it;
  - the name points at this home's LAN address and follows it when it changes;
  - the certificate renews by itself (when a third of its life is left);
  - port 443 on the home network is opened once (8443 if 443 is already used by something else); the app
    restarts once for that. A port you set yourself under *Network* is kept;
  - only devices on the home network are answered on that port;
  - Home Assistant sees the real address of each phone or computer when it trusts this app as a proxy.
- The address is shown on the AJ Netweb sidebar page and published as `sensor.ajnetweb_local_https`
  (attribute `url`) for the other AJ Netweb apps, e.g. the intercom's "use the secure address" link.
- If the router blocks DNS answers with home addresses (DNS-rebind protection), the page says so.
- Switch off with the new option *Local HTTPS at home*.

## 1.4.3 - reports Home Assistant's port to the platform
- The status sent to the AJ Netweb platform now includes Home Assistant's port and whether it uses HTTPS, so the
  site's "local address" link is right on Home Assistant OS installed since 2026.8 (port 80 instead of 8123).

## 1.4.2 - The server's certificate is always checked
- **Security:** when the server was set to an IP address, the agent switched certificate checks off (activation,
  commands, backups). Anyone on the same network could then pretend to be the AJ Netweb server, receive the licence
  key and send commands to this Home Assistant. Now the certificate and name are always checked, and only HTTPS is
  used.
- The `server` option must be a name (e.g. `api.your-domain`); an IP address, `localhost` or `http://` is refused
  with a clear message on the add-on page. Sites using the default server change nothing.

## 1.4.1 - status page ping works on every site
- **Fix: "Ping: …" / Server Ping "—" never showed a value on some sites.** The ping dialled the hub address from
  activation, while the tunnel may use a different one (a LAN server address set in the `server` option, as on
  sites where the hub runs on the same network). The ping now uses the address the tunnel really connects to, falls
  back to the AJ Netweb API host, and the log says once why the hub can't be reached. Network diagnostics
  (`hub_tcp_ms`) use the same address.
- A ping that stops answering is no longer shown as the last good value for ever (cleared after 5 minutes), and a
  failing ping is retried every 30 s instead of every 10 s (each failed try held up the status page for up to 10 s).

## 1.4.0
- **AJ Audio status (multi-room music).** On sites with Music Assistant the status report now includes
  the Music Assistant add-on (running, version), whether the AriaCast Receiver and Snapcast providers are
  loaded, and every AJ wall panel (online, app version, sync connection and drops, crashes, automatic
  updates, Zigbee bridge) read from the panel's local status page. AJ Netweb uses it to warn your installer
  (panel offline > 10 min, unstable sync, Music Assistant down, AriaCast missing, failed panel update,
  panel app crash, Zigbee bridge error) before you notice.
  - New options `music_assistant_token` (long-lived token of a Music Assistant admin user, needed to list
    the panels) and `music_assistant_url` (only if Music Assistant is not on this Home Assistant).
  - Read-only: nothing is changed in Music Assistant or on the panels.
  - Panel names, addresses and models are only shared while *Allow installer management* is on; otherwise
    panels are reported by an anonymous id.

## 1.3.1
- **Security:** the remote diagnostic console now accepts only an exact list of read-only commands
  (`uptime`, `free`, `df`, `top -b -n 1`, `ip addr/route/link/neigh`, `netstat -rn/-tuln`,
  `cat /etc/resolv.conf`, `ha core check` and the `ha … info` commands, `ping -c 1-10 <host>`,
  `traceroute [-n] <host>`, `curl -I <url>`). Before, `curl` and `ha` took any arguments, so for example
  `curl -I -w @<file>` could print files from `/homeassistant` and `/data`.

## 1.3.0
- **Licence authority for all AJ Netweb add-ons.** When this Home Assistant is activated and the
  subscription is active, Remote Access publishes a signed licence signal
  (`/config/.ajnetweb/remote_access.json`) every 10 minutes. Dashboard, Prayer & Adhan, CCTV, Intercom
  and Guest Pass accept it, so no separate licence key is needed per add-on.
  - The signal is signed with this device's private key, which never leaves `/data`, and carries the
    client certificate issued by the AJ Netweb CA. It is valid for 72 hours.
  - A copied signal stops working when it expires and can't be renewed without the device key. It is
    rejected on another Home Assistant (wrong Install ID) and when forged with any certificate not issued
    by the AJ Netweb CA.
  - It follows the subscription: suspended → the add-ons lock; certificate revoked → the signal is
    withdrawn. Up to 30 days without reaching the server are tolerated (internet outages).
  - If the server's heartbeat includes an `entitlement` (AJ Netweb licence key), it is stored for the
    dashboard's browser check.
- The add-on page shows the licence signal given to the AJ Netweb add-ons.
- **Closed-source build:** with `AJN_COMPILE=true` the agent (`agent.py`, `features.py`, `attest.py`) is
  compiled to native modules with Nuitka. Docstrings and asserts are stripped, and no Python source is
  shipped. A GitHub Actions workflow builds and publishes ready-made compiled images, see
  `docs/remote-access-closed-source.md`.

## 1.2.5
- frp client updated 0.71.0 → 0.71.1 (upstream patch release; checksums verified at build time as before).

## 1.2.4
- **Security:** the remote diagnostic console checked only the start of a command and ran it in a shell,
  so `uptime; <anything>` was executed (e.g. reading the client private key). Commands are now parsed and run
  without a shell, with per-command argument rules.
- Fixed: with no server configured the add-on crashed at start (`die_soft` used before it was defined)
  instead of showing the configuration message.

## 1.2.3
- Live Battery Health and Signal Quality (LQI / RSSI) telemetry monitoring.
- Interactive Remote Diagnostic Console with safety allowlist for installers.
- Speed benchmark throughput tests (download & upload Mbps).
- Accurate version synchronization across Ingress UI and Server Admin Panel.

## 1.2.2
- Fix sidebar ingress status page loading (`Permission denied` and empty fields).
- Add live Server Ping / Latency metric badge in the UI and telemetry.
- Hardware binding: report hardware MAC address and machine ID during enrollment and heartbeats.
- Automatic add-on update engine option in configuration.
- Immediate status pre-seeding on container startup.
- Fix activation HTTP status parsing (`000000` error code bug).
- Support direct LAN IP server addresses with automatic TLS trust and LAN tunnel routing.
- Improved connectivity error reporting during activation and heartbeats.
- Configurable server address with direct LAN IP routing support.

## 1.2.0
- Safe Home Assistant updates: a backup is taken first and the update is rolled back
  automatically if Home Assistant does not come back healthy.
- Encrypted cloud backup to AJ Netweb (nightly if enabled) and one-click restore.
- Device inventory, network diagnostics (latency and speed to the AJ Netweb hub).
- Configuration templates applied by your installer (with automatic rollback on error).
- Temporary installer logins that delete themselves (shown on the AJ Netweb page).
- The owner can switch off installer access from the customer portal.

## 1.1.0
- Server-assigned Instance ID shown in the log and on a new AJ Netweb sidebar page.
- System health reporting (versions, add-ons, uptime, disk, backups, cameras).
- Optional remote maintenance by your installer (restart, updates, backups, logs) with an
  owner switch and a visible action log.

## 1.0.0
- First release: license activation, mTLS tunnel (frp 0.71.0), real-IP forwarding,
  WebRTC relay (TURN) settings, heartbeat and automatic certificate renewal.
