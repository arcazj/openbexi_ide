"use strict";

// Included only by build_spell_demo.py. Return fixtures to the normal portal
// views. Never evaluate source, forward requests or store submitted credentials.
(() => {
  if (!publicDemo || !fileMode) throw Error("A static demo document is required");

  const account = "openbexi";
  const hint = "Demo only · Use openbexi for both login and password. Changes stay in this browser.";
  const session = "sample.schedule";
  const base = samples();
  const { satellites, revisions } = base;
  const user = { id: account, roles: ["admin"], satellites: satellites.map(s => s.id), enabled: true };
  const registry = {
    user: [user,
      { id: "operator", roles: ["controller"], satellites: user.satellites, enabled: true },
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

  function schedule() {
    const rows = samples().bookings;
    // One example starts paused for stepping, another is already playing.
    const playing = rows.find(row => row.id === "demo-4");
    playing.start = Date.now() - 2 * minute;
    playing.end = playing.start + playing.duration;
    playing.state = "Running";
    for (const row of rows) {
      row.owner = account;
      row.requested = row.start;
      row.step = row.id === "demo-1" ? 5 : 0;
      row.since = row.phase === "PAUSED" ? null : row.start;
    }
    return rows;
  }

  // A short, repeating playhead shared by the Timeline, Control and Monitor tabs.
  function frame(row, time) {
    if (["FINISHED", "ABORTED"].includes(row.state) || row.start > time) return row;
    const elapsed = row.since == null ? 0 : Math.floor((time - row.since) / 1500);
    const step = row.step + elapsed;
    const lines = source(row.source_revision).source.trimEnd().split("\n");
    const offset = row.id === "demo-1" ? lines.findIndex(s => s.includes("TM.AOCS.PROGRESS")) - 5 : 0;
    const line = 1 + (step + offset) % lines.length;
    return { ...row, step, state: "Running", phase: row.since == null ? "PAUSED" : "RUNNING",
      alert: row.since == null ? "Resume required" : null, connected: true, controller: account,
      line: "sample:" + line, execution_id: "sample-" + row.id, actual_start: row.start };
  }

  function detail(booking) {
    const text = source(booking.source_revision).source;
    const observations = [];
    if (booking.id === "demo-1") {
      const channel = "TM.AOCS.PROGRESS";
      const line = text.split("\n").findIndex(s => s.includes(channel)) + 1;
      const samples = Array.from({ length: 1 + booking.step % 21 }, (_, i) => ({
        at: booking.start + 1500 * i, value: i * 5, progress: i * 5, quality: "Demo",
        angle: i * 1.75, target: 35, phase: i < 20 ? "SLEWING" : "LOCKED",
      }));
      observations.push({ channel, line, comparison: ">=", expected: 80, unit: "%",
        samples, count: samples.length, started: booking.start, stable: 1,
        consecutive: Number(samples.length > 16), status: samples.length > 16 ? "Matched" : "Sample" });
    }
    return { booking, source: text, observations, commands: [],
      report: "DEMO · " + booking.procedure + " · " + stateOf(booking) + " · Illustrative playback",
      events: [{ at: booking.start, kind: "Sample", detail: booking.procedure, actor: account }] };
  }

  function dss(payload) {
    const tick = Math.floor(Date.now() / 1000);
    const phase = tick / 5 + satellites.findIndex(s => s.id === payload.sat) + Number(payload.test);
    const values = [28 + Math.sin(phase) * 0.37, 1.2 + Math.cos(phase) * 0.15, 21 + Math.sin(phase / 3)];
    const destination = target(payload);
    return {
      destination, satellite: payload.sat, sampled_at: Date.now(),
      state: {
        scenario_id: "GENERIC", automatic_clock: true, running: true, simulation_time_ns: tick % 86400 * 1e9,
        epoch: destination, tick, revision: tick,
        telemetry: demoDictionary().database.telemetry.map(({ item_id }, i) => ({
          item_id, engineering: { value: Number(values[i].toFixed(2)) }, unit: ["V", "A", "°C"][i], quality: "DEMO",
        })),
      },
      commands: ["CMD2", "CMD1"].map((command, i) => ({
        command, sat: payload.sat, dss: destination, id: "sample-" + i, at: (tick - tick % 30 - i * 30) * 1000,
        proc: "commissioning", booking: "demo-0", execution: "demo-run-0", result: "DEMO",
        receipt: JSON.stringify({ command, satellite: payload.sat, simulated: true }),
      })),
    };
  }

  function request(name, p) {
    const clock = Date.now();
    if (name === "login") {
      if (p.login !== account || p.password !== account) throw Error(hint);
      putLocal(session, schedule());
      return;
    }
    if (name === "logout") return putLocal(session, null);
    const rows = getLocal(session, null);
    if (!rows) {
      if (name === "state") return { clock };
      throw Error(hint);
    }
    if (name === "state") return {
      ...base, ...preferences(), user, builtinAdmin: account, registry, clock,
      bookings: rows.map(row => frame(row, clock)), slots: [{ busy: true }, { busy: false }],
    };
    if (name === "dss") return dss(p);
    if (name === "dss_database") return { ...demoDictionary(), destination: target(p) };
    if (name === "source") return source(p.id);

    const row = rows.find(b => b.id === p.id);
    if (name === "preview" || name === "book") {
      const { plan } = p;
      const start = p.expected ?? (plan.mode === "at" ? plan.time : clock + plan.time);
      if (!start || !Number.isFinite(start) || !(plan.duration > 0)) throw Error("Check start time and duration");
      if (name === "preview") return { requested: start, proposed: start, adjustments: [] };
      const booking = {
        ...plan, id: p.id || p.key, source_revision: p.revision_id, procedure: source(p.revision_id).name,
        satellite: p.sat, destination: target(p), test: p.test, owner: account, monitors: 0,
        start, requested: start, end: start + plan.duration, state: "Booked",
        step: 0, since: plan.execution_mode === "manual" ? null : start,
      };
      if (row) Object.assign(row, booking);
      else rows.push(booking);
      putLocal(session, rows);
      return booking;
    }
    if (name === "cancel" && row?.start > clock) return putLocal(session, rows.filter(b => b !== row));
    if (name === "detail" && row) return detail(frame(row, clock));
    if (name === "operate" && row) {
      const current = frame(row, clock);
      if (["bind", "monitor", "disconnect", "leave"].includes(p.op)) return current;
      if (["run", "step", "pause", "abort"].includes(p.op)) {
        row.step = current.step + Number(p.op === "step");
        row.since = p.op === "run" ? clock : null;
        if (p.op === "abort") Object.assign(row, { state: "ABORTED", phase: "", alert: null, end: clock });
        putLocal(session, rows);
        return frame(row, clock);
      }
    }
    throw Error("Available in the full installation");
  }

  window.spellDemo = { hint, preferences, request };
})();
