"use strict";
let start,
  span,
  selected,
  rev,
  sat,
  editing,
  preview,
  pendingPreview,
  modeList,
  attention,
  historyData,
  replayTimer,
  returnFocus;
const hours = 60 * minute;
const revisionFor = () => revBy(rev);
const rows = () =>
  data.bookings.filter((r) => r.test === testing && (!testing || !signed || r.source_revision === ref));
const filters = ["search", "lane", "procFilter", "typeFilter", "stateFilter", "ownerFilter"];
const unique = (items) => [...new Set(items)].sort();
const escapeId = (id) => CSS.escape(id);
const utcField = (id, title, value) => txt(id, title, iso(value), "datetime-local", 'step="1"');
// All schedule navigation uses UTC milliseconds, including in a standalone file.
const minSpan = 5 * minute;
const maxSpan = 366 * 24 * hours;
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
const textAt = (el, value) => {
  if (el.textContent !== value) el.textContent = value;
};
const symbols = {
  refresh: "M20 11a8 8 0 10-2 6M20 4v7h-7",
  search: "M17 10a7 7 0 11-14 0 7 7 0 0114 0zm-2 5 6 6",
  previousActivity: "M5 5v14M19 5l-9 7 9 7",
  nextActivity: "M19 5v14M5 5l9 7-9 7",
  chartView: "M3 3v18h18M6 6h7v3H6zM11 13h9v3h-9z",
  list: "M3 6h2m3 0h13M3 12h2m3 0h13M3 18h2m3 0h13",
  tableView: "M3 4h18v16H3zM3 9h18M3 14h18M9 9v11M15 9v11",
  overviewToggle: "M2 12Q12 -3 22 12 12 27 2 12zm13 0a3 3 0 11-6 0 3 3 0 016 0",
  depth: "M12 2l9 5-9 5-9-5zM3 12l9 5 9-5M3 17l9 5 9-5",
  settings: "M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zm6 6h4v4h-4zm-6 6h4v4H7z",
  guide: "M21 12a9 9 0 11-18 0 9 9 0 0118 0zM9 9a3 3 0 116 0c0 3-3 2-3 5m0 3h.01",
  back: "m15 5-7 7 7 7",
  ahead: "m9 5 7 7-7 7",
  now: "M19 12a7 7 0 11-14 0 7 7 0 0114 0zM2 12h5m10 0h5M12 2v5m0 10v5m0-10h.01",
  less: "M5 12h14",
  more: "M5 12h14M12 5v14",
  fit: "M3 8V4h5m8 0h5v4m0 8v4h-5M8 20H3v-4M4 12h16M7 9l-3 3 3 3m10-6 3 3-3 3",
  jump: "M3 5h18v16H3zM3 10h18M8 3v4m8-4v4m-8 8 3 3 5-5",
  filters: "M3 4h18l-7 9v6l-4 2v-8z",
  details: "M21 12a9 9 0 11-18 0 9 9 0 0118 0zM12 11v6m0-10h.01",
  notices: "M4 17h16l-2-3V9a6 6 0 00-12 0v5zM10 20q2 3 4 0",
};
const icon = (name) => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${symbols[name]}"/></svg>`;
function tool(action, label, caption = "", attributes = "") {
  return `<button type="button" data-act="${action}" aria-label="${label}" title="${label}" ${attributes}>${icon(action)}${caption ? `<span>${caption}</span>` : ""}</button>`;
}
function timelineTools() {
  return `<section class="navigator" aria-label="Timeline navigation">
 <div class="nav-row">
 <div class="cluster finder">
 ${tool("refresh", "Refresh timeline")}
 <label class="searchbox">${icon("search")}<input id="search" maxlength="256" aria-label="Search activities" type="search" placeholder="Search activities" title="Procedure, satellite, type or ID · Enter for next match"></label>
 ${tool("previousActivity", "Find previous activity", "Find previous activity")}
 ${tool("nextActivity", "Find next activity", "Find next activity")}
 </div>
 <div class="cluster view-switches">${check("autoScale", "Auto scale", false)}${check("lockView", "Lock current view", false)}</div>
 <strong id="centerTime" title="Center of the visible time window in UTC"><span>${testing ? "DSS test" : "Operations"} · </span><span id="centerValue"></span><small id="smallFeed" aria-hidden="true"></small></strong>
 <div class="cluster displays">${tool("chartView", "Timeline view")}${tool("list", "List")}${tool("tableView", "Table view")}
 <span class="divider"></span>${tool("overviewToggle", "Show overview")}${tool("depth", "3D view", "3D")}${tool("settings", "Timeline settings")}${tool("guide", "Timeline help")}</div></div>
 <div class="nav-row">
 <div class="cluster time-tools">${tool("back", "Previous time range")}${tool("now", "Now", "Now")}${tool("ahead", "Next time range")}
 <span class="divider"></span>${tool("less", "− Zoom")}${tool("more", "+ Zoom")}${tool("fit", "Fit", "Fit")}${tool("jump", "Go to UTC date and time")}</div>
 <span id="viewStatus" role="status"></span>
 <div class="cluster schedule-tools"><span id="attention">${btn("attention", "Needs attention", "warn")}</span>${tool("notices", "Notices")}${tool("filters", "Filters & views", "Filters", 'aria-controls="filterTools" aria-expanded="false"')}${tool("details", "Timeline details", "Timeline details")}${btn("inspector", "Schedule", "primary")}</div>
 </div></section>`;
}
const overviewUI = `<section id="overview" aria-label="Schedule overview">
 <div class="overview-heading"><b>Overview</b><span id="overviewFrom"></span><span id="period"></span><span id="overviewTo"></span></div>
 <div id="overviewTrack">
  <div id="overviewMarks" aria-hidden="true"></div><i id="overviewNow"></i>
  <div id="overviewWindow">
  <div data-edge="start" role="slider" tabindex="0" aria-label="Visible start time"></div>
  <div data-edge="move" role="slider" tabindex="0" aria-label="Move time window"></div>
  <div data-edge="end" role="slider" tabindex="0" aria-label="Visible end time"></div>
  </div>
 </div></section>`;
// A timeline watches its own workspace. It never takes a monitor seat.
let feed,
  lastSignal = 0,
  nextConnect = 0,
  retryMs = 1000,
  suspended = false;
