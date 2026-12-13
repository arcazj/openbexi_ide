"use strict";

// Inspect syntax nodes, never evaluate expressions in a draft. Offsets in this
// module are UTF-16 offsets, matching the textarea and the server compiler.
function inspectSpell(source, catalog) {
  const issues = [], syntax = [], calls = [], jumps = [], steps = new Set();
  const aliases = new Map(), modules = new Map(), values = new Map(), local = new Set();
  const simulation = ["Send", "Slew", "ReadTLM", "ReadAllTLM", "WaitTLM"];
  const apiNames = new Set([...spellDefinitions.functions, ...simulation, "Step", "Goto", "AND", "OR", "Notify"]);
  const tm = new Set(["ReadTLM", "WaitTLM", "GetTM", "SetGroundParameter", "Verify",
    "GetLimits", "SetLimits", "DisableAlarm", "EnableAlarm", "IsAlarmed"]);
  const tc = new Set(["Send", "BuildTC", "SendAndVerify", "SendAndVerifyAdjLim"]);
  const text = (n) => n ? source.slice(n.from, n.to) : "";
  const error = (n, kind, message, fix) => {
    if (issues.length < 60) issues.push({ start: n.from, end: n.to, kind, message, fix });
  };
  const syntaxError = (n, message) => {
    if (syntax.length >= 20) return;
    let start = n.from, end = n.to;
    const line = source.slice(source.lastIndexOf("\n", start - 1) + 1, start).trimStart();
    if (/^(?:if|elif|else|for|while|def|class|try|except|finally|with)\b/.test(line) &&
        !line.includes(":") && (!source[start] || source[start] === "\n")) {
      end = start;
      start -= line.length;
      message = "Missing ':' after the statement.";
    } else if (start === end || !source.slice(start, end).trim()) {
      if (!source[start] || /\s/.test(source[start])) start = Math.max(0, start - 1);
      end = start + 1;
    }
    syntax.push({ start, end, kind: "Syntax", message });
  };
  // Offer a correction only for a unique near match. Otherwise ask the author to choose.
  function suggest(value, names) {
    if (value.length > 120) return;
    const input = value.toLowerCase(), close = [];
    for (const name of names) {
      const word = name.toLowerCase();
      if (input === word) return name;
      if (Math.abs(input.length - word.length) > 1 || input.length < 3) continue;
      let i = 0;
      while (i < input.length && input[i] === word[i]) i++;
      const a = input.slice(i), b = word.slice(i);
      if (a.slice(1) === b || a === b.slice(1) || a.slice(1) === b.slice(1) ||
          (a[0] === b[1] && a[1] === b[0] && a.slice(2) === b.slice(2))) close.push(name);
    }
    if (close.length === 1) return close[0];
    const sameInitial = close.filter((v) => v[0] === value[0]);
    return sameInitial.length === 1 ? sameInitial[0] : undefined;
  }
  function literal(n) {
    if (n?.name === "VariableName") n = values.get(text(n));
    if (n?.name !== "String" || n.firstChild) return;
    const match = /^[ru]?(['"])([^\n\\]*?)\1$/i.exec(text(n));
    if (match && !text(n).includes(match[1].repeat(3))) return match[2];
  }
  function importNames(n) {
    const statement = text(n).replace(/#[^\n]*/g, "").replace(/[()\\]/g, " ");
    const parts = /^(?:from\s+([\w.]+)\s+)?import\s+([\s\S]+)/.exec(statement);
    if (!parts) return;
    for (const entry of parts[2].split(",")) {
      const [name, alias] = entry.trim().split(/\s+as\s+/);
      if (!name || name === "*") continue;
      if (!parts[1] || parts[1] === "spell.lang") {
        const module = parts[1] ? parts[1] + "." + name : name;
        modules.set(alias || module, module);
      } else if (["spell.lang.functions", "spell.runtime", "openbexi_sim"].includes(parts[1])) {
        aliases.set(alias || name, name);
        if (parts[1] === "openbexi_sim" && !simulation.includes(name)) {
          const token = n.getChildren("VariableName").find((t) => text(t) === name);
          const match = suggest(name, simulation);
          if (token) error(token, "SPELL", "Unknown simulator function “" + name + "”.",
            match ? { replacement: match } : null);
        }
      } else local.add(alias || name);
    }
  }
  const tree = spellGrammar.parser.parse(source);
  tree.iterate({
    enter(ref) {
      if (ref.type.isError) {
        syntaxError(ref, "Incomplete or invalid expression. Check the punctuation and indentation.");
      } else if (ref.name === "ImportStatement") importNames(ref.node);
      else if (ref.name === "FunctionDefinition" || ref.name === "ClassDefinition") {
        local.add(text(ref.node.getChild("VariableName")));
      } else if (ref.name === "AssignStatement") {
        const n = ref.node;
        if (n.firstChild?.name === "VariableName") {
          const key = text(n.firstChild);
          local.add(key);
          // Reassigned variables and computed names are only known at execution.
          values.set(key, values.has(key) || n.lastChild?.name !== "String" ? undefined : n.lastChild);
        }
      } else if (ref.name === "CallExpression") calls.push(ref.node);
    },
  });
  function check(n, kind) {
    if (!n || !catalog) return;
    const value = literal(n);
    const names = kind === "Command" ? catalog.commands : catalog.telemetry;
    if (value == null || names.includes(value)) return;
    if (n.name === "VariableName") n = values.get(text(n));
    const match = suggest(value, names);
    const fix = literalFix(text(n), names, match);
    if (!issues.some((i) => i.start === n.from && i.kind === kind))
      error(n, kind, "Unknown " + (kind === "Command" ? "command" : "telemetry item") +
        " “" + value + "”.", fix);
  }
  // Split only immediate children. Nested calls, comments and commas inside
  // strings never become additional arguments.
  function argsOf(list) {
    const positional = [], named = new Map();
    let key = "", value = null, spread = false;
    for (let part = list.firstChild; part; part = part.nextSibling) {
      if (part.name === "Comment" || ["(", "["].includes(part.name)) continue;
      if ([",", ")", "]"].includes(part.name)) {
        if (value) {
          if (key) named.set(key, value);
          else positional.push(value);
        }
        key = ""; value = null;
      } else if (part.name === "AssignOp") {
        key = text(value); value = null;
      } else if (part.name === "*" || part.name === "**") spread = true;
      else value = part;
    }
    return { positional, named, spread };
  }
  const array = (n) => ["ArrayExpression", "TupleExpression"].includes(n?.name);
  for (const call of calls) {
    const fn = call.firstChild, list = call.getChild("ArgList");
    if (!list || list.lastChild?.name !== ")" || !["VariableName", "MemberExpression"].includes(fn?.name)) continue;
    const parts = text(fn).replace(/\s/g, "").split(".");
    const identifier = parts.pop(), owner = parts.join(".");
    const module = modules.get(owner) || owner;
    if (owner && !["spell.lang.functions", "openbexi_sim", "spell.runtime"].includes(module)) continue;
    if (!owner && local.has(identifier)) continue;
    const name = owner ? identifier : aliases.get(identifier) || identifier;
    if (!apiNames.has(name)) {
      if (!modules.has(name) && !["TIME", "DateTime", "File", "print", "input", "bin", "open"].includes(name)) {
        const likely = suggest(name, apiNames);
        if ((likely && (/^[A-Z]/.test(identifier) || likely.toLowerCase() === name.toLowerCase())) ||
            owner || aliases.has(identifier) || /^(GetTM|WaitT|ReadT|Promp|Displ|Send|Verif|BuildT)/.test(name))
          error(owner ? fn.lastChild : fn, "SPELL", "Unknown SPELL function “" + name + "”.",
            likely && name === identifier ? { replacement: likely } : null);
      }
      continue;
    }
    const { positional: args, named, spread } = argsOf(list);
    const first = args[0] || named.get("command") || named.get("channel") || named.get("name") ||
      named.get("Name") || named.get("item") || named.get("parameter") || named.get("param") ||
      named.get("mnemonic") || named.get("tm") || named.get("cmd");
    if (name === "Step" && literal(first) != null) steps.add(literal(first));
    if (name === "Goto" && literal(first) != null) jumps.push(first);
    if (tc.has(name)) {
      const group = named.get("group") || (array(first) ? first : null);
      if (array(group)) {
        for (const entry of argsOf(group).positional)
          check(array(entry) ? argsOf(entry).positional[0] : entry, "Command");
      } else check(first, "Command");
    } else if (tm.has(name)) {
      const items = array(first) ? argsOf(first).positional : [first];
      if (array(items[0])) {
        for (const item of items) if (array(item)) check(argsOf(item).positional[0], "Telemetry");
      } else check(items[0], "Telemetry");
    } else if (name === "AND" || name === "OR") {
      for (const entry of args) if (array(entry)) check(argsOf(entry).positional[0], "Telemetry");
    } else if (name === "TMTCLookup") {
      const kind = literal(named.get("Type") || args[1]);
      if (kind === "TC" || kind === "TM") check(first, kind === "TC" ? "Command" : "Telemetry");
    }
    if (spread) continue;
    const signature = {
      ReadTLM: [["channel"], 1], ReadAllTLM: [[], 0],
      WaitTLM: [["channel", "comparison", "expected", "timeout", "stable"], 3],
      Slew: [["angle", "seconds"], 1],
    }[name];
    if (signature) {
      const [parameters, required] = signature;
      const missing = parameters.slice(0, required).filter((key, i) => !args[i] && !named.has(key));
      if (missing.length) error(fn, "SPELL", name + " requires " + missing.join(", ") + ".");
      if (args.length > parameters.length) error(args[parameters.length], "SPELL", "Too many arguments for " + name + ".");
      for (const [key, value] of named) {
        if (!parameters.includes(key)) error(value, "SPELL", "Unknown argument “" + key + "” for " + name + ".");
        else if (args[parameters.indexOf(key)]) error(value, "SPELL", "Duplicate argument “" + key + "”.");
      }
      const comparison = name === "WaitTLM" ? args[1] || named.get("comparison") : null;
      const op = literal(comparison);
      const comparisons = ["==", "!=", ">", ">=", "<", "<="];
      if (op != null && !comparisons.includes(op)) {
        const token = comparison.name === "VariableName" ? values.get(text(comparison)) : comparison;
        const match = op === "=" ? "==" : ["!", "<>"].includes(op) ? "!=" : null;
        error(token, "SPELL", "Invalid comparison “" + op + "”.", literalFix(text(token), comparisons, match));
      }
    } else if ((tc.has(name) || ["GetTM", "Verify", "Prompt", "Step", "Goto"].includes(name)) &&
               !args.length && !named.size) {
      error(fn, "SPELL", name + " requires an argument.");
    }
  }
  for (const jump of jumps) if (!steps.has(literal(jump))) syntaxError(jump, "Goto requires a Step target.");
  return { issues, syntax, steps: [...steps] };
}

function literalFix(token, options, match) {
  // Preserve the quote style without interpreting the draft as JavaScript.
  const quote = token.endsWith("'") ? "'" : '"';
  const prefix = /^[ru]/i.test(token) ? token[0] : "";
  const choices = options.filter((value) => value && !/[\r\n\\'"]/.test(value));
  const encode = (value) => prefix + quote + value + quote;
  if (match && choices.includes(match)) return { replacement: encode(match) };
  return choices.length ? { choices, encode } : null;
}

function syntaxFix(source, issue, steps) {
  const token = source.slice(issue.start, issue.end);
  if (/expected ':'|Missing ':'/.test(issue.message)) {
    // Insert before any trailing comment. A quoted '#' is ordinary string data.
    let end = token.length;
    spellGrammar.parser.parse(token).iterate({
      enter(n) { if (n.name === "Comment") end = Math.min(end, n.from); },
    });
    const statement = token.slice(0, end).trimEnd();
    if (statement && !statement.endsWith(":"))
      return { replacement: statement + ":" + token.slice(statement.length), label: "Add a colon" };
  }
  if (issue.message.includes("unmatched") && /^[)\]}]$/.test(token))
    return { replacement: "", label: "Remove " + token };
  if (issue.message.includes("Goto requires a Step target") && steps.length) {
    const id = /(['"])([^'"\n]+)\1/.exec(token);
    if (id) {
      const fix = literalFix(id[0], steps, steps.length === 1 ? steps[0] : null);
      if (!fix) return;
      const replace = (v) => token.slice(0, id.index) + v + token.slice(id.index + id[0].length);
      if (fix.choices) return { choices: fix.choices, encode: (v) => replace(fix.encode(v)) };
      return { replacement: replace(fix.replacement) };
    }
  }
}

// One editor instance per mount. Replies for an earlier revision or satellite
// must never decorate the current draft or carry diagnostics across sign-out.
function spellChecks(editor) {
  const mirror = $("editorMirror"), results = $("editorIssues"), status = $("editorStatus");
  let pending, generation = 0, binding, db, localDraft = false;
  let displayedSource, fixes = [], undo;
  const current = () => satBy($("editorSat").value);
  const authorized = () => can("developer", "engineer") && current();
  const bindingKey = () => JSON.stringify([identity, current()?.id, current()?.test, current()?.enabled, current()?.testDatabaseVersion]);
  const sync = () => {
    mirror.style.transform = "translate(" + -editor.scrollLeft + "px," + -editor.scrollTop + "px)";
  };
  editor.addEventListener("scroll", sync);
  const resize = new ResizeObserver(() => {
    $("markViewport").style.width = editor.clientWidth + "px";
    $("markViewport").style.height = editor.clientHeight + "px";
    sync();
  });
  resize.observe(editor);

  function show(source, diagnostics, note, state) {
    displayedSource = source;
    fixes = [];
    const sorted = diagnostics.sort((a, b) => a.start - b.start || a.end - b.end);
    const rows = [], fragments = [];
    let offset = 0;
    for (const issue of sorted) {
      let start = Math.max(0, Math.min(issue.start, source.length));
      let end = Math.min(source.length, issue.end);
      if (end <= start) {
        if (start && (start === source.length || /\s/.test(source[start]))) start--;
        end = Math.min(source.length, start + 1);
      }
      const previous = source.slice(0, start).split("\n");
      const line = previous.length, column = [...previous.at(-1)].length + 1;
      if (end > offset) {
        fragments.push(esc(source.slice(offset, Math.max(offset, start))),
          "<mark>" + esc(source.slice(Math.max(offset, start), end)) + "</mark>");
        offset = end;
      }
      const fix = issue.fix;
      let controls = "";
      if (fix) {
        const choice = fix.choices
          ? '<select aria-label="Replacement for line ' + line + ', column ' + column + '">' +
            '<option value="">Choose replacement…</option>' +
            fix.choices.map((option) => '<option>' + esc(option) + '</option>').join("") + '</select>'
          : '<button type="button" class="suggested-fix" title="Apply this correction"><code>' +
            esc(fix.label || fix.replacement) + '</code></button>';
        controls = '<div class="issue-fix">' + choice +
          '<button type="button" class="apply-fix"' + (fix.choices ? ' disabled' : '') +
          '>Use recommendation</button></div>';
      }
      fixes.push(fix);
      rows.push('<div class="issue-row" data-index="' + rows.length + '" data-start="' + start +
        '" data-end="' + end + '"><button type="button" class="issue-jump">' +
        '<span class="issue-loc">Ln ' + line + ' · Col ' + column + '</span>' +
        '<strong>' + esc(issue.kind) + '</strong><span>' + esc(issue.message) + '</span></button>' +
        controls + '</div>');
    }
    mirror.innerHTML = rows.length ? fragments.join("") + esc(source.slice(offset)) + "\n" : "";
    results.innerHTML = rows.join("");
    results.hidden = !rows.length;
    editor.setAttribute("aria-invalid", String(!!rows.length));
    status.dataset.state = rows.length ? "error" : state;
    status.textContent = rows.length ? rows.length + (rows.length === 1 ? " issue" : " issues")
      : state === "pending" ? "Checking…" : state === "ok" ? "No issues found" : "Partial checks";
    $("checkScope").textContent = note;
    $("retryChecks").hidden = !authorized() || !(localDraft || state === "limited");
    $("retryChecks").textContent = localDraft ? "Enable live checks" : "Check again";
    sync();
  }
  function selectRange(start, end) {
    editor.focus({ preventScroll: true });
    editor.setSelectionRange(start, end);
    const lines = editor.value.slice(0, start).split("\n");
    $("lineNo").value = lines.length;
    const style = getComputedStyle(editor);
    editor.scrollTop = (lines.length - 1) * parseFloat(style.lineHeight) - editor.clientHeight / 3;
    const measure = document.createElement("canvas").getContext("2d");
    // With ligatures disabled Chromium can return an empty font shorthand.
    measure.font = style.fontSize + " " + style.fontFamily;
    const prefix = lines.at(-1).replace(/\t/g, "    ");
    editor.scrollLeft = Math.max(0, measure.measureText(prefix).width - editor.clientWidth / 3);
    editor.scrollIntoView({ block: "nearest" });
  }
  results.onchange = (event) => {
    if (event.target.matches("select"))
      event.target.closest(".issue-fix").querySelector("button").disabled = !event.target.value;
  };
  results.onclick = (event) => {
    const button = event.target.closest("button");
    if (!button || editor.value !== displayedSource || binding !== bindingKey()) return;
    const row = button.closest(".issue-row");
    const start = +row.dataset.start, end = +row.dataset.end;
    if (button.classList.contains("issue-jump")) return selectRange(start, end);
    const fix = fixes[+row.dataset.index];
    const choice = row.querySelector("select")?.value;
    if (!fix || (fix.choices && !fix.choices.includes(choice))) return;
    const replacement = fix.choices ? fix.encode(choice) : fix.replacement;
    const original = displayedSource.slice(start, end);
    editor.setRangeText(replacement, start, end, "select");
    input.editor();
    undo = { start, end: start + replacement.length, original, after: editor.value };
    $("undoCorrection").hidden = false;
    selectRange(start, undo.end);
  };
  $("undoCorrection").onclick = () => {
    if (!undo || editor.value !== undo.after) return;
    const { start, end, original } = undo;
    editor.setRangeText(original, start, end, "select");
    input.editor();
    selectRange(start, start + original.length);
  };
  async function database(sat) {
    if (!db || db.key !== binding || performance.now() > db.until) {
      db = { key: binding, until: performance.now() + 30000, response: api("editor_catalog", { sat }, 4500) };
    }
    return db.response;
  }
  async function check(request, source) {
    if (request !== generation || !editor.isConnected) return;
    if (new TextEncoder().encode(source).length > 32768) {
      show(source, [{ start: 0, end: 1, kind: "Source", message: "The procedure exceeds the 32 KiB limit." }],
        "Shorten the procedure to resume checking.", "limited");
      return;
    }
    const sat = current()?.id, target = current()?.test;
    const live = !publicDemo && authorized() && !localDraft;
    let catalog = spellDefinitions, compiler, note, state = "limited";
    if (live) {
      const [code, names] = await Promise.allSettled([
        api("precompile", { sat, source }, 4500),
        database(sat),
      ]);
      if (request !== generation || !editor.isConnected || binding !== bindingKey()) return;
      compiler = code.value;
      catalog = names.value?.destination === target ? names.value : null;
      if (!catalog) db = null;
      const detail = catalog ? target + " · " + catalog.commands.length + " commands · " +
        catalog.telemetry.length + " telemetry channels" : "DSS database unavailable";
      note = (compiler ? "SPELL compiler" : "Compiler unavailable") + " · " + detail;
      if (compiler && catalog) state = "ok";
    } else {
      note = (localDraft ? "Local draft" : "Offline") + " · Syntax hints and bundled GENERIC names";
    }
    const { issues, syntax, steps } = inspectSpell(source, catalog);
    if (!compiler) issues.push(...syntax);
    else if (compiler.error) issues.push({ ...compiler.error, kind: "Syntax" });
    for (const issue of issues)
      if (issue.kind === "Syntax") issue.fix = syntaxFix(source, issue, steps);
    show(source, issues, note, state);
  }
  function schedule() {
    undo = null;
    $("undoCorrection").hidden = true;
    const request = ++generation, source = editor.value;
    clearTimeout(pending);
    binding = bindingKey();
    show(source, [], "", "pending");
    pending = setTimeout(() => {
      check(request, source).catch(() => {
        if (request === generation && editor.isConnected) show(source, [], "Checks unavailable", "limited");
      });
    }, 280);
  }
  $("retryChecks").onclick = () => {
    localDraft = false;
    db = null;
    schedule();
  };
  return {
    schedule,
    setLocal(value) { localDraft = value; },
    refresh() { if (binding !== bindingKey()) schedule(); },
    dispose() {
      ++generation;
      clearTimeout(pending);
      resize.disconnect();
    },
  };
}
