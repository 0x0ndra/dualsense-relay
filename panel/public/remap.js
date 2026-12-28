// The numeric order is shared with ds-wire.c. A source resolves exactly once.
const layout = (() => {
  const testing = typeof pro2 !== "undefined" && pro2.enabled;
  const cs = document.documentElement.lang === "cs";
  const t = (en, cz) => (cs ? cz : en);
  const arrows = ["↑", "→", "↓", "←"];
  const directions = ["up", "right", "down", "left"];
  const axes = ["L", "R"].flatMap((side) => arrows.map((d) => side + " " + d));
  const names = [
    "Capture",
    "L3",
    "R3",
    "−",
    "+",
    "L",
    "R",
    "ZL",
    "ZR",
    "A",
    "B",
    "X",
    "Y",
    "HOME",
    t("Off", "Vypnuto"),
    ...arrows,
    "Relay",
    ...axes,
    ...(testing ? ["C","GL","GR"] : []),
  ];
  const keys = [
    "touch",
    "ls",
    "rs",
    "create",
    "options",
    "l1",
    "r1",
    "l2",
    "r2",
    "circle",
    "cross",
    "triangle",
    "square",
    "ps",
    "mute",
    ...directions,
    "padleft",
    "padright",
    ...axes,
  ];
  const src = [
    t("Touchpad · center", "Touchpad · střed"),
    "L3",
    "R3",
    "Create",
    "Options",
    "L1",
    "R1",
    "L2",
    "R2",
    "○  " + t("Circle", "Kolečko"),
    "×  " + t("Cross", "Křížek"),
    "△  " + t("Triangle", "Trojúhelník"),
    "□  " + t("Square", "Čtverec"),
    "PS",
    t("Mute", "Mikrofon"),
    ...arrows.map((d) => "D-pad " + d),
    t("Touchpad · left", "Touchpad · vlevo"),
    t("Touchpad · right", "Touchpad · vpravo"),
    ...axes.map(
      (a, i) =>
        (i < 4 ? t("Left stick", "Levá páčka") : t("Right stick", "Pravá páčka")) + " " + a.slice(-1),
    ),
  ];
  const defaults = [
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 19, 15, 16, 17, 18, 1, 2, 20, 21, 22, 23, 24, 25, 26,
    27,
  ];
  if (testing) {
    defaults[0] = 28;
    defaults[19] = 29;
    defaults[20] = 30;
  }
  const destination = (n) => n >= 28 ? pro2.extra[n - 28] : (n === 14 || n === 19 ? null : n >= 24 ? "rs" : n >= 20 ? "ls" : keys[n]);
  const order = [
    9, 10, 11, 12, 5, 6, 7, 8, 15, 16, 17, 18, 1, 2, 3, 4, 13, 19, 0, 20, 14, 21, 22, 23, 24, 25, 26, 27,
    28,
  ];
  let available = false,
    version = 0,
    active = defaults.slice(),
    base,
    profile,
    editingProfile,
    draft,
    source = 10,
    pending = false,
    ready = false,
    learn = false,
    seen = new Set();
  let view,
    editor,
    bar,
    open,
    selector,
    note,
    listen,
    targets,
    apply,
    reset,
    undo,
    status,
    last = "";
  const eq = (a, b) => a.join() === b.join();
  const current = () => draft || active;
  function refresh() {
    if (!view) return;
    const values = current();
    const sig = values.join() + "/" + (draft ? source : "read");
    if (sig !== last) {
      last = sig;
      document.dispatchEvent(
        new CustomEvent("layout-change", { detail: { values, selected: draft ? keys[source] : null } }),
      );
    }
    const changes = active.filter((v, i) => v !== defaults[i]).length;
    status.textContent = changes
      ? t("Custom layout", "Vlastní rozložení") + " · " + changes
      : t("Default layout", "Výchozí rozložení");
    const local = active.indexOf(19);
    const gesture = document.querySelector("#relay-gesture");
    if (gesture)
      gesture.textContent =
        local < 0 ? t("Relay shortcut disabled", "Zkratka Relay je vypnutá") : "Relay · " + src[local];
    open.disabled = !ready;
    if (!draft) return;
    selector.value = source;
    const target = values[source];
    const changed = values.filter((v, i) => v !== base[i]).length;
    const conflict = !ready || editingProfile !== profile || !eq(active, base);
    for (const b of targets) b.setAttribute("aria-pressed", String(+b.value === target));
    editor.querySelector(".layout-count").textContent = changed
      ? t("Unsaved", "Neuloženo") + " · " + changed
      : t("No changes", "Beze změn");
    listen.disabled = !available;
    listen.title = available
      ? ""
      : t("Connect the controller and turn on live inputs.", "Připoj ovladač a zapni živý náhled.");
    listen.setAttribute("aria-pressed", String(learn));
    listen.textContent = learn
      ? t("Press a control…", "Stiskni tlačítko…")
      : t("Detect input", "Načíst stisk");
    reset.disabled = eq(values, defaults);
    undo.disabled = target === defaults[source];
    apply.disabled = pending || !changed || conflict;
    note.textContent = !ready || editingProfile !== profile
      ? t("Controller changed. Cancel and select it again.", "Ovladač se změnil. Zruš úpravy a vyber ho znovu.")
      : conflict
      ? t(
          "Another device saved changes. Cancel to reload.",
          "Rozložení změnilo jiné zařízení. Zruš úpravy a načti ho znovu.",
        )
      : learn
        ? t(
            "Press a button or tilt a stick. Input also goes to the game.",
            "Stiskni tlačítko nebo vychyl páčku. Vstup dostane i hra.",
          )
        : target === 19
          ? t(
              "Tap to change trigger profile. Hold for 2 s to disconnect.",
              "Stisk přepne profil spouští. Podržení na 2 s odpojí ovladač.",
            )
          : target === 14
            ? t("This input will do nothing.", "Tenhle vstup nebude mít žádnou funkci.")
            : source >= 21 && (target < 20 || target >= 28)
              ? t("The button activates at half travel.", "Tlačítko sepne při polovičním vychýlení.")
              : target >= 20 && target < 28 && source < 21
                ? t("A press moves the stick all the way.", "Stisk vychýlí páčku až na doraz.")
                : profile ? t("Save to change only the selected DualSense.", "Změny se uloží jen pro vybraný DualSense.")
                : testing ? t("Saved separately for local tests.", "Ukládá se zvlášť pro místní testy.") : t(
                    "Select either drawing or use the controls here. Save to apply in game.",
                    "Vybírej na obrázcích nebo tady. Ve hře se změny projeví po uložení.",
                  );
  }
  function select(index) {
    if (index < 0 || pending) return;
    source = index;
    learn = false;
    refresh();
  }
  function bind(n) {
    if (!draft || pending || n < 0) return;
    draft[source] = n;
    learn = false;
    refresh();
  }
  function edit(index = 10) {
    if (!ready || pending) return;
    if (!draft) {
      editingProfile = profile;
      base = active.slice();
      draft = base.slice();
    }
    view.classList.add("editing");
    bar.hidden = true;
    editor.hidden = false;
    select(index);
  }
  function close() {
    draft = null;
    learn = false;
    view.classList.remove("editing");
    bar.hidden = false;
    editor.hidden = true;
    refresh();
  }
  function mount() {
    view = document.getElementById("map");
    const stage = view.querySelector(".map-stage");
    bar = document.createElement("div");
    bar.className = "layout-bar";
    bar.innerHTML =
      '<span></span><small id="relay-gesture"></small><button class="primary" disabled>' +
      t("Remap buttons", "Přemapovat tlačítka") +
      "</button>";
    stage.before(bar);
    open = bar.querySelector("button");
    status = bar.querySelector("span");
    open.onclick = () => {
      const index = keys.indexOf(view.querySelector(".ds [aria-pressed=true]")?.dataset.key);
      edit(index < 0 ? 10 : index);
      stage.scrollIntoView({ block: "start", behavior: "instant" });
    };
    editor = document.createElement("article");
    editor.className = "layout-editor";
    editor.hidden = true;
    stage.after(editor);
    const groups = [
      [t("Buttons", "Tlačítka"), [9, 10, 11, 12, 5, 6, 7, 8]],
      ["D-pad", [15, 16, 17, 18]],
      [t("System", "Systém"), [3, 4, 13, 0, 1, 2, 19, 14, ...(testing ? [28, 29, 30] : [])]],
      [t("Sticks", "Páčky"), [20, 21, 22, 23, 24, 25, 26, 27]],
    ];
    editor.innerHTML = `
      <div class="layout-source">
        <label><span>DualSense</span><select>${order.map((i) => '<option value="' + i + '">' + src[i] + "</option>").join("")}</select></label>
        <button class="detect"></button>
        <button class="undo">${t("Reset input", "Vrátit tlačítko")}</button>
        <span class="layout-count"></span>
      </div>
      <div class="layout-grid">${groups.map(([label, ids]) => "<div><h3>" + label + "</h3><div>" + ids.map((i) => '<button value="' + i + '">' + names[i] + "</button>").join("") + "</div></div>").join("")}</div>
      <p role="status"></p>
      <div class="layout-actions">
        <button class="swap">${t("Swap A/B and X/Y", "Prohodit A/B a X/Y")}</button>
        <button class="swapsticks">${t("Swap sticks", "Prohodit páčky")}</button>
        <button class="reset">${t("Defaults", "Výchozí")}</button>
        <button class="cancel">${t("Cancel", "Zrušit")}</button>
        <button class="primary apply">${t("Save layout", "Uložit rozložení")}</button>
      </div>`;
    const q = (s) => editor.querySelector(s);
    selector = q("select");
    selector.onchange = () => select(+selector.value);
    note = q("p");
    listen = q(".detect");
    listen.onclick = () => {
      learn = !learn;
      refresh();
    };
    targets = editor.querySelectorAll(".layout-grid button");
    targets.forEach((b) => (b.onclick = () => bind(+b.value)));
    const swap = (pairs) => {
      for (const [a, b] of pairs) [draft[a], draft[b]] = [draft[b], draft[a]];
      learn = false;
      refresh();
    };
    q(".swap").onclick = () =>
      swap([
        [9, 10],
        [11, 12],
      ]);
    q(".swapsticks").onclick = () =>
      swap([
        [1, 2],
        [21, 25],
        [22, 26],
        [23, 27],
        [24, 28],
      ]);
    undo = q(".undo");
    undo.onclick = () => bind(defaults[source]);
    reset = q(".reset");
    reset.onclick = () => {
      draft = defaults.slice();
      learn = false;
      refresh();
    };
    q(".cancel").onclick = close;
    apply = q(".apply");
    apply.onclick = async () => {
      if (pending || !draft || !ready || editingProfile !== profile || !eq(base, active)) return;
      pending = true;
      learn = false;
      editor.inert = true;
      refresh();
      try {
        const req = { action: testing ? "pro2Map" : "remap", mapping: draft, base };
        if (profile) req.mac = profile;
        const r = await request(req);
        if (!eq(r.mapping, draft)) throw Error(t("Save not confirmed.", "Uložení se nepotvrdilo."));
        version++;
        active = r.mapping;
        if (editingProfile) {
          const pad = state.players?.find(p => state.pads[p.index] === editingProfile);
          if (pad) {
            pad.mapping = active;
            pad.applied = false;
          }
        } else if (testing) state.pro2.mapping = active;
        else state.mapping = active;
        close();
        toast(t("Layout saved", "Rozložení uloženo"));
      } catch (e) {
        toast(e.message);
      } finally {
        pending = false;
        editor.inert = false;
        refresh();
        poll();
      }
    };
    document.querySelectorAll("[data-edit-map]").forEach(
      (b) =>
        (b.onclick = () => {
          if (!testing && state?.route === "native" && b.closest(".pad-options")) {
            if (dirty || saving || livePanel.pending || draft || padTuning.locked)
              return toast(t("Save or discard changes first.", "Nejdřív ulož nebo zruš změny."));
            const url = new URL(location.href);
            url.searchParams.set("preview", "pro2");
            url.searchParams.set("view", state.player || 1);
            url.searchParams.set("edit", "touch");
            url.hash = "map";
            location.assign(url);
            return;
          }
          location.hash = "map";
          edit(+b.dataset.editMap);
          requestAnimationFrame(() => editor.scrollIntoView({ block: "nearest" }));
        }),
    );
    window.addEventListener("hashchange", () => {
      learn = false;
      refresh();
    });
    window.addEventListener("beforeunload", (e) => {
      if (draft && !eq(base, draft)) {
        e.preventDefault();
        e.returnValue = true;
      }
    });
    refresh();
  }
  function update(s) {
    if (pending) return;
    const native = testing && s.route === "native";
    profile = native && s.padProfile ? s.pads[s.padProfile.index] : null;
    if (testing) {
      s = { ...s, mapping: native ? (profile && s.padProfile.mapping) : s.pro2?.mapping };
      if (editor) editor.querySelector(".layout-source label span").textContent =
        profile ? "DualSense " + s.player : "DualSense";
    }
    ready = Array.isArray(s.mapping) && s.mapping.length === 29;
    active = ready ? s.mapping : defaults.slice();
    if (!ready && !testing) {
      active[19] = s.settings.DS_PAD_LEFT ?? 1;
      active[20] = s.settings.DS_PAD_RIGHT ?? 2;
    }
    if (view) {
      const touch = document.querySelectorAll(".pad-surface strong");
      const map = s.route === "native" ? s.padProfile?.mapping : active;
      [19, 0, 20].forEach((id, i) => {
        const target = map?.[id];
        if (touch[i]) touch[i].textContent = names[target] ?? ["C", "GL", "GR"][target - 28] ?? "–";
      });
      if (profile && ready && new URL(location.href).searchParams.get("edit") === "touch") {
        const url = new URL(location.href);
        url.searchParams.delete("edit");
        history.replaceState(null, "", url);
        edit(19);
        requestAnimationFrame(() => editor.scrollIntoView({ block: "nearest" }));
      }
    }
    refresh();
  }
  function translate(down, v, previewMap) {
    const map = previewMap || current(),
      levels = Array(31).fill(0),
      pressed = new Set(down);
    for (const key of down) {
      const index = keys.indexOf(key);
      if (index !== -1) levels[map[index]] = 128;
    }
    for (let i = 0; i < 4; i++) {
      const delta = v[i] - 128,
        n = Math.abs(delta);
      const dir = i % 2 ? (delta < 0 ? 0 : 2) : delta < 0 ? 3 : 1;
      const from = 21 + 4 * Math.floor(i / 2) + dir;
      levels[map[from]] = Math.max(levels[map[from]], n);
      if (n >= 64) pressed.add(keys[from]);
    }
    if (!previewMap && learn && draft && !view.hidden) {
      const key = [...pressed].find((k) => !seen.has(k));
      if (key) select(keys.indexOf(key));
    }
    if (!previewMap) seen = pressed;
    const buttons = new Set();
    for (let i = 0; i <= 18; i++) {
      if (levels[i] < 64 || i === 14) continue;
      if (i >= 15 && levels[15 + ((i - 15 + 2) % 4)] >= 64) continue;
      buttons.add(keys[i]);
    }
    if (testing) pro2.extra.forEach((name,i) => { if (levels[28+i] >= 64) buttons.add(name); });
    const sticks = [...v];
    for (let i = 0; i < 4; i++) {
      const start = 20 + 4 * Math.floor(i / 2);
      sticks[i] = Math.min(255, 128 + levels[start + (i % 2 ? 2 : 1)] - levels[start + (i % 2 ? 0 : 3)]);
    }
    return { buttons, sticks };
  }
  function receiving(value) {
    if (value === available) return;
    available = value;
    if (!value) {
      seen.clear();
      learn = false;
    }
    refresh();
  }
  return {
    mount,
    update,
    receiving,
    translate,
    keys,
    names,
    defaults,
    destination,
    src,
    select,
    bind,
    current,
    get version() {
      return version;
    },
    get editing() {
      return !!draft;
    },
    get pending() {
      return pending;
    },
  };
})();
