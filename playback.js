"use strict";

// One scripted frame per second. The frames are descriptions for the existing
// portal views. No procedure text is executed or sent to a service.
const demoPlayback = (() => {
  const round = value => Math.round(value * 100) / 100;
  const angle = "TM.AOCS.ANGLE", progress = "TM.AOCS.PROGRESS", status = "TM.AOCS.STATUS";
  const payload = "TM.PAYLOAD.ENABLED";
  const units = {
    [angle]: "°", [progress]: "%", [status]: "", "TM.AOCS.ERROR": "°",
    "TM.AOCS.RATE": "°/s", [payload]: "", "TM.POWER.SAFE_MODE": "", "TM.POWER.BATTERY_ENERGY": "Wh",
  };
  const baseline = {
    [angle]: 0, [progress]: 100, [status]: "LOCKED", "TM.AOCS.ERROR": 0,
    "TM.AOCS.RATE": 0, [payload]: false, "TM.POWER.SAFE_MODE": false, "TM.POWER.BATTERY_ENERGY": 84,
  };

  function script(procedure) {
    const frames = [];
    let tm = baseline;
    function frame(line, activity, extra = {}) {
      frames.push({ line, activity, tm, ...extra });
    }
    function read(line, channel) {
      frame(line, "Read " + channel, { channel, comparison: "read" });
    }
    function check(line, channel, expected, comparison = "==", stable = 1) {
      frame(line, "Check " + channel, { channel, expected, comparison, stable });
    }
    function switchPayload(line, enabled) {
      tm = { ...tm, [payload]: enabled };
      frame(line, enabled ? "Enable payload" : "Disable payload", { command: enabled ? "CMD1" : "CMD2" });
    }
    function slew(line, target, seconds, wait) {
      const from = tm[angle];
      for (let t = 0; t <= seconds + 3; t++) {
        const fraction = Math.min(t / seconds, 1);
        const position = round(from + (target - from) * fraction);
        tm = { ...tm, [angle]: position, [progress]: Math.round(100 * fraction),
          [status]: t < seconds ? "SLEWING" : t === seconds ? "SETTLING" : "LOCKED",
          "TM.AOCS.ERROR": round(Math.abs(target - position)),
          "TM.AOCS.RATE": t < seconds ? round((target - from) / seconds) : 0 };
        if (!t) frame(line, "Point to " + target + "°", { command: "SLEW", target, seconds });
        else wait(t);
        frames.at(-1).target = target;
      }
    }
    switch (procedure.name) {
      case "maneuver_checkout":
        read(7, "TM.POWER.SAFE_MODE");
        read(9, angle);
        frame(10, "Calculate pointing offset");
        slew(11, 35, 18, t => {
          if (t <= 15) check(12, progress, 80, ">=");
          else if (t <= 19) check(13, "TM.AOCS.ERROR", 0.1, "<=", 2);
          else check(14, status, "LOCKED", "==", 3);
        });
        // Keep a third consecutive status sample before the operator prompt.
        check(14, status, "LOCKED", "==", 3);
        frame(16, "Await controller decision", { prompt: "Return to the initial pointing angle?" });
        slew(17, 0, 12, () => check(18, status, "LOCKED", "==", 3));
        read(19, angle);
        break;
      case "survey_sweep":
        read(4, payload);
        read(5, angle);
        read(6, "TM.POWER.BATTERY_ENERGY");
        for (const target of [-20, 0, 20]) {
          frame(8, "Survey position " + target + "°");
          slew(9, target, 7, () => check(10, status, "LOCKED", "==", 2));
          switchPayload(12, true);
          check(13, payload, true);
          switchPayload(15, false);
          check(16, payload, false);
        }
        slew(17, 0, 8, () => check(18, progress, 100));
        break;
      case "lock_recovery":
        read(4, angle);
        slew(5, -15, 10, t => {
          if (t <= 3) check(7, status, "LOCKED");
          else if (t <= 10) check(9, progress, 95, ">=");
          else check(10, status, "LOCKED", "==", 3);
          if (t === 3) frames.at(-1).warning = "Lock timeout · acknowledge";
        });
        read(11, "TM.AOCS.RATE");
        break;
      case "commissioning":
        frame(1, "Prepare checkout");
        frame(5, "Await controller decision", { prompt: "Complete the simulator checkout?" });
        frame(6, "Confirm checkout");
        break;
      case "payload_enable":
        frame(1, "Load payload interface");
        switchPayload(3, true);
        frame(3, "Payload enabled");
        break;
      case "status_check":
        for (let i = 1; i <= 6; i++) {
          frame(3, "Status sample " + i + " of 6");
          frame(4, "Wait for next sample");
        }
        break;
      case "pass_report":
        for (let i = 0; i < 5; i++) frame(3, "Collect pass data");
        break;
      default:
        // Other catalog entries get a bounded source walkthrough only.
        procedure.source.split("\n").forEach((text, i) => {
          if (frames.length < 45 && text.trim() && !text.trim().startsWith("#"))
            frame(i + 1, "Source walkthrough");
        });
    }
    return frames;
  }

  // Only operator decisions are stored. Reconstruct the same cursor in every
  // tab, including when a tab was sleeping or a deadline passed while closed.
  function cursor(row, frames, clock) {
    if (clock < row.start) return { phase: "Booked", step: -1 };
    const mark = row.marks.at(-1);
    let step = mark.step;
    if (mark.done) return { phase: mark.done, step };
    if (mark.play) {
      const limit = Math.min(frames.length, step + Math.floor(Math.max(0, clock - mark.at) / 1000));
      while (step < limit && !frames[step].prompt && !frames[step].warning) step++;
    }
    const current = frames[step];
    const phase = !current ? "FINISHED" : current.warning ? "FAULT" : current.prompt ? "PROMPT" :
      mark.play ? "RUNNING" : "PAUSED";
    return { step, phase, current };
  }

  function operate(row, frames, clock, op, answer) {
    const { phase, step } = cursor(row, frames, clock);
    const allowed = { PAUSED: ["run", "step"], RUNNING: ["pause"], FAULT: ["ack"], PROMPT: ["answer"] };
    if (!allowed[phase] || (op !== "abort" && !allowed[phase].includes(op)))
      throw Error("Session changed. Check its current status.");
    if (op === "answer" && !["0", "1"].includes(answer)) throw Error("Choose Yes or No");
    let done = op === "abort" ? "ABORTED" : null;
    if (op === "answer" && answer === "1")
      done = row.procedure === "commissioning" ? "FAILED" : "FINISHED";
    const next = step + Number(!done && ["ack", "step", "answer"].includes(op));
    const action = { run: "Resumed", pause: "Paused", step: "Stepped", abort: "Aborted",
      ack: "Warning acknowledged", answer: answer === "0" ? "Answered Yes" : "Answered No" };
    row.marks.push({ at: clock, step: next, op, done, action: action[op], play: op === "run" || op === "answer" });
  }

  function atStep(row, step) {
    // A pause/resume at a command must not generate a new receipt or timestamp.
    let segment = row.marks[0];
    for (const mark of row.marks) {
      if (mark.step >= step) {
        // Leaving a prompt or timeout advances on the actual decision time.
        if (mark.step === step && !mark.done && ["answer", "ack", "step"].includes(mark.op)) return mark.at;
        if (!segment.play) return mark.at;
        return Math.min(mark.at, segment.at + (step - segment.step) * 1000);
      }
      segment = mark;
    }
    return segment.at + (step - segment.step) * 1000;
  }

  function snapshot(row, frames, clock) {
    const { step, phase, current } = cursor(row, frames, clock);
    const { marks, ...booking } = row;
    if (step < 0) return { ...booking, state: "Booked" };
    const ended = phase === "FINISHED" || phase === "ABORTED" || phase === "FAILED";
    const frame = frames[Math.min(step, frames.length - 1)];
    const end = marks.at(-1).done ? marks.at(-1).at : atStep(row, frames.length);
    const alert = current?.warning || (current?.prompt ? "Answer required" : phase === "PAUSED" ? "Resume required" : null);
    return {
      ...booking, serial: marks.length, state: ended ? phase : "Running", phase, alert,
      activity: ended ? { ABORTED: "Stopped by controller", FAILED: "Checkout declined", FINISHED: "Playback complete" }[phase] : current.activity,
      progress: phase === "FINISHED" ? 100 : Math.floor(100 * step / frames.length),
      prompt: current?.prompt, choices: current?.prompt ? "Yes\x04No" : null,
      line: "demo:" + frame.line, controller: row.owner, connected: !ended,
      execution_id: "run-" + row.id, actual_start: row.start, dispatched: row.start,
      actual_end: ended ? end : null, end: ended ? end : row.end,
    };
  }

  function replay(row, frames, clock) {
    const { step } = cursor(row, frames, clock);
    const commands = [], events = [], observations = [];
    const event = (at, kind, detail, actor = "DSS") => events.push({ at, kind, detail, actor });
    for (const mark of row.marks) {
      if (mark.at <= clock) event(mark.at, mark.op ? "Controller" : "Dispatch", mark.action, row.owner);
    }
    let tm = baseline;
    for (let i = 0; i < frames.length && i <= step; i++) {
      const f = frames[i], at = atStep(row, i);
      tm = f.tm;
      if (f.command) {
        const command = f.command, id = row.id + "-" + i;
        const receipt = { id, command, target: f.target, seconds: f.seconds, satellite: row.satellite,
          received_utc: new Date(at).toISOString(), result: "ACCEPTED", simulated: true };
        commands.push({ command, id, at, sat: row.satellite, proc: row.procedure, dss: row.destination,
          execution: "run-" + row.id, booking: row.id, latency: 18 + (i * 7) % 29,
          result: receipt.result, receipt: JSON.stringify(receipt) });
        event(at, "Command accepted", command + (f.target == null ? "" : " · " + f.target + "°"));
      }
      if (f.prompt) event(at, "Operator prompt", f.prompt, "SPELL");
      if (f.warning) event(at, "Warning", f.warning);
      if (!f.channel) continue;
      const value = tm[f.channel];
      let trace = observations.at(-1);
      if (!trace || trace.line !== f.line || frames[i - 1]?.line !== f.line) {
        trace = { id: String(i), channel: f.channel, line: f.line, comparison: f.comparison,
          expected: f.expected, stable: f.stable, consecutive: 0, samples: [], started: at,
          unit: units[f.channel], status: "Waiting" };
        observations.push(trace);
      }
      const match = f.comparison === ">=" ? value >= f.expected :
        f.comparison === "<=" ? value <= f.expected : value === f.expected;
      trace.consecutive = match && f.stable ? Math.min(trace.consecutive + 1, trace.stable) : 0;
      if (f.comparison === "read") trace.status = "Read";
      else if (f.warning) trace.status = "Timeout";
      else if (trace.consecutive >= f.stable) trace.status = "Matched";
      trace.samples.push({ at, value, quality: "GOOD", phase: tm[status], angle: tm[angle],
        progress: f.target == null ? undefined : tm[progress], target: f.target });
      trace.count = trace.samples.length;
      if (trace.status !== "Waiting") trace.ended = at;
    }
    const booking = snapshot(row, frames, clock);
    if (booking.actual_end) {
      event(booking.actual_end, booking.state, row.procedure, "SPELL");
      for (const t of observations) if (t.status === "Waiting") t.status = "Stopped";
    }
    events.sort((a, b) => a.at - b.at);
    const report = ["DEMO · " + row.satellite + " · " + row.procedure + " · " + booking.state,
      ...events.map(e => new Date(e.at).toISOString() + " · " + e.kind + " · " + e.detail)].join("\n");
    return { booking, commands, events, observations, tm, report };
  }
  return { script, snapshot, replay, operate, units, baseline };
})();
