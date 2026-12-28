// The map can preview an independent Pro 2 encoder while the game stays on Classic.
const pro2 = (() => {
  const { t } = locale;
  const enabled =
    new URL(location.href).searchParams.get("preview") === "pro2" && location.hash === "#map";
  const extra = ["c", "gl", "gr"];
  const controls = [
    ["cross", "circle", "square", "triangle", "r1", "r2", "options", "rs"],
    ["down", "right", "left", "up", "l1", "l2", "create", "ls"],
    ["ps", "touch", "gr", "gl", "c"],
  ];
  let section,
    tester,
    status,
    sample,
    device,
    gyro,
    pending = false,
    testing = false,
    ready = false,
    revision = 0;
  function link(open) {
    const url = new URL(location.href);
    if (open) url.searchParams.set("preview", "pro2");
    else url.searchParams.set("preview", "classic");
    url.searchParams.set("slot", radioPanel.slot);
    url.hash = "map";
    return url.href;
  }
  function mount() {
    section = document.createElement("div");
    section.className = "models";
    section.hidden = true;
    section.innerHTML = `
      <div class="model-tabs">
        <a aria-current="${!enabled}">Switch Pro</a>
        <a aria-current="${enabled}">Switch 2 Pro <small>${t("Preview", "Náhled")}</small></a>
      </div>
      <span>${enabled ? t("Local preview · Console output uses Classic.", "Místní náhled · Výstup pro konzoli je Classic.") : t("Current output · Classic", "Aktuální výstup · Classic")}</span>`;
    document.querySelector(".map-head").after(section);
    if (!enabled) return;
    const map = document.getElementById("map");
    map.classList.add("pro2");
    tester = document.createElement("div");
    tester.className = "pro2-test";
    tester.innerHTML = `
      <div><strong>${t("Button simulator", "Simulace tlačítek")}</strong>
      <small>${t("Simulated presses stay here. When playing, the real controller still controls the game.", "Tlačítka na obrazovce hru neovlivní. Stisky na ovladači se při hraní dál posílají do konzole.")}</small></div>
      <div class="probe">
        <select aria-label="${t("Test input", "Testovaný vstup")}">${layout.src.map((name, i) => `<option value="${i}">${name}</option>`).join("")}</select>
        <button type="button" disabled>${t("Test", "Vyzkoušet")}</button>
      </div>
      <output></output>
      <label class="gyro" hidden>${t("Rotation", "Otáčení")}<meter min="0" max="100" value="0"></meter></label>`;
    document.querySelector(".map-stage").after(tester);
    mountDevice();
    gyro = tester.querySelector("meter");
    status = tester.querySelector("output");
    sample = tester.querySelector("select");
    tester.querySelector("button").onclick = () => probe(+sample.value);
    reset();
    document.addEventListener("layout-change", reset);
    window.addEventListener("hashchange", () => {
      if (location.hash === "#map") return;
      const clean = new URL(location.href);
      clean.searchParams.delete("preview");
      location.replace(clean);
    });
  }
  function mountDevice() {
    device = document.createElement("div");
    device.className = "pro2-device";
    device.hidden = true;
    device.innerHTML = `
      <div><strong>DualSense · BT500</strong>
      <small aria-live="polite"></small></div>
      <div class="probe">
        <button type="button" class="pulse" disabled>${t("Vibration", "Vibrace")}</button>
        <button type="button" class="start" disabled></button>
      </div>`;
    tester.before(device);
    device.querySelector(".start").onclick = () => control(testing ? "testStop" : "testStart");
    device.querySelector(".pulse").onclick = () => control("testPulse");
  }
  async function control(action) {
    if (pending) return;
    pending = true;
    device.querySelectorAll("button").forEach((el) => (el.disabled = true));
    try {
      await request({ action });
      if (action === "testPulse") await new Promise((resolve) => setTimeout(resolve, 1000));
    } catch (e) {
      toast(e.message);
    } finally {
      pending = false;
      poll();
    }
  }
  function renderDevice(s) {
    const radio = s.radios?.[s.slot];
    testing = !!s.pro2?.testRunning;
    const pi = s.slot === "pi";
    device.hidden = !s.pro2?.testAvailable || (!testing && (pi
      ? !s.active || s.padUp || s.consoleUp
      : s.active || !!s.console));
    if (device.hidden) return;
    device.querySelector("strong").textContent = pi ? "DualSense · Raspberry Pi" : "DualSense · BT500";
    const start = device.querySelector(".start");
    const pulse = device.querySelector(".pulse");
    const offline = !radio?.present || radio.blocked || s.paused;
    const live = s.padUp && s.battery != null;
    start.textContent = testing ? t("Stop", "Ukončit") : t("Start 2 min test", "Spustit na 2 min");
    start.disabled = pending || (!testing && (!s.pad || offline));
    pulse.hidden = !testing;
    pulse.disabled = pending || !live || !s.settings.DS_RUMBLE;
    device.querySelector("small").textContent = offline
      ? t("Check the adapter in Devices.", "Zkontroluj adaptér v Zařízeních.")
      : !s.pad
        ? t("Pair a DualSense in Devices first.", "Nejdřív v Zařízeních spáruj DualSense.")
        : !testing && pi
          ? t("Test the paired controller without the console. Gameplay resumes automatically after the test.", "Ověř spárovaný ovladač bez konzole. Po testu se herní režim sám obnoví.")
        : !testing
          ? t("Try the controller without a console. The test stops automatically.", "Ovladač vyzkoušíš i bez konzole. Test se ukončí sám.")
          : !live
            ? t("Press PS on the paired controller.", "Na spárovaném ovladači stiskni PS.")
            : !s.settings.DS_RUMBLE
              ? t("Connected · Vibration is off in Settings.", "Připojeno · V nastavení jsou vibrace vypnuté.")
              : t("Connected · Try L2, R2 or a short vibration.", "Připojeno · Vyzkoušej L2, R2 nebo krátkou vibraci.");
  }
  function preferActive() {
    if (enabled || location.hash !== "#map" || !ready || !nativeMode ||
        new URL(location.href).searchParams.has("preview") || layout.editing || dirty || saving || padTuning.locked) return;
    location.replace(link(true));
  }
  let nativeMode = false;
  window.addEventListener("hashchange", preferActive);
  function profileStatus(s) {
    if (!s.padProfile) return t("Pair a DualSense to edit its layout.", "Pro úpravu rozložení spáruj DualSense.");
    const label = "DualSense " + s.player + " · ";
    if (!s.padUp) return label + t("Applies on connection", "Použije se po připojení");
    if (!s.padProfile.applied) return label + t("Waiting for the bridge", "Čeká na potvrzení z Pi");
    return label + (s.consoleUp ? t("Active in game", "Aktivní ve hře") : t("Waiting for console", "Čekám na konzoli"));
  }
  function render(s) {
    nativeMode = s.route === "native";
    ready = s.pro2?.mode === "preview";
    section.hidden = !ready && !enabled;
    const tabs = section.querySelectorAll("a");
    tabs[0].href = link(false);
    tabs[1].href = link(true);
    section.querySelector("small").textContent = nativeMode ? t("Active", "Aktivní") : t("Preview", "Náhled");
    section.querySelector("span").textContent = nativeMode
      ? enabled ? profileStatus(s)
        : t("Classic layout · Switch 2 Pro is active", "Mapa Classic · Aktivní je Switch 2 Pro")
      : enabled ? t("Local preview · Console output uses Classic.", "Místní náhled · Výstup pro konzoli je Classic.")
        : t("Current output · Classic", "Aktuální výstup · Classic");
    preferActive();
    if (!enabled) return;
    tester.querySelector("button").disabled = !ready;
    renderDevice(s);
    gyro.parentElement.hidden = !(s.padUp && s.settings.DS_MOTION && (testing || s.active));
    if (!ready) status.textContent = t("Encoder unavailable", "Převod vstupů není dostupný");
  }
  function reset() {
    if (!enabled) return;
    revision++;
    gyro.value = 0;
    tester.querySelector("button").disabled = !ready;
    status.textContent = t("Ready to test", "Připraveno k testu");
    document
      .querySelectorAll(".pro .sample-lit")
      .forEach((el) => el.classList.remove("sample-lit"));
  }
  function decode(data) {
    const buttons = new Set(),
      sticks = [];
    controls.forEach((group, i) =>
      group.forEach((name, bit) => {
        if (data[i] & (1 << bit)) buttons.add(name);
      }),
    );
    for (const p of [3, 6]) {
      const x = data[p] | ((data[p + 1] & 15) << 8);
      const y = (data[p + 1] >> 4) | (data[p + 2] << 4);
      sticks.push(Math.min(255, Math.round(x / 16)), Math.min(255, Math.round((4095 - y) / 16)));
    }
    return { buttons, sticks };
  }
  function output(data, live) {
    const { buttons, sticks } = decode(data);
    const labels = [...buttons].map((k) =>
      extra.includes(k) ? k.toUpperCase() : layout.names[layout.keys.indexOf(k)],
    );
    const directions = ["↑", "→", "↓", "←"];
    sticks.forEach((v, i) => {
      if (v !== 128)
        labels.push(
          (i < 2 ? "L " : "R ") + directions[i % 2 ? (v < 128 ? 0 : 2) : v < 128 ? 3 : 1],
        );
    });
    const text =
      (live ? t("Live", "Živě") : t("Test", "Test")) +
      " · " +
      (labels.join(" + ") || t("Neutral", "Neutrál"));
    if (status.textContent !== text) status.textContent = text;
    return { buttons, sticks };
  }
  async function probe(index) {
    if (!enabled || !ready || index < 0 || index >= 29) return;
    reset();
    const version = revision;
    sample.value = index;
    document
      .querySelector(".map-stage")
      .dispatchEvent(new CustomEvent("probe-input", { detail: layout.keys[index] }));
    try {
      const result = await request({
        action: "pro2Sample",
        source: index,
        mapping: layout.current(),
      });
      if (version !== revision) return;
      const { buttons } = output(result.input, false);
      for (const b of document.querySelectorAll(".pro .map-hit"))
        b.classList.toggle("sample-lit", buttons.has(b.dataset.key));
    } catch (e) {
      if (version === revision) status.textContent = e.message;
    }
  }
  function live(data) {
    if (document.querySelector(".pro .sample-lit")) reset();
    gyro.value = data[9] || 0;
    return output(data, true);
  }
  return { enabled, extra, mount, render, reset, probe, live };
})();
