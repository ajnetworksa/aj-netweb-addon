const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dt = v => v ? new Date(v).toLocaleString() : "—";
function set(id, v){ $(id).textContent = v ?? "—"; }
async function load(){
  let s = null;
  const candidates = ["status.json?_=" + Date.now(), "./status.json?_=" + Date.now(), "status.json"];
  for (const u of candidates) {
    try {
      const r = await fetch(u, {cache:"no-store"});
      if (r.ok) { s = await r.json(); break; }
    } catch (e) {
      // try next candidate
    }
  }
  if (!s) {
    console.warn("AJ Netweb: status.json not ready yet");
    return;
  }
  set("#uid", s.instance_uid || "activating…");
  set("#site", s.site_name || "");
  $("#tunDot").className = "dot " + (s.tunnel_up ? "ok" : "bad"); set("#tun", s.tunnel_up ? "Secure link connected" : "Secure link offline");
  const active = s.subscription === "active";
  $("#subDot").className = "dot " + (active ? "ok" : s.subscription ? "warn" : ""); set("#sub", active ? "Subscription active" : (s.subscription_message || "Subscription: unknown"));
  
  const lat = s.hub_latency_ms;
  if (lat !== undefined && lat !== null && !isNaN(Number(lat))) {
    const latNum = Math.round(Number(lat));
    $("#pingDot").className = "dot " + (latNum < 80 ? "ok" : latNum < 200 ? "warn" : "bad");
    set("#ping", `Ping: ${latNum} ms`);
    set("#lat", `${latNum} ms`);
  } else {
    $("#pingDot").className = "dot";
    set("#ping", "Ping: …");
    set("#lat", "—");
  }

  $("#url").innerHTML = s.public_url ? `<a href="${esc(s.public_url)}" target="_blank" rel="noopener">${esc(s.public_url)}</a>` : "—";
  set("#paid", s.paid_until ? new Date(s.paid_until).toLocaleDateString() : "—");
  const ls = s.licence_signal || {};
  set("#lsig", ls.status === "active" ? "Licensed (signal valid until " + new Date(ls.valid_until * 1000).toLocaleString() + ")"
                : ls.status ? "Not licensed - " + ls.status : "No licence signal yet");
  set("#cert", s.cert_not_after ? "valid until " + dt(s.cert_not_after) + " (renews automatically)" : "—");
  set("#hb", dt(s.last_heartbeat)); set("#ver", s.agent_version);
  const y = s.system || {};
  set("#hauuid", y.ha_uuid); set("#mid", y.machine_id); set("#host", y.hostname); set("#board", y.board);
  $("#net").innerHTML = (y.interfaces || []).map(i => `<div><span class="mono">${esc(i.mac || "")}</span> · ${esc(i.interface)} (${esc(i.type)})${i.primary ? " · primary" : ""}<br><span class="muted">${esc((i.ipv4 && i.ipv4.address || []).join(", "))}</span></div>`).join("") || "—";
  set("#vers", [y.core && "Core " + y.core, y.supervisor && "Supervisor " + y.supervisor, y.os && "OS " + y.os].filter(Boolean).join(" · "));
  $("#mgmt").innerHTML = s.management_allowed
    ? `<b class="ok">Enabled.</b> Your installer can check this system's health and, when needed, restart or update Home Assistant, update add-ons, create backups or read the log. Every action is listed below. You can switch this off at any time: <b>Configuration → Allow installer management</b>, then restart this app.`
    : `<b>Disabled.</b> Your installer can see that the system is online and its versions, but cannot make any changes. To allow remote maintenance, turn on <b>Configuration → Allow installer management</b> and restart this app.`;
  $("#ops").innerHTML = (s.oplog || []).map(o => `<tr><td class="muted">${esc(dt(o.ts))}</td><td>${esc(o.label || o.kind)}</td><td class="${esc(o.status)}">${esc(o.status)}</td><td>${esc(o.message || "")}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">No installer actions yet.</td></tr>`;
  const lh = s.local_https || {};
  $("#lhCard").hidden = !lh.enabled;
  if (lh.enabled) {
    const link = lh.url ? `<a href="${esc(lh.url)}" target="_blank" rel="noopener">${esc(lh.url)}</a>` : "";
    $("#lh").innerHTML = lh.status === "active"
      ? `<span class="dot ${lh.dns_ok === false ? "warn" : "ok"}" style="display:inline-block"></span> ${link} · valid until ${esc(dt(lh.not_after))} (renews automatically)` +
        `<br>Use this address on phones and computers at home (also as the <b>internal URL</b> in the Home Assistant app): the intercom microphone needs it.` +
        (lh.message ? `<br><span style="color:var(--warn)">${esc(lh.message)}</span>` : "")
      : `<span class="dot warn" style="display:inline-block"></span> ${esc(lh.message || "Setting up…")}`;
  }
  const tl = s.temp_logins || [];
  $("#tempCard").hidden = !tl.length;
  $("#temps").innerHTML = tl.map(t => `<tr><td class="mono">${esc(t.username)}</td><td>${esc(dt(t.expires))}</td></tr>`).join("");
  set("#gen", dt(s.generated_at));
}
$("#copy").onclick = () => navigator.clipboard.writeText($("#uid").textContent);
load(); setInterval(load, 5000);
