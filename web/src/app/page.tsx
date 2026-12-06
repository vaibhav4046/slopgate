import ConnectAgent, { Logo } from "@/components/ConnectAgent";
import FixSite from "@/components/FixSite";
import Gallery from "@/components/Gallery";

const AGENTS = [
  ["claude", "Claude"],
  ["chatgpt", "ChatGPT"],
  ["claude-code", "Claude Code"],
  ["cursor", "Cursor"],
  ["vscode", "VS Code"],
  ["hermes", "Hermes"],
  ["openclaw", "OpenClaw"],
  ["antigravity", "Antigravity"],
];

/** Home: one input, one button. The result appears below on the same page. */
export default function Home() {
  return (
    <section className="relative isolate overflow-hidden px-5 pb-24 pt-14 text-center sm:pt-20">
      <p className="relative font-mono text-[12px] uppercase tracking-[0.2em] text-gate [text-shadow:0_0_10px_rgb(0_0_0/0.95)]">No sign-in. No developer needed.</p>
      <h1 className="relative mx-auto mt-5 max-w-4xl font-display text-[42px] font-bold leading-[1] tracking-[-0.045em] text-balance sm:text-[76px]">
        Give us your site.
        <br />
        <span className="text-gate">Get back one that works.</span>
      </h1>
      <p className="relative mx-auto mt-6 max-w-xl text-[18px] leading-relaxed text-ink-soft sm:text-[20px]">
        Polira reads your page, fixes what is broken, removes claims it cannot back up, and gives you a cleaner design to download.
      </p>

      <div className="relative mt-10">
        <FixSite />
      </div>

      <div className="relative mx-auto mt-14 flex max-w-2xl flex-col items-center gap-4 border-t border-gate/20 pt-10">
        <h2 className="font-display text-[22px] font-semibold tracking-tight text-cream">Prefer to ask your agent?</h2>
        <p className="max-w-md text-[15px] leading-relaxed text-ink-soft">
          Connect Polira once. Then tell Claude, ChatGPT or Cursor to fix your site.
        </p>
        <ConnectAgent />
        <ul className="mt-1 flex flex-wrap items-center justify-center gap-x-4 gap-y-3 sm:gap-x-5" aria-label="Works with Claude, ChatGPT, Claude Code, Cursor, VS Code, Hermes, OpenClaw and Antigravity">
          {AGENTS.map(([id, label]) => (
            <li key={id} title={label}>
              <Logo name={id} size={28} />
            </li>
          ))}
        </ul>
      </div>

      <Gallery />
    </section>
  );
}
