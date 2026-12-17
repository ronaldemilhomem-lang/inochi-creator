"""P18: marcadores A/V independentes no primeiro, meio e último minuto (CPU)."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
from pathlib import Path
import platform
import tempfile
from threading import Event, Thread
import wave

import numpy as np
import psutil
from PIL import Image, ImageDraw

from pilot import Clip, SAMPLE_RATE, encode, metadata, run

WINDOW = SAMPLE_RATE // 500  # 2 ms
PULSE_SECONDS = Fraction(1, 5)


def starts(active):
    """Índices de transição falsa → verdadeira."""
    return np.flatnonzero(active & ~np.r_[False, active[:-1]])


def measure(ffmpeg: Path, reader: str, ffprobe: str, output: Path, seconds: int, fps: int):
    if seconds < 5 or fps % 5:
        raise ValueError("Use pelo menos 5 segundos e FPS múltiplo de 5.")
    clip = Clip(160, 90, fps, seconds * fps)
    marks = [1, seconds // 2, seconds - 1]
    pulse_frames = int(PULSE_SECONDS * fps)
    mark_frames = [m * fps for m in marks]
    output.mkdir(parents=True, exist_ok=True)
    target = output / "sync.mp4"

    def frame_factory(_clip, frame, flatten):
        assert flatten
        image = Image.new("RGB", (clip.width, clip.height), (16, 16, 16))
        draw = ImageDraw.Draw(image)
        # Centro reservado para a marca; o pequeno quadrado embaixo se move.
        active = any(m <= frame < m + pulse_frames for m in mark_frames)
        if active:
            draw.rectangle((60, 25, 99, 64), fill=(240, 240, 240))
        x = (frame % 130)
        draw.rectangle((x, 76, x + 12, 85), fill=(45, 140, 200))
        return image

    parent = psutil.Process()
    peaks = {"python_rss_bytes": 0, "filhos_rss_bytes": 0, "total_rss_bytes": 0}
    done = Event()

    def sample_memory():
        while not done.is_set():
            own = parent.memory_info().rss
            children = 0
            for child in parent.children(recursive=True):
                try:
                    children += child.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            peaks["python_rss_bytes"] = max(peaks["python_rss_bytes"], own)
            peaks["filhos_rss_bytes"] = max(peaks["filhos_rss_bytes"], children)
            peaks["total_rss_bytes"] = max(peaks["total_rss_bytes"], own + children)
            done.wait(0.05)

    with tempfile.TemporaryDirectory(dir=output) as tmp:
        wavpath = Path(tmp) / "sync.wav"
        with wave.open(str(wavpath), "wb") as wav:
            wav.setparams((1, 2, SAMPLE_RATE, seconds * SAMPLE_RATE, "NONE", "not compressed"))
            t = np.arange(SAMPLE_RATE, dtype=np.float64) / SAMPLE_RATE
            pulse = (np.sin(2 * np.pi * 880 * t) * 12000 * (t < float(PULSE_SECONDS))).astype("<i2")
            silence = np.zeros(SAMPLE_RATE, dtype="<i2")
            for sec in range(seconds):
                wav.writeframesraw((pulse if sec in marks else silence).tobytes())
        watch = Thread(target=sample_memory, daemon=True)
        watch.start()
        try:
            info = encode(ffmpeg, None, clip, target, wavpath, frame_factory=frame_factory, ffprobe=ffprobe)
        finally:
            done.set()
            watch.join()

    # Decodifica somente a região central (2x2 → 1x1) e verifica PTS de todos os quadros.
    video = np.frombuffer(run(reader, "-v", "error", "-threads", "2", "-i", str(target),
                              "-map", "0:v:0", "-vf", "crop=2:2:80:44,scale=1:1,format=gray",
                              "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray",
                              "-threads", "1", "pipe:1"), dtype=np.uint8)
    pts_raw = run(ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames",
                  "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", str(target))
    pts = np.array([float(f["best_effort_timestamp_time"]) for f in json.loads(pts_raw)["frames"]])
    if len(pts) != clip.frames or len(video) != clip.frames:
        raise ValueError("Quadros perdidos ou duplicados.")
    pts_error_ms = float(np.max(np.abs(pts - np.arange(clip.frames) / fps)) * 1000)
    vstarts = starts(video > 128)
    if vstarts.tolist() != mark_frames:
        raise ValueError(f"Marcas de vídeo incorretas: {vstarts.tolist()}")

    # Decodificação PCM usada só na verificação; o exportador não acumula quadros nem áudio.
    pcm = np.frombuffer(run(reader, "-v", "error", "-i", str(target), "-map", "0:a:0",
                            "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"),
                        dtype="<i2")
    duration_audio = len(pcm) / SAMPLE_RATE
    windows = pcm[:len(pcm) // WINDOW * WINDOW].reshape(-1, WINDOW)
    active_audio = np.sqrt(np.mean(windows.astype(np.float32) ** 2, axis=1)) > 2000
    astarts = starts(active_audio)
    if len(astarts) != len(marks):
        raise ValueError(f"Esperadas {len(marks)} marcas de áudio; achadas {len(astarts)}.")
    v_ms = pts[vstarts] * 1000
    a_ms = astarts * WINDOW * 1000 / SAMPLE_RATE
    drift = np.abs(a_ms - v_ms)
    streams = metadata(ffprobe, target)["streams"]
    video_stream = next(s for s in streams if s["codec_type"] == "video")
    audio_stream = next(s for s in streams if s["codec_type"] == "audio")
    if (Fraction(video_stream["avg_frame_rate"]) != fps or pts_error_ms > 0.002
            or abs(float(video_stream["duration"]) - seconds) > 0.001
            or abs(float(audio_stream["duration"]) - seconds) > 0.002
            or not 0 <= duration_audio - seconds <= 1024 / SAMPLE_RATE + 1e-6
            or np.max(drift) > 16.7):
        raise ValueError("PTS, duração ou sincronismo fora do limite do caso sintético.")
    result = {
        "sistema": platform.system(), "encoder": run(ffmpeg, "-version").decode().splitlines()[0],
        "reader": run(reader, "-version").decode().splitlines()[0],
        "resolucao": [clip.width, clip.height], "fps": fps, "quadros": clip.frames,
        "duracao_video_s": float(video_stream["duration"]),
        "duracao_audio_s": float(audio_stream["duration"]),
        "duracao_pcm_s": duration_audio, "erro_pts_max_ms": round(pts_error_ms, 6),
        "marcadores": [{"previsto_ms": m * 1000, "video_ms": round(float(v), 3),
                        "audio_ms": round(float(a), 3), "erro_abs_ms": round(float(d), 3)}
                       for m, v, a, d in zip(marks, v_ms, a_ms, drift)],
        "erro_av_max_ms": round(float(np.max(drift)), 3),
        "codificacao": info, "picos_rss_amostrados_50ms": peaks,
        "bytes": target.stat().st_size, "resultado": "aprovado_no_caso_sintetico",
    }
    (output / "sync-report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    parser.add_argument("--reader", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()
    measure(args.ffmpeg.resolve(), args.reader, args.ffprobe, args.output, args.seconds, args.fps)


if __name__ == "__main__":
    main()
