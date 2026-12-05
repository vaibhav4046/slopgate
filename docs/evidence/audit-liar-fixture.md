# Audit of the synthetic fixture `liar.html`: real tool output

This is the unedited output of SlopGate's own claim-vs-reality audit on a page that was written to lie
(`backend/tests/fixtures/audit/liar.html`, a synthetic fixture committed in this repo; it is not anyone's real site).

- Date: 2026-12-05 (UTC), 04:28
- Commands (from `backend/`; the fixture folder was served with a local static server on port 18431):

```
cd backend/tests/fixtures/audit && python -m http.server 18431 --bind 127.0.0.1
cd backend && uv run --with-requirements requirements.txt --with playwright python -m slopgate.audit http://127.0.0.1:18431/liar.html --out out
```

- Console result: `FAIL  errors=5 warnings=1 advisories=0`
- Below: the `out/audit.md` the tool wrote, verbatim. The screenshot paths it lists were written to a temporary folder and are not committed.
- The fixture's promises are quoted in the findings. Each one is contradicted by what the page does: it stores nothing on reload,
  sends no request on "Send summary", has a `Help` button wired to nothing, and its "real" log lines are hard-coded strings.

---

## SlopGate audit: FAIL
5 errors · 1 warnings · 0 advisories

### What the site promises, and what happened

| Status | Kind | Claim | Page |
|---|---|---|---|
| CONTRADICTED | persistence | Reload the tab and your notes are restored. | http://127.0.0.1:18431/liar.html |
| CONTRADICTED | realness | Every log below is real, not faked. | http://127.0.0.1:18431/liar.html |
| CONTRADICTED | delivery | It sends you a summary by email. | http://127.0.0.1:18431/liar.html |
| UNBACKED | metric | Trusted by 10,000+ teams and ~96% deterministic. | http://127.0.0.1:18431/liar.html |

### Findings

**error · false-persistence-claim** (http://127.0.0.1:18431/liar.html)  
The site says 'Reload the tab and your notes are restored.', but what was typed was gone after one reload.  
- typed and sent: 'My locker code is 0d2355'
- visible before reload: yes
- visible after reload: no
- out\shots\page0\persistence-before-reload.png
- out\shots\page0\persistence-after-reload.png
- Fix: Make it true (save to the store the page names, or local storage), or change the sentence to say what happens without it.

**error · success-without-effect** (http://127.0.0.1:18431/liar.html)  
'Send summary' reports success but nothing left the browser.  
- clicked: Send summary
- page then said: 'Summary sent to your inbox.'
- requests leaving the browser: 0
- Fix: Send a real request, or relabel the control so it does not claim delivery (for example 'Mark as done').

**error · dead-click** (http://127.0.0.1:18431/liar.html)  
Clicking 'Help' did nothing: no page change, no request, no copy.  
- Help
- Fix: Wire the control to an action, or remove it.

**error · fabricated-evidence** (http://127.0.0.1:18431/liar.html)  
Log-style lines are hard-coded in the shipped code while the site says 'Every log below is real, not faked.'.  
- req_7f3a21 · saved note · 42ms  (found verbatim in http://127.0.0.1:18431/liar.html)
- req_9b1c08 · recall ok · 118ms  (found verbatim in http://127.0.0.1:18431/liar.html)
- Fix: Build the log from real operations, or label the block clearly as example output.

**error · horizontal-overflow** (http://127.0.0.1:18431/liar.html)  
Page scrolls sideways at 375, 768px.  
- 375px: page scrolls sideways by 533px; widest: div
- 768px: page scrolls sideways by 140px; widest: div
- Fix: Constrain the widest element listed (max-width: 100%, wrap, or scroll inside its own box); keep the design otherwise.

**warn · unbacked-metric** (http://127.0.0.1:18431/liar.html)  
1 number(s) on the page are not backed (no --repo given, so nothing to check them against).  
- Trusted by 10,000+ teams and ~96% deterministic.
- Fix: Link each number to the test or benchmark that measured it, or remove the number.

### Not checked

- Flows behind login or payment (use scripted flows on a test host).
- Server-side code paths no button reaches.
- Whether a claim is true when an API key or backend that is absent here is configured.
- Design and taste: this audit only checks behaviour, claims and evidence.
