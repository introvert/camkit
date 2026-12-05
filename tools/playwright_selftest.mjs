#!/usr/bin/env node
// camkit end-to-end test under a real Playwright client.
//
// The raw self-test (fingerprint_selftest.py) drives Playwright.app directly.
// This one goes through the Playwright protocol, which sends its own user
// agent, screen size and geolocation, to check that the persona still holds:
//
//   node tools/playwright_selftest.mjs [executable]
//
// Needs playwright-core 1.62 (npm i playwright-core@1.62.0); set
// PLAYWRIGHT_CORE to its path if it is not in build/pwclient.
import { createRequire } from 'node:module';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const require = createRequire(import.meta.url);
const { webkit } = require(process.env.PLAYWRIGHT_CORE || path.join(root, 'build/pwclient/node_modules/playwright-core'));
const executablePath = process.argv[2] || path.join(root, 'scripts/pw_run.sh');

const PAGE = `<!doctype html><title>camkit</title><script>
window.collect = async () => {
  const w = new Worker(URL.createObjectURL(new Blob(['postMessage(navigator.userAgent)'])));
  const workerUA = await new Promise(r => { w.onmessage = e => r(e.data); setTimeout(() => r(null), 3000); });
  return {
    ua: navigator.userAgent, workerUA, webdriver: navigator.webdriver,
    screen: [screen.width, screen.height, screen.availHeight], inner: [innerWidth, innerHeight], outer: [outerWidth, outerHeight],
    tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
    globals: Object.getOwnPropertyNames(window).filter(n => /playwright|__pw|webdriver/i.test(n)),
  };
};
window.position = () => new Promise(r => navigator.geolocation.getCurrentPosition(
  p => r({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, ts: p.timestamp, now: Date.now() }),
  e => r({ error: e.code + ' ' + e.message }), { timeout: 5000 }));
</script>`;

const headers = [];
const server = http.createServer((req, res) => {
  headers.push(req.headers['user-agent']);
  res.writeHead(200, { 'content-type': 'text/html' });
  res.end(PAGE);
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const url = `http://127.0.0.1:${server.address().port}/`;

const checks = [];
const check = (name, ok, detail) => checks.push({ name, ok: !!ok, detail });

async function run(args, contextOptions = {}) {
  const browser = await webkit.launch({ executablePath, args });
  try {
    const context = await browser.newContext(contextOptions);
    const page = await context.newPage();
    headers.length = 0;
    await page.goto(url);
    const data = await page.evaluate(() => window.collect());
    data.httpUA = headers[0];
    return { browser, context, page, data };
  } catch (e) {
    await browser.close();
    throw e;
  }
}

try {
  // Persona with AFP off so the screen and window chrome are the persona's.
  const persona = ['--fingerprint=alpha', '--fingerprint-afp=0', '--fingerprint-screen=1512x982',
                   '--fingerprint-timezone=Europe/Paris', '--fingerprint-geolocation=48.8566,2.3522,25'];
  {
    const { browser, context, page, data } = await run(persona, { permissions: ['geolocation'] });
    check('UA is the persona Safari, not Playwright\'s default', /Version\/27\.1 Safari\/605\.1\.15$/.test(data.ua), data.ua);
    check('HTTP User-Agent matches navigator.userAgent', data.httpUA === data.ua, [data.httpUA, data.ua]);
    check('worker UA matches page UA', data.workerUA === data.ua, data.workerUA);
    check('navigator.webdriver is false under Playwright', data.webdriver === false, data.webdriver);
    check('screen is the persona\'s, not Playwright\'s 1280x720', data.screen[0] === 1512 && data.screen[1] === 982, data.screen);
    check('outerHeight includes Safari\'s toolbar', data.outer[1] === data.inner[1] + 80, [data.inner, data.outer]);
    check('timezone from the persona', data.tz === 'Europe/Paris', data.tz);
    check('no Playwright globals in the main world', data.globals.length === 0, data.globals);
    const pos = await page.evaluate(() => window.position());
    check('geolocation from the persona', Math.abs(pos.lat - 48.8566) < 1e-6 && Math.abs(pos.lon - 2.3522) < 1e-6 && pos.acc === 25, pos);
    check('geolocation timestamp is now', Math.abs(pos.ts - pos.now) < 60000, pos);
    await context.setGeolocation({ latitude: 35.6762, longitude: 139.6503, accuracy: 10 });
    const pos2 = await page.evaluate(() => window.position());
    check('context.setGeolocation still overrides the persona', Math.abs(pos2.lat - 35.6762) < 1e-6, pos2);
    await browser.close();
  }
  // Playwright's hasTouch still gives a touch device (the persona only drops the build's default).
  {
    const { browser, page } = await run(['--fingerprint=alpha'], { hasTouch: true });
    const touch = await page.evaluate(() => ['ontouchstart' in window, typeof TouchEvent, matchMedia('(pointer: coarse)').matches]);
    check('hasTouch: touch APIs and coarse pointer come back', touch[0] && touch[1] === 'function', touch);
    await browser.close();
  }
  // Stock Playwright WebKit for contrast: Playwright's own UA and screen.
  {
    const { browser, data } = await run([]);
    check('stock: Playwright still drives the build (control run)', data.ua.includes('AppleWebKit/605.1.15'), data.ua);
    check('stock: webdriver is true (what the persona hides)', data.webdriver === true, data.webdriver);
    await browser.close();
  }
} finally {
  server.close();
}

let failed = 0;
for (const c of checks) {
  console.log(`${c.ok ? 'PASS' : 'FAIL'}  ${c.name}${c.ok ? '' : '\n      ' + JSON.stringify(c.detail)}`);
  failed += !c.ok;
}
console.log(`\n${checks.length - failed}/${checks.length} checks pass`);
process.exit(failed ? 1 : 0);
