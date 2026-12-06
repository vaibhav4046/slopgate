"use client";

import { useEffect, useRef } from "react";

/**
 * Hero visual: a dot-matrix page that assembles itself from a design genome. Scattered dots fly to the cells
 * of the genome's grid (nav, headline, text, dithered art, the one action) while its 8 axis values decode
 * beside it; then it dissolves and the next genome builds. The four genomes are real samples from
 * backend/slopgate/design/genome.py (allowed() + is_valid()), not invented values.
 * Paused offscreen and in hidden tabs; one still frame for reduced motion.
 */

type Genome = Record<(typeof AXES)[number], string>;
const AXES = ["lineage", "grid", "type", "colour", "motion", "motif", "component", "density"] as const;
const GENOMES: Genome[] = [
  { lineage: "swiss", grid: "asymmetric-bento", type: "Familjen Grotesk+Public Sans/major-third/even", colour: "light/complement/fine-grid", motion: "stepped", motif: "swiss", component: "editorial-underline", density: "airy" },
  { lineage: "terminal", grid: "poster-split", type: "Space Mono+Atkinson Hyperlegible/minor-third/even", colour: "dark/signal-only/scanlines", motion: "mechanical", motif: "terminal", component: "soft-block", density: "airy" },
  { lineage: "risograph", grid: "full-bleed-band", type: "Anton+Work Sans/golden/open", colour: "light/complement/grain", motion: "glide", motif: "riso", component: "brutalist-border", density: "measured" },
  { lineage: "art-deco", grid: "editorial-columns", type: "Cinzel+Josefin Sans/major-third/open", colour: "dark/signal-only/grain", motion: "glide", motif: "deco", component: "editorial-underline", density: "staccato" },
];

const COLS = 64;
const ROWS = 40;
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
const INK = 1; // cream: type
const ART = 2; // gold, dithered: art and photos
const ACT = 3; // solid gold: the one action
const COLOURS = ["", "#f4f0e4", "#c9a227", "#ffd60a"];
// one cycle per genome, in ms: dots fly in, hold, fade out
const T_IN = 1500, T_HOLD = 2600, T_OUT = 700, CYCLE = T_IN + T_HOLD + T_OUT;

type Cell = [x: number, y: number, kind: number];

/** The page wireframe for one grid value, as lit cells on a 64x40 matrix. */
function layout(grid: string): Cell[] {
  const out: Cell[] = [];
  const box = (x0: number, y0: number, x1: number, y1: number, kind: number) => {
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) out.push([x, y, kind]);
  };
  const lines = (x0: number, y0: number, x1: number, n: number, gap = 2) => {
    for (let i = 0; i < n; i++) box(x0, y0 + i * gap, i === n - 1 ? x0 + Math.round((x1 - x0) * 0.6) : x1, y0 + i * gap, INK);
  };
  const art = (x0: number, y0: number, x1: number, y1: number) => {
    // ordered dither of a soft diagonal ramp: reads as a photo at dot scale
    for (let y = y0; y <= y1; y++)
      for (let x = x0; x <= x1; x++) {
        const u = (x - x0) / Math.max(1, x1 - x0), v = (y - y0) / Math.max(1, y1 - y0);
        const tone = 0.15 + 0.7 * (0.5 + 0.5 * Math.sin(u * 3.2 + v * 2.1)) * (1 - 0.5 * v);
        if (tone * 16 > BAYER[(y % 4) * 4 + (x % 4)]) out.push([x, y, ART]);
      }
  };
  box(2, 1, 6, 2, INK); // nav: mark and links
  for (const x of [44, 50, 56]) box(x, 2, x + 3, 2, INK);
  if (grid === "asymmetric-bento") {
    box(2, 6, 38, 7, INK); box(2, 10, 30, 11, INK); lines(2, 15, 34, 3); box(2, 23, 10, 24, ACT);
    art(42, 6, 61, 16); art(42, 19, 51, 27); lines(54, 19, 61, 4); art(2, 30, 30, 38); lines(34, 30, 61, 5);
  } else if (grid === "poster-split") {
    box(2, 9, 26, 11, INK); box(2, 14, 22, 16, INK); lines(2, 21, 26, 4); box(2, 31, 11, 32, ACT); art(32, 5, 63, 39);
  } else if (grid === "full-bleed-band") {
    box(14, 6, 49, 8, INK); lines(18, 11, 45, 2); box(27, 15, 36, 16, ACT); art(0, 20, 63, 30); lines(14, 33, 49, 3);
  } else {
    lines(2, 7, 10, 6); box(14, 6, 46, 8, INK); box(14, 11, 38, 13, INK); lines(14, 17, 46, 6); box(14, 30, 22, 31, ACT);
    art(50, 6, 61, 22); lines(50, 25, 61, 3);
  }
  return out;
}

// deterministic noise, so server and client agree and every cycle is the same choreography
const rand = (i: number) => {
  const s = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return s - Math.floor(s);
};
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);
const GLYPHS = "abcdefghijklmnopqrstuvwxyz";

