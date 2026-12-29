// Local, front-facing product photos. Each frame places the original image
// into the same 1200 × 675 coordinate system as the live input artwork.
const padEditions = (() => {
  const { t } = locale;
  const standard = [-7,-6,1214,683];
  const direct = [71,-55,1060,795];
  const limited = [120,68,960,540];
  const wolverine = [134,-14,932,699];
  const groups = [
    [t("Colors", "Barvy"), [
      ["white","White","ffffff"],
      ["midnight","Midnight Black","393b43"], ["cosmic","Cosmic Red","c11a56"],
      ["starlight","Starlight Blue","56baff"], ["nova","Nova Pink","ff559e"],
      ["galactic","Galactic Purple","7342d7"], ["camo","Gray Camouflage","928d88"],
      ["cobalt","Cobalt Blue","405bf9"], ["volcanic","Volcanic Red","ea2038",direct],
      ["sterling","Sterling Silver","c3cadb"], ["teal","Chroma Teal","3be6c5"],
      ["pearl","Chroma Pearl","e8d7f0"], ["indigo","Chroma Indigo","9473ff"],
      ["techno","Techno Red","ff3545"], ["remix","Remix Green","c5fc42"],
      ["rhythm","Rhythm Blue","0abcf9"], ["graphite","Graphite Gray","677599"],
      ["emerald","Emerald Green","00a893"], ["flare","Flare Orange","ff712b"],
    ]],
    [t("Limited editions", "Limitované"), [
      ["wolverine","Wolverine · Battle Yellow","ffbc12",wolverine],
      ["adamantium","Wolverine · Adamantium","dbd7ce",wolverine],
      ["gtablack","GTA VI · Black","ba79ff",[124,71,954,537]],
      ["gtawhite","GTA VI · White","ffa5f3",limited],
      ["lastofus","The Last of Us","d0ceda",direct],
      ["yotei","Ghost of Yōtei · Gold","edc47a",limited],
      ["gt","Gran Turismo · 30th","f0f3ff",limited],
      ["bond","007 First Light","e6ba71",limited],
      ["marathon","Marathon","dbff36",limited],
      ["lisa","LISA","ebc8f2",limited],
    ]],
    ["Edge", [
      ["edge","DualSense Edge · White","e0e8ff",[32,9,1150,647]],
      ["edgeblack","DualSense Edge · Midnight Black","5e6170",[64,-48,1074,806]],
    ]],
    [t("Custom", "Vlastní"), [
      ["resident","Resident Evil · Umbrella","f03d36",[94,45,1012,570]],
    ]],
  ];
  const entries = new Map(groups.flatMap(([group,items]) =>
    items.map(([key,name,color,frame=standard]) => [key,{key,name,group,color,frame}])));
  const legacy = { "393b43":"midnight", fa3757:"volcanic", ff7f29:"flare", "34dfac":"teal",
    "18ceff":"rhythm", "3973ff":"cobalt", "9457ff":"galactic", ff65ac:"nova" };
  const path = key => key === "white" ? "/dualsense.png" : "/edition-" + key + ".png";
  function select(pad) {
    return entries.get(pad?.edition || legacy[pad?.colors?.[0]]) || entries.get("white");
  }
  const photoView = padArt.sourceSize[0] === 1200;
  let photos = new Set();
  function picture(item) {
    // Match D-pad and face-button centers when only some photos are installed.
    if (!photos.has(item.key)) {
      const drawing = padIllustrations(item);
      return photoView ? `<g transform="translate(52 -15) scale(1.217)">${drawing}</g>` : drawing;
    }
    const [x,y,w,h] = item.frame;
    const mask = item.frame === direct || item.key === "edgeblack" ? ' clip-path="url(#pad-outline)"' : "";
    const image = `<g${mask}><image x="${x}" y="${y}" width="${w}" height="${h}" href="${path(item.key)}"/></g>`;
    return photoView ? image : `<g transform="scale(.822) translate(-52 15)">${image}</g>`;
  }
  function mount(root, save) {
    const pick = document.createElement("section");
    pick.className = "edition-pick";
    pick.innerHTML = `<div class="edition-name"><div><small></small><strong></strong></div>
      <button type="button" aria-haspopup="dialog">${t("All designs","Všechny edice")}<span></span></button></div>
      <div class="favorites"></div>`;
    root.querySelector(".palette").before(pick);
    const dialog = document.createElement("dialog");
    dialog.className = "edition-dialog";
    dialog.setAttribute("aria-labelledby","edition-title");
    dialog.innerHTML = `<div class="edition-head"><h2 id="edition-title"></h2>
      <button aria-label="${t("Close","Zavřít")}" type="button">×</button></div>
      <div class="edition-tabs"></div><div class="edition-grid"></div>`;
    document.body.append(dialog);
    const grid = dialog.querySelector(".edition-grid"), tabs = dialog.querySelector(".edition-tabs");
    const open = pick.querySelector("button");
    let current, identity, available, category, featuredItem, catalog;
    function showFavorites() {
      if (!current || current === featuredItem || document.getElementById("settings").hidden) return;
      const featured = new Set([current.key,"wolverine","gtablack","lastofus","edge","resident"]);
      pick.querySelector(".favorites").replaceChildren(...Array.from(featured)
        .map(k => entries.get(k)).filter(v => available.includes(v)).map(v => tile(v,true)));
      featuredItem = current;
    }
    function tile(item, compact) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.edition = item.key;
      button.title = item.name;
      button.setAttribute("aria-label",item.name);
      button.setAttribute("aria-pressed",String(item === current));
      button.style.setProperty("--accent","#"+item.color);
      button.innerHTML = `<svg viewBox="${photoView ? "150 46 900 578" : "125 48 650 417"}" aria-hidden="true">${picture(item)}</svg>`;
      if (!compact) button.append(item.name);
      button.onclick = () => {
        if (dialog.open) dialog.close();
        if (item !== current) save(item.key);
      };
      return button;
    }
    function filter(label) {
      category = label;
      for (const b of tabs.children) b.setAttribute("aria-pressed",String(b.textContent === label));
      grid.replaceChildren(...available.filter(item => item.group === category).map(item => tile(item,false)));
      grid.scrollTop = 0;
    }
    open.onclick = () => {
      tabs.replaceChildren(...Array.from(new Set(available.map(item => item.group)), label => {
        const button = document.createElement("button");
        button.textContent = label;
        button.onclick = () => filter(label);
        return button;
      }));
      filter(current.group);
      dialog.showModal();
    };
    dialog.querySelector(".edition-head button").onclick = () => dialog.close();
    dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
    window.addEventListener("hashchange", () => {
      dialog.close();
      requestAnimationFrame(showFavorites);
    });
    return (s, mac) => {
      if (identity !== mac) dialog.close();
      identity = mac;
      if (!mac) {
        current = null;
        return null;
      }
      const keys = s.pro2?.editions || [];
      const installed = s.pro2?.photos || [];
      const signature = keys.join() + "|" + installed.join();
      if (catalog !== signature) {
        catalog = signature;
        photos = new Set(installed);
        available = [...entries.values()].filter(item => item.key === "white" || keys.includes(item.key));
        current = featuredItem = null;
        dialog.close();
      }
      let item = select(s.padProfile);
      if (!available.includes(item)) item = entries.get("white");
      dialog.querySelector("h2").textContent = "DualSense " + s.player + " · " + t("Design", "Vzhled");
      if (item !== current) {
        current = item;
        pick.querySelector("small").textContent = item.group;
        pick.querySelector("strong").textContent = item.name;
        open.querySelector("span").textContent = available.length;
        showFavorites();
        if (dialog.open) filter(category);
        root.style.setProperty("--accent","#"+item.color);
      }
      return item;
    };
  }
  return { mount, picture, select };
})();
