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
        "Barvy se ukládají pro každý ovladač zvlášť. Slabou baterii vždy ohlásí červená.")}</small>
    </div>`;
  document.querySelector(".tuning").before(root);
  const image = document.querySelector(".hero img.pad");
  const miniature = image.cloneNode();
  miniature.removeAttribute("class");
  root.querySelector(".color-preview").append(miniature);

  // Follow the same art coordinates as the live input layer. Only the shell
  // is tinted. Clear buttons, sticks and live input markers sit outside it.
  const [w,h] = padArt.sourceSize;
  const photo = w === 1200;
  const wing = photo
    ? "M449 121Q441 110 423 112Q367 117 314 131C264 241 229 369 240 476Q246 540 271 559Q300 584 311 547C341 451 377 357 431 292Q472 251 467 221Z"
    : "M339 96L297 93Q245 92 218 151Q168 255 158 373Q150 443 188 444Q209 448 231 403L277 320Q287 304 307 294A59 59 0 0 1 367 209Z";
  const touch = photo
    ? "M461 111Q600 90 739 111Q747 120 743 139L723 229Q716 257 686 257H514Q483 257 476 229L456 132Q454 119 461 111Z"
    : "M339 95Q450 81 561 95L535 185Q531 201 514 201H386Q369 201 365 185Z";
  const bar = photo
    ? "M453 126L472 226Q478 260 513 260H687Q722 260 728 226L747 126"
    : "M339 103L361 192Q365 210 387 210H513Q535 210 539 192L561 103";
  const holes = keys => keys.map(key => {
    const [px,y,r] = padArt.position("hero",key);
    const x = px > w/2 ? w-px : px;
    return `M${x-r} ${y}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0`;
  }).join("");
  function layers(host, cls) {
    const svg = (name, body) => `<svg class="${cls} paint ${name}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${body}</svg>`;
    host.insertAdjacentHTML("afterbegin", svg("coat", `<path fill-rule="evenodd" d="${wing} ${holes(["up","down","left","right"])}"/>
      <path fill-rule="evenodd" transform="translate(${w} 0) scale(-1 1)" d="${wing} ${holes(["circle","cross","triangle","square"])}"/><path d="${touch}"/>`) +
      svg("strip", `<path fill="none" stroke-width="7" d="${bar}"/>`));
  }
  layers(root.querySelector(".color-preview"), "sample");
  layers(document.querySelector(".ds .map-pad"), "diagram");
  layers(image.parentElement, "pad");
  // A hero image is a positioned sibling. Keep the paint above it, below input.
  image.after(...image.parentElement.querySelectorAll(".paint"));
  const paints = document.querySelectorAll(".paint");
  let mac, pair, revision = 0, pending = false;
  paint(null);
  const palettes = [...root.querySelectorAll(".palette")];
  palettes.forEach((group,i) => {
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
  function paint(colors) {
    pair = colors;
    const [shell,light] = colors || ["ffffff","auto"];
    for (const layer of paints) {
      const coat = layer.classList.contains("coat");
      layer.style.display = (coat ? shell === "ffffff" : light === "auto") ? "none" : "";
      if (coat) layer.style.fill = "#" + shell;
      else layer.style.stroke = light === "auto" ? "" : "#" + light;
    }
    if (!pair) return;
    palettes.forEach((group,i) => {
      for (const b of group.querySelectorAll("button")) {
        const selected = b.value === pair[i];
        b.setAttribute("aria-pressed", String(selected));
        if (selected) group.querySelector("output").textContent = b.title;
      }
    });
  }
  function update(s) {
    if (pending) return;
    const pad = s.route === "native" && s.padProfile;
    root.hidden = !pad?.colors;
    if (root.hidden) {
      if (mac) paint(null);
      mac = null;
      return;
    }
    mac = s.pads[pad.index];
    root.querySelector("b").textContent = "DualSense " + s.player + " · " + t("Colors", "Barvy");
    root.querySelector("h2 small").textContent = id(mac);
    if (pair?.join() !== pad.colors.join()) paint(pad.colors);
  }
  async function save(i, value) {
    if (saving || pending || value === pair[i]) return;
    pending = root.inert = true;
    try {
      const result = await request({action:"pro2Color", mac, field:fields[i][0], value, base:pair[i]});
      if (!result.ok || !result.colors) throw Error(t("Save not confirmed.", "Uložení se nepotvrdilo."));
      revision++;
      if (state.pads[state.padProfile?.index] === mac) {
        state.padProfile.colors = result.colors;
        radioPanel.render(state);
        paint(result.colors);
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
