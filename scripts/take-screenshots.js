// Retake the repo screenshots from the REAL frontend (static export of
// the exact repo code), styled, via Chromium. Same file:// + interception
// approach as video/work/record.js (assets served from the export dir).
//
// Usage: NODE_PATH=<repo>/web/node_modules node scripts/take-screenshots.js
// Writes screenshots/01..07-*.png (1280x720 PNG).
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

const ROOT = '/home/hatch/workspace/slopgate';
const OUT = `${ROOT}/video/work/web-export/out`;
const LIVE_OUT = `${ROOT}/video/work/web-export-live/out`;
const SHOTS = `${ROOT}/screenshots`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const CT = {
  '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json',
  '.txt': 'text/x-component', '.html': 'text/html', '.png': 'image/png',
  '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.woff': 'font/woff',
};
const CHROME_ARGS = [
  '--no-sandbox', '--disable-dev-shm-usage', '--hide-scrollbars',
  '--force-device-scale-factor=1', '--window-size=1280,720',
  '--allow-file-access-from-files',
  '--hatch-webgl-allowed-domains-file=/var/lib/hatch-browser/rootfs-base/usr/share/hatch/chromium/webgl-allowed-domains.txt',
  '--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6',
];

async function setupPage(page) {
  await page.setRequestInterception(true);
  page.on('request', async (req) => {
    // Live-backend proxy (see video/work/record.js): this cell's Chromium
    // blocks localhost HTTP, so the live export's broker calls are
    // forwarded from Node to the real broker. Only shot 05 uses it.
    if (req.url().startsWith('http://127.0.0.1:8123/')) {
      if (req.method() === 'OPTIONS') {
        req.respond({ status: 204, headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*' }, body: Buffer.alloc(0) });
        return;
      }
      try {
        const init = { method: req.method(), headers: {} };
        for (const [k, v] of Object.entries(req.headers())) {
          if (!['host', 'connection', 'content-length'].includes(k.toLowerCase())) init.headers[k] = v;
        }
        if (req.postData()) init.body = req.postData();
        const res = await fetch(req.url(), init);
        req.respond({
          status: res.status,
          contentType: res.headers.get('content-type') || 'application/json',
          headers: { 'Access-Control-Allow-Origin': '*' },
          body: Buffer.from(await res.arrayBuffer()),
        });
        return;
      } catch (e) {
        req.abort('failed');
        return;
      }
    }
    const u = req.url().split('?')[0];
    if (u.startsWith('file:///')) {
      const rel = decodeURIComponent(u.slice('file:///'.length));
      for (const base of [LIVE_OUT, OUT]) {
        for (const cand of [`${base}/${rel}`, `${base}/${rel}.txt`]) {
          try {
            if (fs.existsSync(cand) && fs.statSync(cand).isFile()) {
              req.respond({ status: 200, contentType: CT[path.extname(cand)] || 'application/octet-stream', body: fs.readFileSync(cand) });
              return;
            }
          } catch (e) { /* fall through */ }
        }
      }
    }
    req.continue();
  });
  page.on('pageerror', (e) => console.log('PAGEERROR:', String(e).slice(0, 200)));
}

async function clickText(page, text) {
  const found = await page.evaluate((text) => {
    const el = [...document.querySelectorAll('button')].find((e) => e.textContent.trim().includes(text) && e.offsetParent);
    if (!el) return false;
    el.scrollIntoView({ block: 'center' });
    return true;
  }, text);
  if (!found) throw new Error('click target not found: ' + text);
  await sleep(600);
  const pt = await page.evaluate((text) => {
    const el = [...document.querySelectorAll('button')].find((e) => e.textContent.trim().includes(text) && e.offsetParent);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, text);
  await page.mouse.move(pt.x, pt.y, { steps: 12 });
  await sleep(350);
  await page.mouse.click(pt.x, pt.y);
}

async function scrollTo(page, selectorFn) {
  await page.evaluate(selectorFn);
  await sleep(1200);
}

(async () => {
  fs.mkdirSync(SHOTS, { recursive: true });
  const browser = await puppeteer.launch({
    executablePath: '/opt/meta-chromium/chrome', pipe: true, headless: true,
    args: CHROME_ARGS, defaultViewport: { width: 1280, height: 720 },
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 720 });
  await setupPage(page);
  const shot = async (name) => {
    await page.screenshot({ path: `${SHOTS}/${name}`, type: 'png' });
    console.log('wrote', name);
  };

  // 01 — landing hero
  await page.goto('file://' + OUT + '/index.html', { waitUntil: 'networkidle0', timeout: 60000 });
  await sleep(3500);
  await shot('01-landing-hero.png');

  // 02 — demo idle (scrolled to #demo, hallucinated preset loaded)
  await page.evaluate(() => document.querySelector('#demo').scrollIntoView());
  await sleep(2000);
  await shot('02-demo-idle.png');

  // 03 — demo verdict, hallucinated (default preset; Run the gate)
  await clickText(page, 'Run the gate');
  await sleep(6500);
  await page.evaluate(() => {
    const el = [...document.querySelectorAll('p')].find((e) => e.textContent.includes('Pipeline'));
    if (el) el.scrollIntoView({ block: 'start' });
  });
  await sleep(1500);
  await shot('03-demo-verdict-hallucinated.png');

  // 04 — landing eval section
  await page.evaluate(() => document.querySelector('#eval').scrollIntoView());
  await sleep(2000);
  await shot('04-landing-eval.png');

  // 05 — dashboard queue, LIVE (real reports from the real broker, via
  // the proxy; the broker must be running on :8123 with reports in it).
  await page.goto('file://' + LIVE_OUT + '/dashboard.html', { waitUntil: 'networkidle0', timeout: 60000 });
  await sleep(5000);
  await shot('05-dashboard.png');

  // 06 — diagnose results (sample diagnosis, score header)
  await page.goto('file://' + OUT + '/diagnose.html', { waitUntil: 'networkidle0', timeout: 60000 });
  await sleep(3000);
  await clickText(page, 'Try the sample');
  await sleep(4000);
  await page.evaluate(() => {
    const h = [...document.querySelectorAll('h2')].find((e) => e.textContent.includes('patterns found'));
    if (h) h.scrollIntoView({ block: 'start' });
  });
  await sleep(1500);
  await shot('06-diagnose-results.png');

  // 07 — diagnose findings (evidence / why / fix cards)
  await page.evaluate(() => window.scrollBy(0, 700));
  await sleep(1500);
  await shot('07-diagnose-findings.png');

  await browser.close();
  console.log('SCREENSHOTS DONE');
})().catch((e) => { console.error('FATAL', e.message); process.exit(1); });
