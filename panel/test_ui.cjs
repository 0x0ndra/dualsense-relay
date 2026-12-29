// Run against synthetic local data. No network request reaches a real bridge.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");

async function check(browser, lang, width) {
  const cs = lang === "cs";
  const page = await browser.newPage({
    serviceWorkers: "block",
    locale: cs ? "cs-CZ" : "en-US",
    viewport: { width, height: 900 },
    reducedMotion: "reduce",
  });
  const identified = [];
  const errors = [],
    actions = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(5000);
  const state = {
    slot: "pi",
    route: "automatic",
    radios: {
      pi: { present: true, active: true, paired: true },
      usb1: { present: true, active: false, paired: false },
      usb2: { present: true, active: false, paired: false },
    },
    active: true,
    paused: false,
    padUp: false,
    consoleUp: false,
    job: {},
    pad: "Pad",
    pads: ["Pad"],
    console: "Switch",
    consoles: ["Switch"],
    clients: [],
    settings: {
      DS_TRIGGER_MODE: 2,
      DS_TRIGGER_FORCE: 2,
      DS_RUMBLE: 85,
      DS_MOTION: 1,
      DS_CONFIRM: 1,
      DS_DEADZONE: 8,
      DS_IDLE_MINUTES: 10,
      DS_PAD_LEFT: 1,
      DS_PAD_RIGHT: 2,
      DS_FAST_BUTTONS: 1,
      DS_TRIGGER_POINT: 0,
    },
    mapping: [
      0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 19, 15, 16, 17, 18, 1, 2, 20, 21, 22, 23, 24,
      25, 26, 27,
    ],
    gaps: [],
    battery: null,
    profile: null,
    buttonDelays: [],
  };
  state.pro2 = { mode: "preview", mapping: state.mapping.slice() };
  state.pro2.editions = Object.keys(require("./gallery.json"));
  state.pro2.photos = state.pro2.editions.filter(key => fs.existsSync(
    path.join(__dirname, "public", key === "white" ? "dualsense.png" : "edition-"+key+".png")
  ));
  state.pro2.mapping[0] = 28;
  state.pro2.mapping[19] = 29;
  state.pro2.mapping[20] = 30;
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.hostname !== "relay.invalid") return route.abort();
    if (url.pathname !== "/api")
      return route.fulfill({
        path: path.join(
          __dirname,
          "public",
          url.pathname === "/" ? "index.html" : path.basename(url.pathname),
        ),
      });
    const { action, mac, slot } = route.request().postDataJSON();
    state.slot = slot;
    if (action === "status") return route.fulfill({ json: state });
    if (action === "identify") {
      identified.push(mac);
      return route.fulfill({json:{ok:true}});
    }
    if (["onboard", "automatic", "native"].includes(action)) {
      state.route = action;
      state.job = { action, step: "done" };
      return route.fulfill({ json: { ok: true } });
    }
    if (action === "pro2Sample")
      return route.fulfill({ json: { input: [0, 0, 16, 0, 8, 128, 0, 8, 128] } });
    if (action === "pro2Calibrate")
      return route.fulfill({ json: { calibration: [131, 127, 128, 128, 128, 126, 128] } });
    if (action === "pro2Color") {
      const {field, value, base} = route.request().postDataJSON();
      assert.equal(mac, "Second");
      if (field === "edition") {
        assert.equal(base, state.players[1].edition ?? null);
        assert.ok(value === "white" || state.pro2.editions.includes(value));
        state.players[1].edition = value;
        return route.fulfill({ json: {ok: true, edition: value} });
      }
      const colors = state.players[1].colors;
      const index = field === "shell" ? 0 : 1;
      assert.equal(colors[index], base);
      colors[index] = value;
      return route.fulfill({ json: { ok: true, colors } });
    }
    if (action === "pro2Tune") {
      const pad = state.players.find(p => state.pads[p.index] === mac);
      const req = route.request().postDataJSON();
      assert.equal(mac, "Second");
      assert.deepEqual(req.base, pad.tuning);
      assert.deepEqual(req.mapping, pad.mapping);
      if (req.operation === "apply") pad.tuning = req.tuning;
      else if (req.operation === "remember") pad.games[req.name] = pad.mapping.concat(pad.tuning.slice(7));
      else if (req.operation === "load") {
        pad.mapping = pad.games[req.name].slice(0, 29);
        pad.tuning = pad.tuning.slice(0,7).concat(pad.games[req.name].slice(29));
      } else if (req.operation === "delete") delete pad.games[req.name];
      else throw Error("Unexpected operation");
      return route.fulfill({ json: { ok: true } });
    }
    if (action === "pro2Map") {
      if (state.route === "native") {
        const pad = state.players.find(p => state.pads[p.index] === mac);
        assert.ok(pad);
        assert.deepEqual(pad.mapping, route.request().postDataJSON().base);
        pad.mapping = route.request().postDataJSON().mapping;
        pad.applied = true;
        return route.fulfill({ json: { mapping: pad.mapping } });
      }
      state.pro2.mapping = route.request().postDataJSON().mapping;
      return route.fulfill({ json: { mapping: state.pro2.mapping } });
    }
    if (action === "inputs")
      return route.fulfill({ contentType: "text/event-stream", body: "" });
    if (["testStart", "testStop", "testPulse"].includes(action)) {
      assert.ok(["pi", "usb2"].includes(slot));
      actions.push([action, slot]);
      state.pro2.testRunning = action !== "testStop";
      state.radios[slot].testing = state.pro2.testRunning;
      state.active = slot === "pi" && !state.pro2.testRunning;
      state.padUp = state.pro2.testRunning;
      state.battery = state.padUp ? 80 : null;
      return route.fulfill({ json: { ok: true } });
    }
    actions.push([action, mac]);
    if (action === "scan") state.job = { action, step: "choose", found: ["Other pad"] };
    else if (action === "console") state.job = { action, step: "confirm", peer: "Other console" };
    else state.job = { action: state.job.action, step: "done" };
    return route.fulfill({ json: { ok: true } });
  });
  const click = (action) =>
    page
      .locator('[data-do="' + action + '"]')
      .first()
      .click();
  async function checkView() {
    await page
      .locator("#state")
      .getByText(cs ? "Pohotovost" : "Standby")
      .waitFor({ state: "attached" });
    assert.equal(await page.locator("html").getAttribute("lang"), lang);
    await page.evaluate(() => document.fonts.ready);
    for (const id of ["overview", "map", "settings", "devices"]) {
      await page.locator('nav a[href="#' + id + '"]').click();
      await page.locator("#" + id).waitFor();
      const bounds = await page.evaluate(() => {
        const rect = (s) => document.querySelector(s).getBoundingClientRect();
        const nav = rect("nav"),
          host = rect(".host");
        return (
          document.documentElement.scrollWidth <= innerWidth + 1 &&
          (nav.top >= host.bottom || nav.right <= host.left)
        );
      });
      assert.ok(bounds, lang + " " + width + " " + id + " overflow or overlap");
      if (process.env.RELAY_PREVIEW && width === 390)
        await page.screenshot({
          path: path.join(process.env.RELAY_PREVIEW, lang + "-" + id + ".png"),
        });
    }
  }
  try {
    await page.goto("https://relay.invalid/");
    await checkView();
    assert.match(await page.locator("#install-app h2").innerText(), cs ? /Přidat/ : /Install/);
    for (const mode of ["onboard", "automatic"]) {
      await click(mode);
      await click("submit");
      await page.locator("#modal").waitFor({ state: "hidden" });
      await page.locator('[data-do="' + mode + '"][aria-pressed=true]').waitFor();
      assert.equal(state.route, mode);
    }
    assert.deepEqual(actions, []);
    await click("scan");
    assert.equal(
      await page.locator("#modalTitle").innerText(),
      cs ? "Přidat DualSense" : "Add a DualSense",
    );
    await click("close");
    assert.deepEqual(actions, []);
    await click("scan");
    await click("submit");
    await click("choose");
    await page.locator("#modal").waitFor({ state: "hidden" });
    await click("console");
    await click("submit");
    await click("cancel");
    await page.locator("#modal").waitFor({ state: "hidden" });
    await click("console");
    await click("submit");
    await click("choose");
    await page.locator("#modal").waitFor({ state: "hidden" });
    assert.deepEqual(actions, [
      ["scan", undefined],
      ["choose", "Other pad"],
      ["console", undefined],
      ["cancel", ""],
      ["console", undefined],
      ["choose", "Other console"],
    ]);
    const next = cs ? "en" : "cs";
    await page.locator('.languages button[lang="' + next + '"]').click();
    await page.waitForURL("**/?lang=" + next + "#devices");
    await page.locator("#devices").waitFor();
    assert.equal(await page.locator("html").getAttribute("lang"), next);
    await page.goto("https://relay.invalid/#nastaveni");
    await page.locator("#settings").waitFor();
    assert.equal(await page.locator("html").getAttribute("lang"), next);
    await page.locator('[data-slot="usb2"]').click();
    await page.waitForURL("**/?slot=usb2#devices");
    await page.locator('[data-slot="usb2"][aria-pressed=true]').waitFor();
    assert.equal(state.slot, "usb2");
    await click("scan");
    assert.match(await page.locator("#modal").innerText(), /BT500/);
    await click("close");
    await page.locator('nav a[href="#map"]').click();
    state.pro2.testAvailable = true;
    state.active = false;
    state.console = "";
    await page.locator(".model-tabs a").last().click();
    await page.locator(".pro2-test button:enabled").waitFor();
    await page.locator(".pro2-test button").click();
    await page.locator(".pro2-test output").getByText("Test · C").waitFor();
    assert.equal(await page.locator(".pro2-key").count(), 3);
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      true,
    );
    if (process.env.RELAY_PREVIEW && [390, 1280].includes(width))
      await page.screenshot({
        path: path.join(process.env.RELAY_PREVIEW, next + "-" + width + "-pro2.png"),
      });
    assert.equal(await page.locator(".pro2-device .pulse").isVisible(), false);
    await page.locator(".pro2-device .start").click();
    await page.locator(".pro2-device .pulse:enabled").waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
    const decoded = await page.evaluate(() => {
      const result = pro2.live([0, 0, 12, 0, 8, 128, 0, 8, 128, 45]);
      return { buttons: [...result.buttons], sticks: result.sticks };
    });
    assert.equal(await page.locator(".gyro meter").evaluate((el) => el.value), 45);
    await page.locator(".pro2-device .pulse").click();
    await page.locator(".pro2-device .start").click();
    await page.locator(".pro2-device .pulse").waitFor({ state: "hidden" });
    assert.deepEqual(actions.slice(-3), [["testStart", "usb2"], ["testPulse", "usb2"], ["testStop", "usb2"]]);
    assert.deepEqual(decoded, { buttons: ["gr", "gl"], sticks: [128, 128, 128, 128] });
    await page.locator(".layout-bar button").click();
    await page.locator(".layout-source select").selectOption("10");
    await page.locator('.layout-grid button[value="30"]').click();
    await page.locator(".layout-actions .apply").click();
    await page.locator(".layout-editor").waitFor({ state: "hidden" });
    assert.equal(state.pro2.mapping[10], 30);
    assert.equal(state.mapping[10], 10);
    await page.locator(".model-tabs a").first().click();
    await page.locator(".layout-bar button:enabled").waitFor();
    assert.equal(await page.locator(".pro2-key").count(), 0);
    if (width === 390) {
      state.console = "Switch";
      state.active = true;
      await page.goto("https://relay.invalid/?slot=pi&preview=pro2#map");
      await page.locator(".pro2-device .start:enabled").waitFor();
      assert.match(await page.locator(".pro2-device strong").textContent(), /Raspberry Pi/);
      await page.locator(".pro2-device .start").click();
      await page.locator(".pro2-device .pulse:enabled").waitFor();
      await page.locator(".pro2-device .start").click();
      await page.locator(".pro2-device .pulse").waitFor({ state: "hidden" });
      assert.deepEqual(actions.slice(-2), [["testStart", "pi"], ["testStop", "pi"]]);
      assert.equal(state.active, true);
    }
    // Synthetic input streams stay open until the browser switches controllers.
    await page.addInitScript(() => {
      const http = window.fetch;
      window.fetch = (url, opts) => {
        const req = opts?.body && JSON.parse(opts.body);
        if (req?.action !== "inputs") return http(url, opts);
        const data = req.player === 2
          ? [128, 128, 128, 128, 0, 0, 72, 0, 0, 0]
          : [128, 128, 128, 128, 0, 0, 40, 0, 0, 0];
        const mapped = [req.player === 2 ? 2 : 1, 0, 0, 0, 8, 128, 0, 8, 128, 20];
        const bytes = new TextEncoder().encode("data: " + JSON.stringify(req.preview ? data.concat(mapped) : data) + "\n\n");
        const stream = new ReadableStream({
          start(control) {
            control.enqueue(bytes);
            const timer = setInterval(() => control.enqueue(bytes), 150);
            opts.signal.addEventListener("abort", () => { clearInterval(timer); control.close(); });
          },
        });
        return Promise.resolve(new Response(stream, { headers: { "Content-Type": "text/event-stream" } }));
      };
    });
    Object.assign(state, {
      route: "native", nativeAvailable: true, active: true, padUp: true, consoleUp: true,
      pads: ["Pad", "Second"], consoleLinks: { usb1: true, usb2: true }, buttonDelays: null,
      players: [
        { index: 0, connected: true, charging: false, battery: 80, gaps: [2.50, 2.50] },
        { index: 1, connected: true, charging: false, battery: 60, gaps: [4, 4] },
      ],
    });
    for (const pad of state.players) {
      pad.mapping = state.pro2.mapping.slice();
      pad.applied = true;
      pad.tuning = [128,128,128,128,128,128,128,0,0,0,0];
      pad.games = {};
      pad.colors = ["ffffff", "auto"];
      pad.consoleUp = true;
      pad.profile = pad.index === 0 ? 0 : 3;
    }
    state.players[0].mapping[10] = 10;
    state.players[0].buttonDelays = [1000, 2000, 3000, 5500];
    state.players[1].buttonDelays = [4250, 8500, 12000];
    const mutations = actions.length;
    await page.goto("https://relay.invalid/?slot=pi");
    await page.locator('.hero [data-press="cross"].lit').waitFor();
    assert.equal(await page.locator("#rate").innerText(), "400 Hz");
    assert.equal(await page.locator(".timing-bars i").count(), 4);
    assert.match(await page.locator(".timing dd").first().innerText(), /2[,.]50 ms/);
    assert.match(await page.locator(".timing h2").innerText(), /DualSense 1/);
    await page.locator('[data-player="2"]').click();
    await page.locator('.hero [data-press="circle"].lit').waitFor();
    assert.equal(await page.locator('.hero [data-press="cross"].lit').count(), 0);
    assert.equal(await page.locator("#rate").innerText(), "250 Hz");
    assert.equal(await page.locator(".timing-bars i").count(), 3);
    assert.match(await page.locator(".timing dd").first().innerText(), /8[,.]50 ms/);
    assert.match(await page.locator(".timing dd").nth(1).innerText(), /12[,.]00 ms/);
    assert.match(await page.locator(".timing h2").innerText(), /DualSense 2/);
    assert.match(await page.locator("#battery").innerText(), /60/);
    assert.match(await page.locator("#consoleHint").innerText(), /2 × Switch 2 Pro/);
    // Both pads reach the Pi, but only the first one reaches the console.
    state.console = "";
    state.consoleLinks.usb2 = false;
    state.players[1].consoleUp = false;
    await page.evaluate(() => poll());
    await page.waitForFunction(() => state.player === 2 && !state.consoleUp);
    assert.equal(await page.locator("#consoleStatus").evaluate(el=>el.classList.contains("on")), false);
    assert.match(await page.locator("#trigger").innerText(), /Click|Cvaknutí/);
    assert.equal(await page.locator("#toggle").isDisabled(), false);
    await page.locator('[data-player="1"]').click();
    assert.match(await page.locator("#trigger").innerText(), /Off|Vypnuto/);
    assert.equal(await page.locator("#consoleStatus").evaluate(el=>el.classList.contains("on")), true);
    state.consoleLinks.usb2 = true;
    state.players[1].consoleUp = true;
    await page.locator('[data-player="2"]').click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.locator('nav a[href="#map"]').click();
    await page.locator('#map.pro2 .ds [data-press="circle"].lit').waitFor();
    await page.locator('.pro [data-press="circle"].lit').waitFor({ state: "attached" });
    if (width <= 820) await page.locator('.map-switch [data-side="pro"]').click();
    await page.locator('.pro [data-press="circle"].lit').waitFor();
    if (width <= 820) await page.locator('.map-switch [data-side="ds"]').click();
    await page.locator('[data-player="1"]').click();
    await page.locator('.ds [data-press="cross"].lit').waitFor();
    const misaligned = await page.evaluate(() => {
      const failures = [];
      for (const board of document.querySelectorAll(".map-pad")) {
        if (!board.clientWidth) continue;
        for (const light of board.querySelectorAll("[data-press]")) {
          const key = light.dataset.press;
          const hit = board.querySelector('[data-key="' + key + '"]').getBoundingClientRect();
          const point = new DOMPoint(0, 0).matrixTransform(light.getScreenCTM());
          const offset = Math.hypot(point.x - hit.x - hit.width / 2, point.y - hit.y - hit.height / 2);
          if (offset > 0.5) failures.push([key, offset]);
        }
      }
      return failures;
    });
    assert.deepEqual(misaligned, []);
    assert.equal(await page.evaluate(() => layout.current()[10]), 10);
    await page.locator('[data-player="2"]').click();
    assert.equal(await page.evaluate(() => layout.current()[10]), 30);
    assert.match(await page.locator(".models span").innerText(), /DualSense 2/);
    await page.locator(".layout-bar button").click();
    await page.locator(".layout-source select").selectOption("10");
    await page.locator('.layout-grid button[value="29"]').click();
    await page.locator('[data-player="1"]').click();
    assert.equal(await page.locator('[data-player="2"]').getAttribute("aria-pressed"), "true");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.locator(".layout-actions .apply").click();
    await page.locator(".layout-editor").waitFor({ state: "hidden" });
    assert.equal(state.players[1].mapping[10], 29);
    assert.equal(state.pro2.mapping[10], 30);
    await page.reload();
    await page.locator(".layout-bar button:enabled").waitFor();
    assert.equal(await page.evaluate(() => layout.current()[10]), 29);
    await page.locator(".layout-bar button").click();
    await page.locator(".layout-actions .reset").click();
    await page.locator(".layout-actions .apply").click();
    await page.locator(".layout-editor").waitFor({ state: "hidden" });
    assert.equal(state.players[1].mapping[10], 10);
    assert.equal(state.players[0].mapping[10], 10);
    assert.equal(state.mapping[10], 10);
    assert.equal(actions.length, mutations);
    await page.goto("https://relay.invalid/?slot=pi&view=2#settings");
    await page.locator(".pad-surface strong").first().getByText("GL").waitFor();
    const tune = page.locator(".tuning");
    const locate = page.locator(".identify");
    assert.deepEqual(identified, []);
    await locate.click();
    await page.getByText(next === "cs" ? "Vibrace odeslána." : "Vibration sent.", {exact:true}).waitFor();
    assert.deepEqual(identified, ["Second"]);
    assert.ok(await locate.isDisabled());
    const color = (field,value) => page.locator(`[data-field="${field}"] button[value="${value}"]`);
    await page.locator(".edition-name button").click();
    const tabs = page.locator(".edition-tabs button");
    assert.equal(await tabs.count(), 4);
    const designs = [];
    for (const i of [0,2,3,1]) {
      await tabs.nth(i).click();
      const tiles = page.locator(".edition-grid button");
      designs.push(...await tiles.evaluateAll(buttons => buttons.map(b => b.dataset.edition)));
      assert.equal(await tiles.locator("svg image").count(), await tiles.count());
    }
    assert.equal(designs.length, 32);
    assert.deepEqual(designs.sort(), [...state.pro2.editions].sort());
    await page.locator('.edition-grid [data-edition="wolverine"]').click();
    await page.waitForFunction(() => state.padProfile.edition === "wolverine");
    await color("light","18ceff").click();
    await page.waitForFunction(() => state.padProfile.colors[1] === "18ceff");
    assert.deepEqual(state.players[1].colors, ["ffffff","18ceff"]);
    assert.deepEqual(state.players[0].colors, ["ffffff","auto"]);
    await page.locator('[data-player="1"]').click();
    assert.equal(await color("light","auto").getAttribute("aria-pressed"), "true");
    assert.equal(await page.locator(".edition-name strong").innerText(),"White");
    await Promise.all([
      page.waitForResponse(r => r.url().endsWith("/api") && r.request().postDataJSON().action === "identify"),
      locate.click(),
    ]);
    assert.deepEqual(identified, ["Second","Pad"]);
    await page.locator('[data-player="2"]').click();
    await page.reload();
    await page.locator('.favorites [data-edition="wolverine"][aria-pressed="true"]').waitFor();
    const art = state.pro2.photos.includes("wolverine") ? "/edition-wolverine.png" : "/controller.svg";
    assert.equal(await page.locator(`.paint.edition image[href="${art}"]`).count(),3);
    if (process.env.TUNE_SHOTS && [320,390,1280].includes(width)) {
      const langNow = await page.locator("html").getAttribute("lang");
      await page.locator(".colors").screenshot({path: path.join(process.env.TUNE_SHOTS,"colors-"+langNow+"-"+width+".png")});
    }
    await color("light","auto").click();
    await page.waitForFunction(() => state.padProfile.colors[1] === "auto");
    const axes = await page.evaluate(() => {
      const swapped = layout.defaults.slice();
      for (let i=21; i<25; i++) [swapped[i], swapped[i+4]] = [swapped[i+4], swapped[i]];
      return layout.translate([], padTuning.center([255,128,133,126], [128,128,133,126]), swapped).sticks;
    });
    assert.deepEqual(axes, [128,128,255,128]);
    await tune.locator(".response").first().locator("button").nth(1).click();
    await tune.locator(".response").last().locator("button").last().click();
    await tune.locator(".response input").last().fill("11");
    await tune.locator(".measure").click();
    await tune.locator(".offsets").getByText(/L \+3/).waitFor();
    await page.locator('[data-player="1"]').click();
    assert.equal(await page.locator('[data-player="2"]').getAttribute("aria-pressed"), "true");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
    await tune.locator(".commit").click();
    await page.waitForFunction(() => state.padProfile.tuning[0] === 131);
    assert.deepEqual(state.players[1].tuning.slice(7), [0,11,1,2]);
    assert.equal(state.players[0].tuning[0],128);
    await tune.locator(".game-new input").fill("Split Fiction");
    await tune.locator(".remember").click();
    await tune.locator(".game-select select").waitFor();
    if (process.env.TUNE_SHOTS && [320,390,1280].includes(width)) {
      await page.evaluate(() => document.fonts.ready);
      await page.locator("#toast").waitFor({state:"hidden", timeout: 6500});
      const langNow = await page.locator("html").getAttribute("lang");
      await tune.screenshot({path: path.join(process.env.TUNE_SHOTS, langNow+"-"+width+".png")});
    }
    await tune.locator(".restore").click();
    await tune.locator(".commit").click();
    await page.waitForFunction(() => state.padProfile.tuning[0] === 128);
    await tune.locator(".load").click();
    await page.waitForFunction(() => state.padProfile.tuning[8] === 11);
    assert.equal(state.players[1].tuning[0],128);
    await tune.locator(".remove").click();
    await tune.locator(".remove").click();
    await tune.locator(".game-select").waitFor({state:"hidden"});
    assert.equal(Object.keys(state.players[1].games).length,0);
    await page.locator(".pad-options [data-edit-map]").click();
    await page.locator("#map.pro2 .layout-editor").waitFor();
    assert.equal(await page.locator(".layout-source select").inputValue(), "19");
    assert.match(await page.locator(".layout-source label span").innerText(), /DualSense 2/);
    assert.deepEqual(errors, []);
    console.log("OK", lang, width);
  } catch (e) {
    console.error(errors, actions);
    throw e;
  } finally {
    await page.close();
  }
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    for (const width of [390, 320, 840, 1024, 1280])
      for (const lang of ["cs", "en"]) await check(browser, lang, width);
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
