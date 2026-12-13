// Run only against the isolated Admin simulator. Use new accounts so this
// exercise never overwrites the preferences of an existing operator.
"use strict";
const { chromium } = require("playwright");
const { randomUUID } = require("node:crypto");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const path = require("node:path");
const root = "http://127.0.0.1:19472";
assert(
  execFileSync("docker", ["port", "spell-redesign-qa-admin-portal-1", "19472"], {
    encoding: "utf8",
  }).includes("127.0.0.1:19472"),
);
const viewport = { width: 1480, height: 940 };
const request = async (ctx, route, data = {}) => {
  const response = await ctx.request.post(root + "/api/" + route, { headers: { Origin: root }, data });
  const value = await response.json();
  assert.ok(response.ok(), value.error);
  return value;
};
const read = (ctx) => request(ctx, "state");
const action = (p, name) => p.locator('[data-act="' + name + '"]');
const divider = (p, name) => p.locator('[data-panel="' + name + '"]');
async function visit(ctx, route) {
  const p = await ctx.newPage();
  await p.goto(root + "/workspace/" + route + "/");
  await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
  return p;
}
async function value(p, name) {
  return Number(await divider(p, name).getAttribute("aria-valuenow"));
}
async function measure(p, name) {
  const grip = divider(p, name);
  const actual = await grip.evaluate((el) => {
    const panel = document.getElementById(el.getAttribute("aria-controls"));
    return el.getAttribute("aria-orientation") === "horizontal" ? panel.offsetHeight : panel.offsetWidth;
  });
  assert.equal(actual, await value(p, name), name + " physical size matches ARIA");
  return actual;
}
async function persist(p, fn) {
  const [response] = await Promise.all([
    p.waitForResponse((r) => r.url() === root + "/api/preferences"),
    fn(),
  ]);
  const data = await response.json();
  assert.ok(response.ok(), data.error);
  return data;
}
async function drag(p, name, delta, touch = false) {
  const grip = divider(p, name);
  await grip.scrollIntoViewIfNeeded();
  const box = await grip.boundingBox();
  const x = Math.round(box.x + box.width / 2),
    y = Math.round(Math.min(box.y + box.height / 2, box.y + 94));
  const sideways = (await grip.getAttribute("aria-orientation")) === "vertical";
  const move = (d) => ({ x: x + (sideways ? d : 0), y: y + (sideways ? 0 : d) });
  const original = await measure(p, name);
  if (touch) {
    const cdp = await p.context().newCDPSession(p);
    const send = (type, d) =>
      cdp.send("Input.dispatchTouchEvent", { type, touchPoints: type === "touchEnd" ? [] : [move(d)] });
    await send("touchStart", 0);
    await send("touchMove", delta / 2);
    await send("touchMove", delta);
    await send("touchEnd", delta);
    await cdp.detach();
  } else {
    await p.mouse.move(x, y);
    await p.mouse.down();
    await p.mouse.move(move(delta).x, move(delta).y, { steps: 6 });
    await p.mouse.up();
  }
  const expected = original + (["right", "ai", "overview"].includes(name) ? -1 : 1) * delta;
  assert.equal(await measure(p, name), expected, name + " drag");
  return expected;
}
async function verify(channel) {
  const browser = await chromium.launch({ channel });
  const errors = [],
    created = [];
  const newSession = async (login, password) => {
    const ctx = await browser.newContext({ viewport, hasTouch: true });
    ctx.setDefaultTimeout(8500);
    ctx.on("page", (p) => p.on("pageerror", (e) => errors.push(e.message)));
    await request(ctx, "login", { login, password });
    return ctx;
  };
  const owner = await newSession("openbexi", "openbexi");
  const create = async (role) => {
    const id = "layout-" + randomUUID().slice(0, 12),
      password = randomUUID();
    const account = await request(owner, "admin", {
      kind: "user",
      id,
      version: 0,
      fields: { roles: [role], satellites: ["SAT-A"], password },
    });
    created.push(account);
    return { id, password, ctx: await newSession(id, password) };
  };
  try {
    const first = await create("admin"),
      second = await create("monitor");
    const ctx = first.ctx;
    const admin = await visit(ctx, "admin");
    await admin.locator("#display").fill("Keep this unsaved name");
    const start = await measure(admin, "ai");
    await persist(admin, () => drag(admin, "ai", -70));
    await persist(admin, () => drag(admin, "records", 50, true));
    const records = await measure(admin, "records");
    assert.equal(await admin.locator("#display").inputValue(), "Keep this unsaved name");
    for (const width of [1100, 1024, 740, 390, 320, 1480]) {
      await admin.setViewportSize({ width, height: 860 });
      await admin.evaluate(
        () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
      );
      assert.ok(
        await admin.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
        "Admin overflow " + width,
      );
    }
    assert.equal(await measure(admin, "ai"), start + 70);
    assert.equal(await measure(admin, "records"), records);
    await persist(admin, () => divider(admin, "records").dblclick());
    assert.equal((await read(ctx)).panelSizes["admin.records"], undefined);
    for (let i = 0; i < 6; i++) await divider(admin, "ai").press("ArrowLeft");
    await admin.waitForFunction(() => !pendingPanels.size);
    assert.equal((await read(ctx)).panelSizes["admin.ai"], start + 130);
    await admin.reload();
    await admin.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
    assert.equal(await measure(admin, "ai"), start + 130);
    await admin.locator("#sec-timeline").click();
    const ops = await visit(ctx, "timeline");
    const other = await visit(second.ctx, "timeline");
    const rev = (await read(ctx)).revisions.find((r) => r.active);
    const test = await visit(ctx, "test-timeline/" + rev.id);
    await ops.locator("#lockView").check();
    const range = () =>
      ops.locator("[data-edge]").evaluateAll((els) => els.map((el) => el.getAttribute("aria-valuenow")));
    const locked = await range();
    const initialRight = await measure(ops, "right");
    await persist(ops, () => drag(ops, "right", -54));
    await action(ops, "tree").first().click();
    await persist(ops, () => drag(ops, "left", 38));
    const overview = await measure(ops, "overview");
    await persist(ops, () => drag(ops, "overview", -39));
    assert.deepEqual(await range(), locked);
    assert.equal(await measure(other, "right"), initialRight);
    assert.equal(await measure(test, "right"), initialRight);
    for (const name of ["left", "right", "overview"]) {
      const base = await measure(test, name);
      const key = name === "overview" ? "ArrowUp" : name === "right" ? "ArrowLeft" : "ArrowRight";
      const saved = await persist(test, () => divider(test, name).press(key));
      assert.equal(saved.panelSizes["test-timeline." + name], base + 10);
    }
    assert.equal(await measure(ops, "right"), initialRight + 54);
    await action(ops, "settings").click();
    await ops.locator('#modal input[value="midnight"]').check();
    await persist(ops, () => action(ops, "applySettings").click());
    for (const t of [ops, test]) await t.locator('.board[data-timeline-style="midnight"]').waitFor();
    await admin.locator('#record input[value="midnight"]:checked').waitFor();
    await action(other, "settings").click();
    await other.locator('#modal input[value="paper"]').check();
    await persist(other, () => action(other, "applySettings").click());
    await other.locator('.board[data-timeline-style="paper"]').waitFor();
    assert.equal((await read(ctx)).timeline.style, "midnight");
    assert.deepEqual((await read(second.ctx)).panelSizes, {});
    assert.equal((await read(second.ctx)).timeline.style, "paper");
    assert.deepEqual(await range(), locked);
    const revisit = await newSession(first.id, first.password);
    const restored = await visit(revisit, "timeline");
    await restored.locator('.board[data-timeline-style="midnight"]').waitFor();
    assert.equal(await measure(restored, "right"), initialRight + 54);
    assert.equal(await measure(restored, "overview"), overview + 39);
    await persist(restored, () => divider(restored, "right").press("Enter"));
    await ops.locator('[data-panel="right"][aria-valuenow="' + initialRight + '"]').waitFor();
    await revisit.close();
    const page = await visit(ctx, "development");
    const finished =
      (await read(ctx)).bookings.find((run) => run.state === "FINISHED")?.id || "layout-example";
    for (const [route, panels] of [
      ["development", ["library"]],
      ["executor", ["sidebar"]],
      ["monitor", ["sidebar"]],
      ["dss", ["telemetry", "log"]],
    ]) {
      const ref = ["executor", "monitor"].includes(route) ? finished + "/" : "";
      await page.goto(root + "/workspace/" + route + "/" + ref);
      await page.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
      for (const name of panels) {
        const orig = await measure(page, name);
        const key = name === "log" ? "ArrowDown" : "ArrowRight";
        const saved = await persist(page, () => divider(page, name).press("Shift+" + key));
        assert.equal(saved.panelSizes[route + "." + name], orig + 40);
        await page.reload();
        await page.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
        assert.equal(await measure(page, name), orig + 40);
      }
    }
    const standalone = await browser.newContext({ viewport, offline: true });
    const offline = await standalone.newPage();
    await offline.goto(
      pathToFileURL(path.resolve("src/openbexi_portal/web/index.html")).href + "?page=timeline",
    );
    await drag(offline, "right", -50);
    await action(offline, "settings").click();
    await offline.locator('#modal input[value="contrast"]').check();
    await action(offline, "applySettings").click();
    await offline.reload();
    await offline.locator('.board[data-timeline-style="contrast"]').waitFor({ timeout: 4000 });
    assert.equal(await measure(offline, "right"), initialRight + 50);
    await standalone.close();
    assert.deepEqual(errors, []);
    console.log(
      channel,
      "panel resize, keyboard, touch, reset, account isolation, second login, cross-tab style and offline checks passed",
    );
  } finally {
    try {
      for (const entry of created)
        await request(owner, "admin", {
          kind: "user",
          id: entry.id,
          version: entry.version,
          delete: true,
        });
      await request(owner, "logout");
    } finally {
      await browser.close();
    }
  }
}
(async () => {
  for (const channel of ["chrome", "msedge"]) await verify(channel);
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
