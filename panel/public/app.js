"use strict";
const { t } = locale;
const $ = (id) => document.getElementById(id);
const modal = $("modal"),
  form = $("settings-form");
const profiles = [
  t("Off", "Vypnuto"),
  t("Resistance", "Odpor"),
  t("Reactive", "Reaktivní"),
  t("Click", "Cvaknutí"),
];
const hints = [
  t("No added resistance.", "Bez přidaného odporu."),
  t("Adds steady resistance when pressed.", "Při stisku kladou spouště stálý odpor."),
  t(
    "Trigger resistance follows the intensity of in-game rumble.",
    "Odpor spouští se mění podle intenzity vibrací ve hře.",
  ),
  t("Adds a short tactile click.", "Při stisku ucítíš krátké cvaknutí."),
];
const defaults = {
  ...relayControls.initial,
  DS_TRIGGER_MODE: 2,
  DS_TRIGGER_FORCE: 2,
  DS_RUMBLE: 85,
  DS_MOTION: 1,
  DS_CONFIRM: 1,
  DS_DEADZONE: 8,
  DS_IDLE_MINUTES: 10,
};
let state,
  submitted,
  polling,
  saving,
  toastId,
  dirty = false,
  rendered = "",
  jobView = "";
const icon = (name) =>
  '<i><svg aria-hidden="true"><use href="/icons.svg#' + name + '"></use></svg></i>';
