from __future__ import print_function

import argparse
import math
import os
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 22050
# Original, deliberately short tones. Each entry is a sequence of pitches in Hz.
PATTERNS = {
    "menu": (660, 0.055),
    "move": (440, 0.10),
    "capture": (520, 0.16),
    "check": (880, 0.22),
    "castle": (330, 0.20),
    "win": (523, 0.42),
    "loss": (370, 0.36),
}


def _frequencies(event, base):
    if event == "menu":
        return (base,)
    if event == "move":
        return (base, base * 1.25)
    if event == "capture":
        return (base, base * 0.75, base * 0.60)
    if event == "check":
        return (base, base * 0.75, base)
    if event == "castle":
        return (base * 0.75, base, base * 1.25)
    if event == "win":
        return (base, base * 1.25, base * 1.50, base * 2.0)
    return (base * 1.25, base, base * 0.80)


def synthesize(event, base_hz=None, duration=None):
    if event not in PATTERNS:
        raise ValueError("Unknown SFX event: " + str(event))
    default_hz, default_duration = PATTERNS[event]
    base = float(base_hz or default_hz)
    length = float(duration or default_duration)
    if not 0 < length <= 0.7 or not 80 <= base <= 2000:
        raise ValueError("SFX parameters are outside the safe range.")
    tones = _frequencies(event, base)
    sample_count = int(SAMPLE_RATE * length)
    segment = sample_count / float(len(tones))
    output = []
    phase = 0.0
    for index in range(sample_count):
        segment_index = min(len(tones) - 1, int(index / segment))
        local = (index - segment_index * segment) / max(1.0, segment)
        envelope = min(1.0, local * 9.0) * max(0.0, 1.0 - local) ** 0.8
        frequency = tones[segment_index]
        phase += (2.0 * math.pi * frequency) / SAMPLE_RATE
        sample = int(9000.0 * envelope * math.sin(phase))
        output.append(max(-32768, min(32767, sample)))
    return struct.pack("<" + ("h" * len(output)), *output)


def generate(output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    generated = []
    for event in PATTERNS:
        pcm = synthesize(event)
        target = output / (event + ".wav")
        with wave.open(str(target), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(SAMPLE_RATE)
            stream.writeframes(pcm)
        generated.append(target)
    return generated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(Path(__file__).resolve().parents[1] / "client" / "r36s" / "assets" / "sounds"))
    args = parser.parse_args()
    for path in generate(args.output):
        print("SFX", path.name, os.path.getsize(str(path)))


if __name__ == "__main__":
    main()
