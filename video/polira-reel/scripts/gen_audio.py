"""Generate the reel's voiceover and sound effects with ElevenLabs. Reads ELEVENLABS_API_KEY from the environment.

Writes audio/vo-<n>.mp3 and audio/sfx-<name>.mp3. Skips files that already exist, so reruns cost nothing.
Every VO number is checked against docs/AB-RESULTS.md (round 6) and benchmarks/live-session-physio/README.md.
"""
import json, os, sys, urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "audio"
OUT.mkdir(exist_ok=True)
KEY = os.environ["ELEVENLABS_API_KEY"]
VOICE = "JBFqnCBsd6RMkjVDRZzb"  # George, a premade narrator voice
SAY_POLIRA = "Poleera"  # spelled for speech: as written, the voice says "Palera"

# (file id, start second, latest end second, line). Existing files are kept: a new id costs only its own characters.
VO = [
    (0, 0.4, 10.0, "Ask an AI for a web page, and not everyone can use it. Claude Haiku built twenty-four. "
                "Twenty had serious accessibility failures."),
    (1, 10.6, 18.8, "Polira is the accessibility harness for AI coding agents. Your agent builds the page. "
                 "Polira makes sure everyone can use it."),
    (7, 18.8, 41.0, "Under the hood. The agent calls one stateless M.C.P. endpoint. design_brief draws a design from twenty-eight million valid genomes. "
                 "check_site parses the page with no browser and returns exact edits. hear_page reads it back like a screen reader. "
                 "A shared database keeps pass counts and ratings."),
    (2, 41.9, 66.1, "A real session, sped up. Claude Haiku builds a page for a physiotherapy clinic, and it must meet W.C.A.G. two point two, double-A. "
                 "Polira gives it a direction and a checked palette, then checks the page and hands back exact fixes. "
                 "Seven findings. Then two. Then one. It reads the page the way a screen reader would: no issues. "
                 "About three minutes, eight cents."),
    (9, 66.8, 81.0, "This is what a screen reader says on a page Haiku built alone. The logo shows Spoke and Chain, "
                 "but its name is Spoke and Chain home. Axe flags that mismatch as a voice-control risk. "
                 "With Polira, the name matches what you see."),
    (8, 81.8, 102.8, "And when something goes wrong. Ask it to fetch a private address: refused. "
                 "A page that tries to give the agent orders is read out as data, between markers, and cannot pass as a finding. "
                 "A page that is too big is refused. Each of these has a test."),
    (4, 103.9, 116.0, "Across twenty-four requests, Haiku alone passed four. Asked for accessibility, sixteen. With Polira, twenty-three. "
                 "Asking does most of the work, and Polira costs more. We say so."),
    (5, 116.8, 129.0, "Try it on the live site. Hear a page, compare the two builds, see it through colour blindness, "
                 "or paste your own address. Then connect one URL to your agent."),
    (6, 129.8, 134.6, "Polira. Pages everyone can use."),
]

SFX = {
    "whoosh": ("soft cinematic air whoosh transition, clean, short, no music", 1.2),
    "tick": ("single soft UI tick, subtle digital click, very short", 0.5),
    "type": ("quiet mechanical keyboard typing, steady, close", 3.0),
    "chime": ("warm gentle success chime, bright bell tone, soft tail", 2.0),
    "riser": ("subtle airy riser building tension, soft, cinematic, no drums", 2.5),
    "hit": ("deep soft cinematic boom with short reverb tail, logo reveal", 2.5),
}


def post(url, body, path):
    if path.exists():
        return
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"xi-api-key": KEY, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"{path.name}: HTTP {e.code} {e.read()[:300]!r}")
    print("wrote", path.name, path.stat().st_size)


def main():
    for i, _, _, text in VO:
        post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_128",
             {"text": text.replace("Polira", SAY_POLIRA), "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.15, "speed": 1.0}},
             OUT / f"vo-{i}.mp3")
    for name, (prompt, secs) in SFX.items():
        post("https://api.elevenlabs.io/v1/sound-generation",
             {"text": prompt, "duration_seconds": secs, "prompt_influence": 0.5}, OUT / f"sfx-{name}.mp3")
    (OUT / "vo.json").write_text(json.dumps([{"file": f"vo-{i}.mp3", "start": s, "end": e} for i, s, e, _ in VO]))


if __name__ == "__main__":
    main()
