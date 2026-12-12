/**
 * AJ Netweb Room & Guest Pass Studio - Frontend Controller
 * Zero-YAML Room Sharing, Instant Guest QR Codes, and Automated Dashboard Sync.
 */

(function () {
  "use strict";

  // Everything that comes from Home Assistant, a guest or the audit log is text, never markup.
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  /**
   * Safe fetch helper that guarantees graceful JSON parsing and never crashes on plain-text/HTML errors.
   */
  async function safeFetchJson(url, options = {}) {
    try {
      const res = await fetch(url, options);
      const text = await res.text();
      let data = null;
      try {
        data = text ? JSON.parse(text) : {};
      } catch (parseErr) {
        return {
          ok: false,
          status: res.status,
          error: `HTTP ${res.status}: ${text.slice(0, 150) || "Invalid server response"}`,
          data: null,
        };
      }
      if (!res.ok) {
        return {
          ok: false,
          status: res.status,
          error: (data && (data.error || data.message)) || `Server returned HTTP ${res.status}`,
          data,
        };
      }
      return { ok: true, status: res.status, data };
    } catch (netErr) {
      return {
        ok: false,
        status: 0,
        error: `Network error: ${netErr.message}`,
        data: null,
      };
    }
  }

  const state = {
    activeTab: "passes",
    areas: [],
    users: [],
    passes: [],
    matrix: [],
    activePassForView: null,
    // Theming
    theme: localStorage.getItem("ajn_sharing_theme") || "cyan",
    customColor: localStorage.getItem("ajn_sharing_custom_color") || "#00e5ff",
    oledMode: localStorage.getItem("ajn_sharing_oled") === "true",
  };

  const el = {
    navBtns: document.querySelectorAll(".nav-btn"),
    viewPanels: document.querySelectorAll(".view-panel"),
    quickThemeSelect: document.getElementById("quickThemeSelect"),
    headerColorPicker: document.getElementById("headerColorPicker"),
    colorPickerWrapper: document.getElementById("colorPickerWrapper"),
    // Stats
    statActivePasses: document.getElementById("statActivePasses"),
    statTotalRooms: document.getElementById("statTotalRooms"),
    statGuestActions: document.getElementById("statGuestActions"),
    // Passes Tab
    btnOpenCreatePass: document.getElementById("btnOpenCreatePass"),
    passesList: document.getElementById("passesList"),
    // Create Pass Modal
    modalCreatePass: document.getElementById("modalCreatePass"),
    btnCloseCreatePass: document.getElementById("btnCloseCreatePass"),
    btnCancelCreatePass: document.getElementById("btnCancelCreatePass"),
    formCreatePass: document.getElementById("formCreatePass"),
    passName: document.getElementById("passName"),
    passGuestName: document.getElementById("passGuestName"),
    createPassRoomsGrid: document.getElementById("createPassRoomsGrid"),
    btnSelectAllRooms: document.getElementById("btnSelectAllRooms"),
    durationPresets: document.querySelectorAll(".preset-btn"),
    passDurationHours: document.getElementById("passDurationHours"),
    chkPassLights: document.getElementById("chkPassLights"),
    chkPassClimate: document.getElementById("chkPassClimate"),
    chkPassCovers: document.getElementById("chkPassCovers"),
    chkPassSwitches: document.getElementById("chkPassSwitches"),
    chkPassLocks: document.getElementById("chkPassLocks"),
    // View Pass Modal
    modalViewPass: document.getElementById("modalViewPass"),
    btnCloseViewPass: document.getElementById("btnCloseViewPass"),
    viewPassTitle: document.getElementById("viewPassTitle"),
    qrCodeContainer: document.getElementById("qrCodeContainer"),
    viewPassMeta: document.getElementById("viewPassMeta"),
    passShareUrl: document.getElementById("passShareUrl"),
    btnCopyPassUrl: document.getElementById("btnCopyPassUrl"),
    btnWhatsAppShare: document.getElementById("btnWhatsAppShare"),
    btnPrintCard: document.getElementById("btnPrintCard"),
    btnTestPortal: document.getElementById("btnTestPortal"),
    // Matrix Tab
    matrixTable: document.getElementById("matrixTable"),
    matrixHeaderRow: document.getElementById("matrixHeaderRow"),
    matrixBody: document.getElementById("matrixBody"),
    btnSaveMatrix: document.getElementById("btnSaveMatrix"),
    btnSyncDashboards: document.getElementById("btnSyncDashboards"),
    matrixFeedback: document.getElementById("matrixFeedback"),
    // Audit Tab
    auditTableBody: document.getElementById("auditTableBody"),
    // Settings Tab
    settingsCustomColor: document.getElementById("settingsCustomColor"),
    settingsOledToggle: document.getElementById("settingsOledToggle"),
  };

  // ------------------------------------------------------------------ Initialization
  async function init() {
    applyTheme(state.theme, state.customColor, state.oledMode);
    setupNavigation();
    setupModals();
    setupPresets();

    await loadMetadata();
    await loadPasses();
  }

  // ------------------------------------------------------------------ Theme Engine
  function applyTheme(themeName, customHex, isOled) {
    state.theme = themeName;
    state.customColor = customHex || state.customColor;
    state.oledMode = isOled;

    localStorage.setItem("ajn_sharing_theme", themeName);
    localStorage.setItem("ajn_sharing_custom_color", state.customColor);
    localStorage.setItem("ajn_sharing_oled", isOled ? "true" : "false");

    document.documentElement.setAttribute("data-theme", themeName);
    document.documentElement.setAttribute("data-oled", isOled ? "true" : "false");

    if (themeName === "custom" && customHex) {
      document.documentElement.style.setProperty("--accent", customHex);
      document.documentElement.style.setProperty("--accent-hover", customHex);
      document.documentElement.style.setProperty("--accent-glow", hexToRgba(customHex, 0.4));
      document.documentElement.style.setProperty("--accent-subtle", hexToRgba(customHex, 0.12));
    } else {
      document.documentElement.style.removeProperty("--accent");
      document.documentElement.style.removeProperty("--accent-hover");
      document.documentElement.style.removeProperty("--accent-glow");
      document.documentElement.style.removeProperty("--accent-subtle");
    }

    if (el.quickThemeSelect) el.quickThemeSelect.value = themeName;
    if (el.colorPickerWrapper) {
      el.colorPickerWrapper.style.display = themeName === "custom" ? "inline-block" : "none";
    }
    if (el.headerColorPicker) el.headerColorPicker.value = state.customColor;
    if (el.settingsCustomColor) el.settingsCustomColor.value = state.customColor;
    if (el.settingsOledToggle) el.settingsOledToggle.value = isOled ? "true" : "false";
  }

  function hexToRgba(hex, alpha) {
    const c = hex.replace("#", "");
    const r = parseInt(c.substring(0, 2), 16) || 0;
    const g = parseInt(c.substring(2, 4), 16) || 0;
    const b = parseInt(c.substring(4, 6), 16) || 0;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  // ------------------------------------------------------------------ Navigation
  function setupNavigation() {
    el.navBtns.forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    el.quickThemeSelect.addEventListener("change", (e) => {
      applyTheme(e.target.value, state.customColor, state.oledMode);
    });

    el.headerColorPicker.addEventListener("input", (e) => {
      applyTheme("custom", e.target.value, state.oledMode);
    });

    if (el.settingsCustomColor) {
      el.settingsCustomColor.addEventListener("input", (e) => {
        applyTheme("custom", e.target.value, state.oledMode);
      });
    }

    if (el.settingsOledToggle) {
      el.settingsOledToggle.addEventListener("change", (e) => {
        applyTheme(state.theme, state.customColor, e.target.value === "true");
      });
    }
  }

  function switchTab(tab) {
    state.activeTab = tab;
    el.navBtns.forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    el.viewPanels.forEach((p) => {
      p.classList.toggle("active", p.id === `view${capitalize(tab)}`);
    });

    if (tab === "passes") {
      loadPasses();
    } else if (tab === "matrix") {
      loadMatrix();
    } else if (tab === "audit") {
      loadAudit();
    }
  }

  function capitalize(s) {
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  // ------------------------------------------------------------------ Metadata
  async function loadMetadata() {
    try {
      const res = await safeFetchJson("api/metadata");
      const data = res.data || {};
      state.areas = data.areas || [];
      state.users = data.users || [];

      if (el.statTotalRooms) el.statTotalRooms.textContent = state.areas.length;
      renderCreatePassRooms();
    } catch (e) {
      console.error("Failed to load HA metadata:", e);
    }
  }

  function renderCreatePassRooms() {
    if (!state.areas.length) {
      el.createPassRoomsGrid.innerHTML = `<div class="empty-hint">No Home Assistant areas found. Create areas in Settings &gt; Areas first.</div>`;
      return;
    }
    el.createPassRoomsGrid.innerHTML = state.areas
      .map(
        (a) => `
      <label class="room-selection-item">
        <input type="checkbox" name="passArea" value="${esc(a.id)}">
        <span>${esc(a.name)} <small style="color:var(--text-muted);">(${esc(a.entity_count)} devices)</small></span>
      </label>
    `
      )
      .join("");
  }

  // ------------------------------------------------------------------ Guest Passes
  async function loadPasses() {
    try {
      const res = await safeFetchJson("api/passes");
      const list = Array.isArray(res.data) ? res.data : [];
      state.passes = list;

      const activeCount = state.passes.filter((p) => !p.revoked && !p.expired).length;
      const totalActions = state.passes.reduce((acc, p) => acc + (p.use_count || 0), 0);
      if (el.statActivePasses) el.statActivePasses.textContent = activeCount;
      if (el.statGuestActions) el.statGuestActions.textContent = totalActions;

      renderPassesGrid();
    } catch (e) {
      console.error("Failed to load passes:", e);
    }
  }

  function renderPassesGrid() {
    if (!state.passes.length) {
      el.passesList.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <p>No room passes created yet. Click "+ Create New Room Pass" to generate an instant guest QR code.</p>
        </div>`;
      return;
    }

    const areaMap = {};
    state.areas.forEach((a) => {
      areaMap[a.id] = a.name;
    });

    el.passesList.innerHTML = state.passes
      .map((p) => {
        const isExpired = p.revoked || p.expired;
        const roomChips = (p.areas || [])
          .map((aId) => `<span class="room-chip">📍 ${esc(areaMap[aId] || aId)}</span>`)
          .join("");

        let countdownStr = "Permanent";
        let countdownClass = "permanent";
        if (p.expires_at) {
          const exp = new Date(p.expires_at);
          const diffMs = exp - new Date();
          if (diffMs <= 0 || p.expired) {
            countdownStr = "Expired";
            countdownClass = "danger";
          } else {
            const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
            const diffMins = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
            countdownStr = `⏳ ${diffHours}h ${diffMins}m remaining`;
            countdownClass = "warning";
          }
        }
        if (p.revoked) {
          countdownStr = "Revoked";
          countdownClass = "danger";
        }

        return `
        <div class="pass-card ${isExpired ? "expired" : ""}">
          <div>
            <div class="pass-card-header">
              <div>
                <div class="pass-title">${esc(p.name)}</div>
                ${p.guest_name ? `<div class="pass-guest">Guest: ${esc(p.guest_name)}</div>` : ""}
              </div>
              <span class="badge ${p.revoked ? "danger" : p.expired ? "danger" : "success"}">
                ${p.revoked ? "Revoked" : p.expired ? "Expired" : "Active"}
              </span>
            </div>

            <div class="pass-rooms-chips">${roomChips}</div>
          </div>

          <div>
            <div class="pass-footer-meta">
              <span class="pass-countdown ${countdownClass}">${countdownStr}</span>
              <span>Used: ${esc(p.use_count || 0)} times</span>
            </div>

            <div class="pass-card-actions">
              <button class="primary-btn btn-sm btn-view-pass" data-id="${esc(p.id)}">📱 QR &amp; Link</button>
              ${
                !isExpired
                  ? `<button class="secondary-btn btn-sm btn-revoke-pass" data-id="${esc(p.id)}" style="color:var(--danger); border-color:rgba(239,68,68,0.3);">Revoke</button>`
                  : ""
              }
              <button class="secondary-btn btn-sm btn-delete-pass" data-id="${esc(p.id)}">Delete</button>
            </div>
          </div>
        </div>
      `;
      })
      .join("");

    // Bind pass action buttons
    el.passesList.querySelectorAll(".btn-view-pass").forEach((btn) => {
      btn.addEventListener("click", () => {
        const passObj = state.passes.find((p) => p.id === btn.dataset.id);
        if (passObj) openViewPassModal(passObj);
      });
    });

    el.passesList.querySelectorAll(".btn-revoke-pass").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Revoke this pass immediately? The guest will lose room access.")) return;
        await safeFetchJson("api/passes/revoke", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: btn.dataset.id }),
        });
        loadPasses();
      });
    });

    el.passesList.querySelectorAll(".btn-delete-pass").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Permanently delete this pass?")) return;
        await safeFetchJson("api/passes/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: btn.dataset.id }),
        });
        loadPasses();
      });
    });
  }

  // ------------------------------------------------------------------ Modals & Pass Creation
  function setupModals() {
    el.btnOpenCreatePass.addEventListener("click", () => {
      renderCreatePassRooms();
      el.modalCreatePass.style.display = "flex";
    });

    el.btnCloseCreatePass.addEventListener("click", () => (el.modalCreatePass.style.display = "none"));
    el.btnCancelCreatePass.addEventListener("click", () => (el.modalCreatePass.style.display = "none"));
    el.btnCloseViewPass.addEventListener("click", () => (el.modalViewPass.style.display = "none"));

    el.btnSelectAllRooms.addEventListener("click", () => {
      const cbs = el.createPassRoomsGrid.querySelectorAll("input[type='checkbox']");
      const anyUnchecked = Array.from(cbs).some((cb) => !cb.checked);
      cbs.forEach((cb) => (cb.checked = anyUnchecked));
      el.btnSelectAllRooms.textContent = anyUnchecked ? "Clear All" : "Select All";
    });

    // Form submission
    el.formCreatePass.addEventListener("submit", async (e) => {
      e.preventDefault();
      const selectedRooms = Array.from(
        el.createPassRoomsGrid.querySelectorAll("input[name='passArea']:checked")
      ).map((cb) => cb.value);

      if (!selectedRooms.length) {
        alert("Please select at least one room to share.");
        return;
      }

      const allowedDomains = [];
      if (el.chkPassLights.checked) allowedDomains.push("light");
      if (el.chkPassClimate.checked) allowedDomains.push("climate");
      if (el.chkPassCovers.checked) allowedDomains.push("cover");
      if (el.chkPassSwitches.checked) allowedDomains.push("switch");
      if (el.chkPassLocks.checked) allowedDomains.push("lock");

      const payload = {
        name: el.passName.value.trim(),
        guest_name: el.passGuestName.value.trim(),
        areas: selectedRooms,
        duration_hours: parseInt(el.passDurationHours.value, 10),
        allowed_domains: allowedDomains,
      };

      try {
        const res = await safeFetchJson("api/passes/create", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = res.data || {};
        if (res.ok && data.ok) {
          el.modalCreatePass.style.display = "none";
          el.formCreatePass.reset();
          await loadPasses();
          openViewPassModal(data.pass);
        } else {
          alert(res.error || data.error || "Failed to create pass.");
        }
      } catch (err) {
        alert("Error: " + err.message);
      }
    });

    // Copy link
    el.btnCopyPassUrl.addEventListener("click", () => {
      el.passShareUrl.select();
      navigator.clipboard.writeText(el.passShareUrl.value);
      el.btnCopyPassUrl.textContent = "Copied!";
      setTimeout(() => {
        el.btnCopyPassUrl.textContent = "Copy Link";
      }, 2000);
    });

    // WhatsApp Share
    el.btnWhatsAppShare.addEventListener("click", () => {
      if (!state.activePassForView) return;
      const pass = state.activePassForView;
      const url = el.passShareUrl.value;
      const text = `Hi ${pass.guest_name || "there"}! Here is your smart room access pass for ${pass.name}: ${url}`;
      window.open(`https://api.whatsapp.com/send?text=${encodeURIComponent(text)}`, "_blank");
    });

    // Test in new tab
    el.btnTestPortal.addEventListener("click", () => {
      if (el.passShareUrl.value) {
        window.open(el.passShareUrl.value, "_blank");
      }
    });

    // Print welcome card
    el.btnPrintCard.addEventListener("click", () => {
      printGuestWelcomeCard(state.activePassForView);
    });
  }

  function setupPresets() {
    el.durationPresets.forEach((btn) => {
      btn.addEventListener("click", () => {
        el.durationPresets.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        el.passDurationHours.value = btn.dataset.hours;
      });
    });
  }

  function openViewPassModal(pass) {
    state.activePassForView = pass;
    el.viewPassTitle.textContent = pass.name;

    // Build standalone guest URL
    let basePath = window.location.pathname;
    if (basePath.endsWith("/index.html")) basePath = basePath.replace("/index.html", "");
    basePath = basePath.replace(/\/$/, "");
    // The server builds the link on the guest port (guests have no HA login, so ingress links can't work)
    const guestUrl = pass.guest_url || `${window.location.origin}${basePath}/guest.html?token=${encodeURIComponent(pass.token)}`;
    el.passShareUrl.value = guestUrl;

    // Render QR Code
    new QRCodeSVG(el.qrCodeContainer, {
      text: guestUrl,
      width: 220,
      height: 220,
    });

    const areaMap = {};
    state.areas.forEach((a) => (areaMap[a.id] = a.name));
    const roomNames = (pass.areas || []).map((id) => areaMap[id] || id).join(", ");

    el.viewPassMeta.innerHTML = `
      <div><strong>Authorized Rooms:</strong> ${esc(roomNames)}</div>
      <div style="margin-top:4px;"><strong>Expiration:</strong> ${
        pass.expires_at ? new Date(pass.expires_at).toLocaleString("en-GB") : "Permanent"
      }</div>
    `;

    el.modalViewPass.style.display = "flex";
  }

  function printGuestWelcomeCard(pass) {
    const areaMap = {};
    state.areas.forEach((a) => (areaMap[a.id] = a.name));
    const roomNames = (pass.areas || []).map((id) => areaMap[id] || id).join(", ");
    // the QR code is the one already drawn in this page (offline): the guest link holds the pass token and must
    // never be sent to an outside QR service
    const qrSvg = el.qrCodeContainer.querySelector("svg") ? el.qrCodeContainer.querySelector("svg").outerHTML : "";

    const printWin = window.open("", "_blank");
    printWin.document.write(`
      <!DOCTYPE html>
      <html>
      <head>
        <title>Welcome Guest - Smart Room Pass</title>
        <style>
          body { font-family: -apple-system, sans-serif; text-align: center; padding: 40px; }
          .card { max-width: 440px; margin: 0 auto; border: 2px dashed #000; border-radius: 16px; padding: 30px; }
          h1 { margin-bottom: 6px; font-size: 1.5rem; }
          p { color: #555; font-size: 0.95rem; margin-bottom: 20px; }
          .qr { margin: 20px 0; }
          .meta { font-size: 0.85rem; color: #333; margin-top: 14px; line-height: 1.5; }
        </style>
      </head>
      <body>
        <div class="card">
          <h1>Welcome to Your Smart Room</h1>
          <p>Scan this QR code with your phone camera to control your room lights, AC, and curtains. No app required!</p>
          <div class="qr">${qrSvg}</div>
          <div class="meta">
            <strong>Room(s):</strong> ${esc(roomNames)}<br>
            <strong>Pass:</strong> ${esc(pass.name)} (${esc(pass.guest_name || "Guest")})
          </div>
        </div>
        <script>window.onload = function() { window.print(); }<\/script>
      </body>
      </html>
    `);
    printWin.document.close();
  }

  // ------------------------------------------------------------------ Per-panel features (INTEGRATION.md C2 / O12)
  // A key left on "Default" is not saved: panels then use today's behaviour (cameras of their rooms, doorbell popup
  // on, doors behind the owner PIN, notifications of their rooms + whole-home alarms).
  const escHtml = esc;
  const featIsCustom = (f) => !!f && Object.keys(f).length > 0;

  function featSelect(key, value, options) {
    return `<select class="feat-input" data-k="${key}">${options
      .map(([v, label]) => `<option value="${v}" ${String(value) === v ? "selected" : ""}>${escHtml(label)}</option>`)
      .join("")}</select>`;
  }

  function featControls(u) {
    const f = u.features || {};
    const cams = state.matrixCameras || [];
    const doors = state.matrixDoors || [];
    const camMode = Array.isArray(f.cameras) ? "pick" : f.cameras || "";
    const scenes = state.matrixScenes || [];
    const sceneMode = Array.isArray(f.scenes) ? "pick" : f.scenes || "";
    const doorMode = Array.isArray(f.open_doors) ? (f.open_doors.length ? "pick" : "none") : "";
    const bool = (v) => (v === true ? "true" : v === false ? "false" : "");
    return `
      <div class="feat-grid" data-feat-user="${escHtml(u.user_id)}">
        <label>Cameras ${featSelect("cameras", camMode, [["", "Default (cameras of its rooms)"], ["all", "All cameras"], ["rooms", "Cameras of its rooms"], ["none", "No cameras"], ["pick", "Choose cameras…"]])}</label>
        <div class="feat-pick" data-pick="cameras" ${camMode === "pick" ? "" : "hidden"}>${cams.length ? cams
          .map((c) => `<label class="feat-chip"><input type="checkbox" value="${escHtml(c.id)}" ${Array.isArray(f.cameras) && f.cameras.includes(c.id) ? "checked" : ""}> ${escHtml(c.name)}</label>`)
          .join("") : "<small>No camera entities in Home Assistant yet (CCTV Studio option ha_camera_entities).</small>"}</div>
        <label>Doorbell popup + door station ${featSelect("door_station", bool(f.door_station), [["", "Default (on)"], ["true", "On"], ["false", "Off"]])}</label>
        <label>Doors it may open ${featSelect("open_doors", doorMode, [["", "Default (behind the owner PIN)"], ["none", "None"], ["pick", "Choose doors…"]])}</label>
        <div class="feat-pick" data-pick="open_doors" ${doorMode === "pick" ? "" : "hidden"}>${doors
          .map((d) => `<label class="feat-chip"><input type="checkbox" value="${d.door}" ${Array.isArray(f.open_doors) && f.open_doors.includes(d.door) ? "checked" : ""}> ${escHtml(d.name || "Door " + d.door)}</label>`)
          .join("")}</div>
        <label>Intercom (talk, room calls) ${featSelect("intercom", bool(f.intercom), [["", "Default"], ["true", "On"], ["false", "Off"]])}</label>
        <label>Scenes ${featSelect("scenes", sceneMode, [["", "Default (scenes of its rooms)"], ["all", "All scenes"], ["rooms", "Scenes of its rooms"], ["pick", "Choose scenes…"]])}</label>
        <div class="feat-pick" data-pick="scenes" ${sceneMode === "pick" ? "" : "hidden"}>${scenes.length ? scenes
          .map((c) => `<label class="feat-chip"><input type="checkbox" value="${escHtml(c.id)}" ${Array.isArray(f.scenes) && f.scenes.includes(c.id) ? "checked" : ""}> ${escHtml(c.name)}</label>`)
          .join("") : "<small>No scenes or scripts in Home Assistant yet.</small>"}</div>
        <label>Notifications ${featSelect("notifications", f.notifications || "", [["", "Default (its rooms + alarms)"], ["all", "All"], ["rooms", "Its rooms"], ["none", "None"]])}</label>
      </div>`;
  }

  function readFeatures(box) {
    const out = {};
    const val = (k) => box.querySelector(`select[data-k="${k}"]`).value;
    const picked = (k) => Array.from(box.querySelectorAll(`[data-pick="${k}"] input:checked`)).map((i) => i.value);
    const cams = val("cameras");
    if (cams === "pick") out.cameras = picked("cameras");
    else if (cams) out.cameras = cams;
    const sc = val("scenes");
    if (sc === "pick") out.scenes = picked("scenes");
    else if (sc) out.scenes = sc;
    const doors = val("open_doors");
    if (doors === "none") out.open_doors = [];
    else if (doors === "pick") out.open_doors = picked("open_doors").map(Number);
    for (const k of ["door_station", "intercom"]) if (val(k)) out[k] = val(k) === "true";
    if (val("notifications")) out.notifications = val("notifications");
    return out;
  }

  // ------------------------------------------------------------------ Visual User Room Matrix
  async function loadMatrix() {
    try {
      const res = await safeFetchJson("api/matrix");
      const data = res.data || {};
      state.matrix = data.users || [];
      state.matrixCameras = data.cameras || [];
      state.matrixScenes = data.scenes || [];
      state.matrixDoors = data.doors || [];
      const areas = data.areas || state.areas;

      // Render Table Header
      let headerHtml = `<th class="user-col">User / Person</th><th title="For a wall tablet or room panel: the room this device belongs to. It opens on that room and controls only the ticked rooms.">Device room</th>`;
      areas.forEach((a) => {
        headerHtml += `<th>${escHtml(a.name)}</th>`;
      });
      headerHtml += `<th title="What a wall panel (or person) may use beyond its rooms: cameras, door station, which doors it may open, intercom, scenes, notifications.">Panel features</th>`;
      el.matrixHeaderRow.innerHTML = headerHtml;

      // Render Table Rows
      if (!state.matrix.length) {
        el.matrixBody.innerHTML = `<tr><td colspan="${areas.length + 3}" class="loading-td">No Home Assistant users found.</td></tr>`;
        return;
      }

      el.matrixBody.innerHTML = state.matrix
        .map((u) => {
          let row = `
          <tr data-user-id="${esc(u.user_id)}">
            <td class="user-col">
              <div>${escHtml(u.name)} ${u.is_admin ? '<span class="badge" style="background:#1e293b; color:#94a3b8; font-size:0.68rem;">Admin</span>' : ""}</div>
              <small style="color:var(--text-muted);">@${escHtml(u.username || "user")}</small>
            </td>
            <td>${u.is_admin ? '<small style="color:var(--text-muted);">Whole home</small>' : `<select class="home-select" data-user="${esc(u.user_id)}">
              <option value="">— not a room device —</option>
              ${areas.map((a) => `<option value="${escHtml(a.id)}" ${u.home_area === a.id ? "selected" : ""}>${escHtml(a.name)}</option>`).join("")}
            </select>`}</td>
        `;

          areas.forEach((a) => {
            const isChecked = u.is_admin || (u.allowed_areas || []).includes(a.id);
            row += `
            <td style="text-align:center;">
              <input type="checkbox" class="cell-checkbox" data-user="${esc(u.user_id)}" data-area="${esc(a.id)}" ${isChecked ? "checked" : ""}>
            </td>
          `;
          });

          row += u.is_admin
            ? `<td style="text-align:center;"><small style="color:var(--text-muted);">Everything</small></td></tr>`
            : `<td style="text-align:center;"><button type="button" class="secondary-btn feat-btn" data-user="${escHtml(u.user_id)}">${featIsCustom(u.features) ? "Custom" : "Defaults"} ▾</button></td></tr>
          <tr class="feat-row" data-feat-row="${escHtml(u.user_id)}" hidden><td colspan="${areas.length + 3}">${featControls(u)}</td></tr>`;
          return row;
        })
        .join("");
      el.matrixBody.querySelectorAll("button.feat-btn").forEach((btn) => btn.addEventListener("click", () => {
        const r = el.matrixBody.querySelector(`tr[data-feat-row="${CSS.escape(btn.dataset.user)}"]`);
        if (r) r.hidden = !r.hidden;
      }));
      el.matrixBody.querySelectorAll(".feat-grid").forEach((box) => box.addEventListener("change", (ev) => {
        const k = ev.target.dataset && ev.target.dataset.k;
        if (k === "cameras" || k === "open_doors" || k === "scenes") {
          const pick = box.querySelector(`[data-pick="${k}"]`);
          if (pick) pick.hidden = ev.target.value !== "pick";
        }
        const btn = el.matrixBody.querySelector(`button.feat-btn[data-user="${CSS.escape(box.dataset.featUser)}"]`);
        if (btn) btn.textContent = `${featIsCustom(readFeatures(box)) ? "Custom" : "Defaults"} ▾`;
      }));
      el.matrixBody.querySelectorAll("select.home-select").forEach((sel) => sel.addEventListener("change", () => {
        const cb = el.matrixBody.querySelector(`input.cell-checkbox[data-user="${CSS.escape(sel.dataset.user)}"][data-area="${CSS.escape(sel.value)}"]`);
        if (cb) cb.checked = true;
      }));
    } catch (e) {
      console.error("Failed to load user matrix:", e);
    }
  }

  // Save Matrix
  if (el.btnSaveMatrix) {
    el.btnSaveMatrix.addEventListener("click", async () => {
      const matrixMap = {};
      const homes = {};
      el.matrixBody.querySelectorAll("tr[data-user-id]").forEach((row) => {
        const uId = row.dataset.userId;
        const checkedAreas = Array.from(row.querySelectorAll("input.cell-checkbox:checked")).map(
          (cb) => cb.dataset.area
        );
        matrixMap[uId] = checkedAreas;
        const sel = row.querySelector("select.home-select");
        if (sel) homes[uId] = sel.value;
      });
      const features = {};
      el.matrixBody.querySelectorAll(".feat-grid").forEach((box) => {
        features[box.dataset.featUser] = readFeatures(box);
      });

      el.matrixFeedback.innerHTML = '<span style="color:var(--accent);">Saving matrix permissions...</span>';
      try {
        const res = await safeFetchJson("api/matrix/save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ matrix: matrixMap, homes, features }),
        });
        const d = res.data || {};
        if (res.ok && d.ok) {
          el.matrixFeedback.innerHTML = '<span style="color:var(--success);">✓ Permissions saved successfully!</span>';
          setTimeout(() => {
            el.matrixFeedback.innerHTML = "";
          }, 3000);
        } else {
          el.matrixFeedback.innerHTML = `<span style="color:var(--danger);">${esc(res.error || d.error || "Failed")}</span>`;
        }
      } catch (err) {
        el.matrixFeedback.innerHTML = `<span style="color:var(--danger);">${esc(err.message)}</span>`;
      }
    });
  }

  // 1-Click Sync to Lovelace Dashboards
  if (el.btnSyncDashboards) {
    el.btnSyncDashboards.addEventListener("click", async () => {
      // First save current matrix
      el.btnSaveMatrix.click();

      el.matrixFeedback.innerHTML =
        '<span style="color:var(--accent);">⚡ Synchronizing Lovelace view visibility rules...</span>';
      try {
        const res = await safeFetchJson("api/matrix/sync_dashboards", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        const d = res.data || {};
        if (res.ok && d.ok) {
          el.matrixFeedback.innerHTML = `<span style="color:var(--success);">✓ ${esc(d.message)}</span>`;
        } else {
          el.matrixFeedback.innerHTML = `<span style="color:var(--danger);">${esc(res.error || d.error || "Sync failed")}</span>`;
        }
      } catch (err) {
        el.matrixFeedback.innerHTML = `<span style="color:var(--danger);">${esc(err.message)}</span>`;
      }
    });
  }

  // ------------------------------------------------------------------ Audit Log
  async function loadAudit() {
    try {
      const res = await safeFetchJson("api/audit");
      const list = Array.isArray(res.data) ? res.data : [];
      if (!list.length) {
        el.auditTableBody.innerHTML = `<tr><td colspan="6" class="empty-hint">No audit events recorded yet.</td></tr>`;
        return;
      }

      el.auditTableBody.innerHTML = list
        .map((item) => {
          const d = new Date(item.timestamp);
          const timeStr = `${d.toLocaleDateString("en-GB")} ${d.toLocaleTimeString("en-GB")}`;
          return `
          <tr>
            <td style="color:var(--text-muted); font-size:0.78rem;">${timeStr}</td>
            <td><strong>${esc(item.actor || "Guest")}</strong></td>
            <td><code>${esc(item.action || "control")}</code></td>
            <td style="font-family:var(--font-mono); font-size:0.8rem;">${esc(item.entity_id || "—")}</td>
            <td><span class="room-chip">📍 ${esc(item.area || "—")}</span></td>
            <td style="color:var(--text-secondary);">${esc(item.details || "")}</td>
          </tr>
        `;
        })
        .join("");
    } catch (e) {
      console.error("Failed to load audit logs:", e);
    }
  }

  window.addEventListener("DOMContentLoaded", init);
})();
