#!/usr/bin/env python3
"""
Adhan playback on Home Assistant speakers, using the most native method each one supports:

1. Music Assistant players -> music_assistant.play_announcement
   (MA pauses whatever is playing, plays the adhan at the announce volume, then resumes).
2. Players with the "announce" feature (Sonos, Cast, ...) -> media_player.play_media(announce=true)
   (the integration ducks/resumes the current music itself).
3. Anything else -> repeat off, set volume, play_media, wait for the length of the file, stop the player
   (so a player in repeat/loop mode does not start the adhan again), restore repeat and volume, and watch it for
   a few minutes: if it starts our file again, it is stopped again. Cheap DLNA renderers (e.g. the wall panels'
   own player) often send Home Assistant no state updates, so the stop does not wait for HA to say "playing".

TVs/players listed in "pause during adhan" are paused first and resumed afterwards.
"""

import logging
import os
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, List

import ha

try:
    import mutagen
except ImportError:  # pragma: no cover
    mutagen = None

log = logging.getLogger("adhan.player")

FEATURE_VOLUME_SET = 4
FEATURE_PLAY_MEDIA = 512
FEATURE_STOP = 4096
FEATURE_REPEAT_SET = 262144
FEATURE_ANNOUNCE = 1048576
FINISH_GRACE = 15.0   # extra seconds a plain player may need to finish the file before it is stopped
NO_STATE_GRACE = 4.0  # a player HA does not show playing (no state updates) gets this long before it is stopped
WATCH_AFTER = 180.0   # after the stop, plain players are watched this long for the file starting over
_lock = threading.Lock()
_stop = threading.Event()
_gen = 0              # playback generation: a new play() ends the watch of the previous one
_current: Dict[str, str] = {}   # entity -> method of what is playing now (Stop acts on these at once)


def duration_of(path: str, default: float = 180.0) -> float:
    try:
        if mutagen is not None:
            f = mutagen.File(path)
            if f is not None and f.info and f.info.length:
                return float(f.info.length)
    except Exception as e:
        log.debug("duration of %s: %s", path, e)
    return default


def speakers(all_states: dict) -> List[dict]:
    """Media players that can play a URL, with their capabilities (for the UI)."""
    out = []
    for eid, st in all_states.items():
        if not eid.startswith("media_player."):
            continue
        a = st.get("attributes") or {}
        sf = a.get("supported_features") or 0
        out.append({
            "entity_id": eid, "name": a.get("friendly_name") or eid, "state": st.get("state"),
            "music_assistant": "mass_player_type" in a,
            "announce": bool(sf & FEATURE_ANNOUNCE), "can_play": bool(sf & FEATURE_PLAY_MEDIA),
            "device_class": a.get("device_class"),
        })
    return sorted(out, key=lambda s: s["name"].lower())


def stop():
    """Stop now: the speakers get media_stop right away (not only when the playback loop wakes up)."""
    _stop.set()
    for eid, method in list(_current.items()):
        if method in ("announce", "play_media", "music_assistant"):
            threading.Thread(target=_stop_one, args=(eid,), daemon=True).start()


def _stop_one(eid: str) -> None:
    try:
        ha.call_service("media_player", "media_stop", {"entity_id": eid})
    except ha.HAError as e:
        log.warning("stop %s: %s", eid, e)


def _announce_ma(eid: str, url: str, volume: float, length: float) -> None:
    """Music Assistant's play_announcement answers only when the announcement is over (minutes for an adhan), so
    it runs in its own thread with a timeout longer than the file."""
    try:
        ha.call_service("music_assistant", "play_announcement", {
            "entity_id": eid, "url": url, "use_pre_announce": False,
            "announce_volume": int(round(volume * 100))}, timeout=int(length) + 90)
    except ha.HAError as e:
        if not _stop.is_set():
            log.warning("Music Assistant announcement on %s: %s", eid, e)


