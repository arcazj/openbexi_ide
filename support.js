"use strict";

// A question is independent of the record editor in Administration. Attachments
// are snapshots. Polling a newer DSS sample cannot silently change what is sent.
let supportVersion = 0,
  supportDraft = null;
function supportRail() {
  return panelGrip("ai", "aiPanel", "AI assistant") + assistantPanel();
}
function supportFields() {
  const dev = page === "development";
  return `<div class="support-examples">
    ${btn("exampleQuestion", dev ? "Review draft" : "Explain entry", "plain", "0")}
    ${btn("exampleQuestion", dev ? "Plan tests" : "Check trend", "plain", "1")}</div>
    <label>Question<textarea id="aiRequest" maxlength="3000" required
      placeholder="${dev ? "How could I improve this SPELL procedure?" : "What could explain this reading?"}"></textarea></label>
    <div class="attachment">${btn("attachPreview", dev ? "Attach source" : "Attach DSS snapshot", "plain")}
    <span id="attachmentStatus">Question only</span></div>
    <details id="attachedText" hidden><summary>Review attachment</summary><pre id="attachedBody"></pre>
    ${btn("detachPreview", "Remove attachment", "plain")}</details>
    <button id="askAssistant" type="button" class="primary wide" data-act="askSupport">Ask assistant ${adminIcon("M5 12h14m-6-6 6 6-6 6")}</button>`;
}
function supportBinding() {
  const target = page === "development" ? { sat: $("editorSat").value, test: true } : destination();
  return { ...target, destination: satBy(target.sat)?.[target.test ? "test" : "dss"] };
}
function beginSupport() {
  supportVersion++;
  supportDraft = null;
  const dev = page === "development",
    target = supportBinding();
  const enabled =
    !!target.destination &&
    (target.test
      ? can("developer", "engineer")
      : can("developer", "engineer", "controller", "monitor", "dss"));
  change.aiModel();
  $("aiControls").disabled = publicDemo || !enabled;
  $("aiToken").value = $("aiRequest").value = "";
  $("aiTarget").textContent =
    (dev ? "SPELL Development" : "DSS") +
    " · " +
    target.sat +
    (signed && target.destination ? " / " + target.destination : "");
  $("aiMessage").textContent = enabled
    ? ""
    : signed
      ? "Workspace access required."
      : "Sign in to ask the assistant.";
  $("aiReview").hidden = true;
  $("askAssistant").disabled = publicDemo || !enabled;
  set("aiReview", "");
  actions.detachPreview();
}
actions.exampleQuestion = (id) => {
  const examples =
    page === "development"
      ? [
          "Review the attached SPELL source for errors and propose a corrected procedure.",
          "Suggest DSS tests for this procedure, including failure and recovery.",
        ]
      : [
          "Explain this database entry and how I can check it in the simulator.",
          "Review this telemetry trend and suggest what to check next.",
        ];
  $("aiRequest").value = examples[Number(id)];
  $("aiRequest").focus();
};
actions.detachPreview = () => {
  $("attachedBody").textContent = "";
  $("attachedText").hidden = true;
  $("attachmentStatus").textContent = "Question only";
};
actions.attachPreview = () => {
  let body;
  if (page === "development") {
    body = $("editor").value;
    if (!body.trim()) throw Error("Open or enter a procedure first.");
  } else {
    if (!currentDSS || !dbView) throw Error("Wait for the selected simulator.");
    const key = $("plot").dataset.channel;
    body = JSON.stringify(
      {
        selectedEntry: selectedEntry(),
        simulator: currentDSS.destination,
        channel: currentDSS.state.telemetry.find((t) => t.item_id === key),
        recentValues: (trend[key] || []).slice(-12),
        commands: currentDSS.commands.slice(0, 5).map(({ command, result, at }) => ({ command, result, at })),
      },
      null,
      2,
    );
  }
  if (new TextEncoder().encode(body).length > 32768) throw Error("The attachment exceeds 32 KB.");
  $("attachedBody").textContent = body;
  $("attachedText").hidden = false;
  $("attachedText").open = true;
  $("attachmentStatus").textContent = "Snapshot attached";
};
actions.askSupport = async () => {
  if (!signed || $("aiControls").disabled) return;
  for (const id of ["aiBudget", "aiToken", "aiRequest"]) if (!$(id).reportValidity()) return;
  const request = $("aiRequest").value.trim(),
    apiToken = $("aiToken").value.trim();
  const context = $("attachedBody").textContent,
    target = supportBinding(),
    turn = ++supportVersion;
  if (!request || !apiToken) throw Error("Enter your question and API token.");
  if (request.includes(apiToken) || context.includes(apiToken))
    throw Error("Remove credentials from the question and attachment.");
  const draft = { name: $("name")?.value, revision: editingRev, context };
  const payload = {
    ...target,
    page,
    request,
    context,
    apiToken,
    model: $("aiModel").value,
    effort: $("aiEffort").value,
    budget: Number($("aiBudget").value),
  };
  supportDraft = null;
  $("aiToken").value = "";
  $("aiControls").disabled = true;
  $("aiMessage").textContent = "Waiting for the assistant…";
  $("aiReview").hidden = true;
  try {
    const result = await api("workspace_support", payload, 75000);
    if (turn !== supportVersion) return;
    $("aiMessage").textContent = "Response received · " + result.tokens + " tokens";
    let text = `<p class="support-answer">${esc(result.summary)}</p>`;
    if (result.suggestion && page === "development" && context) {
      supportDraft = { ...draft, after: result.suggestion };
      text += `<details open><summary>Proposed source</summary><pre>${esc(result.suggestion)}</pre></details>
        ${btn("applySource", "Apply to draft", "primary")}`;
    } else if (result.suggestion && page === "dss") {
      text += `<h3>Suggested check</h3><p class="support-answer">${esc(result.suggestion)}</p>`;
    }
    set("aiReview", text);
    $("aiReview").hidden = false;
  } catch (error) {
    if (turn === supportVersion)
      $("aiMessage").textContent = error.status ? error.message : "Could not contact the assistant.";
  } finally {
    if (turn === supportVersion) $("aiControls").disabled = false;
  }
};
actions.applySource = (_, button) => {
  const draft = supportDraft;
  if (
    !draft ||
    draft.name !== $("name").value ||
    draft.revision !== editingRev ||
    $("editor").value !== (draft.applied ? draft.after : draft.context)
  )
    throw Error("The draft changed. Attach the current source and ask again.");
  draft.applied = !draft.applied;
  $("editor").value = draft.applied ? draft.after : draft.context;
  input.editor();
  actions.detachPreview();
  button.textContent = draft.applied ? "Undo AI edit" : "Apply to draft";
  $("aiMessage").textContent = draft.applied
    ? "Draft updated locally. Review before saving."
    : "Original draft restored.";
};

