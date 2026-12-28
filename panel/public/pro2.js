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
    ready = false,
    revision = 0;
  function link(open) {
    const url = new URL(location.href);
    if (open) url.searchParams.set("preview", "pro2");
    else url.searchParams.delete("preview");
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
      <span>${enabled ? t("Local test only · The console still uses Classic.", "Jen místní test · Konzole dál používá Classic.") : t("Current output · Classic", "Aktuální výstup · Classic")}</span>`;
    document.querySelector(".map-head").after(section);
    if (!enabled) return;
    const map = document.getElementById("map");
    map.classList.add("pro2");
    tester = document.createElement("div");
    tester.className = "pro2-test";
    tester.innerHTML = `
      <div><strong>${t("Input test", "Test vstupů")}</strong>
      <small>${t("Try a button here or press it on a connected DualSense. Physical inputs still reach the game.", "Vyzkoušej tlačítko tady nebo na připojeném DualSense. Fyzické stisky dál ovládají hru.")}</small></div>
      <div class="probe">
        <select aria-label="${t("Test input", "Testovaný vstup")}">${layout.src.map((name, i) => `<option value="${i}">${name}</option>`).join("")}</select>
        <button type="button" disabled>${t("Test", "Vyzkoušet")}</button>
      </div>
      <output></output>`;
    document.querySelector(".map-stage").after(tester);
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
  function render(s) {
    ready = s.pro2?.mode === "preview";
    section.hidden = !ready && !enabled;
    const tabs = section.querySelectorAll("a");
    tabs[0].href = link(false);
    tabs[1].href = link(true);
    if (!enabled) return;
    tester.querySelector("button").disabled = !ready;
    if (!ready) status.textContent = t("Encoder unavailable", "Převod vstupů není dostupný");
  }
  function reset() {
    if (!enabled) return;
    revision++;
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
    return output(data, true);
  }
  return { enabled, extra, mount, render, reset, probe, live };
})();
