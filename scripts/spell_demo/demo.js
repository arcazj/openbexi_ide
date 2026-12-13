"use strict";

// Static build only. The browser stores the schedule and controller choices.
// All workspaces derive their views from these same records and the same clock.
(() => {
  if (!publicDemo || !fileMode) throw Error("A static demo document is required");

  const playback = demoPlayback;
  const key = "controller.schedule.v1";
  const base = samples();
  const { satellites, revisions } = base;
  satellites.push({ ...satellites[0], id: "SAT-C", dss: "demo-2", test: "test-demo-2" });
  const user = { id: "Flight-01", roles: ["controller"], satellites: satellites.map(s => s.id), enabled: true };
  const registry = {
    user: [user,
      { id: "engineer", roles: ["engineer", "developer"], satellites: ["SAT-B"], enabled: true },
      { id: "observer", roles: ["monitor"], satellites: ["SAT-A"], enabled: true },
    ],
    role: [{ id: "review", label: "Procedure reviewers", grants: ["engineer", "monitor"], version: 1 }],
    simulator: satellites.flatMap(({ dss, test }) => [dss, test].map(id => ({
      id, label: "Sample simulator", enabled: true, endpoint: "Browser only",
    }))),
  };
  const preferences = () => {
    const prefs = demoPrefs();
    return { ...prefs, timeline: { style: prefs.style || "classic", version: prefs.preferenceVersion || 0 } };
  };
  const source = id => revisions.find(p => p.id === id);
  const target = ({ sat, test }) => satellites.find(s => s.id === sat)[test ? "test" : "dss"];
  const scripts = new Map();
  function frames(row) {
    const id = row.source_revision;
    if (!scripts.has(id)) scripts.set(id, playback.script(source(id)));
    return scripts.get(id);
  }
  function dispatch(row) {
    const manual = row.execution_mode === "manual";
    return { ...row, requested: row.start, end: row.start + row.duration, owner: user.id, monitors: 0,
      marks: [{ at: row.start, step: 0, play: !manual, action: manual ? "Manual start" : "Automatic start" }] };
  }
  function fresh() {
    const created = Date.now();
    const entries = [
      ["SAT-A", "payload_enable", -63], ["SAT-A", "maneuver_checkout", -3],
      ["SAT-A", "payload_enable", 34], ["SAT-A", "pass_report", 74],
      ["SAT-B", "survey_sweep", -1], ["SAT-B", "status_check", 12],
      ["SAT-B", "payload_enable", 65], ["SAT-C", "pass_report", -44],
      ["SAT-C", "lock_recovery", -2], ["SAT-C", "commissioning", 30],
    ];
    const rows = entries.map(([sat, name, offset], i) => {
      const p = revisions.find(r => r.name === name);
      return dispatch({ id: "demo-" + i, procedure: name, source_revision: p.id, satellite: sat,
        destination: target({ sat }), test: false, execution_mode: p.mode, type: name === "pass_report" ? "INFO" : "CMD",
        start: created + offset * minute, duration: 10 * minute, tolerance: 5 * minute,
        service: i === 4 ? "Antenna-2" : "Antenna-1", resource: "Receiver-A", revision: 1 });
    });
    const pointing = rows.find(b => b.procedure === "maneuver_checkout");
    playback.operate(pointing, frames(pointing), pointing.start + 8000, "pause");
    const survey = rows.find(b => b.procedure === "survey_sweep");
    playback.operate(survey, frames(survey), created - 5000, "run");
    return { created, rows, read: [] };
  }

  function mission() {
    const value = getLocal(key, null);
    if (value) return value;
    const initial = fresh();
    putLocal(key, initial);
    return initial;
  }
  function database(destination) {
    const fixture = demoDictionary();
    fixture.database.commands.push({ name: "SLEW", alias: "", description: "Point to a simulated angle" });
    fixture.database.telemetry.push(...Object.keys(playback.units).map(item_id =>
      ({ item_id, alias: "", description: "Sample spacecraft telemetry", low: null, high: null })));
    return { ...fixture, destination };
  }
  function dss(rows, p, clock) {
    const destination = target(p);
    const samples = rows.filter(r => r.destination === destination && r.start <= clock)
      .map(r => playback.replay(r, frames(r), clock))
      .sort((a, b) => b.booking.start - a.booking.start);
    const commands = samples.flatMap(s => s.commands).sort((a, b) => b.at - a.at);
    const tick = Math.floor(clock / 1000);
    const phase = tick / 5 + user.satellites.indexOf(p.sat);
    const pointing = samples.find(s => s.observations.some(t => t.channel.startsWith("TM.AOCS.")));
    const values = { ...playback.baseline, ...pointing?.tm };
    const power = commands.find(c => ["CMD1", "CMD2"].includes(c.command));
    values["TM.PAYLOAD.ENABLED"] = power?.command === "CMD1";
    const moving = values["TM.AOCS.STATUS"] === "SLEWING";
    const parameter = (item_id, value, unit) => ({ item_id, engineering: { value }, unit, quality: "GOOD" });
    const telemetry = [
      parameter("POWER.BUS_VOLTAGE", +(28 + 0.2 * Math.sin(phase) - (moving ? 0.12 : 0)).toFixed(2), "V"),
      parameter("POWER.CURRENT", +(1.2 + 0.08 * Math.cos(phase) + (moving ? 0.7 : 0)).toFixed(2), "A"),
      parameter("THERMAL.TEMP", +(21 + Math.sin(phase / 3)).toFixed(2), "°C"),
      ...Object.entries(values).map(([name, value]) => parameter(name, value, playback.units[name])),
    ];
    return { destination, satellite: p.sat, commands, sampled_at: clock,
      state: { scenario_id: "GENERIC", automatic_clock: true, running: true, simulation_time_ns: tick % 86400 * 1e9,
        epoch: destination, tick, revision: tick, telemetry } };
  }

  function request(name, p) {
    const schedule = mission(), { rows } = schedule;
    const clock = Date.now();
    if (name === "state") {
      const bookings = rows.map(r => playback.snapshot(r, frames(r), clock));
      const notices = bookings.flatMap((b, i) => {
        if (!b.alert) return [];
        const id = i + 1;
        return [{ id, label: b.alert, booking: b.id, at: b.start, read: schedule.read.includes(b.id + ":" + b.serial) }];
      });
      const busy = bookings.filter(active).length;
      const slots = Array.from({ length: 6 }, (_, i) => ({ busy: i < busy }));
      return { ...base, ...preferences(), user, registry, clock, bookings, slots, notices };
    }
    if (name === "dss") return dss(rows, p, clock);
    if (name === "dss_database") return database(target(p));
    if (name === "source") return source(p.id);
    if (name === "read_notice") {
      const entry = rows.find(r => r.id === p.booking);
      if (entry) schedule.read.push(entry.id + ":" + entry.marks.length);
      return putLocal(key, schedule);
    }
    const row = rows.find(b => b.id === p.id);
    if (name === "preview" || name === "book") {
      const { plan } = p;
      const start = plan.mode === "now" ? clock : p.expected ?? (plan.mode === "at" ? plan.time : clock + plan.time);
      if (!Number.isFinite(start) || !Number.isFinite(plan.duration) || plan.duration <= 0 || start < clock - 1000)
        throw Error("Choose a future time or Start now and check the duration.");
      if (p.id && (!row || row.start <= clock || row.revision !== p.revision))
        throw Error("Booking changed or started. Select it again.");
      if (name === "preview") return { requested: start, proposed: start, adjustments: [] };
      const booking = dispatch({ ...plan, id: p.id || p.key, source_revision: p.revision_id,
        procedure: source(p.revision_id).name, satellite: p.sat, destination: target(p), test: p.test,
        start, revision: (row?.revision || 0) + 1 });
      if (row) Object.assign(row, booking);
      else rows.push(booking);
      putLocal(key, schedule);
      return booking;
    }
    if (name === "cancel" && row?.start > clock && row.revision === p.revision) {
      schedule.rows = rows.filter(b => b !== row);
      return putLocal(key, schedule);
    }
    if (name === "detail" && row)
      return { ...playback.replay(row, frames(row), clock), source: source(row.source_revision).source };
    if (name === "operate" && row) {
      const current = playback.snapshot(row, frames(row), clock);
      if (["bind", "monitor", "disconnect", "leave"].includes(p.op)) return current;
      if (page !== "executor" || !active(current) || p.serial !== current.serial)
        throw Error("Open Control from the current timeline session.");
      playback.operate(row, frames(row), clock, p.op, p.answer);
      putLocal(key, schedule);
      return playback.snapshot(row, frames(row), clock);
    }
    throw Error("Available in the full installation");
  }

  function reloadMission() {
    // Rebuild session-specific panels. Leave the editor and its unsaved text in place.
    if (["timeline", "test-timeline", "executor", "monitor", "dss"].includes(page)) location.reload();
    else refreshPage();
  }
  actions.resetDemo = () => dialog("Reset the demo?",
    "<p>Restore the sample sessions and command history in all demo tabs. Saved drafts and display preferences stay on this device.</p>" +
    btn("restoreSamples", "Restore sample sessions", "primary"));
  actions.restoreSamples = () => {
    putLocal(key, fresh());
    actions.dismiss();
    reloadMission();
  };
  window.addEventListener("storage", event => {
    if (event.key !== localKey(key)) return;
    if (JSON.parse(event.oldValue)?.created !== JSON.parse(event.newValue)?.created) reloadMission();
    else refreshPage();
  });
  window.spellDemo = { preferences, request };
})();
