"""Generate synthetic PT-BR audio and compare two offline viseme tracks."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter

import numpy as np

from lipsync import RATE, acoustic_track, improved_acoustic_track, read_audio, rhubarb_track, save

PHRASES = Path(__file__).resolve().parents[2] / "docs/p16/frases.txt"
VOICES = ("pt-br+m3", "pt-br+f3")


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True, timeout=120).stdout.strip()


def make_audio(text, voice, path, espeak, data_dir, ffmpeg):
    with tempfile.TemporaryDirectory() as temp:
        raw = Path(temp) / "speech.wav"
        options = [f"--path={data_dir}"] if data_dir is not None else []
        run(espeak, *options, "-v", voice, "-w", str(raw), text)
        run(ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(raw),
            "-af", "adelay=150,apad=pad_dur=0.15",
            "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(path))


def first_audible(samples):
    """Estimate onset with an independent, fixed -40 dBFS 10 ms RMS gate."""
    hop = RATE // 100
    for start in range(0, len(samples), hop):
        frame = samples[start:start+hop]
        if np.sqrt(np.mean(frame ** 2)) >= 0.01:
            return start / RATE
    return None


def compare(path, binary, output, bilabial=False):
    samples = read_audio(path)
    onset = first_audible(samples)
    result = {}
    tracks = {}
    for name, analyze in (
        ("acoustic", lambda: (improved_acoustic_track if bilabial else acoustic_track)(samples)),
        ("rhubarb", lambda: rhubarb_track(binary, path, len(samples) / RATE)),
    ):
        start = perf_counter()
        track = analyze()
        elapsed = perf_counter() - start
        cues = track["mouthCues"]
        first = next((cue["start"] for cue in cues if cue["value"] != "X"), None)
        save(output / f"{path.stem}-{name}.json", track)
        tracks[name] = track
        result[name] = {
            "ms": round(elapsed * 1000, 3),
            "realtime_ratio": round(elapsed / track["duration"], 5),
            "onset_delta_ms": None if first is None or onset is None else
                round((first - onset) * 1000, 3),
            "cues": len(cues),
            **({"rhubarb_retries": track["rhubarb_retries"]} if "rhubarb_retries" in track else {}),
            "shapes": dict(Counter(cue["value"] for cue in cues)),
        }
    return result, tracks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bilabial", action="store_true", help="comparar candidato acústico melhorado com Rhubarb")
    parser.add_argument("--rhubarb", required=True, type=Path)
    parser.add_argument("--espeak", default="espeak-ng")
    parser.add_argument("--espeak-data", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--recordings", type=Path, nargs=2, metavar=("VOICE1", "VOICE2"),
                        help="diretórios de duas vozes, cada um com WAVs 01.wav a 20.wav")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    binary = args.rhubarb.resolve()
    phrases = PHRASES.read_text(encoding="utf-8").splitlines()
    rows = []
    playback = []
    voices = ("voz1", "voz2") if args.recordings else VOICES
    for voice_index, voice in enumerate(voices):
        for index, phrase in enumerate(phrases, 1):
            path = output / f"{voice.split('+')[-1]}-{index:02}.wav"
            try:
                if args.recordings:
                    recording = args.recordings[voice_index] / f"{index:02}.wav"
                    run(args.ffmpeg, "-nostdin", "-v", "error", "-y",
                        "-i", str(recording), "-ac", "1", "-ar", str(RATE),
                        "-c:a", "pcm_s16le", str(path))
                else:
                    make_audio(phrase, voice, path, args.espeak, args.espeak_data, args.ffmpeg)
                metrics, tracks = compare(path, binary, output, args.bilabial)
            except subprocess.CalledProcessError as error:
                parser.exit(1, f"{path.name}: {error.stderr}\n")
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                parser.exit(1, f"{path.name}: {error}\n")
            rows.append({"id": path.stem, "voice": voice, "phrase": phrase,
                         "wav_sha256": sha256(path.read_bytes()).hexdigest(),
                         **metrics})
            playback.append({"id": path.stem, "wav": path.name,
                             "phrase": phrase, "tracks": tracks})
    save(output / "report.json", {"rhubarb": run(str(binary), "--version"),
                                 "numpy": np.__version__,
                                 "acoustic_candidate": "bilabial" if args.bilabial else "baseline",
                                 "corpus": "real" if args.recordings else "synthetic",
                                 "samples": rows})
    # The viewer runs from disk. Use a JS data file to avoid local fetch restrictions.
    payload = json.dumps(playback, ensure_ascii=False, allow_nan=False)
    (output / "review-data.js").write_text("const samples = " + payload + ";\n",
                                           encoding="utf-8")
    template = Path(__file__).with_name("review.html")
    (output / template.name).write_bytes(template.read_bytes())
    timeline = template.with_name("timeline.js")
    (output / timeline.name).write_bytes(timeline.read_bytes())


if __name__ == "__main__":
    main()
