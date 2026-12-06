"use client";

import { useState } from "react";
import { Star } from "@phosphor-icons/react";
import { sendRating } from "@/lib/api";

type RatingState = "idle" | "sending" | "done" | "error";

/** One 1 to 5 star rating per build. Native radio inputs give arrow-key support for free. */
export default function Rating({ buildId }: { buildId: string }) {
  const [value, setValue] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [state, setState] = useState<RatingState>("idle");
  const [message, setMessage] = useState("");

  async function choose(n: number) {
    if (state === "sending" || state === "done") return; // one rating per build, and keep keyboard focus where it is
    setValue(n);
    setState("sending");
    try {
      await sendRating(buildId, n);
      setState("done");
    } catch (e) {
      setValue(null);
      setMessage(e instanceof Error ? e.message : "We could not save your rating.");
      setState("error");
    }
  }

  const shown = state === "done" ? value ?? 0 : hover ?? value ?? 0;
  return (
    <fieldset className="glass rounded-2xl p-5">
      <legend className="sr-only">Rate this look from 1 to 5 stars</legend>
      <p className="text-[15px] font-semibold text-cream" aria-hidden>
        How good is this look?
      </p>
      <div className="mt-2 flex gap-1" onMouseLeave={() => setHover(null)}>
        {[1, 2, 3, 4, 5].map((n) => (
          <label
            key={n}
            onMouseEnter={() => setHover(n)}
            className="cursor-pointer rounded-lg p-1.5 has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-gate"
          >
            <input
              type="radio"
              name={`rating-${buildId}`}
              value={n}
              checked={value === n}
              onChange={() => void choose(n)}
              className="sr-only"
            />
            <span className="sr-only">{n === 1 ? "1 star" : `${n} stars`}</span>
            <Star weight={n <= shown ? "fill" : "regular"} aria-hidden className={`h-9 w-9 ${n <= shown ? "text-gate" : "text-muted"}`} />
          </label>
        ))}
      </div>
      <p className="mt-2 min-h-[1.5rem] text-[14px] leading-relaxed text-ink-soft" role="status">
        {state === "done" && "Thanks. Your rating shifts which looks we try more often."}
        {state === "sending" && "Saving your rating."}
        {state === "error" && message}
        {state === "idle" && "Your rating shifts which looks we try more often."}
      </p>
    </fieldset>
  );
}
