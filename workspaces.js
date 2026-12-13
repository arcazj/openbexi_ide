"use strict";
let attached = false,
  joining = false,
  held,
  heartbeat = 0,
  followId,
  latestRun,
  sentClaim,
  lastOwnerPrompt;
const control = page === "executor";
function layout(side, body) {
  set(
    "main",
    `<div class="layout ${page === "development" ? "workbench development-shell" : ""}"><aside class="pane sidebar" id="sidePanel">${side}</aside>
    ${page === "development" ? panelGrip("library", "sidePanel", "procedure library") : panelGrip("sidebar", "sidePanel", "execution sidebar")}
    <section class="pane content">${body}</section>${page === "development" ? supportRail() : ""}</div>`,
  );
  setupPanels();
}
function op(action, r, extra = {}) {
  return api("operate", {
    id: r.id,
    op: action,
    epoch: r.epoch,
    serial: r.serial,
    tab: sessionTab,
    claim: r.claim?.id,
    ...extra,
  });
}
let watchSocket;
function stopWatch() {
  watchSocket?.close();
  watchSocket = null;
}
function watchExecution(id) {
  if (watchSocket || !signed || !attached || fileMode) return;
  const socket = new WebSocket(
    (location.protocol === "https:" ? "wss:" : "ws:") + "//" + location.host + "/api/monitor",
  );
  watchSocket = socket;
  socket.onopen = () => socket.send(JSON.stringify({ op: "watch", tab: sessionTab, id }));
  let initial = true;
  socket.onmessage = (e) => {
    if (socket !== watchSocket) return;
    const update = JSON.parse(e.data);
    if (update.error) stopWatch();
    if (!initial || update.error || update.closed) synchronize().catch(() => {});
    initial = false;
  };
  socket.onclose = () => {
    if (socket === watchSocket) watchSocket = null;
  };
}
function release() {
  stopWatch();
  if (fileMode || !signed || !attached || !held) return;
  const payload = {
    id: held.id,
    op: control ? "disconnect" : "leave",
    epoch: held.epoch,
    tab: sessionTab,
  };
  fetch("/api/operate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    keepalive: true,
    body: JSON.stringify(payload),
  }).catch(() => {});
  attached = false;
}
window.addEventListener("pagehide", release);
function execution() {
  stopWatch();
  selectedPin = null;
  observations = [];
  followId = signed ? ref : "demo-1";
  attached = false;
  held = null;
  heartbeat = 0;
  sentClaim = false;
  lastOwnerPrompt = null;
  layout(
    `<section id="telemetry" hidden aria-label="Telemetry inspection"><div class="row"><b>Telemetry</b>${btn("closeTlm", "Close ×", "push")}</div><div id="trace"></div></section><strong class="badge">${control ? "CTRL" : "MON · READ ONLY"}</strong><div id="runid"></div><div id="join"></div><div id="info"></div>`,
    `<div id="status"></div><div id="controls"></div><div id="outputLog"></div><h2>Procedure</h2><pre id="source"></pre><h2>Execution events</h2><div id="events"></div><div id="report"></div>`,
  );
  follow().catch((e) => toast(e.message));
}
function colors(source, line, interactive = false) {
  const number = Number(line?.split(":").at(-1)?.split("/")[0]);
  return source
    .split("\n")
    .map((s, i) => {
      const text = esc(s).replace(
        /\b(from|import|assert|if|def|class|try|except|return|for|in|True|False|while|with|as|else|raise)\b/g,
        "<b>$1</b>",
      );
      const calls =
        interactive && !s.trimStart().startsWith("#")
          ? [...s.matchAll(/\b(?:ReadTLM|WaitTLM)\s*\(\s*(['"])([\w.:-]+)\1/g)]
          : [];
      const channels = new Set(calls.map((match) => match[2]));
      // Computed arguments and multiline expressions become pinnable as
      // soon as the executor records the resolved channel at the call site.
      if (interactive) for (const row of observations) if (row.line === i + 1) channels.add(row.channel);
      const pins = [...channels]
        .map(
          (channel) =>
            `<button type="button" class="tlm-pin" data-act="tlm" data-id="${i + 1}:${esc(channel)}" aria-label="Inspect ${esc(channel)} at line ${i + 1}" aria-controls="telemetry" aria-pressed="false"><svg aria-hidden="true" viewBox="0 0 20 16"><path d="M1 8h4l3-6 4 12 3-6h4"/></svg>TLM</button>`,
        )
        .join("");
      return `<span class="code ${number === i + 1 ? "current" : ""}"><small>${i + 1}</small>${pins} ${text}</span>`;
    })
    .join("");
}
let selectedPin,
  observations = [],
  selectedTrace;
function drawSource(source, line, rows) {
  observations = rows;
  const activeWait = rows.findLast((t) => t.status === "Waiting");
  const html = colors(source, activeWait ? "wait:" + activeWait.line : line, true);
  const sourceNode = $("source");
  if (sourceNode._markup !== html) {
    const prior = document.activeElement?.classList.contains("tlm-pin")
      ? document.activeElement.dataset.id
      : null;
    sourceNode.innerHTML = html;
    sourceNode._markup = html;
    if (prior) pinNode(prior)?.focus({ preventScroll: true });
    if (activeWait && !prior) {
      const focused = sourceNode.querySelector(".current");
      if (focused) {
        const row = focused.getBoundingClientRect(),
          view = sourceNode.getBoundingClientRect();
        if (row.bottom > view.bottom || row.top < view.top)
          sourceNode.scrollTop += row.top - view.top - view.height / 2;
      }
    }
  }
  for (const el of sourceNode.querySelectorAll(".tlm-pin")) {
    el.setAttribute("aria-pressed", String(el.dataset.id === selectedPin));
    el.classList.toggle("acquiring", el.dataset.id === pinKey(activeWait));
  }
  renderTrace();
}
const pinKey = (t) => t && t.line + ":" + t.channel;
const pinNode = (id) =>
  Array.from(document.querySelectorAll(".tlm-pin")).find((e) => e.dataset.id === id);
actions.tlm = (id) => {
  if (selectedPin === id) return actions.closeTlm();
  selectedPin = id;
  selectedTrace = null;
  document
    .querySelectorAll(".tlm-pin")
    .forEach((el) => el.setAttribute("aria-pressed", String(el.dataset.id === id)));
  $("telemetry").hidden = false;
  renderTrace();
  $("telemetry").closest("aside").scrollTop = 0;
  $("telemetry").querySelector("button").focus();
};
actions.closeTlm = () => {
  const pin = pinNode(selectedPin);
  selectedPin = null;
  $("telemetry").hidden = true;
  set("trace", "");
  $("trace")._markup = null;
  pin?.setAttribute("aria-pressed", "false");
  pin?.focus();
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && selectedPin && !$("modal").open) actions.closeTlm();
});
actions.visit = (id) => {
  selectedTrace = id || null;
  renderTrace();
};
function spark(trace) {
  const a = trace.samples;
  const numeric = a.some((x) => typeof x.value === "number");
  const series = a.map((x) => [x.at, numeric ? x.value : x.progress]);
  const valid = series.filter((x) => Number.isFinite(x[1]));
  if (valid.length < 2) return "";
  const target = numeric && typeof trace.expected === "number" ? trace.expected : null;
  const values = valid.map((v) => v[1]);
  if (target !== null) values.push(target);
  const low = Math.min(...values),
    high = Math.max(...values);
  const y = (v) => (high === low ? 52 : 92 - (80 * (v - low)) / (high - low));
  const start = a[0].at,
    end = a.at(-1).at;
  const x = (t) => 6 + (252 * (t - start)) / Math.max(1, end - start);
  let gap = true;
  const path = series
    .map(([t, v], i) => {
      if (!Number.isFinite(v)) {
        gap = true;
        return "";
      }
      const p = `${gap || t - series[i - 1][0] > 1800 ? "M" : "L"}${x(t)} ${y(v)}`;
      gap = false;
      return p;
    })
    .join(" ");
  const last = valid.at(-1);
  return `<figure><figcaption>${numeric ? "Chart range" : "Acquisition"} · ${low} – ${high} ${esc(numeric ? trace.unit : "%")}</figcaption>
  <svg viewBox="0 0 264 104" role="img" aria-label="Trend from ${valid[0][1]} to ${last[1]}">
  <path d="M6 12H258 M6 52H258 M6 92H258" stroke="var(--border)" stroke-dasharray="2 3"/>
  ${target !== null ? `<path d="M6 ${y(target)}H258" stroke="var(--ink)" stroke-dasharray="5 3"/>` : ""}
  <path d="${path}" fill="none" stroke="currentColor" stroke-width="2.5"/><circle cx="${x(last[0])}" cy="${y(last[1])}" r="4" fill="currentColor"/></svg>
  <figcaption>${stamp(start)} → ${stamp(end)} UTC</figcaption></figure>`;
}
function renderTrace() {
  if (!selectedPin) return;
  const matches = observations.filter((t) => pinKey(t) === selectedPin);
  const trace = matches.find((t) => t.id === selectedTrace) || matches.at(-1);
  const heading = `<h3>${esc(selectedPin.slice(selectedPin.indexOf(":") + 1))}</h3>`;
  if (!trace) {
    $("trace")._markup = null;
    return set("trace", heading + "<p>No observation recorded for this line.</p>");
  }
  const a = trace.samples,
    last = a.at(-1) || {},
    live = trace.status === "Waiting";
  const progress = last.progress;
  const visits =
    matches.length > 1
      ? `<div class="row">Visit ${matches.map((t, i) => btn("visit", i + 1, t === trace ? "primary" : "", i === matches.length - 1 ? "" : t.id)).join("")}</div>`
      : "";
  const expected =
    trace.comparison === "read" ? "Read" : `${esc(trace.comparison)} ${esc(trace.expected)}`;
  const markup =
    heading +
    visits +
    `<p class="reading">${esc(last.value ?? "—")} <small>${esc(trace.unit)}</small></p>
  <b class="badge">${esc(trace.status)}</b> <span>${expected}</span>
  ${
    progress != null
      ? `<progress aria-label="Pointing acquisition" max="100" value="${progress}"></progress>
  <small>${progress}% · ${esc(last.phase)} · ${last.angle}° → ${last.target}°</small>`
      : ""
  }
  ${spark(trace)}
  ${meta({
    Quality: last.quality,
    Line: trace.line,
    Samples: trace.count,
    ...(trace.comparison !== "read" ? { Stable: trace.consecutive + " / " + trace.stable } : {}),
    Elapsed: (((trace.ended || last.at || trace.started) - trace.started) / 1000).toFixed(1) + " s",
    Observed: stamp(last.at) + " UTC",
  })}
  ${live ? "<small>Waiting for the procedure condition</small>" : ""}
  <ol class="readings">${a
    .slice(-5)
    .reverse()
    .map(
      (s) =>
        `<li><time>${stamp(s.at)}.${String(s.at % 1000).padStart(3, "0")}</time><b>${esc(s.value ?? s.quality)}</b></li>`,
    )
    .join("")}</ol>`;
  const focused = document.activeElement;
  const idx = focused.dataset.act === "visit" ? focused.textContent : null;
  if ($("trace")._markup !== markup) {
    $("trace").innerHTML = markup;
    $("trace")._markup = markup;
    if (idx)
      Array.from($("trace").querySelectorAll("button"))
        .find((b) => b.textContent === idx)
        ?.focus({ preventScroll: true });
  }
}
function detach(message, r) {
  stopWatch();
  attached = false;
  held = null;
  set("controls", "");
  set("outputLog", "");
  delete $("controls").dataset.key;
  set("source", "");
  $("source")._markup = null;
  selectedPin = null;
  observations = [];
  $("telemetry").hidden = true;
  $("trace")._markup = null;
  set("trace", "");
  set("report", "");
  set("events", "");
  set(
    "join",
    `<p>${esc(message)}</p><div class="row">${control && r.controller && r.controller !== identity ? btn("claim", sentClaim ? "Requested" : "Request control", "primary", "", sentClaim) : btn("reconnect", "Reconnect")}
 ${control ? link("monitor", r.id, "Monitor") : ""}</div>`,
  );
}
async function follow() {
  if (joining || !$("runid")) return;
  const r = runBy(followId);
  if (!r) {
    set("runid", "<p>Session unavailable for this account.</p>");
    return;
  }
  set("runid", targetTitle(r));
  set("info", facts(r, false));
  set(
    "status",
    `<h2>${esc(stateOf(r))} ${r.alert ? `<span class="warn">⚠ ${esc(r.alert)}</span>` : ""}</h2>` +
      (publicDemo && r.progress != null
        ? `<div class="row"><progress aria-label="Session progress" max="100" value="${r.progress}"></progress><strong>${r.progress}%</strong> ${esc(r.activity)}</div>`
        : ""),
  );
  if (!signed) {
    const start = now() - 12000;
    const demo = Array.from({ length: 13 }, (_, i) => ({
      at: start + i * 1000,
      progress: i * 8,
      phase: i < 11 ? "SLEWING" : "SETTLING",
      value: i < 11 ? "SLEWING" : "SETTLING",
      quality: "Demo",
      angle: Math.min(i * 3, 30),
      target: 30,
    }));
    const source = revBy(r.source_revision).source;
    const firstLine = (call) => source.split("\n").findIndex((s) => s.includes(call)) + 1;
    const waitLine = firstLine('WaitTLM("TM.AOCS.STATUS"');
    const read = (channel, value, unit = "") => ({
      line: firstLine(`ReadTLM("${channel}"`),
      channel,
      comparison: "read",
      unit,
      status: "Read",
      samples: [{ at: start, value, quality: "Demo" }],
      count: 1,
      started: start,
    });
    drawSource(source, waitLine ? "demo:" + waitLine : "", waitLine ? [
      read("TM.POWER.SAFE_MODE", false),
      read("TM.AOCS.ANGLE", 0, "deg"),
      {
        line: waitLine,
        channel: "TM.AOCS.STATUS",
        comparison: "==",
        expected: "LOCKED",
        status: "Demo",
        samples: demo,
        count: demo.length,
        started: start,
        consecutive: 0,
        stable: 3,
      },
    ] : []);
    set("join", publicDemo ? "Select a TLM pin to inspect its sample readings." : "Demo only · Sign in to join a session");
    return;
  }
  if (future(r)) {
    set(
      "join",
      `<h3>Waiting for ${utc(r.start)} UTC</h3><b id="countdown"></b><p>No seat reserved until dispatch.</p>`,
    );
    return;
  }
  if (active(r) && control && !can("controller") && !(r.test && can("developer", "engineer"))) {
    set("join", "Controller permission required");
    return;
  }
  if (active(r) && control && r.controller && r.controller !== identity) {
    sentClaim = r.requested_control;
    detach(r.controller + " has control", r);
    return;
  }
  if (active(r) && control && sentClaim && r.controller === identity) {
    detach("Control released to you. Reconnect to take control.", r);
    return;
  }
  const who = identity;
  joining = true;
  try {
    if (active(r) && (!attached || (control && held?.epoch !== r.epoch) || performance.now() - heartbeat > 4500)) {
      held = await op(control ? "bind" : "monitor", r);
      heartbeat = performance.now();
      attached = true;
    }
    const detail = await api("detail", { id: r.id });
    if (identity !== who) return;
    latestRun = detail.booking;
    const v = latestRun;
    held = v;
    if (!active(v)) {
      attached = false;
      stopWatch();
    } else watchExecution(v.id);
    set(
      "join",
      active(v)
        ? `<p>${control ? "Control connected" : "Monitoring · read only"}</p>${btn("leave", control ? "Disconnect" : "Leave")}
   ${!control && can("controller") ? link("executor", v.id, "Control") : ""}`
        : `<p>Session ended</p>${link(v.test ? "test-timeline" : "timeline", v.test ? v.source_revision : "", "Open timeline")}`,
    );
    drawSource(detail.source, v.line, detail.observations || []);
    set("outputLog", procedureOutput(detail.report));
    set("events", eventsTable(detail.events));
    set(
      "report",
      `<details><summary>ASRUN & command receipts</summary><pre>${esc(detail.report || (active(v) ? "Awaiting final report" : "Native ASRUN unavailable · review recorded events"))}</pre>${json(detail.commands)}</details>`,
    );
    const request = v.claim && v.claim.expires > now() ? v.claim : null;
    let commands = "";
    if (control && active(v) && attached && v.connected && v.state !== "Uncertain" && v.phase !== "RECOVERING") {
      const options =
        {
          PAUSED: [
            ["run", "Resume"],
            ["step", "Step"],
          ],
          RUNNING: [["pause", "Pause"]],
          WAITING: v.test ? [["interrupt", "Interrupt wait"]] : [],
          INTERRUPTED: v.test
            ? [
                ["step", "Complete wait and pause"],
                ["skip_wait", "Skip wait and pause"],
              ]
            : [],
          FAULT: [["ack", "Acknowledge"]],
        }[v.phase] || [];
      commands = options.map(([id, t]) => btn("command", t, "primary", id)).join("");
      if (v.phase === "PROMPT")
        commands +=
          (v.choices
            ? select(
                "answer",
                "Answer",
                v.choices.split("\x04").map((v, i) => [i, v]),
              )
            : txt("answer", "Answer")) + btn("command", "Answer prompt", "primary", "answer");
      if (v.phase !== "PREPARING") commands += btn("command", "Abort", "danger", "abort");
      if (request) commands += btn("transfer", "Control request · " + request.actor);
    }
    const waiting = observations.findLast((t) => t.status === "Waiting");
    const line = waiting?.line || Number(v.line?.split(":").at(-1)?.split("/")[0]);
    const atLine = line ? `Line ${line}` : "";
    const statusText =
      waiting?.comparison === "read"
        ? `${atLine} · Reading ${waiting.channel}`
        : waiting
          ? `${atLine} · Waiting for ${waiting.channel} ${waiting.comparison} ${waiting.expected}`
          : [atLine, v.prompt, v.command_result ? `Command ${v.command_result}` : ""]
              .filter(Boolean)
              .join(" · ");
    const key = JSON.stringify([v.id, v.epoch, v.serial, v.state, v.phase, v.connected, request?.id, attached, v.prompt, v.choices]);
    if ($("controls").dataset.key !== key) {
      $("controls").dataset.key = key;
      set("controls", `<p id="procedureStep"></p><div class="row">${commands}</div>`);
    }
    $("procedureStep").textContent = statusText;
    if (control && request && lastOwnerPrompt !== request.id) {
      lastOwnerPrompt = request.id;
      actions.transfer();
    }
  } catch (err) {
    detach(err.message, r);
  } finally {
    joining = false;
  }
}
actions.reconnect = () => {
  heartbeat = 0;
  joining = false;
  sentClaim = false;
  return follow();
};
actions.leave = async () => {
  if (held && attached) await op(control ? "disconnect" : "leave", held);
  attached = false;
  location.href = href();
};
actions.claim = async () => {
  await op("claim", runBy(followId));
  sentClaim = true;
  toast("Request sent to the controller");
};
actions.transfer = () =>
  dialog(
    "Release control of this execution to " + latestRun.claim.actor + "?",
    targetTitle(latestRun) +
      `<p>Pause the native execution before transfer. The next controller must reconnect and resume.</p><div class="row">${btn("command", "Release control", "primary", "accept", !["PAUSED", "PROMPT"].includes(latestRun.phase))}${btn("command", "Keep control", "", "reject")}</div>`,
  );
actions.command = async (action) => {
  const r = latestRun;
  if (action === "abort") {
    dialog(
      "Abort this simulation?",
      targetTitle(r) + btn("command", "Confirm abort", "danger", "confirmAbort"),
    );
    return;
  }
  actions.dismiss();
  await op(action === "confirmAbort" ? "abort" : action, r, { answer: $("answer")?.value || "" });
  if (action === "accept") attached = false;
  await synchronize();
};
pages.executor = pages.monitor = { mount: execution, refresh: follow };

let editingRev, editorChecks, editorDirty;
function development() {
  editorChecks?.dispose();
  editorChecks = null;
  editingRev = null;
  editorDirty = false;
  const enabled = can("developer", "engineer");
  layout(
    `<h2>Procedure library</h2>${select("editorSat", "Satellite", satOptions())}<p id="binding"></p>
 ${select("editorMode", "Execution mode", ["automatic", "manual"])}
 <div class="row">${btn("test", "Test", "primary", "", !enabled)}${btn("new", "New")}</div>
 <p id="checks">Select a diagnostic to jump to the issue.</p>
 <h3 class="library-title">${signed ? "Git history" : "Examples"}<small id="libraryCount" role="status"></small></h3>
 ${txt("librarySearch", "Search procedures", "", "search")}
 <div id="versions"></div>`,
    `<div class="row"><h2>Source editor</h2>${btn("offlineSave", "Save local draft", "push")}${btn("offlineOpen", "Review local drafts")}${btn("save", "Save to Git", "primary", "", !enabled)}</div>
 <div class="grid">${txt("name", "Procedure", "new_procedure")}${txt("folder", "Folder", "BUS")}${txt("changeNote", "Change summary")}${txt("lineNo", "Go to line", 1, "number", 'min="1"')}</div>
 <p id="revision"></p>
 <div class="editor-head">
   <label for="editor">Python · SPELL</label>
   <button class="plain" type="button" id="undoCorrection" hidden>Undo correction</button>
   <span role="status" id="editorStatus"></span>
   <small id="checkScope"></small>
   <button class="plain" type="button" id="retryChecks" hidden>Check again</button>
 </div>
 <div class="editor-surface">
   <textarea id="editor" spellcheck="false" wrap="off" autocorrect="off" autocapitalize="off"
     aria-describedby="editorStatus checkScope editorIssues"></textarea>
   <div id="markViewport" aria-hidden="true"><pre id="editorMirror"></pre></div>
 </div>
 <div id="editorIssues" aria-label="Procedure diagnostics" role="group" hidden></div>
 <details><summary>Syntax view & side-by-side comparison</summary><div class="grid"><pre id="before"></pre><pre id="highlight"></pre></div></details>
 <h3>Review</h3>${txt("note", "Reason for submission or decision")}
 <div id="decision" class="row"></div><div id="tests"></div>`,
  );
  $("editor").value = "import time\n\n# DSS checkout\ntime.sleep(3)\n";
  if (!enabled) $("checks").textContent = publicDemo
    ? "Local drafts only · Testing and publishing require the full installation."
    : "Local drafts only · sign in with development access to test";
  // Library and draft operations also work during a partial asset update.
  refreshDev();
  if (typeof spellChecks === "function" && typeof spellGrammar !== "undefined") {
    editorChecks = spellChecks($("editor"));
  } else {
    $("checkScope").textContent = "Live checks unavailable · Reload to retry";
  }
  input.editor();
  beginSupport();
}
input.librarySearch = () => {
  const list = $("versions");
  const { query, total, visible } = filterProcedureGroups(list, $("librarySearch").value);
  const label = signed ? "revision" : "procedure";
  $("libraryCount").textContent = (query ? visible + " of " : "") + total + " " + label + (total === 1 ? "" : "s");
  list.scrollTop = 0;
};
function refreshDev() {
  const target = satBy($("editorSat").value);
  set("binding", `DSS ONLY · ${esc(target?.test)} ${shared(target?.id)}<br>GENERIC · expected FINISHED`);
  const items = data.revisions
    .filter((p) => [target?.id, "*"].includes(p.sat))
    .sort((a, b) => b.created - a.created);
  const signature = JSON.stringify([target?.id, items.map((p) => [p.id, p.version])]);
  if ($("versions").dataset.key !== signature) {
    $("versions").dataset.key = signature;
    delete $("versions").dataset.current;
    set(
      "versions",
      unique(items.map((p) => p.folder))
        .map(
          (f) =>
            `<details data-folder="${esc(f)}" open><summary>${esc(f)}<span></span></summary>${items
              .filter((p) => p.folder === f)
              .map((p) =>
                `<button type="button" data-act="loadRevision" data-id="${esc(p.id)}" class="procedure">
                   <strong>${esc(p.name)}</strong>
                   <small>${signed ? esc(short(p.id)) + " · " + esc(p.status) : esc(p.mode)}</small>
                 </button>`,
              )
              .join("")}</details>`,
        )
        .join(""),
    );
    input.librarySearch();
  }
  if ($("versions").dataset.current !== String(editingRev)) {
    $("versions").dataset.current = String(editingRev);
    for (const entry of $("versions").querySelectorAll(".procedure"))
      entry.setAttribute("aria-current", String(entry.dataset.id === editingRev));
  }
  editorChecks?.refresh();
  const r = revBy(editingRev);
  if (!r) {
    set("decision", "");
    set("tests", "");
    return;
  }
  set(
    "revision",
    `${short(r.id)} · ${esc(r.author)} · ${esc(r.summary)} · ${r.status} · ${r.mode} ${esc(r.note)}`,
  );
  set(
    "decision",
    btn(
      "review",
      "Submit for review",
      "primary",
      "submit",
      r.status !== "Draft" || r.author !== identity,
    ) +
      ["Approve", "Reject"]
        .map((x) =>
          btn("review", x, "", x, !can("engineer") || r.status !== "Pending" || r.author === identity),
        )
        .join("") +
      btn("rollback", "Restore as new draft", "", "", !signed),
  );
  set(
    "tests",
    "<h3>Test evidence</h3>" +
      data.bookings
        .filter((b) => b.test && b.source_revision === r.id)
        .map((b) =>
          link(
            "test-timeline",
            r.id,
            utc(b.start) + " · " + stateOf(b) + " · " + (b.command_result || "No command"),
          ),
        )
        .join(""),
  );
}
change.editorSat = () => {
  editorDirty = true;
  beginSupport();
  refreshDev();
};
input.editor = () => {
  set("highlight", colors($("editor").value));
  editorChecks?.schedule();
  editorDirty = true;
};
for (const key of ["editorMode", "name", "folder", "changeNote"])
  input[key] = () => (editorDirty = true);
change.lineNo = () => {
  const a = $("editor"),
    lines = a.value.split("\n"),
    pos = lines.slice(0, +$("lineNo").value - 1).reduce((sum, s) => sum + s.length + 1, 0);
  a.focus();
  a.setSelectionRange(pos, pos);
  a.scrollTop = parseFloat(getComputedStyle(a).lineHeight) * (+$("lineNo").value - 1);
};
actions.new = () => development();
function fillEditor(p, local = false) {
  editorChecks?.setLocal(local);
  $("name").value = p.name;
  $("editor").value = p.source;
  $("folder").value = p.folder;
  $("editorMode").value = p.mode;
  $("changeNote").value = p.summary;
  if (satBy(p.sat)) $("editorSat").value = p.sat;
  beginSupport();
  input.editor();
  refreshDev();
}
actions.loadRevision = async (id) => {
  const p = signed ? await api("source", { id }) : revBy(id);
  const parent = p.parent ? await api("source", { id: p.parent }) : null;
  set("before", colors(parent?.source || "First revision"));
  editingRev = id;
  fillEditor(p);
  editorDirty = false;
};
function editorValues() {
  return {
    name: $("name").value,
    folder: $("folder").value,
    summary: $("changeNote").value,
    mode: $("editorMode").value,
    sat: $("editorSat").value,
    source: $("editor").value,
    parent: editingRev,
  };
}
actions.offlineSave = () => {
  putLocal(
    "drafts",
    [{ ...editorValues(), savedBy: identity, at: Date.now() }, ...getLocal("drafts", [])].slice(0, 40),
  );
  toast("Saved on this device only");
};
actions.offlineOpen = () =>
  dialog(
    "Review local drafts",
    "<p>Opening a draft replaces the editor. Review the differences before explicitly saving a new revision.</p>" +
      getLocal("drafts", [])
        .map((p, i) =>
          p.savedBy && p.savedBy !== identity
            ? ""
            : btn("import", p.name + " · " + utc(p.at), "procedure", i),
        )
        .join(""),
  );
actions.import = async (i) => {
  const p = getLocal("drafts", [])[+i];
  if (!p || (p.savedBy && p.savedBy !== identity)) throw Error("Draft unavailable for this identity");
  const current =
    signed &&
    data.revisions
      .filter((r) => r.name === p.name && [p.sat, "*"].includes(r.sat))
      .sort((a, b) => b.created - a.created)[0];
  const source = current ? await api("source", { id: current.id }) : null;
  set("before", colors(source?.source ?? $("editor").value));
  editingRev = null;
  fillEditor(p, true);
  actions.dismiss();
  $("revision").textContent =
    source && p.parent !== source.id
      ? "Revision conflict · compare server " +
        short(source.id) +
        " with this local draft. Saving creates a new draft."
      : "Local draft · review target and differences before saving";
  $("highlight").closest("details").open = true;
};
actions.save = async () => {
  try {
    const p = await api("save", editorValues());
    editingRev = p.id;
    editorDirty = false;
    editorChecks?.setLocal(false);
    editorChecks?.schedule();
    set("checks", "Syntax valid · saved " + short(p.id));
    await synchronize();
    return p.id;
  } catch (e) {
    $("checks").textContent = e.message;
    throw e;
  }
};
actions.test = async () => {
  const tab = window.open("about:blank", "_blank");
  if (!tab) throw Error("Allow a new test timeline tab");
  tab.opener = null;
  try {
    const id =
      editorDirty || !editingRev || revBy(editingRev)?.sat === "*" ? await actions.save() : editingRev;
    tab.location = href("test-timeline", id);
  } catch (e) {
    tab.close();
    throw e;
  }
};
actions.rollback = () => {
  if (editorDirty) throw Error("Reopen the original revision first");
  $("changeNote").value = "Restore " + short(editingRev);
  return actions.save();
};
actions.review = async (action) => {
  if (editorDirty) throw Error("Save or reopen the exact revision before review");
  await api(action === "submit" ? "submit" : "review", {
    revision: editingRev,
    version: revBy(editingRev).version,
    note: $("note").value,
    approve: action === "Approve",
  });
  await synchronize();
};
pages.development = { mount: development, refresh: refreshDev };
let currentDSS,
  trend = {},
  oldEpochs = new Set(),
  dssRequest = 0;
function dss() {
  oldEpochs.clear();
  ++dssRequest;
  trend = {};
  currentDSS = null;
  set(
    "main",
    `<div class="workbench dss-shell">${databasePanel()}${panelGrip("database","databasePanel","command and telemetry database")}
    <div class="dashboard"><div class="row pane">
 ${select("spacecraft", "Satellite", satOptions())}${select(
   "sandbox",
   "Environment",
   can("developer", "engineer") || !signed
     ? [
         ["ops", "Operations simulation"],
         ["test", "Development · DSS ONLY"],
       ]
     : [["ops", "Operations simulation"]],
 )}
 <div class="row push" id="clockControls"></div><div id="clockState"></div></div>
 <div class="grid"><section class="pane" id="telemetryPanel"><div class="row"><h2>Telemetry</h2>${txt("filterTM", "Find parameter", "", "search")}</div><div class="table" id="tm"></div></section>
 ${panelGrip("telemetry", "telemetryPanel", "telemetry table")}
 <section class="pane" id="plot"></section></div>
 <section class="pane"><h2>Live command log</h2><div id="log" class="table"></div>${panelGrip("log", "log", "command log height", true)}<div id="receipt"></div></section></div>
 ${supportRail()}</div>`,
  );
  setupPanels();
  beginSupport();
  loadDatabase();
  if (!signed) showDemoTelemetry();
  else pollDSS();
}
function showDemoTelemetry() {
    displayDSS({
      destination: "DEMO",
      commands: [],
      state: {
        scenario_id: "GENERIC",
        epoch: "Demo",
        tick: 0,
        revision: 0,
        simulation_time_ns: 0,
        telemetry: ["POWER.BUS_VOLTAGE", "POWER.CURRENT", "THERMAL.TEMP"].map((item_id, i) => ({
          item_id,
          engineering: { value: [28, 1.2, 21][i] },
          unit: ["V", "A", "°C"][i],
          quality: "DEMO",
        })),
      },
    });
}
const destination = () => ({ sat: $("spacecraft").value, test: $("sandbox").value === "test" });
async function pollDSS() {
  const request = ++dssRequest;
  try {
    const target = destination();
    const result = await api("dss", target);
    if (request !== dssRequest || !signed) return;
    const expected = satBy(target.sat)?.[target.test ? "test" : "dss"];
    if (
      result.satellite !== target.sat ||
      expected !== result.destination ||
      oldEpochs.has(result.state.epoch) ||
      result.sampled_at < currentDSS?.sampled_at
    )
      throw Error("Discarded outdated simulator sample");
    if (
      currentDSS?.state.epoch === result.state.epoch &&
      currentDSS.state.revision > result.state.revision
    )
      throw Error("Discarded older revision");
    if (currentDSS && currentDSS.state.epoch !== result.state.epoch) {
      oldEpochs.add(currentDSS.state.epoch);
      trend = {};
      set("receipt", "");
    }
    result.commands = [
      ...new Map(
        result.commands
          .filter((c) => c.sat === target.sat && c.dss === result.destination)
          .map((c) => [c.id, c]),
      ).values(),
    ];
    displayDSS(result);
  } catch (e) {
    if (request === dssRequest) {
      set("clockControls", "");
      set("clockState", "Stale · " + esc(e.message) + " · reconnecting");
    }
  }
}
function table(keys, rows) {
  return `<table><thead><tr>${keys.map((x) => `<th>${esc(x)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((x) => `<td>${x}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function displayDSS(result) {
  currentDSS = result;
  checkDatabaseVersion(result);
  const s = result.state;
  set(
    "clockState",
    `<b>${esc(result.destination)} · ${esc(s.scenario_id)} ${shared(destination().sat)}</b>
 <p>Simulator · ${s.automatic_clock ? "Automatic" : "Manual"} · ${s.running ? "Running" : "Paused"} · ${(s.simulation_time_ns / 1e9).toFixed(2)} s · tick ${s.tick}</p>
 <small>Epoch <span title="${esc(s.epoch)}">${esc(s.epoch.slice(0,14))}</span> · revision ${s.revision} · sampled ${stamp(result.sampled_at || now())} UTC <span id="sampleAge"></span></small>
 ${s.telemetry.some((t) => t.item_id === "TM.AOCS.STATUS") ? `<p>Pointing exercise · ${esc(s.telemetry.find((t) => t.item_id === "TM.AOCS.STATUS").engineering.value)} · ${esc(s.telemetry.find((t) => t.item_id === "TM.AOCS.PROGRESS")?.engineering.value)}% · elapsed time independent of packet clock</p>` : ""}`,
  );
  set(
    "clockControls",
    ["PAUSE", "STEP", "RESUME"]
      .map((v) =>
        btn(
          "clock",
          v,
          "",
          v,
          !can("dss") ||
            (v === "PAUSE" ? !s.running : s.running) ||
            (v === "RESUME" && !s.automatic_clock),
        ),
      )
      .join(""),
  );
  for (const t of s.telemetry) {
    const values = (trend[t.item_id] ??= []);
    const at = result.sampled_at || now();
    if (typeof t.engineering?.value === "number" && at > (values.at(-1)?.[0] ?? 0))
      values.push([at, t.engineering.value]);
    if (values.length > 100) values.shift();
  }
  input.filterTM();
  actions.plot($("plot").dataset.channel || s.telemetry[0]?.item_id);
  set(
    "log",
    result.commands.length
      ? table(
          ["UTC", "Satellite", "Procedure", "Execution", "Command", "Result", "Latency", "Receipt"],
          result.commands.map((c) => [
            esc(utc(c.at)),
            esc(c.sat),
            esc(c.proc),
            link("monitor", c.booking, short(c.execution)),
            databaseName("commands", c.command),
            esc(c.result),
            c.latency == null ? "—" : c.latency + " ms",
            btn("receipt", short(c.id), "", c.id),
          ]),
        )
      : "<p>No commands received</p>",
  );
}
input.filterTM = () => {
  const rows =
    currentDSS?.state.telemetry.filter((t) =>
      databaseMatches("telemetry", t.item_id, $("filterTM").value),
    ) || [];
  set(
    "tm",
    table(
      ["Parameter", "Value", "Unit", "Quality"],
      rows.map((t) => [
        channelButton(t.item_id),
        esc(t.engineering?.value ?? "—"),
        esc(t.unit),
        esc(t.quality) + warningBadge(t),
      ]),
    ),
  );
};
actions.plot = (key) => {
  const series = trend[key] || [],
    values = series.map((x) => x[1]),
    min = Math.min(...values),
    max = Math.max(...values);
  $("plot").dataset.channel = key;
  const points = values
    .map((v, i) =>
      [
        (i * 500) / Math.max(1, series.length - 1),
        max === min ? 100 : 190 - ((v - min) / (max - min)) * 180,
      ].join(","),
    )
    .join(" ");
  set(
    "plot",
    `<h2>${databaseName("telemetry",key)}</h2>${series.length ? `<p>Range ${min} – ${max}</p><svg viewBox="0 0 500 200" role="img" aria-label="Recent values"><polyline points="${points}" fill="none" stroke="currentColor" stroke-width="3"/></svg><small>${stamp(series[0][0])} – ${stamp(series.at(-1)[0])} UTC</small>` : "No numeric trend"}${channelInfo(key)}`,
  );
};
actions.receipt = (id) => {
  const c = currentDSS.commands.find((x) => x.id === id);
  set("receipt", json(c.receipt ? JSON.parse(c.receipt) : c));
};
actions.clock = async (action) => {
  const s = currentDSS.state;
  await api("clock", {
    ...destination(),
    destination: currentDSS.destination,
    request: { action, expected_epoch: s.epoch, expected_revision: s.revision },
  });
  await pollDSS();
};
change.spacecraft = change.sandbox = () => {
  if (!confirmDatabaseSwitch()) return;
  beginSupport();
  loadDatabase();
  trend = {};
  oldEpochs.clear();
  currentDSS = null;
  $("plot").dataset.channel = "";
  for (const id of ["tm", "plot", "log", "receipt", "clockState", "clockControls"]) set(id, "");
  if (signed) return pollDSS();
  showDemoTelemetry();
};
pages.dss = { mount: dss, refresh: pollDSS };

let currentKind,
  record,
  pendingAccount,
  proposal,
  assistantTurn = 0;
const sections = {
  user: [
    "Users",
    "user",
    "M15 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2M12 7a4 4 0 11-8 0 4 4 0 018 0m5-4a4 4 0 010 8m5 10v-2a4 4 0 00-3-3.87",
  ],
  satellite: [
    "Satellites",
    "satellite",
    "m8 11 5-5 5 5-5 5zm-2-2-4-4 3-3 4 4zm12 6 4 4-3 3-4-4zM3 14a7 7 0 007 7m-3-7a3 3 0 003 3M15 9l5-5",
  ],
  simulator: ["DSS instances", "DSS instance", "M3 3h18v7H3zm0 11h18v7H3zM7 6.5h2M7 17.5h2"],
  settings: ["Monitor capacity", "", "M3 3h18v13H3zm5 18h8m-4-5v5M7 11l3-4 4 5 3-4"],
  timeline: ["Timeline style", "", "M4 4v16m16-16v16M8 6h7v4H8zm2 8h7v4h-7z"],
  audit: ["Audit history", "", "M3 12a9 9 0 109-9 9 9 0 00-7.5 4M3 3v5h5m4-1v5l4 2"],
};
const recordTypes = { ...sections, role: ["Roles", "role"] };
const sectionOf = (kind) => (kind === "role" ? "user" : kind);
const styleNames = {
  classic: "Classic",
  midnight: "Midnight",
  paper: "Paper",
  contrast: "High contrast",
};
const fieldNames = {
  id: "Stable ID",
  label: "Display name",
  enabled: "Enabled",
  roles: "Roles",
  grants: "Permissions",
  satellites: "Satellite IDs",
  dss: "Operations DSS",
  test: "Development DSS",
  service: "Services",
  resource: "Resources",
  endpoint: "Endpoint",
  monitors: "Monitor capacity",
  style: "Timeline style",
};
const adminIcon = (path) => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>`;
const permissions = {
  admin: ["Admin", "Full access across all satellites"],
  developer: ["Developer", "Write and test procedures"],
  engineer: ["Engineer", "Develop and review procedures"],
  controller: ["Controller", "Schedule and control executions"],
  monitor: ["Monitor", "View executions and history"],
  dss: ["DSS", "Operate the simulator clock"],
};
const permissionNames = (ids) =>
  ids.includes("admin")
    ? "Admin · Full access across all satellites"
    : ids.map((id) => permissions[id][0]).join(" · ");
const roleMembers = (id) => registry("user").filter((user) => user.roles.includes(id));
const selectedRoles = () =>
  Array.from(document.querySelectorAll("#roleChoices input:checked"), (el) => el.value);
function roleChoices(selected, builtin) {
  const choices = Object.entries(permissions)
    .map(([id, [name]]) => ({ id, label: name }))
    .concat(registry("role"));
  return choices
    .map(
      ({ id, label, grants, version }) => `<label class="check">
    <input type="checkbox" id="role_${esc(id)}" value="${esc(id)}" ${version ? `data-version="${version}"` : ""} ${selected.includes(id) ? "checked" : ""} ${builtin && id === "admin" ? "disabled" : ""}>
    <span>${esc(label)}${grants ? `<small>${esc(id)} · ${permissionNames(grants)}</small>` : ""}</span>
  </label>`,
    )
    .join("");
}
function roleEditor(r) {
  return `<div class="record-heading"><div><small>Users / Roles</small><h2>${esc(r.label || "New role")}</h2></div>
    ${btn("userView", "Back to accounts", "plain", "user")}</div>
    <div class="grid">${txt("key", "Role ID", r.id, "text", r.id ? "readonly" : 'required maxlength="64" placeholder="e.g. flight-team"')}${txt("display", "Display name", r.label, "text", 'maxlength="100" placeholder="e.g. Flight team"')}</div>
    <h3>Permissions</h3>
    <p>Choose at least one permission. Each account keeps its satellite scope unless you grant Admin.</p>
    <div class="grid role-choices">${Object.entries(permissions)
      .map(
        ([id, [name, description]]) =>
          `<label class="check"><input id="grant_${id}" type="checkbox" ${r.grants?.includes(id) ? "checked" : ""}><span>${name}<small>${description}</small></span></label>`,
      )
      .join("")}</div>
    ${r.id ? `<div id="roleMembers"></div>` : "<p>Save this role, then assign it to users under Accounts.</p>"}`;
}
function refreshRoleMembers() {
  if (!$("roleMembers")) return;
  const members = roleMembers(record.id);
  set(
    "roleMembers",
    `<h3>Assigned users (${members.length})</h3>${
      members.length
        ? `<div class="row">${members.map((user) => btn("viewMember", user.id, "", user.id)).join("")}</div><p class="muted">Permission changes sign out these users. Remove this role from every account before deleting it.</p>`
        : '<p class="muted">No users assigned. Select this role on an account to grant access.</p>'
    }`,
  );
  const remove = $("record").querySelector('[data-act="delete"]');
  if (remove) remove.disabled = members.length > 0 || !can("admin");
}
const csv = (id) =>
  $(id)
    .value.split(",")
    .map((v) => v.trim())
    .filter(Boolean);
const registry = (kind) => data.registry?.[kind] || (kind === "satellite" ? data.satellites : []);
const settingKey = (kind) => (kind === "timeline" ? "timeline" : kind === "settings" ? "limits" : null);
const assistantModels = {
  "gpt-6.3-astra": ["GPT-6.3 Astra", "For complex changes across several fields."],
  "gpt-6.2-sol": ["GPT-6.2 Sol", "Recommended for everyday record edits."],
  "gpt-6.1-terra": ["GPT-6.1 Terra", "Fast drafts for labels and descriptions."],
  "gpt-6-luna": ["GPT-6 Luna", "Lowest cost for simple, focused edits."],
  "gpt-5.4": ["GPT-5.4", "Earlier model for general record changes."],
  "gpt-5.4-mini": ["GPT-5.4 mini", "Earlier compact model for routine edits."],
};
change.aiModel = () => {
  const model = $("aiModel").value;
  const labels = { none: "None", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Maximum" };
  const levels = data.assistant?.effortsByModel?.[model] || data.assistant?.efforts || ["low", "medium", "high", "xhigh"];
  const effort = $("aiEffort"), previous = effort.value;
  effort.replaceChildren(...levels.map((key) => new Option(labels[key] || key, key)));
  effort.value = levels.includes(previous) ? previous : "medium";
  $("aiModelHint").textContent = page === "admin" ? assistantModels[model]?.[1] || "" : "";
};
function assistantPanel() {
  const models = (data.assistant?.models || Object.keys(assistantModels)).map((key) => [
    key, assistantModels[key]?.[0] || key,
  ]);
  return `<details class="pane" id="aiPanel" ${innerWidth > 1040 ? "open" : ""}>
  <summary><span class="ai-symbol">${adminIcon("m10 4 2.3 6.7L19 13l-6.7 2.3L10 22l-2.3-6.7L1 13l6.7-2.3ZM19 2v6m-3-3h6")}</span>AI assistant<small>OpenAI</small></summary>
  <div class="ai-inner">
  <div id="aiTarget"></div>
  <fieldset id="aiControls" ${can("admin") ? "" : "disabled"}>
  ${select("aiModel", "Model", models, data.assistant?.defaultModel || "gpt-6.2-sol", 'aria-describedby="aiModelHint"')}
  <p id="aiModelHint" class="muted" aria-live="polite"></p>
  <div class="grid">${select("aiEffort", "Reasoning", [])}${txt("aiBudget", "Max output tokens", 4096, "number", 'min="512" max="16384" required')}</div>
  ${publicDemo ? '<input type="hidden" id="aiToken" disabled>' : txt("aiToken", "API token", "", "password", 'autocomplete="off" spellcheck="false" required placeholder="Enter OpenAI API key"')}
  ${page === "admin" ? `<label>Describe a change<textarea id="aiRequest" rows="4" maxlength="3000" required></textarea></label>
  <button type="button" data-act="askAssistant" id="askAssistant" class="primary wide">Suggest changes ${adminIcon("M5 12h14m-6-6 6 6-6 6")}</button>` : supportFields()}
  </fieldset>
  <p class="muted">${publicDemo ? "AI support is available in the full installation." :
    (page === "admin" ? "Sends your request and editable record values to OpenAI. Password fields stay local." : "Only your question and any attached preview go to OpenAI. Remove sensitive data first.") + " Your token clears on send."}</p>
  <div role="status" id="aiMessage"></div>
  <div id="aiReview" hidden></div>
  </div></details>`;
}
function adminUI() {
  currentKind = record = pendingAccount = proposal = null;
  assistantTurn++;
  set(
    "main",
    `<div class="admin-shell">
    <section class="pane record-browser" id="recordBrowser" aria-label="Administration records"><h2>Records</h2>
    ${Object.entries(sections)
      .map(
        ([kind, [name, , path]]) => `<div class="record-group">
      <h3><button class="section-button" data-act="section" data-id="${kind}" id="sec-${kind}" aria-controls="body-${kind}" aria-expanded="false">${adminIcon(path)}${name}<span class="chevron"></span></button></h3>
      <div class="record-items" id="body-${kind}" role="region" aria-labelledby="sec-${kind}" hidden></div></div>`,
      )
      .join("")}
    </section>
    ${panelGrip("records", "recordBrowser", "records panel")}
    <section class="pane admin-editor" aria-label="Record editor"><div id="lostWorkers"></div><div id="record"></div></section>
    ${panelGrip("ai", "aiPanel", "AI assistant")}
    ${assistantPanel()}
    </div>`,
  );
  change.aiModel();
  $("record").addEventListener("input", () => {
    if (proposal) resetAssistant("Form changed. Request a new suggestion.");
  });
  actions.section("user");
  setupPanels();
}
function refreshAdmin() {
  if (!$("lostWorkers")) return;
  const lost = can("admin")
    ? data.bookings
        .filter((r) => r.state === "Uncertain")
        .map(
          (r) =>
            `<div class="row"><strong class="warn">${esc(r.satellite)} · ${esc(r.procedure)} · Uncertain</strong>${btn("settle", "Review worker loss", "", r.id)}</div>`,
        )
        .join("")
    : "";
  if ($("lostWorkers")._last !== lost) $("lostWorkers").innerHTML = $("lostWorkers")._last = lost;
  if ($("lookup")) input.lookup();
  if (currentKind === "role") refreshRoleMembers();
  if (
    currentKind === "timeline" &&
    record?.version !== data.timeline?.version &&
    !$("reason")?.value &&
    !$("aiRequest")?.value &&
    !proposal &&
    editableValues().style === record?.style
  )
    actions.record("timeline");
}
actions.section = (kind) => {
  const prior = sectionOf(currentKind);
  pendingAccount = null;
  if (prior) {
    $("sec-" + prior).setAttribute("aria-expanded", "false");
    $("body-" + prior).hidden = true;
    $("body-" + prior).replaceChildren();
  }
  record = null;
  currentKind = prior === kind ? null : kind;
  if (!currentKind) {
    set("record", '<h2>Administration</h2><p class="muted">Open a section to view its records.</p>');
    resetAssistant();
    return;
  }
  $("sec-" + kind).setAttribute("aria-expanded", "true");
  openRecords(kind);
};
actions.userView = (kind) => {
  if (kind === currentKind || sectionOf(currentKind) !== "user") return;
  if (currentKind === "user") {
    // Retain the actual form only while switching between Accounts and Roles.
    // Its contents, including an unsaved password, never enter browser storage.
    pendingAccount = { record, search: $("lookup").value, nodes: [...$("record").childNodes] };
  }
  openRecords(kind);
  document.querySelector(`[data-act="userView"][aria-pressed="true"]`)?.focus({ preventScroll: true });
};
actions.viewMember = (id) => {
  if (pendingAccount?.record.id === id) return actions.userView("user");
  pendingAccount = null;
  openRecords("user", id);
};
function openRecords(kind, id) {
  currentKind = kind;
  const body = $("body-" + sectionOf(kind));
  body.hidden = false;
  const tabs =
    sectionOf(kind) === "user"
      ? `<div class="user-views" role="group" aria-label="Manage users">
    <button type="button" data-act="userView" data-id="user" aria-pressed="${kind === "user"}">Accounts</button>
    <button type="button" data-act="userView" data-id="role" aria-pressed="${kind === "role"}">Roles</button>
    </div>`
      : "";
  body.innerHTML = settingKey(kind)
    ? `<small>${kind === "timeline" ? "Operations and DSS test timelines" : "Applies to every execution"}</small>`
    : `${tabs}<input id="lookup" type="search" aria-label="Search records" placeholder="Search ${recordTypes[kind][0].toLowerCase()}"><div id="records"></div>`;
  if (kind === "user" && pendingAccount) {
    record = pendingAccount.record;
    $("lookup").value = pendingAccount.search;
    $("record").replaceChildren(...pendingAccount.nodes);
    pendingAccount = null;
    const selected = selectedRoles();
    $("roleChoices").innerHTML = roleChoices(selected, !!record.id && record.id === data.builtinAdmin);
    resetAssistant();
  } else actions.record(id ?? registry(kind)[0]?.id ?? "");
  refreshAdmin();
}
input.lookup = () => {
  if (!$("lookup")) return;
  const term = $("lookup").value.trim().toLowerCase();
  const test = (item) => JSON.stringify(item).toLowerCase().includes(term);
  if (currentKind === "audit") {
    const html =
      (data.audit || [])
        .filter(test)
        .map(
          (x) =>
            `<details><summary>${utc(x.at)} · ${esc(x.actor)} · ${esc(x.kind)} / ${esc(x.target)}</summary>${json(x)}</details>`,
        )
        .join("") || "<p>No matching audit entries</p>";
    if ($("record")._audit !== html) {
      $("record")._audit = html;
      $("record").innerHTML = "<h2>Audit history</h2>" + html;
    }
    return;
  }
  const items = registry(currentKind).filter(test);
  const html =
    btn("record", "+ New " + recordTypes[currentKind][1], "create-record", "", !can("admin")) +
    (items
      .map((x) =>
        currentKind === "role"
          ? `<button class="record-link role-link" type="button" data-act="record" data-id="${esc(x.id)}" aria-current="false"><span>${esc(x.label)}</span><small>${esc(x.id)}</small></button>`
          : `<button class="record-link" type="button" data-act="record" data-id="${esc(x.id)}" aria-current="false"><i class="${x.enabled ? "online" : ""}"></i><span>${esc(x.id)}</span>${x.enabled ? "" : "<small>Disabled</small>"}</button>`,
      )
      .join("") ||
      (currentKind === "role" && !term
        ? "<small>Create a custom role by combining built-in permissions.</small>"
        : "<small>No matching records</small>"));
  if ($("records")._last !== html) $("records").innerHTML = $("records")._last = html;
  for (const button of $("records").querySelectorAll(".record-link"))
    button.setAttribute("aria-current", String(button.dataset.id === record?.id));
};
function stylePicker(active) {
  return `<fieldset class="style-picker"><legend>${page === "admin" ? "Chart appearance" : "Timeline style"}</legend>
    ${Object.entries(styleNames)
      .map(
        ([id, name]) => `<label class="style-option">
    <span class="style-demo" data-timeline-style="${id}" aria-hidden="true">
     <span class="sample-scale"><span>08:00</span><span>09:00</span><span>10:00</span></span>
     <i></i><b class="demo-run"></b><b class="demo-next"></b><b class="demo-alert"></b>
    </span>
    <span class="style-name"><input type="radio" name="timelineStyle" value="${id}" ${active === id ? "checked" : ""}>${name}${id === "classic" ? "<small>Default</small>" : ""}</span></label>`,
      )
      .join("")}
    </fieldset>`;
}
actions.record = (id) => {
  const kind = currentKind;
  $("record")._audit = null;
  if (kind === "audit") {
    resetAssistant();
    input.lookup();
    return;
  }
  record =
    kind === "settings"
      ? data.limits
      : kind === "timeline"
        ? data.timeline || { id: "timeline", style: "classic", version: 0 }
        : registry(kind).find((x) => x.id === id) || {};
  const r = record;
  const builtin = kind === "user" && !!id && id === data.builtinAdmin;
  resetAssistant();
  if ($("records")) input.lookup();
  let html = `<div class="record-heading"><div><small>${recordTypes[kind][0]}</small><h2>${esc(id || "New " + recordTypes[kind][1])}</h2></div>${check("enabled", "Enabled", r.enabled ?? true, builtin)}</div>
    <div class="grid">${txt("key", "Stable ID", id, "text", id ? "readonly" : "")}${txt("display", "Display name", r.label)}</div>`;
  const dssIds = registry("simulator").map((d) => d.id);
  if (kind === "role") {
    html = roleEditor(r);
  } else if (currentKind === "satellite") {
    html += `<p>Context ${esc(id || "—")} · ${satBy(id)?.healthy ? "Healthy" : "Offline"}</p><div class="grid">${select("dss", "Operations DSS", dssIds, r.dss)}${select("testDSS", "Development DSS", dssIds, r.test)}
  ${txt("services", "Services, comma separated", r.service?.join(", ") || "Antenna-1, Antenna-2")}${txt("resources", "Resources, comma separated", r.resource?.join(", ") || "Receiver-A, Receiver-B")}</div>
  ${check("share", "Approve named DSS sharing exception for operations and development", r.shared)}<p>${esc(r.reason)}</p>
  <details><summary>Approved procedures and dependencies</summary>${json(data.revisions.filter((p) => p.active && [id, "*"].includes(p.sat)).map((p) => p.folder + "/" + p.name + " · " + short(p.id)))}${json(data.bookings.filter((b) => b.satellite === id).map((b) => b.id + " · " + b.state))}</details>`;
  } else if (currentKind === "user") {
    html += `<div class="role-heading"><h3>Roles</h3>${btn("userView", "Manage roles", "plain", "role", !can("admin"))}</div>
  <div class="grid role-choices" id="roleChoices">${roleChoices(r.roles || [], builtin)}</div>
  ${txt("scope", "Satellite IDs, comma separated", r.satellites?.join(", "))}${publicDemo ? "" : txt("credential", "New password", "", "password", 'autocomplete="new-password"')}
  <p>${builtin ? "The built-in administrator must stay enabled. " : ""}Saving revokes all sessions for this account. Administrators have all satellite permissions.</p>
  ${
    id && !r.enabled
      ? data.bookings
          .filter((b) => b.controller === id && active(b))
          .map((b) =>
            btn(
              "recover",
              "Release disabled owner · " + b.satellite + " · " + b.procedure,
              "danger",
              b.id,
            ),
          )
          .join("")
      : ""
  }`;
  } else if (currentKind === "simulator") {
    html +=
      select(
        "endpoint",
        "Provisioned endpoint",
        ["dss-a", "dss-b", "dss-c", "test-dss-a", "test-dss-b", "test-dss-c"],
        r.endpoint,
      ) +
      `<p>GENERIC · private HTTP / TCP</p>${json(data.satellites.filter((s) => [s.dss, s.test].includes(id)))}${btn("probe", "Test assigned connection", "", "", !can("admin") || !id)}<div id="probeResult"></div>`;
  } else if (currentKind === "timeline") {
    html =
      `<h2>Timeline style</h2><p class="muted">Save a personal style for your operations and DSS test timelines. Your open timelines update automatically.</p>` +
      stylePicker(r.style);
  } else {
    html = `<h2>Read-only monitors per execution</h2>${txt("monitors", "Maximum distinct identities", data.limits.monitors, "number", 'min="1" max="128"')}<p>Lowering the limit preserves occupied seats until users leave or their lease expires. New joins wait for capacity.</p>`;
  }
  $("record").replaceChildren();
  set(
    "record",
    html +
      txt("reason", "Reason for change") +
      `<div class="row admin-actions">${btn("adminSave", kind === "role" ? "Save role" : "Save", "primary", "", !can("admin"))}${id && !builtin && !settingKey(kind) ? btn("delete", kind === "role" ? "Delete role" : "Delete", "danger", "", !can("admin")) : ""}</div>${can("admin") ? "" : "<p>Administrator access required.</p>"}`,
  );
  if (kind === "role") refreshRoleMembers();
};
actions.probe = async () => {
  const s = data.satellites.find((v) => [v.dss, v.test].includes(record.id));
  if (!s) throw Error("No satellite assigned");
  const res = await api("dss", { sat: s.id, test: s.test === record.id });
  set(
    "probeResult",
    meta({
      Target: res.destination,
      Scenario: res.state.scenario_id,
      Transport: res.state.transport,
      Tick: res.state.tick,
    }),
  );
};
actions.delete = () =>
  dialog(
    "Delete " + record.id + "?",
    `<p>References and active work are checked before removal.</p>${btn("adminSave", "Confirm deletion", "danger", "delete")}`,
  );
actions.settle = (id) =>
  dialog(
    "Reconcile a lost worker?",
    targetTitle(runBy(id)) +
      `<p>Only a witnessed replacement with no outstanding command outcomes can be released. The session closes as ERROR with a missing final ASRUN. No command will be retried.</p>` +
      txt("settleReason", "Incident reference and evidence reviewed") +
      btn("settleConfirm", "Record loss and release slot", "danger", id),
  );
actions.settleConfirm = async (id) => {
  const r = runBy(id);
  if (!r || r.state !== "Uncertain") throw Error("Check the execution state");
  await api("settle", { id, execution: r.execution_id, reason: $("settleReason").value });
  actions.dismiss();
  await synchronize();
  adminUI();
};
actions.recover = (id) =>
  dialog(
    "Release this disabled owner?",
    targetTitle(runBy(id)) +
      txt("recoveryReason", "Incident reference and reason") +
      btn("recoverConfirm", "Release ownership", "danger", id),
  );
actions.recoverConfirm = async (id) => {
  const r = runBy(id),
    reason = $("recoveryReason").value;
  actions.dismiss();
  await api("recover", { id, reason, owner: record.id, epoch: r.epoch });
  await synchronize();
  actions.record(record.id);
};
function editableValues() {
  if (currentKind === "timeline")
    return { style: document.querySelector('input[name="timelineStyle"]:checked').value };
  if (currentKind === "settings") return { monitors: Number($("monitors").value) };
  const fields = { label: $("display").value };
  if (!record.id) fields.id = $("key").value;
  if (currentKind === "role")
    return { ...fields, grants: Object.keys(permissions).filter((id) => $("grant_" + id).checked) };
  fields.enabled = $("enabled").checked;
  if (currentKind === "user")
    Object.assign(fields, {
      roles: selectedRoles(),
      satellites: csv("scope"),
    });
  if (currentKind === "satellite")
    Object.assign(fields, {
      dss: $("dss").value,
      test: $("testDSS").value,
      service: csv("services"),
      resource: csv("resources"),
    });
  if (currentKind === "simulator") fields.endpoint = $("endpoint").value;
  return fields;
}
actions.adminSave = async (action, button) => {
  if (publicDemo) return toast("Available in the full installation");
  const kind = currentKind,
    before = record,
    setting = settingKey(kind);
  const id = setting || $("key").value;
  const fields = editableValues();
  delete fields.id;
  const guards = {};
  if (kind === "timeline") guards.account = identity;
  if (kind === "user") {
    guards.roleVersions = Object.fromEntries(
      [...document.querySelectorAll("#roleChoices input[data-version]:checked")].map((el) => [
        el.value,
        Number(el.dataset.version),
      ]),
    );
  }
  if (kind === "role" && action !== "delete") {
    if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/.test(id))
      return toast(
        "Enter a role ID starting with a letter or number. Use up to 64 letters, numbers, dots, colons, underscores or hyphens.",
      );
    if (!fields.grants.length) return toast("Select at least one permission.");
    const members = roleMembers(id)
      .map((m) => m.id)
      .sort();
    const changed =
      record.id &&
      JSON.stringify([...fields.grants].sort()) !== JSON.stringify([...record.grants].sort());
    if (members.length && changed && action !== "confirmRole") {
      dialog(
        "Change role permissions?",
        `<p>${esc(record.label)} will grant <strong>${permissionNames(fields.grants)}</strong>.</p>
        <p>Saving signs out ${members.length} assigned ${members.length === 1 ? "user" : "users"}.</p><p>${esc(members.join(", "))}</p>
        ${btn("adminSave", "Confirm role change", "primary", "confirmRole")}`,
      );
      $("modal").querySelector('[data-id="confirmRole"]').dataset.members = JSON.stringify(members);
      return;
    }
    if (action === "confirmRole") guards.members = JSON.parse(button.dataset.members);
    else if (changed) guards.members = [];
  }
  if (kind === "user") fields.password = $("credential").value;
  if (kind === "satellite") fields.shared = $("share").checked;
  actions.dismiss();
  const saved = await api("admin", {
    ...guards,
    id,
    kind: setting ? "settings" : kind,
    fields,
    reason: $("reason").value,
    version: record.version || 0,
    delete: action === "delete",
  });
  toast(
    kind === "role"
      ? action === "delete"
        ? "Role deleted"
        : "Role saved"
      : kind === "timeline"
        ? "Your timeline style was saved"
        : "Configuration saved",
  );
  await synchronize();
  if (signed && currentKind === kind && record === before) {
    // Use the committed version even if a background state request is still in flight.
    if (setting) data[kind === "timeline" ? "timeline" : "limits"] = saved;
    else {
      const list = registry(kind).filter((r) => r.id !== id);
      if (action !== "delete") list.push(saved);
      data.registry[kind] = list.sort((a, b) => a.id.localeCompare(b.id));
    }
    actions.record(action === "delete" ? registry(kind)[0]?.id || "" : id);
    refreshAdmin();
  }
};
const exampleRequest = {
  user: "Set the display name to Operations lead.",
  role: "Give the flight team Monitor and DSS permissions.",
  satellite: "Add Receiver-C to the existing resources.",
  simulator: "Rename this simulator to Payload test bench.",
  settings: "Allow four monitors per execution.",
  timeline: "Choose a dark style for the night shift.",
};
function resetAssistant(message = "") {
  assistantTurn++;
  proposal = null;
  $("aiReview").hidden = true;
  $("aiReview").replaceChildren();
  const editable = !!currentKind && currentKind !== "audit";
  const allow = !publicDemo && editable && can("admin");
  $("aiControls").disabled = !allow;
  $("askAssistant").innerHTML = "Suggest changes " + adminIcon("M5 12h14m-6-6 6 6-6 6");
  $("askAssistant").disabled = !allow;
  $("aiTarget").textContent = currentKind
    ? recordTypes[currentKind][0] +
      (settingKey(currentKind) || !editable ? "" : " · " + (record?.id || "New record"))
    : "No record selected";
  if (!message) {
    $("aiRequest").value = "";
    $("aiToken").value = "";
  }
  $("aiRequest").placeholder = exampleRequest[currentKind] || "Select an editable record.";
  $("aiMessage").textContent =
    message ||
    (!can("admin")
      ? "Sign in as an administrator to request a suggestion."
      : !editable
        ? "Select an editable record. Audit history is read only."
        : "");
  if (!allow) $("aiToken").value = "";
}
const formatChange = (k, v) => {
  if (k === "style") return styleNames[v] || v;
  if (typeof v === "boolean") return v ? "Enabled" : "Disabled";
  return (Array.isArray(v) ? v.join(", ") : String(v)) || "Empty";
};
function draftMatches(d) {
  if (!d || d.kind !== currentKind || d.record !== record || !can("admin")) return false;
  const stored =
    currentKind === "settings"
      ? data.limits
      : currentKind === "timeline"
        ? data.timeline
        : registry(currentKind).find((r) => r.id === record.id);
  return (
    (stored?.version || 0) === (record.version || 0) &&
    JSON.stringify(editableValues()) === JSON.stringify(d.current)
  );
}
actions.askAssistant = async () => {
  if (!can("admin") || !record || currentKind === "audit" || $("askAssistant").disabled) return;
  for (const id of ["aiBudget", "aiToken", "aiRequest"]) if (!$(id).reportValidity()) return;
  const request = $("aiRequest").value.trim(),
    apiToken = $("aiToken").value.trim();
  const password = $("credential")?.value;
  if (!request || !apiToken) return toast("Enter an API token and describe the change.");
  if (request.includes(apiToken) || (password && request.includes(password)))
    return toast("Remove credentials from your request.");
  const draft = { kind: currentKind, record, current: editableValues() };
  resetAssistant("Preparing a draft…");
  const turn = assistantTurn;
  $("aiToken").value = "";
  $("aiControls").disabled = true;
  $("askAssistant").disabled = true;
  $("askAssistant").textContent = "Requesting suggestion…";
  try {
    const result = await api(
      "admin_suggest",
      {
        kind: currentKind,
        id: settingKey(currentKind) || record.id || "",
        version: record.version || 0,
        current: draft.current,
        request,
        apiToken,
        model: $("aiModel").value,
        effort: $("aiEffort").value,
        budget: Number($("aiBudget").value),
      },
      75000,
    );
    if (turn !== assistantTurn) return;
    if (!draftMatches(draft))
      return resetAssistant("Record changed. Reopen it and request a new suggestion.");
    if (result.changes.roles?.some((role) => !$("role_" + role)))
      return resetAssistant("The role list changed. Reopen the account and request a new suggestion.");
    const changes = Object.entries(result.changes);
    $("aiMessage").textContent =
      (result.tokens ? result.tokens.toLocaleString() + " tokens used · " : "") + "No changes saved";
    proposal = { ...draft, changes };
    set(
      "aiReview",
      `<h3>Suggested changes</h3><p>${esc(result.summary)}</p>
      ${changes.map(([k, v]) => `<div class="change-line"><b>${esc(fieldNames[k])}</b><del>${esc(formatChange(k, draft.current[k]))}</del><ins>${esc(formatChange(k, v))}</ins></div>`).join("")}
      <div class="row">${changes.length ? btn("applyDraft", "Apply to form", "primary") : ""}${btn("discardDraft", "Discard")}</div>`,
    );
    $("aiReview").hidden = false;
    $("aiReview").scrollIntoView({ block: "nearest" });
  } catch (error) {
    if (turn === assistantTurn)
      $("aiMessage").textContent = error.status
        ? error.message
        : "The assistant could not respond. No changes were saved.";
  } finally {
    if (turn === assistantTurn) {
      $("aiControls").disabled = false;
      $("askAssistant").disabled = false;
      $("askAssistant").innerHTML = "Suggest changes " + adminIcon("M5 12h14m-6-6 6 6-6 6");
    }
  }
};
actions.discardDraft = () => resetAssistant("Suggestion discarded.");
actions.applyDraft = () => {
  if (!draftMatches(proposal)) return resetAssistant("Record changed. Request a new suggestion.");
  const ids = {
    id: "key",
    label: "display",
    satellites: "scope",
    test: "testDSS",
    service: "services",
    resource: "resources",
  };
  for (const [name, v] of proposal.changes) {
    if (!Object.hasOwn(proposal.current, name)) continue;
    if (name === "roles")
      document
        .querySelectorAll("#roleChoices input")
        .forEach((el) => (el.checked = v.includes(el.value)));
    else if (name === "grants")
      Object.keys(permissions).forEach((id) => ($("grant_" + id).checked = v.includes(id)));
    else if (name === "enabled") $("enabled").checked = v;
    else if (name === "style") {
      for (const radio of document.querySelectorAll('input[name="timelineStyle"]'))
        radio.checked = radio.value === v;
    } else $(ids[name] || name).value = Array.isArray(v) ? v.join(", ") : v;
  }
  resetAssistant("Draft applied. Review the form and select Save to commit.");
  $("record").scrollIntoView({ block: "nearest" });
};
pages.admin = { mount: adminUI, refresh: refreshAdmin };
