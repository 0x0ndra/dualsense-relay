// The short address is for people. All requests use the full paired identity.
const padColors = (() => {
  const { t } = locale;
  const id = mac => "BT · " + mac.slice(-5).toUpperCase();
  const shared = [
    ["ffffff", t("White", "Bílá")], ["fa3757", t("Red", "Červená")],
    ["ff7f29", t("Orange", "Oranžová")], ["34dfac", t("Mint", "Mátová")],
    ["18ceff", t("Cyan", "Tyrkysová")], ["3973ff", t("Blue", "Modrá")],
    ["9457ff", t("Purple", "Fialová")], ["ff65ac", t("Pink", "Růžová")],
  ];
  const fields = [
    ["shell", t("On screen", "V rozhraní"), [shared[0], ["393b43", t("Black", "Černá")], ...shared.slice(1)]],
    ["light", t("Light bar", "Světelná lišta"), [
      ["auto", t("Trigger profile", "Podle spouští")], ["000000", t("Off", "Vypnuto")], ...shared,
    ]],
  ];
  const root = document.createElement("article");
  root.className = "box colors";
  root.hidden = true;
  root.innerHTML = `
    <div class="color-preview" aria-hidden="true"></div>
    <div class="color-options">
      <h2><b></b><small></small></h2>
      ${fields.map(([field, label]) => `<div class="palette" role="group" aria-label="${label}" data-field="${field}">
        <h3>${label}<output></output></h3><div class="swatches"></div></div>`).join("")}
      <small>${t("Saved per controller. A low battery always turns the light red.",
        "Vzhled a osvětlení se ukládají pro každý ovladač zvlášť. Slabou baterii vždy ohlásí červená.")}</small>
    </div>`;
  document.querySelector(".tuning").before(root);
  const image = document.querySelector(".hero img.pad");
  const miniature = image.cloneNode();
  miniature.removeAttribute("class");
  root.querySelector(".color-preview").append(miniature);

  // Photos and the public vector illustration share the original input
  // projections. Only the illustration needs the shell tint.
  const [w,h] = padArt.sourceSize;
  const photo = w === 1200;
  const wing = "M339 96L297 93Q245 92 218 151Q168 255 158 373Q150 443 188 444Q209 448 231 403L277 320Q287 304 307 294A59 59 0 0 1 367 209Z";
  const touch = "M339 95Q450 81 561 95L535 185Q531 201 514 201H386Q369 201 365 185Z";
  const bar = photo
    ? "M453 126L472 226Q478 260 513 260H687Q722 260 728 226L747 126"
    : "M339 103L361 192Q365 210 387 210H513Q535 210 539 192L561 103";
  const holes = keys => keys.map(key => {
    const [px,y,r] = padArt.position("hero",key);
    const x = px > w/2 ? w-px : px;
    return `M${x-r} ${y}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0`;
  }).join("");
  const shell = photo ? "" : `<path fill-rule="evenodd" d="${wing} ${holes(["up","down","left","right"])}"/>
      <path fill-rule="evenodd" transform="translate(${w} 0) scale(-1 1)" d="${wing} ${holes(["circle","cross","triangle","square"])}"/><path d="${touch}"/>`;
  if (photo) {
    // Exclude the white studio floor on the Direct store product shots.
    document.body.insertAdjacentHTML("beforeend", `<svg width="0" height="0" aria-hidden="true">
      <defs><clipPath id="pad-outline"><path d="M170 40H1030V480L968 493Q945 578 865 574L817 451H383L335 574Q255 578 232 493L170 480Z"/></clipPath></defs>
    </svg>`);
  }
  function layers(host, cls) {
    const svg = (name, body) => `<svg class="${cls} paint ${name}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${body}</svg>`;
    host.insertAdjacentHTML("afterbegin", svg(photo ? "edition" : "coat", shell) +
      svg("strip", `<path fill="none" stroke-width="7" d="${bar}"/>`));
  }
  layers(root.querySelector(".color-preview"), "sample");
  layers(document.querySelector(".ds .map-pad"), "diagram");
  layers(image.parentElement, "pad");
  image.after(...image.parentElement.querySelectorAll(".paint"));
  const paints = document.querySelectorAll(".paint");
  const gallery = photo ? padEditions.mount(root, value => save(2,value)) : null;
  let mac, pair, edition, displayed, revision = 0, pending = false;
  const palettes = [...root.querySelectorAll(".palette")];
  palettes[0].hidden = photo;
  palettes.forEach((group,i) => {
    if (group.hidden) return;
    for (const [value,label] of fields[i][2]) {
      const button = document.createElement("button");
      button.type = "button";
      button.title = label;
      button.setAttribute("aria-label", label);
      button.value = value;
      if (value !== "auto") button.style.setProperty("--chip", "#" + value);
      button.onclick = () => save(i, value);
      group.querySelector(".swatches").append(button);
    }
  });
  function paint(colors, item) {
    pair = colors;
    const [shell,light] = colors || ["ffffff","auto"];
    document.body.classList.toggle("use-edition", !!item);
    image.alt = item ? item.name : t("Wireless game controller","Bezdrátový ovladač");
    for (const layer of paints) {
      if (layer.classList.contains("edition")) {
        if (item !== displayed) layer.innerHTML = item ? padEditions.picture(item) : "";
      } else if (layer.classList.contains("coat")) {
        layer.style.display = shell === "ffffff" ? "none" : "";
        layer.style.fill = "#" + shell;
      } else {
        layer.style.display = light === "auto" ? "none" : "";
        layer.style.stroke = layer.style.color = light === "auto" ? "" : "#" + light;
      }
    }
    displayed = item;
    if (!pair) return;
    palettes.forEach((group,i) => {
      for (const b of group.querySelectorAll("button")) {
        const selected = b.value === pair[i];
        b.setAttribute("aria-pressed", String(selected));
        if (selected) group.querySelector("output").textContent = b.title;
      }
    });
  }
  paint(null);
  function update(s) {
    if (pending) return;
    const pad = s.route === "native" && s.padProfile;
    root.hidden = !pad?.colors;
    if (root.hidden) {
      if (mac) {
        gallery?.(s,null);
        paint(null);
      }
      mac = null;
      return;
    }
    mac = s.pads[pad.index];
    edition = pad.edition ?? null;
    root.querySelector("b").textContent = "DualSense " + s.player + " · " +
      (photo ? t("Design", "Vzhled") : t("Colors", "Barvy"));
    root.querySelector("h2 small").textContent = id(mac);
    const item = gallery?.(s,mac);
    if (item !== displayed || pair?.join() !== pad.colors.join()) paint(pad.colors,item);
  }
  async function save(i, value) {
    const isEdition = i === 2;
    const base = isEdition ? edition : pair[i];
    if (saving || pending || value === base) return;
    pending = root.inert = true;
    try {
      const field = isEdition ? "edition" : fields[i][0];
      const result = await request({action:"pro2Color", mac, field, value, base});
      if (!result.ok || (isEdition ? result.edition !== value : result.colors?.[i] !== value))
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
