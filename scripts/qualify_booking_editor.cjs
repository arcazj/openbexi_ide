// Run against the isolated DSS stack documented in SPELL_PORTAL_SIMULATION.md.
"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const root = "http://127.0.0.1:19484";
const dest = process.argv[2] || ".qualification/booking-edit";
const port = execFileSync("docker", ["port", "spell-redesign-check-booking-portal-1", "19484"], {
  encoding: "utf8",
});
assert.equal(port.trim(), "127.0.0.1:19484");
fs.mkdirSync(dest, { recursive: true });
const iso = (time) => new Date(time).toISOString().slice(0, 19);
// A native datetime-local input omits the seconds component on whole minutes.
const localInput = (time) => iso(time).replace(/:00$/, "");
const utc = (time) => iso(time).replace("T", " ");

async function check(channel) {
  const browser = await chromium.launch({ channel });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 940 } });
  const p = await ctx.newPage();
  p.setDefaultTimeout(8000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const request = async (action, data = {}, status = 200) => {
    const response = await ctx.request.post(root + "/api/" + action, { headers: { Origin: root }, data });
    const result = await response.json();
    assert.equal(response.status(), status, action + " " + (result.error || ""));
    return result;
  };
  let id;
  const current = async () => (await request("state")).bookings.find((r) => r.id === id);
  const bar = () => p.locator('.bar[data-id="' + id + '"]');
  const showCode = async () => {
    await p.locator("#right [data-act=preview]").click();
    await p.locator("#previewSource").waitFor();
    assert(await p.locator("#chart").isHidden());
    assert(await p.locator("[data-act=discardPreview]").isVisible());
  };
  const onTimeline = async () => {
    await p.locator("#chart").waitFor();
    assert.equal(await p.locator("#previewSource").count(), 0);
  };
  const edit = async () => {
    await bar().click();
    await p.locator("#followLinks [data-act=edit]").click();
    await p.locator("#booking").waitFor();
  };
  const clickAndSave = async () => {
    const response = p.waitForResponse(root + "/api/book");
    await p.locator("#commit").click();
    const saved = await (await response).json();
    assert.ok(saved.id, JSON.stringify(saved));
    await p.locator("#right").waitFor({ state: "hidden" });
    return saved;
  };
  try {
    await request("login", { login: "openbexi", password: "openbexi" });
    const state = await request("state");
    const rev = (name) => state.revisions.find((r) => r.name === name && r.active).id;
    const open = async (name) => {
      await p.goto(root + "/workspace/test-timeline/" + rev(name) + "/");
      await p.locator("#viewStatus", { hasText: "Live" }).waitFor();
      await p.locator("#booking").waitFor();
    };
    await open("status_check");
    assert.equal(await p.locator("#executionMode").inputValue(), "manual");
    assert(await p.locator("#executionMode").isDisabled());
    await open("lrm_logic");
    assert.equal(await p.locator("#executionMode").inputValue(), "automatic");
    assert(await p.locator("#tolerance").isDisabled());
    assert.equal(await p.locator("#tolerance").inputValue(), "0");
    const source = await request("source", { id: rev("lrm_logic") });
    await showCode();
    assert.equal(await p.locator("#previewTitle").innerText(), source.name);
    const text = await p.locator("#previewSource .code").evaluateAll((lines) =>
      lines.map((line) => line.textContent.slice(line.querySelector("small").textContent.length + 1)),
    );
    assert.equal(text.join("\n"), source.source);
    assert.equal(await p.locator("#commit.immediate:enabled").innerText(), "Start now");
    await p.locator("#timing").selectOption("delay");
    await onTimeline();
    await p.locator("#proposal .strip").waitFor();
    assert.equal(await p.locator("#commit").innerText(), "Confirm booking");
    await p.locator("[data-act=discardPreview]").click();
    await onTimeline();
    assert.equal((await request("state")).bookings.length, state.bookings.length);
    await open("lrm_logic");
    // A late source response must not reopen a cancelled proposal.
    let release;
    const hold = new Promise((resolve) => (release = resolve));
    const url = root + "/api/source";
    await p.route(url, async (route) => {
      await hold;
      await route.continue();
    }, { times: 1 });
    const response = p.waitForResponse(url);
    await p.locator("#right [data-act=preview]").click();
    await p.locator("[data-act=discardPreview]").click();
    release();
    await (await response).finished();
    await onTimeline();
    assert(await p.locator("#right").isHidden());
    await open("lrm_logic");
    const start = Math.floor(Date.now() / 1000) * 1000 + 600000;
    await p.locator("#at").fill(localInput(start));
    assert.equal(await p.locator("#timing").inputValue(), "at");
    assert.equal(await p.locator("#tolerance").inputValue(), "10");
    await p.locator("#duration").fill("1");
    await p.locator("#tolerance").fill("2");
    await p.locator("#right [data-act=preview]").click();
    const original = await clickAndSave();
    id = original.id;
    assert.equal(original.test, true);
    assert.equal(original.start, start);
    assert.equal(original.auto_latest_end, true);
    await onTimeline();
    await edit();
    await showCode();
    assert(await p.locator("#right [data-act=cancel]").isHidden());
    await p.locator("[data-act=discardPreview]").click();
    await onTimeline();
    assert.equal((await current()).revision, original.revision);
    await edit();
    // A schedule update from another tab must invalidate the open editor.
    const revision = original.revision;
    const changed = await request("book", {
      id, sat: original.satellite, revision, revision_id: original.source_revision,
      test: true, key: randomUUID(),
      plan: {
        mode: "at", time: start + 60000, tolerance: 120000, duration: 60000, latest_end: null,
        type: original.type, service: original.service, resource: original.resource,
        exclusive: true, priority: original.priority,
      },
    });
    assert.equal(changed.id, id);
    await p.locator("#right", { hasText: "Booking changed" }).waitFor();
    const observer = await ctx.newPage();
    observer.setDefaultTimeout(8000);
    observer.on("pageerror", (e) => errors.push(e.message));
    await observer.goto(p.url());
    await observer.locator('.bar[data-id="' + id + '"]').click();
    await observer.locator("#followInfo", { hasText: "automatic" }).waitFor();
    await edit();
    assert.equal(await p.locator("#latestEnd").inputValue(), "");
    assert.equal(await p.locator("#earliest").inputValue(), utc(changed.start));
    for (const field of ["earliest", "latest"]) {
      assert.equal(await p.locator("#" + field + "[type=text][readonly]").count(), 1);
    }
    const later = start + 900000;
    await p.locator("#at").fill(localInput(later));
    assert.equal(await p.locator("#earliest").inputValue(), utc(later));
    assert.equal(await p.locator("#latest").inputValue(), utc(later + 120000));
    await p.locator("#right [data-act=preview]").click();
    await p.locator("#proposal .block").waitFor();
    await p.locator("#executionMode").selectOption("manual");
    assert(await p.locator("#commit").isDisabled());
    assert(await p.locator("#modeNote").isVisible());
    await p.locator("#booking").evaluate((el) => (el.scrollTop = 0));
    await p.locator("#right").screenshot({ path: path.join(dest, channel + "-fields.png") });
    await p.locator("#right [data-act=preview]").click();
    await p.locator("#proposal .strip").waitFor();
    assert.equal((await current()).start, changed.start);
    assert.equal((await current()).execution_mode, "automatic");
    await p.locator("#right").screenshot({ path: path.join(dest, channel + "-edit.png") });
    const saved = await clickAndSave();
    assert.equal(saved.id, id);
    assert.equal(saved.start, later);
    assert.equal(saved.execution_mode, "manual");
    await observer.locator("#followInfo", { hasText: "manual" }).waitFor();
    assert.match(await observer.locator("#facts").textContent(), /manual/);
    await observer.close();
    await edit();
    assert.equal(await p.locator("#executionMode").inputValue(), "manual");
    await p.locator("[data-act=activeNow]").click();
    await p.locator("#proposal .strip").waitFor();
    assert.equal(await p.locator("#timing").inputValue(), "now");
    assert.equal(await p.locator("#earliest").inputValue(), await p.locator("#latest").inputValue());
    assert.equal(await p.locator("#commit").innerText(), "Start paused");
    assert.equal((await current()).start, later);
    const immediate = await clickAndSave();
    assert.equal(immediate.id, id);
    assert.equal(immediate.mode, "now");
    await bar().filter({ hasText: "PAUSED" }).waitFor({ timeout: 30000 });
    await bar().click();
    await p.locator("#followInfo", { hasText: "Resume required" }).waitFor();
    assert.equal(await p.locator("[data-act=edit]").count(), 0);
    const paused = await current();
    await request("book", {
      id, sat: paused.satellite, revision: paused.revision, revision_id: paused.source_revision,
      key: randomUUID(), test: true, plan: { mode: "at", time: later, execution_mode: "automatic" },
    }, 409);
    const tab = randomUUID();
    const bound = await request("operate", { id, tab, op: "bind" });
    await request("operate", { id, tab, op: "run", epoch: bound.epoch, serial: bound.serial });
    await bar().filter({ hasText: "FINISHED" }).waitFor({ timeout: 25000 });
    assert.equal((await current()).execution_mode, "manual");
    await open("lrm_logic");
    await showCode();
    // The timeline must return before the server acknowledges the start.
    let submit;
    const gate = new Promise((resolve) => (submit = resolve));
    const bookURL = root + "/api/book";
    await p.route(bookURL, async (route) => {
      await gate;
      await route.continue();
    }, { times: 1 });
    const startResponse = p.waitForResponse(bookURL);
    await p.getByRole("button", { name: "Start now", exact: true }).click();
    await onTimeline();
    assert(await p.locator("#right").isHidden());
    submit();
    const automatic = await (await startResponse).json();
    assert.ok(automatic.id, JSON.stringify(automatic.conflict));
    id = automatic.id;
    assert.equal(automatic.mode, "now");
    assert.equal(automatic.execution_mode, "automatic");
    await bar().filter({ hasText: "FINISHED" }).waitFor({ timeout: 30000 });
    await onTimeline();
    assert.deepEqual(errors, []);
    console.log(channel, browser.version(), "verified source, cancellation, delayed replies, rescheduling, manual and automatic starts");
  } catch (e) {
    await p.screenshot({ path: path.join(dest, channel + "-error.png") });
    console.error(errors, await p.locator("#right").innerText().catch(() => ""));
    throw e;
  } finally {
    const row = id && await current().catch(() => null);
    if (row && row.state === "Booked") {
      await request("cancel", { id, sat: row.satellite, test: true, revision: row.revision });
    }
    await browser.close();
  }
}

(async () => {
  for (const channel of ["chrome", "msedge"]) await check(channel);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
