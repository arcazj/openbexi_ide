"use strict";
const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const set = (id, html) => {
  const el = $(id);
  if (el && el.innerHTML !== html) el.innerHTML = html;
};
const label = (text, inner) => `<label>${esc(text)}${inner}</label>`;
const txt = (id, title, value = "", type = "text", attrs = "") =>
  label(title, `<input id="${id}" name="${id}" type="${type}" value="${esc(value)}" ${attrs}>`);
const select = (id, title, options, value = "", attrs = "") =>
  label(
    title,
    `<select id="${id}" name="${id}" ${attrs}>${options
      .map((x) => {
        const [key, name] = Array.isArray(x) ? x : [x, x];
        return `<option value="${esc(key)}" ${String(key) === String(value) ? "selected" : ""}>${esc(name)}</option>`;
      })
      .join("")}</select>`,
  );
const check = (id, title, checked = false, disabled = false) =>
  `<label class="check"><input id="${id}" type="checkbox" ${checked ? "checked" : ""}${disabled ? " disabled" : ""}>${esc(title)}</label>`;
const btn = (action, title, kind = "", id = "", disabled = false) =>
  `<button type="button" data-act="${action}" data-id="${esc(id)}" class="${kind}" ${disabled ? "disabled" : ""}>${esc(title)}</button>`;
