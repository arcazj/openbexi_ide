// UI-05. Native browser preferences, keyboard events and axe on an isolated project.
const { chromium } = require("playwright"),
  fs = require("node:fs"),
  path = require("node:path"),
  { randomUUID } = require("node:crypto"),
  assert = require("node:assert/strict");
const port = Number(process.env.SPELL_BROWSER_PORT || 19461);
const deployment = {
  19461: "spell-redesign-check-mission",
  19512: "spell-redesign-qa-continuity",
  19516: "spell-redesign-qa-recovery-ui",
  19523: "spell-redesign-qa-recovery-access",
}[port];
assert(deployment, "An isolated QA deployment is required");
const base = "http://127.0.0.1:" + port;
const out = path.resolve(process.argv[2]),
  axe = fs.readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");
fs.mkdirSync(out, { recursive: true });
const cases = [];
async function call(ctx, action, data = {}) {
  const r = await ctx.request.post(base + "/api/" + action, { headers: { Origin: base }, data });
  assert.equal(r.status(), 200, action);
  return r.json();
}
async function tab(p, selector, back = false) {
  for (let i = 0; i < 100; i++) {
    if (await p.evaluate((s) => document.activeElement.matches(s), selector)) {
      const good = await p.evaluate(() => {
        const el = document.activeElement,
          r = el.getBoundingClientRect();
        const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        return (
          el.contains(at) && el.matches(":focus-visible") && getComputedStyle(el).outlineStyle !== "none"
        );
      });
      assert(good, selector + " focused but obscured");
      return;
    }
    await p.keyboard.press(back ? "Shift+Tab" : "Tab");
  }
  throw Error(
    "Tab unreachable " +
      selector +
      " at " +
      (await p.evaluate(() => document.activeElement.outerHTML.slice(0, 100))),
  );
}
async function press(p, selector, back = false) {
  await tab(p, selector, back);
  await p.keyboard.press("Enter");
}
async function audit(p, label, report) {
  await p.evaluate(
    () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))),
  );
  const result = await p.evaluate(async () => {
    // Chromium can mark modal text incomplete at native zoom. Measure
    // computed foreground/background pairs inside the top layer as well.
    const rgb = (value) => value.match(/[\d.]+/g)?.map(Number) || [];
    const luminance = ([r, g, b]) =>
      [r, g, b]
        .map((x) => x / 255)
        .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
        .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
    const ratios = [];
    for (const node of document.querySelectorAll("dialog[open] *")) {
      if (
        !node.getClientRects().length ||
        !Array.from(node.childNodes).some((t) => t.nodeType === 3 && t.textContent.trim())
      )
        continue;
      const style = getComputedStyle(node);
      let bg = node;
      while (bg && rgb(getComputedStyle(bg).backgroundColor)[3] === 0) bg = bg.parentElement;
      if (!bg) throw Error("Modal background unavailable");
      const a = luminance(rgb(style.color)),
        b = luminance(rgb(getComputedStyle(bg).backgroundColor));
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      const required =
        parseFloat(style.fontSize) >= 24 ||
        (parseFloat(style.fontSize) >= 18.67 && Number(style.fontWeight) >= 700)
          ? 3
          : 4.5;
      if (!(ratio >= required)) throw Error("Modal contrast " + ratio + " " + node.tagName);
      ratios.push(Math.round(100 * ratio) / 100);
    }
    const r = await axe.run({
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
    });
    return {
      ratios,
      overflow: document.documentElement.scrollWidth - innerWidth,
      violations: r.violations.map((x) => [x.id, x.nodes.map((v) => v.target)]),
      checks: r.passes.map((v) => v.id),
      incomplete: r.incomplete.map((x) => x.id),
    };
  });
  report[label] = result;
  assert.equal(result.overflow, 0, label + " page overflow");
  assert.deepEqual(
    result.violations,
    [],
    label + " violations " + JSON.stringify(result.violations).slice(0, 400),
  );
  if (label === "dialog") assert(result.ratios.length >= 8);
  else assert(result.checks.includes("color-contrast"), label + " contrast unavailable");
}
async function run(channel, width, zoom) {
  const profile = fs.mkdtempSync(path.join(out, channel + "-"));
  fs.mkdirSync(path.join(profile, "Default"));
  fs.writeFileSync(
    path.join(profile, "Default", "Preferences"),
    JSON.stringify({ partition: { default_zoom_level: { x: Math.log(zoom) / Math.log(1.2) } } }),
  );
  const ctx = await chromium.launchPersistentContext(profile, {
    channel,
    headless: true,
    viewport: null,
    args: [`--window-size=${width},${zoom === 2 ? 1460 : 950}`],
  });
  const p = await ctx.newPage();
  let fixture;
  try {
    await call(ctx, "login", { login: "openbexi", password: "openbexi" });
    const s = await call(ctx, "state");
    // A controller can resume after motion has ended. That wait then has a
    // single sample, which cannot exercise the trend graph or its labels.
    let history;
    for (const run of s.bookings) {
      if (run.procedure !== "maneuver_checkout" || run.state !== "FINISHED") continue;
      const detail = await call(ctx, "detail", { id: run.id });
      if (detail.observations.some((o) =>
        o.channel === "TM.AOCS.PROGRESS" && o.status === "Satisfied" && o.samples.length > 1
      )) {
        history = run;
        break;
      }
    }
    assert(history, "Run a maneuver with multiple progress samples first");
    fixture = await call(ctx, "book", {
      sat: "SAT-A",
      key: randomUUID(),
      revision_id: s.revisions.find((x) => x.name === "pass_report" && x.active).id,
      plan: {
        mode: "at",
        time: s.clock + 300000,
        priority: 20,
        duration: 600000,
        tolerance: 0,
        latest_end: null,
        type: "CMD",
        exclusive: true,
        service: "Antenna-1",
        resource: "Receiver-A",
      },
    });
    assert(fixture.id, JSON.stringify(fixture.conflict));
    for (const theme of ["light", "dark"]) {
      const navigate = async (route) => {
        await p.goto(base + "/workspace/" + route);
        await p.locator("[data-act=logout]").waitFor();
        await p.evaluate(axe);
        if ((await p.evaluate(() => document.documentElement.dataset.theme)) !== theme)
          await press(p, "[data-act=theme]");
      };
      await navigate("timeline/");
      // A saved narrow range can hide the reserved and completed fixtures.
      await press(p, "[data-act=fit]");
      await p.locator(`.bar[data-id="${fixture.id}"]`).waitFor();
      await p.locator(`.bar[data-id="${history.id}"]`).waitFor();
      const r = {
        channel,
        version: ctx.browser()?.version(),
        theme,
        width,
        zoom,
        actual: await p.evaluate(() => [innerWidth, innerHeight, devicePixelRatio]),
      };
      console.log(JSON.stringify(r));
      assert(Math.abs(r.actual[2] - zoom) < 0.01);
      cases.push(r);
      await audit(p, "timeline", r);
      await press(p, "[data-act=inspector]");
      await press(p, "#choose");
      await tab(p, "#findProc");
      await p.keyboard.type("maneuver_checkout");
      await audit(p, "catalog", r);
      await press(p, ".procedure:not([hidden])");
      await tab(p, "#resolve");
      await p.keyboard.press("Space");
      await press(p, "[data-act=preview]");
      await p.locator("#proposal .warn").waitFor({ timeout: 5000 });
      assert(await p.locator("#commit").isDisabled());
      assert.match(await p.locator("#proposal").innerText(), /Conflict/);
      // At <=740px the preview header replaces the catalog button. Exercise
      // the actual pinned actions in both layouts, including Cancel.
      const fixed = r.actual[0] <= 740 ? '[data-act="showTimeline"]' : "#choose";
      for (const sel of ["#proposal .warn", fixed, '[data-act="discardPreview"]', "#commit"]) {
        const box = await p.locator(sel).boundingBox();
        assert(
          box && box.width && box.height && box.x >= 0 &&
            box.x + box.width <= r.actual[0] + 1 &&
            box.y >= 0 &&
            box.y + box.height <= r.actual[1] + 1,
          sel + " offscreen",
        );
      }
      await audit(p, "conflict", r);
      await p.screenshot({ path: path.join(out, `${channel}-${width}-${zoom}-${theme}.png`) });
      await p.keyboard.press("Escape");
      await press(p, `.bar[data-id="${fixture.id}"]`);
      await p.locator("dialog[open]").waitFor();
      await audit(p, "dialog", r);
      await p.keyboard.press("Escape");
      assert.equal(await p.evaluate(() => document.activeElement.dataset.id), fixture.id);
      await p.keyboard.press("Escape");
      await press(p, `.bar[data-id="${history.id}"]`, true);
      await p.locator("#left a").first().waitFor();
      await p.keyboard.press("Escape");
      assert.equal(await p.evaluate(() => document.activeElement.dataset.id), history.id);
      await navigate("monitor/" + history.id + "/");
      await p.locator('.tlm-pin[data-id$=":TM.AOCS.PROGRESS"]').waitFor();
      await press(p, '.tlm-pin[data-id$=":TM.AOCS.PROGRESS"]');
      await p.locator("#trace svg").waitFor();
      assert.match(await p.locator("#trace").innerText(), /Satisfied/);
      await audit(p, "telemetry", r);
      await p.keyboard.press("Escape");
      assert(await p.evaluate(() => document.activeElement.matches(".tlm-pin")));
      r.keyboard = true;
      fs.writeFileSync(path.join(out, "accessibility.json"), JSON.stringify(cases, null, 2));
    }
  } catch (e) {
    await p.screenshot({ path: path.join(out, "failed.png") });
    throw e;
  } finally {
    if (fixture?.id)
      await call(ctx, "cancel", {
        id: fixture.id,
        sat: fixture.satellite,
        test: false,
        revision: fixture.revision,
      });
    await ctx.close();
  }
}
(async () => {
  const binding = require("node:child_process").execFileSync(
    "docker",
    ["port", deployment + "-portal-1", String(port)],
    { encoding: "utf8" },
  );
  assert(binding.includes("127.0.0.1:" + port));
  for (const c of ["msedge", "chrome"])
    for (const [width, z] of [
      [1440, 1],
      [550, 1],
      [1440, 2],
      [800, 2],
    ])
      await run(c, width, z);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
