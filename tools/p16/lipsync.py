"""Offline audio-to-viseme pilot. Input is mono PCM16 WAV at 16 kHz."""

import argparse
import json
from pathlib import Path
import subprocess
import wave
import warnings

import numpy as np

RATE = 16_000
HOP = 160
WINDOW = 480
SHAPES = frozenset("ABCDEFGHX")
# Approximate F1/F2 centers in Hz for open, front and rounded vowels.
VOWELS = {
    "D": (750, 1450),
    "C": (480, 1850),
    "B": (320, 2350),
    "E": (470, 900),
    "F": (320, 850),
}


def read_audio(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError("Use WAV PCM16 mono a 16 kHz.")
        count = wav.getnframes()
        samples = np.frombuffer(wav.readframes(count), dtype="<i2")
    if not len(samples) or len(samples) != count:
        raise ValueError("WAV vazio ou truncado.")
    return samples.astype(np.float64) / 32768


def _time_in_range(seconds):
    # Match the timeline's Number.isSafeInteger limit before scaling.
    return (isinstance(seconds, (int, float)) and not isinstance(seconds, bool)
            and 0 <= seconds <= (2**53 - 1) / RATE)


def _sample(seconds):
    if not _time_in_range(seconds):
        raise ValueError("Tempo inválido.")
    index = round(seconds * RATE)
    if index >= 2**53 or abs(index / RATE - seconds) > 1e-6:
        raise ValueError("Fronteira fora da grade de amostras.")
    return index


def validate(track):
    if (not isinstance(track, dict) or isinstance(track.get("schema_version"), bool)
            or track.get("schema_version") != 1):
        raise ValueError("Versão de trilha desconhecida.")
    total = _sample(track.get("duration"))
    cues = track.get("mouthCues")
    if total <= 0 or not isinstance(cues, list) or not cues:
        raise ValueError("Duração ou trilha inválida.")
    end = 0
    for cue in cues:
        if not isinstance(cue, dict):
            raise ValueError("Intervalo inválido.")
        start = _sample(cue.get("start"))
        stop = _sample(cue.get("end"))
        if start != end or not start < stop <= total:
            raise ValueError("Os intervalos devem ser contíguos e crescentes.")
        if not isinstance(cue.get("value"), str) or cue["value"] not in SHAPES:
            raise ValueError("Visema desconhecido.")
        end = stop
    if end != total:
        raise ValueError("A trilha deve cobrir o áudio inteiro.")
    return track


def make_track(method, duration, cues):
    return validate({"schema_version": 1, "method": method,
                     "duration": duration, "mouthCues": cues})


def formants(frame):
    # LPC with a small diagonal regularizer for near-periodic frames.
    emphasized = frame[1:] - 0.97 * frame[:-1]
    windowed = emphasized * np.hamming(len(emphasized))
    correlation = np.correlate(windowed, windowed, "full")[len(windowed)-1:]
    order = 16
    offsets = np.arange(order)
    system = correlation[np.abs(offsets[:, None] - offsets)]
    system.flat[::order + 1] += max(correlation[0] * 1e-5, 1e-12)
    coeffs = np.linalg.solve(system, -correlation[1:order + 1])
    roots = np.roots(np.r_[1., coeffs])
    frequencies = np.angle(roots) * RATE / (2 * np.pi)
    bandwidths = -np.log(np.maximum(np.abs(roots), 1e-12)) * RATE / np.pi
    peaks = sorted(frequencies[(frequencies >= 220) & (frequencies < 3100)
                               & (bandwidths >= 0) & (bandwidths < 450)])
    if len(peaks) >= 2:
        return peaks[:2]
    return None


def acoustic_track(samples):
    padded = np.pad(samples, (WINDOW // 2, WINDOW // 2))
    starts = range(0, len(samples), HOP)
    frames = [padded[start:start + WINDOW] for start in starts]
    rms = np.array([np.sqrt(np.mean(frame * frame)) for frame in frames])
    threshold = max(0.004, float(np.percentile(rms, 95)) * 0.10)
    labels = []
    for frame, level in zip(frames, rms):
        if level < threshold:
            labels.append("X")
            continue
        estimated = formants(frame)
        if estimated is None:
            labels.append("B")
            continue
        f1, f2 = estimated
        labels.append(min(VOWELS, key=lambda shape: (
            ((f1 - VOWELS[shape][0]) / 170) ** 2 +
            ((f2 - VOWELS[shape][1]) / 420) ** 2
        )))

    # Remove a one-hop isolated vowel estimate without filling silence.
    smoothed = labels[:]
    for index in range(1, len(labels) - 1):
        if labels[index] != "X" and labels[index-1] == labels[index+1] != "X":
            smoothed[index] = labels[index-1]
    cues = []
    for start, shape in zip(starts, smoothed):
        end = min((start + HOP) / RATE, len(samples) / RATE)
        if cues and cues[-1]["value"] == shape:
            cues[-1]["end"] = end
        else:
            cues.append({"start": start / RATE, "end": end, "value": shape})
    return make_track("energia-formantes", len(samples) / RATE, cues)


def improved_acoustic_track(samples):
    """Optional candidate, preserving the original baseline for comparison."""
    from p16_bilabial import fechar_bilabiais
    return fechar_bilabiais(samples, acoustic_track(samples), make_track)


def rhubarb_track(binary, path, duration):
    """Retry once on the known transient malformed JSON, never on invalid cues."""
    command = [str(binary), "-r", "phonetic", "-f", "json", str(Path(path).resolve())]
    if _sample(duration) <= 0:
        raise ValueError("Duração inválida.")
    for attempt in range(2):
        completed = subprocess.run(command, check=True, capture_output=True, text=True,
                                   encoding="utf-8", timeout=120)
        try:
            data = json.loads(completed.stdout)
            break
        except json.JSONDecodeError as exc:
            if attempt == 1:
                raise ValueError("Rhubarb retornou JSON inválido em duas tentativas.") from exc
            warnings.warn("Rhubarb retornou JSON inválido; uma nova tentativa será feita.", RuntimeWarning)

    if not isinstance(data, dict) or not isinstance(data.get("mouthCues"), list) or not data["mouthCues"]:
        raise ValueError("O Rhubarb retornou uma trilha vazia ou inválida.")
    cues = []
    for cue in data["mouthCues"]:
        if not isinstance(cue, dict):
            raise ValueError("Intervalo inválido do Rhubarb.")
        start, end, shape = cue.get("start"), cue.get("end"), cue.get("value")
        if (any(not _time_in_range(t) for t in (start, end))
                or end <= start or not isinstance(shape, str) or shape not in SHAPES):
            raise ValueError("Intervalo inválido do Rhubarb.")
        cues.append({"start": start, "end": end, "value": shape})
    # Rhubarb quantizes boundaries to centiseconds. Preserve every interior cue.
    last = cues[-1]
    if abs(last["end"] - duration) > 0.010001:
        raise ValueError("A duração do Rhubarb diverge do WAV em mais de 10 ms.")
    if last["start"] >= duration:
        raise ValueError("O início do último visema está fora do áudio.")
    last["end"] = duration
    track = make_track("rhubarb-phonetic", duration, cues)
    track["rhubarb_retries"] = attempt
    return track


def save(path, track):
    Path(path).write_text(json.dumps(track, ensure_ascii=False, indent=2,
                                     allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    acoustic = commands.add_parser("acoustic")
    rhubarb = commands.add_parser("rhubarb")
    improved = commands.add_parser("acoustic-bilabial")
    for command in (acoustic, improved, rhubarb):
        command.add_argument("wav", type=Path)
        command.add_argument("output", type=Path)
    rhubarb.add_argument("--binary", required=True, type=Path)
    check = commands.add_parser("validate", help="validar trilha depois de editar o JSON")
    check.add_argument("track", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "validate":
            validate(json.loads(args.track.read_text(encoding="utf-8")))
        else:
            samples = read_audio(args.wav)
            if args.command == "acoustic":
                track = acoustic_track(samples)
            elif args.command == "acoustic-bilabial":
                track = improved_acoustic_track(samples)
            else:
                track = rhubarb_track(args.binary.resolve(), args.wav, len(samples) / RATE)
            save(args.output, track)
    except (ValueError, KeyError, TypeError, OSError, EOFError, wave.Error,
            subprocess.SubprocessError) as error:
        parser.exit(1, f"P16: {error}\n")


if __name__ == "__main__":
    main()
