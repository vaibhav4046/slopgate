import Link from "next/link";
import ConnectAgent, { Logo } from "@/components/ConnectAgent";

/** Home: one job, one button. Everything else lives one click away on /about. */
export default function Home() {
  return (
    <section className="relative isolate flex min-h-[calc(100vh-56px)] flex-col items-center justify-center overflow-hidden px-5 pb-24 pt-16 text-center">
      <div aria-hidden className="stripe-field">
        <div className="stripe-run stripe-run-a" />
        <div className="stripe-run stripe-run-b" />
      </div>

      <p className="relative font-mono text-[12px] uppercase tracking-[0.22em] text-gate">
        MCP · Claude · ChatGPT · Cursor · anything
      </p>
      <h1 className="relative mt-5 font-display text-[48px] font-bold leading-[0.98] tracking-[-0.05em] text-balance sm:text-[88px]">
        Does it do
        <br />
        <span className="text-gate">what it says?</span>
      </h1>
      <p className="relative mt-6 max-w-lg text-[18px] leading-relaxed text-ink-soft sm:text-[20px]">
        Give your agent a checker for bug reports and web pages. One link, no sign-in.
      </p>

      <div className="relative mt-10">
        <ConnectAgent />
      </div>

      <div className="relative mt-8 flex items-center justify-center gap-5" aria-label="Works with Claude, ChatGPT, Claude Code, Cursor and VS Code">
        {[["claude", "Claude"], ["chatgpt", "ChatGPT"], ["claude-code", "Claude Code"], ["cursor", "Cursor"], ["vscode", "VS Code"]].map(([id, label]) => (
          <span key={id} title={label} className="opacity-90 transition-opacity hover:opacity-100">
            <Logo name={id} size={30} />
          </span>
        ))}
      </div>
      <p className="relative mt-4 font-mono text-[12px] text-muted">
        verify_report · diagnose_slop · rebuild_page
      </p>

      <nav aria-label="More" className="glass-nav absolute bottom-6 left-1/2 flex w-max max-w-[92vw] -translate-x-1/2 flex-wrap items-center justify-center gap-x-6 gap-y-1 rounded-full border border-gate/25 px-6 py-2.5 text-[13px] text-ink-soft">
        <Link className="transition-colors hover:text-gate" href="/about">How it works</Link>
        <Link className="transition-colors hover:text-gate" href="/about#demo">Live demo</Link>
        <Link className="transition-colors hover:text-gate" href="/rebuild">Slop to Product</Link>
        <Link className="transition-colors hover:text-gate" href="/about#eval">Evidence</Link>
        <a className="transition-colors hover:text-gate" href="https://github.com/vaibhav4046/slopgate" target="_blank" rel="noopener noreferrer">GitHub</a>
      </nav>
    </section>
  );
}
