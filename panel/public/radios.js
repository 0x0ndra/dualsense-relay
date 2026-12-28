// A tab always edits one physical radio, even across a hot-unplug.
const radioPanel = (() => {
  const { t } = locale;
  const row = document.getElementById("radios");
  const names = { pi: "Raspberry Pi", usb1: "BT500 · 1", usb2: "BT500 · 2" };
  const chosen = new URL(location.href).searchParams.get("slot");
  let slot = Object.hasOwn(names, chosen) ? chosen : null;
  let previous;
  const routeBar = document.createElement("div");
  routeBar.className = "game-route";
  routeBar.hidden = true;
  routeBar.innerHTML = `
    <strong>${t("Gameplay", "Hraní")}</strong>
    <div role="group" aria-label="${t("Bluetooth for gameplay", "Bluetooth pro hraní")}">
      <button type="button" data-do="automatic">${t("Auto", "Automaticky")}</button>
      <button type="button" data-do="onboard">${t("Pi only", "Jen Raspberry Pi")}</button>
      <button type="button" data-do="native">${t("Switch 2 Pro", "Switch 2 Pro")}</button>
    </div>`;
  row.before(routeBar);
  row.setAttribute("aria-label", t("Bluetooth adapters", "Bluetooth adaptéry"));

  // Monitor selection never changes the pad chosen in Devices or a console slot.
  const requested = Number(new URL(location.href).searchParams.get("view"));
  let selectedMac, latest;
  function view(s) {
    latest = s;
    if (!s.players?.length) return s;
    // Keep an explicit choice stable across disconnects and list reordering.
    let index = selectedMac ? s.players.findIndex(p => s.pads[p.index] === selectedMac) : requested - 1;
    if (!s.players[index]) index = Math.max(0, s.players.findIndex(p => p.connected));
    const pad = s.players[index];
    selectedMac = s.pads[pad.index];
    const { connected, battery, charging, gaps, buttonDelays, consoleUp, profile } = pad;
    return { ...s, player: index + 1, padProfile: pad, padUp: connected,
      battery, charging, gaps, buttonDelays, consoleUp: !!consoleUp, profile };
  }
  function showPlayers(s) {
    const label = t("Live controller view", "Živý náhled ovladače");
    row.setAttribute("aria-label", label);
    if (!row.classList.contains("players") || row.children.length !== s.players.length) {
      previous = null;
      row.classList.add("players");
      row.replaceChildren();
      s.players.forEach((pad, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.dataset.player = index + 1;
        button.innerHTML = icon("gamepad-2") + "<strong>DualSense " + (index + 1) + "<em></em></strong><span></span><small></small>";
        button.onclick = () => {
          const mac = latest.pads[latest.players[index].index];
          if (mac === selectedMac) return;
          if (layout.pending || layout.editing || padTuning.locked || padColors.pending)
            return toast(t("Save or discard changes first.", "Nejdřív ulož nebo zruš změny."));
          selectedMac = mac;
          const url = new URL(location.href);
          url.searchParams.set("view", index + 1);
          history.replaceState(null, "", url);
          document.dispatchEvent(new CustomEvent("pad-view", { detail: latest }));
        };
        row.append(button);
      });
    }
    s.players.forEach((pad, i) => {
      const button = row.children[i];
      button.querySelector("em").textContent = padColors.id(s.pads[pad.index]);
      button.querySelector("i").style.color = pad.edition ? "#" + padEditions.select(pad).color : pad.colors ? "#" + pad.colors[0] : "";
      button.setAttribute("aria-pressed", String(s.player === i + 1));
      const recent = pad.gaps.slice(-4);
      const total = recent.reduce((a, b) => a + b, 0);
      button.querySelector("span").textContent = total > 0 ? Math.round(1000 * recent.length / total) + " Hz" : "";
      const info = button.querySelector("small");
      info.classList.toggle("running", !!pad.consoleUp);
      info.textContent = !pad.connected
        ? t("Offline", "Odpojeno")
        : !pad.consoleUp ? t("Pi only", "Jen Pi")
        : pad.battery == null ? t("Connected", "Připojeno")
        : (pad.charging ? "⚡ " : "") + pad.battery + " %";
    });
  }
  function render(s) {
    if (!s.radios || Object.keys(s.radios).length < 2) return;
    routeBar.hidden = !s.route;
    for (const b of routeBar.querySelectorAll("button")) {
      const current = b.dataset.do === s.route;
      b.setAttribute("aria-pressed", String(current));
      const needsPi = b.dataset.do !== "automatic";
      b.hidden = b.dataset.do === "native" && !s.nativeAvailable;
      b.disabled = current || (needsPi && (!s.radios.pi?.present || s.radios.pi.testing));
    }
    row.hidden = false;
    if (s.player) return showPlayers(s);
    row.classList.remove("players");
    row.setAttribute("aria-label", t("Bluetooth adapters", "Bluetooth adaptéry"));
    const value = JSON.stringify([s.route, s.radios]);
    if (previous === value) return;
    previous = value;
    row.replaceChildren();
    for (const [id, label] of Object.entries(names)) {
      const radio = s.radios[id];
      if (!radio) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.slot = id;
      button.setAttribute("aria-pressed", String(id === slot));
      button.disabled = !radio.present;
      const title = document.createElement("strong");
      title.textContent = label;
      const status = document.createElement("small");
      const native = s.route === "native" && (id === "pi" || s.consoleLinks?.[id]);
      status.textContent = native
        ? id === "pi" ? "DualSense" : t("Console", "Konzole")
        : !radio.present
        ? t("Unplugged", "Odpojeno")
        : radio.blocked
          ? t("Blocked", "Blokováno")
          : radio.testing ? t("Testing", "Testování")
          : radio.active
          ? t("Active", "Aktivní")
          : s.route === "onboard" && id !== "pi" && radio.paired
            ? t("Standby", "Záloha")
          : radio.paused
            ? t("Paused", "Pozastaveno")
            : radio.paired
              ? id === "pi" ? t("Backup", "Záloha") : t("Stopped", "Zastaveno")
              : t("Set up", "Nastavit");
      status.classList.toggle("running", !!(native || radio.active || radio.testing));
      button.append(title, status);
      button.onclick = () => {
        if (id === slot) return;
        if (saving || livePanel.pending || layout.pending || dirty || layout.editing)
          return toast(t("Save or discard changes first.", "Nejdřív ulož nebo zruš změny."));
        const target = new URL(location.href);
        target.searchParams.set("slot", id);
        if (!pro2.enabled && !radio.paired && !radio.paused) target.hash = "devices";
        location.assign(target);
      };
      row.append(button);
    }
  }

  return {
    render,
    view,
    get slot() {
      return slot || "pi";
    },
    select(s) {
      if (s.route === "native") {
        slot = "pi";
        return s.slot !== "pi";
      }
      if (slot) return false;
      slot = ["usb1", "usb2"].find((id) => s.radios?.[id]?.active) || "pi";
      return slot !== "pi";
    },
    get pairingTip() {
      if (!slot || slot === "pi") return "";
      return t(
        "Use a different DualSense for each BT500. To keep the Pi pairing on updated controllers, choose an unused slot (△ ○ × □). With the controller off, hold that button, then hold PS for 5 seconds until it flashes. Select the controller below.",
        "Pro každý BT500 použij jiný DualSense. Aby ti zůstalo párování s Pi, na aktualizovaném ovladači vyber volný slot (△ ○ × □). Na vypnutém ovladači podrž jeho tlačítko a přidej na 5 sekund PS. Jakmile začne blikat, vyber ovladač v seznamu.",
      );
    },
  };
})();
