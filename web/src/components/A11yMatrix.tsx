"use client";

import { useEffect, useRef } from "react";

/**
 * Hero visual, an illustration (not data): a dot-matrix page wireframe. Its parts land on the grid; the
 * ones a disabled visitor could not use (faint text, an image with no description, an unnamed button, an
 * unlabelled field, a skipped heading) flicker dim in amber. A check line sweeps down and each part it
 * passes is fixed and lights up. Three page layouts take turns. Paused offscreen and in hidden tabs; one
 * fixed still frame for reduced motion.
 */

const CHECKS = ["Contrast", "Alt text", "Button name", "Field label", "Headings"] as const;
const TEXT = 0, IMG = 1, BTN = 2, FIELD = 3, HEAD = 4;

const COLS = 64;
const ROWS = 40;
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
const CREAM = "#f4f0e4", GOLD = "#ffd60a", ART = "#c9a227", WARN = "#ff9f43";
// one cycle per layout, in ms: land, flicker, sweep, hold, fade
const T_IN = 1200, T_FLICK = 1300, T_SWEEP = 1700, T_HOLD = 1600, T_OUT = 600;
const CYCLE = T_IN + T_FLICK + T_SWEEP + T_HOLD + T_OUT;

type Part = { check: number; top: number; cells: [number, number, string][] };

function page(variant: number): { parts: Part[]; failing: Set<number> } {
  const parts: Part[] = [];
  const part = (check: number, fill: (add: (x: number, y: number, c: string) => void) => void) => {
    const cells: [number, number, string][] = [];
    fill((x, y, c) => cells.push([x, y, c]));
    parts.push({ check, top: Math.min(...cells.map((c) => c[1])), cells });
  };
  const box = (x0: number, y0: number, x1: number, y1: number, c: string) => (add: (x: number, y: number, c: string) => void) => {
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) add(x, y, c);
  };
  const lines = (x0: number, y0: number, x1: number, n: number) => (add: (x: number, y: number, c: string) => void) => {
    for (let i = 0; i < n; i++) box(x0, y0 + i * 2, i === n - 1 ? x0 + Math.round((x1 - x0) * 0.6) : x1, y0 + i * 2, CREAM)(add);
  };
  const art = (x0: number, y0: number, x1: number, y1: number) => (add: (x: number, y: number, c: string) => void) => {
    for (let y = y0; y <= y1; y++)
      for (let x = x0; x <= x1; x++) {
        const u = (x - x0) / Math.max(1, x1 - x0), v = (y - y0) / Math.max(1, y1 - y0);
        const tone = 0.15 + 0.7 * (0.5 + 0.5 * Math.sin(u * 3.2 + v * 2.1)) * (1 - 0.5 * v);
        if (tone * 16 > BAYER[(y % 4) * 4 + (x % 4)]) add(x, y, ART);
      }
  };
  const field = (x0: number, y0: number, x1: number) => (add: (x: number, y: number, c: string) => void) => {
    for (let x = x0; x <= x1; x++) { add(x, y0, CREAM); add(x, y0 + 2, CREAM); }
    add(x0, y0 + 1, CREAM); add(x1, y0 + 1, CREAM);
  };

  part(HEAD, box(2, 1, 6, 2, CREAM)); // nav mark
  if (variant === 0) {
    part(HEAD, box(2, 6, 36, 8, CREAM)); part(TEXT, lines(2, 12, 32, 4)); part(BTN, box(2, 22, 11, 23, GOLD));
    part(IMG, art(40, 5, 61, 24)); part(TEXT, lines(2, 29, 28, 4)); part(FIELD, field(34, 29, 61)); part(BTN, box(52, 34, 61, 35, GOLD));
    return { parts, failing: new Set([TEXT, IMG, BTN]) };
  }
  if (variant === 1) {
    part(IMG, art(0, 5, 63, 17)); part(HEAD, box(14, 20, 49, 22, CREAM)); part(TEXT, lines(16, 25, 47, 2));
    part(FIELD, field(16, 30, 40)); part(BTN, box(43, 30, 47, 32, GOLD)); part(TEXT, lines(16, 35, 47, 2));
    return { parts, failing: new Set([FIELD, HEAD, TEXT]) };
  }
  part(HEAD, box(2, 6, 30, 8, CREAM)); part(TEXT, lines(2, 11, 28, 3)); part(IMG, art(34, 5, 61, 17));
  part(IMG, art(2, 20, 19, 31)); part(IMG, art(23, 20, 40, 31)); part(IMG, art(44, 20, 61, 31));
  part(BTN, box(2, 35, 12, 36, GOLD)); part(FIELD, field(40, 34, 61));
  return { parts, failing: new Set([IMG, BTN, FIELD]) };
}

const PAGES = [0, 1, 2].map(page);

