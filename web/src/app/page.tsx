import ConnectAgent, { Logo } from "@/components/ConnectAgent";
import Gallery from "@/components/Gallery";
import GenomeMatrix from "@/components/GenomeMatrix";
import TryBrief from "@/components/TryBrief";

const AGENTS = [
  ["claude-code", "Claude Code"],
  ["claude", "Claude"],
  ["cursor", "Cursor"],
  ["vscode", "VS Code"],
  ["chatgpt", "ChatGPT"],
  ["hermes", "Hermes"],
  ["openclaw", "OpenClaw"],
  ["antigravity", "Antigravity"],
];

/** Steps of the loop, as docs/HARNESS.md describes them. */
const LOOP: [string, string, string][] = [
  ["design_brief", "Brief", "A design genome on 8 axes, sampled away from recent ones: palette, fonts, CSS, layout, SVG art and up to two photos."],
  ["your agent", "Build", "The agent's own model writes the page from the brief. Polira does not write the page."],
  ["check_site", "Check and fix", "Findings come back as exact fixes against the genome, including empty frames and art behind text. At most 3 passes."],
  ["rate_design", "Rate", "Your stars update the taste ledger, so later briefs lean toward what worked."],
];

/** The token's route through the diagram, and when (as a fraction of the loop) it reaches each box. */
const LOOP_PATH = "M85 62H470V94C450 130 320 130 300 100L285 62H680V202H85Z";
const LOOP_SECONDS = 9;
const LOOP_STOPS: [number, number, number, number, number][] = [
  [10, 30, 150, 64, 0], // design_brief
  [210, 30, 150, 64, 0.1], // your agent builds
  [410, 30, 150, 64, 0.21], // check_site
  [210, 30, 150, 64, 0.35], // back to the agent to fix
  [410, 30, 150, 64, 0.45], // checked again
  [610, 30, 140, 64, 0.55], // rate_design
  [290, 170, 200, 64, 0.77], // taste ledger
];

function LoopDiagram() {
  const box = "fill-[#111] stroke-[#ffd60a]";
  return (
    <svg viewBox="0 0 760 250" role="img" aria-labelledby="loop-svg-title" className="h-auto w-full">
      <title id="loop-svg-title">
        Your agent asks Polira for a brief, builds the page, sends it to check_site and applies the fixes up to 3 times, then sends your rating to the taste ledger, which shapes the next brief.
      </title>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0 0L10 5L0 10z" fill="#ffd60a" />
        </marker>
      </defs>
      {/* The token runs beneath the boxes, so it disappears into each step and comes out the other side. */}
      <g aria-hidden className="loop-run">
        <circle r="5" fill="#ffd60a" stroke="#070707" strokeWidth="2">
          <animateMotion dur={`${LOOP_SECONDS}s`} repeatCount="indefinite" path={LOOP_PATH} />
        </circle>
      </g>
      <g fontFamily="var(--font-archivo), sans-serif" fontSize="15" textAnchor="middle">
        <rect x="10" y="30" width="150" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="85" y="58" fill="#f4f0e4" fontWeight="700">design_brief</text>
        <text x="85" y="79" fill="#a29c8a" fontSize="13">genome + assets</text>

        <rect x="210" y="30" width="150" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="285" y="58" fill="#f4f0e4" fontWeight="700">Your agent</text>
        <text x="285" y="79" fill="#a29c8a" fontSize="13">builds the page</text>

        <rect x="410" y="30" width="150" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="485" y="58" fill="#f4f0e4" fontWeight="700">check_site</text>
        <text x="485" y="79" fill="#a29c8a" fontSize="13">exact fixes</text>

        <rect x="610" y="30" width="140" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="680" y="58" fill="#f4f0e4" fontWeight="700">rate_design</text>
        <text x="680" y="79" fill="#a29c8a" fontSize="13">1 to 5 stars</text>

        <rect x="290" y="170" width="200" height="64" rx="12" fill="#ffd60a" />
        <text x="390" y="198" fill="#000" fontWeight="700">Taste ledger</text>
        <text x="390" y="219" fill="#000" fontSize="13">Beta posteriors per axis</text>

        <path d="M160 62H204" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M360 62H404" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M560 62H604" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M470 94C450 130 320 130 300 100" stroke="#ffd60a" strokeWidth="2" strokeDasharray="5 5" markerEnd="url(#arrow)" fill="none" />
        <text x="385" y="142" fill="#d3cdbc" fontSize="13">fix and check again, max 3 passes</text>
        <path d="M680 94V202H496" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M290 202H85V100" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <text x="190" y="194" fill="#d3cdbc" fontSize="13">shapes the next brief</text>
      </g>
      {/* Each box lights as the token reaches it: brief, build, check, back to fix, check, rate, ledger. */}
      <g aria-hidden className="loop-run">
        {LOOP_STOPS.map(([x, y, w, hgt, at], i) => (
          <rect key={i} x={x} y={y} width={w} height={hgt} rx="12" className="loop-hi" style={{ animationDelay: `${at * LOOP_SECONDS - LOOP_SECONDS}s` }} />
        ))}
      </g>
    </svg>
  );
}

