// node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ chrome
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const [base, channel = "chrome"] = process.argv.slice(2);
const root = new URL(base);
assert(root.pathname.endsWith("/"));
const names = ["timeline", "development", "dss", "executor", "monitor", "admin"];

async function main() {
  const browser = await chromium.launch({ channel });
  try {
    const p = await browser.newPage({ viewport: { width: 1380, height: 900 } });
    p.setDefaultTimeout(9000);
    const faults = [];
    p.on("request", (req) => {
      if (req.method() !== "GET" || !req.url().startsWith(base) || /\/api\//.test(req.url()))
        faults.push(req.method() + " " + req.url());
    });
    p.on("websocket", () => faults.push("Unexpected socket"));
    p.on("pageerror", (err) => faults.push(err.message));
    p.on("console", (msg) => { if (msg.type() === "error") faults.push(msg.text()); });
    const open = async (url) => {
      const response = await p.goto(url, { waitUntil: "load", timeout: 30000 });
      assert.equal(response.status(), 200, url);
      assert.match(await p.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content"), /connect-src 'none'/);
      assert.equal(await p.locator('input[type="password"]').count(), 0);
      assert(await p.locator("#main").innerText().then((s) => s.trim().length > 40));
    };
    await open(base);
    const urls = await p.locator(".demo-grid a").evaluateAll((links) => links.map((a) => a.href));
    assert.deepEqual(urls, names.map((name) => base + "?page=" + name));
    const button = (name) => p.getByRole("button", { name, exact: true });
    for (const url of urls) {
      await open(url);
      const name = new URL(url).searchParams.get("page");
      assert.equal(await p.locator("#top a.brand").count(), 1);
      switch (name) {
        case "timeline":
          await button("Find next activity").click();
          await p.locator('[data-act="tableView"]').first().click();
          assert.match(await p.locator("#main").innerText(), /SAT-A/);
          break;
        case "development":
          assert((await p.locator('[data-act="loadRevision"]').count()) >= 51);
          await p.locator('[data-act="loadRevision"]').filter({ hasText: "maneuver_checkout" }).first().click();
          assert(await button("Test").isDisabled());
          break;
        case "executor":
          await button("Step one second").click();
          assert.match(await p.locator("#status").innerText(), /6 s/);
          await p.locator(".tlm-pin.acquiring").first().click();
          assert.match(await p.locator("#trace").innerText(), /PROGRESS/);
          assert.doesNotMatch(await p.locator("#trace").innerText(), /undefined|NaN/);
          assert.equal(await p.locator("#trace progress").getAttribute("value"), "33");
          await button("Run example").click();
          await button("Pause example").click();
          await button("Reset").click();
          break;
        case "monitor":
          assert.equal(await p.locator("#controls button").count(), 0);
          await p.waitForFunction((s) => document.querySelector("#status").textContent !== s,
            await p.locator("#status").textContent());
          break;
        case "dss":
          await p.waitForFunction((s) => document.querySelector("#tm").textContent !== s,
            await p.locator("#tm").textContent());
          await p.locator('[data-act="receipt"]').first().click();
          assert.match(await p.locator("#receipt").innerText(), /Illustrative receipt/);
          break;
        case "admin":
          await button("Roles").click();
          await p.locator("#sec-satellite").click();
          await p.locator("#sec-timeline").click();
          assert(await p.locator('[data-act="adminSave"]').isDisabled());
          break;
      }
      console.log(channel, name, "OK");
    }
    await p.setViewportSize({ width: 375, height: 810 });
    await open(base);
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(faults, []);
    console.log("Six workspaces, mobile launch page, no server requests or page errors");
  } finally {
    await browser.close();
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
