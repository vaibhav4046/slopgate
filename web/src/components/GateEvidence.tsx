import ev from "@/data/gate-evidence.json";

const RULE_LABEL: Record<string, string> = {
  "layout-template-fingerprint": "template fingerprint",
  "stub-link": "dead # links",
  "mobile-overflow": "sideways scroll on phones",
  "placeholder-text": "unfinished template copy",
  "broken-image": "broken images",
  "script-error": "script errors",
};

const GITHUB_REAL_VS_SLOP = "https://github.com/vaibhav4046/slopgate/blob/main/docs/REAL-VS-SLOP.md";

const range = (lo: number, hi: number) => (lo === hi ? `${lo}` : `${lo} to ${hi}`);

const Row = ({ n, title, children }: { n: string; title: string; children: React.ReactNode }) => (
  <li className="grid grid-cols-1 gap-x-8 gap-y-2 border-b border-line py-6 md:grid-cols-[3rem_minmax(0,16rem)_minmax(0,1fr)]">
    <span className="font-mono text-[12px] text-muted">{n}</span>
    <h3 className="font-display text-[19px] font-semibold leading-snug">{title}</h3>
    <div className="text-[15px] leading-relaxed text-ink-soft [overflow-wrap:anywhere]">{children}</div>
  </li>
);

export function GateEvidence() {
  const { sites, rebuild, pairs, flows, repos, control } = ev;
  const broken = flows["broken-login.html"];
  const fixed = flows["fixed-login.html"];
  const failRepos = repos.filter((r) => r.verdict === "FAIL").length;
  return (
    <ol className="border-t border-ink">
      <Row n="01" title="Real slop sites, gated">
        We rendered {sites.gated} of {sites.sampled} real sites (roast-list templates plus the sloppiest hackathon entries);{" "}
        {sites.inconclusive} blocked our headless browser and is reported INCONCLUSIVE, not counted. {sites.pass} PASS and {sites.fail}{" "}
        FAIL ({sites.fail_pct}% of the sample). Most common blockers:{" "}
        {sites.top_errors.slice(0, 4).map((e, i) => (
          <span key={e.rule}>
            {i > 0 ? "; " : ""}
            {RULE_LABEL[e.rule] ?? e.rule} on {e.sites} sites
          </span>
        ))}
        . The template fingerprint is a warning, not an error: it appears on {sites.top_warnings[0].sites} sites and never blocks. Only{" "}
        {sites.clean} sites had no errors and no warnings.
      </Row>
      <Row n="02" title="Slop to Product, run on the same sites">
        Each of the {rebuild.real_n} real sites rebuilt from only the sentences it already had, then gated again: PASS{" "}
        {rebuild.before_pass} &rarr; {rebuild.after_pass}, errors {rebuild.errors_before} &rarr; {rebuild.errors_after}, warnings{" "}
        {rebuild.warns_before} &rarr; {rebuild.warns_after}, median slop score {rebuild.median_before} &rarr; {rebuild.median_after}.{" "}
        {rebuild.regressions} pages got worse. The rebuild removes the specific defects the gate lists (dead links, unsourced numbers);
        it is a defect check, not a quality score. All {rebuild.fictional_n} fictional all-slop pages still FAIL, by design: a page
        with nothing concrete in it comes back nearly empty with a list of what a human must write.
      </Row>
      <Row n="03" title="Slop in, premium out">
        {pairs.n} fictional products, each built twice: once as slop, once from a SlopGate design brief. Before: {pairs.before_pass} passed.
        After: {pairs.after_premium} passed with no errors and no warnings at phone, tablet and desktop width. Each slop page failed (errors:{" "}
        {range(pairs.before_errors_min, pairs.before_errors_max)}, warnings:{" "}
        {range(pairs.before_warnings_min, pairs.before_warnings_max)}).
      </Row>
      <Row n="04" title="A broken login, caught">
        The same scripted login on two pages. The broken one has a button that does nothing:{" "}
        {broken.verdict} at {broken.passed} of {broken.total} steps, flagged {broken.rules.join(", ") || "no dead click"}. The fixed one:{" "}
        {fixed.verdict}, {fixed.passed} of {fixed.total} steps.
      </Row>
      <Row n="05" title="Claims checked against code">
        Claim audit on {repos.length} of the author&rsquo;s own repositories: {failRepos} FAIL (stub code behind a feature
        the README names). No code from them is published here, only counts.
      </Row>
      <Row n="06" title="What this does not show">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            The gate is a defect lint, not an AI-slop detector. In a control run on {control.n} respected product sites it failed{" "}
            {control.fail} ({control.fail_pct}%), against {sites.fail_pct}% of the slop sample, so a FAIL is a statement about one page load,
            not about quality or authorship.{" "}
            <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href={GITHUB_REAL_VS_SLOP}>
              Control experiment and its limits
            </a>
            .
          </li>
          <li>The slop in row 03 is fictional, written by us from the patterns row 01 measured. It is not a redesign of anyone&rsquo;s real site.</li>
          <li>All twelve premium rebuilds share one layout skeleton; palette and type pairing differ.</li>
          <li>Passing the gate means the measured checks pass. It does not mean the design is good, or that the product wins anything.</li>
        </ul>
      </Row>
    </ol>
  );
}
