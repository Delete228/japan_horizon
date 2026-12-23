#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Match two JH_AUDIO_PREVIEW sweeps at a common loudness using FFmpeg."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import wave


# Base::PLAYABLE order in crates/simulation/src/setup.rs and audio::tests::listening.
CARS = ("b600", "supercar", "suv", "rally", "drift")
RATE = 48_000
CLIP_BYTES = RATE * 8800 // 1000 * 2


@dataclass
class Reading:
    pcm: bytes
    lufs: float
    true_peak: float
    peak: float
    step: float
    band: float


def measure(pcm, gain=0.0):
    # Quantize before metering. Keep the full stream flowing past the short
    # FFT branch so the loudness gate sees the complete 8.8 seconds.
    band = "between(b*sr/4096,1500,2000)"
    filters = (
        f"volume={gain}dB:precision=double,aformat=sample_fmts=s16,"
        "ebur128=peak=true:framelog=verbose,"
        "astats=measure_perchannel=none:measure_overall=Max_difference+Peak_level,"
        "asplit[all][rev];"
        f"[rev]afftfilt=real='re*{band}':imag='im*{band}':win_size=4096,"
        "atrim=start=2.10:end=2.78,"
        "astats=measure_perchannel=none:measure_overall=RMS_level,anullsink;"
        "[all]anull"
    )
    result = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostats", "-f", "s16le", "-ar", str(RATE),
        "-ac", "1", "-i", "pipe:0", "-af", filters, "-f", "s16le", "pipe:1",
    ], input=pcm, capture_output=True)
    log = result.stderr.decode(errors="replace")

    def read(label):
        match = re.search(rf"{label}:\s+([-0-9.]+|-inf)", log)
        if not match:
            raise ValueError(f"Missing FFmpeg metric {label}\n{log}")
        return float(match[1])

    if result.returncode or len(result.stdout) != CLIP_BYTES:
        raise ValueError(f"FFmpeg failed to render a complete excerpt\n{log}")
    if read("I") <= -70:
        raise ValueError("Excerpt below the loudness gate")
    return Reading(result.stdout, read("I"), read("Peak"), read("Peak level dB"),
                   read("Max difference"), read("RMS level dB"))


def compare(folder):
    clips = {}
    for take in ("before", "after"):
        path = folder / f"{take}.pcm"
        sweep = path.read_bytes()
        if len(sweep) != CLIP_BYTES * len(CARS):
            raise ValueError(f"Expected five 8.8 s mono S16LE excerpts in {path}")
        for index, car in enumerate(CARS):
            start = index * CLIP_BYTES
            clips[car, take] = measure(sweep[start:start + CLIP_BYTES])

    # Leave 1 dB of true peak headroom, allowing for meter rounding.
    target = min(-21., min(c.lufs - c.true_peak - 1.2 for c in clips.values()))
    report = [
        f"Mono 48 kHz S16. Before at 0 s, after at 8.8 s. Target {target:.1f} LUFS.",
        "One fixed gain per excerpt. TP is true peak in dBTP. Peak is sample peak in dBFS.",
        "Step is the maximum adjacent sample change in full-scale units.",
        "Band is 1.5–2 kHz RMS in dBFS from 2.10 to 2.78 s of each excerpt.",
        "",
        "Car       Take       Raw LUFS    TP   Peak    Step   Gain dB   LUFS    TP   Peak    Step   Band",
    ]
    for car in CARS:
        halves = []
        for take in ("before", "after"):
            raw = clips[car, take]
            gain = target - raw.lufs
            out = measure(raw.pcm, gain)
            if abs(out.lufs - target) > 0.2 or out.true_peak > -1.:
                raise ValueError(f"{car} {take} outside loudness or peak limits")
            halves.append(out.pcm)
            report.append(
                f"{car:9} {take:8} {raw.lufs:10.1f} {raw.true_peak:5.1f} {raw.peak:6.1f}"
                f" {raw.step:7.4f} {gain:9.1f} {out.lufs:6.1f} {out.true_peak:5.1f}"
                f" {out.peak:6.1f} {out.step:7.4f} {out.band:6.1f}"
            )
        with wave.open(str(folder / f"{car}.wav"), "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            wav.writeframes(b"".join(halves))
    text = "\n".join(report) + "\n"
    (folder / "comparison.txt").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path("output/round3/audio"),
                        help="directory containing before.pcm and after.pcm")
    try:
        compare(parser.parse_args().folder)
    except (OSError, ValueError) as error:
        parser.error(str(error))
