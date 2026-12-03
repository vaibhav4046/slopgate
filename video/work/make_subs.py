import re, json, subprocess, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from narration_texts import TEXTS as texts  # single source of truth

def fmt(t):
    ms = int(round(t * 1000)); h = ms // 3600000; m = (ms % 3600000) // 60000; s = (ms % 60000) // 1000; mm = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{mm:03d}"
for k, text in texts.items():
    dur = float(json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", f"/home/hatch/workspace/slopgate/video/work/audio/{k}.wav"]))["format"]["duration"])
    # split into sentences, group into chunks of <= 110 chars
    sents = [x.strip() for x in re.split(r'(?<=[.!?])\s+', text) if x.strip()]
    chunks = []; cur = ""
    for sn in sents:
        if len(cur) + len(sn) + 1 <= 110: cur = (cur + " " + sn).strip()
        else:
            if cur: chunks.append(cur)
            cur = sn
    if cur: chunks.append(cur)
    total = sum(len(c) for c in chunks)
    lines = []; t = 0.15
    for i, c in enumerate(chunks):
        d = dur * (len(c) / total)
        lines.append(f"{i+1}\n{fmt(t)} --> {fmt(t+d-0.05)}\n{c}\n")
        t += d
    open(f"/home/hatch/workspace/slopgate/video/work/subs/{k}.srt", "w").write("\n".join(lines))
    print(k, "dur", round(dur, 2), "chunks", len(chunks))
