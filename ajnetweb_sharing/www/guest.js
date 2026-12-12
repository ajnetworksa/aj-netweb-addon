    (function () {
      const urlParams = new URLSearchParams(window.location.search);
      const token = urlParams.get("token") || "";
      let pin = sessionStorage.getItem("ajn_pin_" + token) || "";

      let currentPass = null;
      let rooms = [];
      let activeRoomId = null;

      const el = {
        appContainer: document.getElementById("appContainer"),
        portalTitle: document.getElementById("portalTitle"),
        portalSubtitle: document.getElementById("portalSubtitle"),
        statusBadge: document.getElementById("statusBadge"),
        roomTabs: document.getElementById("roomTabs"),
        roomContent: document.getElementById("roomContent"),
        toast: document.getElementById("toast"),
      };

      function showToast(msg) {
        el.toast.textContent = msg;
        el.toast.style.display = "block";
        setTimeout(() => { el.toast.style.display = "none"; }, 2000);
      }

      async function loadPortal() {
        if (!token) {
          showError("Missing Access Token", "Please scan the QR code again or contact your host for a valid room pass link.");
          return;
        }

        try {
          const res = await fetch(`api/guest/portal?token=${encodeURIComponent(token)}&pin=${encodeURIComponent(pin)}`);
          const data = await res.json();

          if (data.pin_required) {
            const entered = window.prompt(data.error || "Enter the PIN from your host");
            if (entered) {
              pin = entered.trim();
              try { sessionStorage.setItem("ajn_pin_" + token, pin); } catch (e) {}
              return loadPortal();
            }
          }
          if (!res.ok || !data.ok) {
            showError("Pass Inactive", data.error || "This guest pass has expired or is invalid.");
            return;
          }

          currentPass = data;
          rooms = data.rooms || [];
          el.portalTitle.textContent = data.guest_name ? `Welcome, ${data.guest_name}` : (data.pass_name || "Smart Room Controller");
          el.portalSubtitle.textContent = `Authorized Room Access · ${rooms.length} room(s)`;

          if (data.expires_at) {
            const exp = new Date(data.expires_at);
            el.statusBadge.textContent = `Expires ${exp.toLocaleDateString("en-GB")} ${exp.toLocaleTimeString("en-GB", {hour:"2-digit", minute:"2-digit"})}`;
          } else {
            el.statusBadge.textContent = "Permanent Access";
          }

          if (!rooms.length) {
            el.roomContent.innerHTML = `<div class="card"><p style="text-align:center; color:var(--text-muted);">No devices found in assigned rooms.</p></div>`;
            return;
          }

          renderRoomTabs();
          selectRoom(rooms[0].area_id);
        } catch (err) {
          showError("Connection Error", "Could not reach Home Assistant controller. Make sure you are connected to the home Wi-Fi.");
        }
      }

      // every value from Home Assistant (names, states) is text, never markup
      const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

      function showError(title, msg) {
        el.appContainer.innerHTML = `
          <div class="error-box">
            <h2>⚠️ ${esc(title)}</h2>
            <p>${esc(msg)}</p>
          </div>
        `;
      }

      function renderRoomTabs() {
        if (rooms.length <= 1) {
          el.roomTabs.style.display = "none";
          return;
        }
        el.roomTabs.innerHTML = rooms.map(r => `
          <button class="room-tab" data-id="${esc(r.area_id)}">${esc(r.name)}</button>
        `).join("");

        el.roomTabs.querySelectorAll(".room-tab").forEach(tab => {
          tab.addEventListener("click", () => selectRoom(tab.dataset.id));
        });
      }

      function selectRoom(areaId) {
        activeRoomId = areaId;
        el.roomTabs.querySelectorAll(".room-tab").forEach(t => {
          t.classList.toggle("active", t.dataset.id === areaId);
        });

        const room = rooms.find(r => r.area_id === areaId);
        if (!room) return;
        renderRoomContent(room);
      }

      function renderRoomContent(room) {
        const ents = room.entities || [];
        const climates = ents.filter(e => e.domain === "climate");
        const lights = ents.filter(e => e.domain === "light");
        const covers = ents.filter(e => e.domain === "cover");
        const switches = ents.filter(e => e.domain === "switch");

        let html = "";

        // Climate Section
        if (climates.length) {
          html += `<div class="section-title">❄️ Air Conditioning &amp; Climate</div>`;
          climates.forEach(c => {
            const temp = c.attributes.current_temperature || c.attributes.temperature || 24;
            const target = c.attributes.temperature || 24;
            const mode = c.state;
            html += `
              <div class="card climate-box" data-id="${esc(c.entity_id)}">
                <div class="climate-target-label">${esc(c.name)} · Target Temp</div>
                <div class="climate-temp"><span class="val-target">${esc(target)}</span>°C</div>
                <div class="climate-target-label">Current: ${esc(temp)}°C · Mode: ${esc(mode)}</div>
                <div class="temp-adjust-row">
                  <button class="btn-circle btn-temp-down" data-id="${esc(c.entity_id)}" data-target="${esc(target)}">-</button>
                  <button class="btn-circle btn-temp-up" data-id="${esc(c.entity_id)}" data-target="${esc(target)}">+</button>
                </div>
                <div class="climate-modes">
                  <button class="mode-btn ${mode==='cool'?'active':''}" data-id="${esc(c.entity_id)}" data-mode="cool">Cool</button>
                  <button class="mode-btn ${mode==='heat'?'active':''}" data-id="${esc(c.entity_id)}" data-mode="heat">Heat</button>
                  <button class="mode-btn ${mode==='fan_only'?'active':''}" data-id="${esc(c.entity_id)}" data-mode="fan_only">Fan</button>
                  <button class="mode-btn ${mode==='off'?'active':''}" data-id="${esc(c.entity_id)}" data-mode="off">Off</button>
                </div>
              </div>
            `;
          });
        }

        // Lights Section
        if (lights.length) {
          html += `<div class="section-title">💡 Room Lights</div><div class="devices-grid">`;
          lights.forEach(l => {
            const isOn = l.state === "on";
            html += `
              <div class="device-tile ${isOn?'active':''}" data-id="${esc(l.entity_id)}" data-domain="light" data-action="${isOn?'turn_off':'turn_on'}">
                <div class="device-icon">${isOn?'💡':'🔌'}</div>
                <div class="device-name">${esc(l.name)}</div>
                <div class="device-state">${isOn?'On':'Off'}</div>
              </div>
            `;
          });
          html += `</div>`;
        }

        // Covers & Curtains Section
        if (covers.length) {
          html += `<div class="section-title">🪟 Curtains &amp; Blinds</div><div class="devices-grid">`;
          covers.forEach(cv => {
            html += `
              <div class="card" style="margin-bottom:8px;">
                <div class="device-name">${esc(cv.name)}</div>
                <div class="device-state" style="margin-bottom:8px;">Status: ${esc(cv.state)}</div>
                <div class="cover-actions">
                  <button data-id="${esc(cv.entity_id)}" data-service="open_cover">Open 🔼</button>
                  <button data-id="${esc(cv.entity_id)}" data-service="stop_cover">Stop ⏸️</button>
                  <button data-id="${esc(cv.entity_id)}" data-service="close_cover">Close 🔽</button>
                </div>
              </div>
            `;
          });
          html += `</div>`;
        }

        // Switches Section
        if (switches.length) {
          html += `<div class="section-title">🔌 Smart Sockets &amp; Switches</div><div class="devices-grid">`;
          switches.forEach(s => {
            const isOn = s.state === "on";
            html += `
              <div class="device-tile ${isOn?'active':''}" data-id="${esc(s.entity_id)}" data-domain="switch" data-action="${isOn?'turn_off':'turn_on'}">
                <div class="device-icon">${isOn?'⚡':'⚪'}</div>
                <div class="device-name">${esc(s.name)}</div>
                <div class="device-state">${isOn?'On':'Off'}</div>
              </div>
            `;
          });
          html += `</div>`;
        }

        el.roomContent.innerHTML = html;
        bindDeviceActions();
      }

      function bindDeviceActions() {
        // Light & Switch toggles
        el.roomContent.querySelectorAll(".device-tile").forEach(tile => {
          tile.addEventListener("click", async () => {
            const entId = tile.dataset.id;
            const domain = tile.dataset.domain;
            const service = tile.dataset.action;
            await callGuestService(domain, service, { entity_id: entId });
            tile.classList.toggle("active");
            const st = tile.querySelector(".device-state");
            if (st) st.textContent = tile.classList.contains("active") ? "On" : "Off";
            tile.dataset.action = tile.classList.contains("active") ? "turn_off" : "turn_on";
          });
        });

        // Climate Target Temp +/-
        el.roomContent.querySelectorAll(".btn-temp-up").forEach(btn => {
          btn.addEventListener("click", () => adjustTemp(btn.dataset.id, 1));
        });
        el.roomContent.querySelectorAll(".btn-temp-down").forEach(btn => {
          btn.addEventListener("click", () => adjustTemp(btn.dataset.id, -1));
        });

        // Climate Modes
        el.roomContent.querySelectorAll(".mode-btn").forEach(btn => {
          btn.addEventListener("click", async () => {
            const entId = btn.dataset.id;
            const mode = btn.dataset.mode;
            await callGuestService("climate", "set_hvac_mode", { entity_id: entId, hvac_mode: mode });
            btn.parentElement.querySelectorAll(".mode-btn").forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
          });
        });

        // Cover Actions
        el.roomContent.querySelectorAll(".cover-actions button").forEach(btn => {
          btn.addEventListener("click", async () => {
            const entId = btn.dataset.id;
            const srv = btn.dataset.service;
            await callGuestService("cover", srv, { entity_id: entId });
          });
        });
      }

      async function adjustTemp(entId, delta) {
        const box = el.roomContent.querySelector(`.climate-box[data-id="${CSS.escape(entId)}"]`);
        if (!box) return;
        const valSpan = box.querySelector(".val-target");
        let cur = parseFloat(valSpan.textContent) || 24;
        cur = Math.min(30, Math.max(16, cur + delta));
        valSpan.textContent = cur;
        await callGuestService("climate", "set_temperature", { entity_id: entId, temperature: cur });
      }

      async function callGuestService(domain, service, serviceData) {
        try {
          showToast(`Sending command...`);
          const res = await fetch("api/guest/control", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              token: token,
              pin: pin,
              entity_id: serviceData.entity_id,
              domain: domain,
              service: service,
              service_data: serviceData,
            }),
          });
          const d = await res.json();
          if (d.ok) {
            showToast(`✓ Updated`);
          } else {
            alert(d.error || "Action failed");
          }
        } catch (err) {
          alert("Network error: " + err.message);
        }
      }

      window.addEventListener("DOMContentLoaded", loadPortal);
    })();
  
