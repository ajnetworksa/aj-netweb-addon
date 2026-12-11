# Home Assistant Add-on: AJ Netweb Room & Guest Pass Studio

## Overview

Home Assistant lacks a granular native Role-Based Access Control (RBAC) system for restricting access to specific rooms or areas. Previously, installers and homeowners had to:
1. Search for internal 32-character User UUIDs buried deep inside Home Assistant.
2. Manually write conditional YAML code (`visible: - user: <uuid>`) for every single dashboard view and card.
3. Edit YAML files every time a new family member, guest, or cleaner needed access.

**AJ Netweb Room & Guest Pass Studio** completely solves this problem with a visual, zero-YAML access management suite.

---

## Key Features

### 1. Instant Guest Passes & QR Codes (Zero App, Zero Account)
- **1-Click Room Selection**: Choose one or multiple rooms to share (e.g. Living Room, Guest Bedroom, Balcony).
- **Time-Limited Expiration**: Set automatic expiration (3 Hours, 24 Hours, 3 Days, 1 Week, or Permanent).
- **Instant QR Code & WhatsApp Link**: Guests scan the QR code with their iPhone or Android camera—no Home Assistant app download or user account creation needed.
- **Mobile Guest Web App**: Opens a clean mobile controller showing ONLY their authorized room devices (Lights, AC temperature, Curtains, Switches).
- **Printable Welcome Cards**: 1-click printable room pass card for nightstands, refrigerators, or Airbnb rentals.

### 2. Visual User Room Permission Matrix (For Companion App Users)
- Visual grid of all registered Home Assistant users (family members, kids, maids) vs Home Assistant Areas.
- Check / uncheck room boxes on the screen with your mouse or finger.
- **Device room** (wall tablets / room panels): give the tablet its own HA user and pick the room it belongs to. It opens on that room and controls only the ticked rooms.
- **Live on the AJ Netweb dashboard**: after *Save* the add-on publishes `sensor.ajnetweb_room_access` and each restricted user's dashboard is built with only their rooms. Users with no ticks, and admins, see the whole home.
- **⚡ 1-Click Sync to HA Dashboards**: also applies the rules to hand-made dashboards (view visibility).
- Note: Home Assistant has no per-device permissions for logged-in users, so this controls what each person *sees and can tap*. Where it must be enforced by the server (rented rooms, staff quarters), use a permanent **room pass** on that tablet.

- **Panel features** (column in the matrix, 1.5.0): what each user may see and use beyond rooms –
  **Cameras** (all / their rooms / none / picked cameras), **Doorbell** (ring popup and door station page), **Open doors**
  (which door relays), **Intercom** (room-to-room calls), **Scenes** (1.6.0: scenes of their rooms / all scenes /
  picked scenes and scripts – picked ones may be in any room) and **Notifications** (all / their rooms / none).
  *Default* = unchanged. A user can have feature limits without room limits. Published as
  `sensor.ajnetweb_room_access` → `users.<id>.features`; AJ wall panels and the AJ Netweb dashboard (3.20.0+) follow
  it; the Intercom add-on checks it for wall panels. Admin users always get everything.

### 3. Scoped Security Engine & Audit Log
- Cryptographically signed bearer tokens strictly isolate commands.
- If a guest attempts to control a lock or light outside their assigned room, the request is immediately blocked with `HTTP 403 Forbidden`.
- Real-time audit log records every action taken by guests and family members.

---

## Quick Start

1. Open **Room Access** from the Home Assistant sidebar.
2. To share rooms with a guest:
   - Click **Create New Room Pass**.
   - Select the room(s) and expiration duration.
   - Click **Generate Pass & QR Code**.
   - Show the QR code to your guest or click **Send via WhatsApp**.
3. To manage family member permissions:
   - Go to the **User Room Matrix** tab.
   - Check or uncheck rooms for each user.
   - Click **Save Permissions** and **⚡ 1-Click Sync to HA Dashboards**.

## Guest portal port

Guests open the portal on host port **8297** (*Configuration → Network*; was 8097 before 1.4.1, which clashed with
Music Assistant's stream). QR codes and WhatsApp links use the port set there, so you can move it to any free port.
The option `guest_base_url` (full address) wins when set, e.g. when guests come in through your own domain.

## Licence

This add-on works only on a Home Assistant activated by AJ Netweb. Normally there is nothing to do here:
when **AJ Netweb Remote Access** is activated on this Home Assistant, it licenses every AJ Netweb add-on
automatically. Sites without Remote Access: open the add-on (or Dashboard Studio → Licence), copy the
**Install ID**, send it to AJ Netweb and paste the licence key you receive. Without either, the add-on runs
for 14 days, then shows the activation screen only.
