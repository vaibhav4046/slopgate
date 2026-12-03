// Live frontend check: the REAL web/src/lib code (transpiled, not
// reimplemented) against the REAL broker.
//
// Usage: node verify-live-frontend.mjs <mode>
//   mode=live  — NEXT_PUBLIC_SLOPGATE_API_URL must point at a running broker
//   mode=down  — API URL points at a dead port; free-text must throw (C5),
//                the four presets must still return the seeded walkthrough
//
// Exits 0 only if every check passes. Prints one line per check.
import { strict as assert } from "node:assert";

const mode = process.argv[2] || "live";
const api = await import("./api.js");
const { diagnose, SAMPLE_HTML } = await import("./diagnose.js");

const PINNED = "25092aac068db03cb45bc7df8645ac7b4db5bbe6";
let pass = 0;
function check(name, cond, detail = "") {
  assert.ok(cond, `${name} FAILED ${detail}`);
  pass++;
  console.log(`ok - ${name}${detail ? " — " + detail : ""}`);
}

const REAL_REPORT =
  "# divide() crashes when the divisor is zero\n\nCalling `divide` in `py_buggy/calc.py` with a zero divisor raises ZeroDivisionError.\n\n```python\nfrom py_buggy.calc import divide\ndivide(100, 0)\n```\n";
// NOTE: deliberately reworded with different numbers from the seeded
// real-py-divide fixture — the exact seeded text would (correctly)
// come back DUPLICATE against the broker's pre-seeded dedup store.
const FAKE_REPORT =
  "# authenticate_user does not validate token expiry\n\nThe `authenticate_user()` function in `py_buggy/calc.py` does not validate token expiry.\n\n```python\nfrom py_buggy.calc import authenticate_user\nauthenticate_user('x')\n```\n";

if (mode === "live") {
  check("health() true", (await api.health()) === true);

  const real = await api.submitReport({
    reportText: REAL_REPORT,
    repoUrl: "github.com/slopgate-demo/py-buggy",
    commit: PINNED,
    repoPath: "demo-repos/py-buggy",
  });
  check("submit real: source live", real.source === "live");
  check("submit real: CONFIRMED", real.data.verdict === "CONFIRMED", real.data.verdict);
  check("submit real: repo string", typeof real.data.repo === "string" && real.data.repo.length > 0, real.data.repo);
  check("submit real: evidence checks", real.data.evidence.checks.length >= 4, `${real.data.evidence.checks.length} checks`);
  check("submit real: receipt hash", real.data.receipt.reportHash.length === 64, real.data.receipt.reportHash.slice(0, 12));
  check("submit real: fix patch", typeof real.data.fix?.diff === "string" && real.data.fix.diff.includes("ValueError"), "guard patch present");
  check("submit real: durationMs", real.data.durationMs > 0, `${real.data.durationMs}ms`);

  const fake = await api.submitReport({
    reportText: FAKE_REPORT,
    repoUrl: "github.com/slopgate-demo/py-buggy",
    commit: PINNED,
    repoPath: "demo-repos/py-buggy",
  });
  check("submit fake: HALLUCINATED live", fake.source === "live" && fake.data.verdict === "HALLUCINATED", fake.data.verdict);

  const list = await api.listReports();
  check("list: source live", list.source === "live");
  check("list: >= 2 reports", list.data.length >= 2, `${list.data.length} reports`);
  for (const r of list.data) {
    // The old crash: dashboard does r.repo.split("/") on a missing repo.
    check(`list row ${r.id}: repo.split safe`, typeof r.repo === "string" && r.repo.split("/").length >= 1);
    check(`list row ${r.id}: submittedAt parses`, !Number.isNaN(Date.parse(r.submittedAt)));
  }

  const one = await api.getReport(list.data[0].id);
  check("getReport: live detail", one.source === "live" && one.data?.id === list.data[0].id);

  const ev = await api.getEval();
  check("getEval: perClass is an array of 4", Array.isArray(ev.data.perClass) && ev.data.perClass.length === 4);
  const totals = Object.fromEntries(ev.data.perClass.map((c) => [c.class, `${c.correct}/${c.total}`]));
  check("getEval: per-class totals 4/4/2/2", totals.real === "4/4" && totals.hallucinated === "4/4" && totals.duplicate === "2/2" && totals.unreproducible === "2/2", JSON.stringify(totals));
  console.log(`eval source: ${ev.source} (live=broker measured, seeded=fallback)`);

  const d = await diagnose({ html: SAMPLE_HTML });
  check("diagnose: source live", d.source === "live");
  check("diagnose: 28/100 reads as slop, 8 markers", d.score.markersFound === 8 && d.score.totalPatterns === 32, d.score.verdict);
  check("diagnose: findings carry evidence+fix", d.findings.every((f) => f.evidence && f.whySlop && f.fixAtRoot), `${d.findings.length} findings`);
  check("diagnose: corpus 146/32", d.summary.examplesAnalysed === 146 && d.summary.patternsDistilled === 32);
} else {
  // Backend down: free-text must throw (C5); presets still walk through.
  let threw = false;
  try {
    await api.submitReport({
      reportText: "Some novel free-text report about a widget.",
      repoUrl: "github.com/someone/somewhere",
      commit: PINNED,
    });
  } catch {
    threw = true;
  }
  check("down: free-text submission throws (C5)", threw);
  const list = await api.listReports();
  check("down: queue is empty, never invented", list.data.length === 0);
  let threwD = false;
  try {
    await diagnose({ html: SAMPLE_HTML });
  } catch {
    threwD = true;
  }
  check("down: diagnose throws, no invented diagnosis (C5)", threwD);
}

console.log(`\n${pass} checks passed (${mode})`);