function liveTimeline() {
  return (
    signed &&
    !!feed &&
    feed.readyState === WebSocket.OPEN &&
    lastSignal > 0 &&
    performance.now() - lastSignal < 8000
  );
}
function closeFeed() {
  const previous = feed;
  feed = null;
  lastSignal = 0;
  previous?.close();
}
function scheduleRetry() {
  nextConnect = performance.now() + retryMs;
  retryMs = Math.min(retryMs * 2, 15000);
  updateStatus();
}
function connectTimeline() {
  if (fileMode || !signed || suspended || feed || performance.now() < nextConnect) return;
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  const url =
    scheme + "//" + location.host + "/api/timeline" + (testing ? "/" + encodeURIComponent(ref) : "");
  try {
    feed = new WebSocket(url);
  } catch {
    scheduleRetry();
    return;
  }
  const socket = feed;
  const opened = performance.now();
  socket.onmessage = (e) => {
    if (feed !== socket) return;
    lastSignal = performance.now();
    retryMs = 1000;
    if (e.data === "refresh") refreshPage();
    updateStatus();
  };
  socket.onclose = () => {
    if (feed !== socket) return;
    feed = null;
    lastSignal = 0;
    scheduleRetry();
    refreshPage();
  };
  // Also recover from a silent connection that never emits a close event.
  nextConnect = opened + 8000;
}
function tickTimeline() {
  if (suspended || !scene) return;
  if ($("booking") && !$("right").hidden && !preview && $("timing").value !== "at" &&
      document.activeElement !== $("at")) showTime();
  if (signed) {
    if (feed && !liveTimeline() && performance.now() >= nextConnect) {
      closeFeed();
      scheduleRetry();
      refreshPage();
    }
    connectTimeline();
  }
  if (!inChart() || gesture || glide || frame) return;
  const clock = now();
  updateClockMarkers(clock);
}
if (page === "timeline" || testing) {
  window.addEventListener("pagehide", () => {
    suspended = true;
    closeFeed();
  });
  const resume = () => {
    if (document.hidden || fileMode) return;
    suspended = false;
    if (!feed) nextConnect = 0;
    refreshPage();
    tickTimeline();
  };
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) resume();
  });
  window.addEventListener("online", resume);
  document.addEventListener("visibilitychange", resume);
}
function updateStatus() {
  const free = data.slots.filter((v) => !v.busy).length;
  const capacity = signed
    ? `${free} worker${free === 1 ? "" : "s"} free · ${data.queued ?? 0} queued · ${data.unavailable ?? 0} unavailable`
    : "Demo";
  textAt($("capacity"), capacity);
  const status = frozen() ? "View locked" : data.unavailable ? "Degraded" : free ? "Ready" : "Busy";
  const live = liveTimeline();
  const badge = $("viewStatus");
  textAt($("smallFeed"), signed ? (live ? "Live" : "Polling") : "");
  textAt(
    badge,
    signed ? (live ? "Live" : "Polling") + " · " + status : frozen() ? "View locked" : "Demo",
  );
  badge.title = signed
    ? (live ? "Live schedule updates" : "Checking every 1.5 seconds") + " · " + capacity
    : "Sample schedule";
  badge.classList.toggle("busy", signed && (!live || !free || data.unavailable > 0));
}
function timeline() {
  closeFeed();
  nextConnect = 0;
  retryMs = 1000;
  stopMotion();
  resizeWatch?.disconnect();
  clearInterval(replayTimer);
  extent = scene = null;
  clearTimeout(timelinePrefs?.timer);
  timelinePrefs = { account: identity, pending: {}, applied: {}, savingDisplay: 0 };
  options = displayOptions();
  start = now() - hours * 1.3;
  span = 4 * hours;
  selected = editing = rev = preview = pendingPreview = historyData = null;
  attention = modeList = false;
  const preset = testing ? revBy(ref) || (!signed && data.revisions[0]) : null;
  const requestedSat = testing && satBy(query.get("sat"));
  sat = preset && preset.sat !== "*" ? preset.sat : requestedSat?.id || data.satellites[0]?.id;
  rev = preset?.id;
  set(
    "main",
    `<div class="workspace">
 <section id="left" class="drawer" hidden></section>
 ${panelGrip("left", "left", "procedure and history panel")}<div id="timelineBoard" class="board">
 ${timelineTools()}
 <div class="row tools" id="filterTools" hidden>
 ${select("lane", "Satellite", ["All", ...satOptions()])}
 ${select("procFilter", "Procedure", ["All", ...unique(data.revisions.map((x) => x.name))])}
 ${select("typeFilter", "Activity", ["All", "CMD", "RNG", "INFO"])}${select("stateFilter", "State", ["All", "Booked", "Running", "PAUSED", "PROMPT", "FAULT", "FINISHED", "ABORTED", "ERROR", "Cancelled", "Missed", "Uncertain", "Revoked"])}
 ${txt("ownerFilter", "Owner", "", "text", 'maxlength="256"')}${utcField("from", "From UTC", start)}${utcField("until", "To UTC", start + span)}
 ${btn("range", "Apply range")}${btn("clearFilters", "Clear filters")}${txt("viewName", "Name", "", "text", 'maxlength="80"')}${btn("saveView", "Save view")}<span id="views"></span>${btn("restore", "Open")}${btn("forget", "Delete")}</div>
 <div id="chart" tabindex="0" role="region" aria-label="Satellite schedule, UTC"></div>
 ${panelGrip("overview", "overviewTrack", "overview height", true)}${overviewUI}
 <footer class="legend" id="legend"><b id="summary"></b><span>● Running</span><span>□ Booked</span><span>✓ Finished</span><span>⚠ Action needed</span><span id="capacity" class="push"></span></footer>
 <span class="nav-message" role="status" id="navMessage"></span></div>
 <section id="procedurePreview" aria-labelledby="previewTitle" hidden></section>
 ${panelGrip("right", "right", "schedule panel")}<aside id="right" class="drawer" hidden></aside></div>`,
  );
  syncTimelinePreferences();
  draw();
  if (testing || innerWidth > 1050) inspector();
  if (testing) tree();
  setupPanels();
  initNavigation();
  connectTimeline();
}
const defaultDisplay = {
  legend: true,
  overview: true,
  nowLine: true,
  inertia: true,
  depth: false,
  compact: false,
};
const displayOptions = () => ({
  ...defaultDisplay,
  ...(!signed ? getLocal(".timelineOptions", {}) : {}),
  ...appearance().display,
});
const workspacePrefs = () => appearance().workspaces?.[page] || {};
const savedViews = () => workspacePrefs().views || (!signed ? getLocal(".views." + page, {}) : {});
let timelinePrefs;
function views(name = workspacePrefs().controls?.selectedView) {
  const names = Object.keys(savedViews());
  const selected = names.includes(name) ? name : names[0] || "";
  set("views", select("pick", "Saved views", names, selected));
  document.querySelector('[data-act="forget"]').disabled = !names.length;
}
function setFilter(id, value) {
  const field = $(id);
  field.value = value;
  if (field.options && !field.value) field.selectedIndex = 0;
}
function showFilterTools(open) {
  $("filterTools").hidden = !open;
  document.querySelector('[data-act="filters"]').setAttribute("aria-expanded", String(open));
}
function syncTimelinePreferences() {
  const prefs = timelinePrefs;
  if (!prefs.savingDisplay) options = displayOptions();
  if (prefs.sending || prefs.timer || gesture || glide || frame) return;
  const controls = workspacePrefs().controls || {};
  const before = prefs.applied;
  for (const id of filters) {
    if (id in controls && controls[id] !== before[id]) setFilter(id, controls[id]);
  }
  for (const key of ["autoScale", "lockView"]) {
    if (key in controls && controls[key] !== before[key]) $(key).checked = controls[key];
  }
  if ("mode" in controls && before.mode !== controls.mode)
    modeList = controls.mode === "chart" ? false : controls.mode;
  if ("attention" in controls) attention = controls.attention;
  if ("filtersOpen" in controls) showFilterTools(controls.filtersOpen);
  if (
    controls.range &&
    (before.range?.start !== controls.range.start || before.range?.span !== controls.range.span)
  ) {
    extent = null;
    setWindow(controls.range.start, controls.range.span);
    $("from").value = iso(start);
    $("until").value = iso(start + span);
  }
  const names = JSON.stringify([Object.keys(savedViews()), controls.selectedView]);
  if (names !== prefs.names) {
    views();
    prefs.names = names;
  }
  prefs.applied = controls;
}
// Only send intentional control changes. Server refreshes, navigation frames
// and auto-scale repaints must not write back or move the user's cursor.
function rememberControls(patch, delay = 0) {
  const prefs = timelinePrefs;
  if (!prefs || prefs.account !== identity) return;
  Object.assign(prefs.pending, patch);
  clearTimeout(prefs.timer);
  prefs.timer = 0;
  if (signed && delay) prefs.timer = setTimeout(flushControls, delay);
  else return flushControls();
}
async function flushControls(final = false) {
  const prefs = timelinePrefs;
  if (!prefs || prefs.account !== identity) return;
  clearTimeout(prefs.timer);
  prefs.timer = 0;
  if (prefs.sending && (!final || !Object.keys(prefs.pending).length)) return prefs.sending;
  if (!Object.keys(prefs.pending).length) return;
  const controls = prefs.pending;
  prefs.pending = {};
  const request = saveAppearance({ workspace: page, controls }).catch((e) => {
    if (prefs === timelinePrefs) toast("Could not save timeline controls. " + e.message);
  });
  prefs.sending = request;
  try {
    await request;
  } finally {
    if (prefs.sending === request) {
      prefs.sending = null;
      if (prefs === timelinePrefs && !prefs.timer && Object.keys(prefs.pending).length)
        await flushControls();
    }
  }
}
function rememberWindow(delay = 0) {
  $("from").value = iso(start);
  $("until").value = iso(start + span);
  return rememberControls({ autoScale: $("autoScale").checked, range: { start, span } }, delay);
}
window.addEventListener("pagehide", () => flushControls(true));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) flushControls(true);
});
change.pick = () => rememberControls({ selectedView: $("pick").value });
function visible() {
  const values = filters.map((id) => $(id).value.trim().toLowerCase());
  return rows().filter((r) => {
    if (attention) return !!r.alert;
    const fields = [
      r.procedure + " " + r.satellite + " " + r.type + " " + r.id,
      r.satellite,
      r.procedure,
      r.type,
      stateOf(r),
      r.owner,
    ];
    return values.every(
      (v, i) =>
        !v ||
        v === "all" ||
        (i === 0 || i === 5
          ? fields[i].toLowerCase().includes(v)
          : fields[i].toLowerCase() === v || (i === 4 && r.state.toLowerCase() === v)),
    );
  });
}
const sessionCount = (n) => `${n} session${n === 1 ? "" : "s"}`;
const inChart = () => !modeList && !attention;
const frozen = () => $("lockView").checked;
const ending = (r, clock) => Math.max(r.end, active(r) ? clock : 0);
const tone = (r) =>
  r.alert
    ? "blocked"
    : { Running: "running", FINISHED: "finished", Booked: "booked", Draft: "draft" }[r.state] || "other";
const order = (a, b) => a.start - b.start || a.id.localeCompare(b.id);
let options,
  scene,
  extent,
  resizeWatch,
  gesture,
  frame = 0,
  glide = 0;
