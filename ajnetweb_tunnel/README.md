# AJ Netweb Remote Access

Secure remote access, live cameras and two-way intercom for Home Assistant, provided by AJ Netweb.
No port forwarding, device-certificate (mTLS) protected, with real-IP forwarding so Home Assistant's
own login protection keeps working.

## Features

- **Remote address** `https://<your-home>.<AJ Netweb domain>` – works on mobile data, no router changes.
- **Secure address at home** (local HTTPS, 1.5.0) – `https://<code>.lan.<AJ Netweb domain>` with a certificate that
  renews by itself. Browsers only allow the microphone (intercom talk-back) on https pages.
- **Cameras and intercom on mobile data** through the AJ Netweb relay (WebRTC/TURN settings written for you).
- **Licence for every AJ Netweb add-on** on this Home Assistant (Dashboard, Prayer & Adhan, CCTV, Intercom, Guest Pass).
- **Installer care** (can be switched off): safe updates with roll-back, encrypted cloud backups, health checks –
  every action listed on the AJ Netweb sidebar page.

## Required: two lines in `configuration.yaml`

After the first start the log shows two warnings until these are added. Add them (File editor or Studio Code
Server), then restart Home Assistant:

```yaml
http:
  use_x_forwarded_for: true
  trusted_proxies:
    - 172.30.33.0/24

web_rtc: !include ajnetweb/web_rtc.yaml
```

| Log warning | Why it matters |
|---|---|
| `Remote access works, but Home Assistant sees every remote visit as coming from this add-on` | Without the `http:` lines remote access still works (since 1.5.4 – before it gave *400 Bad Request*), but Home Assistant sees every remote visitor as this add-on: no real visitor IPs, and a ban after wrong passwords would lock out every remote user. The add-on notices the change by itself within about 5 minutes. |
| `Add this line to configuration.yaml … web_rtc: !include ajnetweb/web_rtc.yaml` | Without it, live cameras and the intercom only work on Wi-Fi at home, not on mobile data. |

If you already have an `http:` section, merge the keys into it. See the **Documentation** tab for the full setup.
