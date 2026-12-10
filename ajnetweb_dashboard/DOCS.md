# AJ Netweb Dashboard Suite

## Requirements

- Home Assistant **2024.11 or newer** (Sections view, heading card, `grid_options`, `perform-action`).
- Lovelace resources in **storage mode** (the default). If you manage resources in YAML, add
  `/local/ajnetweb/ajnetweb-card-suite.js?v=<version>` as a `module` yourself.
- Themes folder loaded in `configuration.yaml`:

  ```yaml
  frontend:
    themes: !include_dir_merge_named themes
  ```

The **Overview** tab checks all of this and tells you what to fix.

## Installer workflow

1. **Prepare Home Assistant** – create *Floors* and *Areas* (Settings → Areas, labels & zones) and
   assign every device to an area. This is what the generator reads; good area data = good dashboard.
2. **Design** – title, URL (must contain a hyphen, e.g. `villa-home`), language, theme and views.
3. **Rooms & Devices** – untick rooms or devices the client should not see; ★ pins a device to Home.
4. **Support Info** – your company contact, shown on the *Installer* view (visible to admins only).
5. **Deploy** – then press **Open dashboard**. On wall tablets use `/<url>/tablet`.

Deploy creates (or updates) a **separate** dashboard at `/<url>` – it does not replace *Overview*. Turn on
**Default dashboard for everyone** (Design tab) to make it the first page on every phone and tablet; users who chose
their own default in their profile keep theirs.

Settings are stored in the add-on (`/data/project.json`), so after adding devices just press
**Deploy** again. The add-on options (`dashboard_url`, `dashboard_title`, `default_theme`) are only
used as defaults for the very first project.

## What gets generated

| View | Path | Purpose |
|------|------|---------|
| Home | `home` | Header (clock, weather, alarm, live status chips), access & gates, favourites, quick actions, scenes, rooms by floor, climate, cameras |
| Wall Panel | `tablet` | Same as Home with large clock and live cameras – for wall-mounted tablets |
| Lights / Climate / Security / Cameras / Media | | Whole-house views, grouped by room. Skipped when there are no matching devices |
| Installer | `installer` | Admin-only: support details, offline devices, low batteries, available updates |
| Room pages | `room-<area>` | One sub-page per room, opened from the room cards |

Gate relays, door strikes and locks always ask for confirmation before acting.

Cards that appear by themselves when the home has the matching devices or add-ons: prayer times (Prayer & Adhan),
doorbell popup and last visitors (Intercom), Music Assistant players in each person's colours, water (tanks, pumps,
leaks), alarm, electricity with bill estimate and AC share, persons, appliances (washer, dishwasher …), and the
notifications bell in the header. Full list: `ajnetweb-ui/docs/03-cards-reference.md`.

## Per person: rooms and features (Room & Guest Pass)

The dashboard is built for each signed-in person. When **Room & Guest Pass** has limits for that person
(`sensor.ajnetweb_room_access`), the dashboard shows only their rooms and, since 3.20.0, follows their **Panel
features**: cameras (none / picked / all / their rooms), doorbell popup, which doors they may open, notifications.
Admin users always see everything. AJ wall panels apply the same rules, so a panel and a phone show the same home.

## House modes

Studio → **House modes**: Home, Away, Night and Guests, each with its own actions (lights, AC, shades,
music, alarm, a scene). **Apply to Home Assistant** creates `input_select.ajnetweb_house_mode`, one script per
mode (`script.ajnetweb_mode_away`, named *Away mode*) and the automation `automation.ajnetweb_house_modes`,
which runs a mode's actions whenever the mode changes. The scripts get the Alexa Matter Bridge's label, so
"Alexa, turn on Away mode" works once Alexa has found the new devices. These items are managed by the Studio:
change them there, not in Home Assistant's editors. Apply again after adding devices.

## Live dashboard (strategy)

Since 3.0 the deployed dashboard only contains `strategy: {type: custom:ajnetweb, ...options}`.
Home Assistant runs the bundled AJ Netweb UI kit, which builds every view from the current areas,
floors and devices each time the dashboard opens. Add a device to an area and it appears - no
redeploy. Use HA's **Take control** if a client needs a hand-edited copy.

The UI kit also works without this add-on in any project: see `ajnetweb-ui/README.md`. The full installer playbook (process, customisation, cards, themes, wall panels, development) is in `ajnetweb-ui/docs/`.

## Stability rules (why it won't break on HA updates)

- Only documented WebSocket APIs are used (`lovelace/dashboards/*`, `lovelace/config/*`,
  `lovelace/resources/*`). Nothing is written into `.storage` directly.
- Native cards are preferred. HA migrates their config automatically between releases.
- The bundled cards (`custom:ajnetweb-header-card`, `-area-card`, `-actions-card`) are plain Web
  Components: no Lit, no imports from HA internals, only `hass.states`, `hass.callService` and the
  standard `hass-more-info` / `location-changed` events.
- Themes use native theme variables only (no card-mod).
- The card suite is loaded with a versioned URL (`?v=<version>`), so browsers and the Companion
  app pick up new versions after an add-on update without clearing caches.

## Backups

Before each deploy (and each restore) the current layout is saved to
`/share/ajnetweb/dashboard_backups/` (last 30 kept). Restore from **Deploy & Backups**.

## Troubleshooting deploy

| Deploy shows | What to do |
|---|---|
| ✕ *Dashboard visible in Home Assistant – HA does not list /&lt;url&gt; yet* | Restart Home Assistant once, then deploy again. |
| ✓ deployed but no entry in the sidebar | Check **Show in sidebar** (Design tab) and that *Admins only* is off for normal users. Long-press the sidebar title to see if the entry was hidden in your profile. Each deploy switches the sidebar flag off and on again, which brings back an entry some HA releases lose. |
| Old cards after deploy | The card file now carries a version from its content, so a normal refresh loads it. In the Companion app: Settings → Companion app → Debugging → Reset frontend cache. |
| ✕ *Default dashboard for everyone* | Set it by hand: Settings → Dashboards → ⋮ next to the dashboard → *Set as default*. |

## Editing by hand

You don't need to. Change the layout in Studio → **Layout** (drag and drop, live preview), and add
client-specific cards in **My cards** (Studio → Layout), which you edit with Home Assistant's own visual
editor and which are merged into Home and the Wall Panel. Edits made directly to the generated dashboard
are overwritten by the next deploy (a backup is taken first).

AI assistants changing a client dashboard must follow `docs/ai-guide.md` in the repository.

## Licence

The Dashboard Suite and the AJ Netweb dashboard work only on a Home Assistant activated by AJ Netweb.
With **AJ Netweb Remote Access** activated, everything is licensed automatically (Dashboard Studio → Licence
shows *Licensed by AJ Netweb Remote Access*). Without Remote Access: open **Dashboard Studio → Licence**,
copy the **Install ID**, send it to AJ Netweb and paste the licence key you receive. Without a key everything runs for 14 days,
then the add-on shows the activation screen and the dashboard cards show "AJ Netweb - not activated".
