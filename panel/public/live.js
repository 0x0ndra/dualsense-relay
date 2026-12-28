// Input timing and live gain use the existing authenticated panel connection.
const livePanel = (() => {
  const cs = document.documentElement.lang === "cs";
  const t = (en, cz) => (cs ? cz : en);
  const gain = document.querySelector("input[name=DS_RUMBLE]");
  const submit = gain.form.querySelector(".save [type=submit]");
  const note = document.createElement("small");
  note.className = "gain-note";
  note.setAttribute("role", "status");
  gain.parentElement.after(note);
  const automatic = t(
    "Saves automatically when you release the slider.",
    "Uloží se automaticky po puštění posuvníku.",
  );
  note.textContent = automatic;
  let latest = null,
    writing = false,
    revision = 0;
  function preview() {
    latest = Number(gain.value);
    submit.disabled = true;
    note.textContent = automatic;
  }
  async function commit() {
    preview();
    if (writing || !state) return;
    writing = true;
    try {
      while (latest !== null) {
        const value = latest;
        note.textContent = t("Saving…", "Ukládám…");
        const saved = await request({ action: "rumble", value });
        if (saved.value !== value) throw Error(t("Save not confirmed.", "Pi nepotvrdilo uložení."));
        revision++;
        state.settings.DS_RUMBLE = value;
        text("rumble", value + " %");
        if (latest === value) latest = null;
      }
      note.textContent = state.active && state.route !== "native" && state.buttonDelays == null
        ? t("Saved. Reconnect for the update to take effect.", "Uloženo. Aktualizace se projeví po připojení ovladače.")
        : t("Saved automatically", "Automaticky uloženo") + " · " + gain.value + " %";
      toast(t("Vibration saved", "Vibrace uloženy") + " · " + gain.value + " %");
    } catch (e) {
      latest = null;
      revision++;
      gain.value = state.settings.DS_RUMBLE;
      refreshForm();
      note.textContent = t("Could not save. ", "Nepodařilo se uložit. ") + e.message;
      toast(note.textContent);
    } finally {
      writing = false;
      submit.disabled = false;
      poll();
    }
  }
  gain.disabled = true;
  gain.addEventListener("change", commit);
  gain.addEventListener("blur", () => {
    if (latest !== null && !writing) commit();
  });
  const panel = document.createElement("article");
  panel.className = "timing";
  panel.innerHTML =
    '<div class="timing-top"><h2>' +
    t("Button latency on Pi", "Latence tlačítek na Pi") +
    '</h2><small></small></div><div class="timing-content"><div class="timing-bars" role="img"></div><dl>' +
    [t("Median", "Medián"), "P95", t("Max", "Maximum")]
      .map((s) => "<div><dt>" + s + "</dt><dd>–</dd></div>")
      .join("") +
    "</dl></div><details><summary>" +
    t("What does this measure?", "Jak se latence měří?") +
    "</summary><p>" +
    t(
      "Each bar is one press or release, from reading the DualSense report on the Pi to a successful Bluetooth socket send for the Switch. The last 64 changes are shown, oldest first. P95 is the time that 95% of samples met or beat. Radio delivery, game processing and display time are excluded.",
      "Každý sloupec znamená jeden stisk nebo uvolnění. Měříme od přečtení zprávy z DualSense na Pi po úspěšné předání dat do Bluetooth pro Switch. Graf ukazuje posledních 64 změn, nejnovější vpravo. P95 je čas, do kterého se vešlo 95 % změn. Přenos vzduchem, hra a displej se nezapočítávají.",
    ) +
    "</p></details>";
  document.querySelector(".grid").after(panel);
  const bars = panel.querySelector(".timing-bars");
  const count = panel.querySelector("small");
  const labels = panel.querySelectorAll("dd");
  const ms = (us) =>
    (us / 1000).toLocaleString(cs ? "cs-CZ" : "en-US", {
      minimumFractionDigits: us < 100 ? 3 : 2,
      maximumFractionDigits: us < 100 ? 3 : 2,
    }) + " ms";
  let previous;
  function render(s) {
    gain.disabled = false;
    // Only the BT500 serving this pad can supply its button timings.
    panel.hidden = s.route === "native" && s.buttonDelays == null;
    const connected = s.padUp && s.consoleUp && s.active;
    const data = connected ? s.buttonDelays : null;
    const key = JSON.stringify([s.player, connected, data]);
    if (previous === key) return;
    previous = key;
    panel.querySelector("h2").textContent = t("Button latency on Pi", "Latence tlačítek na Pi") +
      (s.player ? " · DualSense " + s.player : "");
    const n = data?.length || 0;
    count.textContent = n ? n + " / 64" : t("No samples", "Bez vzorků");
    const sorted = n ? [...data].sort((a, b) => a - b) : [];
    const metrics = n
      ? [
          (sorted[(n - 1) >> 1] + sorted[n >> 1]) / 2,
          sorted[Math.ceil(n * 0.95) - 1],
          sorted[n - 1],
        ]
      : [];
    labels.forEach((el, i) => (el.textContent = n ? ms(metrics[i]) : "–"));
    const empty = !connected
      ? t("Connect the controller and console.", "Připoj ovladač i konzoli.")
      : data == null
        ? t(
            "Waiting for the bridge. Reconnect after updating.",
            "Čekám na měření. Po aktualizaci ovladač znovu připoj.",
          )
        : t("Press a button on the DualSense.", "Stiskni tlačítko na DualSense.");
    bars.replaceChildren();
    bars.classList.toggle("empty", !n);
    bars.setAttribute(
      "aria-label",
      n ? t("Latest change", "Poslední změna") + " · " + ms(data[n - 1]) : empty,
    );
    if (!n) {
      bars.textContent = empty;
      return;
    }
    const top = Math.max(1000, Math.ceil(metrics[2] / 1000) * 1000);
    data.forEach((value, i) => {
      const bar = document.createElement("i");
      bar.style.gridColumn = 65 - n + i;
      bar.style.height = Math.max(3, (100 * value) / top) + "%";
      bar.title = ms(value);
      bars.append(bar);
    });
  }
  return {
    render,
    preview,
    get revision() {
      return revision;
    },
    get pending() {
      return latest !== null || writing;
    },
  };
})();
