/* SlopGate demo recorder.
   Drives the REAL frontend (static export of the exact repo code, seeded
   demo mode — the product's own labelled demo) in Chromium via
   puppeteer-core, capturing 1280x720 JPEG frames at 10fps.
   The export is served from disk (file://) because this cell's Chromium
   build blocks all localhost HTTP (Local Network Access policy).
   Request interception serves the export's own files from disk: the
   export references assets by absolute path (/_next/static/...) which
   file:// cannot resolve on its own (it would look at the filesystem
   root), so every file:/// request that exists under the export dir is
   served from there — css/js/fonts, the RSC payload (.txt) files, and
   extensionless routes. Nothing is mocked; it is the same bytes a
   static host would serve.
   Usage: node record.js s1|s2|s3|s4|s5|s6
*/
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ROOT = '/home/hatch/workspace/slopgate/video/work/frames';
const OUT = '/home/hatch/workspace/slopgate/video/work/web-export/out';
// Live export: same code, built with NEXT_PUBLIC_SLOPGATE_API_URL set,
// so the dashboard talks to the real broker (via the proxy in
// setupPage). Used only by s5 — the other beats use the walkthrough
// export, which is the product's own labelled demo.
const LIVE_OUT = '/home/hatch/workspace/slopgate/video/work/web-export-live/out';
const CHROME_ARGS = [
  '--no-sandbox', '--disable-dev-shm-usage', '--hide-scrollbars',
  '--force-device-scale-factor=1', '--window-size=1280,720',
  '--allow-file-access-from-files',
  '--hatch-webgl-allowed-domains-file=/var/lib/hatch-browser/rootfs-base/usr/share/hatch/chromium/webgl-allowed-domains.txt',
  '--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6',
];

