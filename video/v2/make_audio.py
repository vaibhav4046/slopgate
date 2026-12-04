"""Write one MP3 per segment with edge-tts. Files only; nothing is played."""
import asyncio
import sys
from pathlib import Path

import edge_tts

sys.path.insert(0, str(Path(__file__).parent))
from narration import SEGMENTS  # noqa: E402

OUT = Path(__file__).parent / "audio"
VOICE = "en-US-AndrewMultilingualNeural"


async def main():
    OUT.mkdir(exist_ok=True)
    for name, text in SEGMENTS:
        path = OUT / f"{name}.mp3"
        if path.exists() and path.stat().st_size > 20_000:
            continue
        for attempt in range(5):
            try:
                await edge_tts.Communicate(text, VOICE, rate="-4%").save(str(path))
                break
            except edge_tts.exceptions.EdgeTTSException as exc:
                print(name, "retry", attempt + 1, type(exc).__name__)
                await asyncio.sleep(5 * (attempt + 1))
        else:
            raise SystemExit(f"{name}: voice service kept failing")
        print("wrote", name)

asyncio.run(main())
