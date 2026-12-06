// Independent engine for round 7: HTML_CodeSniffer (WCAG2AA) via pa11y, on every page of every arm.
// Writes benchmarks/ab7/runs/<id>/<arm>/htmlcs.json = {errors, warnings, notices, codes}
import pa11y from "pa11y";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const AB = process.env.AB_DIR || "benchmarks/ab7";
const CHROME = process.env.CHROME_PATH; // path to a Chromium/Chrome executable
const ids = fs.readFileSync(path.join(AB, "prompts.tsv"), "utf8").split(/\r?\n/).filter(Boolean).map((l) => l.split("\t")[0]);
const arms = (process.argv[2] || "XYPQ").split("");
for (const arm of arms) {
  for (const id of ids) {
    const out = path.join(AB, "runs", id, arm, "htmlcs.json");
    if (fs.existsSync(out)) continue;
    const file = path.join(AB, "runs", id, arm, "index.html");
    try {
      const r = await pa11y(pathToFileURL(file).href, {
        runners: ["htmlcs"], standard: "WCAG2AA", timeout: 60000, wait: 800,
        chromeLaunchConfig: { executablePath: CHROME, args: ["--no-sandbox"] },
        viewport: { width: 1440, height: 900 },
      });
      const c = { error: 0, warning: 0, notice: 0 };
      const codes = {};
      for (const i of r.issues) {
        c[i.type] = (c[i.type] || 0) + 1;
        if (i.type === "error") codes[i.code.split(".").slice(-1)[0] + ":" + i.code.split(".")[3]] = (codes[i.code.split(".").slice(-1)[0] + ":" + i.code.split(".")[3]] || 0) + 1;
      }
      fs.writeFileSync(out, JSON.stringify({ errors: c.error, warnings: c.warning, notices: c.notice, codes }, null, 1));
      console.log(arm, id, c.error);
    } catch (e) {
      console.log(arm, id, "FAIL", String(e).slice(0, 120));
    }
  }
}
