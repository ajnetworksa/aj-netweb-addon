// Room Access "Panel features" (INTEGRATION.md C2 addition) applied by the dashboard strategy (O14).
// Runs the real strategy against dev/sample-house.json:  node --test test/
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// just enough browser for the strategy and the card modules it imports (no DOM is rendered here)
const store = new Map();
globalThis.window = { location: { pathname: "/lovelace/home" }, matchMedia: null,
  addEventListener() {}, removeEventListener() {}, dispatchEvent() { return true; },
  localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) } };
globalThis.localStorage = window.localStorage;
globalThis.HTMLElement ??= class {};
globalThis.customElements ??= { define() {}, get() { return undefined; }, whenDefined: () => Promise.resolve() };
// values esbuild fills in at build time (build.mjs): developer build, licence not enforced
Object.assign(globalThis, { __VERSION__: "test", __AJN_PUBKEY__: "", __AJN_ENFORCED__: false });
const { generateDashboard, doorHelpersBlocked, userFeatures } = await import("../src/strategy/dashboard.js");

const house = JSON.parse(readFileSync(new URL("../dev/sample-house.json", import.meta.url)));

function hassFor(features, { areas, admin = false } = {}) {
  const states = structuredClone(house.states);
  for (const n of ["1", "2"]) {
    states[`input_button.ajnetweb_open_door_${n}`] = { entity_id: `input_button.ajnetweb_open_door_${n}`, state: "unknown",
      attributes: { friendly_name: `Open door ${n}` } };
  }
  states["sensor.ajnetweb_doorbell"] = { entity_id: "sensor.ajnetweb_doorbell", state: "idle",
    attributes: { doors: [{ door: 1, name: "Gate", button: "input_button.ajnetweb_open_door_1" },
                          { door: 2, name: "Side", button: "input_button.ajnetweb_open_door_2" }] } };
  const entry = { ...(areas ? { areas } : {}), ...(features ? { features } : {}) };
  states["sensor.ajnetweb_room_access"] = { entity_id: "sensor.ajnetweb_room_access", state: "1",
    attributes: { users: features || areas ? { u1: entry } : {} } };
  return { states, entities: structuredClone(house.entities), areas: structuredClone(house.areas),
           floors: structuredClone(house.floors), devices: {}, language: "en", locale: { language: "en" },
           config: { location_name: "Test", unit_system: { temperature: "°C" } },
           themes: { themes: {}, darkMode: false }, user: { id: "u1", name: "Mama", is_admin: admin } };
}

const cards = (dash) => {
  const out = [];
  const walk = (c) => { if (!c || typeof c !== "object") return; out.push(c); (c.cards || []).forEach(walk); };
  dash.views.forEach((v) => (v.sections || []).forEach((s) => (s.cards || []).forEach(walk)));
  return out;
};
const cameraIds = (dash) => new Set(cards(dash).filter((c) => /camera/.test(String(c.type)) && c.entity).map((c) => c.entity));
const doorbellCards = (dash) => cards(dash).filter((c) => c.type === "custom:ajnetweb-doorbell-card");
const header = (dash) => cards(dash).find((c) => c.type === "custom:ajnetweb-header-card");
const deviceIds = (dash) => new Set(cards(dash).map((c) => c.entity).filter(Boolean));

test("no features = as before", async () => {
  const d = await generateDashboard({}, hassFor(null));
  assert.ok(cameraIds(d).size >= 1);
  assert.ok(doorbellCards(d).length >= 1 && !("doors" in doorbellCards(d)[0]));
});

test("cameras: none hides every camera", async () => {
  const d = await generateDashboard({}, hassFor({ cameras: "none" }));
  assert.equal(cameraIds(d).size, 0);
  assert.ok(!d.views.some((v) => v.path === "cameras"));
});

test("cameras: list shows exactly those", async () => {
  const d = await generateDashboard({}, hassFor({ cameras: ["camera.driveway"] }));
  assert.deepEqual([...cameraIds(d)], ["camera.driveway"]);
});

test("cameras: all reaches outside the user's rooms; default stays in them", async () => {
  const roomsOnly = await generateDashboard({}, hassFor(null, { areas: ["living_room"] }));
  assert.equal(cameraIds(roomsOnly).size, 0);                         // the cameras are at the entrance
  const all = await generateDashboard({}, hassFor({ cameras: "all" }, { areas: ["living_room"] }));
  assert.ok(cameraIds(all).has("camera.doorbell") && cameraIds(all).has("camera.driveway"));
});

test("door_station false: no popup, no doorbell in the bell, helpers hidden", async () => {
  const d = await generateDashboard({}, hassFor({ door_station: false }));
  assert.equal(doorbellCards(d).length, 0);
  assert.ok(!(header(d).notifications || {}).doorbell);
  assert.ok(!deviceIds(d).has("input_button.ajnetweb_open_door_1"));
});

test("open_doors limits the popup and the helpers", async () => {
  const d = await generateDashboard({}, hassFor({ open_doors: [2] }));
  assert.deepEqual(doorbellCards(d)[0].doors, [2]);
  const h = hassFor({ open_doors: [2] });
  assert.deepEqual(doorHelpersBlocked(h, userFeatures({}, h)), ["input_button.ajnetweb_open_door_1"]);
  assert.deepEqual(doorHelpersBlocked(h, {}), []);
});

test("notifications: none = no bell", async () => {
  const d = await generateDashboard({}, hassFor({ notifications: "none" }));
  assert.ok(!header(d).notifications);
});

test("admins ignore features", async () => {
  const d = await generateDashboard({}, hassFor({ cameras: "none", door_station: false }, { admin: true }));
  assert.ok(cameraIds(d).size >= 1 && doorbellCards(d).length >= 1);
});

// O19: scenes per panel / user (features.scenes)
const sceneIds = (dash) => new Set(cards(dash).flatMap((c) => (c.actions || c.items || c.buttons || [])
  .map((a) => a && a.target && a.target.entity_id).filter((id) => typeof id === "string" && /^(scene|script)\./.test(id))));

test("scenes: default = scenes of the user's rooms", async () => {
  const d = await generateDashboard({}, hassFor(null, { areas: ["living_room"] }));
  assert.ok(!sceneIds(d).has("scene.master_bedroom_goodnight"));
});

test("scenes: a list shows exactly these, also outside the user's rooms", async () => {
  const d = await generateDashboard({}, hassFor({ scenes: ["scene.master_bedroom_goodnight"] }, { areas: ["living_room"] }));
  const ids = sceneIds(d);
  assert.ok(ids.has("scene.master_bedroom_goodnight"));
  assert.ok(!ids.has("scene.welcome_home"));
});

test("scenes: all = every scene of the house for a room-scoped user", async () => {
  const d = await generateDashboard({}, hassFor({ scenes: "all" }, { areas: ["living_room"] }));
  assert.ok(sceneIds(d).has("scene.master_bedroom_goodnight"));
});
