// The short address is for people. All requests use the full paired identity.
const padColors = (() => {
  const { t } = locale;
  const id = mac => "BT · " + mac.slice(-5).toUpperCase();
  const lights = [
    ["auto", t("Trigger profile", "Podle spouští")], ["000000", t("Off", "Vypnuto")],
    ["ffffff", t("White", "Bílá")], ["fa3757", t("Red", "Červená")],
    ["ff7f29", t("Orange", "Oranžová")], ["34dfac", t("Mint", "Mátová")],
    ["18ceff", t("Cyan", "Tyrkysová")], ["3973ff", t("Blue", "Modrá")],
    ["9457ff", t("Purple", "Fialová")], ["ff65ac", t("Pink", "Růžová")],
  ];
  const lightLabel = t("Light bar", "Světelná lišta");
  const root = document.createElement("article");
  root.className = "box colors";
  root.hidden = true;
  root.innerHTML = `
    <div class="color-preview" aria-hidden="true"></div>
    <div class="color-options">
      <h2><b></b><small></small></h2>
      <button type="button" class="identify"><svg width="20" height="20" viewBox="0 0 24 24"
        fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
        <rect x="8" y="5" width="8" height="14" rx="3"/><path d="M5 8Q3 12 5 16M19 8Q21 12 19 16M2 6Q-1 12 2 18M22 6Q25 12 22 18"/>
      </svg><span></span></button>
      <div class="palette" role="group" aria-label="${lightLabel}" data-field="light">
        <h3>${lightLabel}<output></output></h3><div class="swatches"></div>
      </div>
      <small>${t("Saved per controller. A low battery always turns the light red.",
        "Vzhled a osvětlení se ukládají pro každý ovladač zvlášť. Slabou baterii vždy ohlásí červená.")}</small>
    </div>`;
  document.querySelector(".tuning").before(root);
  const image = document.querySelector(".hero img.pad");
  const miniature = image.cloneNode();
  miniature.removeAttribute("class");
  root.querySelector(".color-preview").append(miniature);

  // The light bar uses the same projection as the live input markers.
  const [w,h] = padArt.sourceSize;
  const photo = w === 1200;
  const bar = photo
    ? "M453 126L472 226Q478 260 513 260H687Q722 260 728 226L747 126"
    : "M339 103L361 192Q365 210 387 210H513Q535 210 539 192L561 103";
  // Exclude the white studio floor on the Direct store product shots.
  document.body.insertAdjacentHTML("beforeend", `<svg width="0" height="0" aria-hidden="true">
      <defs><clipPath id="pad-outline"><path d="M170 40H1030V480L968 493Q945 578 865 574L817 451H383L335 574Q255 578 232 493L170 480Z"/></clipPath></defs>
    </svg>`);
  function layers(host, cls) {
    const svg = (name, body) => `<svg class="${cls} paint ${name}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${body}</svg>`;
    host.insertAdjacentHTML("afterbegin", svg("edition", "") +
      svg("strip", `<path fill="none" stroke-width="7" d="${bar}"/>`));
  }
  layers(root.querySelector(".color-preview"), "sample");
  layers(document.querySelector(".ds .map-pad"), "diagram");
  layers(image.parentElement, "pad");
  image.after(...image.parentElement.querySelectorAll(".paint"));
  const paints = document.querySelectorAll(".paint");
  const gallery = padEditions.mount(root, value => save("edition",value));
  const identify = root.querySelector(".identify");
  let locating = false;
  identify.onclick = async () => {
    if (locating || pending || saving || !mac) return;
    const target = mac;
    locating = identify.disabled = true;
    try {
      const {ok} = await request({action:"identify", mac:target});
      if (target === mac) toast(ok
        ? t("Vibration sent.", "Vibrace odeslána.")
        : t("No response. Check the controller and try again.", "Ovladač neodpověděl. Zkus to znovu."));
    } catch (e) {
      toast(e.message);
    } finally {
      setTimeout(() => {
        locating = false;
        update(state);
      }, 1100);
    }
  };
  let mac, pair, edition, displayed, revision = 0, pending = false;
  const palette = root.querySelector(".palette");
  for (const [value,label] of lights) {
    const button = document.createElement("button");
    button.type = "button";
    button.title = label;
    button.setAttribute("aria-label", label);
    button.value = value;
    if (value !== "auto") button.style.setProperty("--chip", "#" + value);
    button.onclick = () => save("light", value);
    palette.querySelector(".swatches").append(button);
  }
  function paint(colors, item) {
    pair = colors;
    const [,light] = colors || ["ffffff","auto"];
    document.body.classList.toggle("use-edition", !!item);
    image.alt = item ? item.name : t("Wireless game controller","Bezdrátový ovladač");
    for (const layer of paints) {
      if (layer.classList.contains("edition")) {
        if (item !== displayed) layer.innerHTML = item ? padEditions.picture(item) : "";
      } else {
        layer.style.display = light === "auto" ? "none" : "";
        layer.style.stroke = layer.style.color = light === "auto" ? "" : "#" + light;
      }
    }
    displayed = item;
    if (!pair) return;
    for (const b of palette.querySelectorAll("button")) {
      const selected = b.value === light;
      b.setAttribute("aria-pressed", String(selected));
      if (selected) palette.querySelector("output").textContent = b.title;
    }
  }
  function update(s) {
    if (pending) return;
    const pad = s.route === "native" && s.padProfile;
    root.hidden = !pad?.colors;
    if (root.hidden) {
      if (mac) {
        gallery(s,null);
        paint(null);
      }
      mac = null;
      return;
    }
    mac = s.pads[pad.index];
    const muted = s.settings.DS_RUMBLE === 0;
    identify.disabled = locating || !pad.connected || !s.active || muted;
    identify.querySelector("span").textContent = !pad.connected || !s.active
      ? t("Controller offline", "Ovladač je odpojený")
      : muted ? t("Vibration off", "Vibrace jsou vypnuté")
      : t("Identify by vibration", "Najít vibrací");
    edition = pad.edition ?? null;
    root.querySelector("b").textContent = "DualSense " + s.player + " · " +
      t("Design", "Vzhled");
    root.querySelector("h2 small").textContent = id(mac);
    const item = gallery(s,mac);
    if (item !== displayed || pair?.join() !== pad.colors.join()) paint(pad.colors,item);
  }
  async function save(field, value) {
    const isEdition = field === "edition";
    const base = isEdition ? edition : pair[1];
    if (saving || pending || value === base) return;
    pending = root.inert = true;
    try {
      const result = await request({action:"pro2Color", mac, field, value, base});
      if (!result.ok || (isEdition ? result.edition !== value : result.colors?.[1] !== value))
        throw Error(t("Save not confirmed.", "Uložení se nepotvrdilo."));
      revision++;
      if (state.pads[state.padProfile?.index] === mac) {
        if (isEdition) state.padProfile.edition = value;
        else state.padProfile.colors = result.colors;
        radioPanel.render(state);
      }
    } catch (e) {
      toast(e.message);
    } finally {
      pending = root.inert = false;
      update(state);
      poll();
    }
  }
  return { update, id, get pending() { return pending; }, get revision() { return revision; } };
})();
