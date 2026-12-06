import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight } from "@phosphor-icons/react/dist/ssr";
import { API_BASE } from "@/lib/api";
import { Logo } from "@/components/ConnectAgent";

export const metadata: Metadata = {
  title: "How Polira works",
  description: "Polira is an MCP harness for AI coding agents: a brief, a WCAG 2.2 AA check loop with exact fixes, and a screen-reader transcript. What it stores, what it will not do, and the evidence.",
};

const REPO_DOCS = "https://github.com/vaibhav4046/slopgate/blob/main/docs";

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

const STEPS: [string, string, string][] = [
  ["Connect once", "", "Press Connect and add the link to your agent. In Claude Code it is one command. No sign-in, no key."],
  ["Ask for what you want", "design_brief · find_images", "Say what you are building and, if you like, a style: pixel, neon, art deco, anything. Your agent asks Polira for a brief and gets a design genome on 8 axes that differs from recent ones, with a palette checked for contrast, fonts, layout, motion code and SVG art, plus up to two real CC0 or public-domain photos when there is something to photograph."],
  ["It checks its own work", "check_site · hear_page", "When the page is written, your agent sends it to Polira. check_site runs WCAG 2.2 AA and design checks and returns every problem as an exact fix. hear_page returns what a screen reader would announce, with the places a blind visitor gets stuck. The agent fixes and repeats, at most 3 passes."],
  ["Tell it what you think", "rate_design", "Give the result one to five stars. The rating counts for the direction that produced it, so the next brief leans toward what people liked."],
];

const WILL_NOT = [
  "It does not write your words or invent reviews, prices or figures. The older content check flags some unsupported claims, such as bare statistics, but not all of them.",
  "It does not read your files or run code. Your agent sends only what it chooses: what you are building, a style, and the page when it checks it.",
  "It has no model of its own. Your agent does the writing; Polira gives it direction, assets and checks.",
  "It does not make a page fully WCAG conformant. Automated checks catch only part of WCAG; test with real people and assistive technology too.",
  "It can still be wrong. Look at the page before you put it live.",
];

const EVIDENCE = [
  ["HARNESS.md", "The tools, the loop, the guardrails and what learns from what."],
  ["AB-RESULTS.md", "24 pages built by Claude Haiku on its own, redesigned without Polira and with it, measured the same way."],
  ["EVIDENCE.md", "Earlier measurements, how they were taken, and what the numbers do not prove."],
];

/** From the storage table in docs/HARNESS.md. */
const STORES: [string, string][] = [
  ["design_brief", "one row saying that genome was issued."],
  ["check_site", "with a genome_id, a row per pass and, on the first 3 passes of a genome this server issued, reward and finding counts. Without one, nothing new. The page itself is not kept."],
  ["rate_design", "only for a genome this server issued: reward rows and one rating row. Your note is checked and then dropped, never stored."],
  ["find_images", "nothing."],
];

const sectionTitle = "font-display text-[26px] font-semibold tracking-tight text-cream sm:text-[30px]";
const bodyText = "mt-3 text-pretty text-[17px] leading-relaxed text-ink-soft";
const link = "text-gate underline decoration-gate/40 underline-offset-4 hover:decoration-gate";

export default function About() {
  return (
    <div className="mx-auto max-w-2xl px-5 pb-24 pt-14 sm:px-8 sm:pt-20">
      <div aria-hidden className="stripe-bar w-24 rounded-full" />
      <h1 className="display-wide mt-6 font-display text-[40px] font-extrabold leading-[1] tracking-[-0.04em] text-balance sm:text-[60px]">
        How it <span className="text-gate">works</span>
      </h1>
      <p className="mt-5 text-pretty text-[19px] leading-relaxed text-ink-soft">
        Polira is a harness your coding agent connects to over MCP. The agent&apos;s own model does the building. Polira checks the page against WCAG 2.2 AA, hands
        back exact fixes, and reads the page the way a screen reader does, so the pages an agent ships can be used by people who are blind, have low vision or use
        only a keyboard. It also gives the agent a design direction and real assets, so the pages stop looking like every other page an agent has built.
      </p>

      <section aria-labelledby="steps" className="mt-14">
        <h2 id="steps" className={sectionTitle}>Four steps</h2>
        <ol className="mt-5 space-y-4">
          {STEPS.map(([title, tool, text], i) => (
            <li key={title} className="glass flex gap-4 rounded-2xl p-5">
              <span aria-hidden className="w-8 shrink-0 font-display text-[34px] font-bold leading-none text-gate">{i + 1}</span>
              <div>
                <h3 className="text-[18px] font-semibold text-cream">{title}</h3>
                {tool && <p className="mt-1 font-mono text-[12px] text-gate">{tool}</p>}
                <p className="mt-1 text-pretty text-[16px] leading-relaxed text-ink-soft">{text}</p>
              </div>
            </li>
          ))}
        </ol>
        <p className={bodyText}>
          <Link className={link} href="/#connect">Connect</Link> works with Claude Code, Claude, Cursor, VS Code and any agent that speaks MCP.
        </p>
        <ul className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-3 sm:gap-x-5" aria-label="Works with Claude Code, Claude, Cursor, VS Code, ChatGPT, Hermes, OpenClaw and Antigravity">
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
            <li key={t} className="flex gap-3 text-pretty text-[17px] leading-relaxed text-ink-soft">
              <span aria-hidden className="mt-2.5 h-1.5 w-4 shrink-0 bg-gate" />
              {t}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="learning" className="mt-14">
        <h2 id="learning" className={sectionTitle}>How it gets better</h2>
        <p className={bodyText}>
          Every brief has a genome_id. When your agent checks a page built from it, the score counts for that genome&apos;s axis values; when you rate it, your stars
          count 3 times as much. Each value keeps a Beta posterior, and the sampler draws from them but still picks at random 20% of the time. Only genomes this
          server issued can earn rewards. The mistakes agents make most often go into new briefs as warnings. This is a counting rule, not a trained model, and a
          read-only summary is on{" "}
          <a className={link} href={`${API_BASE}/api/v1/learning`} target="_blank" rel="noopener noreferrer">
            the learning page<span className="sr-only"> (opens in a new tab)</span>
          </a>
          .
        </p>
      </section>

      <section aria-labelledby="storage" className="mt-14">
        <h2 id="storage" className={sectionTitle}>What it stores</h2>
        <ul className="mt-5 space-y-3">
          {STORES.map(([tool, text]) => (
            <li key={tool} className="max-w-[62ch] text-pretty text-[16px] leading-relaxed text-ink-soft">
              <code className="font-mono text-[14px] text-gate">{tool}</code>: {text}
            </li>
          ))}
        </ul>
        <p className={bodyText}>
          These rows go to the database when one is set, to a JSON ledger file when that is set, and otherwise stay in memory until the server restarts.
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
