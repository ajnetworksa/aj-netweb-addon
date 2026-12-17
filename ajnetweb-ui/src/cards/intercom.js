// custom:ajnetweb-intercom-card - door station on the dashboard: live video, sound, talk, answer / hang up and
// "Open door", for every Home Assistant user (phones, wall panels). Video comes from the station's Home Assistant
// camera through HA's own WebRTC (camera/webrtc/offer, any logged-in user may use it); the Intercom add-on creates
// that camera (camera.ajnetweb_<station>, listed in sensor.ajnetweb_doorbell's `cameras`, INTEGRATION.md C13).
//   entity: sensor.ajnetweb_doorbell   default
//   camera: camera.ajnetweb_door_1     optional: another station / any camera; default the first one the add-on lists
//   name: Gate                         optional title
//   doors: [1, 2]                      optional: only these doors get an Open button ([] = none); the strategy sets it
//                                      from the user's Room Access features (open_doors, C2)
//   auto_live: true                    start the video by itself when someone rings (default true)
//   talk: true                         show the Talk button (default true; needs the microphone, HTTPS or the app)
//   ratio: "16 / 9"                    picture shape (the Home page uses a wider "21 / 9")
//   max_height: 420                    optional: picture height limit in px (the whole picture stays visible)
// Open = press the add-on's input_button helper (tap twice, like every door on the dashboard). Answer / Hang up =
// the add-on's call helpers. No station address, login or stream URL ever reaches the browser.
import { AjnBase, OFFLINE, bindGestures, esc, haptic } from "../core/base.js";
import { niceName } from "../core/model.js";
import { COLORS } from "../core/styles.js";

const LIVE_TIMEOUT_MS = 15000;

export class AjnetwebIntercomCard extends AjnBase {
  static getStubConfig() {
    return { entity: "sensor.ajnetweb_doorbell" };
  }

  _sensor() {
    return this.st(this._config.entity || "sensor.ajnetweb_doorbell");
  }

  _cam() {
    const a = (this._sensor() || {}).attributes || {};
    const list = Array.isArray(a.cameras) ? a.cameras : [];
    const id = this._config.camera || (list[0] && list[0].camera) || a.camera;
    return id && this.st(id) ? id : null;
  }

  watched() {
    return [this._config.entity || "sensor.ajnetweb_doorbell", this._cam(), ...this._doors().map((d) => d.button)];
  }

  _doors() {
    const a = (this._sensor() || {}).attributes || {};
    const only = Array.isArray(this._config.doors) ? this._config.doors.map(Number) : null;
    return (Array.isArray(a.doors) ? a.doors : [])
      .filter((d) => d && d.button && this.st(d.button) && (!only || only.includes(Number(d.door))));
  }

  _ringing() {
    const s = this._sensor();
    return !!s && s.state === "ringing";
  }

  _callState() {
    const a = (this._sensor() || {}).attributes || {};
    return (a.call && a.call.state) || "idle";
  }

  _title() {
    if (this._config.name) return this._config.name;
    const a = (this._sensor() || {}).attributes || {};
    const cam = this._cam();
    const hit = (Array.isArray(a.cameras) ? a.cameras : []).find((c) => c.camera === cam);
    if (hit && hit.name) return hit.name;
    const st = this.st(cam);
    return st ? niceName(st.attributes.friendly_name || cam) : this.t("door_station");
  }

  _pictureUrl() {
    const st = this.st(this._cam());
    const pic = st && st.attributes.entity_picture;
    if (pic && pic.startsWith("data:")) return pic;
    if (pic) return `${pic}${pic.includes("?") ? "&" : "?"}t=${Math.floor(Date.now() / 5000)}`;
    const a = (this._sensor() || {}).attributes || {};
    return a.snapshot || null;
  }

