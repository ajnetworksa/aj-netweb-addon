# AJ Netweb — Home Assistant apps

Add this repository in Home Assistant (Settings → Add-ons → Add-on store → ⋮ → Repositories):
`https://github.com/ajnetworksa/aj-netweb-addon`

| Add-on | What it does |
|---|---|
| [Dashboard Suite](ajnetweb_dashboard/) | Installer studio for the premium, self-building dashboard (uses the UI kit below) |
| [Intercom & Door Station](ajnetweb_intercom/) | Hikvision/Dahua door stations: calls, unlock, notifications, live talk |
| [CCTV & NVR Studio](ajnetweb_cctv/) | Hikvision/Dahua NVRs and cameras: live wall, PTZ, playback |
| [Room & Guest Pass Studio](ajnetweb_sharing/) | Per-user room access, guest QR passes |
| [Remote Access](ajnetweb_tunnel/) | Secure remote access and installer support |
| [Prayer & Adhan](ajnetweb_adhan/) | Prayer times (Umm Al-Qura and others), adhan on chosen speakers, pauses TVs/music, reminders, Hijri date |
| [Alexa Matter Bridge](alexa_matter_bridge/) | Chosen Home Assistant devices for Alexa over Matter, locally (moved into this repository) |

**Proprietary.** These add-ons are AJ Netweb software ([LICENSE](LICENSE)). They run only on Home
Assistant installations activated with an AJ Netweb licence key. See [licensing/README.md](licensing/README.md).

Security: threat model, what is logged, backups and uninstalling – [SECURITY.md](SECURITY.md).

## AJ Netweb UI kit

The cards and the dashboard generator are in [`ajnetweb-ui/`](ajnetweb-ui/) and can be used in any
Home Assistant project. **Team playbook:** start with
[ajnetweb-ui/docs/01-project-playbook.md](ajnetweb-ui/docs/01-project-playbook.md).

Music uses **Music Assistant** (official HA add-on, installed from the default store) together with our
music card. No custom music server is needed.

## Product plan and records

- [docs/product-plan.md](docs/product-plan.md): packages, roadmap and the improvement backlog
- [docs/project-record.md](docs/project-record.md): every release, what changed and why, decisions, open items
- [AGENTS.md](AGENTS.md) and [docs/ai-guide.md](docs/ai-guide.md): rules for AI assistants changing the code
  or a client's dashboard
- [docs/recommended-services.md](docs/recommended-services.md): which official HA add-ons and integrations
  to install alongside ours (music, Zigbee, Matter, voice, NVR)
- [ajnetweb-ui/docs/04-themes-branding.md](ajnetweb-ui/docs/04-themes-branding.md): themes, colours,
  per-person appearance
