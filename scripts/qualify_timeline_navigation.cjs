// Exercise the real demo timeline offline. Run with Playwright, Chrome and Edge installed.
// node scripts/qualify_timeline_navigation.cjs [output directory] [extracted web directory]
"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const dest = process.argv[2] || ".qualification/timeline-navigation";
const index = pathToFileURL(
  path.resolve(process.argv[3] || "src/openbexi_portal/web", "index.html"),
).href;
fs.mkdirSync(dest, { recursive: true });

async function verify(channel) {
  const browser = await chromium.launch({ channel });
  const ctx = await browser.newContext({
    offline: true,
    viewport: { width: 1440, height: 930 },
    hasTouch: true,
    timezoneId: "America/New_York",
  });
  const p = await ctx.newPage();
  p.setDefaultTimeout(5000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const act = (name) => p.locator(`[data-act="${name}"]`);
  const grip = (name) => p.locator(`#overview [data-edge="${name}"]`);
  const range = () =>
    p.locator("#overviewWindow [data-edge]").evaluateAll((els) => {
      const [start, move, end] = els.map((el) => Number(el.getAttribute("aria-valuenow")));
      if (move !== start || end <= start) throw Error("Invalid overview window");
      return { start, end, width: end - start };
    });
  const drag = async (x, y, dx) => {
    await p.mouse.move(x, y);
    await p.mouse.down();
    await p.mouse.move(x + dx, y, { steps: 7 });
    await p.mouse.up();
  };
  const dragGrip = async (edge, dx) => {
    const box = await grip(edge).boundingBox();
    await drag(box.x + box.width / 2, box.y + box.height / 2, dx);
    return range();
  };
  const grid = async () => {
    const { x, y, width } = await p.locator(".track").first().boundingBox();
    return [x + width * 0.55, y + 17];
  };
  const evidence = async (name) =>
    p.screenshot({ path: path.join(dest, channel + "-" + name + ".png") });
  try {
    await p.goto(index + "?page=timeline");
    await p.locator(".bar").first().waitFor();
    await act("closeRight").click();
    await p.locator("#overview").waitFor();
    assert.equal(await p.locator("#overviewMarks i").count(), 7);
    assert.match(await p.locator("#centerTime").innerText(), /UTC/);
    const initial = await range();
    assert.equal(initial.width, 4 * 3600000);
    await evidence("overview");
    // Sample the displayed window at frame boundaries to check momentum and spring return.
    await p.evaluate(() => {
      document.querySelector("#chart").addEventListener(
        "pointerup",
        () => {
          window.samples = [];
          const until = performance.now() + 600;
          function sample() {
            window.samples.push(
              +document.querySelector('[data-edge="start"]').getAttribute("aria-valuenow"),
            );
            if (performance.now() < until) requestAnimationFrame(sample);
          }
          sample();
        },
        { once: true },
      );
    });
    await drag(...(await grid()), -180);
    await p.waitForTimeout(650);
    const trace = await p.evaluate(() => window.samples);
    const future = await range();
    assert.ok(
      trace.length >= 5 && trace[0] > initial.start && future.start > trace[0],
      "left flick advances and coasts",
    );
    assert.ok(Math.max(...trace) > future.start, "spring returns after overshoot");
    assert.equal(future.width, initial.width);
    await drag(...(await grid()), 185);
    await p.waitForTimeout(550);
    assert.ok((await range()).start < future.start, "right drag moves into the past");
    await drag(...(await grid()), -160);
    await p.mouse.move(...(await grid()));
    await p.mouse.down();
    const grabbed = await range();
    await p.waitForTimeout(540);
    assert.deepEqual(await range(), grabbed, "grabbing the grid stops an active glide");
    await p.mouse.up();
    await p.keyboard.down("Shift");
    await p.mouse.wheel(0, 110);
    await p.keyboard.up("Shift");
    await p.waitForFunction(
      (left) => +document.querySelector('[data-edge="start"]').getAttribute("aria-valuenow") > left,
      grabbed.start,
    );
    await p.emulateMedia({ reducedMotion: "reduce" });
    await drag(...(await grid()), -120);
    const still = await range();
    await p.waitForTimeout(550);
    assert.deepEqual(await range(), still, "reduced motion stops on release");
    const moved = await dragGrip("move", 35);
    assert.ok(moved.start > still.start);
    assert.equal(moved.width, still.width);
    const inset = await dragGrip("start", 32);
    assert.ok(inset.start > moved.start);
    assert.equal(inset.end, moved.end);
    const widened = await dragGrip("end", 28);
    assert.equal(widened.start, inset.start);
    assert.ok(widened.end > inset.end);
    await grip("move").press("ArrowLeft");
    assert.ok((await range()).start < widened.start);
    await grip("end").press("Home");
    assert.equal((await range()).width, 5 * 60000);
    const strip = p.locator("#overviewTrack");
    await strip.click({ position: { x: 42, y: 12 } });
    assert.ok((await range()).start < inset.start, "click seeks to the chosen time");
    await act("fit").click();
    const fit = await range();
    await p.locator("#lockView").check();
    assert.ok(await act("more").isDisabled());
    assert.ok(await p.locator("#autoScale").isDisabled());
    await drag(...(await grid()), -145);
    await dragGrip("end", 50);
    await p.locator("#chart").press("Home");
    await act("refresh").click();
    assert.deepEqual(await range(), fit, "locking freezes both the chart and the overview");
    await p.locator("#lockView").uncheck();
    await p.locator("#autoScale").check();
    const search = p.locator("#search");
    await search.fill("payload_enable");
    assert.equal(await p.locator(".bar").count(), 2);
    assert.equal(await p.locator("#overviewMarks i").count(), 2);
    assert.ok((await range()).width < fit.width);
    await search.press("Enter");
    const id = () => p.locator(".bar.selected").getAttribute("data-id");
    const first = await id();
    await act("nextActivity").click();
    assert.notEqual(await id(), first);
    await search.press("Shift+Enter");
    assert.equal(await id(), first);
    assert.ok(!(await p.locator("#autoScale").isChecked()));
    await search.fill("absent");
    assert.ok(await act("previousActivity").isDisabled());
    await act("attention").click();
    assert.equal(await p.locator(".bar").count(), 1, "alerts outside filters remain accessible");
    await act("chartView").click();
    await search.fill("");
    await act("fit").click();
    await act("list").click();
    assert.ok(await p.locator("#overview").isHidden());
    await act("tableView").click();
    assert.equal(await p.locator("#activityTable tbody tr").count(), 7);
    await act("chartView").click();
    await act("overviewToggle").click();
    assert.ok(await p.locator("#overview").isHidden());
    await act("overviewToggle").click();
    await act("depth").click();
    assert.ok(await p.locator("#chart.depth").isVisible());
    await act("depth").click();
    await act("jump").click();
    await p.locator("#jumpAt").fill("2026-12-31T23:59");
    await act("jumpApply").click();
    const jump = await range();
    assert.equal(jump.start + jump.width / 2, Date.parse("2026-12-31T23:59:00Z"));
    const chart = p.locator("#chart");
    await chart.press("ArrowRight");
    assert.ok((await range()).start > jump.start);
    await chart.press("Home");
    await chart.press("=");
    assert.equal((await range()).width, Math.round(jump.width / 2));
    await act("filters").click();
    await p.locator("#lane").selectOption("SAT-A");
    await p.locator("#viewName").fill("Test window");
    await act("saveView").click();
    const named = await range();
    await act("ahead").click();
    await act("restore").click();
    assert.deepEqual(await range(), named);
    await act("forget").click();
    await p.locator("#lane").selectOption("All");
    await act("filters").click();
    await act("settings").click();
    await p.locator("#dense").check();
    await p.locator("#inertia").uncheck();
    await act("applySettings").click();
    await p.reload();
    await p.locator("#chart.compact").waitFor();
    for (const name of ["guide", "details"]) {
      await act(name).click();
      await p.locator("dialog[open]").waitFor();
      await p.keyboard.press("Escape");
    }
    await act("closeRight").click();
    await act("theme").click();
    for (const width of [1920, 1440, 1040, 810, 740, 630, 480, 390, 320]) {
      await p.setViewportSize({ width, height: 844 });
      assert.ok(
        await p.evaluate(() =>
          [document.documentElement, ...document.querySelectorAll(".nav-row,#overview,#chart")].every(
            (el) => el.scrollWidth <= el.clientWidth + 1,
          ),
        ),
        `horizontal overflow at ${width}px`,
      );
    }
    await p.setViewportSize({ width: 390, height: 844 });
    const noOverlap = await p.locator(".track").evaluateAll((tracks) =>
      tracks.every((track) => {
        const bars = Array.from(track.querySelectorAll(".bar"), (b) => b.getBoundingClientRect());
        return bars.every((b, i) => i === 0 || b.top >= bars[i - 1].bottom);
      }),
    );
    assert.ok(noOverlap, "compact mobile alerts have a separate row");
    await evidence("mobile");
    const [x, y] = await grid();
    const touch = await ctx.newCDPSession(p);
    const gesture = (type, dx) =>
      touch.send("Input.dispatchTouchEvent", {
        type,
        touchPoints: type === "touchEnd" ? [] : [{ x: x + dx, y }],
      });
    const before = await range();
    await gesture("touchStart", 0);
    for (const dx of [-16, -36, -55, -72]) await gesture("touchMove", dx);
    await gesture("touchEnd");
    await p.waitForTimeout(150);
    assert.ok((await range()).start > before.start, "touch pans the chart");
    await p.goto(index + "?page=test-timeline&id=demo-1");
    await p.locator("#overview").waitFor();
    assert.match(await p.locator("#centerTime").textContent(), /DSS test/);
    assert.deepEqual(errors, []);
    console.log(channel, browser.version(), "navigation passed", trace.length, "frames sampled");
  } catch (e) {
    await evidence("failure");
    if (errors.length) console.error(errors);
    throw e;
  } finally {
    await browser.close();
  }
}
(async () => {
  for (const channel of ["chrome", "msedge"]) await verify(channel);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