def play(url: str, path: str, targets: List[str], volume: float, pause: List[str],
         resume_after: float = 2.0) -> Dict[str, str]:
    """Play one audio file on all targets in parallel. Returns per-entity method/result."""
    global _gen
    with _lock:
        _stop.clear()
        _gen += 1
        all_states = ha.states()
        length = duration_of(path)
        results: Dict[str, str] = {}

        paused = []
        for eid in pause:
            st = all_states.get(eid)
            if st and st.get("state") == "playing" and eid not in targets:
                try:
                    ha.call_service("media_player", "media_pause", {"entity_id": eid})
                    paused.append(eid)
                except ha.HAError as e:
                    log.warning("pause %s: %s", eid, e)

        restore_volume = {}
        restore_repeat = {}
        for eid in targets:
            st = all_states.get(eid)
            if not st or st.get("state") in ("unavailable", "unknown"):
                results[eid] = "offline"
                continue
            a = st.get("attributes") or {}
            sf = a.get("supported_features") or 0
            try:
                if "mass_player_type" in a:
                    threading.Thread(target=_announce_ma, args=(eid, url, volume, length), daemon=True,
                                     name=f"adhan-ma-{eid}").start()
                    results[eid] = "music_assistant"
                    _current[eid] = "music_assistant"
                    continue
                if sf & FEATURE_VOLUME_SET and a.get("volume_level") is not None:
                    restore_volume[eid] = a["volume_level"]
                if sf & FEATURE_VOLUME_SET:
                    ha.call_service("media_player", "volume_set", {"entity_id": eid, "volume_level": volume})
                data = {"entity_id": eid, "media_content_id": url, "media_content_type": "music"}
                if sf & FEATURE_ANNOUNCE:
                    data["announce"] = True
                elif sf & FEATURE_REPEAT_SET and a.get("repeat") not in (None, "off"):
                    # a player left in repeat mode would play the adhan again and again
                    was = a["repeat"]
                    try:
                        ha.call_service("media_player", "repeat_set", {"entity_id": eid, "repeat": "off"})
                        restore_repeat[eid] = was
                    except ha.HAError as e:
                        log.warning("repeat off %s: %s", eid, e)
                ha.call_service("media_player", "play_media", data)
                results[eid] = "announce" if sf & FEATURE_ANNOUNCE else "play_media"
                _current[eid] = results[eid]
            except ha.HAError as e:
                results[eid] = f"error: {e}"
                log.error("adhan on %s failed: %s", eid, e)

        # wait for the adhan to finish (or a stop request: stop() has already sent media_stop), then restore
        started = time.time()
        _stop.wait(length + 1.5)
        _current.clear()
        if not _stop.is_set():
            # announce / Music Assistant end and resume by themselves; a plain player is stopped here once the
            # file is over, otherwise repeat/loop mode (many DLNA renderers default to it) starts it again
            finish_plain([e for e, m in results.items() if m == "play_media"], url, length, started)
        for eid, rep in restore_repeat.items():
            try:
                ha.call_service("media_player", "repeat_set", {"entity_id": eid, "repeat": rep})
            except ha.HAError as e:
                log.warning("restore repeat %s: %s", eid, e)
        for eid, vol in restore_volume.items():
            try:
                ha.call_service("media_player", "volume_set", {"entity_id": eid, "volume_level": vol})
            except ha.HAError as e:
                log.warning("restore volume %s: %s", eid, e)
        if paused:
            time.sleep(resume_after)
            for eid in paused:
                try:
                    ha.call_service("media_player", "media_play", {"entity_id": eid})
                except ha.HAError as e:
                    log.warning("resume %s: %s", eid, e)
        log.info("Played %s (%.0fs) on %s; paused %s", os.path.basename(path), length, results, paused)
        return results


def _same_file(cid, url: str) -> bool:
    # DLNA renderers often report the URL decoded, re-encoded or with a query string -> compare file names
    def name(u):
        return os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(str(u)).path)).lower()
    return cid == url or name(cid) == name(url)


def _still_ours(st: dict, url: str) -> bool:
    """The player is still busy with our file (not something the family started meanwhile)."""
    if not st or st.get("state") not in ("playing", "paused", "buffering", "on"):
        return False
    cid = (st.get("attributes") or {}).get("media_content_id")
    return not cid or _same_file(cid, url)


def _fresh(st: dict, since: float) -> bool:
    """HA updated this player after `since` (a renderer without state updates keeps showing old media)."""
    try:
        upd = datetime.fromisoformat(str((st or {}).get("last_updated") or "").replace("Z", "+00:00"))
        return upd.timestamp() >= since
    except ValueError:
        return True                        # no timestamp (tests, old HA): trust what is shown