  connectedCallback() {
    this._timer = setInterval(() => { if (!this._pc && !document.hidden) this._paintPicture(); }, 10000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._stopLive();
  }

  css() {
    return `
      ha-card { overflow: hidden; border-radius: var(--_radius); background: var(--_surface); border: 1px solid var(--_border); }
      .view { position: relative; aspect-ratio: 16 / 9; max-height: 62vh; width: 100%; background: #0b0d12; }
      .view img, .view video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
      .view video[hidden], .view img[hidden] { display: none; }
      .empty { position: absolute; inset: 0; display: grid; place-items: center; align-content: center; gap: 6px;
               color: rgba(255,255,255,.6); font-size: 12px; font-weight: 600; text-align: center; padding: 0 16px;
               background: radial-gradient(120% 90% at 50% 0%, #1d2532 0%, #0b0d12 70%); }
      .empty ha-icon { --mdc-icon-size: 34px; }
      .top { position: absolute; top: 10px; inset-inline: 12px; display: flex; align-items: center; gap: 8px;
             color: #fff; font-size: 14px; font-weight: 600; text-shadow: 0 1px 6px rgba(0,0,0,.5); }
      .badge { margin-inline-start: auto; font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 999px;
               background: rgba(0,0,0,.5); letter-spacing: .03em; display: inline-flex; align-items: center; gap: 6px; }
      .badge[hidden] { display: none; }
      .dot { width: 8px; height: 8px; border-radius: 50%; background: rgb(${COLORS.red}); box-shadow: 0 0 8px rgb(${COLORS.red});
             animation: blink 1.6s infinite; }
      .ring { background: rgba(${COLORS.green}, .9); }
      @keyframes blink { 50% { opacity: .35; } }
      .note { position: absolute; inset-inline: 12px; bottom: 10px; color: #fff; font-size: 12px; font-weight: 600;
              background: rgba(0,0,0,.55); border-radius: 10px; padding: 6px 10px; }
      .note[hidden] { display: none; }
      .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 12px; }
      .rb { width: 44px; height: 44px; border-radius: 50%; border: none; display: grid; place-items: center; cursor: pointer;
            color: var(--_text); background: rgba(127,127,127,.2); transition: background .2s var(--_ease); }
      .rb ha-icon { --mdc-icon-size: 22px; }
      .rb.on { background: rgba(${COLORS.blue}, .9); color: #fff; }
      .rb.green { background: rgb(${COLORS.green}); color: #fff; }
      .rb.red { background: rgb(${COLORS.red}); color: #fff; }
      .rb[hidden], .door[hidden] { display: none; }
      .rb:disabled { opacity: .4; cursor: default; }
      .spacer { flex: 1; }
      .door { display: inline-flex; align-items: center; gap: 6px; height: 44px; padding: 0 16px 0 12px; border-radius: 999px;
              border: none; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; color: #fff;
              background: rgba(${COLORS.green}, .9); }
      .door ha-icon { --mdc-icon-size: 20px; }
      .door.armed { background: rgb(${COLORS.orange}); }
      .door.done { background: rgb(${COLORS.green}); }
    `;
  }

  render() {
    const cam = this._cam();
    const doors = this._doors();
    const key = JSON.stringify([this.lang(), cam, doors.map((d) => [d.door, d.name, d.button]), this._config.talk !== false]);
    if (key !== this._key || !this.shadowRoot.querySelector("ha-card")) {
      this._key = key;
      this._build(cam, doors);
    }
    this._refresh();
  }

  _build(cam, doors) {
    this._stopLive();
    const talk = this._config.talk !== false;
    const maxH = Math.max(0, Math.min(2000, Math.round(Number(this._config.max_height) || 0)));
    const ratio = /^\d{1,2}\s*\/\s*\d{1,2}$/.test(String(this._config.ratio || "")) ? this._config.ratio : "16 / 9";
    this.html(`
      <ha-card>
        <div class="view" style="aspect-ratio: ${ratio}${maxH ? `; max-height: ${maxH}px` : ""}">
          <div class="empty"><ha-icon icon="mdi:doorbell-video"></ha-icon><span class="msg"></span></div>
          <img class="pic" alt="" hidden>
          <video class="vid" playsinline autoplay muted hidden></video>
          <div class="top"><span class="title"></span>
            <span class="badge ring" hidden><ha-icon icon="mdi:bell-ring" style="--mdc-icon-size:14px"></ha-icon><span class="rtext"></span></span>
            <span class="badge live" hidden><span class="dot"></span>${esc(this.t("live"))}</span></div>
          <div class="note" hidden></div>
        </div>
        <div class="bar">
          <button class="rb" data-a="live"><ha-icon icon="mdi:play"></ha-icon></button>
          <button class="rb" data-a="sound"><ha-icon icon="mdi:volume-off"></ha-icon></button>
          ${talk ? `<button class="rb" data-a="talk"><ha-icon icon="mdi:microphone"></ha-icon></button>` : ""}
          <button class="rb green" data-a="answer" hidden><ha-icon icon="mdi:phone"></ha-icon></button>
          <button class="rb red" data-a="hangup" hidden><ha-icon icon="mdi:phone-hangup"></ha-icon></button>
          <span class="spacer"></span>
          ${doors.map((d, i) => `<button class="door" data-i="${i}"><ha-icon icon="mdi:door-open"></ha-icon><span>${esc(this.t("open_door", undefined, { door: d.name }))}</span></button>`).join("")}
        </div>
      </ha-card>`);
    const $ = (s) => this.shadowRoot.querySelector(s);
    this._el = { pic: $("img.pic"), vid: $("video.vid"), empty: $(".empty"), msg: $(".empty .msg"), title: $(".title"),
                 ring: $(".badge.ring"), rtext: $(".rtext"), live: $(".badge.live"), note: $(".note") };
    this._el.pic.onload = () => { this._el.pic.hidden = !!this._pc; this._el.empty.hidden = true; };
    this._el.pic.onerror = () => { this._el.pic.hidden = true; this._el.empty.hidden = false; };
    this.shadowRoot.querySelectorAll(".rb").forEach((b) => bindGestures(b, { onTap: () => this._action(b.dataset.a) }));
    this.shadowRoot.querySelectorAll(".door").forEach((b) => bindGestures(b, { onTap: () => this._open(b, doors[Number(b.dataset.i)]) }));
    this._paintPicture();
  }

  _refresh() {
    if (!this._el) return;
    const ringing = this._ringing();
    const call = this._callState();
    const cam = this._cam();
    const camOff = !cam || OFFLINE.includes((this.st(cam) || {}).state);
    this._el.title.textContent = this._title();
    this._el.ring.hidden = !ringing;
    this._el.rtext.textContent = this.t("ringing");
    this._el.msg.textContent = cam ? this.t("no_picture") : this.t("no_intercom_camera");
    const btn = (a) => this.shadowRoot.querySelector(`.rb[data-a="${a}"]`);
    btn("live").disabled = camOff;
    btn("answer").hidden = !(ringing && call !== "answered");
    btn("hangup").hidden = !(call === "answered" || (ringing && !!this._pc));
    this._setLabels();
    // someone rings: start the picture by itself (wall panels, open dashboards), once per ring
    const rang = ((this._sensor() || {}).attributes || {}).rang_at;
    if (ringing && rang && rang !== this._autoFor && this._config.auto_live !== false && !camOff && !this._pc) {
      this._autoFor = rang;
      this._startLive(false);
    }
    if (!ringing && !this._pc) this._paintPicture();
  }

  _setLabels() {
    const set = (a, icon, label, on) => {
      const b = this.shadowRoot.querySelector(`.rb[data-a="${a}"]`);
      if (!b) return;
      b.querySelector("ha-icon").setAttribute("icon", icon);
      b.setAttribute("aria-label", label);
      b.title = label;
      b.classList.toggle("on", !!on);
    };
    const live = !!this._pc;
    set("live", live ? "mdi:stop" : "mdi:play", live ? this.t("stop_live") : this.t("live_view"), false);
    const muted = !this._el || this._el.vid.muted;
    set("sound", muted ? "mdi:volume-off" : "mdi:volume-high", muted ? this.t("sound_on") : this.t("sound_off"), !muted);
    set("talk", this._mic ? "mdi:microphone" : "mdi:microphone-outline", this._mic ? this.t("talk_stop") : this.t("talk"), !!this._mic);
    set("answer", "mdi:phone", this.t("answer"), false);
    set("hangup", "mdi:phone-hangup", this.t("hang_up"), false);
    if (this._el) this._el.live.hidden = !live;
  }

  _paintPicture() {
    if (!this._el || this._pc) return;
    const url = this._pictureUrl();
    if (!url) {
      this._el.pic.hidden = true;
      this._el.empty.hidden = false;
      return;
    }
    const pic = this._el.pic;
    if (pic.getAttribute("src") !== url) pic.src = url;
    else if (pic.complete && pic.naturalWidth) { pic.hidden = false; this._el.empty.hidden = true; }
  }

  _note(text) {
    if (!this._el) return;
    clearTimeout(this._noteT);
    this._el.note.textContent = text || "";
    this._el.note.hidden = !text;
    if (text) this._noteT = setTimeout(() => { this._el.note.hidden = true; }, 6000);
  }

  async _action(a) {
    haptic("light");
    if (a === "live") return this._pc ? this._stopLive() : this._startLive(false);
    if (a === "sound") {
      this._el.vid.muted = !this._el.vid.muted;
      if (!this._el.vid.muted && !this._pc) this._startLive(false);
      return this._setLabels();
    }
    if (a === "talk") return this._startLive(!this._mic);
    const btns = ((this._sensor() || {}).attributes || {}).call_buttons || {};
    if (a === "answer") {
      if (btns.answer && this.st(btns.answer)) this.call("input_button.press", [btns.answer]).catch(() => {});
      this._el.vid.muted = false;
      return this._startLive(this._config.talk !== false);
    }
    if (a === "hangup") {
      if (btns.hangup && this.st(btns.hangup)) this.call("input_button.press", [btns.hangup]).catch(() => {});
      return this._stopLive();
    }
  }

  // tap twice within 3 s: a door must never open from a stray touch
  async _open(b, door) {
    if (!door || b.classList.contains("done")) return;
    const label = b.querySelector("span");
    if (!b.classList.contains("armed")) {
      b.classList.add("armed");
      label.textContent = this.t("tap_again_open");
      clearTimeout(this._armT);
      this._armT = setTimeout(() => { b.classList.remove("armed"); label.textContent = this.t("open_door", undefined, { door: door.name }); }, 3000);
      return;
    }
    clearTimeout(this._armT);
    b.classList.remove("armed");
    haptic("heavy");
    try {
      await this.call("input_button.press", [door.button]);
      b.classList.add("done");
      b.querySelector("ha-icon").setAttribute("icon", "mdi:check");
      label.textContent = this.t("door_opening", undefined, { door: door.name });
      setTimeout(() => {
        b.classList.remove("done");
        b.querySelector("ha-icon").setAttribute("icon", "mdi:door-open");
        label.textContent = this.t("open_door", undefined, { door: door.name });
      }, 5000);
    } catch (e) {
      label.textContent = this.t("open_door", undefined, { door: door.name });
    }
  }

  // ---------------------------------------------------------------- live video (HA camera WebRTC)
  async _startLive(withMic) {
    const cam = this._cam();
    if (!cam || !this._el) return;
    const keepSound = this._pc && !this._el.vid.muted;
    this._stopLive(true);
    const run = (this._run = (this._run || 0) + 1);
    let mic = null;
    if (withMic) {
      try {
        mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      } catch (e) {
        this._note(this.t("mic_denied"));
      }
    }
    if (run !== this._run) { if (mic) mic.getTracks().forEach((t) => t.stop()); return; }
    let cfg = {};
    try {
      cfg = (await this._hass.callWS({ type: "camera/webrtc/get_client_config", entity_id: cam })) || {};
    } catch (e) { /* older HA: defaults */ }
    const pc = new RTCPeerConnection((cfg && cfg.configuration) || {});
    this._pc = pc;
    this._mic = mic;
    pc.addTransceiver("video", { direction: "recvonly" });
    if (mic) {
      const tr = pc.addTransceiver("audio", { direction: "sendrecv" });
      await tr.sender.replaceTrack(mic.getAudioTracks()[0]);
    } else {
      pc.addTransceiver("audio", { direction: "recvonly" });
    }
    if (cfg && cfg.dataChannel) pc.createDataChannel(cfg.dataChannel);
    const media = new MediaStream();
    pc.ontrack = (e) => {
      media.addTrack(e.track);
      this._el.vid.srcObject = media;
    };
    this._el.vid.onplaying = () => {
      this._el.vid.hidden = false;
      this._el.pic.hidden = true;
      this._el.empty.hidden = true;
      clearTimeout(this._liveT);
    };
    if (keepSound || mic) this._el.vid.muted = false;
    pc.onconnectionstatechange = () => {
      if (["failed", "closed"].includes(pc.connectionState) && pc === this._pc) this._fallback();
    };
    let session = null;
    const queued = [];
    const send = (c) => this._hass.callWS({ type: "camera/webrtc/candidate", entity_id: cam, session_id: session, candidate: c }).catch(() => {});
    pc.onicecandidate = (e) => {
      if (!e.candidate) return;
      const c = { candidate: e.candidate.candidate, sdpMid: e.candidate.sdpMid, sdpMLineIndex: e.candidate.sdpMLineIndex };
      if (session) send(c); else queued.push(c);
    };
    this._setLabels();
    this._liveT = setTimeout(() => { if (pc === this._pc && this._el.vid.hidden) this._fallback(); }, LIVE_TIMEOUT_MS);
    try {
      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      this._unsub = await this._hass.connection.subscribeMessage(async (msg) => {
        if (pc !== this._pc) return;
        if (msg.type === "session") {
          session = msg.session_id;
          queued.splice(0).forEach(send);
        } else if (msg.type === "answer") {
          await pc.setRemoteDescription({ type: "answer", sdp: msg.answer });
          if (mic && !this._answerTakesAudio(msg.answer)) {
            this._note(this.t("talk_unavailable"));
            mic.getTracks().forEach((t) => t.stop());
            this._mic = null;
            this._setLabels();
          }
        } else if (msg.type === "candidate" && msg.candidate) {
          try { await pc.addIceCandidate(typeof msg.candidate === "string" ? { candidate: msg.candidate, sdpMid: "0" } : msg.candidate); } catch (e) { /* late */ }
        } else if (msg.type === "error") {
          this._fallback(msg.message);
        }
      }, { type: "camera/webrtc/offer", entity_id: cam, offer: offer.sdp });
    } catch (e) {
      this._fallback(e && e.message);
    }
  }

  /** The station side accepts our audio (talk) when its answer receives audio. */
  _answerTakesAudio(sdp) {
    const audio = String(sdp || "").split(/\r?\nm=/).find((s) => s.startsWith("audio") || s.startsWith("m=audio"));
    return !!audio && !/a=(sendonly|inactive)/.test(audio) && !/^audio 0 /.test(audio);
  }

  // live video did not start (no WebRTC in this HA, station busy): keep the picture, say so once
  _fallback(reason) {
    if (!this._pc) return;
    this._stopLive();
    this._note(this.t("live_failed"));
    if (reason) console.info("ajnetweb-intercom-card: live video:", reason);
  }

  _stopLive(restarting) {
    clearTimeout(this._liveT);
    if (this._unsub) { try { this._unsub(); } catch (e) { /* gone */ } this._unsub = null; }
    if (this._pc) { try { this._pc.close(); } catch (e) { /* closed */ } this._pc = null; }
    if (this._mic) { this._mic.getTracks().forEach((t) => t.stop()); this._mic = null; }
    if (this._el) {
      try { this._el.vid.srcObject = null; } catch (e) { /* ignore */ }
      this._el.vid.hidden = true;
      if (!restarting) {
        this._el.vid.muted = true;
        this._paintPicture();
        this._setLabels();
      }
    }
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }
}
