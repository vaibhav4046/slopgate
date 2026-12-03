# Narration texts for the SlopGate demo video — SINGLE SOURCE OF TRUTH.
# make_audio.py and make_subs.py both import TEXTS from here, and
# video/narration.md mirrors these words exactly. Change a number here
# and it changes everywhere; never edit the audio/subs scripts' copies.
#
# Numbers (verified, docs/EVIDENCE.md): curl bounty ended Jan 2026,
# confirmed rate below 5% in 2025, Bugcrowd triage +388% median,
# Anthropic 29,439 candidates Nov 2025–Oct 2026 with 516 patched;
# Stenberg Oct 2026: slop reports "practically gone" since spring 2026.
# Eval 12/12 seeded + 1/1 injection. Fixer: 7 tests pass. Duplicate
# similarity 0.85 (py, measured 0.8496). Sample-page diagnosis 28/100,
# 8 of 32 markers. Total video must stay under 3 minutes (180s).

TEXTS = {
    "s1": (
        "In January 2026, curl ended its bug bounty: fewer than one report "
        "in twenty was real in 2025. Bugcrowd triage volume rose a median "
        "388 percent. Anthropic found 29,439 candidates in a year; 516 "
        "patched. But that flood is dated: by October 2026, Stenberg said "
        "the slop reports were practically gone. Every AI-assisted report "
        "still has to be checked. A checker must judge "
        "the evidence, never whether AI was involved."
    ),
    "s2": (
        "Here is one. It claims a function called verify_token_v2 leaks "
        "session tokens. Paste it in, run the gate. The Evidence Agent "
        "checks the repo at the pinned commit, ripgrep and A S T, no "
        "language model. File exists. Commit exists. But the symbol, "
        "verify_token_v2, does not exist anywhere in the repo. That is "
        "deterministic disproof, not an opinion. Verdict: hallucinated, "
        "with a signed receipt. A human never had to read it."
    ),
    "s3": (
        "Now a real one. Divide crashes on a zero divisor, in the seeded "
        "repo py-buggy. The Reproducer runs the proof of concept live, "
        "in a sandbox, no network, twenty second timeout. It crashes, "
        "exactly as described: Zero Division Error. The evidence "
        "checklist is all green. Verdict: confirmed. And the Fixer "
        "drafts a minimal patch, a guard that rejects a zero divisor, "
        "plus a regression test. Seven tests pass."
    ),
    "s4": (
        "Third report. Same crash, different words. The Dedup Agent flags "
        "it instantly, similarity zero point eight five to the original. "
        "Verdict: duplicate, linked to S G 0041, the report already being "
        "fixed. The maintainer sees one bug, one fix, not two tickets. No "
        "second investigation, no second fix."
    ),
    "s5": (
        "The queue, sorted by verdict. Confirmed first, those need a fix. "
        "Every verdict carries an Ed25519-signed receipt you can verify "
        "offline. No language model sets the verdict, the evidence does. "
        "And the honest numbers: twelve of twelve seeded reports correct, "
        "plus the injection case, one of one. SlopGate: AI writes the bug "
        "reports now. Somebody has to check them."
    ),
    "s6": (
        "SlopGate also diagnoses slop itself. This sample page scores 28 "
        "out of 100, reads as slop, with 8 of 32 markers found: a purple "
        "gradient, emoji bullets, delve and em-dash copy. Each marker "
        "shows its evidence, why it reads as slop, and the fix at the "
        "root. Diagnose first. Then fix."
    ),
}
