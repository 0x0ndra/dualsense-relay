// Calibration belongs to the physical pad. Game presets only carry assignments
// and the response of the two output sticks. No raw sensor history is kept.
const padTuning = (() => {
  const { t } = locale;
  const neutral = [128, 128, 128, 128, 128, 128, 128, 0, 0, 0, 0];
  const same = (a, b) => a.join() === b.join();
  const root = document.createElement("article");
  root.className = "box tuning";
  root.hidden = true;
  document.getElementById("settings-form").before(root);
  const q = (selector) => root.querySelector(selector);
  const curves = [t("Linear", "Lineární"), t("Precise", "Přesná"), t("Quick", "Rychlá")];
  const sides = [t("Left stick", "Levá páčka"), t("Right stick", "Pravá páčka")];
  root.innerHTML = `
    <div class="tune-title"><h2></h2><small></small></div>
    <div class="tune-pair">${sides.map((label, i) => `
      <section class="response">
        <h3><b>${i ? "R" : "L"}</b>${label}<output></output></h3>
        <div class="transfer">
          <svg viewBox="-4 -5 308 104" role="img" aria-label="${label} · ${t("Input to output", "Vstup a výstup")}">
            <path class="gridlines" d="M0 0H300M0 45H300M0 90H300M0 0V90M75 0V90M150 0V90M225 0V90M300 0V90"/>
            <path class="reference" d="M0 90L300 0"/>
            <path class="slope"/><circle r="4" cx="0" cy="90"/>
          </svg>
        </div>
        <div class="curves" role="group" aria-label="${label}">${curves.map((name) => `<button>${name}</button>`).join("")}</div>
        <label>${t("Dead zone", "Mrtvá zóna")}<output></output>
          <input type="range" min="0" max="48" aria-label="${label} · ${t("Dead zone", "Mrtvá zóna")}">
        </label>
      </section>`).join("")}</div>
    <div class="tune-cal">
      <div><h3>${t("Stick centers & gyro", "Středy páček a gyroskop")}</h3>
      <small>${t("Set the controller down on a stable surface and release both sticks.", "Polož ovladač na pevnou podložku a pusť obě páčky.")}</small>
      <div class="offsets"><span></span><span></span><span></span></div></div>
      <button class="measure">${t("Calibrate", "Kalibrovat")}</button>
    </div>
    <div class="tune-actions">
      <button class="restore plain">${t("Default tuning", "Výchozí kalibrace a křivky")}</button>
      <button class="discard">${t("Cancel", "Zrušit")}</button>
      <button class="primary commit">${t("Apply tuning", "Použít nastavení")}</button>
    </div>
    <small class="tune-note" role="status"></small>
    <div class="games">
      <h3>${t("Game profiles", "Herní profily")}<small></small></h3>
      <small>${t("Save the current button layout, curves and dead zones. Switch profiles here before playing.", "Ulož aktuální mapu tlačítek, křivky a mrtvé zóny. Před hraním tu vyber profil hry.")}</small>
      <div class="game-select">
        <select aria-label="${t("Game profile", "Herní profil")}"></select>
        <button class="load">${t("Use profile", "Použít profil")}</button>
        <button class="remove danger">${t("Delete", "Smazat")}</button>
      </div>
      <div class="game-new">
        <input type="text" maxlength="28" placeholder="${t("Game name", "Název hry")}" aria-label="${t("Game name", "Název hry")}">
        <button class="remember">${t("Save as new", "Uložit jako nový")}</button>
      </div>
    </div>`;
  let mac, current, draft, base, pad, pending = false, revision = 0, notice = "";
  let inherited = 8, gameSignature, confirmDelete, online, sample, presses;
  const changed = () => draft && !same(draft, base);
  const locked = () => pending || !!changed();
  const name = q(".game-new input"), games = q(".game-select select");
  const plots = [...root.querySelectorAll(".response")].map((el, i) => {
    const buttons = [...el.querySelectorAll("button")], range = el.querySelector("input");
    buttons.forEach((b, n) => b.onclick = () => edit(9 + i, n));
    range.oninput = () => edit(7 + i, Number(range.value));
    return {
      buttons, range, line: el.querySelector(".slope"), point: el.querySelector("circle"),
      level: el.querySelector("h3 output"), zone: el.querySelector("label output"),
    };
  });

  // Same center normalization and transfer function as the Pi, for draft plots.
  function center(v, values) {
    if (!values) return v;
    return v.slice(0, 4).map((x, i) => {
      const c = values[i];
      return x < c ? 128 - Math.round((c-x)*128/c) : 128 + Math.round((x-c)*127/(255-c));
    });
  }
  function response(x, side, values, extent = 127) {
    const curve = values[9 + side], override = values[7 + side], zone = (override || inherited) / extent;
    if (x < zone) return 0;
    const a = curve || override ? (x-zone)/(1-zone) : x;
    return curve === 1 ? a*a : curve === 2 ? a*(2-a) : a;
  }
  function preview(v, down) {
    sample = v;
    presses = down;
    if (!draft || root.hidden || document.getElementById("settings").hidden) return;
    const raw = v && layout.translate(down, center(v, draft), pad.mapping).sticks;
    plots.forEach((plot, i) => {
      const levels = raw ? raw.slice(2*i, 2*i+2).map(n => (n-128)/(n < 128 ? 128 : 127)) : [0,0];
      const peak = Math.abs(levels[0]) >= Math.abs(levels[1]) ? levels[0] : levels[1];
      const x = Math.abs(peak), y = response(x, i, draft, peak < 0 ? 128 : 127);
      plot.point.setAttribute("cx", x*300);
      plot.point.setAttribute("cy", (1-y)*90);
      plot.point.style.opacity = raw ? 1 : 0;
      plot.level.textContent = raw ? Math.round(x*100) + "% → " + Math.round(y*100) + "%" : "–";
    });
  }
  function edit(i, n) {
    draft[i] = n;
    notice = "";
    draw();
  }
  function controls() {
    const conflict = !same(current, base);
    q(".commit").disabled = pending || layout.editing || !changed() || conflict;
    q(".discard").hidden = !changed() && !conflict;
    q(".restore").disabled = same(draft, neutral);
    q(".measure").disabled = !online || pending || layout.editing || conflict;
    q(".tune-note").textContent = conflict
      ? t("Settings changed elsewhere. Cancel to reload.", "Nastavení se změnilo jinde. Zruš úpravy pro načtení změn.")
      : layout.editing ? t("Finish editing the button layout first.", "Nejdřív dokonči úpravu mapy tlačítek.")
      : notice || (changed() ? t("Preview only. Apply to use in game.", "Zatím jen náhled. Změny potvrď pro použití ve hře.") : "");
    const list = pad.games;
    const count = Object.keys(list).length;
    q(".games h3 small").textContent = count + " / 8";
    q(".game-select").hidden = !count;
    const values = [...pad.mapping, ...current.slice(7)];
    const active = Object.keys(list).find(k => same(values, list[k]));
    const sig = JSON.stringify([list, active]);
    if (sig !== gameSignature) {
      const keep = games.value;
      games.replaceChildren(...Object.keys(list).map(k => new Option(k + (k === active ? "  ✓" : ""), k)));
      if (Object.hasOwn(list, keep)) games.value = keep;
      else if (active) games.value = active;
      confirmDelete = null;
      gameSignature = sig;
    }
    const blocked = locked() || layout.editing || conflict;
    q(".load").disabled = blocked || games.value === active;
    q(".remove").disabled = blocked;
    q(".remove").textContent = confirmDelete === games.value ? t("Confirm delete", "Potvrdit smazání") : t("Delete", "Smazat");
    q(".remember").disabled = blocked || !name.value.trim() || count >= 8 || Object.hasOwn(list, name.value.trim());
  }
  function draw() {
    plots.forEach((plot, i) => {
      plot.range.value = draft[7+i];
      plot.zone.textContent = draft[7+i] || t("Shared", "Společná") + " · " + inherited;
      plot.buttons.forEach((b, k) => b.setAttribute("aria-pressed", String(k === draft[9+i])));
      plot.line.setAttribute("d", Array.from({length: 128}, (_, k) =>
        (k ? "L" : "M") + (300*k/127).toFixed(2) + " " + (90*(1-response(k/127, i, draft))).toFixed(2)).join(""));
    });
    const offsets = draft.slice(0,7).map(n => (n > 128 ? "+" : "") + (n-128));
    const fields = q(".offsets").children;
    fields[0].textContent = "L " + offsets.slice(0,2).join(" / ");
    fields[1].textContent = "R " + offsets.slice(2,4).join(" / ");
    fields[2].textContent = "Gyro " + offsets.slice(4).join(" / ");
    controls();
    preview(sample, presses);
  }
  function update(s) {
    const next = s.route === "native" && s.padProfile;
    root.hidden = !next?.tuning;
    if (pending) return;
    if (root.hidden) {
      mac = draft = sample = null;
      return;
    }
    const id = s.pads[next.index];
    const switched = id !== mac;
    if (switched) {
      mac = id;
      gameSignature = null;
      sample = null;
      name.value = "";
      notice = "";
    }
    pad = next;
    current = pad.tuning;
    online = s.active && pad.connected;
    q("h2").textContent = "DualSense " + s.player + " · " + t("Stick response", "Odezva páček");
    q(".tune-title small").textContent = !online ? t("Offline", "Odpojeno")
      : !pad.applied ? t("Waiting for the bridge", "Čeká na potvrzení z Pi")
      : s.consoleUp ? t("Active in game", "Aktivní ve hře") : t("Waiting for console", "Čekám na konzoli");
    const redraw = switched || inherited !== s.settings.DS_DEADZONE || (!changed() && !same(current, base));
    inherited = s.settings.DS_DEADZONE;
    if (switched || !changed()) {
      base = current.slice();
      draft = base.slice();
    }
    if (redraw) draw();
    else controls();
  }
  async function send(operation) {
    if (pending || layout.editing || saving) return;
    const measure = operation === "measure";
    const req = measure ? { action: "pro2Calibrate", mac }
      : { action: "pro2Tune", mac, operation, mapping: pad.mapping, base };
    if (operation === "apply") req.tuning = draft;
    if (operation === "remember") req.name = name.value.trim();
    if (operation === "delete" || operation === "load") {
      req.name = games.value;
      req.values = pad.games[games.value];
    }
    pending = root.inert = true;
    root.classList.toggle("measuring", measure);
    notice = measure ? t("Measuring… Keep the controller still.", "Měřím… Nech ovladač v klidu.") : t("Saving…", "Ukládám…");
    controls();
    try {
      const result = await request(req);
      if (measure) {
        if (result.unstable || result.calibration?.length !== 7)
          throw Error(t("Unstable input. Release the controls and try again.", "Nestabilní vstup. Pusť ovladač a zkus to znovu."));
        draft.splice(0, 7, ...result.calibration);
        notice = changed() ? t("Measured. Apply to save.", "Změřeno. Pro uložení potvrď změny.") : t("No correction needed.", "Korekce není potřeba.");
      } else {
        if (!result.ok) throw Error(t("Save not confirmed.", "Uložení se nepotvrdilo."));
        revision++;
        if (operation === "apply") {
          current = base = draft.slice();
          pad.tuning = current;
          pad.applied = false;
        }
        draft = base.slice();
        if (operation === "remember") name.value = "";
        notice = "";
        toast(t("Saved on Pi", "Uloženo na Pi"));
      }
    } catch (e) {
      notice = e.message;
      toast(notice);
    } finally {
      pending = root.inert = false;
      root.classList.remove("measuring");
      confirmDelete = null;
      draw();
      poll();
    }
  }
  name.oninput = controls;
  games.onchange = () => { confirmDelete = null; controls(); };
  q(".measure").onclick = () => send("measure");
  q(".commit").onclick = () => send("apply");
  q(".remember").onclick = () => send("remember");
  q(".load").onclick = () => send("load");
  q(".remove").onclick = () => {
    if (confirmDelete === games.value) return send("delete");
    confirmDelete = games.value;
    controls();
  };
  q(".restore").onclick = () => { draft = neutral.slice(); notice = ""; draw(); };
  q(".discard").onclick = () => { draft = base = current.slice(); notice = ""; draw(); };
  window.addEventListener("beforeunload", e => {
    if (locked()) { e.preventDefault(); e.returnValue = true; }
  });
  return { update, preview, center, response, get visible() { return !root.hidden && !document.getElementById("settings").hidden; },
    get locked() { return locked(); }, get revision() { return revision; } };
})();
