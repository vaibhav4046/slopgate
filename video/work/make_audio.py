import subprocess, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from narration_texts import TEXTS as segs  # single source of truth

os.makedirs("/home/hatch/workspace/slopgate/video/work/audio", exist_ok=True)
total = 0
for k, text in segs.items():
    out = f"/home/hatch/workspace/slopgate/video/work/audio/{k}.wav"
    # flite via ffmpeg lavfi; escape single quotes
    tf = f"/home/hatch/workspace/slopgate/video/work/audio/{k}.txt"
    open(tf, "w").write(text)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"flite=textfile='{tf}':voice=slt", "-af", "atempo=0.85", "-ar", "44100", "-ac", "1", out]
    subprocess.run(cmd, check=True)
    d = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", out]))
    dur = float(d["format"]["duration"]); total += dur
    print(k, round(dur, 2))
print("TOTAL", round(total, 2))
