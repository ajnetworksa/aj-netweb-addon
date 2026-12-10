# 07 – UI rules for every AJ Netweb page

Applies to every add-on page (Dashboard Studio, Door Station, CCTV & NVR, Room & Guest Pass, Prayer & Adhan, Remote
Access) and, where it makes sense, to the dashboard cards. The goal: a client should feel it is **one product**.
AJ Panel (wall panels) follows the same wording and colour rules (INTEGRATION C9).

## 1. One kit, one look

- Every add-on page loads, in this order: its own `style.css` (only what is special to that page), then
  **`ajn-ui.css`** and **`ajn-ui.js`** (the shared kit), then `ajnetweb-look.js` (the person's dashboard colours).
- Master copies: `ajnetweb-ui/src/look/ajn-ui.css` / `ajn-ui.js`. Copy with `python3 tools/sync_ui_kit.py`;
  `tests/test_ui_kit.py` fails when a copy differs or a page does not load the kit. Never edit a copy.
- Colours come only from the page variables that `ajnetweb-look.js` fills (theme, accent, background). No hard-coded
  colours except the semantic ones: ok (green), warn (amber), danger (red). No per-page theme pickers or colour
  inputs – colours are changed in the dashboard (⋯ → Appearance) and every page follows.
- Use kit parts before writing new CSS: `ajn-page`, `ajn-header`, `ajn-tabs/ajn-tab`, `ajn-card`, `ajn-grid`, `ajn-item`,
  `ajn-btn` (`primary` / `quiet` / `danger` / `small`), `ajn-icon-btn`, `ajn-form` + `ajn-field`, `ajn-chips`,
  `ajn-badge` (`ok` / `warn` / `danger`), `ajn-notice`, `ajn-empty`, `ajn-dialog`, `ajn.toast()`, `ajn.confirm()`.

## 2. Page layout

- **Header**: page name, then one line of status (e.g. "Front door · 192.168.8.152 · Online"). At most three icon
  buttons on the right (e.g. sound, notifications, Manage). Nothing else in the header.
- **Tabs**: at most 6, short nouns of 1–2 words ("Live", "Visitors", "Passes", "Rooms", "Scanner", "Settings").
  One row; on phones they scroll sideways. Admin-only tabs are hidden for normal users.
- **Cards**: one topic each, a title (16 px) and at most one sentence of help below it. Full-width or in an
  `ajn-grid`; never cards of very different heights side by side when one row could hold them all.
- **One primary button per card** (the action people came for). Other actions are normal or quiet buttons.
- Lists of things (stations, passes, cameras) use `ajn-item` rows: name, one sub-line, status badge, actions at the end.
- Empty lists show `ajn-empty`: what is missing and the one action that fixes it.

## 3. Words

- Plain words for a villa owner, in their language: "Open the gate", "Add door station", "Hold the card in front of
  the reader". No marketing ("1-Click", "Zero manual typing", "Ultimate"), no internal names (ISAPI, SADP, MinMoe,
  relay ids, model numbers) in titles or buttons. Technical details belong in a sub-line or the Documentation tab.
- Never show invented or example data as if it were real (e.g. a fixed "DS-KV8113 Mifare active" status line).
  If a value is unknown, show nothing or "—".
- Buttons are verbs ("Save", "Open door", "Add"), titles are nouns. Sentence case, no ALL CAPS except badges.
- No emoji as icons. Use the inline SVG icon set (Material Design Icons paths, as in the dashboard) or none.
- Every visible string in **English and Arabic**; layouts work right-to-left (`margin-inline-*`, `inset-inline-*`).

## 4. Feedback

- No `alert()` / `confirm()` / `prompt()`. Use `ajn.toast(text, kind)` for results and `await ajn.confirm(...)` before
  anything destructive (delete, factory reset, unlock all).
- Errors say **what happened and what to do**, in one or two sentences ("The door station refused the login. Check
  its username and password in Settings."). Never show raw JSON, HTTP codes or stack traces to the user; log them.
- Long actions show progress on the button that started them ("Saving…") and re-enable it afterwards.
- A device that does not answer shows a `warn` badge with the reason, never "Online".

## 5. Touch, size, access

- Touch targets at least 44 px high. Works at 390 px (phone), 768–1366 px (tablet, wall panel) and 1920 px.
- Text at least 13 px; body 14 px. Contrast follows the theme tokens; do not lower opacity of text below 0.6.
- Keyboard: every control reachable with Tab, visible focus ring (the kit's outline).

## 6. Before you say it is done

- Screenshot every changed tab at 390 px and 1280 px, in English and Arabic, in a dark and a light dashboard theme.
- `npm run build` (dashboard), `python3 tools/sync_ui_kit.py`, `pytest -q tests` – CI checks the copies.
- README/DOCS of the add-on updated when a screen, a button name or a workflow changed (golden rule 12).

## Status per page

| Page | Kit loaded | Fully on the kit |
|---|---|---|
| Door Station (Intercom) | 1.11.0 | header, tabs, Passes tab, Settings station list; other tabs: restyled by the kit, markup to follow |
| CCTV & NVR, Room & Guest Pass, Prayer & Adhan, Dashboard Studio, Remote Access | next releases | – |
