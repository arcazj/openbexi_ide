// Verify live CTRL and MON on the isolated mission profile. Never point at an operator deployment.
const { chromium } = require("playwright");
const fs = require("node:fs"),
  path = require("node:path"),
  { randomUUID } = require("node:crypto"),
  assert = require("node:assert/strict");
const base = "http://127.0.0.1:19461",
  out = process.argv[2];
async function call(ctx, action, data = {}) {
  const r = await ctx.request.post(base + "/api/" + action, { headers: { Origin: base }, data });
  assert.equal(r.status(), 200, action);
  return r.json();
}
async function main() {
  const binding = require("node:child_process").execFileSync(
    "docker",
    ["port", "spell-redesign-check-mission-portal-1", "19461"],
    { encoding: "utf8" },
  );
  assert(binding.includes("127.0.0.1:19461"));
  fs.mkdirSync(out, { recursive: true });
  const edge = await chromium.launch({ channel: "msedge" }),
    chrome = await chromium.launch({ channel: "chrome" });
  try {
    const ctrl = await edge.newContext({ viewport: { width: 1420, height: 960 } });
    const mon = await chrome.newContext({ viewport: { width: 1380, height: 970 } });
    await call(ctrl, "login", { login: "openbexi", password: "openbexi" });
    const login = "viewer" + randomUUID().slice(0, 8),
      password = randomUUID();
    await call(ctrl, "admin", {
      kind: "user",
      id: login,
      version: 0,
      fields: { password, roles: ["monitor"], satellites: ["SAT-A"] },
    });
    await call(mon, "login", { login, password });
    const rev = (await call(ctrl, "state")).revisions.find(
      (v) => v.name === "maneuver_checkout" && v.active,
    );
    const job = await call(ctrl, "book", {
      sat: "SAT-A",
      test: false,
      revision_id: rev.id,
      key: randomUUID(),
      plan: {
        mode: "now",
        time: 0,
        duration: 90000,
        tolerance: 0,
        latest_end: null,
        priority: 20,
        type: "CMD",
        service: "Antenna-1",
        resource: "Receiver-A",
        exclusive: true,
      },
    });
    assert(job.id);
    const frames = { executor: [], monitor: [] };
    const errors = [];
    async function open(ctx, page) {
      const p = await ctx.newPage();
      p.on("pageerror", (e) => errors.push(e.message));
      p.on("websocket", (ws) =>
        ws.on("framereceived", (e) => {
          if (e.payload) frames[page].push(JSON.parse(e.payload));
        }),
      );
      await p.goto(base + "/workspace/" + page + "/" + job.id + "/");
      const pin = p.locator('.tlm-pin[data-id$=":TM.AOCS.PROGRESS"]');
      await pin.waitFor();
      if (page === "monitor") await p.locator('[data-act="theme"]').click();
      await pin.click();
      await p.waitForFunction(() => document.querySelectorAll("#trace li").length === 5);
      const initial = await p.locator("#trace progress").getAttribute("value");
      assert((await p.locator("#trace").innerText()).includes("Waiting"));
      await p.waitForFunction(
        (x) => Number(document.querySelector("#trace progress").value) > Number(x) + 14,
        initial,
      );
      await p.screenshot({ path: path.join(out, page + ".png") });
      await p.waitForFunction(() => document.querySelector("#trace").innerText.includes("Satisfied"));
      assert.equal(await p.locator("#trace svg").count(), 1);
      const value = Number(await p.locator("#trace progress").getAttribute("value"));
      assert(value >= 80);
      await p.keyboard.press("Escape");
      assert(await p.locator("#telemetry").isHidden());
      assert.equal(await p.evaluate(() => document.activeElement.dataset.id), "12:TM.AOCS.PROGRESS");
      assert(frames[page].some((m) => m.id === job.id && m.count >= 2));
      return { p, value };
    }
    const [a, b] = await Promise.all([open(ctrl, "executor"), open(mon, "monitor")]);
    assert.equal(a.value, b.value);
    assert.equal(await b.p.locator('[data-act="command"]').count(), 0);
    const status = a.p.locator('.tlm-pin[data-id^="18:"]');
    await status.click();
    await a.p.getByRole("button", { name: "Answer prompt", exact: true }).click();
    await a.p.waitForFunction(() => document.querySelector("#trace")?.innerText.includes("SLEWING"));
    await a.p.waitForFunction(() => document.querySelector("#trace")?.innerText.includes("Satisfied"));
    await b.p.locator("#status").filter({ hasText: "FINISHED" }).waitFor();
    const detail = await call(mon, "detail", { id: job.id });
    assert.equal(detail.commands.length, 2);
    assert.equal(detail.observations.length, 7);
    assert(detail.observations.every((x) => ["Satisfied", "Read"].includes(x.status)));
    assert.deepEqual(errors, []);
    const result = {
      id: job.id,
      execution: detail.booking.execution_id,
      revision: rev.id,
      utc: new Date().toISOString(),
      executor: edge.version(),
      monitor: chrome.version(),
      observed: a.value,
      frames: [frames.executor.length, frames.monitor.length],
      checks: detail.observations.map((t) => ({
        line: t.line,
        name: t.channel,
        status: t.status,
        count: t.count,
      })),
      effects: detail.commands.length,
      errors,
    };
    fs.writeFileSync(path.join(out, "pins.json"), JSON.stringify(result, null, 2));
    console.log(result);
  } finally {
    await edge.close();
    await chrome.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
