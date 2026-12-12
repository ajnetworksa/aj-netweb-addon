# AJ Netweb Remote Access

Secure access to your Home Assistant from anywhere — including live cameras and two-way intercom —
without opening ports on your router.

## Setup

1. Install this app/add-on and open the **Configuration** tab.
2. Paste the **license key** you received from AJ Netweb (`AJN-XXXXX-XXXXX-…`) and **Save**.
3. **Start** the add-on and open the **Log** tab. After a few seconds you'll see
   `Activated. Your remote address: https://<your-home>.<your-domain>`.
4. Add these lines to `configuration.yaml` (File editor or Studio Code Server) and restart
   Home Assistant:

   ```yaml
   http:
     use_x_forwarded_for: true
     trusted_proxies:
       - 172.30.33.0/24
     ip_ban_enabled: true
     login_attempts_threshold: 5

   web_rtc: !include ajnetweb/web_rtc.yaml
   ```

   If you already have an `http:` section, merge the keys into it. Without these lines remote access still works
   (since 1.5.4), but Home Assistant cannot see who visits; the add-on switches over by itself within about 5 minutes
   after you add them and restart Home Assistant.
5. **Settings → System → Network → Home Assistant URL → Internet:** enter your remote address.
6. In the Home Assistant Companion app, the same address is used automatically when you're away.

Test it on mobile data (Wi-Fi off): open the address, sign in, open a camera and try the intercom.

## Options

| Option | Description |
|---|---|
| `license_key` | Used once to activate this Home Assistant. You can clear it afterwards. |
| `allow_installer_management` | Lets AJ Netweb maintain this Home Assistant for you: safe updates (backup first, automatic roll-back), encrypted cloud backups, network checks, standard configuration packages, and short-lived technician logins for support visits. Also shares the device list (names, models) with your installer. Off = status reporting only, and any temporary technician login is deleted at once. Every action appears on the **AJ Netweb** sidebar page. |
| `manage_webrtc_config` | Writes the relay settings used for live video and intercom on mobile networks. |
| `music_assistant_token` | AJ Audio only: a long-lived token of a Music Assistant admin user. Lets AJ Netweb check your AJ wall panels (online, sync, updates) and warn your installer. Read-only. |
| `server` | Advanced – only when AJ Netweb support asks. The server **name** (e.g. `api.example.com`), never an IP address or `http://`: the server's certificate is always checked against that name. |
| `music_assistant_url` | AJ Audio only: address of Music Assistant if it is not the add-on on this Home Assistant (e.g. `http://192.168.8.5:8095`). Empty = automatic. |
| `local_https` | On by default: a secure `https://` address for use at home (see below). Off = no local https port. |
| `log_level` | `info` normally; `debug` if AJ Netweb support asks. |

## The AJ Netweb sidebar page

Shows your **Instance ID** (quote it when you contact support), the connection and subscription status,
this system's identifiers and versions, whether installer management is enabled, and every action your
installer performed.
Active **temporary technician logins** are listed there too, with their expiry time; they delete
themselves automatically.

## Secure address at home (local HTTPS)

Browsers only allow the microphone on `https` pages, so the intercom cannot talk back when Home Assistant is opened as
`http://192.168.x.x` at home. This app gives every home its own secure address, shown on the sidebar page:
`https://<code>.lan.<AJ Netweb domain>` (port `:8443` only when 443 was already in use).

- Nothing to set up: after activation the address and its certificate appear by themselves, and the certificate
  renews by itself. The app restarts **once** the first time, to open the port.
- It works only on your home network (other devices get no answer), and goes straight to Home Assistant - not through
  the internet.
- Use it on phones and computers at home; in the Home Assistant app put it as the **internal URL** (Settings →
  Companion app → Server → Internal connection URL). The panels and other devices can keep using the `http` address.
- The code in the address is random: it says nothing about you. The address points at your home's network address
  in public DNS (that address is only reachable inside your home).
- If the sidebar page says the network's DNS does not return the home address, the router blocks such answers
  ("DNS rebind protection"): allow `lan.<AJ Netweb domain>` there.
- The port is under this app's **Network** settings; if you change it, your choice is kept.

## Your customer page

AJ Netweb can send you a private link to your own service page: status, availability, monthly reports,
receipts and support requests. It also has a **Turn off installer access** button that works
immediately. Turning access back **on** is only possible here, in this app's configuration — nobody can
do it remotely.

## Troubleshooting

| What you see | What to do |
|---|---|
| Remote address gives **400 Bad Request** | Remote Access older than 1.5.4 and no `http:` lines: update the add-on, or add the `http:` lines above and restart Home Assistant |
| Log: `local https: the AJ Netweb server does not offer it yet` | the AJ Netweb server is older than this add-on – update the server (Local HTTPS part); remote access is not affected |


| Log message | What to do |
|---|---|
| `License key was rejected` | Check the key for typos; contact support if it is correct. |
| `already bound to another Home Assistant` | You moved to new hardware — ask support to reset the binding, then restart. |
| `Subscription inactive` / `Remote access paused` | Contact AJ Netweb about your subscription. Your home keeps working locally. |
| `not configured to trust this add-on as a reverse proxy` | Add the `http:` lines above and restart Home Assistant. Without them Home Assistant cannot see real visitor IPs, so its login protection cannot ban attackers. |
| `Add this line to configuration.yaml … web_rtc: !include ajnetweb/web_rtc.yaml` / cameras load on Wi-Fi but not on 4G | Add the `web_rtc:` line above and restart Home Assistant. |
| `Cannot reach api.<domain>; retrying in 60 s` | This Home Assistant has no working internet or DNS. Its own DNS must not be an add-on on the same machine (e.g. AdGuard): set the router as DNS (`ha network update …`), and point Home Assistant's DNS at AdGuard with `ha dns options --servers dns://<ip>` instead. |
| Sidebar: *DNS does not return the home address* (local HTTPS) | The router blocks DNS answers with home addresses; allow `lan.<AJ Netweb domain>` in its DNS-rebind setting. |

## Privacy & security

* The connection to AJ Netweb is outbound, encrypted, and uses a device certificate created on your
  Home Assistant (the private key never leaves it).
* Your cameras' RTSP streams never leave your home network; video is delivered through Home Assistant.
* Cloud backups are encrypted on this Home Assistant before they are uploaded.
* AJ Netweb's gateway inspects web requests to block attacks and bans addresses that try to guess
  passwords. See AJ Netweb's privacy policy for details.

## Licence for the other AJ Netweb add-ons

Remote Access is the licence authority on this Home Assistant. When it is activated and the subscription
is active, Dashboard, Prayer & Adhan, CCTV, Intercom and Guest Pass are licensed automatically. Nothing
needs to be entered in those add-ons. The add-on page shows *AJ Netweb add-ons: Licensed*.

- Keep Remote Access **running**: the licence signal is renewed every 10 minutes and is valid for 72 hours.
- Internet outages of up to 30 days don't affect the other add-ons.
- If the subscription is suspended, the other add-ons lock too.

