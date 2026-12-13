// Exercise the distributed test procedures only in the isolated simulator.
"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const base = "http://127.0.0.1:19486";
const out = process.argv[2] || ".qualification/checkout-reports";
fs.mkdirSync(out, { recursive: true });
assert.equal(
  execFileSync("docker", ["port", "spell-redesign-check-checkouts-portal-1", "19486"],
    { encoding: "utf8" }).trim(),
  "127.0.0.1:19486",
);

async function check(channel) {
  const browser = await chromium.launch({ channel });
  const ctx = await browser.newContext({ viewport: { width: 1560, height: 990 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(13000);
  const api = async (action, data = {}) => {
    const res = await ctx.request.post(base + "/api/" + action, { headers: { Origin: base }, data });
    const body = await res.json();
    assert(res.ok(), action + " " + res.status() + " " + (body.error || ""));
    return body;
  };
  const dss = async () => (await api("dss", { sat: "SAT-A", test: true })).state;
  const screenshot = (name) => page.screenshot({ path: path.join(out, channel + "-" + name + ".png") });
  const begin = async (name) => {
    const state = await api("state");
    const rev = state.revisions.find((r) => r.name === name && r.active && r.folder === "Test");
    assert.equal(rev.status, "Approved");
    const source = fs.readFileSync(path.join(__dirname, "../src/openbexi_portal/procedures", name + ".py"), "utf8");
    assert.equal((await api("source", { id: rev.id })).source, source.replace(/\r\n/g, "\n"));
    const run = await api("book", {
      sat: "SAT-A", test: true, revision_id: rev.id, key: randomUUID(),
      plan: {
        mode: "now", time: 0, duration: 120000, tolerance: 0, latest_end: null,
        priority: 20, type: "INFO", service: "Antenna-1", resource: "Receiver-A", exclusive: true,
      },
    });
    assert.equal(run.destination, "test-dss-a", JSON.stringify(run.conflict));
    await page.goto(base + "/workspace/executor/" + run.id + "/");
    return run;
  };
  const finish = async (run) => {
    await page.locator("#status", { hasText: "FINISHED" }).waitFor({ timeout: 30000 });
    const detail = await api("detail", { id: run.id });
    assert.equal(detail.booking.state, "FINISHED");
    assert.deepEqual(detail.commands, []);
    const output = page.locator("#outputLog pre");
    await output.waitFor();
    const lines = (await output.textContent()).split("\n");
    const displayed = detail.report.split(/\r?\n/).filter((l) => l.includes("\tDISPLAY\t") && l.endsWith("\t1"));
    assert.deepEqual(lines, displayed.map((l) => l.split("\t")[5]));
    fs.writeFileSync(path.join(out, channel + "-" + run.procedure + ".txt"), lines.join("\n") + "\n");
    await screenshot(run.procedure);
    await page.goto(base + "/workspace/test-timeline/" + run.source_revision + "/");
    await page.locator('.bar[data-id="' + run.id + '"]').click();
    assert.equal(await page.locator("#left .procedure-output pre").textContent(), lines.join("\n"));
    return lines;
  };
  try {
    await api("login", { login: "openbexi", password: "openbexi" });
    const before = await dss();
    assert(!before.automatic_clock && !before.running, "Requires the stationary SAT-A test DSS");
    const tm = await begin("telemetry_checkout");
    const report = await finish(tm);
    const after = await dss();
    assert.deepEqual(after.telemetry, before.telemetry);
    const rows = report.filter((s) => s.startsWith("TLM "));
    assert.equal(rows.length, before.telemetry.length);
    assert(rows.length >= 28);
    for (const sample of before.telemetry) {
      const line = rows.find((l) => l.startsWith("TLM " + sample.item_id + " = "));
      assert(line, sample.item_id);
      const [reading, quality, acquired, verdict] = line.split(" | ");
      const value = sample.engineering.value;
      const raw = reading.split(" = ")[1].split(" (raw ")[0];
      if (sample.unit) assert(raw.endsWith(" " + sample.unit));
      const text = sample.unit ? raw.slice(0, -sample.unit.length - 1) : raw;
      if (typeof value === "number") assert.equal(Number(text), value);
      else if (typeof value === "boolean") assert.equal(text, value ? "True" : "False");
      else assert.equal(text, "'" + value + "'");
      assert.equal(quality, sample.quality + "/VALID");
      assert(Number.isFinite(Date.parse(acquired)));
      assert.equal(verdict, "PASS");
    }
    assert.match(report.at(-1), /0 failed, 0 missing$/);
    console.log(channel, "verified", rows.length, "current DSS values");

    const run = await begin("prompt_checkout");
    const answers = [
      "0", "0", "0", "1", "0", "0", "0", "1",
      "Orbit42", "42", "-3.25", "2026/12/12 14:30:00", "1", "1", "1", "1", "0", "0",
    ];
    for (const [i, answer] of answers.entries()) {
      const key = "P" + String(i + 1).padStart(2, "0") + " ";
      const question = page.locator("#procedureStep", { hasText: key });
      await question.waitFor();
      if (i === 17) {
        // The non-default prompt must still be waiting after its three-second timer.
        await new Promise((resolve) => setTimeout(resolve, 3650));
        assert(await question.isVisible());
      }
      if (i >= 8 && i <= 11) await page.locator("input#answer").fill(answer);
      else await page.locator("select#answer").selectOption(answer);
      if (i === 12) await screenshot("choose");
      await page.locator('[data-act="command"][data-id="answer"]').click();
    }
    await page.locator("#procedureStep", { hasText: "P19 " }).waitFor();
    const prompts = await finish(run); // No controller answer for P19.
    assert.equal(prompts.length, 21);
    assert.equal(prompts.filter((l) => l.startsWith("PASS P")).length, 19);
    assert.equal(prompts.at(-1), "Prompt checkout: 19/19 passed");
    assert.deepEqual(errors, []);
    console.log(channel, "19 prompt checks passed, both reports available, no commands");
  } catch (e) {
    await screenshot("error");
    console.error(errors, await page.locator("#status, #procedureStep, #toast").allTextContents());
    throw e;
  } finally {
    await browser.close();
  }
}

(async () => {
  for (const channel of ["chrome", "msedge"]) await check(channel);
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
