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
    </div>`;
  row.before(routeBar);
  row.setAttribute("aria-label", t("Bluetooth adapters", "Bluetooth adaptéry"));

  function render(s) {
    if (!s.radios || Object.keys(s.radios).length < 2) return;
    routeBar.hidden = !s.route;
    for (const b of routeBar.querySelectorAll("button")) {
      const current = b.dataset.do === s.route;
      b.setAttribute("aria-pressed", String(current));
      b.disabled = current || (b.dataset.do === "onboard" &&
        (!s.radios.pi?.present || s.radios.pi.testing));
    }
    const value = JSON.stringify([s.route, s.radios]);
    if (previous === value) return;
    previous = value;
    row.hidden = false;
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
      status.textContent = !radio.present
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
      status.classList.toggle("running", !!(radio.active || radio.testing));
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
    get slot() {
      return slot || "pi";
    },
    select(s) {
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
