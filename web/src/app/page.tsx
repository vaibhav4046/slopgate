import ConnectAgent, { Logo } from "@/components/ConnectAgent";
import A11yMatrix from "@/components/A11yMatrix";
import A11yProof from "@/components/A11yProof";
import Gallery from "@/components/Gallery";
import HearPage from "@/components/HearPage";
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

/** Steps of the loop, as docs/HARNESS.md describes them, with hear_page added. */
const LOOP: [string, string, string][] = [
  ["design_brief", "Brief", "A direction for the page: a palette checked for contrast, fonts, layout and real photos."],
  ["your agent", "Build", "Your agent's own model writes the page from the brief. Polira does not write the page."],
  ["check_site", "Check", "WCAG 2.2 AA and design checks. Every problem comes back as an exact fix: which element, what rule, what to change."],
  ["hear_page", "Listen", "What a screen reader would say on the page, line by line, so the agent hears where a blind visitor gets stuck. Then fix and repeat, at most 3 passes."],
];

/** The token's route through the diagram, and when (as a fraction of the loop) it reaches each box. */
const LOOP_PATH = "M85 62H680V94C660 140 320 140 300 100L285 62H680V170";
const LOOP_SECONDS = 9;
const LOOP_STOPS: [number, number, number, number, number][] = [
  [10, 30, 150, 64, 0], // design_brief
  [210, 30, 150, 64, 0.08], // your agent builds
  [410, 30, 150, 64, 0.2], // check_site
  [610, 30, 140, 64, 0.33], // hear_page
  [210, 30, 150, 64, 0.68], // back to the agent to fix
  [410, 30, 150, 64, 0.76], // checked again
  [610, 30, 140, 64, 0.89], // heard again
  [470, 170, 280, 64, 0.97], // a page everyone can use
];

function LoopDiagram() {
  const box = "fill-[#111] stroke-[#ffd60a]";
  return (
    <svg viewBox="0 0 760 250" role="img" aria-labelledby="loop-svg-title" className="h-auto w-full">
      <title id="loop-svg-title">
        Your agent asks Polira for a brief, builds the page, sends it to check_site and hear_page, and applies the fixes up to 3 times until the page passes.
      </title>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0 0L10 5L0 10z" fill="#ffd60a" />
        </marker>
      </defs>
      <g aria-hidden className="loop-run">
        <circle r="5" fill="#ffd60a" stroke="#070707" strokeWidth="2">
          <animateMotion dur={`${LOOP_SECONDS}s`} repeatCount="indefinite" path={LOOP_PATH} />
        </circle>
      </g>
      <g fontFamily="var(--font-archivo), sans-serif" fontSize="15" textAnchor="middle">
        <rect x="10" y="30" width="150" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="85" y="58" fill="#f4f0e4" fontWeight="700">design_brief</text>
        <text x="85" y="79" fill="#a29c8a" fontSize="13">direction + assets</text>

        <rect x="210" y="30" width="150" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="285" y="58" fill="#f4f0e4" fontWeight="700">Your agent</text>
        <text x="285" y="79" fill="#a29c8a" fontSize="13">builds the page</text>

        <rect x="410" y="30" width="150" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="485" y="58" fill="#f4f0e4" fontWeight="700">check_site</text>
        <text x="485" y="79" fill="#a29c8a" fontSize="13">WCAG + exact fixes</text>

        <rect x="610" y="30" width="140" height="64" rx="12" className={box} strokeWidth="1.5" />
        <text x="680" y="58" fill="#f4f0e4" fontWeight="700">hear_page</text>
        <text x="680" y="79" fill="#a29c8a" fontSize="13">screen reader view</text>

        <rect x="470" y="170" width="280" height="64" rx="12" fill="#ffd60a" />
        <text x="610" y="198" fill="#000" fontWeight="700">A page everyone can use</text>
        <text x="610" y="219" fill="#000" fontSize="13">goal: no serious violations</text>

        <path d="M160 62H204" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M360 62H404" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M560 62H604" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
        <path d="M660 94C640 140 320 140 300 100" stroke="#ffd60a" strokeWidth="2" strokeDasharray="5 5" markerEnd="url(#arrow)" fill="none" />
        <text x="300" y="160" fill="#d3cdbc" fontSize="13">fix and go again, max 3 passes</text>
        <path d="M720 94V164" stroke="#ffd60a" strokeWidth="2" markerEnd="url(#arrow)" fill="none" />
      </g>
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
        <h1 className="display-wide max-w-4xl font-display text-[40px] font-extrabold leading-[0.98] tracking-[-0.045em] text-balance sm:text-[58px] lg:text-[68px]">
          Your agent builds the page. <span className="text-gate">Polira checks it and tells it what to fix.</span>
        </h1>
        <div className="mt-10 grid items-start gap-12 lg:grid-cols-[1fr_minmax(0,30rem)] lg:gap-16">
          <div>
            <p className="max-w-2xl text-pretty text-[18px] leading-relaxed text-ink-soft sm:text-[20px]">
              AI coding agents ship pages that people with disabilities cannot use: text too faint to read, images with no description, buttons a screen reader cannot
              name. Polira is the harness your agent connects to over MCP. It checks the page against WCAG 2.2 AA, hands back exact fixes, and lets you hear the page the
              way a screen reader reads it, as an approximation.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-4">
              <a href="#hear" className="btn-press inline-flex items-center rounded-full bg-gate px-8 py-4 text-[18px] font-bold tracking-tight text-black hover:bg-cream">
                Hear a page
              </a>
              <a href="#proof" className="link-quiet text-[17px] font-semibold text-cream">
                See the measurements
              </a>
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
          <A11yMatrix />
        </div>
      </section>

      <HearPage />

      <A11yProof />

      <section aria-labelledby="loop-title" className="mx-auto max-w-6xl px-5 pb-24">
        <h2 id="loop-title" className="display-wide max-w-2xl font-display text-[34px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[52px]">
          How it <span className="text-gate">works</span>
        </h2>
        <p className="mt-4 max-w-[62ch] text-pretty text-[17px] leading-relaxed text-ink-soft">
          Your agent calls five tools: <code className="font-mono text-[15px] text-gate">design_brief</code>, <code className="font-mono text-[15px] text-gate">find_images</code>,{" "}
          <code className="font-mono text-[15px] text-gate">check_site</code>, <code className="font-mono text-[15px] text-gate">hear_page</code> and{" "}
          <code className="font-mono text-[15px] text-gate">rate_design</code>. The loop below is the part that makes pages usable.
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

      <section id="connect-section" aria-labelledby="connect-section-title" className="mx-auto max-w-6xl scroll-mt-24 px-5 pb-16">
        <h2 id="connect-section-title" className="display-wide max-w-3xl font-display text-[30px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[44px]">
          Add it to your <span className="text-gate">agent.</span>
        </h2>
        <p className="mt-4 max-w-[62ch] text-pretty text-[17px] leading-relaxed text-ink-soft">
          One MCP link, no sign-in and no key. Your agent keeps writing the page; Polira checks it and tells it what to fix.
        </p>
        <div className="mt-8">
          <ConnectAgent />
        </div>
      </section>

      <TryBrief />

      <Gallery />
    </>
  );
}
