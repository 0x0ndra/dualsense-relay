// No caches, background polling or replay. Leave API and input streams alone.
self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET" || request.mode !== "navigate" ||
      new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(fetch(request).catch(() => {
    const cs = /^cs\b/i.test(self.navigator.language);
    const message = cs ? "Zkontroluj připojení k Tailscale a Raspberry Pi." :
      "Check your Tailscale connection and Raspberry Pi.";
    return new Response(`<!doctype html><html lang="${cs ? "cs" : "en"}">
      <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Relay · Offline</title>
      <style>body{background:#101113;color:#fff;font:16px/1.6 system-ui;margin:16vh 9vw}a{color:#bef764}</style>
      <h1>Relay · Offline</h1><p>${message}</p><a href="/">${cs ? "Zkusit znovu" : "Try again"}</a></html>`,
      {status:503,headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}});
  }));
});
