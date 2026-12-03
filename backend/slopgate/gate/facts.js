// SlopGate gate: runs inside the page, returns measured facts. No judgement here.
// Colour/shadow/card heuristics are original implementations; the rule IDs they
// feed are credited in data/rule-modules.json (see docs/CREDITS.md).
(() => {
  const out = {};
  const q = (s, r = document) => Array.from(r.querySelectorAll(s));
  const cs = (e) => getComputedStyle(e);
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = cs(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  const px = (v) => parseFloat(v) || 0;
  const rgb = (c) => { const m = (c || '').match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(parseFloat); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const hue = (c) => { const x = [c.r, c.g, c.b].map(v => v / 255); const mx = Math.max(...x), mn = Math.min(...x), d = mx - mn;
    if (!d) return { h: 0, s: 0 }; let h = mx === x[0] ? ((x[1] - x[2]) / d) % 6 : mx === x[1] ? (x[2] - x[0]) / d + 2 : (x[0] - x[1]) / d + 4;
    h = (h * 60 + 360) % 360; const l = (mx + mn) / 2; return { h, s: d / (1 - Math.abs(2 * l - 1)) }; };
  const lum = (c) => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(c.r) + .7152 * f(c.g) + .0722 * f(c.b); };
  const bgOf = (e) => { for (let n = e; n; n = n.parentElement) { const c = rgb(cs(n).backgroundColor); if (c && c.a > .9) return c; } return { r: 255, g: 255, b: 255, a: 1 }; };
  const isViolet = (c) => { const { h, s } = hue(c); return h >= 255 && h <= 295 && s > .35; };

  const body = document.body;
  out.title = document.title || '';
  out.lang = document.documentElement.getAttribute('lang') || '';
  const meta = (n) => (document.querySelector(`meta[name="${n}"],meta[property="${n}"]`) || {}).content || '';
  out.metaDescription = meta('description');
  out.ogImage = meta('og:image');
  out.favicon = !!document.querySelector('link[rel~="icon"]');
  out.viewportMeta = !!document.querySelector('meta[name="viewport"]');
  const heads = q('h1,h2,h3,h4,h5,h6').filter(vis);
  out.headings = heads.map(h => +h.tagName[1]);
  out.h1Count = heads.filter(h => h.tagName === 'H1').length;
  out.text = (body.innerText || '').slice(0, 60000);
  out.textChars = out.text.length;

  // links and stub controls
  const links = q('a,button,[role=button]').filter(vis);
  const stubHref = (e) => e.tagName === 'A' && ['#', '', 'javascript:void(0)', 'javascript:;'].includes((e.getAttribute('href') || '').trim());
  out.stubLinks = links.filter(stubHref).map(e => (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 40)).slice(0, 15);
  out.linkCount = links.length;
  out.emptyButtons = links.filter(e => !(e.innerText || '').trim() && !e.getAttribute('aria-label') && !e.querySelector('img[alt]')).length;

  // images
  const imgs = q('img').filter(vis);
  out.imgCount = imgs.length;
  out.brokenImgs = imgs.filter(i => i.complete && i.naturalWidth === 0).length;
  out.imgNoAlt = imgs.filter(i => !i.hasAttribute('alt')).length;

  // forms
  const inputs = q('input:not([type=hidden]):not([type=submit]):not([type=button]),textarea,select').filter(vis);
  out.inputs = inputs.length;
  out.unlabeledInputs = inputs.filter(i => !i.getAttribute('aria-label') && !i.getAttribute('aria-labelledby') && !(i.id && document.querySelector(`label[for="${CSS.escape(i.id)}"]`)) && !i.closest('label')).length;

  // typography: font families weighted by characters of visible text
  const fam = {}; let tiny = 0, tinyTotal = 0, lowContrast = 0, contrastSamples = 0, wide = 0, paras = 0;
  const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const t = n.textContent.trim(); if (t.length < 2) continue; const e = n.parentElement;
    if (!e || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(e.tagName) || !vis(e)) continue;
    const s = cs(e); const f = s.fontFamily.split(',')[0].replace(/["']/g, '').trim();
    fam[f] = (fam[f] || 0) + t.length;
    const fs = px(s.fontSize); tinyTotal += t.length; if (fs < 12) tiny += t.length;
    if (!seen.has(e) && contrastSamples < 250) { seen.add(e); const fg = rgb(s.color); const bg = bgOf(e);
      if (fg) { const a = lum(fg), b = lum(bg); const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05); contrastSamples++;
        const large = fs >= 24 || (fs >= 18.66 && +s.fontWeight >= 700); if (ratio < (large ? 3 : 4.5)) lowContrast++; } }
  }
  out.fonts = Object.entries(fam).sort((a, b) => b[1] - a[1]).slice(0, 6);
  out.tinyTextShare = tinyTotal ? tiny / tinyTotal : 0;
  out.lowContrastShare = contrastSamples ? lowContrast / contrastSamples : 0;
  out.contrastSamples = contrastSamples;
  q('p').filter(vis).forEach(p => { const w = p.getBoundingClientRect().width, fs = px(cs(p).fontSize);
    if ((p.innerText || '').length > 160) { paras++; if (w / (fs * .5) > 95) wide++; } });
  out.longLineShare = paras ? wide / paras : 0;
  const h1 = heads.find(h => h.tagName === 'H1'); out.h1Font = h1 ? cs(h1).fontFamily.split(',')[0].replace(/["']/g, '').trim() : '';
  out.bodyFont = cs(body).fontFamily.split(',')[0].replace(/["']/g, '').trim();
  const sizes = {}; q('h1,h2,h3,p,li').filter(vis).forEach(e => { const k = Math.round(px(cs(e).fontSize)); sizes[k] = (sizes[k] || 0) + 1; });
  out.fontSizeSteps = Object.keys(sizes).length;

  // decoration tells
  let gradText = 0, glow = 0, violet = 0, halo = 0, sideTab = 0, pulse = 0, marquee = 0, nested = 0, hardGlowEl = 0;
  const all = q('body *').filter(vis).slice(0, 4000);
  const cardish = (e) => { const s = cs(e); return px(s.borderRadius) >= 8 && (s.boxShadow !== 'none' || px(s.borderTopWidth) > 0) && e.getBoundingClientRect().width > 120; };
  all.forEach(e => {
    const s = cs(e); const bi = s.backgroundImage;
    if (/gradient/.test(bi) && (s.webkitBackgroundClip === 'text' || s.backgroundClip === 'text')) gradText++;
    if (/gradient/.test(bi)) { (bi.match(/rgba?\([^)]+\)/g) || []).forEach(c => { const k = rgb(c); if (k && k.a > .3 && isViolet(k)) violet++; }); }
    if (/radial-gradient/.test(bi) && /transparent|rgba\([^)]*,\s*0\)/.test(bi) && e.getBoundingClientRect().width > 300) halo++;
    const bs = s.boxShadow; if (bs && bs !== 'none') { (bs.match(/rgba?\([^)]+\)\s+-?\d+px\s+-?\d+px\s+(\d+)px/g) || []).forEach(m => {
      const c = rgb(m); const nums = (m.match(/-?\d+px/g) || []).map(px); if (c && nums[2] >= 20 && Math.abs(nums[0]) <= 2 && Math.abs(nums[1]) <= 8 && hue(c).s > .5 && c.a > .15) glow++; }); }
    const bw = px(s.borderLeftWidth), tw = px(s.borderTopWidth);
    if (bw >= 3 && tw <= 1 && px(s.borderRadius) >= 6 && rgb(s.borderLeftColor) && hue(rgb(s.borderLeftColor)).s > .25) sideTab++;
    const r = e.getBoundingClientRect();
    if (r.width <= 14 && r.height <= 14 && px(s.borderRadius) >= 6 && s.animationName !== 'none' && s.animationIterationCount === 'infinite') pulse++;
    if (s.animationName !== 'none' && s.animationIterationCount === 'infinite' && /marquee|scroll|ticker|slide/i.test(s.animationName) && r.width > 400) marquee++;
    if (cardish(e) && e.parentElement && e.parentElement.closest('*') && Array.from(e.querySelectorAll('*')).slice(0, 80).some(c => c !== e && cardish(c) && c.getBoundingClientRect().width < r.width * .95 && c.getBoundingClientRect().width > 120)) nested++;
  });
  Object.assign(out, { gradientText: gradText, violetGradientStops: violet, glowShadows: glow, radialHalos: halo, sideTabs: sideTab, pulsingDots: pulse, marquees: marquee, nestedCards: nested });

  // repeated card structure: >=3 siblings with the same shallow shape
  const sig = (e) => e.tagName + '[' + Array.from(e.children).map(c => c.tagName + (c.querySelector('svg,i,img') ? '+i' : '')).join(',') + ']';
  let identicalGrids = 0, iconTiles = 0, maxRun = 0; const gridSamples = [];
  q('section,div,ul,main').filter(vis).forEach(p => { const kids = Array.from(p.children).filter(vis); if (kids.length < 3 || kids.length > 8) return;
    const sigs = kids.map(sig); const top = Object.values(sigs.reduce((a, s) => (a[s] = (a[s] || 0) + 1, a), {})).sort((a, b) => b - a)[0];
    const textual = kids.every(k => (k.innerText || '').trim().length > 20 && (k.innerText || '').length < 500 && k.querySelector('h2,h3,h4,strong,b,p'));
    if (top >= 3 && top === kids.length && textual && cardish(kids[0])) { identicalGrids++; maxRun = Math.max(maxRun, top); gridSamples.push(kids.length + ' x ' + sigs[0].slice(0, 60)); }
    kids.forEach(k => { const first = k.firstElementChild; if (first && first.querySelector('svg,i,img') && px(cs(first).borderRadius) >= 6) { const r = first.getBoundingClientRect(); if (r.width >= 28 && r.width <= 72 && Math.abs(r.width - r.height) < 6 && /rgba?\(/.test(cs(first).backgroundColor) && rgb(cs(first).backgroundColor).a > .03) iconTiles++; } }); });
  Object.assign(out, { identicalCardGrids: identicalGrids, iconTileStacks: iconTiles, gridSamples: gridSamples.slice(0, 4), maxCardRun: maxRun });

  // hero fingerprint: first viewport
  const vh = innerHeight; const hero = { centered: false, eyebrow: false, twoCtas: false, h1Size: 0, pill: false };
  if (h1) { const s = cs(h1); hero.centered = s.textAlign === 'center'; hero.h1Size = px(s.fontSize);
    const prev = h1.previousElementSibling; if (prev) { const ps = cs(prev); const t = (prev.innerText || '').trim();
      if (t && t.length < 40 && (ps.textTransform === 'uppercase' || px(ps.letterSpacing) > 1 || px(ps.borderRadius) >= 999 || px(ps.borderRadius) >= 12) && px(ps.fontSize) <= 15) { hero.eyebrow = true; hero.eyebrowText = t; hero.pill = px(ps.borderRadius) >= 12; } }
    const wrap = h1.parentElement; const btns = wrap ? q('a,button', wrap).filter(vis).filter(b => px(cs(b).paddingLeft) >= 12 && (b.getBoundingClientRect().top < vh)) : [];
    hero.twoCtas = btns.length === 2; hero.ctas = btns.slice(0, 3).map(b => (b.innerText || '').trim().slice(0, 30)); }
  out.hero = hero;
  out.hasProductVisual = q('img,video,canvas,svg,iframe,form,textarea,table,pre,[role=application]').filter(vis).some(e => { const r = e.getBoundingClientRect(); return r.width > 360 && r.height > 160; });

  // state coverage on the demo surface (word-level, advisory)
  const low = out.text.toLowerCase();
  out.states = { loading: /loading|skeleton|spinner|please wait/.test(low) || !!document.querySelector('[aria-busy],[class*=skeleton],[class*=spinner]'),
    empty: /no results|nothing here|no items|get started by|empty/.test(low), error: /something went wrong|try again|error|failed/.test(low) };
  out.interactive = { forms: q('form').length, inputs: out.inputs, buttons: q('button').filter(vis).length };
  return out;
})()