def _other_media(st: dict, url: str, since: float = 0.0) -> bool:
    """Home Assistant clearly shows something else on the player (the family started other media).
    Only trusted when HA heard from the player after the adhan started - otherwise it may still show e.g. the
    silent track AJ Panel gives the Judian player for the song display."""
    cid = ((st or {}).get("attributes") or {}).get("media_content_id")
    return bool(cid) and not _same_file(cid, url) and _fresh(st, since)


def _halt(eid: str, st: dict, why: str) -> None:
    try:
        if (((st or {}).get("attributes") or {}).get("supported_features") or 0) & FEATURE_STOP:
            ha.call_service("media_player", "media_stop", {"entity_id": eid})
        else:
            ha.call_service("media_player", "media_pause", {"entity_id": eid})
        log.info("stopped %s %s", eid, why)
    except ha.HAError as e:
        log.warning("stop %s %s: %s", eid, why, e)


def _near_end(st: dict, length: float) -> bool:
    a = st.get("attributes") or {}
    pos, upd = a.get("media_position"), a.get("media_position_updated_at")
    if not isinstance(pos, (int, float)):
        return True                        # no position reported: the file's length has passed, stop now
    if st.get("state") == "playing" and upd:
        try:
            pos += (datetime.now(timezone.utc) - datetime.fromisoformat(str(upd).replace("Z", "+00:00"))).total_seconds()
        except ValueError:
            pass
    dur = a.get("media_duration") if isinstance(a.get("media_duration"), (int, float)) else length
    # a position far below the end right after the file's length means it started over (loop) -> stop
    return pos >= dur - 1.0 or pos < min(10.0, dur / 2)


def finish_plain(eids: List[str], url: str, length: float, started: float = 0.0) -> None:
    """Stop plain players once our file is over, then watch them for the file starting over (loop/repeat).

    A player is left alone only when Home Assistant clearly shows other media on it. One that HA still calls
    idle is stopped too: many DLNA renderers send no state updates, so HA does not see them looping.
    """
    pending = list(eids)
    deadline = time.time() + FINISH_GRACE
    blind_deadline = time.time() + min(NO_STATE_GRACE, FINISH_GRACE)   # HA shows nothing: may have started late
    while pending:
        all_states = ha.states()
        now = time.time()
        for eid in list(pending):
            st = all_states.get(eid)
            if _other_media(st, url, started):
                pending.remove(eid)        # someone is playing something else now
            elif (_near_end(st, length) or now >= deadline) if _still_ours(st, url) else now >= blind_deadline:
                _halt(eid, st, "after the adhan (repeat/loop safety)")
                pending.remove(eid)
        if pending and _stop.wait(1.0):
            return
    if eids and not _stop.is_set():
        threading.Thread(target=_watch, args=(list(eids), url, _gen), daemon=True, name="adhan-watch").start()


def _watch(eids: List[str], url: str, gen: int, period: float = 2.0) -> None:
    """For WATCH_AFTER seconds: a player that starts our file again (loop) is stopped again."""
    end = time.time() + WATCH_AFTER
    while time.time() < end and gen == _gen and not _stop.is_set():
        if _stop.wait(period) or gen != _gen:
            return
        try:
            all_states = ha.states()
        except Exception as e:  # noqa: BLE001 - the watch must never crash
            log.debug("adhan watch: %s", e)
            continue
        for eid in eids:
            st = all_states.get(eid) or {}
            cid = (st.get("attributes") or {}).get("media_content_id")
            if st.get("state") in ("playing", "buffering") and cid and _same_file(cid, url):
                _halt(eid, st, "- the adhan started again by itself")


def play_media(url: str, targets: List[str], volume: float) -> Dict[str, str]:
    """Start normal playback (not an announcement) and return; used for long recitations and streams."""
    all_states = ha.states()
    results: Dict[str, str] = {}
    for eid in targets:
        st = all_states.get(eid)
        if not st or st.get("state") in ("unavailable", "unknown"):
            results[eid] = "offline"
            continue
        sf = (st.get("attributes") or {}).get("supported_features") or 0
        try:
            if sf & FEATURE_VOLUME_SET:
                ha.call_service("media_player", "volume_set", {"entity_id": eid, "volume_level": volume})
            ha.call_service("media_player", "play_media",
                            {"entity_id": eid, "media_content_id": url, "media_content_type": "music"})
            results[eid] = "playing"
        except ha.HAError as e:
            results[eid] = f"error: {e}"
            log.error("play on %s failed: %s", eid, e)
    return results
