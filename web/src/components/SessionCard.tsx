/**
 * A short replay of one agent session that used Polira. The lines are copied from a real run
 * (see docs/HARNESS.md); keep them in step with that run, never invent steps or numbers.
 */
type Line =
  | { kind: "user"; text: string }
  | { kind: "tool"; name: string; result: string }
  | { kind: "edit"; text: string }
  | { kind: "palette"; colors: string[]; fonts: string };

const SESSION: { model: string; lines: Line[] } = {
  model: "Claude Haiku 5.5",
  lines: [
    { kind: "user", text: "Make a retro cassette-style music player called Side B." },
    { kind: "tool", name: "design_brief", result: "a direction, tokens, motion and a tape-reel SVG" },
    { kind: "palette", colors: ["#14110f", "#f2e6cf", "#e4572e", "#2f6f73", "#d9a441"], fonts: "display, body and mono fonts picked for the style" },
    { kind: "edit", text: "Write index.html" },
    { kind: "tool", name: "check_site", result: "findings, each with its fix" },
    { kind: "edit", text: "Edit index.html" },
    { kind: "tool", name: "check_site", result: "passes" },
  ],
};

function Row({ line, i }: { line: Line; i: number }) {
  const style = { animationDelay: `${0.35 + i * 0.32}s` };
  if (line.kind === "user") {
    return (
      <li className="session-line flex gap-3" style={style}>
        <span className="text-gate">&gt;</span>
        <span className="text-cream">{line.text}</span>
      </li>
    );
  }
  if (line.kind === "palette") {
    return (
      <li className="session-line ml-6" style={style}>
        <span className="flex gap-1.5" aria-label="Palette from the brief">
          {line.colors.map((c) => (
            <span key={c} className="h-6 w-9 rounded-md ring-1 ring-white/10" style={{ background: c }} />
          ))}
        </span>
        <span className="mt-2 block text-muted">{line.fonts}</span>
      </li>
    );
  }
  if (line.kind === "edit") {
    return (
      <li className="session-line flex gap-3 text-ink-soft" style={style}>
        <span className="text-muted">●</span>
        {line.text}
      </li>
    );
  }
  return (
    <li className="session-line flex gap-3" style={style}>
      <span className="text-gate">●</span>
      <span>
        <span className="text-cream">polira · {line.name}</span>
        <span className="block text-muted">└ {line.result}</span>
      </span>
    </li>
  );
}

export default function SessionCard() {
  return (
    <figure className="session-card relative rounded-3xl border border-gate/25 bg-black/70 p-1.5 shadow-[0_30px_80px_-20px_rgb(0_0_0/0.9)] backdrop-blur-md">
      <div className="flex items-center gap-2 px-4 py-3">
        <span className="h-2.5 w-2.5 rounded-full bg-gate/80" />
        <span className="h-2.5 w-2.5 rounded-full bg-gate/40" />
        <span className="h-2.5 w-2.5 rounded-full bg-gate/20" />
        <span className="ml-auto font-mono text-[11px] uppercase tracking-[0.16em] text-muted">claude code · {SESSION.model}</span>
      </div>
      <ol className="space-y-3.5 rounded-[18px] border border-white/5 bg-paper/80 p-5 font-mono text-[13px] leading-relaxed">
        {SESSION.lines.map((l, i) => (
          <Row key={i} line={l} i={i} />
        ))}
      </ol>
      <figcaption className="sr-only">A coding agent asks Polira for a brief, builds the page, and checks it until it passes.</figcaption>
    </figure>
  );
}
