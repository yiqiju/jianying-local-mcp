"""Synthesize an original chill, happy lo-fi track (no samples, no licensing).

Usage: python3 make_music.py <seconds> <out.wav>   (needs numpy)
84 BPM, C major, Cmaj7 - Am7 - Fmaj7 - G6/9; e-piano, pad, bass, soft drums, bells.
"""
import sys
import wave

import numpy as np

SR = 44100
BPM = 84
BEAT = 60 / BPM
BAR = 4 * BEAT
rng = np.random.default_rng(7)


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


CHORDS = [  # MIDI notes (voicing), bass root
    ([60, 64, 67, 71], 36),  # Cmaj7
    ([57, 60, 64, 67], 33),  # Am7
    ([53, 57, 60, 64], 29),  # Fmaj7
    ([55, 59, 62, 64], 31),  # G6
]
MELODY = [  # (beat offset within 4-bar cycle, midi, beats) — C major pentatonic
    (0, 76, 1.5), (1.5, 79, 0.5), (2, 76, 1), (3, 74, 1),
    (4, 72, 1.5), (5.5, 74, 0.5), (6, 76, 2),
    (8, 77, 1), (9, 76, 1), (10, 72, 1.5), (11.5, 69, 0.5),
    (12, 74, 1.5), (13.5, 76, 0.5), (14, 79, 2),
]


def env(n, attack, decay):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay)


def epiano(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    mod = np.sin(2 * np.pi * f * 2 * t) * 0.6 * np.exp(-t / 0.25)  # bell-ish attack
    tone = np.sin(2 * np.pi * f * t + mod) + 0.25 * np.sin(2 * np.pi * f * 2 * t)
    trem = 1 + 0.08 * np.sin(2 * np.pi * 4.5 * t)
    return tone * trem * env(n, 0.006, 0.9)


def pad(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * d * t) for d in (0.997, 1.0, 1.003)) / 3
    s += 0.2 * np.sin(2 * np.pi * f * 2 * t)
    a = np.clip(t / 0.8, 0, 1) * np.clip((dur - t) / 0.8, 0, 1)
    return s * a


def bass(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2 * t)
    return s * env(n, 0.01, 0.6)


def kick():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 50 + 70 * np.exp(-t / 0.04)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)


def lowpass(x, alpha):
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc += alpha * (v - acc)
        y[i] = acc
    return y


def snare():
    n = int(0.25 * SR)
    noise = rng.standard_normal(n)
    body = noise - lowpass(noise, 0.15)  # crude highpass
    return body * np.exp(-np.arange(n) / SR / 0.07)


def hat():
    n = int(0.06 * SR)
    noise = rng.standard_normal(n)
    hp = noise - lowpass(noise, 0.5)
    return hp * np.exp(-np.arange(n) / SR / 0.018)


def bell(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 3.01 * t) * np.exp(-t / 0.3)
    return s * env(n, 0.003, 0.7)


def add(buf, sig, at, gain, pan=0.0):
    i = int(at * SR)
    if i >= len(buf):
        return
    sig = sig[: len(buf) - i] * gain
    buf[i:i + len(sig), 0] += sig * (1 - pan) / 2 * 2 ** 0.5 / 1.0
    buf[i:i + len(sig), 1] += sig * (1 + pan) / 2 * 2 ** 0.5 / 1.0


def render(seconds):
    n = int(seconds * SR)
    mix = np.zeros((n, 2))
    K, S, H = kick(), snare(), hat()
    bars = int(np.ceil(seconds / BAR)) + 1
    for b in range(bars):
        t0 = b * BAR
        notes, root = CHORDS[b % 4]
        drums = 2 <= b < bars - 3
        bells = b >= 6 and (b // 4) % 2 == 1 or b >= 18
        for nt in notes:  # pad underneath everything
            add(mix, pad(midi(nt - 12), BAR + 0.4), t0, 0.05, pan=(nt % 5 - 2) * 0.15)
        for hit in (0, 1.5, 2.5):  # e-piano stabs, gently strummed
            for k, nt in enumerate(notes):
                add(mix, epiano(midi(nt), 2.0), t0 + hit * BEAT + k * 0.012, 0.075 if hit == 0 else 0.05,
                    pan=-0.3 + 0.2 * k)
        if b >= 1:
            add(mix, bass(midi(root), BEAT * 1.8), t0, 0.32)
            add(mix, bass(midi(root + 7), BEAT * 0.9), t0 + 2.5 * BEAT, 0.22)
        if drums:
            for beat in (0, 2, 2.75):
                add(mix, K, t0 + beat * BEAT, 0.55 if beat != 2.75 else 0.3)
            for beat in (1, 3):
                add(mix, S, t0 + beat * BEAT, 0.16)
            for e in range(8):
                swing = 0.06 * BEAT if e % 2 else 0
                add(mix, H, t0 + e * BEAT / 2 + swing, 0.07 if e % 2 else 0.1, pan=0.4)
        if bells and b % 4 == 0:
            for off, nt, ln in MELODY:
                add(mix, bell(midi(nt), ln * BEAT + 0.8), t0 + off * BEAT, 0.09, pan=0.25)
    # simple stereo echo for space
    d = int(BEAT * 0.75 * SR)
    wet = np.zeros_like(mix)
    wet[d:, 0] = mix[:-d, 1] * 0.25
    wet[d:, 1] = mix[:-d, 0] * 0.25
    mix += wet
    # warm it up: gentle lowpass + soft clip, fade edges
    for ch in range(2):
        mix[:, ch] = lowpass(mix[:, ch], 0.35)
    mix = np.tanh(mix * 1.6)
    mix /= np.max(np.abs(mix)) / 0.89
    fade = np.ones(n)
    fi, fo = int(0.5 * SR), int(3.0 * SR)
    fade[:fi] = np.linspace(0, 1, fi)
    fade[-fo:] = np.linspace(1, 0, fo)
    return mix * fade[:, None]


if __name__ == "__main__":
    seconds, out = float(sys.argv[1]), sys.argv[2]
    audio = render(seconds)
    pcm = (audio * 32767).astype("<i2")
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(out, f"{seconds}s")