// Keep the working copy separate from the live, versioned dictionary.
let dbView = null,
  dictionaryRequest = 0,
  pendingDictionary = null;
function databasePanel() {
  return `<aside class="pane" id="databasePanel" aria-label="Command and telemetry database">
    <h2>${adminIcon("M3 5c0-4 18-4 18 0s-18 4-18 0M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0")}DSS database</h2>
    <div class="db-body">
    <div id="databaseStatus" role="status"></div>
    <div class="db-tools">${btn("loadDBFile", "Load JSON")}${btn("exportDB", "Export JSON")}</div>
    <input id="databaseFile" type="file" accept=".json,application/json" hidden>
    <div id="databaseTabs" class="db-tabs"></div>
    ${txt("databaseSearch", "Find an entry", "", "search", 'placeholder="Name, alias or description"')}
    <div id="databaseList" aria-label="Definitions"></div>
    <div id="databaseEntry"></div>
    <div id="databaseActions" class="row"></div>
    </div></aside>`;
}
function dbKey(section) {
  return section === "commands" ? "name" : "item_id";
}
function selectedEntry() {
  return dbView?.draft[dbView.section].find((x) => x[dbKey(dbView.section)] === dbView.key);
}
function liveEntry(section, key) {
  return dbView?.database[section].find((x) => x[dbKey(section)] === key);
}
function databaseName(section, key) {
  const alias = liveEntry(section, key)?.alias;
  return alias ? `${esc(alias)}<small class="native-id">${esc(key)}</small>` : esc(key);
}
function databaseMatches(section, key, query) {
  const row = liveEntry(section, key);
  return [key, row?.alias, row?.description].some((v) => v?.toLowerCase().includes(query.toLowerCase()));
}
function channelButton(key) {
  const row = liveEntry("telemetry", key);
  return (
    btn("plot", row?.alias || key, "plain", key) +
    (row?.alias ? `<small class="native-id">${esc(key)}</small>` : "")
  );
}
function warningBadge(t) {
  const row = liveEntry("telemetry", t.item_id),
    value = t.engineering?.value;
  if (!row || typeof value !== "number") return "";
  const alert =
    row.low != null && value < row.low ? "Low" : row.high != null && value > row.high ? "High" : "";
  return alert ? ` <strong class="db-warning">${alert}</strong>` : "";
}
function channelInfo(key) {
  const row = liveEntry("telemetry", key);
  if (!row) return "";
  return (
    `<p>${esc(row.description)}</p>` +
    (row.low != null || row.high != null
      ? `<small>Display range ${esc(row.low ?? "−∞")} to ${esc(row.high ?? "∞")} ${esc(row.unit)}</small>`
      : "")
  );
}
function demoDictionary() {
  return {
    destination: "DEMO",
    version: 0,
    editable: false,
    database: {
      schema: "spell.dss/1",
      revision: "demo",
      digest: "demo",
      commands: ["CMD1", "CMD2", "CMD3"].map((name) => ({ name, alias: "", description: "Example command" })),
      telemetry: ["POWER.BUS_VOLTAGE", "POWER.CURRENT", "THERMAL.TEMP"].map((item_id) => ({
        item_id,
        alias: "",
        description: "Example parameter",
        low: null,
        high: null,
      })),
    },
  };
}
function dirtyDatabase() {
  return dbView && JSON.stringify(dbView.database) !== JSON.stringify(dbView.draft);
}
function confirmDatabaseSwitch() {
  if (!dirtyDatabase() || confirm("Discard unsaved database changes and switch simulators?")) return true;
  $("spacecraft").value = dbView.target.sat;
  $("sandbox").value = dbView.target.test ? "test" : "ops";
  return false;
}
async function loadDatabase(keep = false) {
  const ticket = ++dictionaryRequest,
    target = destination(),
    old = keep && dbView;
  dbView = pendingDictionary = null;
  for (const id of ["databaseTabs", "databaseList", "databaseEntry", "databaseActions"]) set(id, "");
  if (!keep) $("databaseSearch").value = "";
  $("databaseStatus").textContent = "Reading definitions…";
  try {
    const result = signed ? await api("dss_database", target) : demoDictionary();
    if (ticket !== dictionaryRequest) return;
    dbView = {
      ...result,
      target,
      draft: structuredClone(result.database),
      section: old?.section || "commands",
      key: old?.key,
    };
    if (!selectedEntry()) dbView.key = dbView.database[dbView.section][0][dbKey(dbView.section)];
    renderDatabase();
    if (currentDSS) input.filterTM();
  } catch (error) {
    if (ticket === dictionaryRequest)
      set("databaseStatus", esc(error.message) + " " + btn("reloadDB", "Retry", "plain"));
  }
}
function checkDatabaseVersion(result) {
  if (!dbView || !signed || !result.destination) return;
  if (result.destination === dbView.destination && !(result.database_version > dbView.version)) return;
  if (!dirtyDatabase() && !pendingDictionary) return void loadDatabase(true);
  dbView.stale = true;
  updateDatabaseActions();
}
actions.reloadDB = () => {
  if (!dirtyDatabase() || confirm("Discard unsaved edits and reload this database?"))
    return loadDatabase(true);
};
function renderDatabase() {
  const v = dbView;
  set(
    "databaseTabs",
    ["commands", "telemetry"]
      .map(
        (key, i) =>
          `<button type="button" data-act="dbTab" data-id="${key}" aria-pressed="${key === v.section}">${i ? "Telemetry" : "Commands"} <small>${v.draft[key].length}</small></button>`,
      )
      .join(""),
  );
  input.databaseSearch();
  renderEntry();
  updateDatabaseActions();
}
function updateDatabaseActions() {
  const v = dbView,
    dirty = dirtyDatabase();
  $("databaseStatus").textContent =
    v.destination +
    " · " +
    (v.stale
      ? "New version available"
      : "v" + v.version + (dirty ? " · Edited" : v.editable ? "" : " · Read only"));
  const disabled = !v.editable || v.stale;
  $("databasePanel").querySelector('[data-act="loadDBFile"]').disabled = disabled;
  set(
    "databaseActions",
    (v.editable ? btn("reviewDB", "Review changes", "primary", "", !dirty || disabled) : "") +
      btn("reloadDB", v.stale ? "Reload" : "Discard", "plain", "", !dirty && !v.stale),
  );
}
input.databaseSearch = () => {
  if (!dbView) return;
  const { draft, section, key } = dbView,
    field = dbKey(section),
    query = $("databaseSearch").value.trim().toLowerCase();
  const names = draft[section].filter((row) =>
    [row[field], row.alias, row.description].some((v) => v.toLowerCase().includes(query)),
  );
  set(
    "databaseList",
    names
      .map(
        (row) => `<button type="button" data-act="dbEntry" data-id="${esc(row[field])}"
    aria-pressed="${row[field] === key}">${esc(row[field])}${row.alias ? `<small>${esc(row.alias)}</small>` : ""}</button>`,
      )
      .join("") || "<p>No matching entries</p>",
  );
};
actions.dbTab = (section) => {
  if (!dbView || dbView.section === section) return;
  dbView.section = section;
  dbView.key = dbView.draft[section][0][dbKey(section)];
  $("databaseSearch").value = "";
  $("databaseList").scrollTop = 0;
  renderDatabase();
};
actions.dbEntry = (name) => {
  dbView.key = name;
  renderDatabase();
  if (dbView.section === "telemetry" && currentDSS) actions.plot(name);
};
function renderEntry() {
  const v = dbView,
    row = selectedEntry(),
    tm = v.section === "telemetry";
  const { alias, description, low, high, ...definition } = row;
  const numeric = tm && !["STRING", "BOOLEAN"].includes(row.engineering_type);
  const fields = tm
    ? [row.engineering_type, row.unit]
    : [row.effect, row.arguments && row.arguments.length + " arguments"];
  set(
    "databaseEntry",
    `<h3>${esc(v.key)}</h3><small>${esc(fields.filter(Boolean).join(" · "))}</small>
    <details><summary>Packet definition</summary>${json(definition)}</details>
    <fieldset ${v.editable ? "" : "disabled"}>
    ${txt("dbAlias", "SPELL alias", alias, "text", 'maxlength="64" placeholder="Optional name"')}
    <label>Description<textarea id="dbDescription" maxlength="400" rows="2">${esc(description)}</textarea></label>
    ${numeric ? `<div class="grid">${txt("dbLow", "Low warning", low ?? "", "number", 'step="any"')}${txt("dbHigh", "High warning", high ?? "", "number", 'step="any"')}</div>` : ""}
    </fieldset>`,
  );
}
for (const [id, field] of Object.entries({
  dbAlias: "alias",
  dbDescription: "description",
  dbLow: "low",
  dbHigh: "high",
})) {
  input[id] = () => {
    const el = $(id);
    selectedEntry()[field] = el.type === "number" ? (el.value === "" ? null : el.valueAsNumber) : el.value;
    updateDatabaseActions();
    input.databaseSearch();
  };
}
actions.exportDB = () => {
  if (!dbView) return;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(dbView.database, null, 2) + "\n"], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = dbView.destination + "-database-v" + dbView.version + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
};
actions.loadDBFile = () => {
  if (dbView?.editable) $("databaseFile").click();
};
change.databaseFile = async () => {
  const input = $("databaseFile"),
    file = input.files[0],
    v = dbView;
  input.value = "";
  if (!file || !v?.editable) return;
  if (file.size > 65536) throw Error("Load a database export smaller than 64 KB.");
  let incoming;
  try {
    incoming = JSON.parse(await file.text());
  } catch {
    throw Error("The selected file is not valid JSON.");
  }
  if (v === dbView) await previewDatabase(incoming, file.name);
};
actions.reviewDB = () => previewDatabase(dbView.draft, "Edited definitions");
function databasePayload(v, database) {
  return { ...v.target, destination: v.destination, version: v.version, database };
}
async function previewDatabase(database, label) {
  const v = dbView;
  if (!v.editable || v.stale) return;
  const snapshot = JSON.stringify(v.draft);
  const review = await api("preview_database", databasePayload(v, database));
  if (v !== dbView || snapshot !== JSON.stringify(v.draft)) return toast("Draft changed. Review it again.");
  const changes = [];
  for (const section of ["commands", "telemetry"]) {
    for (const row of review.database[section]) {
      const name = row[dbKey(section)],
        before = liveEntry(section, name);
      for (const field of ["alias", "description", "low", "high"])
        if (row[field] !== before[field])
          changes.push([esc(name), esc(field), esc(before[field] ?? "—"), esc(row[field] ?? "—")]);
    }
  }
  if (!changes.length) return toast("This database matches the saved version.");
  pendingDictionary = { v, database: review.database };
  set(
    "modal",
    `<h2>Review database changes</h2><p>${esc(label)} · ${esc(v.target.sat)} / ${esc(v.destination)} · v${v.version}</p>
    <div class="table db-diff">${table(["Entry", "Field", "Current", "Proposed"], changes)}</div>
    <p>Saving replaces the selected simulator's dictionary for all users. Running procedures keep their current names.</p>
    <div class="row">${btn("dismiss", "Cancel")}${btn("commitDatabase", "Save database", "primary")}</div>`,
  );
  $("modal").onclose = () => {
    pendingDictionary = null;
  };
  $("modal").showModal();
}
actions.commitDatabase = async (_, button) => {
  const pending = pendingDictionary;
  if (!pending || pending.v !== dbView || dbView.stale)
    throw Error("Reload the database and review the changes again.");
  button.disabled = true;
  try {
    const result = await api("save_database", databasePayload(dbView, pending.database));
    if (pending.v !== dbView) return;
    Object.assign(dbView, result, { draft: structuredClone(result.database), stale: false });
    pendingDictionary = null;
    $("modal").close();
    renderDatabase();
    if (currentDSS) displayDSS(currentDSS);
    toast("Saved " + result.destination + " database v" + result.version);
  } catch (error) {
    if (pending.v === dbView) {
      $("modal").close();
      if (error.status === 409) {
        dbView.stale = true;
        updateDatabaseActions();
      }
    }
    throw error;
  } finally {
    button.disabled = false;
  }
};
