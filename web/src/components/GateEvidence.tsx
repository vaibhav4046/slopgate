import ev from "@/data/gate-evidence.json";

const RULE_LABEL: Record<string, string> = {
  "layout-template-fingerprint": "template fingerprint",
  "stub-link": "dead # links",
  "mobile-overflow": "sideways scroll on phones",
  "placeholder-text": "unfinished template copy",
  "broken-image": "broken images",
};

const Row = ({ n, title, children }: { n: string; title: string; children: React.ReactNode }) => (
  <li className="grid grid-cols-1 gap-x-8 gap-y-2 border-b border-line py-6 md:grid-cols-[3rem_minmax(0,16rem)_minmax(0,1fr)]">
    <span className="font-mono text-[12px] text-muted">{n}</span>
    <h3 className="font-display text-[19px] font-semibold leading-snug">{title}</h3>
    <div className="text-[15px] leading-relaxed text-ink-soft [overflow-wrap:anywhere]">{children}</div>
  </li>
);

export function GateEvidence() {
  const { sites, pairs, flows, repos } = ev;
  const broken = flows["broken-login.html"];
  const fixed = flows["fixed-login.html"];
  const failRepos = repos.filter((r) => r.verdict === "FAIL").length;
  return (
    <ol className="border-t border-ink">
      <Row n="01" title="Real slop sites, gated">
        We rendered {sites.gated} real sites (roast-list templates plus the sloppiest hackathon entries; {sites.sampled} sampled, one
        timed out). {sites.fail} FAIL ({sites.fail_pct}%). Only {sites.clean} came out with no errors and no warnings. Most common
        blockers:{" "}
        {sites.top_errors.slice(0, 4).map((e, i) => (
          <span key={e.rule}>
            {i > 0 ? "; " : ""}
            {RULE_LABEL[e.rule] ?? e.rule} on {e.sites} sites
          </span>
        ))}
        .
      </Row>
      <Row n="02" title="Slop in, premium out">
        {pairs.n} fictional products, each built twice: once as slop, once from a SlopGate design brief. Before:{" "}
        {pairs.before_pass} passed. After: {pairs.after_premium} passed with no errors and no warnings at phone, tablet and desktop width. Each
        slop page failed with {pairs.before_errors_each.join(", ")} errors and {pairs.before_warnings_each.join(", ")} warnings.
      </Row>
      <Row n="03" title="A broken login, caught">
        The same scripted login on two pages. The broken one has a button that does nothing:{" "}
        {broken.verdict} at {broken.passed} of {broken.total} steps, flagged {broken.rules.join(", ") || "no dead click"}. The fixed one:{" "}
        {fixed.verdict}, {fixed.passed} of {fixed.total} steps.
      </Row>
      <Row n="04" title="Claims checked against code">
        Claim audit on {repos.length} of the author&rsquo;s own repositories: {failRepos} FAIL (stub code behind a feature
        the README names). No code from them is published here, only counts.
      </Row>
      <Row n="05" title="What this does not show">
        <ul className="list-disc space-y-1 pl-5">
          <li>The slop in row 02 is fictional, written by us from the patterns row 01 measured. It is not a redesign of anyone&rsquo;s real site.</li>
          <li>All twelve rebuilds share one layout skeleton; palette and type pairing differ.</li>
          <li>Passing the gate means the measured checks pass. It does not mean the design is good, or that the product wins anything.</li>
        </ul>
      </Row>
    </ol>
  );
}
