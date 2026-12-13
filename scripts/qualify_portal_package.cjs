// Smoke-test a freshly extracted ZIP and the catalogue on the local simulator.
// Browser contexts are isolated. This check never creates or starts a booking.
const { chromium } = require("playwright"),
  path = require("path"),
  fs = require("fs"),
  assert = require("assert/strict");
const examples = [
  "commissioning", "status_check", "payload_enable", "pass_report",
  "maneuver_checkout", "survey_sweep", "lock_recovery",
  "prompt_checkout", "telemetry_checkout",
  "lrm_logic", "lrm_operators", "lrm_mapping", "lrm_sequence", "lrm_utc",
  "lrm_formats", "lrm_delta", "lrm_rollover", "lrm_wait", "lrm_display",
  "lrm_steps", "lrm_jump", "lrm_pause", "lrm_list", "lrm_index",
  "lrm_value", "lrm_confirm", "lrm_decline", "lrm_finish", "lrm_files",
  "lrm_ground", "lrm_verify", "lrm_recover", "lrm_limits", "lrm_alarm",
  "lrm_profile", "lrm_event", "lrm_resources", "lrm_displays", "lrm_actions",
  "lrm_types", "lrm_ranging", "lrm_calibration", "lrm_shared", "lrm_memory",
  "lrm_lookup", "lrm_dictionary", "lrm_imports", "lrm_databases",
  "lrm_metadata", "lrm_defaults", "lrm_exports",
];

async function checkCatalog(p, bundled, live = false) {
  const list = p.locator("#procedureList");
  await list.locator(".procedure").first().waitFor();
  const names = await list.locator(".procedure strong").allTextContents();
  for (const { name } of bundled) assert(names.includes(name), "Missing procedure " + name);
  const count = p.locator("#procedureCount");
  assert.equal(await count.innerText(), names.length + " procedures");
  if (!live) {
    assert.equal(new Set(names).size, names.length);
    assert.equal(names.length, bundled.length);
    for (const folder of new Set(bundled.map((row) => row.folder))) {
      const group = list.locator('details[data-folder="' + folder + '"]');
      const expected = bundled.filter((row) => row.folder === folder).map((row) => row.name);
      assert.equal(await group.locator("summary span").innerText(), String(expected.length));
      assert.deepEqual((await group.locator(".procedure strong").allTextContents()).sort(), expected.sort());
    }
    assert.match(await p.locator(".catalog-meta").innerText(), /Demo · read-only/);
    const resize = p.locator('[data-panel="left"]');
    await resize.press("Home");
    assert(await list.locator(".procedure strong").evaluateAll((titles) =>
      titles.every((title) => title.getBoundingClientRect().height < 26),
    ), "A procedure name wrapped in the narrow selector");
    await resize.press("Enter");
  }
  const search = p.locator("#findProc");
  const test = list.locator('details[data-folder="Test"]');
  await test.locator("summary").click();
  await search.fill("telemetry checkout");
  const visible = list.locator(".procedure:visible strong");
  assert((await visible.allTextContents()).includes("telemetry_checkout"));
  if (!live) {
    assert.equal(await count.innerText(), "1 of " + names.length + " procedures");
    await search.fill("lrm_");
    assert.equal(await visible.count(), names.filter((name) => name.startsWith("lrm_")).length);
  }
  await search.fill("absent-procedure-123456789");
  assert.equal(await visible.count(), 0);
  assert.match(await p.locator("#noProcedures").innerText(), /No matches/);
  await search.fill("");
  assert.equal(await test.getAttribute("open"), null);
  await test.locator("summary").click();
  assert.equal(await visible.count(), names.length);
  return names;
}

async function checkPreviews(p, bundled) {
  for (const { name, source } of bundled) {
    await p.locator("#choose").click();
    await p.locator("#findProc").fill(name);
    await p.locator("#procedureList .procedure").filter({ has: p.getByText(name, { exact: true }) }).click();
    await p.locator("#right [data-act=preview]").click();
    assert.equal(await p.locator("#previewTitle").innerText(), name);
    const lines = await p.locator("#previewSource .code").evaluateAll((rows) =>
      rows.map((row) => row.textContent.slice(row.querySelector("small").textContent.length + 1)),
    );
    assert.equal(lines.join("\n").trimEnd(), source.trimEnd(), "Unexpected preview for " + name);
    assert(await p.locator("#commit").isDisabled());
    await p.locator("[data-act=showTimeline]").click();
  }
}

