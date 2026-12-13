// Browser companion for qualify_spell_portal.py. Run only against the isolated QA project.
const { chromium } = require("playwright");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const port = Number(process.env.SPELL_BROWSER_PORT || 19446);
const deployment = {
  19512: "spell-redesign-qa-continuity",
  19526: "spell-redesign-qa-compliance",
  19516: "spell-redesign-qa-recovery-ui",
  19446: "spell-redesign-qa",
  19461: "spell-redesign-check-mission",
  19463: "spell-redesign-qa-maneuvers",
}[port];
assert(deployment, "An isolated QA deployment is required");
assert(
  require("node:child_process")
    .execFileSync("docker", ["port", deployment + "-portal-1", String(port)], { encoding: "utf8" })
    .includes("127.0.0.1:" + port),
);
const base = "http://127.0.0.1:" + port;
const local = pathToFileURL(path.resolve(__dirname, "../src/openbexi_portal/web/index.html")).href;
const out = process.argv[2];
const routes = ["", "timeline", "development", "dss", "admin", "executor", "monitor", "test-timeline"];
const live = (route) => base + "/workspace/" + (route ? route + "/" : "");
const results = [];
const uuid = () => require("node:crypto").randomUUID();
async function startNative(context, name, extra = {}) {
  const s = await request(context, "state");
  const run = await request(context, "book", {
    key: uuid(),
    sat: "SAT-A",
    revision_id: s.revisions.find((v) => v.name === name && v.active).id,
    plan: {
      mode: "now",
      time: 0,
      priority: 10,
      duration: 30000,
      tolerance: 0,
      latest_end: null,
      type: "CMD",
      service: "Antenna-1",
      resource: "Receiver-A",
      exclusive: true,
      ...extra,
    },
  });
  assert(run.id, JSON.stringify(run.conflict));
  return run.id;
}
async function waitForRun(context, id, phase) {
  const until = Date.now() + 24000;
  let current;
  do {
    current = (await request(context, "state")).bookings.find((v) => v.id === id);
    if (current.phase === phase) return current;
    await new Promise((resolve) => setTimeout(resolve, 250));
  } while (Date.now() < until);
  throw Error(id + " expected " + phase + " observed " + current.state + " " + current.phase);
}
async function user(root, roles) {
  const login = "review" + uuid().slice(0, 8),
    password = uuid();
  await request(root, "admin", {
    id: login,
    kind: "user",
    version: 0,
    fields: { roles, satellites: ["SAT-A"], password },
  });
  const ctx = await browser.newContext();
  await request(ctx, "login", { login, password });
  return ctx;
}
function socketRequest(page, run, op) {
  return page.evaluate(
    (payload) =>
      new Promise((resolve, reject) => {
        const socket = new WebSocket("ws://" + location.host + "/api/monitor");
        const timer = setTimeout(() => {
          socket.close();
          reject(Error("Timeout"));
        }, 4000);
        socket.onopen = () => socket.send(JSON.stringify(payload));
        socket.onmessage = (e) => {
          clearTimeout(timer);
          resolve(JSON.parse(e.data));
          socket.close();
        };
        socket.onclose = (e) => {
          clearTimeout(timer);
          reject(Error("Closed " + e.code));
        };
      }),
    { id: run, tab: uuid(), op },
  );
}
const button = (p, text) => p.getByRole("button", { name: text, exact: true });
async function request(context, endpoint, body = {}) {
  const response = await context.request.post(base + "/api/" + endpoint, {
    headers: { Origin: base },
    data: body,
  });
  const result = await response.json();
  if (!response.ok()) throw Error(endpoint + " returned " + response.status() + " " + result.error);
  return result;
}
async function check(id, fn, remaining) {
  const entry = {
    id,
    browser: channel,
    version: browser.version(),
    at: new Date().toISOString(),
    remaining,
  };
  results.push(entry);
  const n = errors.length;
  try {
    entry.observed = await fn();
    assert.deepEqual(errors.slice(n), []);
    entry.result = remaining ? "BLOCKED" : "PASS";
  } catch (e) {
    entry.result = "FAIL";
    entry.error = e.stack.slice(0, 1000);
    process.exitCode = 1;
  }
  console.log(entry.id, channel, entry.result, entry.error || "");
  fs.writeFileSync(path.join(out, "browser.json"), JSON.stringify(results, null, 2));
}
let channel, browser, errors;
// Each browser uses the same account. Restore the full chart before a
// different scenario, while preserving named views for the permission checks.
async function fullTimeline(p) {
  await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
  if (await p.locator("#lane").isDisabled()) await p.locator("[data-act=attention]").click();
  const filters = p.locator("[data-act=filters]");
  if (!(await p.locator("#lane").isVisible())) await filters.click();
  await button(p, "Clear filters").click();
  if (await p.locator("#lane").isVisible()) await filters.click();
  await p.locator("[data-act=now]").click();
  assert.equal(await p.locator("#lane").inputValue(), "All");
}
async function run() {
  fs.mkdirSync(out, { recursive: true });
  for (channel of ["msedge", "chrome"]) {
    errors = [];
    browser = await chromium.launch({ channel, headless: true, chromiumSandbox: true });
    try {
      const context = await browser.newContext({
        offline: true,
        viewport: { width: 1400, height: 940 },
        timezoneId: "Asia/Kolkata",
      });
      context.setDefaultTimeout(5500);
      context.on("page", (p) => p.on("pageerror", (e) => errors.push(e.message)));
      const p = await context.newPage();
      await check("UI-01", async () => {
        const visited = [];
        for (const route of routes) {
          await p.goto(local + "?page=" + route + "&id=demo-1");
          for (const reload of [false, true]) {
            if (reload) await p.reload();
            await p.locator("#top .badge").waitFor();
            assert.match(await p.locator("body").innerText(), /OFFLINE DEMO/);
            assert.ok((await p.locator("main").innerText()).length > 40);
            assert.equal(
              await p
                .locator(
                  "#commit:enabled,[data-act=command]:enabled,[data-act=adminSave]:enabled,[data-act=test]:enabled,[data-act=clock]:enabled",
                )
                .count(),
              0,
            );
            visited.push(await p.title());
          }
        }
        assert.equal(new Set(visited).size, 8);
        return visited;
      });
      await check("UI-02", async () => {
        await p.goto(local + "?page=development");
        const text = "print('LOCAL ONLY')";
        await p.locator("#editor").fill(text);
        await button(p, "Save local draft").click();
        await p.reload();
        await button(p, "Review local drafts").click();
        await p.locator("[data-act=import]").first().click();
        assert.equal(await p.locator("#editor").inputValue(), text);
        await context.setOffline(false);
        await p.waitForTimeout(1650);
        assert.equal(await p.locator("#editor").inputValue(), text);
        const other = await browser.newContext();
        const admin = await browser.newContext();
        const name = "developer" + require("node:crypto").randomBytes(4).toString("hex");
        const password = require("node:crypto").randomBytes(18).toString("hex");
        try {
          await request(admin, "login", { login: "openbexi", password: "openbexi" });
          await request(admin, "admin", {
            id: name,
            kind: "user",
            version: 0,
            fields: { roles: ["developer"], satellites: ["SAT-A"], password },
            reason: "Draft isolation",
          });
          const editor = await other.newPage();
          await editor.goto(live("development"));
          await other.setOffline(true);
          await editor.locator("#name").fill(name);
          await editor.locator("#editor").fill(text);
          await button(editor, "Save local draft").click();
          const changed = await request(admin, "save", {
            name,
            sat: "SAT-A",
            folder: "BUS",
            source: "server_value = 1",
            summary: "Concurrent revision",
          });
          const before = await request(admin, "state");
          await request(other, "login", { login: name, password });
          await other.setOffline(false);
          await editor.locator("#top .badge", { hasText: "SIMULATION" }).waitFor({ timeout: 8000 });
          await button(editor, "Review local drafts").click();
          await editor.locator("[data-act=import]").first().click();
          await editor.locator("#revision", { hasText: "Revision conflict" }).waitFor({ timeout: 5000 });
          assert.equal(await editor.locator("#editor").inputValue(), text);
          assert.match(await editor.locator("#before").innerText(), /server_value/);
          const after = await request(admin, "state");
          assert.equal(before.revisions.length, after.revisions.length);
          assert.equal(before.bookings.length, after.bookings.length);
          return {
            local:
              "Reopened offline, reconnected as another account, compared conflicting source without upload.",
            serverRevision: changed.id,
          };
        } finally {
          await other.close();
          await admin.close();
        }
      });
      await check(
        "UI-05",
        async () => {
          const sizes = [];
          for (const route of routes) {
            await p.goto(local + "?page=" + route + "&id=demo-1");
            for (const width of [1440, 720, 390]) {
              await p.setViewportSize({ width, height: 900 });
              for (const theme of ["light", "dark"]) {
                if ((await p.locator("html").getAttribute("data-theme")) !== theme)
                  await p.locator("[data-act=theme]").click();
                const overflow = await p.evaluate(
                  () => document.documentElement.scrollWidth - innerWidth,
                );
                assert(overflow <= 1, route + " overflow " + overflow + "px at " + width);
                await p.keyboard.press("Tab");
                assert(await p.evaluate(() => document.activeElement !== document.body));
                sizes.push([route, width, theme]);
              }
            }
          }
          await p.goto(local + "?page=timeline");
          await p.locator("[data-act=list]").click();
          await p.locator(".bar").filter({ hasText: "FINISHED" }).first().focus();
          await p.keyboard.press("Enter");
          await p.locator("#left").waitFor();
          await p.keyboard.press("Escape");
          assert(await p.locator("#left").isHidden());
          return sizes;
        },
        "Combine this viewport smoke test with the native zoom and keyboard checks in qualify_portal_accessibility.cjs.",
      );
      await p.setViewportSize({ width: 1440, height: 960 });
      await context.setOffline(false);
      await p.goto(live(""));
      const name = "openbexi";
      await p.locator("#login").fill(name);
      await p.locator("#password").fill(name);
      await button(p, "Sign in").click();
      await button(p, "Sign out").waitFor();
      await check(
        "UI-03",
        async () => {
          assert(!p.url().includes(name));
          assert.match(await p.locator("main").innerText(), /admin/);
          await p.screenshot({ path: path.join(out, channel + "-home.png") });
          return "Certificate-free sign in with the local administrator";
        },
        "Local rotation and the isolated TLS credential policy have separate API test receipts.",
      );
      await check("UI-04", async () => {
        const name = "restricted" + require("node:crypto").randomBytes(4).toString("hex");
        const password = require("node:crypto").randomBytes(18).toString("hex");
        const account = {
          id: name,
          kind: "user",
          version: 0,
          fields: { roles: ["monitor"], satellites: ["SAT-A"], password },
          reason: "Two-tab revocation test",
        };
        const created = await request(context, "admin", account);
        const limited = await browser.newContext();
        try {
          await request(limited, "login", { login: name, password });
          const tabs = await Promise.all([limited.newPage(), limited.newPage()]);
          for (const [index, tab] of tabs.entries()) {
            await tab.goto(live(index ? "admin" : "timeline"));
            await tab.locator("#top .badge", { hasText: "SIMULATION" }).waitFor({ timeout: 8000 });
          }
          assert.equal(await tabs[0].locator(".sat").count(), 1);
          assert(await tabs[1].locator("[data-act=adminSave]").isDisabled());
          const changed = await request(context, "admin", {
            ...account,
            version: created.version,
            fields: { roles: ["dss"], satellites: ["SAT-A"] },
          });
          for (const tab of tabs)
            await tab.locator("#top .badge", { hasText: "OFFLINE DEMO" }).waitFor({ timeout: 8000 });
          await request(context, "admin", {
            id: name,
            kind: "user",
            version: changed.version,
            delete: true,
          });
          return "Two restricted tabs returned to demo after revocation. SAT-B and administrative actions unavailable.";
        } finally {
          await limited.close();
        }
      });
      await check("UI-07", async () => {
        for (const title of ["Timeline", "SPELL Development", "DSS", "Admin"]) {
          const [tab] = await Promise.all([
            context.waitForEvent("page"),
            p.locator("main a").filter({ hasText: title }).click(),
          ]);
          await tab.waitForLoadState();
          await tab.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
          assert.notEqual(tab.url(), p.url());
          await tab.reload();
          await tab.close();
        }
        await p.goto(live("timeline"));
        await fullTimeline(p);
        for (const folder of ["Payload", "Test", "BUS"]) {
          await p.locator("#choose").click();
          await p
            .locator("#left details")
            .filter({ hasText: folder })
            .locator(".procedure")
            .first()
            .click();
        }
        await p.locator("#timing").selectOption("delay");
        await p.locator("#delay").fill("20");
        await button(p, "Preview").click();
        await p.locator("#commit:enabled").waitFor();
        await p.screenshot({ path: path.join(out, channel + "-preview.png") });
        const [response] = await Promise.all([
          p.waitForResponse((r) => r.url() === base + "/api/book" && r.ok()),
          p.locator("#commit").click(),
        ]);
        const booking = await response.json();
        assert(booking.id, "The previewed reservation was not committed");
        const bar = p.locator('.bar[data-id="' + booking.id + '"]').filter({ hasText: "Booked" });
        await bar.waitFor();
        await bar.click();
        const tabs = [];
        for (const name of ["Monitor (read only)", "Control"]) {
          const [tab] = await Promise.all([
            context.waitForEvent("page"),
            p.getByRole("link", { name, exact: true }).click(),
          ]);
          await tab.locator("#countdown").waitFor();
          tabs.push(tab.url());
          await tab.reload();
          await tab.locator("#countdown").waitFor();
          await tab.close();
        }
        const id = tabs[0].split("/").at(-2);
        assert.equal(id, booking.id);
        const state = await p.evaluate(
          async () =>
            await (
              await fetch("/api/state", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: "{}",
              })
            ).json(),
        );
        const r = state.bookings.find((b) => b.id === id);
        assert.equal(r.monitors, 0);
        assert.equal(r.execution_id, null);
        await button(p, "Cancel").click();
        await button(p, "Edit booking").click();
        await button(p, "Cancel booking").click();
        await p.locator("dialog [data-act=withdraw]").click();
        await p
          .locator('.bar[data-id="' + id + '"]')
          .filter({ hasText: "Cancelled" })
          .waitFor();
        return {
          tabs,
          booking: id,
          monitors: r.monitors,
          controller: r.controller,
          execution: r.execution_id,
        };
      });
      await check("UI-06", async () => {
        await p.goto(live("timeline"));
        await fullTimeline(p);
        if (!(await p.locator("#lane").isVisible())) await p.locator('[data-act="filters"]').click();
        const shift = "Shift-" + uuid().slice(0, 6);
        await p.locator("#viewName").fill(shift);
        await p.locator("#lane").selectOption("SAT-B");
        await button(p, "Save view").click();
        await p.waitForFunction((n) => document.querySelector("#pick").value === n, shift);
        await p.locator("#lane").selectOption("All");
        await button(p, "Open").click();
        assert.equal(await p.locator("#lane").inputValue(), "SAT-B");
        // Saved filters survive navigation and sign-in in both browsers.
        // The next case books on SAT-A and expects an unfiltered timeline.
        await button(p, "Clear filters").click();
        assert.equal(await p.locator("#lane").inputValue(), "All");
        await p.locator('[data-act="filters"]').click();
        await context.setOffline(true);
        // Allow the 5.5s live-feed reconciliation plus the 1.5s poll tick.
        await p.getByText(/Local clock · unsynchronized/).waitFor({timeout: 12000});
        await context.setOffline(false);
        await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
        const limited = await browser.newContext({ timezoneId: "America/Los_Angeles" });
        const id = "clock" + require("node:crypto").randomBytes(4).toString("hex");
        const password = require("node:crypto").randomBytes(20).toString("hex");
        const user = await request(context, "admin", {
          kind: "user",
          id,
          version: 0,
          fields: { roles: ["monitor"], satellites: ["SAT-A", "SAT-B"], password },
        });
        try {
          await request(limited, "login", { login: id, password });
          const tab = await limited.newPage();
          await tab.clock.setFixedTime(new Date("2031-06-20T01:00:00Z"));
          await tab.goto(live("timeline"));
          await tab.locator("#top .badge", { hasText: "SIMULATION" }).waitFor({ timeout: 8000 });
          const clock = await request(limited, "state");
          const shown = await tab.locator("#utc b").innerText();
          const rendered = Date.parse(
            new Date(clock.clock).toISOString().slice(0, 11) + shown.slice(0, 8) + "Z",
          );
          assert(Math.abs(rendered - clock.clock) < 3000);
          if (!(await tab.locator("#lane").isVisible())) await tab.locator('[data-act="filters"]').click();
          await tab.locator("#lane").selectOption("SAT-B");
          await tab.locator("#viewName").fill("Restricted");
          await button(tab, "Save view").click();
          await tab.waitForFunction(() => document.querySelector("#pick").value === "Restricted");
          const rev = await request(context, "admin", {
            kind: "user",
            id,
            version: user.version,
            fields: { roles: ["monitor"], satellites: ["SAT-A"] },
          });
          await tab.locator("#top .badge", { hasText: "OFFLINE DEMO" }).waitFor({ timeout: 8000 });
          await request(limited, "login", { login: id, password });
          await tab.locator("#top .badge", { hasText: "SIMULATION" }).waitFor({ timeout: 8000 });
          if (!(await tab.locator("#lane").isVisible())) await tab.locator('[data-act="filters"]').click();
          await button(tab, "Open").click();
          assert.equal(await tab.locator("#lane option[value=SAT-B]").count(), 0);
          assert.equal(await tab.locator(".sat").count(), 1);
          await request(context, "admin", { kind: "user", id, version: rev.version, delete: true });
          return {
            clock: shown,
            server: clock.clock,
            scope: "SAT-B removed after restoring view",
            zones: ["Asia/Kolkata", "America/Los_Angeles"],
          };
        } finally {
          await limited.close();
        }
      });
      await context.setOffline(false);
      const followed = [];
      await check("RUN-06", async () => {
        await p.goto(live("timeline"));
        await fullTimeline(p);
        const s = await request(context, "state");
        for (const name of ["status_check", "commissioning"]) {
          const r = await request(context, "book", {
            key: require("node:crypto").randomUUID(),
            sat: "SAT-A",
            revision_id: s.revisions.find((v) => v.name === name && v.active).id,
            plan: {
              mode: "now",
              time: 0,
              priority: 10,
              duration: 30000,
              tolerance: 0,
              latest_end: null,
              type: "CMD",
              service: "Antenna-1",
              resource: name === "status_check" ? "Receiver-A" : "Receiver-B",
              exclusive: true,
            },
          });
          assert(r.id);
          followed.push(r.id);
        }
        await p
          .locator(".bar")
          .filter({ hasText: "Answer required" })
          .first()
          .waitFor({ timeout: 18000 });
        await p.locator("[data-act=ahead]").click();
        await button(p, "+ Zoom").click();
        await p.locator("[data-act=attention]").click();
        await p.locator(".bar").filter({ hasText: "Resume required" }).first().waitFor();
        await button(p, "Notices").click();
        const mark = button(p, "Mark read").first();
        const noticeId = Number(await mark.getAttribute("data-id"));
        await Promise.all([
          p.waitForResponse((r) => r.url() === base + "/api/read_notice" && r.ok()),
          mark.click(),
        ]);
        const another = await browser.newContext();
        await request(another, "login", { login: name, password: name });
        const notices = (await request(another, "state")).notices;
        assert.equal(notices.find((n) => n.id === noticeId).read, true);
        assert.equal(new Set(notices.map((n) => n.id)).size, notices.length);
        await another.close();
        await button(p, "Cancel").click();
        await p.reload();
        await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
        assert.equal(await p.locator(".bar").filter({ hasText: "Resume required" }).count(), 1);
        await p.screenshot({ path: path.join(out, channel + "-warnings.png") });
        for (const [i, id] of followed.entries()) {
          await p.locator('.bar[data-id="' + id + '"]').click();
          const [ctrl] = await Promise.all([
            context.waitForEvent("page"),
            p.getByRole("link", { name: "Control", exact: true }).click(),
          ]);
          await button(ctrl, i ? "Answer prompt" : "Resume").click({ timeout: 10000 });
          await ctrl.locator("#status", { hasText: "FINISHED" }).waitFor({ timeout: 18000 });
          await ctrl.close();
          await button(p, "Cancel").click();
        }
        return {
          verified:
            "Two warnings survived pan, zoom, mark read and reload. Separate CTRL tabs resumed and answered.",
          ids: followed,
          readOnSecondLogin: noticeId,
        };
      });
      const historyRuns = [];
      await check("CTRL-03", async () => {
        const id = await startNative(context, "status_check");
        const paused = await waitForRun(context, id, "PAUSED");
        const a = await user(context, ["monitor"]),
          b = await user(context, ["monitor"]);
        const tab = uuid();
        const owner = await request(context, "operate", { id, op: "bind", tab });
        try {
          const socket = await a.newPage(),
            second = await b.newPage();
          await socket.goto(live(""));
          await second.goto(live(""));
          const first = await socketRequest(socket, id, "monitor");
          assert.equal(first.booking.monitors, 1);
          assert(first.events.some((e) => e.kind === "PAUSED"));
          assert.equal((await request(a, "operate", { id, op: "monitor", tab: uuid() })).monitors, 1);
          const third = await user(context, ["monitor"]);
          try {
            assert.equal(
              (await request(third, "operate", { id, op: "monitor", tab: uuid() })).monitors,
              2,
            );
            const excess = await socketRequest(second, id, "monitor");
            assert.match(excess.error, /Monitoring full \(2 of 2\)/);
            assert(!excess.events && !excess.booking);
            assert.equal((await socketRequest(socket, id, "run")).status, 403);
            assert.equal((await socketRequest(socket, id, "leave")).booking.monitors, 1);
            assert.equal((await socketRequest(second, id, "monitor")).booking.monitors, 2);
            return { id, execution: paused.execution_id, excess: excess.error, distinct: 2 };
          } finally {
            await third.close();
          }
        } finally {
          await a.close();
          await b.close();
          await request(context, "operate", {
            id,
            op: "abort",
            tab,
            epoch: owner.epoch,
            serial: owner.serial,
          });
          await waitForRun(context, id, "ABORTED");
          historyRuns.push(id);
        }
      });
      await check("DSS-02", async () => {
        const id = await startNative(context, "payload_enable");
        await waitForRun(context, id, "FINISHED");
        const sample = await request(context, "dss", { sat: "SAT-A" });
        const command = sample.commands.find((c) => c.booking === id);
        assert(command);
        const pathDSS = base + "/api/dss";
        let stage = "duplicate",
          count = 0;
        await p.route(pathDSS, async (route) => {
          const json = structuredClone(sample);
          if (route.request().postDataJSON().sat === "SAT-B") {
            await route.continue();
            return;
          }
          if (stage === "duplicate") json.commands.push(command);
          if (stage === "delay") {
            json.state.revision--;
            json.state.telemetry[0].item_id = "OBSOLETE";
          }
          if (stage === "switch") {
            await new Promise((resolve) => setTimeout(resolve, 2400));
          }
          count++;
          await route.fulfill({ json });
        });
        try {
          await p.goto(live("dss"));
          await p.locator("#clockState").filter({ hasText: "dss-a" }).waitFor();
          assert.equal(await p.locator('#log [data-id="' + command.id + '"]').count(), 1);
          stage = "delay";
          await p.locator("#clockState").filter({ hasText: "Discarded older revision" }).waitFor();
          assert.doesNotMatch(await p.locator("#tm").innerText(), /OBSOLETE/);
          stage = "switch";
          await p.waitForRequest((r) => r.url() === pathDSS);
          await p.locator("#spacecraft").selectOption("SAT-B");
          await p.locator("#clockState").filter({ hasText: "dss-b" }).waitFor({ timeout: 9000 });
          await p.waitForTimeout(2550);
          assert.doesNotMatch(await p.locator("#log").innerText(), /SAT-A/);
          assert.doesNotMatch(await p.locator("#clockState").innerText(), /dss-a/);
          assert.equal(await button(p, "Refresh").count(), 0);
          return {
            id,
            operation: command.id,
            frames: count,
            revision: sample.state.revision,
            destination: "SAT-B",
          };
        } finally {
          await p.unroute(pathDSS);
        }
      });
      await check("CTRL-08", async () => {
        const id = await startNative(context, "commissioning");
        await waitForRun(context, id, "PROMPT");
        const tab = uuid(),
          tab2 = uuid(),
          other = await user(context, ["controller"]);
        try {
          await request(context, "operate", { id, op: "bind", tab });
          await request(other, "operate", { id, op: "claim", tab: tab2 });
          const a = await request(context, "operate", { id, op: "bind", tab });
          await request(context, "operate", {
            id,
            op: "accept",
            tab,
            claim: a.claim.id,
            epoch: a.epoch,
          });
          const b = await request(other, "operate", { id, op: "bind", tab: tab2 });
          await request(other, "operate", {
            id,
            op: "answer",
            tab: tab2,
            epoch: b.epoch,
            serial: b.serial,
            answer: "1",
          });
          await waitForRun(context, id, "ERROR");
          historyRuns.push(id);
        } finally {
          await other.close();
        }
        assert.equal(historyRuns.length, 2);
        await p.goto(live("timeline"));
        await fullTimeline(p);
        // RUN-06 deliberately zooms in and persists the range for this user.
        // Include both the future cancellation and the completed executions.
        await p.locator("[data-act=fit]").click();
        await p.locator(".bar").filter({ hasText: "Cancelled" }).first().click();
        await p.getByText("Booking history", { exact: true }).waitFor();
        await button(p, "Play").click();
        await button(p, "Pause").click();
        await p.locator("#seek").fill("0");
        await button(p, "Step").click();
        await p.keyboard.press("Escape");
        assert(await p.locator("#left").isHidden());
        const before = await request(context, "state");
        const log = await request(context, "dss", { sat: "SAT-A" });
        for (const runId of [...followed, ...historyRuns]) {
          await p.locator('.bar[data-id="' + runId + '"]').click();
          await p.getByText("ASRUN · Replay", { exact: true }).waitFor();
          if (runId === id) assert.match(await p.locator("#replay").innerText(), /Control transferred/);
          await p.locator("#seek").fill("0");
          await button(p, "Step").click();
          await p.locator('.bar[data-id="' + runId + '"]').click();
          assert(await p.locator("#left").isHidden());
        }
        await p.route(
          base + "/api/detail",
          async (route) => {
            const response = await route.fetch();
            const json = await response.json();
            json.events.splice(1, 1);
            await route.fulfill({ json });
          },
          { times: 1 },
        );
        await p.locator('.bar[data-id="' + id + '"]').click();
        await p.getByText(/Recording gap/).waitFor();
        await p.keyboard.press("Escape");
        const after = await request(context, "state");
        assert.deepEqual(
          after.bookings.map((v) => v.execution_id),
          before.bookings.map((v) => v.execution_id),
        );
        assert.equal(
          (await request(context, "dss", { sat: "SAT-A" })).commands.length,
          log.commands.length,
        );
        const value = (d) =>
          d.state.telemetry.find((t) => t.item_id === "TM.CORE.COMMAND_COUNT").engineering.value;
        assert.equal(value(log), value(await request(context, "dss", { sat: "SAT-A" })));
        return {
          completed: followed,
          aborted: historyRuns[0],
          failed: id,
          recordingGap: true,
          commandCount: value(log),
        };
      });
      await context.close();
    } finally {
      await browser.close();
    }
  }
}
// Separate campaign so the absent-browser trials can close every page and use
// an independent HTTP observer without another journey holding a tab or seat.
async function presence() {
  fs.mkdirSync(out, { recursive: true });
  for (channel of ["msedge", "chrome"]) {
    errors = [];
    browser = await chromium.launch({ channel, headless: true, chromiumSandbox: true });
    try {
      const ctx = await browser.newContext();
      await request(ctx, "login", { login: "openbexi", password: "openbexi" });
      await check("RUN-01", async () => {
        const jobs = [];
        const file = path.join(out, channel + "-timing.json");
        for (const who of ["absent", "monitor", "executor"])
          for (const manual of [false, true]) {
            const drafts = [];
            for (const mode of ["delay", "at", "now"]) {
              const rev = await request(ctx, "save", {
                name: "presence" + uuid().slice(0, 8),
                folder: "Test",
                sat: "SAT-A",
                source: "import time\ntime.sleep(4)\n",
                summary: "Qualification timing",
                ...(manual ? { mode: "manual" } : {}),
              });
              drafts.push([mode, rev]);
            }
            const until = Date.now() + 35000;
            while ((await request(ctx, "state")).slots.filter((s) => !s.busy).length < 3) {
              if (Date.now() > until) throw Error("Worker replenishment timeout");
              await new Promise((resolve) => setTimeout(resolve, 250));
            }
            const tabs = await Promise.all(drafts.map(() => ctx.newPage()));
            const wave = [];
            const clock = (await request(ctx, "state")).clock;
            for (const [i, [mode, rev]] of drafts.entries()) {
              const page = tabs[i];
              const r = await request(ctx, "book", {
                key: uuid(),
                sat: "SAT-A",
                test: true,
                revision_id: rev.id,
                plan: {
                  mode,
                  time: mode === "now" ? 0 : mode === "delay" ? 4100 : clock + 4200,
                  priority: 20,
                  duration: 18000,
                  tolerance: 0,
                  latest_end: null,
                  type: "CMD",
                  service: "Antenna-1",
                  resource: "Receiver-A",
                  exclusive: false,
                },
              });
              assert(r.id && !r.execution_id);
              const observation = { who, mode, manual, id: r.id, revision: rev.id, start: r.start };
              jobs.push(observation);
              wave.push([page, observation]);
              if (who === "absent") {
                await page.close();
                if (mode === "now") {
                  assert.equal(ctx.pages().length, 0);
                  const check = await request(ctx, "state");
                  observation.afterClose = check.clock;
                  observation.closedBeforeDispatch = !check.bookings.find((v) => v.id === r.id)
                    .execution_id;
                }
              } else {
                await page.goto(base + "/workspace/" + who + "/" + r.id + "/");
                if (mode !== "now") {
                  await page.locator("#countdown").waitFor({ timeout: 3000 });
                  const waiting = (await request(ctx, "state")).bookings.find((v) => v.id === r.id);
                  assert(!waiting.execution_id && !waiting.controller && !waiting.monitors);
                  observation.waiting = true;
                }
              }
            }
            await Promise.all(
              wave.map(async ([page, job]) => {
                const id = job.id;
                if (who !== "absent")
                  await page
                    .locator("#join", {
                      hasText: who === "monitor" ? "Monitoring" : "Control connected",
                    })
                    .waitFor({ timeout: 16500 });
                const r = await waitForRun(ctx, id, manual ? "PAUSED" : "RUNNING");
                assert.equal(r.execution_mode, manual ? "manual" : "automatic");
                assert.equal(r.controller, who === "executor" ? "openbexi" : null);
                assert.equal(r.monitors, who === "monitor" ? 1 : 0);
                Object.assign(job, {
                  execution: r.execution_id,
                  dispatch: r.dispatched,
                  controller: r.controller,
                  monitors: r.monitors,
                  phase: r.phase,
                });
                assert(r.dispatched >= r.start && r.dispatched - r.start <= 1000);
                if (manual) {
                  assert(!r.actual_start && r.alert === "Resume required");
                  if (who === "executor") await button(page, "Resume").click({ timeout: 9000 });
                  else {
                    if (who === "monitor") await page.close();
                    const tab = uuid();
                    const b = await request(ctx, "operate", { id, op: "bind", tab });
                    await request(ctx, "operate", {
                      id,
                      tab,
                      op: "run",
                      epoch: b.epoch,
                      serial: b.serial,
                    });
                  }
                }
                const finished = await waitForRun(ctx, id, "FINISHED");
                assert.equal(finished.execution_id, r.execution_id);
                const detail = await request(ctx, "detail", { id });
                assert.equal(detail.events.filter((e) => e.kind === "Dispatched").length, 1);
                assert.match(detail.report, /FINISHED/);
                job.firstObserved = finished.actual_start;
                job.end = finished.actual_end;
                fs.writeFileSync(path.join(out, id + ".json"), JSON.stringify(detail));
                if (!page.isClosed()) await page.close();
              }),
            );
            fs.writeFileSync(file, JSON.stringify(jobs, null, 2));
            console.log(channel, who, manual ? "manual" : "default", jobs.length);
          }
        assert.equal(jobs.length, 18);
        assert(
          jobs.every((j) => j.closedBeforeDispatch !== false),
          "Immediate tab closed after dispatch, see timing receipts",
        );
        return jobs;
      });
      await ctx.close();
    } finally {
      await browser.close();
    }
  }
}
(process.argv[3] === "--presence" ? presence() : run()).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
