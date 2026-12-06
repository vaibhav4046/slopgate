"""Original 90 s music bed, synthesised from scratch (no samples, no licence): pads, arpeggio, sub pulse, end lift.

Writes audio/music.wav (44.1 kHz stereo). Sections follow the reel's scenes (reel.html S table).
"""
from pathlib import Path
import numpy as np
from scipy.signal import lfilter, butter
import wave

SR, DUR, BPM = 44100, 135.0, 92
OUT = Path(__file__).resolve().parent.parent / "audio" / "music.wav"
t = np.arange(int(SR * DUR)) / SR
beat = 60 / BPM
bar = 4 * beat

def hz(m):  # MIDI note to Hz
    return 440 * 2 ** ((m - 69) / 12)

# D major colours: Dmaj9, Bm9, Gmaj9, A6sus2 (two bars each)
CHORDS = [[50, 57, 61, 64, 66], [47, 54, 57, 61, 62], [43, 50, 54, 57, 62], [45, 52, 54, 59, 64]]

def env_adsr(n, a, r):
    e = np.ones(n)
    ai, ri = min(n, int(a * SR)), min(n, int(r * SR))
    e[:ai] = np.linspace(0, 1, ai)
    e[-ri:] *= np.linspace(1, 0, ri)
    return e

def lowpass(x, fc):
    b, a = butter(2, fc / (SR / 2))
    return lfilter(b, a, x)

def section_gain(sec):
    """Quiet under the hook, fuller in the middle, a lift for the numbers and the end."""
    pts = [(0, .55), (4.2, .7), (10.4, .8), (18.4, .75), (41.4, .75), (66.4, .85), (81.4, .8), (103.4, 1.0), (116.4, .9), (129.4, 1.0), (135, 0)]
    xs, ys = zip(*pts)
    return np.interp(sec, xs, ys)

def pads():
    out = np.zeros((len(t), 2))
    span = 2 * bar
    k = 0
    while k * span < DUR:
        s0 = k * span
        n = int(min(span + 1.5, DUR - s0) * SR)
        tt = np.arange(n) / SR
        chord = CHORDS[k % len(CHORDS)]
        sig = np.zeros((n, 2))
        for m in chord:
            for det, pan in ((-0.07, .3), (0.07, .7)):
                f = hz(m + 12) * 2 ** (det / 12)
                w = 2 * (tt * f % 1) - 1  # saw
                sig[:, 0] += w * (1 - pan)
                sig[:, 1] += w * pan
        sig = np.stack([lowpass(sig[:, c], 1400) for c in (0, 1)], 1)
        sig *= env_adsr(n, 1.2, 1.5)[:, None] * 0.035
        i0 = int(s0 * SR)
        out[i0:i0 + n] += sig[: len(out) - i0]
        k += 1
    return out

def arp():
    out = np.zeros((len(t), 2))
    step = beat / 2
    start = 10.4  # enters with the Polira intro
    k = 0
    while start + k * step < DUR - 1:
        s0 = start + k * step
        chord = CHORDS[int(s0 // (2 * bar)) % len(CHORDS)]
        m = chord[[0, 2, 4, 3, 1, 3, 4, 2][k % 8]] + 24
        n = int(0.9 * SR)
        tt = np.arange(n) / SR
        tone = np.sin(2 * np.pi * hz(m) * tt) + 0.3 * np.sin(4 * np.pi * hz(m) * tt)
        tone *= np.exp(-tt * 6) * 0.05
        pan = 0.5 + 0.25 * np.sin(k * 0.7)
        i0 = int(s0 * SR)
        seg = out[i0:i0 + n]
        seg[:, 0] += tone[: len(seg)] * (1 - pan)
        seg[:, 1] += tone[: len(seg)] * pan
        k += 1
    return out

def sub():
    out = np.zeros(len(t))
    start = 18.4  # pulse arrives with the live session
    k = 0
    while start + k * beat < DUR - 2.6:
        s0 = start + k * beat
        root = CHORDS[int(s0 // (2 * bar)) % len(CHORDS)][0] - 12
        n = int(0.5 * SR)
        tt = np.arange(n) / SR
        i0 = int(s0 * SR)
        seg = np.sin(2 * np.pi * hz(root) * tt) * np.exp(-tt * 7) * 0.12
        out[i0:i0 + n] += seg[: len(out) - i0]
        k += 1
    return np.stack([out, out], 1)

def main():
    mix = pads() + arp() + sub()
    mix *= section_gain(t)[:, None]
    # last bar: let the final chord ring out under the logo
    mix /= np.abs(mix).max() / 0.7
    pcm = (mix * 32767).astype(np.int16)
    with wave.open(str(OUT), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    assert abs(len(pcm) / SR - DUR) < 0.01
    print("wrote", OUT, round(len(pcm) / SR, 2), "s")

main()
