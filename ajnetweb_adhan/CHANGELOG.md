# Changelog - AJ Netweb Prayer & Adhan

## 1.4.7 - Stop works with Music Assistant speakers
- **Fix:** on Music Assistant speakers the adhan played but could not be stopped. Music Assistant's
  `play_announcement` answers only when the announcement is over; the add-on gave up after 20 s, the playback thread
  died with a `ReadTimeout`, and Stop no longer reached the speaker. The announcement now runs in its own thread (with a
  timeout longer than the file) and **Stop** sends `media_stop` to every speaker at once.
- A timeout or lost connection to Home Assistant is now handled like any other Home Assistant error (logged once,
  playback goes on) instead of a crash with a long traceback.

## 1.4.6 - Security headers
- Every page and answer now carries a Content-Security-Policy (scripts only from the add-on itself, no inline code,
  page only inside Home Assistant), `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.

## 1.4.5 - Version Bumped
- Shared UI kit files (ajn-ui.css, ajn-ui.js) added to the page.

## 1.4.4 - Version Bumped
- Version bump; rebuilt UI bundle.

## 1.4.3 - the adhan is not played twice when the dua is the same file
- When "Dua after adhan" is set to the same recording as the adhan, the add-on now skips it and writes a warning in
  the log, instead of playing the adhan a second time. Choose a real dua or "— none —" in the Studio.

## 1.4.2 - the adhan no longer starts over on wall panels
- **Fix: the adhan still repeated on some DLNA speakers** (e.g. the wall panels' own Judian player). 1.4.1 stopped a
  speaker only when Home Assistant showed it still playing the adhan – but these players send Home Assistant no
  updates, so it kept showing "idle" (or an old track) while the adhan looped. Now every plain speaker is stopped
  when the adhan is over (with up to 4 s extra for one that started late), unless Home Assistant has *fresh* news that
  someone started something else on it.
- For 3 minutes afterwards the speakers are watched: one that starts the adhan again by itself is stopped again.
  The dua and the Quran after Fajr are not affected.

## 1.4.1 - adhan no longer repeats on looping speakers
- **Fix: the adhan started again when it finished** on speakers that are neither Music Assistant nor "announce"
  speakers (DLNA renderers such as the wall panels' own players, many TVs): those were sent the file and then left
  alone, so a player in repeat/loop mode played it over and over. Now repeat is switched off before the adhan, the
  player is stopped once the file is over (up to 15 s extra for slow players; a player that already started
  something else is not touched; DLNA players that report the file URL decoded or rewritten are still recognised),
  and the old repeat setting is put back.
- **Fix: "AJ Netweb Adhan play now" no longer presses itself when Home Assistant restarts** (the restored button
  state was taken as a press). Only real presses play the adhan; the same for *stop*.

## 1.4.0 - iqamah, Jumu'ah, per-prayer speakers, Quran after Fajr
- **Iqamah:** minutes after each adhan (Prayers tab). A phone reminder a few minutes before (5 by default) and an
  optional short iqamah audio on that prayer's speakers. Iqamah times are in `sensor.ajnetweb_next_prayer`
  (attribute `iqamah`).
- **Speakers per prayer:** a prayer can use its own speakers (e.g. only the majlis for Fajr); "Default" keeps the
  Speakers tab.
- **Friday:** Dhuhr is called Jumu'ah on Fridays; choose whether the adhan plays at home, a separate Jumu'ah
  audio, a phone reminder before Jumu'ah, and a Surat Al-Kahf reminder on Friday morning.
- **Quran after Fajr:** a recitation file or a Quran radio stream starts on the speakers after the Fajr adhan
  (and dua) as normal playback; *Play now* to try it.
- New tab *Iqamah · Friday · Quran*. Uploads up to 60 MB (recitations).

## 1.3.0 - AC pre-cooling before prayers
- **New tab "AC pre-cooling":** start chosen ACs a set time before a prayer, e.g. cool the majlis to 22° 30 minutes
  before Maghrib. Each rule picks its prayers, minutes before, ACs, mode and a summer temperature; a winter
  temperature is optional (without one the rule rests in winter). Summer months are set once (April–October by
  default). Options: only when someone is home, only in Ramadan (cool the majlis before iftar).
- The family's choices win: an AC that is already set cooler, or running as fan or dry, is left alone.
- New helper `input_boolean.aj_netweb_precool` switches all pre-cooling on or off (dashboard, voice, automations).
  Event `ajnetweb_precool_started` after each run; runs show in History. *Run now* tries a rule straight away.

## 1.2.0
- The page follows the person's AJ Netweb dashboard appearance (theme, colour, wallpaper), like every
  AJ Netweb add-on. Opened outside Home Assistant it keeps its own look.

## 1.1.1
- Licence page: only asks for something when something is needed. With licensing not switched on, or when
  licensed through AJ Netweb Remote Access, it just shows the status (no licence key box or Activate button).

## 1.1.0
- **AJ Netweb licence:** this add-on now needs this Home Assistant to be licensed by AJ Netweb, normally
  through **AJ Netweb Remote Access** (no key to enter), or with an offline licence key (see `licensing/README.md`). Existing installations keep
  working for 14 days after updating; the add-on page shows the Install ID and an Activate box.
  Developer builds without a public key are not affected.

## 1.0.0
- First release: adhan at prayer times from the native Islamic Prayer Times integration, one-click
  setup with Umm Al-Qura or 20+ methods, Music Assistant / announce / standard speakers, TV pause and
  resume, Fajr adhan and dua files, per-prayer offset and volume, phone reminders, Ramadan suhoor
  reminder, Hijri date, dashboard helpers and `sensor.ajnetweb_next_prayer`.
