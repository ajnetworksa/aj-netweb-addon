// Full-screen camera viewer: opened by a tap on an AJ Netweb camera tile. Live video through Home Assistant's own
// WebRTC (every user, kiosk-safe - no add-on page, no HA dialog), falling back to HA's MJPEG proxy; arrows / swipe /
// keyboard go to the other cameras of the dashboard. Nothing is stored; it closes with ✕, Esc or the back button.
import { bindGestures, esc, haptic } from "../core/base.js";
import { translate, langOf } from "../core/i18n.js";
import { TOKENS, COLORS } from "../core/styles.js";
import { niceName } from "../core/model.js";
import { mjpegUrl, startLive } from "../core/live.js";
import { THEME_VARS } from "./sheet.js";

class AjnetwebCameraViewer extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  open(origin, hass, { cameras, index = 0, language } = {}) {
    this._hass = hass;
    this._lang = language;
    this._list = (cameras || []).filter((id) => hass.states[id]);
    this._i = Math.max(0, Math.min(index, this._list.length - 1));
    const cs = getComputedStyle(origin);
    THEME_VARS.forEach((v) => { const val = cs.getPropertyValue(v); if (val) this.style.setProperty(v, val.trim()); });
    this._build();
    this._show();
    requestAnimationFrame(() => this.classList.add("show"));
    this._onKey = (e) => {
      if (e.key === "Escape") this.close();
      else if (e.key === "ArrowRight") this._step(this.dir === "rtl" ? -1 : 1);
      else if (e.key === "ArrowLeft") this._step(this.dir === "rtl" ? 1 : -1);
    };
    window.addEventListener("keydown", this._onKey);
    // the phone's back button closes the viewer instead of leaving the dashboard
    try {
      history.pushState({ ajnCameraViewer: true }, "");
      this._onPop = () => this.close(true);
      window.addEventListener("popstate", this._onPop);
    } catch (e) { /* no history */ }
  }

  update(hass) {
    this._hass = hass;
  }

  close(fromHistory) {
    if (this._closed) return;
    this._closed = true;
    if (this._live) this._live.stop();
    window.removeEventListener("keydown", this._onKey);
    if (this._onPop) window.removeEventListener("popstate", this._onPop);
    if (!fromHistory) { try { if (history.state && history.state.ajnCameraViewer) history.back(); } catch (e) { /* ignore */ } }
    this.classList.remove("show");
    setTimeout(() => this.remove(), 240);
  }

  _t(key, vars) {
    return translate(langOf(this._hass, this._lang), key, undefined, vars);
  }

  _build() {
    const lang = langOf(this._hass, this._lang);
    this.dir = lang === "ar" ? "rtl" : "ltr";
    const many = this._list.length > 1;
    this.shadowRoot.innerHTML = `
      <style>
        ${TOKENS}
        :host { position: fixed; inset: 0; z-index: 9; display: grid; place-items: center; }
        .scrim { position: absolute; inset: 0; background: #000; opacity: 0; transition: opacity .22s var(--_ease); }
        :host(.show) .scrim { opacity: .94; }
        .wrap { position: absolute; inset: 0; display: grid; grid-template-rows: auto 1fr auto; opacity: 0;
                transition: opacity .22s var(--_ease); color: #fff; }
        :host(.show) .wrap { opacity: 1; }
        .head { display: flex; align-items: center; gap: 10px; padding: max(12px, env(safe-area-inset-top)) 16px 10px; }
        .name { font-size: 18px; font-weight: 700; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .count { font-size: 13px; opacity: .65; }
        .live { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 700; padding: 3px 9px;
                border-radius: 999px; background: rgba(255,255,255,.14); letter-spacing: .03em; }
        .live[hidden] { display: none; }
        .live i { width: 8px; height: 8px; border-radius: 50%; background: rgb(${COLORS.red}); animation: blink 1.6s infinite; }
        @keyframes blink { 50% { opacity: .35; } }
        .x { margin-inline-start: auto; }
        .rb { width: 48px; height: 48px; border-radius: 50%; border: none; display: grid; place-items: center; flex: none;
              color: #fff; background: rgba(255,255,255,.14); cursor: pointer; }
        .rb ha-icon { --mdc-icon-size: 24px; }
        .rb.on { background: rgba(${COLORS.blue}, .9); }
        .stage { position: relative; min-height: 0; touch-action: pan-y; }
        .stage video, .stage img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
        .stage video[hidden], .stage img[hidden], .msg[hidden] { display: none; }
        .msg { position: absolute; inset: 0; display: grid; place-items: center; align-content: center; gap: 8px;
               font-size: 13px; font-weight: 600; opacity: .7; text-align: center; padding: 0 20px; }
        .msg ha-icon { --mdc-icon-size: 36px; }
        .nav { position: absolute; top: 50%; transform: translateY(-50%); }
        .prev { inset-inline-start: 12px; }
        .next { inset-inline-end: 12px; }
        :host([dir=rtl]) .nav ha-icon { transform: scaleX(-1); }
        .foot { display: flex; justify-content: center; gap: 12px; padding: 10px 16px max(14px, env(safe-area-inset-bottom)); }
        .note { position: absolute; inset-inline: 16px; bottom: 12px; text-align: center; font-size: 12px; font-weight: 600; }
        .note span { background: rgba(0,0,0,.6); border-radius: 10px; padding: 6px 10px; }
        .note[hidden] { display: none; }
      </style>
      <div class="scrim"></div>
      <div class="wrap" role="dialog" aria-modal="true">
        <div class="head">
          <span class="name"></span><span class="live" hidden><i></i>${esc(this._t("live"))}</span>
          ${many ? `<span class="count"></span>` : ""}
          <button class="rb x" aria-label="${esc(this._t("close"))}" title="${esc(this._t("close"))}"><ha-icon icon="mdi:close"></ha-icon></button>
        </div>
        <div class="stage">
          <div class="msg"><ha-icon icon="mdi:cctv"></ha-icon><span></span></div>
          <img alt="" hidden>
          <video playsinline autoplay muted hidden></video>
          ${many ? `<button class="rb nav prev" aria-label="${esc(this._t("prev_camera"))}"><ha-icon icon="mdi:chevron-left"></ha-icon></button>
                    <button class="rb nav next" aria-label="${esc(this._t("next_camera"))}"><ha-icon icon="mdi:chevron-right"></ha-icon></button>` : ""}
          <div class="note" hidden><span></span></div>
        </div>
        <div class="foot">
          <button class="rb sound" aria-label="${esc(this._t("sound_on"))}"><ha-icon icon="mdi:volume-off"></ha-icon></button>
        </div>
      </div>`;
    const $ = (s) => this.shadowRoot.querySelector(s);
    this._el = { name: $(".name"), count: $(".count"), live: $(".live"), vid: $("video"), img: $("img"), msg: $(".msg"),
                 msgText: $(".msg span"), note: $(".note"), noteText: $(".note span"), sound: $(".sound") };
    bindGestures($(".x"), { onTap: () => this.close() });
    bindGestures($(".scrim"), { onTap: () => this.close() });
    bindGestures(this._el.sound, { onTap: () => this._toggleSound() });
    if (many) {
      bindGestures($(".prev"), { onTap: () => this._step(-1) });
      bindGestures($(".next"), { onTap: () => this._step(1) });
      // swipe sideways on the picture: next / previous camera
      const stage = $(".stage");
      let x0 = null;
      stage.addEventListener("pointerdown", (e) => { x0 = e.clientX; });
      stage.addEventListener("pointerup", (e) => {
        if (x0 === null) return;
        const dx = e.clientX - x0;
        x0 = null;
        if (Math.abs(dx) > 60) this._step((dx < 0 ? 1 : -1) * (this.dir === "rtl" ? -1 : 1));
      });
    }
    this._el.img.onload = () => { this._el.img.hidden = !this._el.vid.hidden; if (this._el.vid.hidden) this._el.msg.hidden = true; };
    this._el.img.onerror = () => { this._el.img.hidden = true; this._el.msg.hidden = false; };
  }

  _step(d) {
    if (this._list.length < 2) return;
    haptic("light");
    this._i = (this._i + d + this._list.length) % this._list.length;
    this._show();
  }

  _toggleSound() {
    const v = this._el.vid;
    v.muted = !v.muted;
    this._el.sound.classList.toggle("on", !v.muted);
    this._el.sound.querySelector("ha-icon").setAttribute("icon", v.muted ? "mdi:volume-off" : "mdi:volume-high");
    this._el.sound.setAttribute("aria-label", this._t(v.muted ? "sound_on" : "sound_off"));
  }

  _note(text) {
    clearTimeout(this._noteT);
    this._el.noteText.textContent = text || "";
    this._el.note.hidden = !text;
    if (text) this._noteT = setTimeout(() => { this._el.note.hidden = true; }, 5000);
  }

  async _show() {
    if (this._live) { this._live.stop(); this._live = null; }
    const id = this._list[this._i];
    const st = this._hass.states[id];
    const run = (this._run = (this._run || 0) + 1);
    this._el.name.textContent = st ? niceName(st.attributes.friendly_name || id) : id;
    if (this._el.count) this._el.count.textContent = `${this._i + 1} / ${this._list.length}`;
    this._el.live.hidden = true;
    this._el.vid.hidden = true;
    this._el.img.hidden = true;
    this._el.msg.hidden = false;
    this._el.msgText.textContent = this._t("connecting");
    this._note("");
    // the picture first (instant), then live video on top when it starts
    const pic = st && st.attributes.entity_picture;
    if (pic) this._el.img.src = pic.startsWith("data:") ? pic : `${pic}${pic.includes("?") ? "&" : "?"}t=${Date.now()}`;
    const session = await startLive(this._hass, id, this._el.vid, {
      onPlaying: () => {
        if (run !== this._run) return;
        this._el.vid.hidden = false;
        this._el.img.hidden = true;
        this._el.msg.hidden = true;
        this._el.live.hidden = false;
      },
      onFail: () => {
        if (run !== this._run || this._closed) return;
        // HA's MJPEG proxy: works for every camera, a few pictures a second
        const mj = mjpegUrl(this._hass.states[id]);
        if (mj) {
          this._el.img.src = mj;
          this._el.live.hidden = false;
        } else {
          this._el.msgText.textContent = this._t("no_picture");
        }
      },
    });
    if (run !== this._run || this._closed) session.stop(); else this._live = session;
  }
}

if (!customElements.get("ajnetweb-camera-viewer")) customElements.define("ajnetweb-camera-viewer", AjnetwebCameraViewer);

/** Opens the viewer over the page; returns it (call .update(hass) while it is open). */
export function openCameraViewer(origin, hass, opts) {
  const old = document.querySelector("ajnetweb-camera-viewer");
  if (old) old.close(true);
  const el = document.createElement("ajnetweb-camera-viewer");
  document.body.appendChild(el);
  el.open(origin, hass, opts);
  return el;
}