async function clickText(page, text, tag = 'button') {
  const found = await page.evaluate((text, tag) => {
    const els = [...document.querySelectorAll(tag)];
    const el = els.find((e) => e.textContent.trim().includes(text) && e.offsetParent);
    if (!el) return false;
    el.scrollIntoView({ block: 'center' });
    return true;
  }, text, tag);
  if (!found) throw new Error('click target not found: ' + text);
  await sleep(600); // let the scroll settle
  const ok = await page.evaluate((text, tag) => {
    const els = [...document.querySelectorAll(tag)];
    const el = els.find((e) => e.textContent.trim().includes(text) && e.offsetParent);
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, text, tag);
  if (!ok) throw new Error('click target not found: ' + text);
  await page.mouse.move(ok.x, ok.y, { steps: 12 });
  await sleep(350);
  await page.mouse.click(ok.x, ok.y);
}

async function smoothScroll(page, y, ms = 2500) {
  await page.evaluate((y, ms) => {
    const start = window.scrollY; const t0 = performance.now();
    function step(t) {
      const p = Math.min(1, (t - t0) / ms);
      const e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
      window.scrollTo(0, start + (y - start) * e);
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }, y, ms);
  await sleep(ms + 300);
}

async function record(page, seg, durationSec, actions) {
  const dir = path.join(ROOT, seg);
  fs.mkdirSync(dir, { recursive: true });
  let n = 0; let stopped = false; let firstErr = null;
  const shot = async () => {
    if (stopped) return;
    try {
      const buf = await page.screenshot({ type: 'jpeg', quality: 72 });
      n++; // count only frames actually written to disk
      fs.writeFileSync(path.join(dir, `frame-${String(n).padStart(6, '0')}.jpg`), buf);
    } catch (e) {
      if (!firstErr) { firstErr = String(e.message || e).slice(0, 200); console.log(seg, 'first screenshot error:', firstErr); }
    }
  };
  const t0 = Date.now();
  const timer = setInterval(() => { shot(); }, 100);
  await shot();
  try {
    await actions(page);
  } finally {
    // Always stop the frame loop, even if an action throws — otherwise
    // the interval keeps the process alive forever on a dead browser.
    stopped = true;
    clearInterval(timer);
  }
  const elapsed = Date.now() - t0;
  const remain = durationSec * 1000 - elapsed;
  if (remain > 0) await sleep(remain);
  await sleep(300);
  console.log(seg, 'frames:', n, 'wall:', ((Date.now() - t0) / 1000).toFixed(1) + 's');
}

const CT = {
  '.css': 'text/css', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.json': 'application/json', '.txt': 'text/x-component',
  '.html': 'text/html', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml', '.woff': 'font/woff', '.woff2': 'font/woff2',
  '.ttf': 'font/ttf', '.ico': 'image/x-icon', '.map': 'application/json',
};

// Live-backend proxy: this cell's Chromium blocks localhost HTTP, so a
// page built with NEXT_PUBLIC_SLOPGATE_API_URL=http://127.0.0.1:8123
// cannot reach the broker directly. The interceptor forwards those
// requests to the REAL broker from Node (which can reach localhost)
// and returns the broker's real JSON with CORS headers. Nothing is
// mocked — the page shows the broker's own verdicts. Only active when
// a broker is actually running; otherwise the request fails as usual.
const LIVE_API = 'http://127.0.0.1:8123';
async function proxyLive(req) {
  try {
    const init = { method: req.method(), headers: {} };
    for (const [k, v] of Object.entries(req.headers())) {
      if (!['host', 'connection', 'content-length'].includes(k.toLowerCase())) init.headers[k] = v;
    }
    if (req.postData()) init.body = req.postData();
    const res = await fetch(req.url(), init);
    const body = Buffer.from(await res.arrayBuffer());
    req.respond({
      status: res.status,
      contentType: res.headers.get('content-type') || 'application/json',
      headers: { 'Access-Control-Allow-Origin': '*' },
      body,
    });
    return true;
  } catch (e) {
    return false;
  }
}

async function setupPage(page) {
  await page.setRequestInterception(true);
  page.on('request', async (req) => {
    const u = req.url().split('?')[0];
    if (req.url().startsWith(LIVE_API + '/')) {
      if (req.method() === 'OPTIONS') {
        req.respond({ status: 204, headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*' }, body: Buffer.alloc(0) });
        return;
      }
      if (await proxyLive(req)) return;
      req.abort('failed');
      return;
    }
    if (u.startsWith('file:///')) {
      // Absolute asset paths (/_next/static/...) resolve against the
      // filesystem root under file://, so map them back under the export.
      // Check the live export first (it has different chunk hashes),
      // then the walkthrough export.
      const rel = decodeURIComponent(u.slice('file:///'.length));
      for (const base of [LIVE_OUT, OUT]) {
        const cands = [`${base}/${rel}`, `${base}/${rel}.txt`];
        for (const cand of cands) {
          try {
            if (fs.existsSync(cand) && fs.statSync(cand).isFile()) {
              const ext = path.extname(cand);
              req.respond({
                status: 200,
                contentType: CT[ext] || 'application/octet-stream',
                body: fs.readFileSync(cand),
              });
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

async function demoTop(page) {
  return page.evaluate(() => document.querySelector('#demo').getBoundingClientRect().top + window.scrollY - 20);
}
async function pipelineTop(page) {
  return page.evaluate(() => {
    const el = [...document.querySelectorAll('p')].find((e) => e.textContent.includes('Pipeline'));
    if (!el) return null; const r = el.getBoundingClientRect(); return r.top + window.scrollY;
  });
}

const SEGMENTS = {
  s1: async (page) => {
    await record(page, 's1', 36, async (p) => {
      await p.goto('file://' + OUT + '/index.html', { waitUntil: 'networkidle0', timeout: 60000 });
      await sleep(3500); // hero animates in
      const y = await p.evaluate(() => document.querySelector('#problem').getBoundingClientRect().top + window.scrollY - 40);
      await smoothScroll(p, y, 3000);
      await sleep(9000);
      await smoothScroll(p, y + 300, 2000);
      await sleep(6000);
    });
  },
  s2: async (page) => {
    await record(page, 's2', 34, async (p) => {
      await p.goto('file://' + OUT + '/index.html', { waitUntil: 'networkidle0', timeout: 60000 });
      await sleep(2000);
      await smoothScroll(p, await demoTop(p), 2200);
      await sleep(1200);
      const ta = await p.$('#demo-report');
      const box = await ta.boundingBox();
      await p.mouse.move(box.x + box.width / 2, box.y + 90, { steps: 15 });
      await sleep(4000);
      await clickText(p, 'Run the gate');
      await sleep(6500);
      const pt = await pipelineTop(p);
      if (pt) await smoothScroll(p, pt - 60, 1800);
      await sleep(9000);
      await p.evaluate(() => { const b=[...document.querySelectorAll('button')].find(e=>e.textContent.includes('Export as GitHub comment')); if(b) b.scrollIntoView({block:'center'}); });
      await sleep(3000);
    });
  },
  s3: async (page) => {
    await record(page, 's3', 32, async (p) => {
      await p.goto('file://' + OUT + '/index.html', { waitUntil: 'networkidle0', timeout: 60000 });
      await sleep(2000);
      await smoothScroll(p, await demoTop(p), 2000);
      await clickText(p, 'Real bug');
      await sleep(1800);
      await clickText(p, 'Run the gate');
      await sleep(6500);
      const pt = await pipelineTop(p);
      if (pt) await smoothScroll(p, pt - 60, 1800);
      await sleep(7000);
      await p.evaluate(() => { const b=[...document.querySelectorAll('button')].find(e=>e.textContent.includes('Export as GitHub comment')); if(b) b.scrollIntoView({block:'center'}); });
      await sleep(4000);
    });
  },
  s4: async (page) => {
    // The Duplicate preset works via the static walkthrough now
    // (mock.ts regenerated from the E2E record: SG-0045, similarity
    // 0.85 to SG-0041), so Report 3 is recorded in the demo runner
    // like Reports 1 and 2 — no dashboard workaround needed.
    await record(page, 's4', 24, async (p) => {
      await p.goto('file://' + OUT + '/index.html', { waitUntil: 'networkidle0', timeout: 60000 });
      await sleep(2000);
      await smoothScroll(p, await demoTop(p), 2000);
      await clickText(p, 'Duplicate');
      await sleep(1800);
      await clickText(p, 'Run the gate');
      await sleep(6500);
      const pt = await pipelineTop(p);
      if (pt) await smoothScroll(p, pt - 60, 1800);
      await sleep(7000);
      await p.evaluate(() => { const b=[...document.querySelectorAll('button')].find(e=>e.textContent.includes('Export as GitHub comment')); if(b) b.scrollIntoView({block:'center'}); });
      await sleep(3000);
    });
  },
  s5: async (page) => {
    // Live dashboard: the queue holds REAL reports from the REAL broker
    // (submitted just before recording — CONFIRMED, HALLUCINATED and
    // DUPLICATE), fetched through the live-backend proxy. Sorted by
    // verdict, confirmed first. Click the first row for the receipt.
    await record(page, 's5', 28, async (p) => {
      await p.goto('file://' + LIVE_OUT + '/dashboard.html', { waitUntil: 'networkidle0', timeout: 60000 });
      await sleep(4000); // queue loads from the live broker
      await sleep(4000);
      const row = await p.evaluate(() => {
        const b = document.querySelector('button[class*="border-b"]');
        if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
      });
      if (row) { await p.mouse.move(row.x, row.y, { steps: 10 }); await sleep(400); await p.mouse.click(row.x, row.y); }
      await sleep(6000);
      await smoothScroll(p, 480, 2000); // receipt area
      await sleep(6000);
      await smoothScroll(p, 0, 1500);
      await sleep(3000);
    });
  },
  s6: async (page) => {
    // Slop Diagnosis beat: the Diagnose page's "Try the sample" button
    // shows the pre-computed diagnosis of the fixed sample page, produced
    // by the real engine (28/100 "reads as slop", 8 of 32 markers) and
    // labelled "static walkthrough" on screen.
    await record(page, 's6', 23, async (p) => {
      await p.goto('file://' + OUT + '/diagnose.html', { waitUntil: 'networkidle0', timeout: 60000 });
      await sleep(3000);
      await clickText(p, 'Try the sample');
      await sleep(3500); // results animate in
      await p.evaluate(() => { const h=[...document.querySelectorAll('h2')].find(e=>e.textContent.includes('patterns found')); if(h) h.scrollIntoView({block:'start'}); });
      await sleep(5000);
      await smoothScroll(p, 900, 2000); // findings: evidence / why / fix
      await sleep(5000);
      await smoothScroll(p, 1500, 2000);
      await sleep(3000);
    });
  },
};

(async () => {
  const seg = process.argv[2];
  if (!SEGMENTS[seg]) { console.error('usage: node record.js s1|s2|s3|s4|s5'); process.exit(1); }
  const browser = await puppeteer.launch({
    executablePath: '/opt/meta-chromium/chrome',
    pipe: true, headless: true, args: CHROME_ARGS,
    defaultViewport: { width: 1280, height: 720 },
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 720 });
  await setupPage(page);
  try { await SEGMENTS[seg](page); } catch (e) { console.error(seg, 'ERROR', e.message); }
  await browser.close();
  console.log('done', seg);
})();