export default function Home() {
  return (
    <>
      <section className="mx-auto max-w-6xl px-5 pb-20 pt-14 sm:pt-20">
        <h1 className="display-wide max-w-4xl font-display text-[42px] font-extrabold leading-[0.95] tracking-[-0.045em] text-balance sm:text-[60px] lg:text-[72px]">
          A design harness for <span className="text-gate">AI coding agents.</span>
        </h1>
        <div className="mt-10 grid items-start gap-12 lg:grid-cols-[1fr_minmax(0,30rem)] lg:gap-16">
          <div>
            <p className="max-w-2xl text-[18px] leading-relaxed text-ink-soft sm:text-[20px]">
              Polira connects to your agent over MCP. Your agent&apos;s own model builds the page; Polira gives it a direction, real assets, guardrails and a check loop, so
              even a small model like Claude Haiku builds pages that do not look like every other AI landing page.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-4">
              <a href="#try" className="btn-press inline-flex items-center rounded-full bg-gate px-8 py-4 text-[18px] font-bold tracking-tight text-black hover:bg-cream">
                Try a brief
              </a>
              <ConnectAgent />
            </div>
            <p className="mt-10 text-[14px] text-muted">Works with Claude Code, Cursor and any client that speaks MCP.</p>
            <ul className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3" aria-label="Works with Claude Code, Claude, Cursor, VS Code, ChatGPT, Hermes, OpenClaw and Antigravity">
              {AGENTS.map(([id, label]) => (
                <li key={id} title={label} className="logo-chip">
                  <Logo name={id} size={26} />
                </li>
              ))}
            </ul>
          </div>
          <GenomeMatrix />
        </div>
      </section>

      <TryBrief />

      <section aria-labelledby="loop-title" className="mx-auto max-w-6xl px-5 pb-24">
        <h2 id="loop-title" className="display-wide max-w-2xl font-display text-[34px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[52px]">
          How it <span className="text-gate">works</span>
        </h2>
        <p className="mt-4 max-w-[62ch] text-[17px] leading-relaxed text-ink-soft">
          There are 28,094,155 distinct design genomes. The sampler keeps the last 24, rejects any new one within 2 axes of them, and still explores at random 20% of the
          time, so briefs do not collapse onto one look.
        </p>
        <div className="glass mt-10 hidden rounded-3xl p-8 sm:block" data-reveal>
          <LoopDiagram />
        </div>
        <ol className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {LOOP.map(([tool, title, body], i) => (
            <li key={tool} data-reveal style={{ transitionDelay: `${i * 90}ms` }}>
              <p className="font-mono text-[13px] text-gate">
                {i + 1}. {tool}
              </p>
              <h3 className="mt-2 font-display text-[20px] font-semibold tracking-tight text-cream">{title}</h3>
              <p className="mt-2 text-pretty text-[15px] leading-relaxed text-ink-soft">{body}</p>
            </li>
          ))}
        </ol>
      </section>

      <Gallery />
    </>
  );
}
