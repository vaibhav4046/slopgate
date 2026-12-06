import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight } from "@phosphor-icons/react/dist/ssr";
import { API_BASE } from "@/lib/api";
import { Logo } from "@/components/ConnectAgent";

export const metadata: Metadata = {
  title: "How Polira works",
  description: "What Polira does with your site, the three steps, what it will not do, and how the star ratings are used.",
};

const REPO_DOCS = "https://github.com/vaibhav4046/slopgate/blob/main/docs";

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

const STEPS = [
  ["Give it your address", "Type your site's address on the home page. If your site is not public yet, paste the page's code instead."],
  ["Compare and choose", "You see the new page next to a way to open your original, a before and after score, and a list of every claim that was removed and why. Keep the original, or keep the new version and download it."],
  ["Ask again if it is not right", "Press Show me another look for a different design. You can go back to any look from your visit. Then rate the look from one to five stars."],
];

const WILL_NOT = [
  "It will not write claims for you. Every sentence on the new page was already on your page.",
  "It will not invent customer names, reviews, prices or figures. Where your page needs one, it asks you a question instead.",
  "It will not publish anything. You download the file and put it live yourself.",
  "It will not ask you to sign in. Because of that, do not send private pages: previews are stored, and anyone with the link can read them.",
  "It can still make mistakes. Read the page before you publish it.",
];

const EVIDENCE = [
  ["EVIDENCE.md", "What was measured, how, and what the numbers do not prove."],
  ["REBUILD.md", "How a page is rebuilt, and the before and after runs on real pages."],
  ["REBUILD-RESULTS.json", "The raw results of those runs."],
  ["GATE.md", "What the page checker looks for."],
];

const sectionTitle = "font-display text-[26px] font-semibold tracking-tight text-cream sm:text-[30px]";
const bodyText = "mt-3 text-[17px] leading-relaxed text-ink-soft";
const link = "text-gate underline decoration-gate/40 underline-offset-4 hover:decoration-gate";

export default function About() {
  return (
    <div className="mx-auto max-w-3xl px-5 pb-24 pt-14 sm:px-8 sm:pt-20">
      <div aria-hidden className="stripe-bar w-24 rounded-full" />
      <h1 className="mt-6 font-display text-[40px] font-bold leading-[1.02] tracking-[-0.04em] text-balance sm:text-[60px]">How it works</h1>
      <p className="mt-5 text-[19px] leading-relaxed text-ink-soft">
        Polira takes the address of your website and gives back a cleaner version of it. It fixes layout and design
        problems, removes claims that nothing on your page backs up, and hands you a file you can download. You do not
        need to know how to code.
      </p>

      <section aria-labelledby="steps" className="mt-14">
        <h2 id="steps" className={sectionTitle}>Three steps</h2>
        <ol className="mt-5 space-y-4">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="glass flex gap-4 rounded-2xl p-5">
              <span aria-hidden className="w-8 shrink-0 font-display text-[34px] font-bold leading-none text-gate">{i + 1}</span>
              <div>
                <h3 className="text-[18px] font-semibold text-cream">{title}</h3>
                <p className="mt-1 text-[16px] leading-relaxed text-ink-soft">{text}</p>
              </div>
            </li>
          ))}
        </ol>
        <p className={bodyText}>
          Rather ask your agent? Press <Link className={link} href="/#connect">Connect</Link>, paste the link into
          Claude, ChatGPT or Cursor, then ask it to fix your site.
        </p>
        <ul className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-3 sm:gap-x-5" aria-label="Works with Claude, ChatGPT, Claude Code, Cursor, VS Code, Hermes, OpenClaw and Antigravity">
          {AGENTS.map(([id, label]) => (
            <li key={id} title={label}>
              <Logo name={id} size={26} />
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="not" className="mt-14">
        <h2 id="not" className={sectionTitle}>What it will not do</h2>
        <ul className="mt-5 space-y-3">
          {WILL_NOT.map((t) => (
            <li key={t} className="flex gap-3 text-[17px] leading-relaxed text-ink-soft">
              <span aria-hidden className="mt-2.5 h-1.5 w-4 shrink-0 bg-gate" />
              {t}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="learning" className="mt-14">
        <h2 id="learning" className={sectionTitle}>How the learning works</h2>
        <p className={bodyText}>
          Polira keeps a count of the one to five star ratings each design direction gets. When it picks a look for the
          next page, it chooses directions with higher average ratings more often, and it still tries the others. This is
          a small counting rule, not a trained model, and it learns only from star ratings, never from your pages. The
          current counts are public at{" "}
          <a className={link} href={`${API_BASE}/api/v1/learning`} target="_blank" rel="noopener noreferrer">
            the learning page<span className="sr-only"> (opens in a new tab)</span>
          </a>
          .
        </p>
      </section>

      <section aria-labelledby="evidence" className="mt-14">
        <h2 id="evidence" className={sectionTitle}>Evidence</h2>
        <p className={bodyText}>These files are in the open repository. Read them before you trust any score.</p>
        <ul className="mt-4 space-y-3">
          {EVIDENCE.map(([file, text]) => (
            <li key={file} className="glass rounded-xl px-4 py-3">
              <a className={`${link} inline-flex items-center gap-1 font-mono text-[14px]`} href={`${REPO_DOCS}/${file}`} target="_blank" rel="noopener noreferrer">
                docs/{file}
                <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
              <p className="mt-1 text-[15px] text-ink-soft">{text}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
