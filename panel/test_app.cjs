// A real secure-context service worker on loopback, with no connection to a Pi.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");

(async () => {
  let denied = false;
  const server = http.createServer((req, res) => {
    const name = req.url === "/" ? "index.html" : path.basename(req.url);
    const file = path.join(__dirname, "public", name);
    if (denied || !fs.existsSync(file)) {
      res.writeHead(403);
      return res.end("Access denied");
    }
    const types = {js:"text/javascript", css:"text/css", html:"text/html", png:"image/png",
      svg:"image/svg+xml", webmanifest:"application/manifest+json", woff2:"font/woff2"};
    res.writeHead(200, {
      "Content-Type": types[name.split(".").pop()],
      "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
      "Cache-Control":"no-store",
    });
    res.end(fs.readFileSync(file));
  });
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN});
  try {
    await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
    const url = "http://127.0.0.1:" + server.address().port + "/";
    const context = await browser.newContext({locale:"cs-CZ", userAgent:"iPhone Safari"});
    const page = await context.newPage();
    page.setDefaultTimeout(6000);
    await page.goto(url + "#settings");
    await page.waitForFunction(async () => !!(await navigator.serviceWorker.getRegistration())?.active);
    await page.reload();
    assert.ok(await page.evaluate(() => !!navigator.serviceWorker.controller));
    const info = await page.evaluate(async () => {
      const manifest = await (await fetch(document.querySelector('link[rel="manifest"]').href)).json();
      for (const icon of manifest.icons) {
        const image = new Image();
        image.src = icon.src;
        await image.decode();
        if (image.naturalWidth+"x"+image.naturalHeight !== icon.sizes) throw Error(icon.src);
      }
      return manifest;
    });
    assert.equal(info.start_url, "/");
    assert.equal(info.display, "standalone");
    assert.match(await page.locator("#install-app p").innerText(), /Sdílet/);
    await page.evaluate(() => {
      const install = new Event("beforeinstallprompt", {cancelable:true});
      install.prompt = async () => { window.prompted = true; };
      install.userChoice = Promise.resolve({outcome:"accepted"});
      dispatchEvent(install);
    });
    await page.locator("#install-app button").click();
    assert.ok(await page.evaluate(() => window.prompted));
    assert.ok(await page.locator("#install-app").isHidden());
    assert.deepEqual(await page.evaluate(() => caches.keys()), []);
    denied = true;
    const rejected = await page.reload();
    assert.equal(rejected.status(),403);
    assert.equal(await page.locator("body").innerText(),"Access denied");
    denied = false;
    await context.setOffline(true);
    await page.goto(url);
    assert.match(await page.locator("h1").innerText(), /Offline/);
    assert.equal(await page.locator("form").count(),0);
    await context.setOffline(false);
    await page.locator("a").click();
    await page.locator("#overview").waitFor();
    console.log("OK install, icons, access revocation, offline page and recovery");
  } finally {
    await browser.close();
    server.close();
  }
})().catch(err => {console.error(err); process.exitCode = 1;});
