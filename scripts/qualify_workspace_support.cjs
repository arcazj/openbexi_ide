// Paired Docker simulation only. Never sends questions or credentials to a provider.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { pathToFileURL } = require("node:url");
const { execFileSync } = require("node:child_process");
const base = "http://127.0.0.1:19490";
const dir = path.resolve(process.argv[2] || ".qualification/workspace-support");
assert(
  execFileSync("docker", ["port", "spell-redesign-check-support-portal-1"], { encoding: "utf8" }).includes(
    "127.0.0.1:19490",
  ),
);
const target = { sat: "SAT-B", test: true };
async function run(channel) {
  const browser = await chromium.launch({ channel });
  const ctx = await browser.newContext({ viewport: { width: 1660, height: 1080 } });
  const p = await ctx.newPage(),
    failures = [],
    questions = [];
  const q = (s) => p.locator(s);
  const act = (name, id) => q('[data-act="' + name + '"]' + (id ? '[data-id="' + id + '"]' : ""));
  const api = async (action, data = {}) => {
    const response = await p.request.post(base + "/api/" + action, { data, headers: { Origin: base } });
    const reply = await response.json();
    assert(response.ok(), action + " " + JSON.stringify(reply).slice(0, 120));
    return reply;
  };
  p.on("pageerror", (e) => failures.push(e.message));
  p.setDefaultTimeout(10000);
  let initial;
  await ctx.route("**/api/workspace_support", async (route) => {
    const body = route.request().postDataJSON();
    questions.push(body);
    await route.fulfill({
      json: {
        summary: "Review <em>as text</em>.",
        tokens: 35,
        suggestion: body.page === "development" ? "print(2)" : "Review quality.",
      },
    });
  });
  const width = async () => {
    await p.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
    );
    const extra = await p.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth + 1
        ? null
        : Array.from(document.querySelectorAll("*"))
            .filter((el) => el.getBoundingClientRect().right > innerWidth + 1)
            .map((el) => [el.tagName, el.id, el.className, el.getBoundingClientRect().right])
            .slice(0, 10),
    );
    assert.equal(extra, null, "Overflow on " + p.url() + " " + JSON.stringify(extra));
  };
  async function assistant(kind, optional = true) {
    await q("#aiToken").fill("fixture-key");
    await act("exampleQuestion", "0").click();
    if (optional) await act("attachPreview").click();
    await q("#askAssistant").click();
    await q("#aiReview").waitFor();
    const sent = questions.at(-1);
    assert.equal(sent.page, kind);
    assert.equal(!!sent.context, optional);
    assert.equal(await q("#aiToken").inputValue(), "");
    assert.equal(await q("#aiReview em").count(), 0);
    assert.equal(await p.evaluate(() => JSON.stringify(localStorage).includes("fixture-key")), false);
  }
  async function resize(name, page) {
    const grip = q('[data-panel="' + name + '"]');
    const before = Number(await grip.getAttribute("aria-valuenow"));
    await grip.press("ArrowRight");
    const after = Number(await grip.getAttribute("aria-valuenow"));
    assert.notEqual(after, before);
    await p.waitForFunction(([key, n]) => data.panelSizes?.[key] === n, [page + "." + name, after]);
    await grip.dblclick();
    await p.waitForFunction((key) => !data.panelSizes?.[key], page + "." + name);
  }
  try {
    await ctx.setOffline(true);
    for (const kind of ["dss", "development"]) {
      await p.goto(pathToFileURL(path.join(dir, "offline/index.html")).href + "?page=" + kind);
      assert(await q("#aiControls").evaluate((el) => el.disabled));
      assert(await q("#askAssistant").isDisabled());
      assert(await q("#aiToken").isDisabled());
      if (kind === "dss") {
        assert(await act("loadDBFile").isDisabled());
        assert(await q("#databaseList button").count());
      }
      await width();
    }
    await ctx.setOffline(false);
    await api("login", { login: "openbexi", password: process.env.SPELL_SIM_PASSWORD || "openbexi" });
    initial = await api("dss_database", target);
    assert.equal(initial.database.commands.length, 9);
    assert.equal(initial.database.telemetry.length, 28);
    const native = JSON.parse(
      fs.readFileSync(
        path.resolve(__dirname, "../../openbexi_spell_plugin/src/dss/data/satellite_database.json"),
      ),
    );
    native.commands[0].alias = "TC.TEST.SETPOINT";
    const nativeReview = await api("preview_database", {
      ...target,
      version: initial.version,
      destination: initial.destination,
      database: native,
    });
    assert.equal(nativeReview.database.commands[0].alias, "TC.TEST.SETPOINT");
    assert.equal(nativeReview.database.telemetry.length, 28);
    await p.goto(base + "/workspace/dss/");
    await q("#databaseStatus").filter({ hasText: "dss-a" }).waitFor();
    await q("#spacecraft").selectOption(target.sat);
    await q("#sandbox").selectOption("test");
    await q("#databaseStatus").filter({ hasText: "test-dss-b" }).waitFor();
    await q("#clockState").filter({ hasText: "test-dss-b" }).waitFor();
    assert(
      await q("#databasePanel").evaluate(
        (el) =>
          el.getBoundingClientRect().right <
          document.querySelector(".dashboard").getBoundingClientRect().left,
      ),
    );
    await resize("database", "dss");
    await resize("ai", "dss");
    await act("dbTab", "telemetry").click();
    await q("#databaseSearch").fill("voltage");
    await act("dbEntry", "TM.POWER.BUS_VOLTAGE").click();
    await q("#dbAlias").fill("BUS.VOLTS");
    await q("#dbLow").fill("29");
    await q("#dbHigh").fill("33");
    await act("reviewDB").click();
    await q("#modal .db-diff").waitFor();
    assert.equal((await api("dss_database", target)).version, initial.version);
    await act("dismiss").click();
    await act("reviewDB").click();
    await act("commitDatabase").click();
    await q("#tm .db-warning").first().waitFor();
    assert.match(await q("#tm").innerText(), /BUS.VOLTS/);
    const [download] = await Promise.all([p.waitForEvent("download"), act("exportDB").click()]);
    const file = path.join(dir, channel + "-database.json");
    await download.saveAs(file);
    const database = JSON.parse(fs.readFileSync(file));
    const entry = database.commands.find((c) => c.name === "CMD1");
    entry.alias = "TEST.PAY.ON";
    entry.description = "Payload test";
    await q("#databaseFile").setInputFiles({
      name: "commands.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(database)),
    });
    await q("#modal .db-diff").filter({ hasText: "TEST.PAY.ON" }).waitFor();
    await act("commitDatabase").click();
    await q("#modal").waitFor({ state: "hidden" });
    const changed = await api("editor_catalog", { sat: "SAT-B" });
    assert(changed.commands.includes(entry.alias) && changed.telemetry.includes("BUS.VOLTS"));
    assert.equal(
      (await api("dss_database", { ...target, test: false })).database.commands.some(
        (c) => c.alias === entry.alias,
      ),
      false,
    );
    await p.reload();
    await q("#databaseStatus").filter({ hasText: "dss-a" }).waitFor();
    await q("#spacecraft").selectOption("SAT-B");
    await q("#sandbox").selectOption("test");
    await q("#databaseStatus").filter({ hasText: "test-dss-b" }).waitFor();
    await act("dbTab", "telemetry").click();
    await q("#tm .db-warning").first().waitFor();
    assert.equal(await q("#dbAlias").inputValue(), "BUS.VOLTS");
    await p.waitForFunction(() => Object.values(trend).some((v) => v.length >= 2));
    await p.mouse.move(20, 5);
    await p.screenshot({ path: path.join(dir, channel + "-dss.png"), fullPage: true });
    await assistant("dss", false);
    await assistant("dss");
    const snapshot = JSON.parse(questions.at(-1).context);
    assert.equal(snapshot.selectedEntry.alias, "BUS.VOLTS");
    assert.equal(snapshot.simulator, "test-dss-b");
    assert(!JSON.stringify(snapshot).includes("receipt"));
    assert.equal(await act("applySource").count(), 0);
    await width();
    await p.setViewportSize({ width: 390, height: 844 });
    await width();
    await p.setViewportSize({ width: 1540, height: 960 });
    await p.goto(base + "/workspace/development/");
    await q("#aiToken:enabled").waitFor();
    await resize("ai", "development");
    await q("#editorSat").selectOption("SAT-B");
    await q("#editor").fill(
      'from openbexi_sim import Send, ReadTLM\nSend("TEST.PAY.ON")\nReadTLM("BUS.VOLTS")',
    );
    await q("#checkScope").filter({ hasText: "10 commands" }).waitFor();
    assert.equal(await q(".issue-row").count(), 0);
    await q("#editor").fill("print(1)");
    await assistant("development");
    assert.equal(questions.at(-1).context, "print(1)");
    await act("applySource").click();
    assert.equal(await q("#editor").inputValue(), "print(2)");
    await act("applySource").click();
    assert.equal(await q("#editor").inputValue(), "print(1)");
    await q("#editor").fill("print(3)");
    await act("applySource").click();
    assert.equal(await q("#editor").inputValue(), "print(3)");
    await width();
    await p.setViewportSize({ width: 390, height: 844 });
    await width();
    assert.deepEqual(failures, []);
    console.log(
      channel +
        " passed · DSS preview, save, warnings, import/export, scoping, offline, resizing, editor checks and mocked AI",
    );
  } catch (error) {
    console.error(failures);
    await p.screenshot({ path: path.join(dir, channel + "-failure.png") });
    throw error;
  } finally {
    try {
      if (initial) {
        const latest = await api("dss_database", target);
        if (latest.version !== initial.version)
          await api("save_database", {
            ...target,
            version: latest.version,
            destination: latest.destination,
            database: initial.database,
          });
        await api("logout");
      }
    } finally {
      await browser.close();
    }
  }
}
(async () => {
  for (const channel of ["chrome", "msedge"]) await run(channel);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
