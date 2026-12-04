## SlopGate audit: FAIL
4 errors · 1 warnings · 0 advisories

### What the site promises, and what happened

| Status | Kind | Claim | Page |
|---|---|---|---|
| CONTRADICTED | realness | Real writes, real recall, real cross-session restore, proven on HydraDB, not faked. | http://localhost:5183/ |
| CONTRADICTED | delivery | It drafts, you approve, it sends. | http://localhost:5183/ |
| CONTRADICTED | persistence | Reload the tab and your memory restores from HydraDB. | http://localhost:5183/#app |
| UNBACKED | metric | ~96% deterministic code, ~4% AI. | http://localhost:5183/ |
| UNTESTED | realness | 7-stage engine // live | http://localhost:5183/ |
| UNTESTED | delivery | no context · same reply every other bot sends | http://localhost:5183/ |
| UNTESTED | realness | Enter the app to run this live. | http://localhost:5183/ |
| UNTESTED | realness | Live memory + a real knowledge graph | http://localhost:5183/ |
| UNTESTED | persistence | Real writes, real recall, real cross-session restore, proven on HydraDB, not faked. | http://localhost:5183/ |
| UNTESTED | delivery | > SEND & CLOSE LOOP ✓ | http://localhost:5183/ |
| UNTESTED | realness | built for agents you love · live on hydradb | http://localhost:5183/ |

### Findings

**error · fabricated-evidence** (http://localhost:5183/)  
Log-style lines are hard-coded in the shipped code while the site says 'Real writes, real recall, real cross-session restore, proven on HydraDB, not faked.'.  
- QUERY  hydradb ok  restored 5 memories · 278ms · req_8576  (found verbatim in http://localhost:5183/src/components.jsx)
- WRITE  hydradb ok  ingest "interview with Katie" · req_c1d2  (found verbatim in http://localhost:5183/src/components.jsx)
- Fix: Build the log from real operations, or label the block clearly as example output.

**error · false-persistence-claim** (http://localhost:5183/#app)  
The site says 'Reload the tab and your memory restores from HydraDB.', but what was typed was gone after one reload.  
- typed and sent: 'My locker code is d52815'
- visible before reload: yes
- visible after reload: no
- D:\project\slopgate-v2\docs\audit-continuity-original\shots\page1\persistence-before-reload.png
- D:\project\slopgate-v2\docs\audit-continuity-original\shots\page1\persistence-after-reload.png
- Fix: Make it true (save to the store the page names, or local storage), or change the sentence to say what happens without it.

**error · success-without-effect** (http://localhost:5183/#app)  
'Draft a follow-up to Katie > SEND & CLOSE LOOP' reports success but nothing left the browser.  
- clicked: Draft a follow-up to Katie > SEND & CLOSE LOOP
- page then said: 'SENT'
- requests leaving the browser: 0
- Fix: Send a real request, or relabel the control so it does not claim delivery (for example 'Mark as done').

**error · horizontal-overflow** (http://localhost:5183/#app)  
Page scrolls sideways at 375px.  
- 375px: page scrolls sideways by 133px; widest: div.header-right, button.btn-new, button.btn-new
- Fix: Constrain the widest element listed (max-width: 100%, wrap, or scroll inside its own box); keep the design otherwise.

**warn · unbacked-metric** (http://localhost:5183/, http://localhost:5183/#app)  
1 number(s) on the page are not backed anywhere in the repo's tests, benchmarks or docs.  
- ~96% deterministic code, ~4% AI.
- Fix: Link each number to the test or benchmark that measured it, or remove the number.

### Not checked

- Flows behind login or payment (use scripted flows on a test host).
- Server-side code paths no button reaches.
- Whether a claim is true when an API key or backend that is absent here is configured.
- Design and taste: this audit only checks behaviour, claims and evidence.