// node --test tests/test_spell_playback.cjs
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function load(file, binding) {
  return vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, "..", file), "utf8") + "\n" + binding);
}
const playback = load("scripts/spell_demo/playback.js", "demoPlayback");
const catalog = load("src/openbexi_portal/web/catalog.js", "bundledProcedures");
const start = Date.UTC(2026, 11, 13, 12);
function session(name, manual = false) {
  const row = { id: "example", procedure: name, satellite: "SAT-A", destination: "demo-0", owner: "Flight-01",
    start, end: start + 600000, marks: [{ at: start, step: 0, play: !manual, action: "Start" }] };
  const frames = playback.script(catalog.find(p => p.name === name));
  return {
    at: seconds => playback.replay(row, frames, start + seconds * 1000),
    do: (seconds, op, answer) => playback.operate(row, frames, start + seconds * 1000, op, answer),
  };
}

test("a manual booking waits, steps and resumes without replaying a receipt", () => {
  const s = session("payload_enable", true);
  assert.equal(s.at(-1).booking.state, "Booked");
  assert.equal(s.at(40).booking.phase, "PAUSED");
  assert.equal(s.at(40).commands.length, 0);
  s.do(40, "step");
  s.do(65, "run");
  s.do(65.5, "pause");
  s.do(75, "run");
  const detail = s.at(80);
  assert.equal(detail.booking.state, "FINISHED");
  assert.equal(detail.commands.length, 1);
  assert.equal(detail.commands[0].at, start + 40000);
  assert.equal(detail.booking.actual_end, start + 77000);
});

for (const answer of ["Yes", "No"]) {
  test("pointing waits for " + answer + " even after a long absence", () => {
    const s = session("maneuver_checkout");
    s.do(8, "pause");
    assert.equal(s.at(80).tm["TM.AOCS.PROGRESS"], 28);
    s.do(80, "step");
    assert.equal(s.at(81).tm["TM.AOCS.PROGRESS"], 33);
    s.do(82, "run");
    const waiting = s.at(600);
    assert.equal(waiting.booking.phase, "PROMPT");
    assert.equal(waiting.commands.length, 1);
    assert.equal(waiting.observations.at(-1).consecutive, 3);
    assert.throws(() => s.do(600, "run"));
    s.do(600, "answer", answer === "Yes" ? "0" : "1");
    const result = s.at(660);
    assert.equal(result.booking.state, "FINISHED");
    assert.match(result.report, new RegExp("Answered " + answer));
    assert.equal(result.tm["TM.AOCS.ANGLE"], answer === "Yes" ? 0 : 35);
    assert.equal(result.commands.length, answer === "Yes" ? 2 : 1);
    if (answer === "Yes") assert.equal(result.commands[1].at, start + 600000);
    assert.throws(() => s.do(660, "answer", "0"));
  });
}

test("recovery requires acknowledgment and resume without resending the slew", () => {
  const s = session("lock_recovery");
  assert.equal(s.at(90).booking.phase, "FAULT");
  assert.throws(() => s.do(90, "run"));
  s.do(90, "ack");
  assert.equal(s.at(100).booking.phase, "PAUSED");
  s.do(100, "run");
  assert.equal(s.at(120).booking.phase, "FINISHED");
  assert.equal(s.at(120).commands.length, 1);
  assert.equal(s.at(120).observations.find(t => t.line === 7).status, "Timeout");
});

test("abort is final, even during an operator prompt", () => {
  const s = session("commissioning");
  assert.equal(s.at(60).booking.phase, "PROMPT");
  s.do(60, "abort");
  assert.equal(s.at(86400).booking.state, "ABORTED");
  assert.throws(() => s.do(61, "answer", "0"));
});

test("a manual checkout waits before asking for confirmation", () => {
  const s = session("commissioning", true);
  assert.equal(s.at(30).booking.phase, "PAUSED");
  s.do(30, "run");
  assert.equal(s.at(32).booking.phase, "PROMPT");
  s.do(40, "answer", "1");
  assert.equal(s.at(60).booking.state, "FAILED");
});

test("survey shows separate telemetry visits and restores payload state", () => {
  const result = session("survey_sweep").at(180);
  assert.equal(result.observations.filter(t => t.line === 10).length, 3);
  assert.equal(result.tm["TM.PAYLOAD.ENABLED"], false);
  assert.equal(result.tm["TM.AOCS.ANGLE"], 0);
  assert.equal(new Set(result.commands.map(c => c.id)).size, 10);
});

test("all bundled examples have valid highlights and bounded playback", () => {
  assert(catalog.length >= 51);
  for (const p of catalog) {
    const frames = playback.script(p);
    const lines = p.source.split("\n");
    assert(frames.length > 0 && frames.length < 100, p.name);
    for (const f of frames) {
      assert(lines[f.line - 1]?.trim(), p.name);
      if (f.channel) assert(lines[f.line - 1].includes(f.channel), p.name);
      if (f.command) assert(lines[f.line - 1].includes(f.command === "SLEW" ? "Slew" : f.command), p.name);
    }
  }
  const opaque = playback.script({ name: "other", source: "raise Exception('never evaluate')" });
  assert.equal(opaque[0].activity, "Source walkthrough");
});
