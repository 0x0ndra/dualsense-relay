// Pick a language before any of the dashboard modules create their controls.
const locale = (() => {
  const valid = (value) => value === "cs" || value === "en";
  const storageKey = "relay.language";
  const url = new URL(location.href);
  let selected = url.searchParams.get("lang");
  if (!valid(selected)) {
    try {
      selected = localStorage.getItem(storageKey);
    } catch {
      /* Private browsing. */
    }
  }
  const lang = valid(selected) ? selected : /^cs\b/i.test(navigator.language) ? "cs" : "en";
  document.documentElement.lang = lang;
  const cs = lang === "cs";
  const t = (en, cz) => (cs ? cz : en);

  // Only translate static markup. Never rewrite device names or render API text as HTML.
  const labels = {
    "Main navigation": "Hlavní navigace",
    Overview: "Přehled",
    "Button map": "Mapa",
    Devices: "Zařízení",
    Settings: "Nastavení",
    "Bridge power": "Ovládání mostu",
    "Pause or resume the bridge": "Pozastavit nebo zapnout most",
    Bridge: "Most",
    Checking: "Ověřuji",
    "Wireless game controller": "Bezdrátový ovladač",
    Manage: "Spravovat",
    "Input interval": "Interval vstupů",
    "About the input interval": "O intervalu vstupů",
    Now: "Teď",
    Console: "Konzole",
    "Manage console": "Spravovat konzoli",
    "Controller feedback": "Odezva ovladače",
    Edit: "Upravit",
    Vibration: "Vibrace",
    "L2 / R2 triggers": "Spouště L2 / R2",
    Gyroscope: "Gyroskop",
    Controllers: "Ovladače",
    Add: "Přidat",
    "Save multiple controllers and select one for each session.":
      "Můžeš uložit více ovladačů. Pro hraní vyber jeden z nich.",
    Pair: "Spárovat",
    "The Pi appears as an original Nintendo Switch Pro Controller.":
      "Konzole vidí Raspberry Pi jako původní Nintendo Switch Pro Controller.",
    Reconnect: "Znovu připojit",
    Feedback: "Zpětná vazba",
    "Default trigger profile": "Výchozí profil spouští",
    Off: "Vypnuto",
    Resistance: "Odpor",
    Reactive: "Reaktivní",
    Click: "Cvaknutí",
    "Trigger strength": "Síla spouští",
    "Vibrate on profile change": "Vibrace při změně profilu",
    Controls: "Ovládání",
    "Motion controls in games with gyro support.":
      "Pohybové ovládání ve hrách s podporou gyroskopu.",
    "Stick dead zone": "Mrtvá zóna páček",
    "Increase this if the sticks drift when released.":
      "Zvyš hodnotu, pokud se páčky po uvolnění samy vychylují.",
    "Idle timeout": "Odpojit při nečinnosti",
    "Counts from the last button or stick movement.": "Čas od posledního stisku nebo pohybu páčky.",
    Defaults: "Výchozí",
    "Save changes": "Uložit změny",
    "Additional devices": "Další zařízení",
    "Copy the Tailscale IPv4 address from a trusted device. Anyone using it will have full control of the bridge. Only the original admin device can change this list.":
      "Zadej Tailscale IPv4 adresu důvěryhodného zařízení. Každý, kdo ho používá, bude mít plný přístup k mostu. Seznam lze měnit jen z původního zařízení správce.",
    "Tailscale IP address": "IP adresa v Tailscale",
    Allow: "Povolit",
    "Loading…": "Načítám…",
    "How to play": "Jak hrát",
  };
  if (cs) {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const key = node.data.trim().replace(/\s+/g, " ");
      if (Object.hasOwn(labels, key)) node.data = node.data.replace(node.data.trim(), labels[key]);
    }
    for (const attr of ["aria-label", "alt", "title"]) {
      for (const node of document.querySelectorAll("[" + attr + "]")) {
        const key = node.getAttribute(attr);
        if (Object.hasOwn(labels, key)) node.setAttribute(attr, labels[key]);
      }
    }
  }
  const languages = document.querySelector(".languages");
  languages.setAttribute("aria-label", t("Language", "Jazyk"));
  for (const button of languages.querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.lang === lang));
  }
  function change(next) {
    if (!valid(next) || next === lang) return;
    try {
      localStorage.setItem(storageKey, next);
    } catch {
      /* The URL works without storage. */
    }
    const target = new URL(location.href);
    target.searchParams.set("lang", next);
    location.replace(target.href);
  }
  const errors = {
    "The bridge failed to start. Try enabling it again.":
      "Most se nespustil. Zkus ho znovu zapnout.",
    "Check the supplied values.": "Zkontroluj zadané údaje.",
    "The bridge manager is unavailable.": "Správa Pi teď neodpovídá.",
    "Bluetooth adapter disconnected.": "Bluetooth adaptér byl odpojen.",
    "Operation failed. Check the connection and try again.":
      "Akce se nepovedla. Zkontroluj připojení a zkus to znovu.",
    "Pairing timed out. Open Change Grip/Order on the console and try again.":
      "Konzole nepotvrdila připojení včas. Otevři Change Grip/Order a opakuj párování.",
    "Color changed in another tab.": "Barva se mezitím změnila v jiné kartě.",
    "Mapping changed in another tab. Reload the current layout.":
      "Mapu změnilo jiné zařízení. Načti aktuální rozložení.",
    "Scan timed out. Hold Create and PS until the light flashes rapidly and retry.":
      "Čas vypršel. Podrž Create a PS do rychlého blikání a opakuj hledání.",
    "Invalid selection or another operation is running.": "Neplatná volba nebo probíhá jiná akce.",
    "Could not read Bluetooth status.": "Stav Bluetooth se nepodařilo načíst.",
    "The device did not identify as a DualSense.": "Zařízení nebylo rozpoznáno jako DualSense.",
    "Invalid pairing response.": "Neplatná odpověď při párování.",
    "The console disconnected. Pair again.": "Konzole se odpojila. Zopakuj párování.",
    "The Pi could not remove this controller.": "Pi nedokázalo odstranit ovladač.",
  };
  function error(message) {
    return cs && Object.hasOwn(errors, message) ? errors[message] : message;
  }
  return { lang, t, change, error };
})();
