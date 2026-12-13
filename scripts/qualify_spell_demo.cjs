// node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ chrome
// A file:///.../index.html URL exercises an extracted demo ZIP.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const [base, channel = "chrome"] = process.argv.slice(2);
const root = new URL(".", base);
const action = id => '[data-act="' + id + '"]';

async function main() {
  const browser = await chromium.launch({ channel });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 920 } });
    context.setDefaultTimeout(12000);
    const faults = [];
    context.on("request", req => {
      if (req.method() !== "GET" || !req.url().startsWith(root.href) ||
          !["document", "script", "stylesheet"].includes(req.resourceType())) {
        faults.push(req.method() + " " + req.url());
      }
    });
    context.on("page", p => {
      p.on("websocket", () => faults.push("Unexpected socket"));
      p.on("pageerror", err => faults.push(err.message));
      p.on("console", msg => { if (msg.type() === "error") faults.push(msg.text()); });
    });

    await context.addInitScript(() => {
      new MutationObserver(() => {
        if (document.querySelector("#sign, #password")) window.sawLogin = true;
      }).observe(document, { subtree: true, childList: true });
    });
    const home = await context.newPage();
    await home.goto(base);
    assert.match(await home.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content"),
      /connect-src 'none'.*form-action 'none'/);
    await home.locator("#connection", { hasText: "Connected" }).waitFor();
    assert.equal(await home.innerText("#top .badge"), "DEMO");
    assert.equal(await home.innerText(".home h1"), "SPELL portal");
    assert.deepEqual(await home.locator(".home a").allInnerTexts(), ["Timeline", "SPELL Development", "DSS", "Admin"]);
    assert.match(await home.innerText(".home"), /Flight-01\s*·\s*Controller/);
    assert.equal(await home.evaluate(() => !!window.sawLogin), false);
    assert.equal(await home.locator(action("logout")).count(), 0);
    console.log(channel, "controller portal without login OK");

    // Follow the links produced by the application, including their actual tabs.
    async function open(link, route) {
      const [tab] = await Promise.all([context.waitForEvent("page"), link.click()]);
      await tab.waitForSelector('#top ' + action("resetDemo"));
      assert.equal(await tab.evaluate(() => !!window.sawLogin), false);
      assert.equal(new URL(tab.url()).searchParams.get("page"), route);
      assert.equal(await tab.innerText("#top .badge"), "DEMO");
      assert.equal(await tab.locator('input[type="password"],#aiToken:enabled').count(), 0);
      return tab;
    }
    const workspace = route => open(home.locator('.home a[href*="page=' + route + '"]'), route);
    const timeline = await workspace("timeline");
    const bar = id => timeline.locator('.bar[data-id="' + id + '"]');
    await bar("demo-4").filter({ hasText: "RUNNING" }).waitFor();
    await bar("demo-2").filter({ hasText: "Booked" }).waitFor();
    await bar("demo-0").click();
    assert.match(await timeline.innerText("#left"), /ASRUN/);
    await timeline.click("#left " + action("closeLeft"));
    await bar("demo-1").click();
    const follow = route => open(timeline.locator('#followLinks a[href*="page=' + route + '"]'), route);
    const control = await follow("executor");
    const monitor = await follow("monitor");
    await monitor.locator("#join", { hasText: "read only" }).waitFor();
    assert.equal(await monitor.locator("#controls button").count(), 0);
    const command = name => control.locator('#controls [data-id="' + name + '"]').click();
    await control.locator('.tlm-pin[data-id$=":TM.AOCS.PROGRESS"]').first().click();
    const progress = control.locator("#trace progress");
    const dss = await workspace("dss");
    const pointing = n => dss.locator("#clockState").filter({ hasText: n + "%" }).waitFor();
    assert.equal(await progress.getAttribute("value"), "28");
    await pointing(28);
    await command("step");
    await control.waitForSelector('#trace progress[value="33"]');
    await pointing(33);
    assert.doesNotMatch(await control.innerText("#trace"), /undefined|NaN/);
    await command("run");
    await monitor.locator("#status", { hasText: "RUNNING" }).waitFor();
    await control.waitForFunction(() => document.querySelector("#trace progress").value > 33);
    await command("pause");
    await monitor.locator("#status", { hasText: "PAUSED" }).waitFor();
    const paused = await progress.getAttribute("value");
    await pointing(paused);
    await control.reload();
    await control.locator('.tlm-pin[data-id$=":TM.AOCS.PROGRESS"]').first().click();
    assert.equal(await progress.getAttribute("value"), paused);
    await command("run");
    await control.waitForSelector("#answer", { timeout: 30000 });
    await monitor.locator("#status", { hasText: "PROMPT" }).waitFor();
    await bar("demo-1").filter({ hasText: "Answer required" }).waitFor();
    await control.selectOption("#answer", { label: "No" });
    await command("answer");
    await monitor.locator("#status", { hasText: "FINISHED" }).waitFor();
    assert.match(await monitor.innerText("#events"), /Answered No/);
    assert.equal(await dss.locator("#log tr").filter({ hasText: "SLEW" }).count(), 1);
    await monitor.close();
    await control.close();
    await timeline.click("#modal " + action("dismiss"));
    await bar("demo-1").click();
    await timeline.locator("#left", { hasText: "Answered No" }).waitFor();
    await timeline.click("#left " + action("closeLeft"));
    await bar("demo-8").click();
    const recovery = await follow("executor");
    await recovery.locator('#controls [data-id="ack"]').click();
    await recovery.locator('#controls [data-id="run"]').click();
    await recovery.locator('#controls [data-id="abort"]').click();
    await recovery.locator('#modal [data-id="confirmAbort"]').click();
    await recovery.locator("#status", { hasText: "ABORTED" }).waitFor();
    assert.match(await recovery.innerText("#events"), /Warning acknowledged/);
    await recovery.close();
    await timeline.click("#modal " + action("dismiss"));
    await timeline.locator('#right ' + action("tree")).click();
    const procedures = timeline.locator("#procedureList .procedure");
    assert(await procedures.count() >= 51);
    await procedures.filter({ hasText: "lrm_logic" }).first().click();
    await timeline.click(action("preview"));
    assert.equal(await timeline.innerText("#previewTitle"), "lrm_logic");
    await timeline.click("#commit");
    await timeline.locator(".bar", { hasText: "lrm_logic" }).first().waitFor();
    console.log(channel, "timeline, booking, control, monitor, prompt, TLM, acknowledgment and abort OK");

    const dev = await workspace("development");
    assert(await dev.locator(action("loadRevision")).count() >= 51);
    await dev.locator(action("loadRevision")).filter({ hasText: "maneuver_checkout" }).first().click();
    assert.match(await dev.inputValue("#editor"), /WaitTLM/);
    await dev.fill("#editor", "# local example");
    await dev.locator("summary", { hasText: "Syntax view" }).click();
    assert.match(await dev.innerText("#highlight"), /local example/);
    await dev.click(action("offlineSave"));
    await dev.locator("#toast", { hasText: "this device" }).waitFor();
    assert(await dev.locator(action("save")).isDisabled());
    assert(await dev.locator(action("test")).isDisabled());
    assert(await dev.locator("#askAssistant").isDisabled());
    await dev.close();

    await dss.locator(action("receipt")).first().waitFor();
    await dss.waitForFunction(s => document.querySelector("#tm").textContent !== s, await dss.textContent("#tm"));
    await dss.locator(action("receipt")).first().click();
    assert.match(await dss.innerText("#receipt"), /simulated/);
    assert(await dss.locator("#askAssistant").isDisabled());
    await dss.close();

    const admin = await workspace("admin");
    await admin.getByRole("button", { name: "Roles", exact: true }).click();
    await admin.click("#sec-satellite");
    await admin.click("#sec-timeline");
    assert(await admin.locator(action("adminSave")).isDisabled());
    assert(await admin.locator("#askAssistant").isDisabled());
    await admin.close();

    await home.click(action("resetDemo"));
    await home.click(action("restoreSamples"));
    await bar("demo-1").filter({ hasText: "PAUSED" }).waitFor();
    assert.equal(await timeline.locator(".bar").filter({ hasText: "lrm_logic" }).count(), 0);
    await timeline.close();
    await home.setViewportSize({ width: 375, height: 810 });
    assert(await home.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(faults, []);
    console.log(channel, "development, DSS, admin, reset, mobile OK. No server requests or page errors.");
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
