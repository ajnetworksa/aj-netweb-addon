# Changelog - AJ Netweb Room & Guest Pass Studio

## 1.6.1 - Escaped names in the guest portal and the Studio; offline QR print; security headers
- **Security:** room, device and guest names, pass details, audit entries and error texts were put into the guest
  portal and the Studio as HTML. A name with markup could run script in a guest's phone or in the admin page. All of
  it is now shown as text.
- **Privacy:** *Print welcome card* sent the guest link (which is the key to the room) to an outside QR-code service.
  The card now uses the QR code drawn in the page.
- The guest portal's script moved out of the page (`guest.js`).
- Every page and answer now carries a Content-Security-Policy (scripts only from the add-on itself, no inline code,
  page only inside Home Assistant), `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

## 1.6.0 - Scenes per panel and user in the Room Access matrix
- *Panel features* has a new **Scenes** choice per user: scenes of its rooms (default), all scenes, or picked scenes
  and scripts (also from other rooms). Published as `users.<id>.features.scenes` (INTEGRATION.md C2, O19); AJ wall
  panels and the AJ Netweb dashboard (3.23.0) show the same scenes.

## 1.5.3 - Version Bumped
- Shared UI kit files (ajn-ui.css, ajn-ui.js) added to the page.

## 1.5.2 - Version Bumped
- Version bump; rebuilt UI bundle.

## 1.5.1 - Room limits stay while Home Assistant restarts
- **Fixed (security):** when Home Assistant did not answer for a moment (restart, add-on start-up), Room Access could
  publish an empty user list - every wall panel and every limited user's dashboard then showed the whole home for up
  to 5 minutes. A failed read now keeps the last known users and areas, and nothing is published until they have been
  read once; the next try comes after 30 s instead of 5 min.

## 1.5.0 - panel features per user
- **Panel features** in the User Room Matrix: per user (a wall panel's user, or a person) choose cameras (all,
  their rooms, none, or picked cameras), doorbell popup + door station, which doors they may open, intercom and
  notifications. "Default" leaves today's behaviour. Published in `sensor.ajnetweb_room_access` as
  `users.<id>.features`; AJ wall panels follow it, and a user can now get feature limits without room limits.
- Names in the matrix are shown as plain text (a user or area name with `<` or `&` could break the page).

## 1.4.1 - Guest portal on port 8297
- **Fixed: the add-on would not start next to Music Assistant** ("port 8097 is already in use"). Music Assistant
  streams on 8097, so the guest portal now uses host port **8297** (8098 is CCTV Studio's page on the host network). Sites that changed the port themselves keep theirs.
- Guest links (QR codes, WhatsApp) use the port set under *Configuration → Network*, so you can move the guest
  portal to any free port without breaking the links. A `guest_base_url` option still wins.

## 1.4.0
- The Studio follows the person's AJ Netweb dashboard appearance (theme, colour, wallpaper), like every
  AJ Netweb add-on. Its own colour picker is hidden while it does, with a note saying where to change it.
  The guest page is unchanged (guests have no Home Assistant login).

## 1.3.0
- **The room matrix now drives the AJ Netweb dashboard live.** After *Save* the add-on publishes
  `sensor.ajnetweb_room_access`; the dashboard builds each restricted user's view with only their rooms
  (devices, speakers, cameras and scenes of other rooms are left out). Before, *Sync* could only change
  hand-made dashboards, so the generated dashboard ignored the matrix.
- **Device room** column: for a wall tablet / room panel user, the room the device belongs to. Its
  dashboard opens on that room's controls; extra ticked rooms are allowed too.
- The sensor is re-published every 5 minutes and at start-up (HA forgets states on restart).

## 1.2.1
- Licence page: only asks for something when something is needed. With licensing not switched on, or when
  licensed through AJ Netweb Remote Access, it just shows the status (no licence key box or Activate button).

## 1.2.0
- **AJ Netweb licence:** this add-on now needs this Home Assistant to be licensed by AJ Netweb, normally
  through **AJ Netweb Remote Access** (no key to enter), or with an offline licence key (see `licensing/README.md`). Existing installations keep
  working for 14 days after updating; the add-on page shows the Install ID and an Activate box.
  Developer builds without a public key are not affected.

## 1.1.0
- **Fixed guest links.** Links pointed to the ingress URL, which needs a Home Assistant login, so guests
  could never open them. Guests now use a dedicated port (**8097**) that serves only the guest page and the
  token-checked guest API. The link uses the host's LAN address, or set `guest_base_url`
  (e.g. a remote-access URL).
- **Fixed freeze.** The first guest action deadlocked the add-on (a lock was taken twice); every later
  request hung until restart.
- **Security:** the guest PIN was stored but never checked. It is now required, with a 15-minute lockout
  after 5 wrong attempts.
- **Security:** guests could call any service on any device in their rooms, and `allow_guest_*` options
  were not enforced. Services are now allow-listed per domain, the domain comes from the entity itself, and
  the add-on options cap what a pass can include (locks stay off unless `allow_guest_locks` is on).
- **Security:** the admin studio only answers Home Assistant ingress; wildcard CORS removed.
- Fixed dashboard sync: views were hidden from admins and matched rooms by substring ("bed" matched
  "bedroom-2"). Admins now always keep access, matching is exact (including Dashboard Suite `room-<area>`
  pages), all storage dashboards are covered, and a backup is saved first to `/share/ajnetweb/sharing_backups`.
- Admin flag now detected correctly; Supervisor/system users hidden from the user list.

## 1.0.0
- Initial release of AJ Netweb Room & Guest Pass Studio for Home Assistant.
- Instant QR Code & Guest Link generator for temporary visitors, Airbnb, cleaners, and guests (zero app, zero account, zero YAML).
- Visual Home Assistant User Room Permission Matrix with 1-click automated Lovelace dashboard view sync.
- Real-time scoped security engine with device category filters (Lights, Climate/AC, Curtains, Switches, Locks) and auto-expiration countdowns.
- Standalone mobile-responsive PWA Guest Controller (`guest.html`) for direct room control from any phone browser.
- Printable "Welcome Guest" room smart cards with QR code.
- Live security audit log tracking all guest and user actions.
- Cyber theme engine with custom color picker and pure OLED black mode.
