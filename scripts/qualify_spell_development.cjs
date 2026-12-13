// Development editor checks. No revision save, booking or simulator operation.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const dir = process.argv[2] || ".qualification/dev-checks";
const base = "http://127.0.0.1:" + (process.argv[3] || "19486");
const local = pathToFileURL(path.resolve(dir, "offline/index.html")).href + "?page=development";
const live = base + "/workspace/development/";
const example = [
  "from openbexi_sim import ReadTLM, Send, WaitTLM",
  "from spell.lang.functions import Display",
  "",
  "# Check power and confirm that the payload is enabled.",
  'voltage = ReadTLM("TM.POWER.BUS_VOLTAGE")',
  'Display("Bus voltage: " + str(voltage))',
  "",
  'Send("CMD404")',
  'WaitTLM("TM.PAYLOAD.ENABLE", "==", True, timeout=20)',
  "",
  "if voltage > 24",
  '    Display("Power check complete")',
].join("\n");
const valid = example.replace("CMD404", "CMD1").replace(".ENABLE\"", ".ENABLED\"").replace("24\n", "24:\n");

async function run(channel) {
  const browser = await chromium.launch({ channel });
  const ctx = await browser.newContext({ viewport: { width: 1536, height: 958 }, offline: true });
  const p = await ctx.newPage(), errors = [], writes = [], requests = [];
  const editor = p.locator("#editor"), issues = p.locator("#editorIssues .issue-jump");
  const rows = p.locator("#editorIssues .issue-row");
  const fix = (index) => rows.nth(index).getByRole("button", {name: "Use recommendation"});
  const suggestion = (index) => rows.nth(index).locator(".suggested-fix");
  const marks = p.locator("#editorMirror mark");
  const request = (name, data = {}) => ctx.request.post(base + "/api/" + name, { headers: { Origin: base }, data });
  p.setDefaultTimeout(6500);
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("request", (r) => {
    if (r.url().endsWith("/api/precompile")) requests.push(r.postDataJSON().source);
    if (/\/api\/(book|save|operate|clock|admin)$/.test(r.url())) writes.push(r.url());
  });
  const library = p.locator("#versions .procedure");
  const scope = (value) => p.locator("#checkScope", { hasText: value }).waitFor();
  const ready = async (count) => {
    await p.waitForFunction((n) => document.querySelector("#editorStatus")?.dataset.state &&
      document.querySelector("#editorStatus").dataset.state !== "pending" &&
      document.querySelectorAll("#editorIssues .issue-jump").length === n, count);
    assert.equal(await editor.getAttribute("aria-invalid"), String(count > 0));
  };
  const edit = async (source, count) => {
    await editor.fill(source);
    await ready(count);
  };
  async function checkLibrary() {
    await library.first().waitFor();
    const names = await library.locator("strong").allTextContents();
    assert(names.length >= 51);
    for (const name of ["status_check", "payload_enable", "commissioning", "pass_report",
      "maneuver_checkout", "survey_sweep", "lock_recovery", "prompt_checkout", "telemetry_checkout"])
      assert(names.includes(name), name);
    assert.equal(new Set(names.filter((n) => n.startsWith("lrm_"))).size, 42);
    await p.locator("#librarySearch").fill("telemetry checkout");
    const entry = p.locator("#versions button:visible").last();
    await entry.click();
    await p.waitForFunction(() => document.querySelector("#editor").value.includes("ReadAllTLM()"));
    await p.locator("#librarySearch").fill("");
    assert.equal(await p.locator("#versions button:visible").count(), names.length);
    return names.length;
  }
  try {
    await p.goto(local);
    const standalone = await checkLibrary();
    await edit(example, 3);
    await scope("bundled GENERIC");
    await suggestion(2).getByText("Add a colon").click();
    await ready(2);
    await suggestion(1).click();
    await ready(1);
    assert(await fix(0).isDisabled());
    await rows.first().locator("select").selectOption("CMD1");
    await fix(0).click();
    await ready(0);
    assert.equal(await editor.inputValue(), valid);
    const cases = await p.evaluate(() => bundledProcedures.flatMap((row) => {
      const { issues, syntax } = inspectSpell(row.source, spellDefinitions);
      return [...issues, ...syntax].map((issue) => [row.name, issue.kind]);
    }));
    assert.deepEqual(cases, [["lrm_recover", "Telemetry"]]);
    assert.deepEqual(requests, []);
    await ctx.setOffline(false);
    // A missing editor dependency must never empty the procedure library.
    const block = (r) => r.abort();
    await p.route("**/editor.js", block);
    await p.goto(live);
    await scope("unavailable");
    await checkLibrary();
    await p.unroute("**/editor.js", block);
    assert((await request("login", {login: "openbexi", password: process.env.SPELL_SIM_PASSWORD || "openbexi"})).ok());
    try {
      await p.goto(live);
      await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
      const liveCount = await checkLibrary();
      await scope("test-dss-a");
      await ready(0);
      assert.match(await p.locator("#checkScope").innerText(), /9 commands · 28 telemetry channels/);
      await p.setViewportSize({width: 1430, height: 1240});
      await p.locator("#librarySearch").fill("checkout");
      await editor.evaluate((a) => { a.scrollTop = 64 * parseFloat(getComputedStyle(a).lineHeight); });
      await p.locator("#librarySearch").blur();
      await p.mouse.move(66, 10);
      await p.screenshot({path: path.join(dir, channel + "-development.png"), fullPage: true});
      await p.setViewportSize({width: 1536, height: 958});
      await p.locator('[data-act="new"]').click();
      await p.locator("#name").fill("payload_checkout");
      await p.locator("#folder").fill("Payload");
      await p.locator("#changeNote").fill("Check the payload startup sequence");
      await edit(example, 3);
      assert.deepEqual(await marks.allTextContents(), ['"CMD404"', '"TM.PAYLOAD.ENABLE"', "if voltage > 24"]);
      assert.match(await rows.nth(1).innerText(), /TM.PAYLOAD.ENABLED/);
      const message = rows.nth(1).locator(".issue-jump span:last-child");
      const labelBox = await message.boundingBox(), fixBox = await suggestion(1).boundingBox();
      assert(fixBox.x >= labelBox.x + labelBox.width - 1 &&
        fixBox.x - labelBox.x - labelBox.width <= 24 && Math.abs(fixBox.y - labelBox.y) < 14,
        "The correction must be beside its diagnostic");
      for (const theme of ["dark", "light"]) {
        await p.evaluate((theme) => { document.documentElement.dataset.theme = theme; }, theme);
        assert(await suggestion(1).evaluate((el) => {
          const style = getComputedStyle(el);
          return style.backgroundColor !== "rgba(0, 0, 0, 0)" && parseInt(style.fontWeight) >= 600;
        }), "Highlight the one-click correction in either theme");
      }
      assert.equal(await marks.first().evaluate((n) => getComputedStyle(n).animationName), "blinkIssue");
      await p.emulateMedia({ reducedMotion: "reduce" });
      assert.equal(await marks.first().evaluate((n) => getComputedStyle(n).animationName), "none");
      await editor.blur();
      await p.mouse.move(66, 10);
      await p.screenshot({path: path.join(dir, channel + "-development-checks.png")});
      await issues.nth(1).click();
      const selection = () => editor.evaluate((e) => e.value.slice(e.selectionStart,e.selectionEnd));
      assert.equal(await selection(), '"TM.PAYLOAD.ENABLE"');
      await suggestion(1).getByText('"TM.PAYLOAD.ENABLED"').click();
      await ready(2);
      assert.equal(await editor.inputValue(), example.replace(".ENABLE\"", ".ENABLED\""));
      await p.locator("#undoCorrection").click();
      await ready(3);
      assert.equal(await editor.inputValue(), example);
      await rows.first().locator("select").selectOption("CMD1");
      await fix(0).click();
      await ready(2);
      await fix(0).click();
      await ready(1);
      await fix(0).click();
      await ready(0);
      assert.equal(await editor.inputValue(), valid);
      assert.equal(await marks.count(), 0);
      await edit("if x > 0  # note\n    pass", 1);
      await suggestion(0).click();
      await ready(0);
      assert.equal(await editor.inputValue(), "if x > 0:  # note\n    pass");
      await edit("Step('A','begin')\nGoto('missing')", 1);
      await fix(0).click();
      await ready(0);
      assert.equal(await editor.inputValue(), "Step('A','begin')\nGoto('A')");
      await edit("ReadTML('TM.AOCS.STATU')", 1);
      await suggestion(0).click();
      await ready(1);
      await fix(0).click();
      await ready(0);
      assert.equal(await editor.inputValue(), "ReadTLM('TM.AOCS.STATUS')");
      await edit('s = "😀"; return 1', 1);
      assert.deepEqual(await marks.allTextContents(), ["return 1"]);
      await edit('from spell.runtime import Goto as jump\njump("missing")', 1);
      assert.match(await issues.innerText(), /Step target/);
      await edit('Snd("CMD1")\nSetGroundParameter([["TMparam", 1], ["MISSING", 3]])', 2);
      assert.deepEqual(await marks.allTextContents(), ["Snd", '"MISSING"']);
      await edit('from openbexi_sim import ReadTLM as read\nimport spell.lang.functions as fn\n' +
        'read("UNKNOWN")\nfn.Send(group=["CMD1","missing"])\nVerify(AND(["TMparam",gt,1],["bad",eq,1]))\n' +
        'ReadTML("TM.AOCS.STATUS")\nWaitTLM("TM.AOCS.ANGLE","!",0)\n', 5);
      await edit('s = "BAD"\n# Send("fake")\nif x <> y:\n    ReadTLM(f"TM.{s}")\n' +
        'ReadTLM("TM.AOCS.ANGLE")\nSend(command="CMD1")\nGetTM("TMparam")', 0);
      const long = "# padding\n".repeat(65) + 'label = "' + "x".repeat(230) + '"; Send("WRONG")';
      await edit(long, 1);
      await issues.click();
      assert.equal(await selection(), '"WRONG"');
      await p.waitForFunction(() => {
        const mark=document.querySelector("#editorMirror mark").getBoundingClientRect();
        const input=document.querySelector("#editor"), box=input.getBoundingClientRect();
        return input.scrollLeft > 0 && input.scrollTop > 0 && mark.top > box.top && mark.bottom < box.bottom &&
          mark.left > box.left && mark.right < box.right;
      });
      // Return an obsolete syntax result after a successful edit.
      let finish;
      const pending = new Promise((resolve) => { finish = resolve; });
      await p.route("**/api/precompile", async (r) => {
        if (r.request().postDataJSON().source === "old =") {
          await pending;
          await r.fulfill({json: {error: {start: 4, end: 5, message: "stale"}}});
        } else await r.continue();
      });
      const sent = p.waitForRequest((r) => r.url().endsWith("/api/precompile") && r.postDataJSON().source === "old =");
      await editor.fill("old ="); await sent;
      await edit(valid, 0);
      const delivered = p.waitForResponse((r) => r.url().endsWith("/api/precompile"));
      finish(); await delivered;
      await p.unroute("**/api/precompile");
      assert.equal(await issues.count(), 0);
      await p.locator("#editorSat").selectOption("SAT-B");
      await scope("test-dss-b");
      await p.route("**/api/editor_catalog", (r) => r.fulfill({status:503,json:{error:"unavailable"}}));
      await p.locator("#editorSat").selectOption("SAT-A");
      await scope("DSS database unavailable");
      await edit('Send("UNKNOWN")', 0);
      await p.unroute("**/api/editor_catalog");
      await p.locator("#retryChecks").click();
      await ready(1);
      await p.locator('[data-act="offlineSave"]').click();
      await edit(valid, 0);
      const before = requests.length;
      await p.locator('[data-act="offlineOpen"]').click();
      await p.locator('[data-act="import"]').first().click();
      await scope("Local draft");
      assert.equal(requests.length, before);
      await p.locator("#retryChecks").click();
      await scope("SPELL compiler");
      assert.equal(requests.at(-1), 'Send("UNKNOWN")');
      await p.setViewportSize({width: 390,height: 820});
      assert(await rows.first().evaluate((el) => el.scrollWidth <= el.clientWidth));
      await rows.first().locator("select").selectOption("CMD1");
      await fix(0).click();
      await ready(0);
      assert.equal(await editor.inputValue(), 'Send("CMD1")');
      await p.locator("#librarySearch").fill("lrm_");
      assert((await p.locator("#versions button:visible").count()) >= 42);
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      assert.deepEqual(errors, []);
      assert.deepEqual(writes, []);
      console.log(channel, "passed", standalone, "bundled,", liveCount, "live revisions");
    } finally { await request("logout"); }
  } finally { await browser.close(); }
}
(async () => { for (const channel of ["chrome","msedge"]) await run(channel); })()
  .catch((e) => { console.error(e); process.exitCode = 1; });