const rand = (i: number) => {
  const s = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return s - Math.floor(s);
};
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);

export default function A11yMatrix() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rowRefs = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0, h = 0, pitch = 0, frame = 0, visible = false, elapsed = 0, last = 0;

    const size = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth; h = canvas.clientHeight;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      pitch = w / COLS;
    };

    const draw = (t: number) => {
      const pi = Math.floor(t / CYCLE) % PAGES.length;
      const local = t % CYCLE;
      const { parts, failing } = PAGES[pi];
      const sweepStart = T_IN + T_FLICK;
      const scanRow = local < sweepStart ? -1 : Math.min(ROWS + 1, ((local - sweepStart) / T_SWEEP) * (ROWS + 1));
      const fade = local > CYCLE - T_OUT ? easeOut((local - (CYCLE - T_OUT)) / T_OUT) : 0;
      ctx.clearRect(0, 0, w, h);
      ctx.globalAlpha = 1;
      ctx.fillStyle = "rgba(255, 214, 10, 0.09)";
      for (let y = 0; y < ROWS; y++) for (let x = 0; x < COLS; x++) ctx.fillRect(x * pitch + pitch / 2 - 0.75, y * pitch + pitch / 2 - 0.75, 1.5, 1.5);

      const r = pitch * 0.34;
      parts.forEach((p, pIdx) => {
        const broken = failing.has(p.check) && p.top > scanRow;
        // flicker: broken parts dip in and out, each on its own beat
        const flick = broken && local > T_IN ? 0.25 + 0.25 * (Math.sin(local / 90 + pIdx * 1.7) > 0.3 ? 1 : 0) : 1;
        ctx.fillStyle = broken ? WARN : p.cells[0][2];
        for (let i = 0; i < p.cells.length; i++) {
          const [cx, cy, c] = p.cells[i];
          const delay = (cx / COLS) * 0.45 * T_IN + rand(i + pIdx * 997 + pi * 31) * 0.25 * T_IN;
          const k = easeOut(Math.min(1, Math.max(0, (local - delay) / (T_IN * 0.5))));
          if (k <= 0) continue;
          if (!broken) ctx.fillStyle = c;
          const sx = rand(i * 3 + pIdx + 1) * COLS, sy = rand(i * 7 + pIdx + 2) * ROWS;
          const x = (sx + (cx - sx) * k) * pitch + pitch / 2, y = (sy + (cy - sy) * k) * pitch + pitch / 2;
          ctx.globalAlpha = Math.min(1, k * 1.4) * (broken ? (local > T_IN ? flick : 0.45) : 1) * (1 - fade);
          ctx.fillRect(x - r, y - r, r * 2, r * 2);
        }
      });
      // the check line
      if (scanRow >= 0 && scanRow <= ROWS) {
        ctx.globalAlpha = 0.85 * (1 - fade);
        ctx.fillStyle = GOLD;
        const y = Math.floor(scanRow) * pitch + pitch / 2;
        for (let x = 0; x < COLS; x += 1) ctx.fillRect(x * pitch + pitch / 2 - 1, y - 1, 2, 2);
      }
      ctx.globalAlpha = 1;

      CHECKS.forEach((_, i) => {
        const row = rowRefs.current[i];
        if (!row) return;
        const state = !failing.has(i) ? "pass" : parts.every((p) => p.check !== i || p.top <= scanRow) ? "fixed" : "fail";
        if (row.dataset.state !== state) {
          row.dataset.state = state;
          const out = row.querySelector("[data-status]");
          if (out) out.textContent = state === "fail" ? "fails" : state === "fixed" ? "fixed" : "passes";
        }
      });
    };

    const tick = (now: number) => {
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

    const STILL_AT = CYCLE - T_OUT - T_HOLD / 2; // first page, every part fixed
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
        aria-label="Illustration: a dot-matrix page wireframe. Parts a disabled visitor cannot use flicker in amber, then a check line sweeps down and fixes them one by one."
        className="block aspect-[8/5] w-full"
      />
      <ul aria-hidden className="mt-4 grid grid-cols-2 gap-x-5 gap-y-2 border-t border-gate/15 pt-4 sm:grid-cols-3">
        {CHECKS.map((c, i) => (
          <li key={c} ref={(el) => { rowRefs.current[i] = el; }} data-state="pass" className="check-row flex min-w-0 items-baseline justify-between gap-2">
            <span className="truncate font-mono text-[11px] uppercase tracking-[0.1em] text-ink-soft">{c}</span>
            <span data-status className="check-status shrink-0 font-mono text-[11px]">passes</span>
          </li>
        ))}
      </ul>
      <figcaption className="mt-4 text-pretty text-[13px] leading-relaxed text-muted">
        An illustration of the check loop, not a measurement. The measured results are further down.
      </figcaption>
    </figure>
  );
}
