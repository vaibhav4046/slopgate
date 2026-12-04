"""Build slopgate-demo-v2.mp4 from clips/ + audio/ (run from this folder).

Per segment: trim the page-load lead-in, hold the last frame until the
narration ends, add the voice 0.3 s in. Then concat, add an end card and
burn captions (one per sentence, timed by character share).
"""
import re
import subprocess
from pathlib import Path

from narration import SEGMENTS

HERE = Path(__file__).parent
TMP = HERE / "build"
END_CARD = 4.0
AUDIO_DELAY = 0.3
MAX_TAIL = {"rebuild": 2.0}


def dur(path: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "csv=p=0", str(path)], capture_output=True, text=True,
                                check=True).stdout.strip())


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def build():
    TMP.mkdir(exist_ok=True)
    parts, events, t0 = [], [], 0.0
    for name, text in SEGMENTS:
        clip, audio = HERE / "clips" / f"{name}.webm", HERE / "audio" / f"{name}.mp3"
        lead = float((HERE / "clips" / f"{name}.lead").read_text())
        content = dur(clip) - lead
        alen = dur(audio)
        length = max(content, alen + AUDIO_DELAY + 0.5)
        if name in MAX_TAIL:  # no long silent footage after the voice ends
            length = min(length, alen + AUDIO_DELAY + MAX_TAIL[name])
        out = TMP / f"{name}.mp4"
        ff("-ss", f"{lead:.2f}", "-i", str(clip), "-i", str(audio),
           "-filter_complex",
           f"[0:v]scale=1920:1080:flags=lanczos,fps=30,tpad=stop_mode=clone:stop_duration={length:.2f},"
           f"trim=duration={length:.2f},fade=in:st=0:d=0.25,fade=out:st={length - 0.25:.2f}:d=0.25[v];"
           f"[1:a]adelay={int(AUDIO_DELAY * 1000)}:all=1,apad,atrim=duration={length:.2f}[a]",
           "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(out))
        parts.append(out)
        sentences = [x.strip() for x in re.split(r"(?<=[.:])\s+", text) if x.strip()]
        total = sum(len(x) for x in sentences)
        t = t0 + AUDIO_DELAY
        for sent in sentences:
            span = alen * len(sent) / total
            events.append((t, t + span, sent))
            t += span
        t0 += length
        print(f"{name}: {length:.1f}s")

    end = TMP / "end.mp4"
    ff("-f", "lavfi", "-i", f"color=c=0x111111:s=1920x1080:r=30:d={END_CARD}",
       "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={END_CARD}",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(end))
    parts.append(end)
    (TMP / "concat.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    ff("-f", "concat", "-safe", "0", "-i", str(TMP / "concat.txt"), "-c", "copy", str(TMP / "joined.mp4"))

    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: Cap,Segoe UI,40,&H00FFFFFF,&H00000000,&H99000000,0,3,12,0,2,160,160,48\n"
            "Style: End,Segoe UI,64,&H00FFFFFF,&H00000000,&H00000000,1,1,0,0,5,80,80,0\n"
            "Style: EndSub,Segoe UI,36,&H00BBBBBB,&H00000000,&H00000000,0,1,0,0,5,80,80,0\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    lines = [f"Dialogue: 0,{ts(a)},{ts(b)},Cap,,0,0,0,,{s}" for a, b, s in events]
    lines.append(f"Dialogue: 0,{ts(t0)},{ts(t0 + END_CARD)},End,,0,0,0,,{{\\pos(960,470)}}SlopGate")
    lines.append(f"Dialogue: 0,{ts(t0)},{ts(t0 + END_CARD)},EndSub,,0,0,0,,"
                 "{\\pos(960,580)}slopgate-ten.vercel.app   ·   github.com/vaibhav4046/slopgate")
    (TMP / "subs.ass").write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "joined.mp4", "-vf", "subtitles=subs.ass",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", "-movflags", "+faststart", "../slopgate-demo-v2.mp4"],
                   cwd=TMP, check=True)
    print("total", round(dur(HERE / "slopgate-demo-v2.mp4"), 1), "s")


if __name__ == "__main__":
    build()
