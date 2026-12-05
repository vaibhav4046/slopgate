"""Live board for scripts/slop60.py: shows each site the moment its result is written.

Reads docs/SLOP60-LIVE.jsonl (appended by slop60.py as each site finishes) and polls it once a
second. Nothing is simulated or sped up: rows appear when the pipeline finishes them, and the
clock is wall time since the first poll. Usage: python scripts/live_board.py [port=8765]
"""
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "docs" / "SLOP60-LIVE.jsonl"

PAGE = """<!doctype html><meta charset=utf-8><title>SlopGate live run</title>
<style>
:root{--ink:#14171c;--mute:#6b7380;--line:#e3e6ea;--bg:#f7f6f2;--ok:#1a7f4b;--bad:#b3261e;--warn:#9a6700}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.4 "IBM Plex Sans",system-ui,sans-serif}
header{display:flex;align-items:baseline;gap:24px;padding:22px 32px 14px;border-bottom:2px solid var(--ink)}
h1{font:600 22px/1 "IBM Plex Mono",ui-monospace,monospace;margin:0;letter-spacing:-.01em}
.sub{color:var(--mute);font-size:13px}.clock{margin-left:auto;font:600 28px "IBM Plex Mono",monospace}
.stats{display:flex;gap:36px;padding:14px 32px;border-bottom:1px solid var(--line)}
.stat b{display:block;font:600 30px/1.1 "IBM Plex Mono",monospace}.stat span{color:var(--mute);font-size:12px;text-transform:uppercase;letter-spacing:.06em}
.bar{height:6px;background:var(--line)}.bar i{display:block;height:100%;background:var(--ink);width:0;transition:width .4s}
table{border-collapse:collapse;width:100%}th{position:sticky;top:0;background:var(--bg);text-align:left;font-size:11px;color:var(--mute);
text-transform:uppercase;letter-spacing:.06em;padding:8px 12px;border-bottom:1px solid var(--line)}
td{padding:7px 12px;border-bottom:1px solid var(--line);font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:340px}
tr.new td{background:#fff7d6}.m{font-family:"IBM Plex Mono",monospace}.ok{color:var(--ok);font-weight:600}.bad{color:var(--bad);font-weight:600}.warn{color:var(--warn);font-weight:600}
main{height:calc(100vh - 150px);overflow:hidden}
</style>
<header><h1>SlopGate &middot; live run</h1><span class=sub>gate &rarr; rebuild &rarr; gate again &middot; real time, nothing sped up</span><div class=clock id=clock>00:00</div></header>
<div class=stats>
<div class=stat><b id=done>0 / 60</b><span>sites finished</span></div>
<div class=stat><b id=pb>0</b><span>passed before</span></div>
<div class=stat><b id=pa>0</b><span>passed after rebuild</span></div>
<div class=stat><b id=eb>0 &rarr; 0</b><span>gate errors before &rarr; after</span></div>
<div class=stat><b id=err>0</b><span>run errors</span></div></div>
<div class=bar><i id=prog></i></div>
<main><table><thead><tr><th>#<th>site<th>before<th>errors<th>warns<th>after<th>errors<th>warns<th>slop score<th>secs</thead><tbody id=rows></tbody></table></main>
<script>
const t0=Date.now(),seen=new Set(),$=i=>document.getElementById(i);
const v=x=>x==='PASS'?'ok':x==='FAIL'?'bad':'warn';
setInterval(()=>{const s=((Date.now()-t0)/1000|0);$('clock').textContent=String(s/60|0).padStart(2,'0')+':'+String(s%60).padStart(2,'0')},250);
async function poll(){
 const txt=await (await fetch('/live.jsonl?'+Date.now())).text();
 const rs=txt.split('\\n').filter(Boolean).map(JSON.parse);
 let pb=0,pa=0,eb=0,ea=0,er=0;
 for(const r of rs){ if(r.error){er++;continue} pb+=r.before.verdict==='PASS';pa+=r.after.verdict==='PASS';eb+=r.before.errors;ea+=r.after.errors}
 $('done').textContent=rs.length+' / '+(rs[0]?rs[0].of:60);$('pb').textContent=pb;$('pa').textContent=pa;
 $('eb').textContent=eb+' \\u2192 '+ea;$('err').textContent=er;$('prog').style.width=(rs.length/(rs[0]?rs[0].of:60)*100)+'%';
 for(const r of rs){ if(seen.has(r.i))continue; seen.add(r.i);
  const tr=document.createElement('tr');tr.className='new';setTimeout(()=>tr.className='',2500);
  const name=(r.name||'').replace(/[^\\x20-\\x7E]/g,'').slice(0,34);
  tr.innerHTML=r.error?`<td class=m>${r.i}<td>${name}<td colspan=8 class=warn>${r.error}`:
  `<td class=m>${r.i}<td>${name}<td class="m ${v(r.before.verdict)}">${r.before.verdict}<td class=m>${r.before.errors}<td class=m>${r.before.warns}`+
  `<td class="m ${v(r.after.verdict)}">${r.after.verdict}<td class=m>${r.after.errors}<td class=m>${r.after.warns}`+
  `<td class=m>${r.slop_score.before} \\u2192 ${r.slop_score.after}<td class=m>${r.secs}`;
  $('rows').prepend(tr);}
}
setInterval(poll,1000);poll();
</script>"""


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/live.jsonl"):
            body, ctype = (LIVE.read_bytes() if LIVE.exists() else b""), "text/plain"
        else:
            body, ctype = PAGE.encode(), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    HTTPServer(("127.0.0.1", port), H).serve_forever()
