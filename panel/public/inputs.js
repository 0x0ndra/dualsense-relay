// Display only. The controller and the game do not depend on this page.
const padPreview = (() => {
  const cs = document.documentElement.lang === "cs";
  const hero = document.querySelector(".hero");
  const map = document.querySelector(".map-stage");
  const radio = document.querySelector("#radio").parentElement;
  const hat = [1, 3, 2, 6, 4, 12, 8, 9];
  const directions = ["up", "right", "down", "left"];
  const keys = [
    "square",
    "cross",
    "circle",
    "triangle",
    "l1",
    "r1",
    "l2",
    "r2",
    "create",
    "options",
    "ls",
    "rs",
    "ps",
    "touch",
    "mute",
  ];
  let enabled = true,
    online = false,
    player = 1,
    settings = {},
    tuning,
    streaming,
    retry,
    watchdog;
  let triggers = [false, false],
    fresh = false;

  function toggle(parent) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "input-toggle";
    b.hidden = true;
    parent.append(b);
    b.onclick = () => {
      enabled = !enabled;
      sync();
    };
    return b;
  }
  const header = document.querySelector(".map-head h1");
  const controls = [toggle(hero.querySelector(".bottom")), toggle(header)];
  radio.after(controls[0]);
  function badge() {
    layout.receiving(fresh);
    radio.hidden = online;
    for (const b of controls) {
      b.hidden = !online;
      b.setAttribute("aria-pressed", String(enabled));
      b.title = enabled
        ? cs
          ? "Pozastavit náhled"
          : "Pause preview"
        : cs
          ? "Spustit náhled"
          : "Resume preview";
      b.textContent = !enabled
        ? cs
          ? "Spustit náhled"
          : "Show inputs"
        : fresh
          ? cs
            ? "Vstupy živě"
            : "Live inputs"
          : cs
            ? "Čekám na vstupy"
            : "Awaiting inputs";
      b.classList.toggle("receiving", fresh);
    }
  }

  function drawing(side) {
    const main = side === "hero",
      pro = side === "pro";
    const host = main ? hero : map.querySelector("." + side + " .map-pad");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "pad-overlay " + (main ? "pad" : "diagram"));
    svg.setAttribute("aria-hidden", "true");
    const size = main ? padArt.sourceSize : padArt.mapSize;
    svg.setAttribute("viewBox", "0 0 " + size.join(" "));
    svg.setAttribute("preserveAspectRatio", main ? "xMidYMid meet" : "none");
    const point = (key) => padArt.position(side, key);
    const sticks = [point("ls"), point("rs")];
    let art =
      '<defs><radialGradient id="rubber-' +
      side +
      '" cx=".4" cy=".35" r=".72"><stop stop-color="#42464e"/><stop offset=".76" stop-color="#202328"/><stop offset="1" stop-color="#090a0d"/></radialGradient></defs>';
    const symbols = pro
      ? { triangle: "X", circle: "A", cross: "B", square: "Y" }
      : { triangle: "M0 -10 L11 8 H-11 Z", circle: "M10 0a10 10 0 1 1-20 0a10 10 0 1 1 20 0",
          cross: "M-8 -8L8 8M-8 8L8 -8", square: "M-8 -8H8V8H-8Z" };
    for (const id of [...Object.keys(symbols), ...directions, "create", "options", "ps", "touch",
      ...(pro ? [] : ["mute", "padleft", "padright"])]) {
      const [x, y, r] = point(id);
      art += `<g class="input-light" data-press="${id}" transform="translate(${x} ${y}) scale(${r / 20})">`;
      if (id === "mute")
        art += '<rect x="-21" y="-6" width="42" height="12" rx="6"/>';
      else if (!pro && (id === "create" || id === "options"))
        art += `<rect x="-11" y="-21" width="22" height="42" rx="11" transform="rotate(${id === "create" ? -15 : 15})"/>`;
      else art += '<circle r="20"/>';
      if (symbols[id]) art += pro
        ? `<text y="8.2" font-size="25">${symbols[id]}</text>`
        : `<path d="${symbols[id]}" fill="none" stroke="#102333" stroke-width="2.7" stroke-linejoin="round" stroke-linecap="round"/>`;
      if (directions.includes(id))
        art += `<path d="M0 -10L10 6H-10Z" fill="#102333" stroke="none" transform="rotate(${directions.indexOf(id) * 90})"/>`;
      art += "</g>";
    }
    for (const [i, [x, y, radius]] of sticks.entries()) {
      const key = i ? "rs" : "ls";
      art +=
        '<g class="input-stick" data-stick="' +
        key +
        '" transform="translate(' +
        x +
        " " +
        y +
        ')">' +
        '<circle r="' +
        (radius + 4) +
        '" fill="#12151b" stroke="#080a0e" stroke-width="3"/>' +
        '<g class="stick-cap"><circle r="' +
        (radius - 1) +
        '" fill="url(#rubber-' +
        side +
        ')" stroke="currentColor" stroke-width="3"/>' +
        '<circle r="' +
        (radius - 8) +
        '" fill="none" stroke="#fff3" stroke-width="2" stroke-dasharray="2 3"/>' +
        '<circle class="input-light" r="' +
        (radius - 8) +
        '" data-press="' +
        key +
        '"/></g></g>';
    }
    if (main) {
      const meters = document.createElement("div");
      meters.className = "pressure";
      meters.setAttribute("aria-hidden", "true");
      for (const side of ["L", "R"]) {
        meters.innerHTML += "<div><b>" + side + "1</b><b>" + side + "2</b><i><em></em></i></div>";
      }
      host.append(meters);
    }
    svg.innerHTML = art;

    svg.style.display = "none";
    host.append(svg);
    const lights = [...svg.querySelectorAll("[data-press]")];
    const caps = [...svg.querySelectorAll(".input-stick")].map((node) => [
      node,
      node.querySelector(".stick-cap"),
    ]);
    const bars = [...host.querySelectorAll(".pressure em")];
    const shoulderLabels = [...host.querySelectorAll(".pressure b")];
    const buttons = [...host.querySelectorAll(".map-hit")];
    let last = "";
    return (v, down, visible) => {
      if (!visible) {
        svg.style.display = "none";
        if (last) buttons.forEach((b) => b.classList.remove("input-down"));
        last = "";
        return;
      }
      svg.style.display = "block";
      const signature = [...down].join(".") + ":";
      if (signature !== last) {
        for (const node of lights) node.classList.toggle("lit", down.has(node.dataset.press));
        for (const b of buttons) b.classList.toggle("input-down", down.has(b.dataset.key));
        shoulderLabels.forEach((n, i) =>
          n.classList.toggle("lit", down.has(["l1", "l2", "r1", "r2"][i])),
        );
        last = signature;
      }
      for (let i = 0; i < 2; i++) {
        const [node, cap] = caps[i],
          scale = sticks[i][2] * 0.59;
        const axis = (a) =>
          Math.abs(a - 128) < (pro ? (pro2.enabled ? 1 : settings.DS_DEADZONE || 8) : 4) ? 0 : (a - 128) / 128;
        const dx = axis(v[2 * i]),
          dy = axis(v[2 * i + 1]);
        const ratio = scale / Math.max(1, Math.hypot(dx, dy));
        node.classList.toggle("moving", !!(dx || dy || down.has(node.dataset.stick)));
        cap.setAttribute(
          "transform",
          "translate(" + (dx * ratio).toFixed(1) + " " + (dy * ratio).toFixed(1) + ")",
        );
        if (main) bars[i].style.transform = "scaleX(" + v[4 + i] / 255 + ")";
      }
    };
  }
  const home = drawing("hero"),
    ds = drawing("ds"),
    pro = drawing("pro");
  const held = new Map();
  let release, lastFrame, focusKey;
  function focusMap(key) {
    if (focusKey === key) return;
    focusKey = key;
    map.dispatchEvent(new CustomEvent("relay-press", { detail: key }));
  }
  function paint(v) {
    const bits = (v[6] >> 4) | (v[7] << 4) | (v[8] << 12);
    const down = new Set(keys.filter((_, i) => bits & (1 << i)));
    directions.forEach((id, i) => {
      if ((hat[v[6] & 15] || 0) & (1 << i)) down.add(id);
    });
    if (down.has("touch") && v[9]) {
      down.delete("touch");
      down.add(v[9] < 0 ? "padleft" : "padright");
    }
    const sources = new Set(down);

    for (let i = 0; i < 2; i++) {
      const key = i ? "r2" : "l2",
        on = Math.ceil((settings.DS_TRIGGER_POINT * 255) / 100);
      if (v[4 + i] > 0) down.add(key);
      if (on) {
        const off = on > 10 ? on - 10 : Math.ceil(on / 2);
        triggers[i] = v[4 + i] >= (triggers[i] ? off : on);
        if (triggers[i]) sources.add(key);
        else sources.delete(key);
      }
    }
    if (padTuning.visible) {
      padTuning.preview(v, sources);
      return;
    }
    const local = layout.translate(sources, pro2.enabled ? padTuning.center(v, tuning) : v);
    if (pro2.enabled && layout.editing && tuning) {
      local.sticks = local.sticks.map((value, i) => {
        const extent = value < 128 ? -128 : 127;
        return 128 + Math.round(extent * padTuning.response((value - 128)/extent, i >> 1, tuning, Math.abs(extent)));
      });
    }
    const { buttons: translated, sticks } = pro2.enabled && !layout.editing
      ? pro2.live(v.slice(10)) : local;
    // Keep very short taps visible for a few display frames, without delaying presses.
    const now = performance.now();
    let next = Infinity;
    for (const [prefix, set] of [
      ["d", down],
      ["s", translated],
    ]) {
      for (const key of set) if (!held.has(prefix + key)) held.set(prefix + key, now + 68);
      for (const [id, until] of held) {
        if (!id.startsWith(prefix) || set.has(id.slice(1))) continue;
        if (until <= now) held.delete(id);
        else {
          set.add(id.slice(1));
          next = Math.min(next, until - now);
        }
      }
    }
    clearTimeout(release);
    if (isFinite(next)) release = setTimeout(() => paint(lastFrame), Math.ceil(next));
    const onMap = !document.getElementById("map").hidden;
    let focus = [...down][0];
    if (!focus) {
      const delta = v.slice(0, 4).map((n) => n - 128);
      const biggest = Math.max(...delta.map(Math.abs));
      const i = delta.findIndex((d) => Math.abs(d) === biggest);
      const dir = i % 2 ? (delta[i] < 0 ? 0 : 2) : delta[i] < 0 ? 3 : 1;
      focus = biggest > 19 ? layout.keys[21 + 4 * Math.floor(i / 2) + dir] : null;
    }
    focusMap(onMap ? focus : null);
    home(v, down, !onMap);
    ds(v, down, onMap);
    pro(sticks, translated, onMap);
  }
  function reset() {
    clearTimeout(release);
    clearTimeout(watchdog);
    triggers = [false, false];
    held.clear();
    lastFrame = null;
    padTuning.preview(null);
    home(null, null, false);
    ds(null, null, false);
    pro(null, null, false);
    focusMap(null);
    if (pro2.enabled && fresh) pro2.reset();
    map.classList.remove("monitoring");
    fresh = false;
    badge();
  }
  function wanted() {
    return (
      online &&
      enabled &&
      !document.hidden &&
      (!hero.closest("section").hidden || !document.getElementById("map").hidden || padTuning.visible)
    );
  }
  async function connect() {
    const ctrl = new AbortController();
    streaming = ctrl;
    const arm = (ms) => {
      clearTimeout(watchdog);
      watchdog = setTimeout(() => ctrl.abort(), ms);
    };
    arm(3500);
    try {
      const response = await fetch("/api", {
        method: "POST",
        headers: { "X-Relay": "1", "Content-Type": "application/json" },
        body: JSON.stringify({ action: "inputs", slot: radioPanel.slot, preview: pro2.enabled, player }),
        signal: ctrl.signal,
        cache: "no-store",
      });
      if (!response.ok || !response.headers.get("content-type")?.startsWith("text/event-stream")) return;
      const reader = response.body.getReader(),
        decoder = new TextDecoder();
      let pending = "";
      while (!ctrl.signal.aborted) {
        const { done, value } = await reader.read();
        if (done || ctrl.signal.aborted) break;
        const lines = (pending + decoder.decode(value, { stream: true })).split("\n");
        pending = lines.pop();
        if (pending.length > 256) break;
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const v = JSON.parse(line.slice(6));
          if (!Array.isArray(v) || v.length !== (pro2.enabled ? 20 : 10) || !v.every(Number.isInteger)) continue;
          arm(650);
          if (!fresh) {
            fresh = true;
            badge();
            map.classList.add("monitoring");
          }
          lastFrame = v;
          paint(v);
        }
      }
    } catch {
      /* The ordinary status poll remains available during reconnect. */
    } finally {
      ctrl.abort();
      if (streaming === ctrl) {
        streaming = null;
        reset();
        if (wanted())
          retry = setTimeout(() => {
            retry = null;
            sync();
          }, 750);
      }
    }
  }
  function stop() {
    clearTimeout(retry);
    retry = null;
    streaming?.abort();
    streaming = null;
    reset();
  }
  function sync() {
    if (!wanted()) return stop();
    badge();
    if (!streaming && !retry) connect();
    else if (lastFrame) paint(lastFrame);
  }
  document.addEventListener("visibilitychange", sync);
  window.addEventListener("hashchange", () => setTimeout(sync, 0));
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", sync);
  return {
    update(s) {
      if (player !== (s.player || 1)) {
        stop();
        player = s.player || 1;
      }
      online = !!((s.active || s.pro2?.testRunning) && s.padUp && !s.paused);
      settings = s.settings;
      tuning = s.padProfile?.tuning;
      sync();
    },
  };
})();