const json = (value) => `<pre>${esc(JSON.stringify(value, null, 2))}</pre>`;
const meta = (pairs) =>
  `<dl>${Object.entries(pairs)
    .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v ?? "—")}</dd>`)
    .join("")}</dl>`;
const short = (x) => x?.slice(0, 8) || "—";
// The static site opts in at build time. A URL parameter cannot switch a live session.
const publicDemo = document.documentElement.hasAttribute("data-spell-demo");
const localKey = (key) => (publicDemo ? "spell.preview." : "spell.") + key;
const getLocal = (key, fallback) => {
  try {
    return JSON.parse(localStorage.getItem(localKey(key))) ?? fallback;
  } catch {
    return fallback;
  }
};
const putLocal = (key, value) => localStorage.setItem(localKey(key), JSON.stringify(value));
const fileMode = publicDemo || location.protocol === "file:";
const query = new URLSearchParams(location.search);
const [page = "", ref = ""] = fileMode
  ? [query.get("page") || "", query.get("id") || ""]
  : location.pathname.split("/").slice(2);
const titles = {
  "": "SPELL portal",
  timeline: "Timeline",
  development: "SPELL Development",
  dss: "DSS",
  admin: "Admin",
  executor: "SPELL Executor",
  monitor: "SPELL Monitor",
  "test-timeline": "Test timeline",
};
const href = (route = "", id = "") =>
  fileMode
    ? `?page=${route}&amp;id=${encodeURIComponent(id)}`
    : `/workspace/${route ? route + "/" : ""}${id ? encodeURIComponent(id) + "/" : ""}`;
const link = (route, id, title, kind = "", disabled = false) =>
  disabled
    ? btn("", title, kind, "", true)
    : `<a class="button ${kind}" target="_blank" rel="noopener" href="${href(route, id)}">${esc(title)}</a>`;
const minute = 60000,
  sessionTab = crypto.randomUUID();
const utc = (x) => (x ? new Date(x).toISOString().replace("T", " ").slice(0, 19) : "—");
const stamp = (x) => utc(x).slice(11);
const iso = (x) => (x ? new Date(x).toISOString().slice(0, 19) : "");
const instant = (id) => ($(id).value ? Date.parse($(id).value + "Z") : null);
const testing = page === "test-timeline";
const actions = {},
  change = {},
  input = {},
  pages = {};
let synced = 0,
  reference = 0,
  connection = fileMode && !publicDemo ? "Disconnected" : "Connecting",
  signed = false,
  identity = "",
  timer,
  locked = false,
  syncPending = false;
const now = () => (synced ? reference + Math.round(performance.now() - synced) : Date.now());
const can = (...list) => {
  const permissions = data.user.permissions || data.user.roles;
  return signed && (permissions.includes("admin") || list.some((r) => permissions.includes(r)));
};
const satBy = (id) => data.satellites.find((s) => s.id === id);
const revBy = (id) => data.revisions.find((s) => s.id === id);
const runBy = (id) => data.bookings.find((s) => s.id === id);
const env = () => (publicDemo ? "DEMO" : signed ? "SIMULATION" : "OFFLINE DEMO");
const satOptions = () => data.satellites.map((s) => s.id);
const shared = (id) => (satBy(id)?.shared ? ' <strong class="warn">SHARED DSS</strong>' : "");
const active = (r) =>
  ["Preparing", "Starting", "Running", "Awaiting settlement", "Uncertain"].includes(r?.state);
const future = (r) => ["Booked", "Waiting for resource"].includes(r?.state);
const stateOf = (r) => (r.state === "Running" ? r.phase : r.state);
const samples = () => {
  const satellites = ["SAT-A", "SAT-B"].map((id, i) => ({
    id,
    dss: "demo-" + i,
    test: "test-demo-" + i,
    service: ["Antenna-1", "Antenna-2"],
    resource: ["Receiver-A", "Receiver-B"],
    enabled: true,
  }));
  const revisions = bundledProcedures.map((example, i) => ({
    ...example,
    id: "demo-" + i,
    status: "Example",
    sat: "*",
    active: true,
  }));
  // These seven illustrative sessions are independent of the size of the catalog.
  const schedule = [
    "commissioning", "maneuver_checkout", "payload_enable", "pass_report",
    "commissioning", "status_check", "payload_enable",
  ];
  const bookings = [-63, -12, 34, 74, -35, 9, 65].map((offset, i) => {
    const p = revisions.find((r) => r.name === schedule[i]),
      sat = satellites[+(i >= 4)],
      start = Date.now() + offset * minute;
    return {
      id: "demo-" + i,
      procedure: p.name,
      satellite: sat.id,
      destination: testing ? sat.test : sat.dss,
      source_revision: p.id,
      execution_mode: p.mode,
      start,
      end: start + 15 * minute,
      duration: 15 * minute,
      tolerance: 10 * minute,
      owner: "Demo",
      test: testing,
      type: ["CMD", "RNG", "INFO"][i % 3],
      service: "Antenna-1",
      resource: "Receiver-A",
      state: offset > 0 ? "Booked" : i === 1 ? "Running" : "FINISHED",
      phase: i === 1 ? "PAUSED" : "",
      alert: i === 1 ? "Resume required" : null,
      monitors: 0,
      execution_id: offset < 0 ? "demo-run-" + i : null,
    };
  });
  return {
    user: { id: "demo", roles: [] },
    satellites,
    revisions,
    bookings,
    limits: { monitors: 2 },
    slots: [],
  };
};
let data = samples();
// Keep demo preferences separate from signed-in accounts. The server merges one
// change at a time, so another open workspace cannot overwrite unrelated sizes.
const demoPrefs = () => getLocal("demo.appearance", {});
const appearance = () => (signed ? data : demoPrefs());
const timelineStyle = () => (signed ? data.timeline?.style : demoPrefs().style) || "classic";
let panelDrag, panelObserver;
const pendingPanels = new Map();
function mergePreferences(snapshot, source) {
  if ((source.preferenceVersion ?? 0) > (snapshot.preferenceVersion ?? 0)) {
    snapshot.panelSizes = source.panelSizes;
    snapshot.theme = source.theme;
    snapshot.display = source.display;
    snapshot.workspaces = source.workspaces;
    snapshot.preferenceVersion = source.preferenceVersion;
  }
  if ((source.timeline?.version ?? 0) > (snapshot.timeline?.version ?? 0))
    snapshot.timeline = source.timeline;
}
async function saveAppearance(patch) {
  if (!signed || publicDemo) {
    const prefs = demoPrefs();
    if (patch.theme) prefs.theme = patch.theme;
    if (patch.style) prefs.style = patch.style;
    if (patch.display)
      prefs.display = { ...getLocal(".timelineOptions", {}), ...prefs.display, ...patch.display };
    if (patch.workspace) {
      prefs.workspaces ||= {};
      const scope = (prefs.workspaces[patch.workspace] ||= {});
      scope.controls ||= {};
      if (patch.controls) Object.assign(scope.controls, patch.controls);
      else {
        scope.views ||= getLocal(".views." + patch.workspace, {});
        if (patch.view) {
          scope.views = { ...scope.views, [patch.name]: patch.view };
          scope.controls.selectedView = patch.name;
        } else {
          delete scope.views[patch.name];
          if (scope.controls.selectedView === patch.name) delete scope.controls.selectedView;
        }
      }
    }
    if (patch.panel) {
      prefs.panelSizes ||= {};
      if (patch.size == null) delete prefs.panelSizes[patch.panel];
      else prefs.panelSizes[patch.panel] = patch.size;
    }
    if (publicDemo) prefs.preferenceVersion = (prefs.preferenceVersion || 0) + 1;
    putLocal("demo.appearance", prefs);
    if (publicDemo && signed) mergePreferences(data, window.spellDemo.preferences());
    return;
  }
  const account = identity;
  const saved = await api("preferences", { account, ...patch });
  if (signed && identity === account) mergePreferences(data, saved);
}
// Older releases kept only these account-specific settings in browser storage.
// Never import anonymous demo data or source drafts. Existing server choices win.
async function importBrowserPreferences(result) {
  const account = result.user.id;
  const legacyTheme = getLocal("theme." + account);
  const flags = getLocal(account + ".timelineOptions");
  const patches = [];
  if (legacyTheme && !result.theme) patches.push({ theme: legacyTheme });
  if (flags && !result.display) patches.push({ display: flags });
  for (const workspace of ["timeline", "test-timeline"]) {
    const old = getLocal(account + ".views." + workspace);
    if (old && !result.workspaces?.[workspace]?.views)
      for (const [name, view] of Object.entries(old)) patches.push({ workspace, name, view });
  }
  let skipped = 0;
  for (const patch of patches) {
    try {
      const saved = await api("preferences", { account, ...patch, initial: true });
      mergePreferences(result, saved);
    } catch (error) {
      // A malformed legacy view must not block later valid views or the other timeline.
      if (error.status !== 400 && error.status !== 409) throw error;
      skipped++;
    }
  }
  if (skipped)
    toast(
      `Could not import ${skipped} old settings or views. The original data remains in this browser.`,
    );
}
async function savePanel(grip, size) {
  const panel = page + "." + grip.dataset.panel;
  // Keep a held arrow key responsive without racing writes to the same panel.
  const previous = pendingPanels.get(panel);
  if (previous) {
    previous.size = size;
    return;
  }
  const pending = { size };
  pendingPanels.set(panel, pending);
  while (pendingPanels.get(panel) === pending) {
    const requested = pending.size;
    try {
      await saveAppearance({ panel, size: requested });
    } catch (error) {
      if (pendingPanels.get(panel) === pending && requested === pending.size)
        toast("Could not save this panel size. " + error.message);
    }
    if (requested !== pending.size) continue;
    if (pendingPanels.get(panel) !== pending) return;
    pendingPanels.delete(panel);
    fitPanels();
  }
}
function panelGrip(name, control, label, horizontal = false) {
  const hint = horizontal ? "Up and Down" : "Left and Right";
  return `<div class="panel-grip" data-panel="${name}" role="separator" tabindex="0"
    aria-controls="${control}" aria-label="Resize ${label}" aria-orientation="${horizontal ? "horizontal" : "vertical"}"
    title="Resize ${label} · Drag or press ${hint} · Double-click or press Enter to reset"></div>`;
}
const boundSize = (n, low, high) => Math.round(Math.min(Math.max(low, n), Math.max(low, high)));
function fitPanels() {
  const root = $("main").firstElementChild;
  if (!root?.querySelector(".panel-grip")) return;
  const saved = (signed ? data : demoPrefs()).panelSizes || {};
  const gripFor = (name) => root.querySelector(`[data-panel="${name}"]`);
  const visible = (grip) => grip?.getClientRects().length > 0;
  function setSize(grip, min, max, fallback) {
    const name = grip.dataset.panel,
      key = page + "." + name;
    const desired =
      panelDrag?.grip === grip
        ? panelDrag.size
        : pendingPanels.has(key)
          ? pendingPanels.get(key).size
          : saved[key];
    const size = boundSize(Number.isInteger(desired) ? desired : fallback, min, max);
    grip.setAttribute("aria-valuemin", min);
    grip.setAttribute("aria-valuemax", Math.max(min, Math.floor(max)));
    grip.setAttribute("aria-valuenow", size);
    grip.setAttribute("aria-valuetext", size + " pixels");
    root.style.setProperty("--size-" + name, size + "px");
    return size;
  }
  // Keep room for the editor or schedule. Clamping is temporary when the
  // window shrinks or a second drawer opens. Only an explicit gesture saves.
  function columns(container, mainMin, definitions) {
    const style = getComputedStyle(container);
    const cols = definitions
      .map(([name, min, fallback]) => [gripFor(name), min, fallback])
      .filter(([grip]) => visible(grip));
    let room =
      container.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - mainMin;
    for (const [grip, min] of cols) room -= grip.offsetWidth + min;
    for (const [grip, min, fallback] of cols)
      room -= setSize(grip, min, min + Math.floor(room), fallback) - min;
  }
  if (page === "admin") {
    columns(root, 350, [
      ["ai", 280, boundSize(innerWidth * 0.24, 306, 360)],
      ["records", 210, boundSize(innerWidth * 0.19, 245, 304)],
    ]);
  } else if (page === "timeline" || page === "test-timeline") {
    columns(root, 360, [
      ["left", 245, 345],
      ["right", 310, Math.min(440, innerWidth * 0.37)],
    ]);
    const grip = gripFor("overview");
    if (visible(grip))
      setSize(
        grip,
        30,
        Math.floor(root.clientHeight * 0.33),
        $("overview").clientWidth <= 640 ? 36 : 43,
      );
  } else if (page === "dss") {
    columns(root, 490, [
      ["database", 260, boundSize(innerWidth * 0.215, 292, 346)],
      ["ai", 276, boundSize(innerWidth * 0.215, 294, 340)],
    ]);
    const pair = $("plot").parentElement;
    columns(pair, 290, [["telemetry", 285, (pair.clientWidth - 12) * .56]]);
    setSize(gripFor("log"), 80, Math.floor(innerHeight * 0.8), 320);
  } else if (page === "development") {
    columns(root, 490, [
      ["library", 225, innerWidth > 1050 ? 285 : 240],
      ["ai", 276, boundSize(innerWidth * 0.225, 294, 350)],
    ]);
  } else
    columns(root, 360, [
      ["sidebar", 225, innerWidth > 1050 ? 320 : 240],
    ]);
}
function setupPanels() {
  panelObserver?.disconnect();
  panelDrag = null;
  const root = $("main").firstElementChild;
  if (!root?.querySelector(".panel-grip")) return;
  panelObserver = new MutationObserver(fitPanels);
  for (const node of root.querySelectorAll(".drawer,#overview"))
    panelObserver.observe(node, { attributes: true, attributeFilter: ["hidden"] });
  for (const grip of root.querySelectorAll(".panel-grip")) {
    const vertical = grip.getAttribute("aria-orientation") === "vertical";
    const sign = ["right", "ai", "overview"].includes(grip.dataset.panel) ? -1 : 1;
    const position = (e) => (vertical ? e.clientX : e.clientY);
    const value = () => Number(grip.getAttribute("aria-valuenow"));
    const limit = (n) =>
      boundSize(
        n,
        Number(grip.getAttribute("aria-valuemin")),
        Number(grip.getAttribute("aria-valuemax")),
      );
    grip.onpointerdown = (e) => {
      if (e.button !== 0 || !e.isPrimary || panelDrag) return;
      e.preventDefault();
      grip.focus({ preventScroll: true });
      grip.setPointerCapture(e.pointerId);
      panelDrag = { grip, id: e.pointerId, at: position(e), initial: value(), size: value() };
      grip.classList.add("sizing");
    };
    grip.onpointermove = (e) => {
      if (panelDrag?.grip !== grip || panelDrag.id !== e.pointerId) return;
      panelDrag.size = limit(panelDrag.initial + sign * (position(e) - panelDrag.at));
      fitPanels();
    };
    const finish = (commit) => {
      if (panelDrag?.grip !== grip) return;
      const initial = panelDrag.initial;
      panelDrag = null;
      grip.classList.remove("sizing");
      if (commit && value() !== initial) savePanel(grip, value());
      else fitPanels();
    };
    grip.onpointerup = (e) => {
      if (e.pointerId === panelDrag?.id) finish(true);
    };
    grip.onlostpointercapture = grip.onpointercancel = () => finish(false);
    grip.ondblclick = () => savePanel(grip, null);
    grip.onkeydown = (e) => {
      if (e.key === "Escape" && panelDrag) {
        e.stopPropagation();
        finish(false);
        return;
      }
      const arrows = vertical ? ["ArrowLeft", "ArrowRight"] : ["ArrowUp", "ArrowDown"];
      const direction = arrows.indexOf(e.key);
      if (direction === -1 && !["Home", "End", "Enter"].includes(e.key)) return;
      e.preventDefault();
      e.stopPropagation();
      const step = e.shiftKey ? 40 : 10;
      const next =
        e.key === "Enter"
          ? null
          : limit(
              e.key === "Home"
                ? 0
                : e.key === "End"
                  ? Infinity
                  : value() + sign * (direction ? step : -step),
            );
      if (next !== value()) {
        savePanel(grip, next);
        fitPanels();
      }
    };
  }
  fitPanels();
}
window.addEventListener("resize", fitPanels);
function toast(s) {
  $("toast").hidden = false;
  $("toast").textContent = s;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 6000);
}
function dialog(title, body) {
  set(
    "modal",
    `<small class="badge">${env()}</small><h2 id="question">${esc(title)}</h2>${body}<div class="row end">${btn("dismiss", "Cancel")}</div>`,
  );
  $("modal").showModal();
}
function tickClock() {
  const quality = synced
    ? `Synced · ${Math.floor((performance.now() - synced) / 1000)} s ago`
    : publicDemo ? "Browser clock" : "Local clock · unsynchronized";
  set("utc", `<b>${stamp(now())} UTC</b> <small>${quality}</small>`);
  if ($("sampleAge") && currentDSS?.sampled_at)
    $("sampleAge").textContent =
      "· " + Math.max(0, Math.floor((now() - currentDSS.sampled_at) / 1000)) + " s old";
  if ($("countdown"))
    $("countdown").textContent =
      `${Math.max(0, Math.ceil((runBy(ref)?.start - now()) / 1000))} s to dispatch`;
}
function theme(choice = appearance().theme || (!signed && getLocal("theme.")) || "light") {
  document.documentElement.dataset.theme = choice;
  if ($("themes")) set("themes", btn("theme", choice === "light" ? "☾ Dark" : "☀ Light"));
}
function header() {
  document.title = titles[page] + (page ? " · SPELL portal" : "");
  const account = publicDemo
    ? demoController()
    : signed ? btn("logout", data.user.id + " · Sign out") : link("", "", "Sign in");
  set(
    "top",
    `<div class="row"><a class="brand" href="${href()}"><i class="orbit"></i> ${page ? "SPELL portal" : "SPELL"}</a><span id="connection">● ${connection}</span></div>
 ${page ? `<strong>${titles[page]}</strong>` : ""}
 <div class="row push"><span id="utc"></span><span class="badge">${env()}</span><span id="themes"></span>
 ${page ? account : ""}</div>`,
  );
  set(
    "banner",
    signed
      ? ""
      : `<aside class="demo">${fileMode ? "Standalone workspace" : connection === "Connected" ? "Sign in to see authorized data" : "No server connection"} · Sample data only. Live actions disabled.</aside>`,
  );
  theme();
  tickClock();
}
function demoController() {
  return `<strong>${esc(data.user.id)}</strong> · Controller ${btn("resetDemo", "Reset demo")}`;
}
function portal() {
  // The demo controller can browse example records without administrator rights.
  const blocked = !publicDemo && signed && !can("engineer", "developer");
  const adminBlocked = !publicDemo && signed && !can("admin");
  set(
    "main",
    `<section class="home"><h1> SPELL portal </h1>
 ${
   publicDemo
     ? `<div class="row center">${demoController()}</div>`
     : signed
     ? `<div class="row center"><strong>${esc(data.user.id)}</strong> · ${esc(data.user.roles.join(", "))} ${btn("logout", "Sign out")}</div>`
     : `<form id="sign" class="row center">${txt("login", "Login", "", "text", 'autocomplete="username" required')}${txt("password", "Password", "", "password", 'autocomplete="current-password" required')}<button class="primary" ${fileMode && !publicDemo ? "disabled" : ""}>Sign in</button></form>`
 }
 <nav>${["timeline", "development", "dss"].map((r, i) => `<div>${link(r, "", titles[r], "launch tile" + i, r === "development" && blocked)}${r === "development" && blocked ? "<small>Developer or engineer role required</small>" : ""}</div>`).join("")}</nav>
 ${link("admin", "", "Admin", "admin", adminBlocked)}${adminBlocked ? "<p>Administrator role required</p>" : ""}</section>`,
  );
}
async function api(name, payload = {}, timeout = 8500) {
  if (publicDemo) return window.spellDemo.request(name, payload);
  if (fileMode) throw Error("Standalone demo · live actions disabled");
  const response = await fetch("/api/" + name, {
    method: "POST",
    body: JSON.stringify(payload),
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    keepalive: name === "preferences",
    signal: AbortSignal.timeout(timeout),
  });
  const value = await response.json();
  if (!response.ok)
    throw Object.assign(Error(value.error || "Service unavailable"), { status: response.status });
  return value;
}
function mount() {
  $("modal").close();
  $("modal").replaceChildren();
  if (publicDemo && !signed) {
    set("top", '<span class="badge">DEMO</span>');
    set("main", '<section class="home"><h1>Demo unavailable</h1><p>Enable browser storage and reload the complete demo.</p></section>');
    return;
  }
  header();
  const area = pages[page];
  if (!page || (publicDemo && !Object.hasOwn(pages, page))) return portal();
  area?.mount();
}
async function synchronize() {
  if (fileMode && !publicDemo) return;
  if (locked) {
    // A notification can arrive after the server read the previous snapshot.
    // Coalesce a burst into one trailing read instead of missing the last update.
    syncPending = true;
    return;
  }
  locked = true;
  const prior = identity,
    priorPrefs = data.preferenceVersion,
    previous = connection;
  try {
    const result = await api("state").catch(async (e) => {
      if (publicDemo || e.status !== 401) throw e;
      const res = await fetch("/api/health", { signal: AbortSignal.timeout(3000) });
      return res.json();
    });
    reference = result.clock;
    synced = performance.now();
    if (result.user && prior !== result.user.id) {
      try {
        await importBrowserPreferences(result);
      } catch (error) {
        toast("Could not import earlier browser preferences. " + error.message);
      }
    }
    connection = "Connected";
    signed = !!result.user;
    identity = result.user?.id || "";
    if (signed) {
      if (prior === identity) mergePreferences(result, data);
      data = result;
    }
  } catch (e) {
    connection = previous === "Connected" ? "Reconnecting" : "Disconnected";
    synced = 0;
    signed = false;
    identity = "";
  } finally {
    locked = false;
    if (syncPending) {
      syncPending = false;
      queueMicrotask(refreshPage);
    }
  }
  if (prior !== identity || (publicDemo && !signed)) {
    pendingPanels.clear();
    if (!signed) data = samples();
    mount();
  } else {
    if (previous !== connection) header();
    if (signed && !themeWrite && document.documentElement.dataset.theme !== (data.theme || "light"))
      theme();
    if (data.preferenceVersion !== priorPrefs) fitPanels();
  }
  if (signed) await pages[page]?.refresh?.();
}
let themeWrite;
actions.theme = async () => {
  if (themeWrite) return;
  const choice = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  theme(choice);
  themeWrite = saveAppearance({ theme: choice });
  try {
    await themeWrite;
  } finally {
    themeWrite = null;
    theme();
  }
};
actions.dismiss = () => $("modal").close();
actions.logout = async () => {
  await pages[page]?.flush?.();
  await api("logout");
  await synchronize();
};
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (e.target.id === "sign")
    try {
      const fields = Object.fromEntries(new FormData(e.target));
      $("password").value = "";
      await api("login", fields);
      await synchronize();
    } catch (e) {
      toast(e.message);
    }
});
for (const [type, handlers] of Object.entries({ click: actions, change, input })) {
  document.addEventListener(type, async (e) => {
    const el = type === "click" ? e.target.closest("[data-act]") : e.target;
    if (!el) return;
    const action = handlers[type === "click" ? el.dataset.act : el.id];
    if (action)
      try {
        await action(el.dataset.id, el, e);
      } catch (err) {
        toast(err.message);
      }
  });
}
function refreshPage() {
  synchronize().catch((e) => toast(e.message));
}
window.addEventListener("DOMContentLoaded", () => {
  // Load the controller snapshot before rendering any demo workspace.
  if (!publicDemo) mount();
  refreshPage();
  setInterval(() => {
    // Reconcile time-based changes even if a live channel is quiet.
    if (!pages[page]?.live?.() || performance.now() - synced >= 5500) refreshPage();
  }, 1500);
  setInterval(() => {
    tickClock();
    pages[page]?.tick?.();
  }, 500);
});