document.querySelectorAll("[data-i]").forEach((el) => (el.outerHTML = icon(el.dataset.i)));
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
function route() {
  const pages = ["overview", "map", "devices", "settings"];
  const legacy = { prehled: "overview", zarizeni: "devices", nastaveni: "settings" };
  const hash = location.hash.slice(1);
  const page = pages.includes(hash) ? hash : Object.hasOwn(legacy, hash) ? legacy[hash] : pages[0];
  for (const name of pages) $(name).hidden = page !== name;
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
route();
function text(id, value) {
  $(id).textContent = value;
}
function tag(id, up, title) {
  $(id).classList.toggle("on", up);
  $(id).innerHTML = '<b class="dot"></b>' + title;
}
function toast(msg) {
  clearTimeout(toastId);
  text("toast", msg);
  $("toast").hidden = false;
  toastId = setTimeout(() => ($("toast").hidden = true), 4800);
}
function graph(data) {
  const show = data.length > 0;
  tag("live", show, show ? t("Live", "Živě") : t("Idle", "Neaktivní"));
  const recent = data.slice(-4);
  const average = recent.reduce((a, b) => a + b, 0) / recent.length;
  text(
    "ms",
    show
      ? average.toLocaleString(locale.lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })
      : "–",
  );
  text("rate", show ? Math.round(1000 / average) + " Hz" : "");
  text(
    "empty",
    show
      ? ""
      : state.padUp
        ? t("Collecting samples…", "Sbírám vzorky…")
        : t("Waiting for controller", "Čekám na ovladač"),
  );
  const hi = Math.max(12, Math.ceil(Math.max(...data) + 1));
  const lo = Math.max(0, Math.min(5, Math.floor(Math.min(...data) - 1)));
  const points = data.map((v, i) => [
    (400 * i) / Math.max(1, data.length - 1),
    (95 * (hi - v)) / (hi - lo),
  ]);
  const line = show ? "M" + points.map((p) => p.join(",")).join(" L") : "";
  $("trace").setAttribute("d", line);
  $("area").setAttribute("d", data.length > 1 ? line + " V95 H0 Z" : "");
  text("seconds", show ? "−" + Math.max(1, Math.round(data.length / 4)) + " s" : "");
  text("scale", show ? lo + " – " + hi + " ms" : "");
}
function button(action, title, value = "", style = "") {
  return (
    '<button type="button" class="' +
    style +
    '" data-do="' +
    action +
    '" data-value="' +
    esc(value) +
    '">' +
    title +
    "</button>"
  );
}
function device(name, mac, actions) {
  return (
    '<div class="row device"><div class="grow"><strong>' +
    name +
    "</strong><small>" +
    esc(mac) +
    "</small></div>" +
    actions +
    "</div>"
  );
}
function canPower(s) {
  return s.route === "native" ? !!s.pads.length : !!(s.pad && s.console);
}
function devices(s) {
  const key = JSON.stringify([
    s.pads,
    s.pad,
    s.console,
    s.consoles,
    s.clients,
    s.padUp,
    s.players?.map(p => [p.index, p.connected]),
    s.consoleUp,
    s.paused,
    s.active,
    s.route,
    s.pro2?.testRunning,
  ]);
  if (rendered === key) return;
  rendered = key;
  $("pads").innerHTML =
    s.pads
      .map((mac, index) =>
        device(
          "DualSense" +
            (s.players?.some(p => p.index === index && p.connected)
              ? t(" · Connected", " · Připojeno")
              : mac === s.pad
              ? s.padUp && !s.players
                ? t(" · Connected", " · Připojeno")
                : t(" · Selected", " · Vybráno")
              : ""),
          mac,
          (mac !== s.pad ? button("select", t("Select", "Vybrat"), mac) : "") +
            button("forgetPad", t("Forget", "Odpárovat"), mac, "danger"),
        ),
      )
      .join("") ||
    t("<p>Add a DualSense to get started.</p>", "<p>Začni přidáním ovladače DualSense.</p>");
  $("console").innerHTML =
    s.consoles
      .map((mac) =>
        device(
          "Switch 2" +
            (mac === s.console
              ? s.consoleUp && s.route !== "native"
                ? t(" · Connected", " · Připojeno")
                : t(" · Selected", " · Vybráno")
              : ""),
          mac,
          (mac !== s.console ? button("selectConsole", t("Select", "Vybrat"), mac) : "") +
            button("forgetConsole", t("Forget", "Odpárovat"), mac, "danger"),
        ),
      )
      .join("") ||
    t(
      "<p>Pair a console using the Controllers menu.</p>",
      "<p>Na konzoli otevři nabídku Controllers a spusť párování.</p>",
    );
  $("access").hidden = !s.clients;
  $("clients").innerHTML = (s.clients || [])
    .map((ip) =>
      device(
        t("Allowed device", "Povolené zařízení"),
        ip,
        button("deny", t("Remove", "Odebrat"), ip, "danger"),
      ),
    )
    .join("");
  text("toggle", s.paused || !s.active ? t("Enable", "Zapnout") : t("Pause", "Pozastavit"));
  $("toggle").disabled = !canPower(s);
  document.querySelector('[data-do="restart"]').disabled = !s.active;
  text(
    "guide",
    s.paused
      ? t(
          "Connections will stay paused after a reboot.",
          "Připojení zůstanou pozastavená i po restartu.",
        )
      : s.route === "native" && s.pads.length
        ? t("Press PS to wake the Switch. For first pairing open Controllers → Change Grip/Order.",
            "Stiskem PS probudíš Switch. Při prvním párování otevři Controllers → Change Grip/Order.")
      : !canPower(s)
        ? t(
            "Select a controller and pair a console to get started.",
            "Nejdřív vyber ovladač a spáruj konzoli.",
          )
        : t(
            "Wake the console, then press PS. Hold the Relay button (mute by default) for two seconds to disconnect.",
            "Probuď konzoli a stiskni PS. Pro odpojení podrž dvě sekundy tlačítko Relay, ve výchozím nastavení tlačítko mikrofonu.",
          ),
  );
}
function fill(values) {
  for (const [key, value] of Object.entries({ ...relayControls.initial, ...values })) {
    const input = form.elements[key];
    if (input.type === "checkbox") input.checked = !!value;
    else input.value = value;
  }
  refreshForm();
}
function refreshForm() {
  for (const el of form.querySelectorAll("[type=range]")) {
    el.parentElement.querySelector("output").value =
      el.value +
      ({ DS_RUMBLE: " %", DS_TRIGGER_FORCE: " / 8", DS_IDLE_MINUTES: " min" }[el.name] || "");
  }
  relayControls.refresh();
  text("modeHint", hints[form.elements.DS_TRIGGER_MODE.value]);
}
document.addEventListener("pad-view", (e) => render(e.detail));
function render(s) {
  s = radioPanel.view(s);
  state = s;
  radioPanel.render(s);
  pro2.render(s);
  layout.update(s);
  padTuning.update(s);
  padColors.update(s);
  if (typeof padPreview !== "undefined") padPreview.update(s);
  $("error").hidden = true;
  $("host").classList.add("on");
  tag(
    "padStatus",
    s.padUp,
    s.padUp
      ? t("Connected", "Připojeno")
      : s.pad
        ? t("Disconnected", "Odpojeno")
        : t("Unpaired", "Nespárováno"),
  );
  tag(
    "consoleStatus",
    s.consoleUp,
    s.consoleUp
      ? t("Connected", "Připojeno")
      : s.route === "native"
        ? s.padUp ? t("Waiting for console", "Čekám na konzoli") : t("Disconnected", "Odpojeno")
      : s.console
        ? t("Disconnected", "Odpojeno")
        : t("Unpaired", "Nespárováno"),
  );
  const native = s.route === "native";
  const count = Object.values(s.consoleLinks || {}).filter(Boolean).length;
  text("consoleHint", native
    ? (count ? count + " × " : "") + "Switch 2 Pro Controller" +
      (count && !s.consoleUp ? t(" total", " celkem") : "")
    : s.console ? "Pro Controller" : t("Pair console", "Spárovat konzoli"));
  document.querySelector(".hero h1").textContent = "DualSense" + (s.player ? " " + s.player : "");
  document.querySelector("#console").previousElementSibling.textContent = native
    ? t("The console uses Switch 2 Pro. The saved Classic pairing is listed below.", "Konzole používá Switch 2 Pro. Níže je uložené párování pro Classic.")
    : t("The Pi appears as an original Nintendo Switch Pro Controller.", "Konzole vidí Raspberry Pi jako původní Nintendo Switch Pro Controller.");
  text(
    "radio",
    s.padUp
      ? "Bluetooth Classic"
      : s.paused
        ? t("Paused", "Pozastaveno")
        : s.pad && s.active
          ? t("Press PS", "Stiskni PS")
          : "Bluetooth",
  );
  const selected = s.radios?.[s.slot];
  const backup = s.slot === "pi" && !s.active && selected?.paired && !s.paused &&
    (s.radios.usb1?.active || s.radios.usb2?.active);
  const standby = s.route === "onboard" && s.slot !== "pi";
  const offline = selected && (!selected.present || selected.blocked);
  const status = selected?.blocked ? t("Bluetooth blocked", "Bluetooth blokováno")
    : offline ? t("Unplugged", "Adaptér odpojen")
    : s.pro2?.testRunning ? t("Controller test", "Test ovladače")
    : standby && selected?.paired ? t("Backup", "Záloha")
    : backup ? t("Backup", "Záloha") : s.paused
    ? t("Paused", "Pozastaveno")
    : !s.active
      ? canPower(s)
        ? t("Stopped", "Zastaveno")
        : t("Pairing required", "Čeká na spárování")
      : s.padUp && s.consoleUp
        ? t("Connected", "Připojeno")
        : s.padUp
          ? t("Waiting for console", "Čekám na konzoli")
          : t("Standby", "Pohotovost");
  text("state", status);
  text("service", status);
  const b = s.battery;
  $("battery").innerHTML =
    b === null
      ? ""
      : (s.charging ? t("Charging · ", "Nabíjení · ") : "") +
        b +
        ' % <span class="cell ' +
        (b <= 20 ? "low" : "") +
        '"><b></b></span>';
  if (b !== null) $("battery").querySelector("b").style.width = b + "%";
  graph(s.gaps);
  text("rumble", s.settings.DS_RUMBLE + " %");
  text("trigger", native && s.padUp && s.profile == null ? "–" : profiles[s.profile ?? s.settings.DS_TRIGGER_MODE]);
  text("motion", s.settings.DS_MOTION ? t("On", "Zapnuto") : t("Off", "Vypnuto"));
  relayControls.render(s);
  livePanel.render(s);
  devices(s);
  const locked = offline || backup || standby || !!s.pro2?.testRunning;
  document.querySelector('[data-do="power"]').disabled = locked;
  $("toggle").disabled = locked || !canPower(s);
  if (standby) text("guide", t("Switch gameplay to Auto to use the BT500.", "Pro hraní přes BT500 zvol režim Automaticky."));
  if (offline || backup)
    text("guide", selected?.blocked
      ? t("Check rfkill for this USB port.", "Zkontroluj rfkill pro tento USB port.")
      : offline
      ? t("Reconnect the adapter or select another one.", "Zapoj adaptér nebo vyber jiný.")
      : t("The Pi takes over when no USB bridge is ready.", "Pi převezme spojení, když není připravený žádný USB most."));
  if (offline !== undefined) {
    for (const page of ["overview", "devices", "map", "settings"]) $(page).inert = offline;
  }
  if (
    !dirty &&
    !livePanel.pending &&
    (document.activeElement?.form !== form || document.activeElement.name === "DS_RUMBLE")
  )
    fill(s.settings);
  job(s.job);
}
function dialog(title, description, buttons = "", busy = false) {
  modal.innerHTML =
    '<h2 id="modalTitle">' +
    esc(title) +
    "</h2><p>" +
    esc(description) +
    '</p><div class="choices"></div><div class="actions">' +
    (busy ? "" : button("close", buttons ? t("Cancel", "Zrušit") : t("Close", "Zavřít"))) +
    buttons +
    "</div>";
  if (!modal.open) modal.showModal();
}
const routes = ["onboard", "automatic", "native"];
const actions = {
  onboard: [
    t("Play on the original Pi Bluetooth?", "Hrát přes původní Bluetooth na Pi?"),
    t("This enables the original bridge and disconnects USB gameplay. Both BT500 profiles and pairings are kept. Select the original slot on your DualSense.", "Zapne se původní most a odpojí se hraní přes USB. Oba profily BT500 i párování zůstanou uložené. Na DualSense vyber původní slot."),
    t("Use Pi", "Zapnout Pi"),
  ],
  native: [
    t("Play as a Switch 2 Pro Controller?", "Hrát jako Switch 2 Pro Controller?"),
    t("The Pi receives DualSense inputs. Each BT500 connects one controller to the console. The first time, open Controllers > Change Grip/Order on the console. Pressing PS wakes a sleeping console.", "Pi přijímá vstupy z ovladačů DualSense. Každý BT500 připojí ke konzoli jeden ovladač. Poprvé otevři na konzoli Controllers > Change Grip/Order. Stisk PS probudí uspanou konzoli."),
    t("Use Switch 2 Pro", "Zapnout Switch 2 Pro"),
  ],
  automatic: [
    t("Enable automatic selection?", "Zapnout automatický výběr?"),
    t("Paired BT500 adapters take priority when the Pi connection is idle. The Pi stays available as a fallback.", "Jakmile na Pi dohraješ, dostanou přednost připravené BT500. Když nebudou dostupné, převezme hraní Pi."),
    t("Use Auto", "Zapnout automatiku"),
  ],
  scan: [
    t("Add a DualSense", "Přidat DualSense"),
    t(
      "Turn the controller off. Hold Create and PS until the light flashes blue rapidly, then start scanning.",
      "Vypni ovladač. Podrž Create a PS, dokud nezačne rychle modře blikat. Pak spusť hledání.",
    ),
    t("Scan", "Začít hledat"),
  ],
  console: [
    t("Pair a Switch 2", "Spárovat Switch 2"),
    t(
      "Open Controllers → Change Grip/Order. The Pi will be visible to nearby Bluetooth devices for up to 90 seconds. Pairing selects the new console.",
      "Na Switchi otevři Controllers → Change Grip/Order. Raspberry Pi bude přes Bluetooth viditelné až 90 sekund. Po potvrzení se vybere nová konzole.",
    ),
    t("Start pairing", "Spustit párování"),
  ],
  select: [
    t("Select controller", "Vybrat ovladač"),
    t(
      "Press PS on the selected controller after switching.",
      "Po přepnutí stiskni PS na vybraném ovladači.",
    ),
    t("Select", "Vybrat"),
  ],
  selectConsole: [
    t("Select console", "Vybrat konzoli"),
    t(
      "Wake the selected console and press PS after switching.",
      "Probuď vybranou konzoli a po přepnutí stiskni PS.",
    ),
    t("Select", "Vybrat"),
  ],
  forgetPad: [
    t("Forget DualSense", "Odpárovat DualSense"),
    t(
      "This removes the bond on the Pi. Pair again to use this controller.",
      "Pi odstraní uložené párování. Před dalším použitím budeš muset ovladač znovu spárovat.",
    ),
    t("Forget", "Odpárovat"),
  ],
  forgetConsole: [
    t("Forget Switch 2", "Odpárovat Switch 2"),
    t(
      "This deletes the console key on the Pi. The Switch may remember the controller.",
      "Pi smaže párovací klíč konzole. Switch si může ovladač dál pamatovat.",
    ),
    t("Forget", "Odpárovat"),
  ],
  pause: [
    t("Pause connections", "Pozastavit připojení"),
    t(
      "The bridge will stop listening. Resume it here. Bluetooth stays in controller mode.",
      "Most přestane přijímat spojení. Tady ho zase zapneš. Bluetooth zůstane v režimu ovladače.",
    ),
    t("Pause", "Pozastavit"),
  ],
  resume: [
    t("Enable connections", "Povolit připojení"),
    t("Press PS after enabling the bridge.", "Po zapnutí mostu stiskni PS."),
    t("Enable", "Zapnout"),
  ],
  restart: [
    t("Reconnect", "Znovu připojit"),
    t("The bridge will restart. Press PS afterwards.", "Most se restartuje. Potom stiskni PS."),
    t("Restart", "Restartovat"),
  ],
  save: [
    t("Save settings", "Uložit nastavení"),
    t(
      "Changes take effect when the controller reconnects.",
      "Změny se projeví po opětovném připojení ovladače.",
    ),
    t("Save", "Uložit"),
  ],
  allow: [
    t("Allow access", "Povolit přístup"),
    t(
      "This Tailscale device will be able to control the bridge and forget devices.",
      "Z tohoto zařízení v Tailscale půjde ovládat most i rušit párování.",
    ),
    t("Allow", "Povolit"),
  ],
  deny: [
    t("Revoke access", "Odebrat přístup"),
    t("This device will lose access to the panel.", "Tohle zařízení ztratí přístup k panelu."),
    t("Remove", "Odebrat"),
  ],
};
let pending;
function confirmAction(action, value) {
  let [title, desc, submit] = actions[action];
  if (action === "scan" && radioPanel.pairingTip) desc = radioPanel.pairingTip;
  const access = ["allow", "deny"].includes(action);
  pending = { action };
  if (action === "save") pending.settings = value;
  else if (value) {
    desc += "\n\n" + value;
    pending[access ? "ip" : "mac"] = value;
  }
  if (!access && !routes.includes(action) && (state.padUp || state.players?.some(p => p.connected) || state.consoleUp))
    desc += t("\n\nThis interrupts the current connection.", "\n\nAktuální spojení se přeruší.");
  dialog(
    title,
    desc,
    button("submit", submit, "", action.startsWith("forget") ? "danger" : "primary"),
  );
}
function job(current) {
  if (!current.step || current.step === "done") {
    if (submitted || jobView) {
      const canceled = submitted === "cancel";
      submitted = jobView = "";
      modal.close();
      if (current.error)
        dialog(t("Could not finish", "Akci se nepodařilo dokončit"), locale.error(current.error));
      else {
        if (routes.includes(current.action)) {
          toast(current.action === "onboard"
            ? t("Pi Bluetooth enabled. Select the original DualSense slot.", "Bluetooth na Pi je zapnuté. Na DualSense vyber původní slot.")
            : current.action === "native"
              ? t("Switch 2 Pro mode enabled. Press PS on the DualSense.", "Režim Switch 2 Pro je zapnutý. Stiskni PS na DualSense.")
              : t("Automatic selection enabled.", "Automatický výběr zapnutý."));
          return;
        }
        if (current.action === "save") {
          dirty = false;
          fill(state.settings);
        }
        toast(
          canceled
            ? t("Pairing cancelled.", "Párování zrušeno.")
            : state.paused
              ? t("Connections paused.", "Připojení pozastavena.")
              : state.active
                ? t("Done. Press PS to connect.", "Hotovo. Pro připojení stiskni PS.")
                : t("Done.", "Hotovo."),
        );
      }
    }
    return;
  }
  const key = JSON.stringify(current);
  if (jobView === key) return;
  jobView = key;
  const cancel = button("cancel", t("Cancel pairing", "Zrušit párování"));
  if (current.step === "choose") {
    dialog(
      t("Scanning for DualSense", "Hledám DualSense"),
      radioPanel.pairingTip || t(
        "Hold Create and PS until the light flashes rapidly. Pick your controller below.",
        "Podrž Create a PS, dokud světlo nezačne rychle blikat. Pak vyber svůj ovladač.",
      ),
      cancel,
      true,
    );
    modal.querySelector(".choices").innerHTML = current.found
      .map((mac) =>
        device("DualSense", mac, button("choose", t("Pair", "Spárovat"), mac, "primary")),
      )
      .join("");
  } else if (current.step === "wait") {
    dialog(
      t("Waiting for Switch 2", "Čekám na Switch 2"),
      t(
        "Keep Controllers → Change Grip/Order open. Verify the console address when prompted.",
        "Nech otevřenou nabídku Controllers → Change Grip/Order. Až se konzole ozve, zkontroluj její adresu.",
      ),
      cancel,
      true,
    );
  } else if (current.step === "confirm") {
    dialog(
      t("Is this your console?", "Je to tvoje konzole?"),
      t(
        "Confirm only if Pro Controller appears on your Switch.\n\n",
        "Potvrď, jen pokud se na tvém Switchi objevil Pro Controller.\n\n",
      ) + current.peer,
      cancel + button("choose", t("Confirm", "Potvrdit"), current.peer, "primary"),
      true,
    );
  } else
    dialog(
      t("Please wait…", "Chvilku strpení…"),
      current.step === "pair"
        ? t("Pairing controller.", "Páruji ovladač.")
        : t("Preparing Bluetooth on the Pi.", "Připravuji Bluetooth na Raspberry Pi."),
      "",
      true,
    );
}
async function request(req) {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "X-Relay": "1", "Content-Type": "application/json" },
    body: JSON.stringify({ ...req, slot: radioPanel.slot }),
    signal: AbortSignal.timeout(10000),
  });
  if (res.status === 403)
    throw Error(
      t(
        "Access denied. Check your Tailscale address.",
        "Přístup zamítnut. Zkontroluj svou adresu v Tailscale.",
      ),
    );
  const data = await res.json();
  if (!res.ok || data.error)
    throw Error(locale.error(data.error) || t("Pi unavailable.", "Pi není dostupné."));
  return data;
}
async function poll() {
  if (saving || polling || document.hidden) return;
  polling = true;
  try {
    const version = layout.version,
      tuningRevision = padTuning.revision,
      colorRevision = padColors.revision,
      revision = livePanel.revision;
    let data = await request({ action: "status" });
    if (radioPanel.select(data)) data = await request({ action: "status" });
    if (!saving && version === layout.version && tuningRevision === padTuning.revision &&
        colorRevision === padColors.revision && revision === livePanel.revision) render(data);
  } catch (e) {
    $("host").classList.remove("on");
    $("error").hidden = false;
    text("error", e.message + t(" Reconnecting…", " Obnovuji spojení…"));
    if (state) {
      tag("live", false, "Offline");
      tag("padStatus", false, "Offline");
      tag("consoleStatus", false, "Offline");
      text("state", t("Pi unavailable", "Pi není dostupné"));
    }
  } finally {
    polling = false;
  }
}
async function perform(req) {
  if (saving) return;
  saving = true;
  try {
    await request(req);
    if (["allow", "deny"].includes(req.action)) {
      modal.close();
      $("ip").value = "";
      toast(t("Access updated.", "Přístup upraven."));
    } else {
      submitted = req.action;
      if (req.action !== "choose" && req.action !== "cancel")
        dialog(
          t("Please wait…", "Chvilku strpení…"),
          t("Waiting for the Pi.", "Čekám na Raspberry Pi."),
          "",
          true,
        );
    }
  } catch (e) {
    jobView = submitted = "";
    dialog(t("Operation failed", "Akce se nepovedla"), e.message);
  } finally {
    saving = false;
    poll();
  }
}
modal.addEventListener("cancel", (e) => {
  if (jobView || submitted || saving) e.preventDefault();
});
document.addEventListener("click", (e) => {
  const focus = e.target.closest("[data-focus]");
  if (focus) setTimeout(() => form.elements[focus.dataset.focus].focus(), 80);
  const target = e.target.closest("[data-do]");
  if (!target) return;
  let { do: action, value } = target.dataset;
  if (action === "close") return modal.close();
  if (action === "explain")
    return dialog(
      t("Input interval", "Interval vstupů"),
      t(
        "Mean time between DualSense reports at the Pi over the last second. Each point covers about 250 ms. The plot displays up to 20 seconds.\n\nGame, console and display latency are outside this measurement.",
        "Průměrná doba mezi zprávami z DualSense na Pi za poslední sekundu. Každý bod pokrývá asi 250 ms, graf zobrazuje až 20 sekund.\n\nMěření nezahrnuje odezvu hry, konzole ani obrazovky.",
      ),
    );
  if (action === "help")
    return dialog(
      t("How to play", "Jak hrát"),
      t(
        "1. Wake the Switch 2 and press PS on the selected DualSense.\n\n2. Tap the Relay button (mute by default) to cycle profiles. With automatic lighting, blue means off, green adds resistance, cyan reacts to rumble and purple adds a click.\n\n3. Hold the Relay button for two seconds to disconnect. Press PS to reconnect. You can close the panel.",
        "1. Probuď Switch 2 a stiskni PS na vybraném ovladači.\n\n2. Tlačítkem Relay (výchozí je mikrofon) přepínáš profily. Při automatickém osvětlení modrá vypne odpor, zelená zapne stálý odpor, tyrkysová reaguje na vibrace a fialová přidá cvaknutí.\n\n3. Podržením Relay na dvě sekundy se odpojíš. Stiskem PS se znovu připojíš. Panel můžeš zavřít.",
      ),
    );
  if (!state || !$("error").hidden)
    return toast(t("Wait for the Pi to connect.", "Počkej na spojení s Raspberry Pi."));
  if (action === "defaults") {
    dirty = true;
    return fill(defaults);
  }
  if (action === "submit") return perform(pending);
  if (["choose", "cancel"].includes(action)) return perform({ action, mac: value });
  if (action === "power") {
    if (!canPower(state)) {
      location.hash = "devices";
      return toast(
        t(
          "Select a controller and pair a console first.",
          "Nejdřív vyber ovladač a spáruj konzoli.",
        ),
      );
    }
    action = state.paused || !state.active ? "resume" : "pause";
  }
  confirmAction(action, value);
});
form.oninput = (e) => {
  if (e.target.name === "DS_RUMBLE") livePanel.preview();
  else dirty = true;
  refreshForm();
};
form.onsubmit = (e) => {
  e.preventDefault();
  if (!state) return;
  const values = {};
  for (const name in defaults) {
    const el = form.elements[name];
    values[name] = Number(el.type === "checkbox" ? el.checked : el.value);
  }
  if (livePanel.pending) return;
  if (Object.keys(values).every((key) => values[key] === state.settings[key])) {
    dirty = false;
    return toast(t("All changes are saved.", "Všechny změny jsou uložené."));
  }
  confirmAction("save", values);
};
$("allow").onsubmit = (e) => {
  e.preventDefault();
  confirmAction("allow", $("ip").value.trim());
};
document.querySelector(".languages").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button || button.lang === locale.lang) return;
  if (saving || livePanel.pending || layout.pending || dirty || layout.editing || padTuning.locked || padColors.pending) {
    return toast(
      t("Finish editing before changing language.", "Před změnou jazyka dokonči úpravy."),
    );
  }
  locale.change(button.lang);
});
setInterval(poll, 1200);
document.addEventListener("visibilitychange", poll);
poll();
