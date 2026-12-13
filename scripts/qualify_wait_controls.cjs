// Exercise the test-only Executor controls through an isolated local portal.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const [project, port, output, channel = "chrome"] = process.argv.slice(2);
assert(/^spell-redesign-qa[a-z0-9-]+$/.test(project));
assert(/^\d{4,5}$/.test(port) && !["19443", "19444"].includes(port));
assert(["msedge", "chrome"].includes(channel));
const endpoint = "127.0.0.1:" + port;
const base = "http://" + endpoint;
const bindings = execFileSync("docker", ["port", project + "-portal-1"], { encoding: "utf8" });
assert(bindings.split(/\s+/).includes(endpoint));

async function main() {
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ channel });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 920 } });
    const api = async (action, data) => {
      const response = await context.request.post(base + "/api/" + action, {
        headers: { Origin: base }, data,
      });
      assert.equal(response.status(), 200, action);
      return response.json();
    };
    await api("login", { login: "openbexi", password: "openbexi" });
    const source = [
      '"""SPELL 2.4.4 · Operator control of a timed wait."""',
      "from spell.lang.functions import Display, WaitFor",
      "",
      "Display('Waiting for the test interval')",
      "assert WaitFor(45, HandleError=False, PromptUser=False) is True",
      "Display('Operator resumed the test procedure')",
      "",
    ].join("\n");
    const revision = await api("save", {
      name: "wait_control_" + randomUUID().slice(0, 6), folder: "Test", mode: "automatic",
      source, summary: "Operator control of a timed wait", sat: "SAT-A", parent: null,
    });
    const job = await api("book", {
      key: randomUUID(), sat: "SAT-A", test: true, revision_id: revision.id,
      plan: { mode: "delay", time: 0, duration: 90000, tolerance: 15000, latest_end: null,
        priority: 20, type: "CMD", service: "Antenna-1", resource: "Receiver-A", exclusive: true },
    });
    assert(job.test && job.destination === "test-dss-a");
    const errors = [];
    const page = await context.newPage();
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(base + "/workspace/executor/" + job.id + "/");
    const button = (name) => page.locator("#controls").getByRole("button", { name, exact: true });
    await button("Interrupt wait").click();
    await button("Complete wait and pause").waitFor();
    await button("Skip wait and pause").waitFor();
    const stopped = await api("detail", { id: job.id });
    assert.equal(stopped.booking.phase, "INTERRUPTED");
    await page.screenshot({ path: path.join(output, channel + "-wait.png"), animations: "disabled" });
    await button("Skip wait and pause").click();
    await button("Resume").click();
    const deadline = Date.now() + 24000;
    while (Date.now() < deadline) {
      const detail = await api("detail", { id: job.id });
      if (detail.booking.state === "FINISHED") {
        const actions = detail.events.filter((e) => e.kind === "Controller action").map((e) => e.detail);
        assert.deepEqual(actions, ["interrupt", "skip_wait", "run"]);
        assert(detail.report.includes("Operator resumed the test procedure"));
        assert.equal(detail.commands.length, 0);
        assert.deepEqual(errors, []);
        const result = { channel, version: browser.version(), execution: detail.booking.execution_id,
          state: detail.booking.state, actions, errors };
        fs.writeFileSync(path.join(output, channel + ".json"), JSON.stringify(result, null, 2) + "\n");
        console.log(channel, result.state, actions);
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    throw Error("Expected the resumed procedure to finish");
  } finally {
    await browser.close();
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
