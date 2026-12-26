// Static reference for apply() in backend/ds-source.c. No controller events leave the Pi.
(() => {
  const view = document.getElementById("map");
  const cs = document.documentElement.lang === "cs";
  const t = (en, cz) => (cs ? cz : en);
  const groups = [
    t("Face buttons", "Hlavní tlačítka"),
    t("Shoulders", "Horní tlačítka"),
    t("System", "Systém"),
    t("Movement & mute", "Pohyb a mikrofon"),
  ];
  const digital = t(
    "The Switch reads this trigger as a digital button.",
    "Switch rozlišuje jen stisk a uvolnění spouště.",
  );
  const stick = t(
    "Move to steer. Press down to click the stick.",
    "Pohyb i stisk páčky se přenášejí.",
  );
  // Positions use the same 620 × 460 coordinate system for both drawings.
  const entries = [
    [
      "circle",
      "○",
      "A",
      t("Circle", "Kolečko"),
      "A",
      [531, 204],
      [533, 180],
      t("Confirm in the console menus.", "Potvrzení v nabídce konzole."),
    ],
    [
      "cross",
      "×",
      "B",
      t("Cross", "Křížek"),
      "B",
      [495, 240],
      [490, 223],
      t("Go back in the console menus.", "Návrat v nabídce konzole."),
    ],
    [
      "triangle",
      "△",
      "X",
      t("Triangle", "Trojúhelník"),
      "X",
      [495, 168],
      [490, 137],
      t("The top button in both layouts.", "Horní tlačítko na obou ovladačích."),
    ],
    [
      "square",
      "□",
      "Y",
      t("Square", "Čtverec"),
      "Y",
      [459, 204],
      [447, 180],
      t("The left button in both layouts.", "Levé tlačítko v obou skupinách."),
    ],
    [
      "l1",
      "L1",
      "L",
      "L1",
      "L",
      [128, 85],
      [125, 85],
      t("Left shoulder button.", "Levé horní tlačítko."),
    ],
    [
      "r1",
      "R1",
      "R",
      "R1",
      "R",
      [492, 85],
      [495, 85],
      t("Right shoulder button.", "Pravé horní tlačítko."),
    ],
    ["l2", "L2", "ZL", "L2", "ZL", [128, 31], [125, 31], digital],
    ["r2", "R2", "ZR", "R2", "ZR", [492, 31], [495, 31], digital],
    [
      "create",
      "Create",
      "−",
      "Create",
      t("Minus", "Mínus"),
      [178, 138],
      [218, 141],
      t("The small button left of the touchpad.", "Malé tlačítko vlevo od touchpadu."),
    ],
    [
      "options",
      "Options",
      "+",
      "Options",
      t("Plus", "Plus"),
      [442, 138],
      [403, 141],
      t("The small button right of the touchpad.", "Malé tlačítko vpravo od touchpadu."),
    ],
    [
      "ps",
      "PS",
      "HOME",
      "PS",
      "HOME",
      [310, 267],
      [365, 201],
      t("Open the console home menu.", "Otevře hlavní nabídku konzole."),
    ],
    [
      "touch",
      "Touchpad",
      "Capture",
      "Touchpad",
      "Capture",
      [310, 148],
      [255, 201],
      t(
        "Click the center third of the touchpad to take a screenshot.",
        "Stiskni prostřední třetinu touchpadu pro snímek obrazovky.",
      ),
    ],
    [
      "dpad",
      "D-pad",
      "D-pad",
      t("D-pad", "Šipky"),
      "D-pad",
      [125, 204],
      [211, 275],
      t("All eight directions, including diagonals.", "Všech osm směrů včetně úhlopříček."),
    ],
    [
      "ls",
      "L3",
      "L",
      t("Left stick", "Levá páčka"),
      t("Left stick", "Levá páčka"),
      [219, 264],
      [125, 188],
      stick,
    ],
    [
      "rs",
      "R3",
      "R",
      t("Right stick", "Pravá páčka"),
      t("Right stick", "Pravá páčka"),
      [401, 264],
      [407, 275],
      stick,
    ],
    [
      "mute",
      t("Mute", "Mikrofon"),
      "Relay",
      t("Mute", "Mikrofon"),
      "Relay",
      [310, 306],
      null,
      t(
        "Tap to cycle triggers. Hold for 2 s to disconnect.",
        "Krátce přepne profil spouští. Podržením 2 s se odpojíš.",
      ),
    ],
  ].map(([id, source, target, from, to, ds, pro, tip], i) => ({
    id,
    source,
    target,
    from,
    to,
    ds,
    pro,
    tip,
    group: Math.floor(i / 4),
  }));

  const arrow =
    '<svg class="map-arrow" viewBox="0 0 24 24" aria-hidden="true"><use href="/icons.svg#arrow-right"/></svg>';
  const labels = ["DualSense", "Switch Pro"];
  const heading = t("Button map", "Mapa tlačítek");
  const labelToggle = t("Switch labels on DualSense", "Popisky Switche na DualSense");
  const sideName = (side) => labels[side === "ds" ? 0 : 1];
  function diagram(side) {
    return (
      '<div class="map-side ' +
      side +
      '"><h2>' +
      sideName(side) +
      '</h2><div class="map-pad" role="group" aria-label="' +
      sideName(side) +
      '"></div></div>'
    );
  }
  view.innerHTML = `
    <div class="map-head">
      <div><h1>${heading}</h1><p>${t("Pick a button on either controller or in the list.", "Vyber tlačítko na ovladači nebo v seznamu.")}</p></div>
      <button class="map-labels" type="button" aria-pressed="false">${labelToggle}<b></b></button>
    </div>
    <article class="map-stage" data-side="ds">
      <div class="map-switch">
        <button data-side="ds" aria-pressed="true">DualSense</button>
        <button data-side="pro" aria-pressed="false">Switch Pro</button>
      </div>
      ${diagram("ds")}
      <div class="map-pair" role="status" aria-atomic="true"></div>
      ${diagram("pro")}
    </article>
    <div class="map-zones"><b>Touchpad</b><a href="${cs ? "#nastaveni" : "#settings"}" data-focus="DS_PAD_LEFT">${t("Edit shortcuts", "Upravit zkratky")}</a></div>
    <div class="map-groups"></div>`;

  const stage = view.querySelector(".map-stage");
  const readout = view.querySelector(".map-pair");
  const toggle = view.querySelector(".map-labels");
  const table = view.querySelector(".map-groups");
  const controls = [];
  const zones = ["padleft", "padright"].map((id, i) => ({
    id,
    source: i ? t("Right", "Vpravo") : t("Left", "Vlevo"),
    from: i ? t("Right click", "Stisk vpravo") : t("Left click", "Stisk vlevo"),
    ds: [i ? 372 : 248, 148],
    target: i ? "R3" : "L3",
    to: i ? "R3" : "L3",
    group: -1,
    proKey: i ? "rs" : "ls",
    pro: true,
    tip: t("Click the outer third of the touchpad.", "Stiskni krajní třetinu touchpadu."),
  }));
  let chosen = entries[0];
  let shown;
  function bind(node, entry) {
    node.dataset.key = entry.id;
    const keyName =
      entry.id === "ls" || entry.id === "rs" ? entry.source + " · " + entry.from : entry.from;
    node.setAttribute("aria-label", keyName + " → " + entry.to);
    node.addEventListener("click", () => {
      chosen = entry;
      if (!entry.pro) selectSide("ds");
      show(entry);
      if (node.classList.contains("map-row") && stage.getBoundingClientRect().top < 0) {
        stage.scrollIntoView({
          block: "start",
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
        });
      }
    });
    node.addEventListener("pointerenter", (e) => {
      if (e.pointerType === "mouse") show(entry);
    });
    node.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse") show(chosen);
    });
    node.addEventListener("focus", () => {
      if (node.matches(":focus-visible")) show(entry);
    });
    node.addEventListener("blur", () => show(chosen));
    controls.push([node, entry]);
  }
  for (const side of ["ds", "pro"]) {
    const board = view.querySelector("." + side + " .map-pad");
    for (const entry of side === "ds" ? [...entries, ...zones] : entries) {
      if (!entry[side]) continue;
      const [x, y] = entry[side];
      const hit = document.createElement("button");
      hit.className = "map-hit";
      hit.style.left = (x / 620) * 100 + "%";
      hit.style.top = (y / 460) * 100 + "%";
      const cap = document.createElement("b");
      if (entry.group === 1) hit.classList.add("shoulder");
      if (entry.group === 0) hit.classList.add("face");
      const key = side === "ds" ? entry.source : entry.target;
      const alternate = {
        touch: "◉",
        ps: "HOME",
        create: "−",
        options: "+",
        ls: t("L stick", "L páčka"),
        rs: t("R stick", "R páčka"),
      };
      cap.textContent = key;
      cap.dataset.alt = alternate[entry.id] || entry.target;
      hit.append(cap);
      bind(hit, entry);
      board.append(hit);
    }
  }
  const zoneList = view.querySelector(".map-zones");
  for (const item of [zones[0], entries.find((e) => e.id === "touch"), zones[1]]) {
    const button = document.createElement("button");
    button.innerHTML =
      (item.id === "touch" ? t("Center", "Střed") : item.source) +
      arrow +
      "<strong>" +
      item.target +
      "</strong>";
    zoneList.insertBefore(button, zoneList.querySelector("a"));
    bind(button, item);
  }
  document.addEventListener("relay-shortcuts", ({ detail }) => {
    for (const [i, entry] of zones.entries()) {
      const [name, key] = detail[i];
      entry.target = entry.to = name;
      entry.proKey = key;
      entry.pro = Boolean(key);
      for (const [node, item] of controls) {
        if (item !== entry) continue;
        node.setAttribute("aria-label", entry.from + " → " + name);
        const title = node.querySelector("strong");
        if (title) title.textContent = name;
        else node.querySelector("b").dataset.alt = key === "touch" ? "◉" : name;
      }
    }
    const current = shown || chosen;
    shown = null;
    show(current);
  });
  groups.forEach((name, group) => {
    const card = document.createElement("article");
    card.innerHTML = "<h2>" + name + "</h2>";
    for (const entry of entries.filter((e) => e.group === group)) {
      const row = document.createElement("button");
      row.className = "map-row";
      const source =
        entry.id === "touch"
          ? t("Center click", "Střed plochy")
          : group === 0
            ? '<b class="map-symbol">' + entry.source + "</b>" + entry.from
            : entry.source;
      const target = entry.id === "ls" || entry.id === "rs" ? entry.to : entry.target;
      row.innerHTML = "<span>" + source + "</span>" + arrow + "<strong>" + target + "</strong>";
      bind(row, entry);
      card.append(row);
    }
    table.append(card);
  });
  function show(entry) {
    if (shown === entry) return;
    shown = entry;
    for (const [button, key] of controls)
      button.setAttribute(
        "aria-pressed",
        String(key === entry || (key.id === entry.proKey && !!button.closest(".pro"))),
      );
    const keycap = (value, side) =>
      '<b class="map-key ' + side + (value.length > 2 ? " word" : "") + '">' + value + "</b>";
    const destination = entry.id === "ls" || entry.id === "rs" ? entry.to : entry.target;
    readout.innerHTML =
      '<div class="map-link">' +
      keycap(entry.source, "src") +
      arrow +
      keycap(destination, "dst") +
      "</div><p>" +
      entry.tip +
      "</p>";
    stage.classList.toggle("local-key", !entry.pro);
  }
  toggle.addEventListener("click", () => {
    const active = stage.classList.toggle("alt");
    toggle.setAttribute("aria-pressed", String(active));
    selectSide("ds");
  });
  function selectSide(side) {
    stage.dataset.side = side;
    for (const button of stage.querySelectorAll(".map-switch button")) {
      button.setAttribute("aria-pressed", String(side === button.dataset.side));
    }
  }
  for (const button of stage.querySelectorAll(".map-switch button")) {
    button.addEventListener("click", () => selectSide(button.dataset.side));
  }
  show(chosen);
})();
