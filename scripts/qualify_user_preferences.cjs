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
async function visit(ctx, route) {
  const p = await ctx.newPage();
  await p.goto(root + "/workspace/" + route + "/");
  await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
  return p;
}
async function settled(p) {
  await p.waitForFunction(
    () => !timelinePrefs.timer && !timelinePrefs.sending && !timelinePrefs.savingDisplay && !themeWrite,
  );
}
async function reload(p) {
  await p.reload();
  await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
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
    const id = "pref-" + randomUUID().slice(0, 12),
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
    const legacy = {
      start: 1797102000000,
      span: 3600000,
      values: ["old", "All", "All", "CMD", "All", ""],
    };
    const seed = await ctx.newPage();
    await seed.goto(root + "/api/health");
    await seed.evaluate(
      ({ id, other, legacy }) => {
        localStorage.setItem(
          "spell." + other + ".views.timeline",
          JSON.stringify({ "Someone else": legacy }),
        );
        localStorage.setItem(
          "spell." + id + ".views.timeline",
          JSON.stringify({ Broken: { values: [] }, Legacy: legacy }),
        );
        localStorage.setItem(
          "spell." + id + ".timelineOptions",
          JSON.stringify({ compact: true, legend: false }),
        );
        localStorage.setItem("spell.theme." + id, JSON.stringify("dark"));
      },
      { id: first.id, other: second.id, legacy },
    );
    await seed.close();
    const ops = await visit(ctx, "timeline");
    const click = async (p, name) => {
      await action(p, name).click();
      await settled(p);
    };
    const pressed = async (p, name) =>
      assert.equal(await action(p, name).getAttribute("aria-pressed"), "true", name);
    const themeOf = (p) => p.locator("html").getAttribute("data-theme");
    const initial = await read(ctx);
    assert.equal(await themeOf(ops), "dark");
    assert.deepEqual(initial.workspaces.timeline.views, { Legacy: legacy });
    assert.deepEqual(initial.display, { compact: true, legend: false });
    const route = "test-timeline/" + initial.revisions[0].id;
    const test = await visit(ctx, route);
    await click(ops, "theme");
    await test.locator("html[data-theme=light]").waitFor();
    await click(ops, "settings");
    await ops.locator("#modal input[value=contrast]").check();
    await ops.locator("#dense").uncheck();
    await ops.locator("#showScaleKey").check();
    await ops.locator("#showNow").uncheck();
    await ops.locator("#inertia").uncheck();
    await click(ops, "applySettings");
    await click(ops, "overviewToggle");
    await click(ops, "depth");
    await test.locator(".board[data-timeline-style=contrast] #chart.depth").waitFor();
    await test.locator("#overview").waitFor({ state: "hidden" });
    await click(ops, "filters");
    const fields = {
      search: "status",
      lane: "SAT-A",
      procFilter: "status_check",
      typeFilter: "CMD",
      stateFilter: "FINISHED",
      ownerFilter: "openbexi",
    };
    for (const [id, value] of Object.entries(fields)) {
      const field = ops.locator("#" + id);
      if (id === "ownerFilter" || id === "search") await field.fill(value);
      else await field.selectOption(value);
    }
    await ops.locator("#from").fill("2026-12-12T10:00");
    await ops.locator("#until").fill("2026-12-12T15:00");
    await click(ops, "range");
    const name = "Shift <A> & watch";
    await ops.locator("#viewName").fill(name);
    await click(ops, "saveView");
    await ops.waitForFunction((n) => document.querySelector("#pick").value === n, name);
    const checkFilters = async (p) => {
      assert(await p.locator("#filterTools").isVisible());
      for (const [id, value] of Object.entries(fields))
        assert.equal(await p.locator("#" + id).inputValue(), value, id);
      assert.equal(await p.locator("#pick").inputValue(), name);
    };
    await click(ops, "clearFilters");
    assert.equal(await ops.locator("#search").inputValue(), "");
    await click(ops, "restore");
    await checkFilters(ops);
    await ops.locator("#lockView").check();
    await settled(ops);
    await click(ops, "tableView");
    await click(ops, "attention");
    await reload(ops);
    await pressed(ops, "attention");
    await click(ops, "attention");
    await pressed(ops, "tableView");
    assert.equal(await themeOf(ops), "light");
    assert.equal(await test.locator("#search").inputValue(), "");
    assert.equal(await test.locator("#pick option").count(), 0);
    assert(await test.locator("#filterTools").isHidden());
    await test.locator("#search").fill("DSS only");
    await test.locator("#autoScale").check();
    await settled(test);
    const snapshot = await read(ctx);
    assert.deepEqual(snapshot.display, {
      compact: false,
      legend: true,
      inertia: false,
      nowLine: false,
      overview: false,
      depth: true,
    });
    assert.deepEqual(snapshot.workspaces.timeline.views[name], {
      start: Date.parse("2026-12-12T10:00Z"),
      span: 18000000,
      values: Object.values(fields),
    });
    assert.equal(snapshot.workspaces["test-timeline"].controls.search, "DSS only");
    assert.equal(snapshot.workspaces["test-timeline"].controls.autoScale, true);
    await ctx.close();
    const fresh = await newSession(first.id, first.password);
    const later = await visit(fresh, "timeline");
    await checkFilters(later);
    await pressed(later, "tableView");
    assert(await later.locator("#lockView").isChecked());
    assert.equal(await later.locator("#from").inputValue(), "2026-12-12T10:00");
    await later.locator("#lockView").uncheck();
    await settled(later);
    await click(later, "chartView");
    await click(later, "theme");
    const admin = await visit(fresh, "admin");
    assert.equal(await themeOf(admin), "dark");
    const newTest = await visit(fresh, route);
    assert.equal(await newTest.locator("#search").inputValue(), "DSS only");
    assert(await newTest.locator("#autoScale").isChecked());
    const other = await visit(second.ctx, "timeline");
    assert.equal(await themeOf(other), "light");
    assert.equal(await other.locator("#pick option").count(), 0);
    assert.equal(await other.locator("#search").inputValue(), "");
    assert(await other.locator("#overview").isVisible());
    assert.equal((await read(second.ctx)).preferenceVersion, 0);
    await click(later, "forget");
    await later.waitForFunction(() => document.querySelector("#pick").value === "Legacy");
    await click(later, "forget");
    await later.waitForFunction(() => !document.querySelector("#pick").options.length);
    await click(later, "clearFilters");
    await reload(later);
    assert.equal(await later.locator("#pick option").count(), 0);
    assert.equal(await later.locator("#lane").inputValue(), "All");
    assert.equal(await later.locator("#search").inputValue(), "");
    assert.equal((await read(fresh)).workspaces["test-timeline"].controls.search, "DSS only");
    const standalone = await browser.newContext({ viewport, offline: true });
    const demo = await standalone.newPage();
    await demo.goto(
      pathToFileURL(path.resolve("src/openbexi_portal/web/index.html")).href + "?page=timeline",
    );
    await click(demo, "theme");
    await click(demo, "filters");
    await demo.locator("#search").fill("demo");
    await demo.locator("#viewName").fill("offline");
    await click(demo, "saveView");
    await demo.reload();
    assert.equal(await themeOf(demo), "dark");
    assert.equal(await demo.locator("#search").inputValue(), "demo");
    assert.equal(await demo.locator("#pick").inputValue(), "offline");
    await standalone.close();
    assert.deepEqual(errors, []);
    console.log(
      channel,
      "timeline filters, settings, views, theme, private migration, isolation, fresh login, live and offline checks passed",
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
