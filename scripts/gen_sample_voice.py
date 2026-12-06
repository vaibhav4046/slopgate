"""Pre-record the top of each Hear-your-page sample transcript with an ElevenLabs voice.

The site plays these files on Listen for the built-in samples, so no API key ships with the site and nobody can
spend credits through it. Pasted URLs keep the browser's own voice. Reads ELEVENLABS_API_KEY from the environment.

Writes web/public/samples/voice/<sample>-<mode>.mp3 and voice.json (how many characters each file covers).
Run from the repo root: python scripts/gen_sample_voice.py
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from slopgate.design.hear import hear  # noqa: E402

SAMPLES = ("spokechain", "emberoak")
MODES = ("alone", "polira")
VOICE = "Xb7hH8MSUJpSbSDYk0k2"  # Alice, a premade clear, neutral voice
MODEL = "eleven_flash_v2_5"
MAX_CHARS = 1100  # free-plan budget: the top of the page, where the samples' problems are
OUT = ROOT / "web" / "public" / "samples" / "voice"


def opening(text: str) -> str:
    """Cut at the last full sentence before MAX_CHARS."""
    if len(text) <= MAX_CHARS:
        return text
    cut = text.rfind(". ", 0, MAX_CHARS)
    return text[: cut + 1] if cut > 0 else text[:MAX_CHARS]


def speak(text: str, path: Path, key: str) -> None:
    body = {"text": text, "model_id": MODEL,
            "voice_settings": {"stability": 0.6, "similarity_boost": 0.75, "style": 0.0, "speed": 1.1}}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_64",
        data=json.dumps(body).encode(), method="POST",
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"{path.name}: HTTP {e.code} {e.read()[:300]!r}")


def main() -> None:
    key = os.environ["ELEVENLABS_API_KEY"]
    OUT.mkdir(parents=True, exist_ok=True)
    index = {}
    for s in SAMPLES:
        for m in MODES:
            html = (ROOT / "web" / "public" / "samples" / f"{s}-{m}.html").read_text(encoding="utf-8")
            full = hear(html)["spoken_text"]
            text = opening(full)
            path = OUT / f"{s}-{m}.mp3"
            if not path.exists():
                speak(text, path, key)
            index[f"{s}-{m}"] = {"chars": len(text), "of": len(full)}
            print(path.name, len(text), "of", len(full))
    (OUT / "voice.json").write_text(json.dumps({"voice": "ElevenLabs Alice", "model": MODEL, "files": index}, indent=1) + "\n")


if __name__ == "__main__":
    main()
