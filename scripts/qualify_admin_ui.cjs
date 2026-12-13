// Isolated three-slot simulator, with AI replies intercepted inside Playwright.
// No real API key or external model request is used by this test.
"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { randomUUID } = require("node:crypto");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs"),
  path = require("node:path");
const root = "http://127.0.0.1:19472";
assert(
  execFileSync("docker", ["port", "spell-redesign-qa-admin-portal-1", "19472"], {
    encoding: "utf8",
  }).includes("127.0.0.1:19472"),
);
const out = process.argv[2] || ".qualification/admin-ui/browser";
fs.mkdirSync(out, { recursive: true });
async function verify(channel) {
  const b = await chromium.launch({ channel });
  const c = await b.newContext({ viewport: { width: 1460, height: 935 } });
  const p = await c.newPage();
  c.setDefaultTimeout(5800);
  const errs = [];
  c.on("page", (page) => page.on("pageerror", (e) => errs.push(e.message)));
  p.on("pageerror", (e) => errs.push(e.message));
  const call = async (action, data = {}) => {
    const r = await c.request.post(root + "/api/" + action, { headers: { Origin: root }, data });
    const value = await r.json();
    assert.ok(r.ok(), value.error);
    return value;
  };
  const state = () => call("state");
  const action = (name) => p.locator(`[data-act="${name}"]`);
  const section = (name) => p.locator("#sec-" + name);
  const choose = async (name) => {
    if ((await section(name).getAttribute("aria-expanded")) !== "true") await section(name).click();
    assert.equal(await p.locator(".section-button[aria-expanded=true]").count(), 1);
    assert.ok(await p.locator("#body-" + name).isVisible());
  };
  const shot = (name) => p.screenshot({ path: path.join(out, channel + "-" + name + ".png") });
  let payload, stub, start;
  const password = randomUUID();
  const id = "ui-" + randomUUID().slice(0, 8);
  const custom = "shift-" + randomUUID().slice(0, 8);
  const waitForSave = async (button = p.locator('#record [data-act="adminSave"]')) => {
    const [res] = await Promise.all([
      p.waitForResponse((r) => r.url() === root + "/api/admin"),
      button.click(),
    ]);
    assert.ok(res.ok(), (await res.json()).error);
    const { id, version } = await res.json();
    await p.waitForFunction((v) => record?.version === v.version && record?.id === v.id, {
      id,
      version,
    });
  };
  const capture = async (text, changes) => {
    stub = { summary: "Proposed <b>safe</b> change", changes, tokens: 45 };
    await p.locator("#aiToken").fill("fake");
    await p.locator("#aiRequest").fill(text);
    await action("askAssistant").click();
    await p.locator("#aiReview").waitFor();
    assert.equal(await p.locator("#aiToken").inputValue(), "");
    assert.match(await p.locator("#aiMessage").innerText(), /45 tokens/);
    assert.equal(await p.locator("#aiReview p b").count(), 0);
    assert.ok((await p.locator("#aiReview p").textContent()).includes("<b>safe</b>"));
  };
  try {
    await call("login", { login: "openbexi", password: "openbexi" });
    const initial = await state();
    assert.equal(initial.timeline.style, "classic", "use a fresh QA project");
    await p.route("**/api/admin_suggest", async (route) => {
      payload = route.request().postDataJSON();
      if (start) {
        start();
        await new Promise((ok) => setTimeout(ok, 400));
      }
      await route.fulfill({ json: stub });
    });
    await p.goto(root + "/workspace/admin/");
    await p.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
    assert.equal(await p.locator("#kind").count(), 0);
    assert.equal(await section("user").getAttribute("aria-expanded"), "true");
    assert.equal(await p.locator(".record-items:visible").count(), 1);
    const parts = await p.locator(".admin-shell > *").evaluateAll((nodes) =>
      nodes.map((node) => node.id || node.dataset.panel || node.className),
    );
    assert.deepEqual(parts, ["recordBrowser", "records", "pane admin-editor", "ai", "aiPanel"]);
    const editor = await p.locator(".admin-editor").boundingBox();
    const assistant = await p.locator("#aiPanel").boundingBox();
    assert.ok(assistant.x >= editor.x + editor.width && Math.abs(assistant.y - editor.y) < 1);
    assert.equal(await p.locator("#aiModel").inputValue(), "gpt-6.2-sol");
    assert.match(await p.locator("#aiModelHint").innerText(), /everyday/);
    const options = (id) => p.locator("#" + id + " option").evaluateAll((opts) => opts.map((o) => o.value));
    assert.deepEqual(await options("aiModel"), initial.assistant.models);
    for (const model of initial.assistant.models) {
      await p.locator("#aiModel").selectOption(model);
      assert.deepEqual(await options("aiEffort"), initial.assistant.effortsByModel[model]);
    }
    await p.locator("#aiModel").selectOption("gpt-6.1-terra");
    await p.locator("#aiEffort").selectOption("none");
    await p.locator("#aiModel").selectOption("gpt-6.3-astra");
    assert.equal(await p.locator("#aiEffort").inputValue(), "medium");
    assert.match(await p.locator("#aiModelHint").innerText(), /complex/);
    await p.locator("#aiEffort").selectOption("max");
    await p.locator("#aiModel").selectOption("gpt-6.2-sol");
    assert.equal(await p.locator("#aiEffort").inputValue(), "max");
    await p.locator("#aiModel").selectOption("gpt-5.4-mini");
    assert.equal(await p.locator("#aiEffort").inputValue(), "medium");
    await p.locator("#aiModel").selectOption("gpt-6.2-sol");
    await shot("users");
    await section("user").press("Space");
    assert.equal(await p.locator(".record-items:visible").count(), 0);
    await choose("user");
    await p.locator(".create-record").click();
    await p.locator("#key").fill(id);
    await p.locator("#credential").fill(password);
    await p.locator("#aiModel").selectOption("gpt-6.3-astra");
    await p.locator("#aiEffort").selectOption("max");
    await p.locator("#aiBudget").fill("3072");
    await capture("Add monitor access for SAT-A", {
      label: "Observer",
      roles: ["monitor"],
      satellites: ["SAT-A"],
    });
    assert.equal(payload.kind, "user");
    assert.equal(payload.current.id, id);
    assert.equal(payload.model, "gpt-6.3-astra");
    assert.equal(payload.effort, "max");
    assert.equal(payload.budget, 3072);
    assert.equal(payload.apiToken, "fake");
    assert.ok(!JSON.stringify(payload).includes(password));
    assert.ok(!JSON.stringify(payload).includes("credential"));
    assert.ok(!(await p.locator("#role_monitor").isChecked()));
    await action("applyDraft").click();
    assert.ok(await p.locator("#role_monitor").isChecked());
    assert.equal(await p.locator("#scope").inputValue(), "SAT-A");
    assert.equal(await p.locator("#credential").inputValue(), password);
    assert.ok(!(await state()).registry.user.some((x) => x.id === id));
    await waitForSave();
    await p.locator('#records [data-id="' + id + '"]').waitFor();
    assert.deepEqual((await state()).registry.user.find((x) => x.id === id).roles, ["monitor"]);
    assert.ok(
      await p.evaluate(
        () =>
          ![...Object.values(localStorage), ...Object.values(sessionStorage)].join("").includes("fake"),
      ),
    );
    const guest = await b.newContext();
    const signed = await guest.request.post(root + "/api/login", {
      headers: { Origin: root },
      data: { login: id, password },
    });
    assert.ok(signed.ok());
    const blocked = await guest.newPage();
    await blocked.goto(root + "/workspace/admin/");
    await blocked.locator("#top .badge", { hasText: "SIMULATION" }).waitFor();
    assert.ok(await blocked.locator("#aiToken").isDisabled());
    assert.ok(await blocked.locator("[data-act=adminSave]").isDisabled());
    const denied = await guest.request.post(root + "/api/admin_suggest", {
      headers: { Origin: root },
      data: { kind: "user" },
    });
    assert.equal(denied.status(), 403);
    const deniedRole = await guest.request.post(root + "/api/admin", {
      headers: { Origin: root },
      data: { kind: "role", id: custom, version: 0, fields: { grants: ["admin"] } },
    });
    assert.equal(deniedRole.status(), 403);
    await guest.close();
    const roleTab = p.locator('.user-views [data-id="role"]');
    const accountsTab = p.locator('.user-views [data-id="user"]');
    await p.locator("#display").fill("Pending edit");
    await p.locator("#credential").fill(password);
    await p.getByRole("button", { name: "Manage roles" }).click();
    assert.equal(await roleTab.getAttribute("aria-pressed"), "true");
    assert.equal(await p.locator(".section-button[aria-expanded=true]").count(), 1);
    await p.locator(".create-record").click();
    await p.locator("#key").fill(custom);
    await capture("Give flight watch Monitor and DSS", {
      label: "Flight watch",
      grants: ["monitor", "dss"],
    });
    assert.equal(payload.kind, "role");
    assert.ok(!JSON.stringify(payload).includes(password));
    await action("applyDraft").click();
    assert.ok(await p.locator("#grant_monitor").isChecked());
    assert.ok(!(await state()).registry.role.some((x) => x.id === custom));
    await waitForSave();
    assert.ok(await p.locator("#key").evaluate((el) => el.readOnly));
    await accountsTab.click();
    assert.equal(await p.locator("#key").inputValue(), id);
    assert.equal(await p.locator("#credential").inputValue(), password);
    assert.equal(await p.locator("#display").inputValue(), "Pending edit");
    assert.ok(!(await p.locator("#role_" + custom).isChecked()));
    await capture("Assign only " + custom, { roles: [custom] });
    await action("applyDraft").click();
    assert.ok(await p.locator("#role_" + custom).isChecked());
    assert.ok(!(await p.locator("#role_monitor").isChecked()));
    await waitForSave();
    const member = await b.newContext();
    const memberCall = (name, data = {}) =>
      member.request.post(root + "/api/" + name, { headers: { Origin: root }, data });
    assert.ok((await memberCall("login", { login: id, password })).ok());
    let session = await (await memberCall("state")).json();
    assert.deepEqual(session.user.roles, [custom]);
    assert.deepEqual(session.user.permissions, ["dss", "monitor"]);
    assert.ok(!session.registry);
    await roleTab.click();
    await p.locator("#lookup").fill("Flight watch");
    await p.locator('#records [data-id="' + custom + '"]').click();
    assert.ok(await p.locator('#record [data-act="delete"]').isDisabled());
    assert.equal(await action("viewMember").textContent(), id);
    await shot("roles");
    for (const width of [1024, 390, 320]) {
      await p.setViewportSize({ width, height: 850 });
      assert.ok(
        await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
        "role overflow " + width,
      );
    }
    await p.setViewportSize({ width: 1460, height: 935 });
    await p.locator("#display").fill("Flight development");
    await p.locator("#grant_dss").uncheck();
    await p.locator("#grant_developer").check();
    await p.locator('#record [data-act="adminSave"]').click();
    assert.ok((await p.locator("#modal").textContent()).includes(id));
    await p.locator('#modal [data-act="dismiss"]').click();
    assert.ok((await memberCall("state")).ok());
    await p.locator('#record [data-act="adminSave"]').click();
    await waitForSave(p.locator('#modal [data-id="confirmRole"]'));
    assert.equal((await memberCall("state")).status(), 401);
    assert.ok((await memberCall("login", { login: id, password })).ok());
    session = await (await memberCall("state")).json();
    assert.deepEqual(session.user.permissions, ["developer", "monitor"]);
    const home = await member.newPage();
    await home.goto(root + "/workspace/");
    await home.locator('a[href="/workspace/development/"]').waitFor({ timeout: 4500 });
    assert.equal(await home.locator('a[href="/workspace/admin/"]').count(), 0);
    await member.close();
    await action("viewMember").click();
    assert.equal(await p.locator("#key").inputValue(), id);
    await p.locator("#role_" + custom).uncheck();
    await p.locator("#role_monitor").check();
    await waitForSave();
    await roleTab.click();
    await p.locator('#records [data-id="' + custom + '"]').click();
    await p.locator('#record [data-act="delete"]').click();
    const [deleted] = await Promise.all([
      p.waitForResponse((r) => r.url() === root + "/api/admin"),
      p.locator('#modal [data-id="delete"]').click(),
    ]);
    assert.ok(deleted.ok());
    await p.locator('#records [data-id="' + custom + '"]').waitFor({ state: "detached" });
    const final = await state();
    assert.ok(!final.registry.role.some((x) => x.id === custom));
    assert.equal(final.audit.filter((x) => x.kind === "role" && x.target === custom).length, 3);
    await accountsTab.click();
    assert.equal(await p.locator("#role_" + custom).count(), 0);
    await choose("satellite");
    await capture("Add an antenna", { service: ["Antenna-1", "Antenna-2", "Antenna-3"] });
    assert.equal(payload.kind, "satellite");
    assert.ok(!Object.hasOwn(payload.current, "shared"));
    await action("discardDraft").click();
    assert.ok(!(await p.locator("#services").inputValue()).includes("Antenna-3"));
    await p.locator("#lookup").fill("SAT-B");
    assert.equal(await p.locator(".record-link").count(), 1);
    await p.locator(".record-link").click();
    assert.equal(await p.locator("#key").inputValue(), "SAT-B");
    await choose("simulator");
    await capture("Rename", { label: "Wrong target" });
    await p.locator("#display").fill("My manual edit");
    assert.ok(await p.locator("#aiReview").isHidden());
    await choose("settings");
    await capture("Set the limit to five", { monitors: 5 });
    await action("applyDraft").click();
    assert.equal(await p.locator("#monitors").inputValue(), "5");
    assert.equal((await state()).limits.monitors, initial.limits.monitors);
    const began = new Promise((ok) => (start = ok));
    await p.locator("#aiToken").fill("fake");
    await action("askAssistant").click();
    await began;
    await choose("timeline");
    await p.waitForTimeout(550);
    start = null;
    assert.ok(await p.locator("#aiReview").isHidden());
    await shot("styles");
    const timeline = await c.newPage(),
      test = await c.newPage();
    await timeline.goto(root + "/workspace/timeline/");
    await test.goto(root + "/workspace/test-timeline/" + initial.revisions[0].id + "/");
    for (const tab of [timeline, test]) {
      await tab.locator("#viewStatus:visible, #smallFeed:visible", { hasText: "Live" }).waitFor();
      await tab.locator("#lockView").check();
    }
    const windowUTC = () =>
      timeline
        .locator("[data-edge]")
        .evaluateAll((els) => els.map((el) => el.getAttribute("aria-valuenow")));
    const before = await windowUTC();
    const swatches = new Set();
    await capture("Suggest a dark palette", { style: "midnight" });
    assert.equal(payload.kind, "timeline");
    assert.equal(payload.current.style, "classic");
    await action("applyDraft").click();
    assert.ok(await p.locator('input[value="midnight"]').isChecked());
    assert.equal((await state()).timeline.style, "classic");
    for (const name of ["midnight", "paper", "contrast", "classic"]) {
      await p.locator('[name="timelineStyle"][value="' + name + '"]').check();
      await waitForSave();
      for (const tab of [timeline, test])
        await tab.locator('.board[data-timeline-style="' + name + '"]').waitFor({ timeout: 3000 });
      const actual = await state();
      assert.equal(actual.timeline.style, name);
      assert.deepEqual(actual.limits, initial.limits);
      assert.deepEqual(await windowUTC(), before);
      swatches.add(
        await timeline
          .locator(".lane")
          .first()
          .evaluate((el) => getComputedStyle(el).backgroundColor),
      );
      if (name === "midnight") {
        await timeline.reload();
        await timeline.locator('.board[data-timeline-style="midnight"]').waitFor();
        await timeline.locator("#lockView").check();
        // The initial range is relative to launch. Use the new baseline after reload.
        before.splice(0, before.length, ...(await windowUTC()));
      }
    }
    assert.equal(swatches.size, 4);
    await timeline.close();
    await test.close();
    await choose("audit");
    assert.ok(await action("askAssistant").isDisabled());
    await p.locator("#lookup").fill("timeline");
    assert.ok((await p.locator("#record details").count()) >= 4);
    await p.locator("#lookup").fill("");
    await action("theme").click();
    for (const width of [1180, 1024, 800, 390, 320]) {
      await p.setViewportSize({ width, height: 850 });
      for (const kind of ["audit", "user", "satellite", "simulator", "settings", "timeline"]) {
        await choose(kind);
        assert.ok(
          await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
          kind + " overflow at " + width,
        );
      }
    }
    assert.deepEqual(errs, []);
    console.log(
      channel,
      "admin sections, role CRUD, session revocation, drafts, permissions, four styles, live sync and responsive layout passed",
    );
  } catch (e) {
    await shot("failed");
    console.error(errs);
    throw e;
  } finally {
    try {
      const latest = await state();
      if (latest.timeline.style !== "classic")
        await call("admin", {
          kind: "settings",
          id: "timeline",
          version: latest.timeline.version,
          fields: { style: "classic" },
        });
      const testUser = latest.registry.user.find((x) => x.id === id);
      if (testUser)
        await call("admin", { kind: "user", id, version: testUser.version, delete: true, fields: {} });
      const testRole = latest.registry.role.find((x) => x.id === custom);
      if (testRole)
        await call("admin", {
          kind: "role",
          id: custom,
          version: testRole.version,
          delete: true,
          fields: {},
        });
    } finally {
      await b.close();
    }
  }
}
(async () => {
  for (const channel of ["chrome", "msedge"]) await verify(channel);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
