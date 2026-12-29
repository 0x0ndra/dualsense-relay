// Only the browser can install an app. Show the manual path when it cannot prompt.
(() => {
  const { t } = locale;
  const card = document.getElementById("install-app");
  const button = card.querySelector("button");
  const standalone = matchMedia("(display-mode: standalone)");
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  let prompt;
  function show() {
    card.hidden = standalone.matches || !!navigator.standalone;
    button.hidden = !prompt;
    card.querySelector("h2").textContent = t("Install Relay", "Přidat Relay na plochu");
    button.textContent = t("Install", "Nainstalovat");
    card.querySelector("p").textContent = prompt
      ? t("Open the dashboard in its own window. Keep Tailscale connected.",
          "Otevři panel v samostatném okně. Tailscale nech připojený.")
      : ios
        ? t("In Safari, tap Share → Add to Home Screen. Turn on Open as Web App and tap Add.",
            "V Safari klepni na Sdílet → Přidat na plochu. Zapni volbu Otevřít jako webovou aplikaci a klepni na Přidat.")
        : t("Look for Install app or Add to Home Screen in your browser menu. On Mac, use Safari → File → Add to Dock.",
            "V nabídce prohlížeče hledej Instalovat aplikaci nebo Přidat na plochu. Na Macu v Safari zvol Soubor → Přidat do Docku.");
  }
  window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    prompt = event;
    show();
  });
  button.onclick = async () => {
    if (!prompt) return;
    const event = prompt;
    prompt = null;
    button.hidden = true;
    try {
      await event.prompt();
      if ((await event.userChoice).outcome === "accepted") {
        card.hidden = true;
        return;
      }
    } catch { /* Use manual instructions below. */ }
    show();
  };
  window.addEventListener("appinstalled", () => { card.hidden = true; });
  standalone.addEventListener("change", show);
  show();
  if ("serviceWorker" in navigator && window.isSecureContext)
    navigator.serviceWorker.register("/worker.js").catch(() => {
      // The live dashboard also works when a browser blocks service workers.
    });
})();
