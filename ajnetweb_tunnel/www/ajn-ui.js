// AJ Netweb UI kit – small helpers shared by every add-on page (rules: ajnetweb-ui/docs/07-ui-rules.md).
// Master copy: ajnetweb-ui/src/look/ajn-ui.js; identical copies in each add-on's www/ (tools/sync_ui_kit.py).
//   ajn.toast("Door opened", "ok")      kinds: info (default) | ok | warn | danger – replaces alert()
//   await ajn.confirm("Delete this pass?", {ok: "Delete", danger: true})   – replaces confirm()
(function () {
  "use strict";
  const ar = () => (document.documentElement.lang || navigator.language || "").toLowerCase().startsWith("ar");
  const T = (en, arText) => (ar() ? arText : en);

  function host() {
    let h = document.getElementById("ajn-toasts");
    if (!h) {
      h = document.createElement("div");
      h.id = "ajn-toasts";
      h.setAttribute("role", "status");
      h.setAttribute("aria-live", "polite");
      document.body.appendChild(h);
    }
    return h;
  }

  function toast(message, kind = "info", ms) {
    const t = document.createElement("div");
    t.className = `ajn-toast ${kind}`;
    t.textContent = String(message || "");
    host().appendChild(t);
    setTimeout(() => t.remove(), ms || (kind === "danger" || kind === "warn" ? 7000 : 3500));
    return t;
  }

  function confirmDialog(message, opts = {}) {
    return new Promise((resolve) => {
      const d = document.createElement("dialog");
      d.className = "ajn-dialog";
      const body = document.createElement("div");
      body.className = "ajn-dialog-body";
      body.textContent = String(message || "");
      const foot = document.createElement("footer");
      const no = document.createElement("button");
      no.className = "ajn-btn quiet";
      no.textContent = opts.cancel || T("Cancel", "إلغاء");
      const yes = document.createElement("button");
      yes.className = `ajn-btn ${opts.danger ? "danger solid" : "primary"}`;
      yes.textContent = opts.ok || T("OK", "موافق");
      foot.append(no, yes);
      d.append(body, foot);
      document.body.appendChild(d);
      const done = (v) => { d.close(); d.remove(); resolve(v); };
      no.onclick = () => done(false);
      yes.onclick = () => done(true);
      d.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
      d.showModal();
      yes.focus();
    });
  }

  window.ajn = Object.assign(window.ajn || {}, { toast, confirm: confirmDialog });
})();
