// Real browser sessions against an isolated three-worker simulator only.
// scripts/portal_compose.py --project spell-redesign-qa-realtime --port 19470 --slots 3 up
"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const project = "spell-redesign-qa-realtime";
const root = "http://127.0.0.1:19470";
assert(
  execFileSync("docker", ["port", project + "-portal-1", "19470"], { encoding: "utf8" }).includes(
    "127.0.0.1:19470",
  ),
);
const dest = process.argv[2] || ".qualification/realtime";
fs.mkdirSync(dest, { recursive: true });
async function post(ctx, action, data = {}) {
  const r = await ctx.request.post(root + "/api/" + action, { headers: { Origin: root }, data });
  const v = await r.json();
  assert.ok(r.ok(), action + " " + r.status() + " " + (v.error || ""));
  return v;
}
const sign = (ctx) => post(ctx, "login", { login: "openbexi", password: "openbexi" });
const bar = (p, r) => p.locator(`.bar[data-id="${r.id}"]`);
const phase = (p, r, label, timeout = 2000) => bar(p, r).filter({ hasText: label }).waitFor({ timeout });
const range = (p) =>
  p.locator("[data-edge]").evaluateAll((es) => es.map((e) => e.getAttribute("aria-valuenow")));

async function check(channel) {
  const browser = await chromium.launch({ channel });
  const actor = await browser.newContext();
  const observer = await browser.newContext({ viewport: { width: 1560, height: 950 } });
  const p = await observer.newPage();
  const messages = [],
    errors = [],
    pending = new Map();
  let held;
  const result = { channel, version: browser.version() };
  const request = (action, data) => post(actor, action, data);
  const monitor = (page) => {
    page.setDefaultTimeout(6000);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("websocket", (ws) =>
      ws.on("framereceived", (f) => messages.push({ url: ws.url(), data: f.payload })),
    );
  };
  monitor(p);
  const live = (page) => page.locator("#viewStatus", { hasText: "Live" }).waitFor({ timeout: 6500 });
  const cancel = async (r) => {
    await request("cancel", { id: r.id, sat: r.satellite, revision: r.revision, test: r.test });
    pending.delete(r.id);
  };
  try {
    await sign(actor);
    await sign(observer);
    const state = await request("state");
    const rev = (name) => state.revisions.find((r) => r.name === name && r.active).id;
    const book = async (name, delay = 30, test = false) => {
      const r = await request("book", {
        key: randomUUID(),
        sat: "SAT-A",
        test,
        revision_id: rev(name),
        plan: {
          mode: delay ? "delay" : "now",
          time: delay * 60000,
          duration: 60000,
          priority: 20,
          tolerance: 0,
          latest_end: null,
          type: "CMD",
          service: "Antenna-1",
          resource: "Receiver-A",
          exclusive: true,
        },
      });
      assert.ok(r.id, JSON.stringify(r.conflict));
      if (delay) pending.set(r.id, r);
      return r;
    };
    await p.goto(root + "/workspace/timeline/");
    await live(p);
    await p.locator("#lockView").check();
    const initial = await range(p);
    const clock = () => p.locator(".track .now b").first().textContent();
    const time = await clock();
    const marker = await p.locator("#overviewNow").getAttribute("style");
    await p.waitForFunction((t) => document.querySelector(".now b").textContent !== t, time);
    assert.notEqual(await p.locator("#overviewNow").getAttribute("style"), marker);
    await p.locator("#duration").fill("27");
    const marks = await p.locator("#overviewMarks i").count();
    const frames = () =>
      messages.filter((e) => e.data === "refresh" && e.url.endsWith("/api/timeline")).length;
    const n = frames();
    let t = Date.now();
    const future = await book("pass_report");
    await phase(p, future, "Booked");
    result.bookMs = Date.now() - t;
    assert.ok(result.bookMs < 1200 && frames() > n, "new booking via push");
    assert.equal(await p.locator("#duration").inputValue(), "27");
    assert.equal(await p.locator("#overviewMarks i").count(), marks + 1);
    await bar(p, future).click();
    await p.locator("#followInfo").waitFor();
    t = Date.now();
    await cancel(future);
    await phase(p, future, "Cancelled");
    await p.locator("#followInfo", { hasText: "Cancelled" }).waitFor();
    result.cancelMs = Date.now() - t;
    assert.ok(result.cancelMs < 1200);
    assert.equal(await p.locator("#followLinks a").count(), 0);
    assert.equal(await p.locator("#followActions [data-act=edit]").count(), 0);
    await p.keyboard.press("Escape");
    // Hold an old snapshot in flight while a newer commit arrives.
    let captured, release;
    const capturedResponse = new Promise((r) => (captured = r));
    const barrier = new Promise((r) => (release = r));
    const intercept = async (route) => {
      const response = await route.fetch();
      captured();
      await barrier;
      await route.fulfill({ response });
    };
    await p.route("**/api/state", intercept, { times: 1 });
    const refreshing = p.locator("[data-act=refresh]").click();
    await capturedResponse;
    const count = frames();
    const burst = await book("pass_report", 32);
    try {
      await p.waitForTimeout(300);
      assert.ok(frames() > count);
    } finally {
      release();
    }
    await refreshing;
    await phase(p, burst, "Booked", 1200);
    await cancel(burst);
    await phase(p, burst, "Cancelled");
    result.concurrentUpdate = true;
    const test = await observer.newPage();
    monitor(test);
    await test.goto(root + "/workspace/test-timeline/" + rev("pass_report") + "/");
    await live(test);
    const fixture = await book("pass_report", 34, true);
    await phase(test, fixture, "Booked", 1200);
    assert.equal(await bar(p, fixture).count(), 0);
    await cancel(fixture);
    await phase(test, fixture, "Cancelled", 1200);
    assert.equal(await bar(test, future).count(), 0);
    await test.close();
    result.dssIsolation = true;
    // Run a manual procedure in the other session and keep the dialog open through completion.
    const run = await book("status_check", 0);
    const tab = randomUUID();
    const operate = (op, extra = {}) => request("operate", { op, id: run.id, tab, ...extra });
    await phase(p, run, "PAUSED", 28000);
    assert.equal(await p.locator(".blocked .bar[data-id='" + run.id + "']").count(), 1);
    await bar(p, run).click();
    await p.locator("#followInfo", { hasText: "Resume required" }).waitFor();
    held = await operate("bind");
    await operate("run", { epoch: held.epoch, serial: held.serial });
    await phase(p, run, "RUNNING", 6500);
    await p.locator("#followInfo", { hasText: "RUNNING" }).waitFor();
    await p.locator("#facts", { hasText: "RUNNING" }).waitFor();
    assert.equal(await bar(p, run).locator(".warn").count(), 0);
    await phase(p, run, "FINISHED", 23000);
    await p.locator("#followLinks", { hasText: "View ASRUN" }).waitFor();
    await p.locator("#facts", { hasText: "FINISHED" }).waitFor();
    assert.deepEqual(await range(p), initial);
    await p.locator("#followLinks button").click();
    await p.locator("#left", { hasText: "ASRUN" }).waitFor();
    result.phases = ["PAUSED", "RUNNING", "FINISHED", "ASRUN"];
    await p.close();
    // Deny just the socket. Active HTTP polling must work, then reconnect
    // and reconcile the missed period when the socket is available again.
    const fallback = await observer.newPage();
    monitor(fallback);
    let online = true;
    await fallback.routeWebSocket("**/api/timeline", (ws) => {
      if (online) ws.connectToServer();
      else ws.close();
    });
    await fallback.goto(root + "/workspace/timeline/");
    await live(fallback);
    online = false;
    await fallback.evaluate(() => feed.close());
    await fallback.locator("#viewStatus", { hasText: "Polling" }).waitFor();
    const other = await book("pass_report", 38);
    await phase(fallback, other, "Booked", 3500);
    online = true;
    await live(fallback);
    await cancel(other);
    await phase(fallback, other, "Cancelled", 1200);
    result.pollAndReconnect = true;
    assert.deepEqual(errors, []);
    assert.ok(
      messages.every((m) => ["heartbeat", "refresh"].includes(m.data)),
      "data-free notifications only",
    );
    result.refreshFrames = frames();
    // Invalidate the session from another tab. Old authenticated data must disappear.
    await post(observer, "logout");
    await fallback.locator("#top .badge", { hasText: "OFFLINE DEMO" }).waitFor();
    assert.equal(await bar(fallback, other).count(), 0);
    result.logout = true;
    console.log(result);
    fs.writeFileSync(path.join(dest, channel + "-live.json"), JSON.stringify(result, null, 2));
  } catch (err) {
    console.error(result, errors);
    for (const [i, tab] of observer.pages().entries())
      await tab.screenshot({ path: path.join(dest, channel + "-failure" + i + ".png") });
    throw err;
  } finally {
    for (const r of pending.values()) await cancel(r).catch(() => {});
    await browser.close();
  }
}
(async () => {
  for (const channel of ["chrome", "msedge"]) await check(channel);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
