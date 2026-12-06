"""Mix voiceover, music bed and SFX onto out/polira-reel.mp4 -> out/polira-reel-sound.mp4.

Event times come from reel.html: scene table S, session log times L (video t = 17.2 + S4LEAD + st / SPEED),
stat rows in S7, and the typing span in S8 (73.2 + 0.3 lead + 2.0 hero + 1.2 scroll).
"""
import json, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
A = HERE / "audio"
VIDEO, OUT = HERE / "out" / "polira-reel.mp4", HERE / "out" / "polira-reel-sound.mp4"

def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout)

DUR = 135.0
LOG = [0, 2.7, 2.9, 3.5, 55.3, 69.7, 71.8, 75.8, 76.0, 109.1, 123.9, 125.9, 146.4, 161.8, 163.7, 180.1, 180.3]
PASSES = {71.8, 125.9, 163.7}
S4 = 41.4 + 1.0  # scene start + S4LEAD; video t = S4 + st / SPEED
SPEED = 9
EVENTS = (
    [("whoosh", s - 0.35, 0.45) for s in (4.2, 10.4, 18.4, 41.4, 66.4, 81.4, 103.4, 116.4)]
    + [("tick", 4.2 + 2.2 + i * 0.12, 0.2) for i in range(8)]               # failing badges
    + [("tick", S4 + st / SPEED, 0.55 if st in PASSES else 0.3) for st in LOG]
    + [("chime", S4 + 185.3 / SPEED, 0.45)]                                  # session done
    + [("tick", 66.4 + 0.6 + 3 * 0.32, 0.6), ("chime", 66.4 + 6.0, 0.35)]    # stuck line, Polira side
    + [("tick", 18.4 + 1.2 + 1.1 * k, 0.3) for k in range(5)]               # the five tools appear
    + [("tick", 81.4 + t0, 0.4) for t0 in (1.8, 3.4, 6.6, 13.6)]            # the live guard calls
    + [("tick", 103.4 + 0.6 + k * 1.8, 0.35) for k in range(3)] + [("chime", 103.4 + 4.2 + 1.3, 0.4)]
    + [("whoosh", 116.4 + k * 2.6, 0.22) for k in range(1, 5)]               # live-site stills
    + [("riser", 127.2, 0.35), ("hit", 129.4, 0.6)]
)
TYPE_LEN = 1.9

def main():
    slots = json.loads((A / "vo.json").read_text())
    ins, parts, vo_labels, fx_labels = ["-i", str(VIDEO), "-i", str(A / "music.wav")], [], [], []
    n = 2
    for i, s in enumerate(slots):
        p = A / s["file"]
        room = s["end"] - s["start"]
        tempo = max(1.0, dur(p) / room)
        assert tempo <= 1.08, f"vo-{i} needs {tempo:.2f}x, rewrite the line"
        ins += ["-i", str(p)]
        d = int(s["start"] * 1000)
        parts.append(f"[{n}:a]atempo={tempo:.4f},aresample=44100,aformat=channel_layouts=stereo,"
                     f"highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=120,volume=1.6,adelay={d}|{d}[vo{i}]")
        vo_labels.append(f"[vo{i}]")
        n += 1
    for k, (name, at, vol) in enumerate(EVENTS):
        ins += ["-i", str(A / f"sfx-{name}.mp3")]
        d = int(max(0, at) * 1000)
        trim = f"atrim=0:{TYPE_LEN},afade=t=out:st={TYPE_LEN - 0.3}:d=0.3," if name == "type" else ""
        parts.append(f"[{n}:a]{trim}aresample=44100,aformat=channel_layouts=stereo,volume={vol},adelay={d}|{d}[fx{k}]")
        fx_labels.append(f"[fx{k}]")
        n += 1
    parts.append(f"{''.join(vo_labels)}amix=inputs={len(vo_labels)}:normalize=0,apad=whole_dur={DUR}[vobus]")
    parts.append("[vobus]asplit=2[vo_out][vo_sc]")
    parts.append("[1:a]volume=0.55[mus]")
    parts.append("[mus][vo_sc]sidechaincompress=threshold=0.03:ratio=6:attack=40:release=450[musduck]")
    parts.append(f"{''.join(fx_labels)}amix=inputs={len(fx_labels)}:normalize=0,apad=whole_dur={DUR}[fxbus]")
    parts.append(f"[vo_out][musduck][fxbus]amix=inputs=3:normalize=0,atrim=0:{DUR},"
                 f"loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=out:st={DUR - 1}:d=1.0,apad=whole_dur={DUR}[aout]")
    cmd = ["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(parts),
           "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-shortest", str(OUT)]
    subprocess.run(cmd, check=True)
    print("wrote", OUT, round(dur(OUT), 2), "s")

main()