const reduced = () => !options.inertia || matchMedia("(prefers-reduced-motion: reduce)").matches;
const chartWidth = () => Math.max(1, $("ruler").getBoundingClientRect().width);
function rangeText(a, b) {
  const first = utc(a),
    last = utc(b);
  return first + " – " + (first.slice(0, 10) === last.slice(0, 10) ? last.slice(11) : last) + " UTC";
}
function setWindow(left, width) {
  // Leave room for the overview and the adjacent ticks at the date limits.
  span = Math.round(clamp(width, 1000, 8e13));
  start = Math.round(clamp(left, -6e13, 1.2e14 - span));
}
function bounds(events, clock) {
  let a = Infinity,
    b = -Infinity;
  for (const r of events) {
    a = Math.min(a, r.start);
    b = Math.max(b, ending(r, clock));
  }
  return a <= b ? [a, b] : null;
}
function scaleTo(events) {
  const limits = bounds(events, now());
  if (!limits) return;
  const pad = Math.max(5 * minute, (limits[1] - limits[0]) * 0.04);
  setWindow(limits[0] - pad, limits[1] - limits[0] + 2 * pad);
}
function bar(r) {
  const name = `${r.type} · ${r.procedure} · ${stateOf(r)}`;
  const button = `<button data-act="session" data-id="${esc(r.id)}" class="bar ${selected === r.id ? "selected" : ""}" draggable="${inChart() && !frozen() && canEditBooking(r)}" title="${esc(name)}">
 <b>${esc(name)}</b>${r.alert ? `<strong class="warn">⚠ ${esc(r.alert)}</strong>` : ""}<small>${inChart() ? stamp(r.start) : utc(r.start)} – ${stamp(r.end)} · ${esc(r.controller || (active(r) ? "Unattended" : r.owner || "Draft"))}</small></button>`;
  return `<div class="entry ${tone(r)}">${button}</div>`;
}
function buildScene(all) {
  const chart = $("chart");
  chart.className = inChart() ? "" : "asList";
  const ids = satOptions().filter(
    (id) => attention || $("lane").value === "All" || $("lane").value === id,
  );
  const grouped = new Map(ids.map((id) => [id, []]));
  for (const r of all) grouped.get(r.satellite)?.push(r);
  const table = modeList === "table" && !attention;
  const shell = table
    ? '<div id="activityTable"></div>'
    : `<div class="axis" ${inChart() ? "" : "hidden"}><b>UTC</b><div id="ruler"></div></div>` +
      ids
        .map(
          (
            id,
          ) => `<div class="lane"><div class="sat"><div><b>${esc(id)}</b><small></small>${shared(id)}</div></div>
 <div class="track"><i class="now"><b></b></i><div class="entries"></div><p class="empty">No sessions in view</p></div></div>`,
        )
        .join("");
  if (chart.dataset.layout !== shell) {
    chart.innerHTML = shell;
    chart.dataset.layout = shell;
  }
  const lanes = Array.from(chart.querySelectorAll(".lane"), (node, i) => {
    const events = grouped
      .get(ids[i])
      .sort(
        (a, b) =>
          Number(!!b.alert) - Number(!!a.alert) || Number(active(b)) - Number(active(a)) || order(a, b),
      );
    return {
      events,
      node,
      track: node.querySelector(".track"),
      count: node.querySelector("small"),
      entries: node.querySelector(".entries"),
      empty: node.querySelector(".empty"),
      marker: node.querySelector(".now"),
      items: events.map((r) => ({ r, html: bar(r) })),
    };
  });
  if (table) {
    const cells = all
      .slice()
      .sort(order)
      .map(
        (r) =>
          `<tr><td>${utc(r.start)}</td><td>${esc(r.satellite)}</td><td>${bar(r)}</td><td>${esc(r.service)}</td><td>${esc(r.resource)}</td></tr>`,
      )
      .join("");
    set(
      "activityTable",
      `<table><thead><tr><th>Start UTC</th><th>Satellite</th><th>Session</th><th>Service</th><th>Resource</th></tr></thead><tbody>${cells}</tbody></table>`,
    );
  }
  scene = { lanes, all, table };
}
function draw() {
  if (!$("chart")) return;
  $("chart").closest(".board").dataset.timelineStyle = timelineStyle();
  const all = visible(),
    warnings = rows().filter((r) => r.alert);
  if (preview && rev && preview.proposed)
    all.push({
      satellite: sat,
      id: "draft",
      start: preview.proposed,
      end: preview.proposed + preview.duration,
      procedure: revisionFor()?.name,
      type: $("activity").value,
      state: "Draft",
    });
  if ($("autoScale").checked && inChart() && !frozen()) scaleTo(all);
  const chart = $("chart"),
    focused = chart.contains(document.activeElement) && document.activeElement.dataset.id;
  buildScene(all);
  if (focused) scene.focused = focused;
  const alertButton = $("attention").firstElementChild;
  textAt(alertButton, `⚠ Needs attention (${warnings.length})`);
  alertButton.className = attention ? "primary" : "warn";
  for (const id of filters) $(id).disabled = attention;
  const count = filters.filter((id) => $(id).value && $(id).value !== "All").length;
  const filterButton = document.querySelector('[data-act="filters"]');
  filterButton.classList.toggle("filtering", count > 0 && !attention);
  filterButton.title = count ? `Filters & views · ${count} active` : "Filters & views";
  filterButton.setAttribute("aria-label", filterButton.title);
  textAt(filterButton.querySelector("span"), count ? `Filters (${count})` : "Filters");
  updateStatus();
  $("legend").hidden = !options.legend;
  $("overview").hidden = !inChart() || !options.overview;
  chart.classList.toggle("depth", inChart() && options.depth);
  chart.classList.toggle("compact", options.compact);
  for (const [name, pressed] of Object.entries({
    chartView: inChart(),
    list: modeList === "list" && !attention,
    tableView: scene.table,
    overviewToggle: options.overview,
    depth: options.depth,
    attention,
  })) {
    document.querySelector(`[data-act="${name}"]`).setAttribute("aria-pressed", String(pressed));
  }
  for (const el of document.querySelectorAll(
    ".time-tools button,#autoScale,[data-act=range],[data-act=restore]",
  ))
    el.disabled = frozen() || !inChart();
  for (const el of document.querySelectorAll("[data-act=previousActivity],[data-act=nextActivity]"))
    el.disabled = frozen() || !all.length;
  for (const el of document.querySelectorAll("[data-act=overviewToggle],[data-act=depth]"))
    el.disabled = !inChart();
  for (const el of document.querySelectorAll("[data-edge]")) {
    el.tabIndex = frozen() ? -1 : 0;
    el.setAttribute("aria-disabled", String(frozen()));
  }
  chart.classList.toggle("locked", frozen());
  $("overview").classList.toggle("locked", frozen());
  if (inChart()) {
    scene.width = chartWidth();
    updateOverview();
  }
  paint();
}
function timeLabel(time, interval) {
  return interval >= 24 * hours
    ? utc(time).slice(0, 10)
    : interval < minute
      ? stamp(time)
      : stamp(time).slice(0, 5);
}
function ruler() {
  const width = scene.width;
  const spacing = span / Math.max(2, Math.floor(width / (span >= 24 * hours ? 110 : 76)));
  const step =
    [
      1, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800,
      604800, 2592000, 7776000, 31536000,
    ]
      .map((s) => s * 1000)
      .find((t) => t >= spacing) || spacing;
  const delta = (step * width) / span,
    first = Math.ceil(start / step) * step,
    x = ((first - start) * width) / span;
  const chart = $("chart"),
    top = $("ruler");
  chart.style.setProperty("--tick", delta + "px");
  chart.style.setProperty("--offset", x + "px");
  const count = Math.ceil(width / delta) + 1;
  if (top.childElementCount !== count) top.innerHTML = "<b></b>".repeat(count);
  for (let i = 0; i < count; i++) {
    const tick = top.children[i],
      at = x + i * delta;
    tick.style.transform = `translateX(${at}px) translateX(-50%)`;
    tick.hidden = at < 22 || at > width - 22;
    textAt(tick, timeLabel(first + i * step, step));
  }
}
// Keep both UTC markers moving between snapshots, including on a locked chart.
function updateClockMarkers(clock) {
  const visible = options.nowLine && clock >= start && clock <= start + span;
  $("chart").style.setProperty("--clock", ((clock - start) * 100) / span + "cqw");
  const time = stamp(clock);
  for (const lane of scene.lanes) {
    lane.marker.hidden = !visible;
    if (visible) textAt(lane.marker.firstChild, time);
  }
  if (!extent || !options.overview) return;
  const offset = (100 * (clock - extent.left)) / extent.width;
  $("overviewNow").hidden = !options.nowLine || offset < 0 || offset > 100;
  $("overviewNow").style.left = offset + "%";
}
// Preserve surviving sessions when a neighbour crosses the viewport boundary.
function reconcileEntries(lane, items) {
  const { entries, track } = lane;
  const old = entries._items || new Map();
  const next = new Map();
  let top = 32;
  for (const entry of items) {
    const { r, html } = entry;
    entry.top = top;
    // Alert labels can wrap onto a second line on narrow tracks.
    top += options.compact ? (r.alert ? 60 : 44) : 72;
    let item = old.get(r.id);
    if (item?.html !== html) {
      const template = document.createElement("template");
      template.innerHTML = html;
      item = { html, node: template.content.firstElementChild };
    }
    next.set(r.id, item);
  }
  for (const [id, item] of old) if (next.get(id) !== item) item.node.remove();
  let cursor = entries.firstElementChild;
  for (const { node } of next.values()) {
    if (node !== cursor) entries.insertBefore(node, cursor);
    cursor = node.nextElementSibling;
  }
  entries._items = next;
  lane.visible = items;
  track.style.setProperty("--height", Math.max(options.compact ? 112 : 160, top + 16) + "px");
}
function paint() {
  if (!scene) return;
  const clock = now(),
    graph = inChart();
  let count = scene.table ? scene.all.length : 0;
  textAt(
    $("centerValue"),
    graph ? utc(start + span / 2).slice(0, 16) + " UTC" : attention ? "Needs attention" : "All dates",
  );
  if (graph) {
    ruler();
    textAt($("period"), rangeText(start, start + span));
    if (extent && (start < extent.left || start + span > extent.right)) updateOverview();
    updateClockMarkers(clock);
    positionOverview();
  }
  for (const l of scene.lanes) {
    const items = graph
      ? l.items.filter(({ r }) => r.start <= start + span && ending(r, clock) >= start)
      : l.items;
    count += items.length;
    textAt(l.count, sessionCount(items.length));
    l.empty.hidden = !!items.length;
    if (!graph) l.marker.hidden = true;
    if (l.visible?.length !== items.length || items.some((item, i) => item !== l.visible[i])) {
      reconcileEntries(l, items);
    }
    if (graph)
      items.forEach(({ r, top }, i) => {
        const left = clamp(((r.start - start) * 100) / span, 0, 100);
        const length = clamp(((ending(r, clock) - start) * 100) / span - left, 0.35, 105);
        l.entries.children[i].style.cssText =
          `--anchor:${left}cqw;--len:${length}%;--tol:${Math.min(100, ((r.tolerance || 0) * 100) / span)}cqw;top:${top}px`;
      });
  }
  scene.count = count;
  textAt(
    $("summary"),
    `${sessionCount(count)} · ${attention ? "Showing all warnings" : testing ? "SIMULATION · DSS ONLY" : "All times UTC"}`,
  );
  if (scene.focused) {
    $("chart")
      .querySelector(`[data-id="${escapeId(scene.focused)}"]`)
      ?.focus({ preventScroll: true });
    scene.focused = null;
  }
}
function updateOverview() {
  if (!options.overview) return;
  const clock = now(),
    limits = bounds(scene.all, clock);
  // Keep the scale stable while brushing. Expand around the view after long pans.
  if (
    !extent ||
    start < extent.left ||
    start + span > extent.right ||
    (!gesture && !glide && (extent.key !== String(limits) || (span * 12 < extent.width && !limits)))
  ) {
    const a = Math.min(start - span, limits?.[0] ?? start),
      b = Math.max(start + 2 * span, limits?.[1] ?? start);
    const pad = (b - a) * 0.03;
    extent = { left: a - pad, right: b + pad, width: b - a + 2 * pad, key: String(limits) };
  }
  const pct = (t) => (100 * (t - extent.left)) / extent.width;
  const n = Math.max(1, scene.lanes.length);
  const marks = scene.lanes
    .map((l, i) =>
      l.events
        .map(
          (r) =>
            `<i class="${tone(r)}" title="${esc(r.satellite + " · " + r.procedure + " · " + utc(r.start))}" style="left:${pct(r.start)}%;width:${pct(ending(r, clock)) - pct(r.start)}%;top:${(100 * i) / n}%;height:${100 / n}%"></i>`,
        )
        .join(""),
    )
    .join("");
  const el = $("overviewMarks");
  if (el._marks !== marks) el.innerHTML = el._marks = marks;
  const same = utc(extent.left).slice(0, 10) === utc(extent.right).slice(0, 10);
  const label = (t) => (same ? stamp(t).slice(0, 5) : utc(t).slice(5, 16));
  textAt($("overviewFrom"), label(extent.left));
  textAt($("overviewTo"), label(extent.right));
}
function positionOverview() {
  if (!options.overview || !extent) return;
  const view = $("overviewWindow");
  view.style.left = (100 * (start - extent.left)) / extent.width + "%";
  view.style.width = (100 * span) / extent.width + "%";
  const min = Math.min(span, minSpan);
  for (const control of view.children) {
    const edge = control.dataset.edge,
      end = edge === "end",
      move = edge === "move";
    const value = end ? start + span : start;
    const lo = end ? start + min : extent.left,
      hi = move ? extent.right - span : end ? extent.right : start + span - min;
    control.setAttribute("aria-valuemin", Math.floor(Math.min(value, lo)));
    control.setAttribute("aria-valuemax", Math.ceil(Math.max(value, hi)));
    control.setAttribute("aria-valuenow", value);
    control.setAttribute("aria-valuetext", move ? rangeText(start, start + span) : utc(value) + " UTC");
  }
}
function stopMotion() {
  cancelAnimationFrame(glide);
  cancelAnimationFrame(frame);
  glide = frame = 0;
  if (gesture) {
    const { el, id } = gesture;
    gesture = null;
    el.classList.remove("grabbing");
    if (el.hasPointerCapture(id)) el.releasePointerCapture(id);
  }
}
function navigateTo(left, width = span) {
  if (!inChart() || frozen()) return;
  stopMotion();
  $("autoScale").checked = false;
  if (width !== span) extent = null;
  setWindow(left, width);
  draw();
  rememberWindow(120);
}
function zoom(factor, anchor = 0.5) {
  const next = clamp(span * factor, minSpan, Math.max(maxSpan, span));
  navigateTo(start + (span - next) * anchor, next);
}
function fit() {
  if (frozen() || !inChart()) return;
  stopMotion();
  scaleTo(visible());
  extent = null;
  draw();
  rememberWindow();
}
function brush(edge, delta, base, width) {
  const min = Math.min(minSpan, width);
  if (edge === "start") {
    const value = clamp(base + delta, extent.left, base + width - min);
    setWindow(value, base + width - value);
  } else if (edge === "end") setWindow(base, clamp(width + delta, min, extent.right - base));
  else setWindow(clamp(base + delta, extent.left, extent.right - width), width);
}
function settle(speed, width) {
  // Project a short throw, ease just beyond the target, then spring back.
  const distance = clamp((speed * 155) / width, -0.42, 0.42) * span;
  if (reduced() || (Math.abs(distance) * width) / span < 4) {
    draw();
    rememberWindow();
    return;
  }
  const origin = start,
    began = performance.now();
  function advance(t) {
    const u = clamp((t - began) / 480, 0, 1) - 1;
    setWindow(origin - distance * (1 + 2.25 * u * u * u + 1.25 * u * u), span);
    paint();
    if (u < 0) glide = requestAnimationFrame(advance);
    else {
      glide = 0;
      draw();
      rememberWindow();
    }
  }
  glide = requestAnimationFrame(advance);
}
function installGestures(el, overview) {
  el.onpointerdown = (e) => {
    if (e.button !== 0 || !e.isPrimary || frozen() || !inChart()) return;
    stopMotion();
    if (e.target.closest("button,.sat")) return;
    const box = overview ? el.getBoundingClientRect() : $("ruler").getBoundingClientRect();
    const edge = overview ? e.target.closest("[data-edge]")?.dataset.edge : "pan";
    if (overview && !edge)
      brush(
        "move",
        ((e.clientX - box.left) / box.width) * extent.width + extent.left - start - span / 2,
        start,
        span,
      );
    if (overview && !edge) $("autoScale").checked = false;
    gesture = {
      el,
      id: e.pointerId,
      edge: edge || "move",
      base: start,
      span,
      width: box.width,
      x: e.clientX,
      lastX: e.clientX,
      lastAt: e.timeStamp,
      speed: 0,
    };
    el.setPointerCapture(e.pointerId);
    el.classList.add("grabbing");
    if (overview) paint();
  };
  el.onpointermove = (e) => {
    const g = gesture;
    if (!g || g.el !== el || g.id !== e.pointerId) return;
    const dt = e.timeStamp - g.lastAt;
    if (dt > 0 && g.lastX !== e.clientX) {
      const v = (e.clientX - g.lastX) / Math.max(6, dt);
      g.speed = dt > 80 ? v : 0.5 * g.speed + 0.5 * v;
      g.lastAt = e.timeStamp;
      g.lastX = e.clientX;
    }
    const delta = (e.clientX - g.x) / g.width;
    if (delta) $("autoScale").checked = false;
    if (overview) brush(g.edge, delta * extent.width, g.base, g.span);
    else setWindow(g.base - delta * g.span, g.span);
    if (!frame)
      frame = requestAnimationFrame(() => {
        frame = 0;
        paint();
      });
  };
  el.onpointerup =
    el.onpointercancel =
    el.onlostpointercapture =
      (e) => {
        const g = gesture;
        if (!g || g.el !== el || g.id !== e.pointerId) return;
        stopMotion();
        if (!overview && e.type === "pointerup" && e.timeStamp - g.lastAt < 90) settle(g.speed, g.width);
        else {
          draw();
          rememberWindow();
        }
      };
}
function initNavigation() {
  const chart = $("chart"),
    strip = $("overviewTrack");
  installGestures(chart, false);
  installGestures(strip, true);
  chart.onkeydown = (e) => {
    if (!inChart() || e.target !== chart || frozen()) return;
    const fn = {
      ArrowLeft: actions.back,
      ArrowRight: actions.ahead,
      Home: actions.now,
      "+": actions.more,
      "=": actions.more,
      "-": actions.less,
    }[e.key];
    if (fn) {
      e.preventDefault();
      fn();
    }
  };
  chart.onwheel = (e) => {
    if (!inChart() || frozen() || e.ctrlKey || e.metaKey) return;
    if (!e.shiftKey && Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
    e.preventDefault();
    const delta = (e.deltaX || e.deltaY) * (e.deltaMode === 1 ? 16 : 1);
    stopMotion();
    $("autoScale").checked = false;
    setWindow(start + (delta * span) / scene.width, span);
    rememberWindow(180);
    frame = requestAnimationFrame(() => {
      frame = 0;
      updateOverview();
      paint();
    });
  };
  chart.ondragstart = (e) => {
    const id = e.target.closest(".bar")?.dataset.id;
    if (!id || !canEditBooking(runBy(id)) || frozen() || !inChart())
      return e.preventDefault();
    stopMotion();
    e.dataTransfer.setData("text/plain", id);
    e.dataTransfer.effectAllowed = "move";
  };
  chart.ondragover = (e) => {
    if (inChart() && !frozen()) e.preventDefault();
  };
  chart.ondrop = (e) => {
    e.preventDefault();
    const r = runBy(e.dataTransfer.getData("text/plain"));
    if (!inChart() || frozen() || !canEditBooking(r)) return;
    const box = $("ruler").getBoundingClientRect();
    const at = start + span * clamp((e.clientX - box.left) / box.width, 0, 1);
    edit(r);
    $("timing").value = "at";
    $("at").value = iso(at);
    resetPreview();
    showTime();
  };
  strip.onkeydown = (e) => {
    if (!e.target.dataset.edge || frozen()) return;
    const step = Math.max(1000, span / (e.shiftKey ? 2 : 10));
    const delta = { ArrowLeft: -step, ArrowRight: step, Home: -extent.width, End: extent.width }[e.key];
    if (delta === undefined) return;
    e.preventDefault();
    stopMotion();
    $("autoScale").checked = false;
    brush(e.target.dataset.edge, delta, start, span);
    draw();
    rememberWindow(120);
  };
  $("search").onkeydown = (e) => {
    if (e.key === "Escape" && e.target.value) e.stopPropagation();
    if (e.key === "Enter") {
      e.preventDefault();
      findActivity(e.shiftKey ? -1 : 1);
    }
  };
  resizeWatch = new ResizeObserver(() => {
    if (chart.isConnected && inChart() && scene) {
      const width = chartWidth();
      if (scene.width !== width) {
        stopMotion();
        scene.width = width;
        paint();
      }
    }
  });
  resizeWatch.observe(chart);
}
function findActivity(direction) {
  if (frozen()) return;
  const items = visible().sort(order);
  if (!items.length) return toast("No matching activities");
  const index = items.findIndex((r) => r.id === selected);
  const anchor = start + span / 2;
  let next =
    index >= 0
      ? items[index + direction]
      : direction === 1
        ? items.find((r) => r.start >= anchor)
        : items.findLast((r) => r.start <= anchor);
  next ??= direction === 1 ? items[0] : items.at(-1);
  stopMotion();
  selected = next.id;
  if (inChart()) {
    $("autoScale").checked = false;
    setWindow(next.start + Math.min(span, next.end - next.start) / 2 - span / 2, span);
    rememberWindow(120);
  }
  draw();
  const button = $("chart").querySelector(`.bar[data-id="${escapeId(selected)}"]`);
  button?.scrollIntoView({ block: "nearest" });
  textAt(
    $("navMessage"),
    `${items.indexOf(next) + 1} of ${items.length} · ${next.satellite} · ${next.procedure}`,
  );
}
function showMode(mode) {
  stopMotion();
  attention = false;
  modeList = mode;
  draw();
  rememberControls({ mode: mode || "chart", attention: false });
}
async function saveOptions(patch, styleChange = {}) {
  const prefs = timelinePrefs;
  prefs.savingDisplay++;
  options = { ...options, ...patch };
  draw();
  try {
    await saveAppearance({ display: patch, ...styleChange });
  } finally {
    prefs.savingDisplay--;
    if (prefs === timelinePrefs && !prefs.savingDisplay) {
      options = displayOptions();
      draw();
    }
  }
}
change.autoScale = () => {
  if ($("autoScale").checked) fit();
  else rememberWindow();
};
change.lockView = () => {
  stopMotion();
  $("autoScale").checked = false;
  draw();
  rememberControls({ lockView: frozen(), autoScale: false, range: { start, span } });
};
Object.assign(actions, {
  back: () => navigateTo(start - span / 3),
  ahead: () => navigateTo(start + span / 3),
  now: () => navigateTo(now() - span / 3),
  less: () => zoom(2),
  more: () => zoom(0.5),
  fit,
  previousActivity: () => findActivity(-1),
  nextActivity: () => findActivity(1),
  attention: () => {
    stopMotion();
    attention = !attention;
    draw();
    rememberControls({ attention });
  },
  chartView: () => showMode(false),
  list: () => showMode("list"),
  tableView: () => showMode("table"),
  overviewToggle: () => saveOptions({ overview: !options.overview }),
  depth: () => saveOptions({ depth: !options.depth }),
  refresh: async () => {
    await synchronize();
    draw();
    toast(signed ? "Schedule refreshed" : "Sample schedule · live data requires sign-in");
  },
  jump: () => {
    if (frozen()) return;
    dialog(
      "Go to UTC date and time",
      utcField("jumpAt", "Center the view at UTC", start + span / 2) +
        btn("jumpApply", "Go to time", "primary"),
    );
  },
  jumpApply: () => {
    const t = instant("jumpAt");
    if (!Number.isFinite(t)) return $("jumpAt").focus();
    actions.dismiss();
    navigateTo(t - span / 2);
  },
  details: () => dialog("Timeline details", `<div id="timelineDetails">${timelineDetails()}</div>`),
  settings: () => {
    dialog(
      "Timeline settings",
      stylePicker(timelineStyle()) +
        `<p class="style-note">${signed ? "Display settings are saved to your account for both timelines." : "Demo settings are saved in this browser."}</p>` +
        check("showScaleKey", "Show status legend", options.legend) +
        check("showNow", "Show current time marker", options.nowLine) +
        check("dense", "Compact session rows", options.compact) +
        check("inertia", "Glide after dragging", options.inertia) +
        btn("applySettings", "Apply settings", "primary"),
    );
    $("modal").dataset.style = timelineStyle();
    $("modal").dataset.version = data.timeline?.version || 0;
  },
  applySettings: async () => {
    const patch = {
      legend: $("showScaleKey").checked,
      nowLine: $("showNow").checked,
      compact: $("dense").checked,
      inertia: $("inertia").checked,
    };
    const style = $("modal").querySelector('input[name="timelineStyle"]:checked').value;
    const styleChange =
      style !== $("modal").dataset.style ? { style, version: Number($("modal").dataset.version) } : {};
    actions.dismiss();
    await saveOptions(patch, styleChange);
  },
  guide: () =>
    dialog(
      "Timeline help",
      `<p>Drag the time grid left for the future or right for the past. Shift + wheel scrolls through time. Use the arrows, +, − and Home when the chart has focus.</p>
 <p>Drag the dividers beside panels or above the overview to resize them. Double-click a divider or press Enter to reset it. Choose your chart style in Timeline settings.</p>
 <p>Drag the overview window to move. Drag either edge to zoom. Use Left and Right on each handle for smaller changes.</p>
 <p>Search by procedure, satellite, activity or ID. Enter finds the next match. Shift + Enter finds the previous one.</p>
 <p>Filters shows the active filter count. Clear filters resets the search and filters. Save view keeps a named copy of the filters and UTC range. Choose Open in the unlocked chart to restore it.</p>
 <p>${signed ? "Your account remembers the page theme and display settings. Operations and DSS test timelines keep their own filters, ranges and saved views." : "Demo preferences stay in this browser."}</p>
 <p>Live means schedule changes arrive automatically. Polling means the timeline is checking every 1.5 seconds while it reconnects.</p>
 <p>Auto scale fits matching sessions as the schedule changes. Lock current view holds the range while data updates. Dragging a future booking only prepares an edit.</p>`,
    ),
  filters: () => {
    showFilterTools($("filterTools").hidden);
    $("from").value = iso(start);
    $("until").value = iso(start + span);
    rememberControls({ filtersOpen: !$("filterTools").hidden });
  },
  clearFilters: () => {
    stopMotion();
    attention = false;
    selected = null;
    for (const id of filters) setFilter(id, $(id).options ? "All" : "");
    draw();
    rememberControls({ ...filterValues(), attention: false });
  },
  range: () => {
    const a = instant("from"),
      b = instant("until");
    if (!Number.isFinite(a) || !Number.isFinite(b) || b <= a) throw Error("Choose a valid UTC range");
    navigateTo(a, b - a);
  },
  saveView: async () => {
    const name = $("viewName").value.trim();
    if (!name) throw Error("Enter a view name");
    const session = timelinePrefs;
    const view = { start, span, values: filters.map((id) => $(id).value) };
    await flushControls();
    if (session !== timelinePrefs) return;
    await saveAppearance({ workspace: page, name, view });
    if (session === timelinePrefs) {
      views(name);
      toast("View saved");
    }
  },
  restore: () => {
    const name = $("pick").value;
    const view = savedViews()[name];
    if (!view) return;
    if (frozen()) return;
    stopMotion();
    $("autoScale").checked = false;
    extent = null;
    setWindow(view.start, view.span);
    filters.forEach((id, i) => setFilter(id, view.values[i]));
    $("from").value = iso(start);
    $("until").value = iso(start + span);
    $("viewName").value = name;
    selected = null;
    draw();
    rememberControls({
      ...filterValues(),
      selectedView: name,
      autoScale: false,
      range: { start, span },
    });
  },
  forget: async () => {
    const name = $("pick").value;
    if (!name) return;
    const session = timelinePrefs;
    await flushControls();
    if (session !== timelinePrefs) return;
    await saveAppearance({ workspace: page, name, view: null });
    if (session !== timelinePrefs) return;
    if ($("viewName").value === name) $("viewName").value = "";
    views();
    toast("View deleted");
  },
  inspector: () => {
    returnFocus = document.activeElement;
    if (!$("right").hidden && $("booking")) return $("choose")?.focus();
    selected = editing = null;
    inspector();
    $("choose")?.focus();
  },
  closeRight: () => {
    if ($("booking")) resetPreview();
    $("right").hidden = true;
    (returnFocus?.isConnected
      ? returnFocus
      : document.querySelector(".bar.selected") || document.querySelector('[data-act="inspector"]')
    )?.focus();
  },
  closeLeft: () => {
    $("left").hidden = true;
    clearInterval(replayTimer);
    const history = historyData;
    historyData = null;
    if (innerWidth <= 1050 && $("right").firstChild && !history) $("right").hidden = false;
    if (history) document.querySelector(".bar.selected")?.focus();
    else ($("choose") || $("right").querySelector('[data-act="tree"]'))?.focus();
  },
  tree,
  session: openSession,
  choose: (id) => {
    if (testing && signed && id !== ref) {
      // Switch to the chosen revision's own DSS timeline, keeping test runs isolated.
      location.assign(href("test-timeline", id) + "?sat=" + encodeURIComponent(sat));
      return;
    }
    rev = id;
    editing = selected = null;
    actions.closeLeft();
    inspector();
    $("choose")?.focus();
    draw();
  },
  notices: () => {
    dialog("Notifications", '<div id="noticeItems"></div>');
    updateButtons("noticeItems", noticeItems());
  },
  read: async (key, b) => {
    const event = data.notices.find((e) => e.id === +key);
    if (!event || !signed) return;
    await api("read_notice", { id: event.id, booking: event.booking });
    event.read = true;
    b.replaceWith("Read");
  },
  goto: (id) => {
    actions.dismiss();
    openSession(id);
  },
});
const filterValues = () => Object.fromEntries(filters.map((id) => [id, $(id).value]));
for (const f of filters) {
  input[f] = () => {
    stopMotion();
    selected = null;
    draw();
    rememberControls({ [f]: $(f).value }, $(f).options ? 0 : 200);
  };
  if (f === "search" || f === "ownerFilter") change[f] = () => flushControls();
}
function left(html, title = "") {
  $("left").hidden = false;
  if (innerWidth <= 1050) $("right").hidden = true;
  set("left", `<div class="row">${title ? `<h2>${esc(title)}</h2>` : ""}${btn("closeLeft", "Close ×", "push")}</div>${html}`);
  $("left").querySelector("button")?.focus();
}
function tree() {
  if (pendingPreview || !$("procedurePreview").hidden) resetPreview();
  left(
    `<div class="catalog-meta row"><strong id="procedureCount" role="status"></strong>
      <small>${signed ? "Live" : "Demo · read-only"} · <span id="catalogSat"></span></small></div>
    ${testing ? `<details class="catalog-target"><summary id="catalogDss"></summary>
      ${meta({ Fixture: "GENERIC", Clock: "See DSS", Expected: "FINISHED" })}</details>` : ""}
    ${txt("findProc", "Search procedures", "", "search")}
    <div id="procedureList"></div>
    <p id="noProcedures" hidden></p>`,
    testing ? "DSS test" : "Select procedures",
  );
  refreshProcedureList();
  $("findProc").focus();
}
function refreshProcedureList() {
  const list = $("procedureList");
  if (!list || $("left").hidden) return;
  // The server scopes signed-in revisions. Only a DSS timeline may include its pinned draft.
  const items = data.revisions.filter(
    (p) => (p.active || (testing && p.id === ref)) && (p.sat === "*" || p.sat === sat),
  );
  const target = satBy(sat);
  const key = JSON.stringify([sat, target?.test, target?.shared, rev, items.map((p) => [p.id, p.version])]);
  if (list._key === key) return;
  list._key = key;
  textAt($("catalogSat"), sat || "—");
  if (testing) set("catalogDss", `DSS ONLY · ${esc(target?.test)} ${shared(sat)}`);
  const closed = new Set([...list.querySelectorAll("details")]
    .filter((d) => d.dataset.beforeSearch === "false" || (!d.dataset.beforeSearch && !d.open))
    .map((d) => d.dataset.folder));
  const focus = list.contains(document.activeElement) && document.activeElement.dataset.id;
  const scroll = list.scrollTop;
  // Keep operational examples together ahead of the numbered language reference exercises.
  items.sort((a, b) => Number(a.name.startsWith("lrm_")) - Number(b.name.startsWith("lrm_")) ||
    a.name.localeCompare(b.name));
  list.innerHTML = unique(items.map((p) => p.folder))
    .map((folder) => `<details data-folder="${esc(folder)}" ${closed.has(folder) ? "" : "open"}>
      <summary>${esc(folder)}<span></span></summary>
      ${items.filter((p) => p.folder === folder).map((p) =>
        `<button class="procedure" data-act="choose" data-id="${esc(p.id)}" ${p.id === rev ? 'aria-current="true"' : ""}>
          <strong>${esc(p.name)}</strong>
          <small><span>${esc(p.mode)}</span>${signed ? " · " + esc(short(p.id)) : ""}</small>
          <span>${esc(p.summary)}</span>
        </button>`,
      ).join("")}</details>`)
    .join("");
  filterProcedures();
  list.scrollTop = scroll;
  if (focus) (list.querySelector(`[data-id="${escapeId(focus)}"]`) || $("findProc")).focus({ preventScroll: true });
}
function filterProcedureGroups(list, term) {
  const search = (value) => value.trim().toLowerCase().replace(/[\s_-]+/g, " ");
  const query = search(term);
  let total = 0, visible = 0;
  for (const group of list.querySelectorAll("details")) {
    let count = 0;
    for (const entry of group.querySelectorAll(".procedure")) {
      const text = [group.dataset.folder, entry.textContent, entry.dataset.id].join(" ");
      entry.hidden = !search(text).includes(query);
      if (!entry.hidden) count++;
      total++;
    }
    if (query) {
      group.dataset.beforeSearch ??= String(group.open);
      group.open = true;
    } else if (group.dataset.beforeSearch !== undefined) {
      group.open = group.dataset.beforeSearch === "true";
      delete group.dataset.beforeSearch;
    }
    group.hidden = count === 0;
    group.querySelector("summary span").textContent = count;
    visible += count;
  }
  return { query, total, visible };
}
function filterProcedures() {
  const { query, total, visible } = filterProcedureGroups($("procedureList"), $("findProc").value);
  textAt($("procedureCount"), (query ? visible + " of " : "") + total + (total === 1 ? " procedure" : " procedures"));
  $("noProcedures").hidden = visible > 0;
  textAt($("noProcedures"), total ? "No matches. Try a different name or folder." : "No eligible procedures for this satellite.");
}
input.findProc = () => {
  filterProcedures();
  $("procedureList").scrollTop = 0;
};
function targetTitle(r) {
  return `<h2>${esc(r.procedure)}</h2><p>${esc(r.satellite)} / ${esc(r.destination)} · ${short(r.source_revision)} · ${esc(r.execution_mode)} ${shared(r.satellite)}</p>`;
}
function facts(r, withTitle = true) {
  return (withTitle ? targetTitle(r) : "") + meta({
    Status: stateOf(r),
    Requested: utc(r.requested),
    "Committed UTC": utc(r.start),
    Dispatched: utc(r.dispatched),
    "First observed run": utc(r.actual_start),
    Completed: utc(r.actual_end),
    Owner: r.owner,
    Controller: r.controller
      ? r.controller + (r.connected ? " · connected" : " · disconnected")
      : "Unattended",
    Monitors: r.monitors + " of " + data.limits.monitors,
    Booking: r.id,
    Execution: r.execution_id,
    Reason: r.alert || r.reason || "—",
  });
}
function timelineDetails() {
  const r = runBy(selected);
  return (
    meta({
      "Visible range": inChart() ? rangeText(start, start + span) : "All dates",
      Matching: scene.all.length,
      Shown: scene.count,
      Workers: $("capacity").textContent,
      "Needs attention": rows().filter((r) => r.alert).length,
    }) + (r ? facts(r) : "<p>Find an activity to inspect a session here.</p>")
  );
}
function canEditBooking(r) {
  return future(r) && !r.execution_id && !r.dispatched && !r.actual_start &&
    identity === r.owner && (r.test ? can("developer", "engineer") : can("controller"));
}
function editButton(r) {
  return canEditBooking(r) ? btn("edit", "Edit booking", "", r.id) : "";
}
function followActions(r) {
  const open = active(r) || future(r);
  return (
    btn(
      "session",
      open ? "Follow session" : r.execution_id ? "View ASRUN" : "Booking history",
      "primary",
      r.id,
    ) + " " + editButton(r)
  );
}
function followInfo(r) {
  return targetTitle(r) + meta({
    UTC: utc(r.start),
    Owner: r.controller || r.owner,
    Seats: r.monitors + " of " + data.limits.monitors,
    Status: r.alert || stateOf(r),
  });
}
function followLinks(r) {
  if (!active(r) && !future(r))
    return btn("goto", r.execution_id ? "View ASRUN" : "Booking history", "primary", r.id);
  const full = r.monitors >= data.limits.monitors && !r.monitoring && active(r);
  const ctrl = can("controller") || (testing && can("developer", "engineer"));
  return `<div class="row">${link("monitor", r.id, "Monitor (read only)", "", full || !signed)}${link("executor", r.id, "Control", "primary", !ctrl)}${editButton(r)}</div>
 <p>${full ? "Monitoring full. " : ""}${ctrl ? "" : "Control requires permission. "}${signed ? "" : "DEMO · live actions disabled"}</p>`;
}
// Keep focus on the same control when a phase changes. Replace the action
// buttons only when their actual availability or destination changes.
function updateButtons(id, html) {
  const host = $(id);
  if (!host || host._html === html) return;
  const focused = host.contains(document.activeElement);
  host.innerHTML = host._html = html;
  if (focused) host.querySelector("a,button:not(:disabled)")?.focus({ preventScroll: true });
}
function refreshPanels() {
  refreshProcedureList();
  if (editing && $("booking")) {
    const latest = runBy(editing.id);
    if (!canEditBooking(latest) || latest.revision !== editing.revision) {
      editing = null;
      resetPreview();
      set("right", `<div class="row"><h2>Booking changed</h2>${btn("closeRight", "Close ×", "push")}</div>
        <p role="status">The session changed while you were editing. Select it again to see its current state.</p>`);
    }
  }
  const current = $("facts") && runBy($("facts").dataset.id);
  if (current) {
    set("facts", facts(current));
    updateButtons("followActions", followActions(current));
  }
  if (!$("modal").open) return;
  if ($("timelineDetails")) set("timelineDetails", timelineDetails());
  if ($("noticeItems")) updateButtons("noticeItems", noticeItems());
  const dialogRun = $("followInfo") && runBy($("followInfo").dataset.id);
  if (dialogRun) {
    set("followInfo", followInfo(dialogRun));
    updateButtons("followLinks", followLinks(dialogRun));
    if (!active(dialogRun) && !future(dialogRun)) textAt($("question"), "Session ended");
  }
}
function noticeItems() {
  const allowed = new Map(rows().map((r) => [r.id, r]));
  const events = signed
    ? (data.notices || []).filter((e) => allowed.has(e.booking))
    : rows()
        .filter((r) => r.alert)
        .map((r) => ({ booking: r.id, label: r.alert, at: r.start, read: true }));
  return (
    events
      .map((e) => {
        const r = allowed.get(e.booking);
        return `<div class="row">${btn("goto", r.satellite + " · " + r.procedure + " · " + e.label, "", r.id)}<small>${utc(e.at)} UTC</small>${e.read ? "Read" : btn("read", "Mark read", "", e.id)}</div>`;
      })
      .join("") || "<p>No current notices</p>"
  );
}
async function openSession(id) {
  const r = runBy(id);
  if (!r) return;
  returnFocus = document.activeElement;
  if (historyData?.booking.id === id && !$("left").hidden) {
    actions.closeLeft();
    selected = null;
    draw();
    return;
  }
  actions.closeLeft();
  selected = id;
  editing = null;
  clearProposal();
  draw();
  if (!active(r) && !future(r)) {
    $("right").hidden = true;
    const detail = signed
      ? await api("detail", { id })
      : {
          booking: r,
          events: [{ kind: "Sample", detail: r.state, at: r.start }],
          report: "DEMO · " + r.procedure,
        };
    if (selected === id) historyPanel(detail);
    return;
  }
  returnFocus = $("chart").querySelector(".bar.selected");
  returnFocus?.focus({ preventScroll: true });
  $("right").hidden = false;
  set(
    "right",
    `<div class="row">${btn("tree", "Select procedures", "primary")}${btn("closeRight", "Close ×", "push")}</div><div id="facts" data-id="${esc(id)}">${facts(r)}</div>
 <div id="followActions"></div>`,
  );
  updateButtons("followActions", followActions(r));
  dialog(
    "How do you want to follow this session?",
    `<div id="followInfo" data-id="${esc(id)}" aria-live="polite">${followInfo(r)}</div><div id="followLinks"></div>`,
  );
  updateButtons("followLinks", followLinks(r));
}
function edit(r) {
  if (!canEditBooking(r)) return;
  if ($("modal").open) actions.dismiss();
  sat = r.satellite;
  rev = r.source_revision;
  selected = r.id;
  editing = r;
  inspector();
}
actions.edit = (id) => edit(runBy(id));
function inspector() {
  const target = satBy(sat),
    p = revisionFor(),
    r = editing || {};
  $("right").hidden = false;
  if (innerWidth <= 1050) $("left").hidden = true;
  const allow =
    signed && p && target?.enabled && (testing ? can("developer", "engineer") : can("controller"));
  const at = r.start || now();
  // The scheduler fills this deadline when it is omitted. Recompute that default
  // when moving a session, while keeping an explicitly constrained end time.
  const autoEnd = r.auto_latest_end ?? r.latest_end === r.requested + r.tolerance + r.duration;
  const deadline = autoEnd ? null : r.latest_end;
  clearProposal();
  set(
    "right",
    `<div class="pin"><button id="choose" data-act="tree" class="primary wide">▱　Select procedures</button>
 <div class="row"><h2>${editing ? "Edit booking" : "Schedule procedure"}</h2>${btn("closeRight", "Close ×", "push")}</div>
 ${select("target", "Satellite", satOptions(), sat, editing || (testing && p?.sat !== "*") ? "disabled" : "")}
 <p>${esc(p ? p.folder + " / " + p.name + " · " + short(p.id) : "Choose a procedure to begin")} ${shared(sat)}</p>
 <div class="strip">${esc(testing ? "DSS ONLY · " + target?.test : target?.dss)}<strong id="modeBadge" class="push"></strong></div></div>
 <div class="scroll" id="booking">
 <div id="proposal" aria-live="polite"></div>
 <h3>Schedule · UTC</h3><div class="grid">
 ${select(
   "timing",
   "Booking time",
   [
     ["now", "Immediate"],
     ["at", "Absolute UTC"],
     ["delay", "Relative delay"],
   ],
   editing ? "at" : "now",
 )}
 ${select("executionMode", "Execution mode", [["automatic", "Automatic"], ["manual", "Manual"]],
     r.execution_mode || p?.mode, allow && p.mode === "automatic" ? "" : "disabled")}
 </div>
 <small id="modeNote" hidden>Starts paused. A controller must resume the procedure.</small>
 <div class="session-start">
 ${utcField("at", "Session start (UTC)", at)}
 ${btn("activeNow", "Active now", "", "", !allow)}
 </div>
 ${txt("delay", "Delay (min)", 5, "number", 'min="0" step="any"')}
 <div class="grid">
 ${txt("duration", "Duration (min)", (r.duration || 10 * minute) / minute, "number", 'min="0.017" step="any"')}
 <label>Requested end<output id="end"></output></label></div>
 <h3>Time window & priority</h3><div class="grid">
 ${txt("tolerance", "Tolerance (min)", (r.tolerance ?? 10 * minute) / minute, "number", 'min="0" step="any"')}
 ${txt("priority", "Priority (1 is highest)", r.priority || 50, "number", 'min="1" max="99"')}
 ${txt("earliest", "Earliest start", "", "text", "readonly")}${txt("latest", "Latest start", "", "text", "readonly")}
 ${utcField("latestEnd", "Latest end", deadline)}
 ${select(
   "after",
   "Predecessor",
   [
     ["", "None"],
     ...rows()
       .filter((v) => v.satellite === sat && v.id !== r.id)
       .map((v) => [v.id, v.procedure + " · " + stamp(v.start)]),
   ],
   r.after,
 )}</div>
 ${check("adjust", "Adjust within the time window", r.auto_adjust ?? true)}
 <h3>Resources</h3><div class="grid">${select("activity", "Activity", ["CMD", "RNG", "INFO"], r.type)}
 ${select("service", "DNM service", target?.service || [], r.service)}
 ${select("resource", "Unary resource", target?.resource || [], r.resource)}
 ${check("exclusive", "Exclusive resource", r.exclusive ?? true)}</div>
 ${check("resolve", "Resolve conflicts automatically", r.auto_adjust ?? true)}
 </div>
 <div class="pin bottom">${!allow ? "<small>" + (!signed ? "Sign in for live actions" : !p ? "Select a revision" : "Check permissions and satellite status") + "</small>" : ""}
 <div class="row">${btn("preview", "Preview", "", "", !allow && (signed || !p?.source))}
 ${btn("discardPreview", "Cancel")}
 <button data-act="commit" class="primary" id="commit" disabled>Confirm booking</button>${editing ? btn("cancel", "Cancel booking", "danger") : ""}</div></div>`,
  );
  let recheckTime = false;
  $("booking").oninput = (event) => {
    const timeInput = ["timing", "at", "delay"].includes(event.target.id);
    recheckTime = timeInput && allow && (recheckTime || !!pendingPreview || !!preview);
    if (event.target.id === "at") $("timing").value = "at";
    if (event.target.id === "timing" && $("timing").value === "at" && instant("at") <= now())
      $("at").value = iso(Math.ceil((now() + 5 * minute) / minute) * minute);
    resetPreview();
    showTime();
  };
  $("booking").onchange = (event) => {
    if (recheckTime && event.target.value && event.target.validity.valid)
      checkBooking(false).catch((error) => toast(error.message));
  };
  showTime();
  draw();
}
function bookingInstant(id, original) {
  // Preserve a saved booking's fractional seconds when only the mode is edited.
  const value = instant(id);
  return original && iso(value) === iso(original) ? original : value;
}
function startWindow(time, tolerance) {
  const keep = editing && time === editing.requested && tolerance === editing.tolerance;
  return {
    earliest_start: keep ? editing.earliest_start ?? null : null,
    latest_start: keep ? editing.latest_start ?? null : null,
  };
}
function showTime() {
  const mode = $("timing").value;
  $("delay").parentElement.hidden = mode !== "delay";
  const time = preview?.requested ?? (mode === "at" ? bookingInstant("at", editing?.start) :
    now() + (mode === "delay" ? Math.round(Number($("delay").value) * minute) : 0));
  if (mode !== "at" && $("at").value !== iso(time)) $("at").value = iso(time);
  const duration = Math.round(Number($("duration").value) * minute);
  const windowField = $("tolerance");
  if (mode === "now" && !windowField.disabled) {
    windowField.dataset.previous = windowField.value;
    windowField.value = "0";
    windowField.disabled = true;
  } else if (mode !== "now" && windowField.disabled) {
    windowField.value = windowField.dataset.previous;
    windowField.disabled = false;
  }
  const tolerance = Math.round(Number(windowField.value) * minute);
  const bounds = startWindow(time, tolerance);
  const end = bookingInstant("latestEnd", editing?.latest_end);
  const latest = Math.min(bounds.latest_start ?? time + tolerance, end ? end - duration : Infinity);
  $("earliest").value = time ? utc(preview?.earliest ?? bounds.earliest_start ?? time) : "";
  $("latest").value = time ? utc(preview?.latest ?? latest) : "";
  textAt($("end"), time ? utc(time + duration) : "—");
  const manual = $("executionMode").value === "manual";
  $("modeNote").hidden = !manual;
  textAt($("modeBadge"), rev ? (manual ? "Manual" : "Automatic") : "—");
  $("commit").classList.toggle("immediate", mode === "now");
  textAt($("commit"), mode === "now" ? (manual ? "Start paused" : "Start now") :
    editing ? "Save changes" : "Confirm booking");
}
actions.activeNow = () => {
  $("timing").value = "now";
  return checkBooking(false);
};
change.target = (_, el) => {
  sat = el.value;
  if (!testing) rev = null;
  inspector();
  refreshProcedureList();
};
function showTimeline() {
  const pane = $("procedurePreview");
  pane.hidden = true;
  pane.replaceChildren();
  $("timelineBoard").hidden = false;
}
function clearProposal() {
  pendingPreview = preview = null;
  showTimeline();
  $("right").classList.remove("reviewing");
  if ($("commit")) $("commit").disabled = true;
  set("proposal", "");
}
function resetPreview() {
  clearProposal();
  draw();
}
function showProcedure(p) {
  stopMotion();
  if (!$("left").hidden) actions.closeLeft();
  $("timelineBoard").hidden = true;
  $("right").classList.add("reviewing");
  $("procedurePreview").hidden = false;
  set(
    "procedurePreview",
    `<div class="preview-head row">
      <div><small>Procedure preview · Read-only</small><h2 id="previewTitle">${esc(p.name)}</h2>
      <p>${esc(sat)} · ${esc(p.folder)} · Revision <code title="${esc(p.id)}">${short(p.id)}</code></p></div>
      ${btn("showTimeline", "Back to timeline", "push")}
    </div>
    <pre id="previewSource" aria-label="SPELL procedure source" tabindex="0">${colors(p.source)}</pre>`,
  );
  $("previewSource").focus({ preventScroll: true });
}
actions.showTimeline = () => {
  showTimeline();
  if (!preview) $("right").classList.remove("reviewing");
  draw();
  $("timing").focus({ preventScroll: true });
};
// Discard an unconfirmed proposal. Only "Cancel booking" can withdraw a saved session.
actions.discardPreview = () => {
  editing = null;
  actions.closeRight();
};
function requestPlan() {
  const mode = $("timing").value;
  const num = (id) => Math.round(Number($(id).value) * minute);
  const time = mode === "at" ? bookingInstant("at", editing?.start) : mode === "delay" ? num("delay") : 0;
  const tolerance = mode === "now" ? 0 : num("tolerance");
  return {
    sat,
    revision_id: rev,
    key: crypto.randomUUID(),
    test: testing,
    ...(editing ? { id: editing.id, revision: editing.revision } : {}),
    plan: {
      mode,
      time,
      execution_mode: $("executionMode").value,
      duration: num("duration"),
      priority: Number($("priority").value),
      tolerance,
      ...startWindow(time, tolerance),
      latest_end: bookingInstant("latestEnd", editing?.latest_end),
      after: $("after").value || null,
      auto_adjust: $("adjust").checked && $("resolve").checked,
      exclusive: $("exclusive").checked,
      service: $("service").value,
      resource: $("resource").value,
      type: $("activity").value,
    },
  };
}
actions.preview = () => checkBooking(true);
async function checkBooking(withSource) {
  resetPreview();
  showTime();
  if (!signed) {
    if (withSource && revisionFor()?.source) showProcedure(revisionFor());
    return;
  }
  const payload = requestPlan();
  pendingPreview = payload;
  $("right").classList.add("reviewing");
  set("proposal", '<p role="status">Checking booking…</p>');
  let result, source;
  try {
    [result, source] = await Promise.all([
      api("preview", payload),
      withSource ? api("source", { id: payload.revision_id }) : null,
    ]);
  } catch (error) {
    if (pendingPreview !== payload) return;
    clearProposal();
    throw error;
  }
  if (pendingPreview !== payload) return;
  pendingPreview = null;
  if (withSource && (source?.id !== payload.revision_id || typeof source.source !== "string")) {
    clearProposal();
    throw Error("Procedure revision unavailable. Select the procedure again.");
  }
  preview = { ...result, payload, duration: payload.plan.duration };
  showTime();
  const c = result.conflict;
  set(
    "proposal",
    `<div class="${c ? "warn" : "strip"} block">${
      c
        ? `⚠ Conflict · ${esc(c.resource || c.rule)} ${c.start ? utc(c.start) + " – " + utc(c.end) : ""}`
        : `Requested ${utc(result.requested)}<br>Proposed ${utc(result.proposed)} · +${(result.proposed - result.requested) / minute} min<br>${result.adjustments.length} affected booking(s)`
    }
 ${c?.end || result.proposed > result.requested ? btn("shift", "Use next available time") : ""}</div>`,
  );
  $("commit").disabled = !!c;
  $("booking").scrollTop = 0;
  if (withSource) showProcedure(source);
  draw();
}
actions.shift = () => {
  $("at").value = iso(Math.ceil((preview.conflict?.end || preview.proposed) / 1000) * 1000);
  $("timing").value = "at";
  resetPreview();
  showTime();
};
actions.commit = async () => {
  if (!preview || preview.conflict) return;
  const request = { ...preview.payload, expected: preview.proposed };
  resetPreview();
  $("right").hidden = true;
  const form = $("booking");
  let result;
  try {
    result = await api("book", request);
    if (!result.id) throw Error("Schedule changed · preview again");
  } catch (error) {
    if ($("booking") === form) $("right").hidden = false;
    throw error;
  }
  toast("Booked " + result.procedure + " · " + utc(result.start) + " UTC");
  if ($("booking") === form) {
    editing = null;
    selected = result.id;
    if (!frozen()) {
      stopMotion();
      setWindow(result.start - span / 3, span);
    }
  }
  await synchronize();
  draw();
};
actions.cancel = () =>
  dialog("Cancel this booking?", targetTitle(editing) + btn("withdraw", "Cancel booking", "danger"));
actions.withdraw = async () => {
  await api("cancel", { sat, test: testing, id: editing.id, revision: editing.revision });
  actions.dismiss();
  actions.closeRight();
  editing = null;
  await synchronize();
};
function eventsTable(events) {
  return `<ol>${events
    .map((e) => {
      const value =
        e.kind === "Scheduled" && /^\d{13}$/.test(e.detail) ? utc(Number(e.detail)) + " UTC" : e.detail;
      return `<li><time>${stamp(e.at)}</time> <b>${esc(e.kind)}</b> ${esc(value)} <small>${esc(e.actor)}</small></li>`;
    })
    .join("")}</ol>`;
}
// Native ASRUN rows include execution trace entries between Display calls.
// Extract their text for reading while retaining the original audit record.
function procedureOutput(report) {
  const messages = [];
  for (const line of (report || "").split(/\r?\n/)) {
    const fields = line.split("\t");
    // SCOPE_PROC is 1. The Executor also emits prompt options under SCOPE_PROMPT.
    if (fields[2] === "DISPLAY" && fields.length >= 7 && fields.at(-1) === "1")
      messages.push(fields.slice(5, -1).join("\t").replaceAll("%C%", "\n"));
  }
  if (!messages.length) return "";
  return `<section class="procedure-output"><h3>Procedure output</h3>
    <pre tabindex="0" aria-label="Procedure output">${esc(messages.join("\n"))}</pre></section>`;
}
function historyPanel(detail) {
  clearInterval(replayTimer);
  historyData = detail;
  const r = detail.booking;
  const gap = detail.history_size != null && detail.history_size !== detail.events.length;
  left(`<h3>${r.execution_id ? "ASRUN · Replay" : "Booking history"}</h3>${facts(r)}
 ${detail.observations?.length ? link("monitor", r.id, "Replay telemetry · " + detail.observations.length + " observations", "primary") : ""}
 ${procedureOutput(detail.report)}
 ${gap ? '<p role="alert" class="warn">Recording gap · Only ' + detail.events.length + " of " + detail.history_size + " events available</p>" : ""}
 <div class="row">${btn("play", "Play")}${btn("stop", "Pause")}${btn("step", "Step")}${select("speed", "Speed", ["1", "2", "4"])}</div>
 <label>Seek by event<input id="seek" type="range" min="0" max="${detail.events.length}" value="${detail.events.length}"></label>
 <div id="replay"></div>
 <details><summary>Commands & receipts</summary>${json(detail.commands || [])}</details>
 ${r.execution_id ? `<details open><summary>Native ASRUN</summary><pre>${esc(detail.report || "No native record · gap")}</pre></details>` : "<p>No execution was started.</p>"}`);
  replay();
}
function replay() {
  set("replay", eventsTable(historyData.events.slice(0, +$("seek").value)));
}
input.seek = replay;
actions.step = () => {
  const s = $("seek");
  if (+s.value >= +s.max) clearInterval(replayTimer);
  else s.stepUp();
  replay();
};
actions.stop = () => clearInterval(replayTimer);
actions.play = () => {
  actions.stop();
  if ($("seek").value === $("seek").max) $("seek").value = 0;
  replayTimer = setInterval(actions.step, 1000 / +$("speed").value);
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("modal").open && $("left")) {
    if (!$("procedurePreview").hidden) actions.discardPreview();
    else if (!$("left").hidden) actions.closeLeft();
    else actions.closeRight();
  }
});
pages.timeline = pages["test-timeline"] = {
  mount: timeline,
  flush: () => flushControls(true),
  live: liveTimeline,
  tick: tickTimeline,
  refresh() {
    if (
      satOptions().join() !==
      Array.from($("lane").options)
        .slice(1)
        .map((o) => o.value)
        .join()
    ) {
      const old = $("lane").value;
      $("lane").innerHTML = ["All", ...satOptions()].map((v) => `<option>${esc(v)}</option>`).join("");
      $("lane").value = satBy(old) ? old : "All";
      if ($("target") && !editing)
        $("target").innerHTML = satOptions()
          .map((v) => `<option ${v === sat ? "selected" : ""}>${esc(v)}</option>`)
          .join("");
    }
    syncTimelinePreferences();
    draw();
    refreshPanels();
  },
};
