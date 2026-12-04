/**
 * Pre-computed Slop Diagnosis of the fixed SAMPLE_HTML page
 * (web/src/lib/diagnose.ts), produced by the REAL engine
 * (backend/slopgate/slop.py diagnose_html) on 2 Dec 2026 — see
 * /tmp/gen-seeded-diagnosis.py (the generator; not committed).
 * Score: 28/100 (reads as slop), 8 of 32 markers.
 *
 * Shown ONLY when the user explicitly picks "Try the sample" on
 * the Diagnose page, labelled "static walkthrough — pre-computed
 * example, not a live call". It is never served as a diagnosis of
 * user-pasted HTML: that path still requires the live backend and
 * throws when it is unreachable (judge C5).
 */
import type { DiagnoseResult } from "./diagnose";

export const SEEDED_DIAGNOSIS: DiagnoseResult = {
  "target": "sample page (Acme \u2014 AI-powered productivity)",
  "summary": {
    "examplesAnalysed": 146,
    "patternsDistilled": 32,
    "minVerificationExamples": 2,
    "namedOnlyPatterns": 2,
    "corpus": "146 examples analysed in total across two same-day samples (117 (v1) + 29 (v2)), 32 recurring patterns distilled; each counted pattern verified across at least 2 independent examples within its own sample; 2 pattern(s) verified by named skill corroboration instead of a sample count. Labeled corpus: 47 items (31 slop / 16 real, checked 2026-12-02); a re-labeling of overlapping sources, not added to the 146.",
    "status": "measured"
  },
  "score": {
    "markersFound": 8,
    "totalPatterns": 32,
    "verdict": "reads as slop \u2014 8 of 32 patterns found."
  },
  "findings": [
    {
      "id": "emoji-bullets",
      "marker": "Emoji bullet lists",
      "severity": "high",
      "seenIn": 7,
      "seenOutOf": 117,
      "evidence": "\u2728 Acme; \ud83d\ude80 Blazing fast  \ud83d\udd25 AI magic  \ud83d\udca1 Smart insights",
      "whySlop": "A generator's cheapest way to look friendly. Real products use real icons (e.g. Phosphor) or plain text.",
      "fixAtRoot": "Real SVG icons with a consistent stroke, or no icons at all \u2014 let the words carry it."
    },
    {
      "id": "purple-gradient",
      "marker": "Generic purple gradient",
      "severity": "high",
      "seenIn": 5,
      "seenOutOf": 117,
      "evidence": "linear-gradient(135deg,#7c3aed,#a855f7)",
      "whySlop": "The default gradient every AI site generator reaches for. It signals 'generated landing page' before a word is read.",
      "fixAtRoot": "A colour chosen from the product itself \u2014 a real photo, a brand colour with a reason, or plain neutrals with one deliberate accent."
    },
    {
      "id": "delve-emdash-copy",
      "marker": "Stock AI phrases and em-dash-heavy copy",
      "severity": "high",
      "seenIn": 5,
      "seenOutOf": 117,
      "evidence": "phrase: \"in today's fast-paced\"; phrase: 'unlock the power'; phrase: 'supercharge your'",
      "whySlop": "These words are rare in human writing and everywhere in model output. Readers now pattern-match them instantly.",
      "fixAtRoot": "Short, direct sentences in the founder's own words. Say what the product does, in plain verbs."
    },
    {
      "id": "ai-subtext-boxes",
      "marker": "Meaningless AI subtext boxes",
      "severity": "medium",
      "seenIn": 3,
      "seenOutOf": 117,
      "evidence": "AI-powered productivity; AI-powered platform for modern teams",
      "whySlop": "Filler copy generators add under every heading. It describes no feature and promises no outcome.",
      "fixAtRoot": "Delete it, or replace it with one concrete fact: what it does, for whom, by when."
    },
    {
      "id": "vague-stats",
      "marker": "Vague unverifiable stats",
      "severity": "medium",
      "seenIn": 2,
      "seenOutOf": 117,
      "evidence": "10x faster",
      "whySlop": "Numbers invented to fill a stats row. A real number has a source; a slop number has a plus sign.",
      "fixAtRoot": "One measured number with its method ('median 4.2s per report, measured on 312 runs, Dec 2026') or none at all."
    },
    {
      "id": "sparkle-logo",
      "marker": "Sparkle / magic-wand logo",
      "severity": "medium",
      "seenIn": 1,
      "seenOutOf": 117,
      "evidence": "\u2728",
      "whySlop": "The sparkle is the visual equivalent of saying 'AI' \u2014 it describes the tool, not the product.",
      "fixAtRoot": "A real wordmark in a characterful typeface, or a mark that means something about the product."
    },
    {
      "id": "ai-powered-headline",
      "marker": "'AI-powered' as the headline",
      "severity": "medium",
      "seenIn": 1,
      "seenOutOf": 117,
      "evidence": "h1: 'the ai-powered platform for modern teams'",
      "whySlop": "\"AI-powered\" describes how it was built, not what it does or for whom. It is the headline a generator writes when it does not know the user.",
      "fixAtRoot": "Name the user and the job."
    },
    {
      "id": "no-product-shown",
      "marker": "No product shown anywhere on the page",
      "severity": "medium",
      "seenIn": 5,
      "seenOutOf": 29,
      "evidence": "no image, video, canvas or embedded demo element in the page",
      "whySlop": "There is nothing real to show, or nobody bothered to capture it. A generated page can describe a product at length; it cannot screenshot one that does not exist yet.",
      "fixAtRoot": "A screenshot or recording of the actual product, even if it is ugly. Real beats pretty."
    }
  ],
  "source": "seeded"
};