(async () => {
  const dir = process.argv[2];
  assert(dir, "Pass the results directory containing offline/index.html");
  const script = fs.readFileSync(path.join(dir, "offline", "catalog.js"), "utf8");
  const bundled = JSON.parse(script.split("const bundledProcedures = ")[1].trim().slice(0, -1));
  for (const name of examples)
    assert(bundled.some((row) => row.name === name), "Missing previous procedure " + name);
  const local = require("url").pathToFileURL(path.resolve(dir + "/offline/index.html")).href,
    root = "http://127.0.0.1:" + (["19512","19516"].includes(process.env.SPELL_BROWSER_PORT) ? process.env.SPELL_BROWSER_PORT : "19444");
  const results = [];
  for (const channel of ["chrome", "msedge"]) {
    const browser = await chromium.launch({ channel });
    try {
      const ctx = await browser.newContext({ offline: true });
      const p = await ctx.newPage();
      p.setDefaultTimeout(6500);
      const errors = [],
        routes = [];
      const checkBookingPanel = async () => {
        await p.locator("#booking #proposal").waitFor({ state: "attached" });
        for (const id of ["earliest", "latest"]) {
          assert.equal(await p.locator("#" + id + "[type=text][readonly]").count(), 1);
        }
        assert(await p.locator("#at").isEditable());
        assert.equal(await p.locator("#booking :is(#scenario, #generated, #diff)").count(), 0);
        assert.doesNotMatch(
          await p.locator("#booking").textContent(),
          /Scenario & session counts|History & before \/ after JSON|Preview a booking first/i,
        );
      };
      p.on("pageerror", (e) => errors.push(e.message));
      for (const route of [
        "",
        "timeline",
        "development",
        "dss",
        "admin",
        "executor",
        "monitor",
        "test-timeline",
      ]) {
        await p.goto(local + "?page=" + route + "&id=demo-1");
        await p.locator("#top .badge", { hasText: "OFFLINE DEMO" }).waitFor();
        if (route === "timeline" || route === "test-timeline") {
          await checkBookingPanel();
          if (route === "timeline") {
            await checkPreviews(p, bundled);
            await p.locator("#choose").click();
          }
          await checkCatalog(p, bundled);
          await p.locator("#target").selectOption("SAT-B");
          assert.equal(await p.locator("#catalogSat").innerText(), "SAT-B");
          await p.locator("#findProc").fill("telemetry-checkout");
          await p.locator("#procedureList .procedure:visible").click();
          await p.locator("#right [data-act=preview]").click();
          await p.locator("#previewSource .code").first().waitFor();
          assert.match(await p.locator("#previewSource").innerText(), /ReadAllTLM\(\)/);
          assert(await p.locator("#commit").isDisabled());
          await p.locator("[data-act=discardPreview]").click();
          await p.locator("#chart").waitFor();
        }
        assert((await p.locator("main").innerText()).length > 40);
        assert.equal(
          await p
            .locator(
              "#commit:enabled,[data-act=activeNow]:enabled,[data-act=command]:enabled,[data-act=adminSave]:enabled,[data-act=test]:enabled,[data-act=clock]:enabled",
            )
            .count(),
          0,
        );
        if (route === "monitor" || route === "executor") {
          await p.locator(".tlm-pin").first().click();
          await p.locator("#trace").waitFor();
          assert.match(await p.locator("#trace").innerText(), /TM\.POWER\.SAFE_MODE\s+false/);
          await p.locator('.tlm-pin[data-id$=":TM.AOCS.STATUS"]').first().click();
          assert.match(await p.locator("#trace").innerText(), /SETTLING/);
        }
        routes.push(route || "portal");
      }
      await ctx.setOffline(false);
      await p.goto(root + "/workspace/timeline/");
      await p.locator("#top .badge", { hasText: "OFFLINE DEMO" }).waitFor();
      await p.locator("#choose").click();
      await checkCatalog(p, bundled);
      const request = (action, data = {}) =>
        ctx.request.post(root + "/api/" + action, { headers: { Origin: root }, data });
      assert.equal(
        (
          await request("login", {
            login: "openbexi",
            password: process.env.SPELL_SIM_PASSWORD || "openbexi",
          })
        ).status(),
        200,
      );
      try {
        await p.goto(root + "/workspace/timeline/");
        await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
        await p.locator("#choose").click();
        const entries = await checkCatalog(p, bundled, true);
        const idFor = (name) =>
          p.locator("#procedureList .procedure").filter({ has: p.getByText(name, { exact: true }) }).first().getAttribute("data-id");
        const telemetry = await idFor("telemetry_checkout");
        const prompts = await idFor("prompt_checkout");
        await p.locator("#left .procedure").filter({ hasText: "lrm_logic" }).first().click();
        await checkBookingPanel();
        await p.locator("#timing").selectOption("delay");
        await p.locator('#right [data-act="preview"]').click();
        await p.locator("#proposal .block").waitFor();
        await p.locator("#previewSource").waitFor();
        assert.equal(await p.locator("#previewTitle").innerText(), "lrm_logic");
        assert(await p.locator("#chart").isHidden());
        assert.match(await p.locator("#proposal").innerText(), /Proposed|Conflict/);
        await checkBookingPanel();
        await p.locator("#duration").fill("12");
        assert(await p.locator("#chart").isVisible());
        assert.equal(await p.locator("#proposal").innerText(), "");
        assert(await p.locator("#commit").isDisabled());
        await p.goto(root + "/workspace/test-timeline/" + telemetry + "/");
        await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
        await checkCatalog(p, bundled, true);
        await p.locator("#target").selectOption("SAT-B");
        await p.locator('#procedureList [data-id="' + prompts + '"]').click();
        await p.waitForURL(root + "/workspace/test-timeline/" + prompts + "/?sat=SAT-B");
        await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
        await p.locator("#procedureList [aria-current]").waitFor();
        assert.equal(await p.locator("#catalogSat").innerText(), "SAT-B");
        assert.match(await p.locator("#right .pin:not(.bottom)").innerText(), /prompt_checkout/);
        assert.deepEqual(errors, []);
        results.push({
          channel,
          version: browser.version(),
          routes,
          errors,
          offlinePreviews: bundled.length,
          liveCatalog: entries,
          utc: new Date().toISOString(),
        });
      } finally {
        await request("logout");
      }
    } finally {
      await browser.close();
    }
  }
  console.log(results.map((r) => [r.channel, r.routes.length, r.errors.length]));
  fs.writeFileSync(dir + "/smoke.json", JSON.stringify(results, null, 2));
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
