// Only included in the static Pages build. All content is local to this tab.
if (!publicDemo || !fileMode) throw Error("A standalone demo document is required");

data.registry = {
  user: [
    {id: "operator", roles: ["controller"], satellites: ["SAT-A", "SAT-B"], enabled: true},
    {id: "engineer", roles: ["engineer", "developer"], satellites: ["SAT-B"], enabled: true},
    {id: "observer", roles: ["monitor"], satellites: ["SAT-A"], enabled: true},
  ],
  role: [{ id: "review", label: "Procedure reviewers", grants: ["engineer", "monitor"], version: 1 }],
  simulator: data.satellites.flatMap(({dss, test}) => [dss, test].map(id => ({
    id, label: "Sample simulator", enabled: true, endpoint: "Browser only",
  }))),
};

const destinations = [
  ["timeline", "Timeline", "Drag the schedule to explore both satellites, then open a session.", "M3 5h18M3 12h18M3 19h18M7 3v4M15 10v4M10 17v4"],
  ["development", "SPELL Development", "Browse example procedures and try the editor with a local draft.", "M7 6l-5 6 5 6m10-12 5 6-5 6M14 3l-4 18"],
  ["dss", "DSS", "Follow sample telemetry as it changes and inspect a command receipt.", "M2 12h5l3-8 4 16 3-8h5"],
  ["executor", "SPELL Executor", "Step through a pointing exercise and inspect the telemetry pins.", "M5 3v18l15-9z"],
  ["monitor", "Monitor", "Watch the same procedure and read its telemetry without taking control.", "M2 12Q12-3 22 12 12 27 2 12ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0"],
  ["admin", "Administration", "Explore roles, satellite configuration and timeline styles.", "M4 6h16M4 12h16M4 18h16M8 4v4M16 10v4M10 16v4"],
];

pages[""] = {
  mount() {
    document.title = "SPELL portal · OpenBEXI live demo";
    set("main", `<section class="launchpad">
      <p class="category">OPENBEXI &nbsp; / &nbsp; SPELL v0.8</p>
      <h1> SPELL portal </h1>
      <p class="intro">Explore a satellite operations workspace with two simulated satellites and ${data.revisions.length} example procedures. Start with the timeline or open any workspace below.</p>
      <div class="demo-grid">
        ${destinations.map(([route, title, description, icon]) => `
          <a href="?page=${route}">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icon}"/></svg>
            <strong>${title} <span aria-hidden="true">→</span></strong>
            <span>${description}</span>
          </a>`).join("")}
      </div>
      <footer>Sample data only. No sign-in required. Drafts stay in this browser.
        <a href="https://github.com/arcazj/openbexi_ide/blob/main/docs/SPELL_PORTAL_SIMULATION.md">Run the local simulator</a>
      </footer>
    </section>`);
  },
};

// Keep sample frames distinct from native execution and real device data.
function showSampleDSS() {
  const { sat, test } = destination();
  const tick = Math.floor(Date.now() / 1000) % 86400;
  const phase = tick / 5 + (sat === "SAT-B" ? 2 : 0) + Number(test);
  const values = [28 + Math.sin(phase) * 0.37, 1.2 + Math.cos(phase) * 0.15, 21 + Math.sin(phase / 3)];
  displayDSS({
    destination: sat + (test ? " · TEST" : "") + " · DEMO",
    sampled_at: now(),
    state: {
      scenario_id: "GENERIC", automatic_clock: true, running: true, simulation_time_ns: tick * 1e9,
      epoch: "BROWSER", tick, revision: tick,
      telemetry: demoDictionary().database.telemetry.map(({ item_id }, i) => ({
        item_id, engineering: { value: Number(values[i].toFixed(2)) }, unit: ["V", "A", "°C"][i], quality: "DEMO",
      })),
    },
    commands: ["CMD2", "CMD1"].map((command, i) => ({
      command, sat, id: "sample-" + (2 - i), at: now() - ((tick % 30) + 30 * i) * 1000,
      proc: "commissioning", booking: "demo-0", execution: "demo-run-0", result: "DEMO",
      receipt: JSON.stringify({ command, satellite: sat, source: "Illustrative receipt", simulated: true }),
    })),
  });
}

// Play the illustrative first leg of the bundled maneuver. No procedure
// source is evaluated and no clock or command is sent to a simulator.
function replaySample() {
  const run = runBy("demo-1");
  const source = revBy(run.source_revision).source;
  const lineOf = (part) => source.split("\n").findIndex((s) => s.includes(part)) + 1;
  const checks = [
    ["TM.AOCS.PROGRESS", ">=", 80, "%", 0, 15, (i) => Math.round(100 * i / 18)],
    ["TM.AOCS.ERROR", "<=", 0.1, "°", 15, 19, (i) => Math.max(0, 18 - i)],
    ["TM.AOCS.STATUS", "==", "LOCKED", "", 19, 22, (i) => i < 20 ? "SETTLING" : "LOCKED"],
  ];
  const reads = observations.filter((t) => t.comparison === "read");
  let tick = 5, playing = !control;
  const render = () => {
    const done = tick === 22;
    const phase = done ? "PROMPT" : playing ? "RUNNING" : "PAUSED";
    const traces = checks.filter((x) => x[4] <= tick).map(([channel, comparison, expected, unit, first, last, value]) => {
      const samples = Array.from({length: Math.min(tick, last) - first + 1}, (_, j) => {
        const second = first + j;
        const fraction = Math.min(second / 18, 1);
        return {
          at: run.start + second * 1000, value: value(second), quality: "Demo",
          phase: second < 18 ? "SLEWING" : second < 20 ? "SETTLING" : "LOCKED",
          progress: Math.round(100 * fraction), angle: Math.round(350 * fraction) / 10, target: 35,
        };
      });
      const stable = comparison === "==" ? 3 : comparison === "<=" ? 2 : 1;
      const consecutive = Math.max(0, Math.min(stable, tick - last + stable));
      return {channel, line: lineOf(channel), comparison, expected, unit, samples,
        stable, consecutive, count: samples.length, started: samples[0].at,
        status: tick < last ? "Waiting" : "Matched"};
    });
    set("info", facts({...run, phase, alert: null, reason: "Sample replay"}, false));
    set("status", `<h2>${phase} · Sample replay · ${tick} s</h2>`);
    set("controls", control ? `<div class="row">
      ${btn("sampleRun", done ? "Replay" : playing ? "Pause example" : "Run example", "primary")}
      ${btn("sampleStep", "Step one second", "", "", playing || done)}
      ${btn("sampleReset", "Reset")}</div>` : "");
    set("events", done ? "The example ends at the return prompt." : "Following the first leg of maneuver_checkout.");
    drawSource(source, "demo:" + lineOf("if Prompt"), [...reads, ...traces]);
  };
  actions.sampleRun = () => { if (tick === 22) tick = 0; playing = !playing; render(); };
  actions.sampleStep = () => { tick = Math.min(22, tick + 1); render(); };
  actions.sampleReset = () => { playing = false; tick = 0; render(); };
  render();
  setInterval(() => {
    if (!playing || document.hidden) return;
    tick = (tick + 1) % 23;
    if (control && tick === 22) playing = false;
    render();
  }, 1000);
}

window.addEventListener("DOMContentLoaded", () => {
  if (page === "executor" || page === "monitor") replaySample();
  if (page === "dss") {
    showSampleDSS();
    setInterval(() => { if (!document.hidden) showSampleDSS(); }, 1000);
  }
});
