"use client";

import { useRef, useState } from "react";
import Image from "next/image";

const KEY_STEP = 5;

/** Draggable divider over two images. The divider is a slider: arrow keys, Home and End move it. */
type Props = { title: string; before: string; after: string; beforeLabel?: string; afterLabel?: string };

export default function BeforeAfterSlider({ title, before, after, beforeLabel = "Before", afterLabel = "After" }: Props) {
  const [pos, setPos] = useState(50);
  const box = useRef<HTMLDivElement>(null);

  const move = (clientX: number) => {
    const r = box.current?.getBoundingClientRect();
    if (!r || r.width === 0) return;
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)));
  };

  return (
    <div
      ref={box}
      className="relative aspect-[16/10] w-full touch-pan-y select-none overflow-hidden rounded-xl bg-black"
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId);
        move(e.clientX);
      }}
      onPointerMove={(e) => {
        if (e.currentTarget.hasPointerCapture(e.pointerId)) move(e.clientX);
      }}
    >
      <Image src={after} alt={`${afterLabel}: ${title}`} fill unoptimized sizes="(min-width: 1024px) 480px, 100vw" className="object-cover object-top" draggable={false} />
      <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
        <Image src={before} alt={`${beforeLabel}: ${title}`} fill unoptimized sizes="(min-width: 1024px) 480px, 100vw" className="object-cover object-top" draggable={false} />
      </div>
      <span className="pointer-events-none absolute left-2 top-2 rounded-full bg-black/70 px-2.5 py-1 text-[12px] font-semibold text-cream">{beforeLabel}</span>
      <span className="pointer-events-none absolute right-2 top-2 rounded-full bg-gate px-2.5 py-1 text-[12px] font-semibold text-black">{afterLabel}</span>
      <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-gate" style={{ left: `${pos}%` }} />
      <div
        role="slider"
        tabIndex={0}
        aria-label={`Compare ${beforeLabel} and ${afterLabel}: ${title}`}
        aria-orientation="horizontal"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pos)}
        aria-valuetext={`${Math.round(pos)} percent of the original shown`}
        onKeyDown={(e) => {
          const next: Record<string, number> = {
            ArrowLeft: pos - KEY_STEP,
            ArrowDown: pos - KEY_STEP,
            ArrowRight: pos + KEY_STEP,
            ArrowUp: pos + KEY_STEP,
            Home: 0,
            End: 100,
          };
          if (e.key in next) {
            e.preventDefault();
            setPos(Math.min(100, Math.max(0, next[e.key])));
          }
        }}
        className="absolute top-1/2 flex h-11 w-11 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize items-center justify-center rounded-full border-2 border-black bg-gate text-black shadow-lg"
        style={{ left: `${pos}%` }}
      >
        <span aria-hidden className="text-[16px] font-bold leading-none">&#8596;</span>
      </div>
    </div>
  );
}
