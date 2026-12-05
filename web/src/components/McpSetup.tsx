"use client";

import { useState } from "react";
import { Check, Copy } from "@phosphor-icons/react";

const DESKTOP_CONFIG = `{
  "mcpServers": {
    "slopgate": {
      "command": "python",
      "args": ["mcp-server/server.py"],
      "cwd": "/path/to/slopgate",
      "env": {
        "SLOPGATE_API_URL": "http://localhost:8000"
      }
    }
  }
}`;

const CLAUDE_CODE_CONFIG = `/plugin marketplace add vaibhav4046/slopgate
/plugin install slopgate@slopgate
# needs uv on PATH; the server's Python packages install on first start
# then: /slopgate:audit <url>   /slopgate:verify <report>   /slopgate:gate <url|folder>`;

const TOOLS = [
  { name: "audit_site", desc: "Does the product do what its pages say? Reload, send, click, scroll at 375/768/1440 px." },
  { name: "audit_report", desc: "Full pipeline on a pasted bug report: verdict + receipt." },
  { name: "verify_claims", desc: "Evidence only: does each cited file, function and commit exist?" },
  { name: "reproduce_poc", desc: "Run the PoC in the sandbox and report the exit code." },
  { name: "gate_page", desc: "Ship gate for a running page: broken links, errors, sideways scroll, missing basics." },
  { name: "gate_repo", desc: "README claims versus the code: tests that exist, models that are really called." },
];

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      className="inline-flex items-center gap-1.5 rounded-full border border-cream/30 px-3 py-1.5 text-[12px] font-medium transition-all hover:bg-paper hover:text-ink active:scale-[0.97]"
      aria-label={label}
    >
      {copied ? <Check weight="bold" className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export default function McpSetup() {
  const [tab, setTab] = useState<"desktop" | "code">("code");
  const config = tab === "desktop" ? DESKTOP_CONFIG : CLAUDE_CODE_CONFIG;
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <div>
        <p className="text-[17px] leading-relaxed text-cream/75">
          SlopGate is an MCP server first and a dashboard second. Connect it to Claude and
          it audits and fixes code whenever you ship — the same pipeline as the demo,
          inside your editor, with the same signed receipts.
        </p>
        <ul className="mt-6 space-y-3">
          {TOOLS.map((t) => (
            <li key={t.name} className="flex items-start gap-3 border-b border-line-dark pb-3">
              <code className="mt-0.5 shrink-0 rounded bg-cream/10 px-2 py-0.5 font-mono text-[12.5px] text-orange-300">
                {t.name}
              </code>
              <span className="text-[14.5px] leading-relaxed text-cream/70">{t.desc}</span>
            </li>
          ))}
        </ul>
        <p className="mt-5 text-[13px] leading-relaxed text-cream/45">
          18 tools in all. The rest (propose_fix, gate_flow, design_brief, list_rules,
          diagnose_slop, remediate_slop, list_verdicts and the Claude Code workflow set: session_audit,
          code_scan, backup_clone, verify_changes, apply_clone) are listed by the server itself.
          Full guide: docs/mcp-client-setup.md.
        </p>
      </div>
      <div className="rounded-2xl border border-line-dark bg-black/40 p-5">
        <div className="flex items-center gap-2" role="tablist" aria-label="MCP setup">
          <button
            role="tab"
            aria-selected={tab === "desktop"}
            onClick={() => setTab("desktop")}
            className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
              tab === "desktop" ? "bg-gate text-black" : "text-cream/60 hover:text-cream"
            }`}
          >
            Claude Desktop
          </button>
          <button
            role="tab"
            aria-selected={tab === "code"}
            onClick={() => setTab("code")}
            className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
              tab === "code" ? "bg-gate text-black" : "text-cream/60 hover:text-cream"
            }`}
          >
            Claude Code
          </button>
          <span className="ml-auto">
            <CopyButton text={config} label="Copy MCP config" />
          </span>
        </div>
        <pre className="codeblock thin-scroll mt-4 overflow-auto whitespace-pre rounded-xl bg-black/50 p-4 text-[13px] text-cream/85">
          {config}
        </pre>
        <p className="mt-3 font-mono text-[11px] leading-relaxed text-cream/45">
          stdio transport · Python MCP SDK · imports the same core package as the
          FastAPI broker — one verdict logic, two doors in.
        </p>
      </div>
    </div>
  );
}