export default function GenomeMatrix() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const valueRefs = useRef<(HTMLElement | null)[]>([]);
  const rowRefs = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const layouts = GENOMES.map((g) => layout(g.grid));
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0, h = 0, pitch = 0, frame = 0, visible = false, elapsed = 0, last = 0, shown = -1;

    const size = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth; h = canvas.clientHeight;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      pitch = w / COLS;
    };

    const text = (gi: number, p: number) => {
      // each axis settles in turn; until then it shows scrambled glyphs of the same length
      const g = GENOMES[gi];
      AXES.forEach((axis, i) => {
        const el = valueRefs.current[i], row = rowRefs.current[i];
        if (!el || !row) return;
        const settle = 0.15 + i * 0.09;
        const done = p >= settle;
        const v = g[axis];
        el.textContent = done ? v : v.replace(/[a-z]/gi, (_, k: number) => GLYPHS[Math.floor(rand(k + i * 31 + Math.floor(p * 24)) * GLYPHS.length)]);
        row.dataset.on = done ? "1" : "0";
      });
    };

    const draw = (t: number) => {
      const gi = Math.floor(t / CYCLE) % GENOMES.length;
      const local = t % CYCLE;
      const cells = layouts[gi];
      ctx.clearRect(0, 0, w, h);
      const r = pitch * 0.34;
      // the bed: every cell, faint
      ctx.fillStyle = "rgba(255, 214, 10, 0.09)";
      for (let y = 0; y < ROWS; y++) for (let x = 0; x < COLS; x++) ctx.fillRect(x * pitch + pitch / 2 - 0.75, y * pitch + pitch / 2 - 0.75, 1.5, 1.5);
      const out = local > T_IN + T_HOLD ? (local - T_IN - T_HOLD) / T_OUT : 0;
      for (let k = 1; k < COLOURS.length; k++) {
        ctx.fillStyle = COLOURS[k];
        for (let i = 0; i < cells.length; i++) {
          const [cx, cy, kind] = cells[i];
          if (kind !== k) continue;
          // each dot starts from a scattered spot and lands on its cell, sweeping left to right
          const delay = (cx / COLS) * 0.45 * T_IN + rand(i + gi * 997) * 0.25 * T_IN;
          const p = easeOut(Math.min(1, Math.max(0, (local - delay) / (T_IN * 0.5))));
          if (p <= 0) continue;
          const sx = rand(i * 3 + 1) * COLS, sy = rand(i * 7 + 2) * ROWS;
          const x = (sx + (cx - sx) * p) * pitch + pitch / 2;
          const y = (sy + (cy - sy) * p) * pitch + pitch / 2;
          ctx.globalAlpha = Math.min(1, p * 1.4) * (1 - easeOut(out));
          ctx.fillRect(x - r, y - r, r * 2, r * 2);
        }
      }
      ctx.globalAlpha = 1;
      if (gi !== shown || local < T_IN * 1.2) text(gi, Math.min(1, local / T_IN));
      shown = gi;
    };

    const tick = (now: number) => {
      // clamp: a long gap (hidden tab) does not jump the story, and rAF's frame time can sit just before `last`
      elapsed += Math.max(0, Math.min(64, now - last));
      last = now;
      draw(elapsed);
      frame = requestAnimationFrame(tick);
    };
    const run = () => {
      cancelAnimationFrame(frame);
      if (!visible || document.hidden) return;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    };

    const STILL_AT = T_IN + T_HOLD / 2; // first genome, fully built
    const resize = () => {
      size();
      draw(still ? STILL_AT : elapsed);
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    if (still) return () => ro.disconnect();

    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      run();
    });
    io.observe(canvas);
    document.addEventListener("visibilitychange", run);
    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", run);
    };
  }, []);

  return (
    <figure className="glass rounded-3xl p-4 sm:p-5">
      <canvas
        ref={canvasRef}
        role="img"
        aria-label="A dot-matrix page wireframe assembling from a design genome, then changing to the next genome"
        className="block aspect-[8/5] w-full"
      />
      <dl className="mt-4 grid grid-cols-2 gap-x-5 gap-y-2 border-t border-gate/15 pt-4">
        {AXES.map((axis, i) => (
          <div key={axis} ref={(el) => { rowRefs.current[i] = el; }} data-on="1" className="axis-row min-w-0">
            <dt className="font-mono text-[11px] uppercase tracking-[0.14em] text-gate">{axis}</dt>
            <dd ref={(el) => { valueRefs.current[i] = el; }} className="truncate font-mono text-[12px] leading-5 text-cream">
              {GENOMES[0][axis]}
            </dd>
          </div>
        ))}
      </dl>
      <figcaption className="mt-4 text-pretty text-[13px] leading-relaxed text-muted">
        Four real genomes from the sampler, in turn. The dots draw each one&apos;s grid.
      </figcaption>
    </figure>
  );
}
