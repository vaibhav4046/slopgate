export type Verdict =
  | "CONFIRMED"
  | "UNCONFIRMED"
  | "HALLUCINATED"
  | "DUPLICATE"
  | "CANNOT_REPRODUCE";

export type ReportClass = "real" | "hallucinated" | "duplicate" | "unreproducible";

export interface ClaimCheck {
  label: string;
  detail: string;
  passed: boolean;
}

export interface Evidence {
  repo: string;
  commit: string;
  checks: ClaimCheck[];
  stdout?: string;
  exitCode?: number | null;
  duplicateOf?: string | null;
  similarity?: number | null;
  /** true when the matched original is a seeded demo fixture, not a real earlier report (judge C11) */
  duplicateSeeded?: boolean | null;
}

export interface Receipt {
  reportHash: string;
  verdict: Verdict;
  signature: string;
  chainHash: string;
  signedAt: string;
}

export interface FixDiff {
  file: string;
  diff: string;
  testCommand: string;
  testResult: string;
}

export interface Report {
  id: string;
  title: string;
  verdict: Verdict;
  reportClass: ReportClass;
  repo: string;
  commit: string;
  severity: string;
  submittedAt: string;
  reportText: string;
  claims: string[];
  evidence: Evidence;
  receipt: Receipt;
  fix?: FixDiff | null;
  explanation: string;
  durationMs: number;
}

export interface EvalClassResult {
  class: ReportClass;
  label: string;
  total: number;
  correct: number;
  /** ids of cases in this class that were missed, with the failure mode */
  misses: { id: string; failureMode: string }[];
}

export interface EvalReport {
  /** "pending" until the backend publishes its measured run */
  status: "pending" | "measured";
  suite: string;
  labelsFrozenAt: string | null;
  total: number;
  correct: number;
  perClass: EvalClassResult[];
  failureTaxonomy: { code: string; name: string; caughtBy: string; verdict: string }[];
  notes: string[];
}
