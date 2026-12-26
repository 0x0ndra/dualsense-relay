// The order matches enum DsShortcut. All settings are numeric on the wire.
const relayControls = (() => {
  const cs = document.documentElement.lang === "cs";
  const t = (en, cz) => (cs ? cz : en);
  const actions = [
    ["Capture", "touch"],
    ["L3", "ls"],
    ["R3", "rs"],
    ["−", "create"],
    ["+", "options"],
    ["L", "l1"],
    ["R", "r1"],
    ["ZL", "l2"],
    ["ZR", "r2"],
    ["A", "circle"],
    ["B", "cross"],
    ["X", "triangle"],
    ["Y", "square"],
    ["HOME", "ps"],
    [t("Off", "Vypnuto"), null],
  ];
  const initial = { DS_PAD_LEFT: 1, DS_PAD_RIGHT: 2, DS_TRIGGER_POINT: 0, DS_FAST_BUTTONS: 1 };
  const form = document.querySelector(".save").closest("form");
  const block = document.createElement("article");
  block.className = "box pad-options";
  const options = actions
    .map(([name], index) => '<option value="' + index + '">' + name + "</option>")
    .join("");
  block.innerHTML = `
    <div class="shortcut-edit">
      <div>
        <h2><i data-i="scan-line"></i>Touchpad</h2>
        <p>${t("Click the left or right third for a shortcut. A center click takes a screenshot. Sliding a finger never changes a held button.", "Stiskni levou nebo pravou třetinu pro zkratku. Střed pořídí snímek. Posunutí prstu během stisku akci nezmění.")}</p>
      </div>
      <div class="pad-surface">
        <label>${t("Left", "Vlevo")}<select name="DS_PAD_LEFT">${options}</select></label>
        <div>${t("Center", "Střed")}<strong>Capture</strong></div>
        <label>${t("Right", "Vpravo")}<select name="DS_PAD_RIGHT">${options}</select></label>
      </div>
    </div>
    <div class="shortcut-tuning">
      <div>
        <label>${t("L2 / R2 activation", "Sepnutí L2 / R2")} <output></output><input type="range" min="0" max="100" name="DS_TRIGGER_POINT"></label>
        <p>${t("Set the travel needed for ZL and ZR. Zero uses the original trigger switches.", "Určuje hloubku stisku pro ZL a ZR. Na nule rozhoduje původní spínač ovladače.")}</p>
      </div>
      <div>
        <label>${t("Prioritize buttons", "Přednost tlačítkům")}<input type="checkbox" name="DS_FAST_BUTTONS"></label>
        <p>${t("Allow button changes as soon as 4 ms after a report. Stick motion keeps its usual timing.", "Změnu tlačítka lze odeslat už 4 ms po minulé zprávě. Páčky si zachovají běžné časování.")}</p>
      </div>
    </div>`;
  form.querySelector(".save").before(block);
  const point = form.elements.DS_TRIGGER_POINT;
  function refresh() {
    point.parentElement.querySelector("output").value = Number(point.value)
      ? point.value + " %"
      : t("Original", "Původní");
  }
  const perf = document.createElement("article");
  perf.className = "box relay-perf";
  perf.innerHTML = `
    <h2><i data-i="activity"></i>${t("Button queue", "Čekání tlačítek na Pi")}</h2>
    <p>${t("Time from a button change reaching the bridge to the Pi handing it to Bluetooth. Updated every 30 s. Radio delivery, game and display time are excluded.", "Čas od zpracování změny tlačítka po předání zprávy Bluetooth na Pi. Obnovuje se po 30 s. Nezahrnuje přenos ke konzoli, hru ani obrazovku.")}</p>
    <dl>${[t("Changes", "Změny"), t("Average", "Průměr"), t("Maximum", "Maximum"), t("Discarded", "Zahozeno")].map((s) => "<div><dt>" + s + "</dt><dd>–</dd></div>").join("")}</dl>
    <small></small>`;
  document.getElementById(cs ? "zarizeni" : "devices").append(perf);
  const cells = perf.querySelectorAll("dd");
  let previous = "";
  function render(s) {
    const settings = { ...initial, ...s.settings };
    const sideKeys = [settings.DS_PAD_LEFT, settings.DS_PAD_RIGHT];
    if (previous !== sideKeys.join()) {
      previous = sideKeys.join();
      document.dispatchEvent(
        new CustomEvent("relay-shortcuts", {
          detail: sideKeys.map((id) => actions[id] || actions[0]),
        }),
      );
    }
    const stats = s.active && s.consoleUp && s.padUp ? s.buttonWait : null;
    const fmt = (n) =>
      (n / 1000).toLocaleString(cs ? "cs-CZ" : "en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + " ms";
    const values = [
      stats?.edges ?? "–",
      stats?.edges ? fmt(stats.avg) : "–",
      stats?.edges ? fmt(stats.max) : "–",
      stats?.discarded ?? "–",
    ];
    cells.forEach((c, i) => (c.textContent = values[i]));
    perf.querySelector("small").textContent = stats
      ? stats.edges
        ? t("Last complete interval", "Poslední celý interval")
        : t("No button changes in this interval.", "V tomto intervalu se žádné tlačítko nezměnilo.")
      : s.active && s.consoleUp && s.padUp
        ? t("Waiting for the first sample…", "Čekám na první měření…")
        : t(
            "Connect the controller and console to measure.",
            "Pro měření připoj ovladač i konzoli.",
          );
  }
  return { initial, refresh, render };
})();
