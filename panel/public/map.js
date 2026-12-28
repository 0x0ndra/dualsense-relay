// Coordinates are in each asset's own viewBox. The map crop, clickable areas
// and live SVG use the same projection, including the optional photo.
const padArt = (() => {
  const photo = document.querySelector(".hero img.pad").src.endsWith("/dualsense.png");
  const source = photo
    ? {
        size: [1200, 675], scale: 0.79, top: 2,
        circle: [878, 233, 23], cross: [825, 286, 23],
        triangle: [825, 180, 23], square: [772, 233, 23],
        up: [375, 195, 19], right: [413, 233, 19],
        down: [375, 271, 19], left: [337, 233, 19],
        ls: [485, 332, 44], rs: [715, 332, 44],
        create: [431, 154, 15], options: [769, 154, 15],
        ps: [600, 326, 21], mute: [600, 371, 16],
        padleft: [514, 180, 25], touch: [600, 180, 25], padright: [686, 180, 25],
      }
    : {
        size: [900, 510], scale: 1, top: 0,
        circle: [671, 204, 19], cross: [635, 240, 19],
        triangle: [635, 168, 19], square: [599, 204, 19],
        up: [265, 175, 14], right: [294, 204, 14],
        down: [265, 233, 14], left: [236, 204, 14],
        ls: [359, 264, 39], rs: [541, 264, 39],
        create: [316, 141, 13], options: [584, 141, 13],
        ps: [450, 268, 18], mute: [450, 298, 13],
        padleft: [390, 147, 18], touch: [450, 147, 18], padright: [510, 147, 18],
      };
  const output = {
    size: [620, 460], scale: 1, top: 0,
    circle: [533, 180, 21], cross: [490, 223, 21],
    triangle: [490, 137, 21], square: [447, 180, 21],
    up: [211, 241, 15], right: [245, 275, 15],
    down: [211, 309, 15], left: [177, 275, 15],
    ls: [125, 188, 45], rs: [407, 275, 45],
    create: [218, 141, 15], options: [403, 141, 15],
    ps: [365, 201, 20], touch: [255, 201, 17],
    c: [310, 254], gl: [112, 363], gr: [508, 363],
  };
  const mapSize = output.size;
  const left = (art) => (mapSize[0] - art.size[0] * art.scale) / 2;
  const percent = (v, i) => (100 * v / mapSize[i]) + "%";
  function mount(board, side) {
    const art = side === "ds" ? source : output;
    board.style.setProperty("--art-x", percent(left(art), 0));
    board.style.setProperty("--art-y", percent(art.top, 1));
    board.style.setProperty("--art-w", percent(art.size[0] * art.scale, 0));
    board.style.setProperty("--art-h", percent(art.size[1] * art.scale, 1));
    board.classList.toggle("photo", side === "ds" && photo);
  }
  function position(side, key) {
    const art = side === "pro" ? output : source;
    if (side === "hero") return art[key];
    // Shoulder controls use labels above the artwork in both map views.
    if (/^[lr][12]$/.test(key)) {
      const x = side === "pro" ? 125 : photo ? 132 : 128;
      return [key[0] === "l" ? x : mapSize[0] - x, key[1] === "1" ? 85 : 31];
    }
    if (!art[key]) return null;
    const [x, y, r = 0] = art[key];
    return [left(art) + x * art.scale, art.top + y * art.scale, r * art.scale];
  }
  return { mount, position, percent, mapSize, sourceSize: source.size };
})();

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
  const stick = t("Move to steer. Press down to click the stick.", "Pohyb i stisk páčky se přenášejí.");
  const entries = [
    [
      "circle",
      "○",
      "A",
      t("Circle", "Kolečko"),
      "A",
      t("Confirm in the console menus.", "Potvrzení v nabídce konzole."),
    ],
    [
      "cross",
      "×",
      "B",
      t("Cross", "Křížek"),
      "B",
      t("Go back in the console menus.", "Návrat v nabídce konzole."),
    ],
    [
      "triangle",
      "△",
      "X",
      t("Triangle", "Trojúhelník"),
      "X",
      t("The top button in both layouts.", "Horní tlačítko na obou ovladačích."),
    ],
    [
      "square",
      "□",
      "Y",
      t("Square", "Čtverec"),
      "Y",
      t("The left button in both layouts.", "Levé tlačítko v obou skupinách."),
    ],
    [
      "l1",
      "L1",
      "L",
      "L1",
      "L",
      t("Left shoulder button.", "Levé horní tlačítko."),
    ],
    [
      "r1",
      "R1",
      "R",
      "R1",
      "R",
      t("Right shoulder button.", "Pravé horní tlačítko."),
    ],
    ["l2", "L2", "ZL", "L2", "ZL", digital],
    ["r2", "R2", "ZR", "R2", "ZR", digital],
    [
      "create",
      "Create",
      "−",
      "Create",
      t("Minus", "Mínus"),
      t("The small button left of the touchpad.", "Malé tlačítko vlevo od touchpadu."),
    ],
    [
      "options",
      "Options",
      "+",
      "Options",
      t("Plus", "Plus"),
      t("The small button right of the touchpad.", "Malé tlačítko vpravo od touchpadu."),
    ],
    [
      "ps",
      "PS",
      "HOME",
      "PS",
      "HOME",
      t("Open the console home menu.", "Otevře hlavní nabídku konzole."),
    ],
    [
      "touch",
      "Touchpad",
      "Capture",
      "Touchpad",
      "Capture",
      t(
        "Click the center third of the touchpad to take a screenshot.",
        "Stiskni prostřední třetinu touchpadu pro snímek obrazovky.",
      ),
    ],
    [
      "ls",
      "L3",
      "L",
      t("Left stick", "Levá páčka"),
      t("Left stick", "Levá páčka"),
      stick,
    ],
    [
      "rs",
      "R3",
      "R",
      t("Right stick", "Pravá páčka"),
      t("Right stick", "Pravá páčka"),
      stick,
    ],
    [
      "mute",
      t("Mute", "Mikrofon"),
      "Relay",
      t("Mute", "Mikrofon"),
      "Relay",
      t(
        "Tap to cycle triggers. Hold for 2 s to disconnect.",
        "Krátce přepne profil spouští. Podržením 2 s se odpojíš.",
      ),
    ],
  ].map(([id, source, target, from, to, tip], i) => ({
    id,
    source,
    target,
    from,
    to,
    pro: !!padArt.position("pro", id),
    tip,
    group: i >= 11 ? 3 : Math.floor(i / 4),
  }));

  groups.push("D-pad", t("Stick directions", "Směry páček"));
  for (let i = 0; i < 4; i++) {
    const id = layout.keys[15 + i],
      name = layout.names[15 + i];
    entries.push({
      id,
      source: name,
      target: name,
      from: "D-pad " + name,
      to: name,
      group: 4,
      pro: true,
      tip: "D-pad " + name,
    });
  }
  for (let i = 21; i < 29; i++) {
    const id = layout.keys[i];
    entries.push({
      id,
      source: id,
      target: id,
      from: layout.src[i],
      to: id,
      group: 5,
      tip: layout.src[i],
    });
  }
  const arrow =
    '<svg class="map-arrow" viewBox="0 0 24 24" aria-hidden="true"><use href="/icons.svg#arrow-right"/></svg>';
  const labels = ["DualSense", pro2.enabled ? "Switch 2 Pro" : "Switch Pro"];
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
        <button data-side="pro" aria-pressed="false">${labels[1]}</button>
      </div>
      ${diagram("ds")}
      <div class="map-pair" role="status" aria-atomic="true"></div>
      ${diagram("pro")}
    </article>
    <div class="map-zones"><b>Touchpad</b><a href="#map" data-edit-map="19">${t("Edit shortcuts", "Upravit zkratky")}</a></div>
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
    const output = !!node.closest(".pro") || node.dataset.side === "pro";
    function resolve() {
      if (!output) return entry;
      return [chosen, ...entries, ...zones].find((e) => e.proKey === entry.id);
    }
    node.dataset.key = entry.id;
    const keyName =
      entry.id === "ls" || entry.id === "rs" ? entry.source + " · " + entry.from : entry.from;
    node.setAttribute("aria-label", keyName + " → " + entry.to);
    node.addEventListener("click", () => {
      if (layout.editing) {
        if (output) layout.bind(entry.extra ?? layout.keys.indexOf(entry.id));
        else layout.select(layout.keys.indexOf(entry.id));
        return;
      }
      const mapped = resolve();
      if (!mapped) {
        readout.textContent = t("Unassigned", "Nepřiřazeno");
        shown = null;
        return;
      }
      if (pro2.enabled && !output) pro2.probe(layout.keys.indexOf(mapped.id));
      chosen = mapped;
      if (!mapped.proKey) selectSide("ds");
      show(mapped);
      if (node.classList.contains("map-row") && stage.getBoundingClientRect().top < 0) {
        stage.scrollIntoView({
          block: "start",
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
        });
      }
    });
    node.addEventListener("pointerenter", (e) => {
      if (!layout.editing && e.pointerType === "mouse" && resolve()) show(resolve());
    });
    node.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse") show(chosen);
    });
    node.addEventListener("focus", () => {
      if (!layout.editing && node.matches(":focus-visible") && resolve()) show(resolve());
    });
    node.addEventListener("blur", () => show(chosen));
    controls.push([node, entry]);
  }
  const additional = pro2.enabled ? pro2.extra.map((id,i)=>({
    id, extra: 28 + i,
    target:id.toUpperCase(),from:id.toUpperCase(),to:id.toUpperCase()
  })) : [];
  for (const side of ["ds", "pro"]) {
    const board = view.querySelector("." + side + " .map-pad");
    padArt.mount(board, side);
    for (const entry of side === "ds" ? [...entries, ...zones] : [...entries, ...additional]) {
      const point = padArt.position(side, entry.id);
      if (!point) continue;
      const [x, y] = point;
      const hit = document.createElement("button");
      hit.className = entry.extra ? "map-hit pro2-key" : "map-hit";
      hit.dataset.side = side;
      if (entry.group === 4) hit.classList.add("direction");
      hit.style.left = padArt.percent(x, 0);
      hit.style.top = padArt.percent(y, 1);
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
  const all = [...entries, ...zones];
  const initialTips = new Map(all.map((e) => [e.id, e.tip]));
  document.addEventListener("layout-change", ({ detail: { values, selected } }) => {
    for (const entry of all) {
      const index = layout.keys.indexOf(entry.id),
        n = values[index];
      entry.target = entry.to = layout.names[n];
      entry.proKey = layout.destination(n);
      entry.tip = initialTips.get(layout.keys[n]) || layout.names[n];
      if (n === 0) entry.tip = t("Take a screenshot.", "Pořídí snímek obrazovky.");
      if (n === 14) entry.tip = t("This control is disabled.", "Tento vstup je vypnutý.");
      if (n === 19) entry.tip = initialTips.get("mute");
      if (n >= 20 && n < 28) entry.tip = layout.src[n + 1];
      if (n === 28) entry.tip = t("GameChat button", "Tlačítko GameChat");
      if (n === 29 || n === 30) entry.tip = t("Rear button", "Zadní tlačítko");
      if (entry.group === 5) entry.tip = entry.from;
      for (const [node, key] of controls) {
        if (key !== entry) continue;
        if (node.dataset.side === "pro") {
          node.setAttribute("aria-label", layout.names[index]);
          continue;
        }
        node.setAttribute("aria-label", entry.from + " → " + entry.to);
        const title = node.querySelector("strong");
        if (title) title.textContent = entry.target;
        const cap = node.querySelector("b");
        if (cap && node.classList.contains("map-hit")) {
          cap.dataset.alt = n === 0 ? "◉" : n === 14 ? "–" : entry.target;
          cap.classList.toggle("compact", cap.dataset.alt.length > 2);
        }
        node.classList.toggle("custom", n !== layout.defaults[index]);
      }
    }
    if (selected) chosen = all.find((e) => e.id === selected) || chosen;
    shown = null;
    show(chosen);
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
        String(
          button.dataset.side === "pro"
            ? key.id === entry.proKey
            : key === entry ||
                (entry.group === 5 &&
                  key.id === (entry.id.startsWith("L") ? "ls" : "rs") &&
                  button.classList.contains("map-hit")),
        ),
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
    stage.classList.toggle("local-key", !entry.proKey);
  }
  stage.addEventListener("probe-input", ({detail}) => {
    const entry = all.find((item) => item.id === detail);
    if (!entry || layout.editing) return;
    chosen = entry;
    show(chosen);
  });
  stage.addEventListener("relay-press", ({ detail }) => {
    if (layout.editing) return;
    const entry = entries.find((e) => e.id === detail) || zones.find((e) => e.id === detail);
    show(entry || chosen);
  });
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
  layout.mount();
  pro2.mount();
  show(chosen);
})();
