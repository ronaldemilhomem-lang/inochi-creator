"""Reproducible, isolated pilot for MP4 and GIF exports."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
import signal
from threading import Event, Thread
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter
import wave

import numpy as np
from PIL import Image, ImageDraw

BACKGROUND = (23, 32, 51, 255)
SAMPLE_RATE = 48_000


@dataclass(frozen=True)
class Clip:
    width: int
    height: int
    fps: int
    frames: int

    def __post_init__(self):
        if any(type(v) is not int or v <= 0 for v in
               (self.width, self.height, self.fps, self.frames)):
            raise ValueError("Dimensões, FPS e número de quadros devem ser inteiros positivos.")

    @property
    def duration(self):
        return Fraction(self.frames, self.fps)


def draw_frame(clip, index, flatten=False):
    width, height = clip.width, clip.height
    sprite = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(sprite)
    step = index / max(1, clip.frames - 1)
    x = round(width * (0.20 + 0.52 * step))
    y = round(height * (0.48 + 0.10 * math.sin(2 * math.pi * step)))
    scale = height / 180

    def box(dx1, dy1, dx2, dy2):
        return tuple(round(v) for v in (x + scale * dx1, y + scale * dy1,
                                        x + scale * dx2, y + scale * dy2))

    for offset, color in enumerate(((24, 205, 155, 96), (220, 50, 120, 172))):
        draw.rounded_rectangle(box(-42 + offset * 14, -53, 43, 52),
                               radius=round(17 * scale), fill=color)
    draw.ellipse(box(-32, -34, 32, 37), fill=(255, 218, 166, 255))
    draw.ellipse(box(-22, -13, -12, -3), fill=(24, 30, 48, 255))
    draw.ellipse(box(12, -13, 22, -3), fill=(24, 30, 48, 255))
    draw.ellipse(box(-9, 7, 9, 13 + 6 * math.sin(4 * math.pi * step)),
                 fill=(151, 55, 77, 255))
    if flatten:
        background = Image.new("RGBA", sprite.size, BACKGROUND)
        return Image.alpha_composite(background, sprite).convert("RGB")
    return sprite


def write_audio(path, duration):
    samples = round(duration * SAMPLE_RATE)
    # WAV PCM está limitado pelo cabeçalho RIFF; não deixar criar um arquivo inválido.
    if samples * 2 > 0xFFFFFFFF - 36:
        raise ValueError("Áudio excede o tamanho representável por WAV RIFF; use outro contêiner.")
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, SAMPLE_RATE, samples, "NONE", "not compressed"))
        # Não alocar a faixa inteira: mesmo relógio de amostras em blocos de um segundo.
        for start in range(0, samples, SAMPLE_RATE):
            t = np.arange(start, min(start + SAMPLE_RATE, samples), dtype=np.float64) / SAMPLE_RATE
            tone = np.where(t < float(duration) / 2, 440, 880)
            active = (t >= 0.1) & (t < float(duration) - 0.1)
            pcm = (np.sin(2 * np.pi * tone * t) * 8192 * active).astype("<i2")
            wav.writeframesraw(pcm.tobytes())


class ExportCancelled(RuntimeError):
    """Cancelamento cooperativo; o arquivo anterior permanece intacto."""


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise ExportCancelled("Exportação cancelada.")


def _kill_encoder(process):
    # No POSIX o wrapper GNU time pode ter um filho; mate o grupo privado.
    if process.poll() is None:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except ProcessLookupError:
            pass


def _watch_cancel(process, cancel, done):
    while not done.wait(0.025):
        if cancel.is_set():
            _kill_encoder(process)  # também libera escrita bloqueada no pipe
            return


def _verify_progress(path, expected):
    # Only the final record counts. An earlier frame count may be stale.
    record = {}
    final = None
    with path.open(encoding="ascii", errors="replace") as stream:
        for line in stream:
            key, _, value = line.strip().partition("=")
            if final is not None:
                raise RuntimeError("FFmpeg: dados após o fim da exportação.")
            if key == "progress":
                if value == "end":
                    final = record.get("frame")
                elif value != "continue":
                    raise RuntimeError("FFmpeg: progresso inválido.")
                record = {}
            else:
                record[key] = value.strip()
    if not final or not final.isdecimal() or int(final) != expected:
        raise RuntimeError(f"FFmpeg: esperados {expected} quadros, recebidos {final!r}.")


def encode(ffmpeg, time_binary, clip, target, audio=None, *, palette=None,
           cancel=None, frame_factory=draw_frame, progress=None, ffprobe="ffprobe"):
    _check_cancel(cancel)
    if time_binary and os.name != "posix":
        raise ValueError("O wrapper GNU time só é suportado no POSIX.")
    mode = target.suffix.lower()
    flatten = mode == ".mp4"
    pix_fmt = "rgb24" if flatten else "rgba"
    options = [str(ffmpeg), "-v", "error", "-nostdin", "-y", "-filter_threads", "2",
               "-filter_complex_threads", "2", "-f", "rawvideo",
               "-pixel_format", pix_fmt, "-video_size", f"{clip.width}x{clip.height}",
               "-framerate", str(clip.fps), "-i", "pipe:0"]
    if flatten:
        if clip.width % 2 or clip.height % 2:
            raise ValueError("MP4 yuv420p requer largura e altura pares.")
        if audio is not None:
            options += ["-i", str(audio)]
        options += ["-map", "0:v:0", "-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p"]
        if audio is not None:
            options += ["-map", "1:a:0", "-c:a", "aac", "-b:a", "96k"]
        options += ["-movflags", "+faststart"]
    elif mode == ".png":
        options += ["-vf", "palettegen=reserve_transparent=1", "-frames:v", "1", "-update", "1"]
    elif mode == ".gif":
        options += ["-i", str(palette),
                    "-lavfi", "[0:v][1:v]paletteuse=dither=none:alpha_threshold=128",
                    "-gifflags", "0", "-loop", "0"]
    else:
        raise ValueError(f"Formato incompatível: {mode}")
    options += ["-threads", "2", "-progress", "pipe:1", "-nostats"]
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        scratch = Path(tmp)
        partial = scratch / target.name
        stats = scratch / "rss.txt"
        options.append(str(partial))
        if time_binary:
            options = [str(time_binary), "-f", "%M", "-o", str(stats), *options]
        start = perf_counter()
        progress_path = scratch / "progress.txt"
        with (scratch / "stderr.txt").open("w+b") as log, progress_path.open("wb") as report:
            with subprocess.Popen(options, stdin=subprocess.PIPE, stderr=log, stdout=report,
                                  start_new_session=(os.name == "posix")) as process:
                done = Event()
                watcher = None
                if cancel is not None:
                    watcher = Thread(target=_watch_cancel, args=(process, cancel, done), daemon=True)
                    watcher.start()
                try:
                    for index in range(clip.frames):
                        _check_cancel(cancel)
                        frame = frame_factory(clip, index, flatten)
                        if frame.size != (clip.width, clip.height) or frame.mode != ("RGB" if flatten else "RGBA"):
                            raise ValueError("Quadro não corresponde ao tamanho ou formato do pipe.")
                        raw = frame.tobytes()
                        expected = clip.width * clip.height * (3 if flatten else 4)
                        if len(raw) != expected or process.stdin.write(raw) != expected:
                            raise RuntimeError(f"FFmpeg: quadro {index + 1} incompleto.")
                        if progress:
                            progress(index + 1, clip.frames)
                    process.stdin.close()
                    result = process.wait(timeout=120)
                    _check_cancel(cancel)
                except BrokenPipeError:
                    _check_cancel(cancel)
                    result = process.wait(timeout=10)
                    if result == 0:
                        raise RuntimeError("O FFmpeg fechou a entrada antes do último quadro.")
                except BaseException:
                    _kill_encoder(process)
                    process.wait()
                    raise
                finally:
                    # Popen.__exit__ fecha stdin; não deixe seu flush mascarar o erro original.
                    _kill_encoder(process)
                    try:
                        process.stdin.close()
                    except OSError:
                        pass
                    process.wait()
                    done.set()
                    if watcher is not None:
                        watcher.join()
            _check_cancel(cancel)
            if result != 0 or not partial.is_file() or not partial.stat().st_size:
                log.seek(0)
                raise RuntimeError(f"FFmpeg ({mode}), código {result}: "
                                   + log.read().decode("utf-8", errors="replace"))
        _verify_progress(progress_path, 1 if mode == ".png" else clip.frames)
        max_rss = int(stats.read_text().strip()) if time_binary else None
        _check_cancel(cancel)
        encode_seconds = perf_counter() - start
        verify_start = perf_counter()
        _validate_staged(partial, clip, audio is not None, ffprobe, cancel)
        _check_cancel(cancel)
        partial.replace(target)
    return {"seconds": round(encode_seconds, 3), "ffmpeg_peak_rss_kib": max_rss,
            "verification_seconds": round(perf_counter() - verify_start, 3)}


def _validate_staged(path, clip, with_audio, ffprobe, cancel):
    """Check the actual staged file, not only the encoder's self-reported progress."""
    try:
        if path.suffix.lower() == ".png":
            with Image.open(path) as image:
                if image.format != "PNG" or image.size != (16, 16):
                    raise ValueError("Paleta inválida.")
                image.verify()
            with Image.open(path) as image:
                image.load()
            return
        args = [str(ffprobe), "-v", "error", "-count_frames", "-show_streams",
                "-show_format", "-of", "json", str(path)]
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              start_new_session=(os.name == "posix")) as probe:
            done = Event()
            watcher = None
            if cancel is not None:
                watcher = Thread(target=_watch_cancel, args=(probe, cancel, done), daemon=True)
                watcher.start()
            try:
                raw, errors = probe.communicate(timeout=120)
                _check_cancel(cancel)
                if probe.returncode or errors.strip():
                    raise ValueError("FFprobe encontrou erros na leitura.")
            finally:
                _kill_encoder(probe)
                probe.wait()
                done.set()
                if watcher is not None:
                    watcher.join()
        info = json.loads(raw)
        streams = info["streams"]
        mode = path.suffix.lower()
        want_audio = mode == ".mp4" and with_audio
        if [stream["codec_type"] for stream in streams] != (["video", "audio"] if want_audio else ["video"]):
            raise ValueError("Faixas de mídia incorretas.")
        video = streams[0]
        expected_codec = "mpeg4" if mode == ".mp4" else "gif"
        if expected_codec != video["codec_name"] or (video["width"], video["height"]) != (clip.width, clip.height):
            raise ValueError("Codec ou dimensões incorretos.")
        if int(video["nb_read_frames"]) != clip.frames:
            raise ValueError("Número de quadros decodificados incorreto.")
        if mode == ".mp4":
            if "mp4" not in info["format"]["format_name"].split(",") or video["pix_fmt"] != "yuv420p":
                raise ValueError("Contêiner ou formato de pixel incorreto.")
            if Fraction(video["avg_frame_rate"]) != clip.fps or abs(Fraction(video["duration"]) - clip.duration) > Fraction(1, 1000):
                raise ValueError("Cadência ou duração de vídeo incorreta.")
            if want_audio:
                audio = streams[1]
                if (audio["codec_name"] != "aac" or int(audio["sample_rate"]) != SAMPLE_RATE
                        or int(audio["nb_read_frames"]) <= 0
                        or abs(Fraction(audio["duration"]) - clip.duration) > Fraction(2, 1000)):
                    raise ValueError("Faixa AAC ou duração incorreta.")
        elif info["format"]["format_name"] != "gif":
            raise ValueError("Contêiner GIF incorreto.")
        else:
            with Image.open(path) as image:
                if image.info.get("loop") != 0 or image.n_frames != clip.frames:
                    raise ValueError("Repetição ou contagem GIF incorreta.")
                elapsed_ms = 0
                for index in range(clip.frames):
                    _check_cancel(cancel)
                    image.seek(index)
                    elapsed_ms += image.info.get("duration", 0)
                    if abs(elapsed_ms - Fraction((index + 1) * 1000, clip.fps)) > 20:
                        raise ValueError("Cadência GIF incorreta.")
    except (OSError, ValueError, KeyError, IndexError, TypeError, ZeroDivisionError,
            subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Validação do arquivo temporário falhou: {exc}") from exc


def run(binary, *options):
    return subprocess.run([str(binary), *options], capture_output=True, check=True,
                          timeout=120).stdout


def metadata(ffprobe, path):
    return json.loads(run(ffprobe, "-v", "error", "-count_frames",
                          "-show_streams", "-show_format", "-of", "json", str(path)))


def mp4_quality(reader, path, clip):
    positions = (0, clip.frames // 2, clip.frames - 1)
    expression = "+".join(f"eq(n\\,{index})" for index in positions)
    decoded = run(reader, "-v", "error", "-threads", "2", "-filter_threads", "2",
                  "-i", str(path), "-vf", f"select={expression}", "-c:v", "rawvideo",
                  "-threads", "1", "-fps_mode", "passthrough", "-pix_fmt", "rgb24",
                  "-f", "rawvideo", "pipe:1")
    expected_size = len(positions) * clip.width * clip.height * 3
    if len(decoded) != expected_size:
        raise ValueError("Número inesperado de quadros de amostragem MP4.")
    frames = np.frombuffer(decoded, dtype=np.uint8).reshape(len(positions), -1)
    psnr = []
    for index, frame in zip(positions, frames):
        expected = np.asarray(draw_frame(clip, index, flatten=True)).ravel()
        mse = float(np.mean((expected.astype(np.float32) - frame) ** 2))
        psnr.append(round(20 * math.log10(255 / math.sqrt(mse)), 2) if mse else None)

    audio = np.frombuffer(run(reader, "-v", "error", "-i", str(path), "-map", "0:a:0",
                              "-f", "s16le", "-ac", "1", "pipe:1"), dtype="<i2")
    window = SAMPLE_RATE // 100
    active = [i for i in range(0, len(audio) - window + 1, window)
              if np.sqrt(np.mean(audio[i:i + window].astype(np.float64) ** 2)) >= 500]
    frequencies = []
    for fraction in (Fraction(1, 4), Fraction(3, 4)):
        start = round(clip.duration * fraction * SAMPLE_RATE)
        length = SAMPLE_RATE // 10
        spectrum = np.abs(np.fft.rfft(audio[start:start + length] * np.hanning(length)))
        frequencies.append(round(int(np.argmax(spectrum)) * SAMPLE_RATE / length))
    return dict(sampled_frames=list(positions), rgb_psnr_db=psnr,
                decoded_audio_seconds=round(len(audio) / SAMPLE_RATE, 6),
                first_active_audio_ms=round(active[0] * 1000 / SAMPLE_RATE) if active else None,
                last_active_audio_end_ms=round((active[-1] + window) * 1000 / SAMPLE_RATE) if active else None,
                tone_hz=frequencies)


def gif_quality(path, clip):
    expected_frames = 0
    elapsed_ms = 0
    alpha_differences = 0
    rgb_differences = 0
    largest_drift = 0
    with Image.open(path) as image:
        for index in range(image.n_frames):
            image.seek(index)
            actual = np.asarray(image.convert("RGBA"))
            expected = np.asarray(draw_frame(clip, index))
            mask = expected[..., 3] >= 128
            alpha_differences += int(np.count_nonzero((actual[..., 3] == 255) != mask))
            rgb_differences += int(np.count_nonzero(
                np.any(actual[..., :3] != expected[..., :3], axis=-1) & mask))
            elapsed_ms += image.info.get("duration", 0)
            expected_frames += 1
            largest_drift = max(largest_drift, abs(elapsed_ms - (index + 1) * 1000 / clip.fps))
        loop = image.info.get("loop")
    return dict(frames=expected_frames, duration_ms=elapsed_ms, loop=loop,
                alpha_mask_differences=alpha_differences,
                visible_rgb_differences=rgb_differences, max_cumulative_drift_ms=round(largest_drift, 3))


def check_mp4(streams, clip, quality):
    video, audio = streams
    if (video["codec_name"], video["pix_fmt"], video["width"], video["height"]) != (
            "mpeg4", "yuv420p", clip.width, clip.height):
        raise ValueError("O MP4 tem codec, formato de pixel ou dimensões incompatíveis.")
    if Fraction(video["avg_frame_rate"]) != clip.fps or int(video["nb_read_frames"]) != clip.frames:
        raise ValueError("FPS ou quantidade de quadros incorreta no MP4.")
    if abs(float(video["duration"]) - float(clip.duration)) > 0.001:
        raise ValueError("Duração de vídeo incorreta no MP4.")
    if audio["codec_name"] != "aac" or int(audio["sample_rate"]) != SAMPLE_RATE:
        raise ValueError("Faixa AAC incompatível.")
    if abs(float(audio["duration"]) - float(clip.duration)) > 0.002:
        raise ValueError("Duração de áudio incorreta no MP4.")
    expected_end = round(clip.duration * 1000) - 100
    if (quality["tone_hz"] != [440, 880] or quality["first_active_audio_ms"] != 100
            or quality["last_active_audio_end_ms"] != expected_end):
        raise ValueError("A faixa audível ou os tons de referência divergiram.")
    padding = quality["decoded_audio_seconds"] - float(clip.duration)
    if not 0 <= padding <= 1024 / SAMPLE_RATE + 1e-6:
        raise ValueError("Duração PCM decodificada diverge além do preenchimento AAC esperado.")
    if any(value is not None and value < 32 for value in quality["rgb_psnr_db"]):
        raise ValueError("O PSNR de um quadro amostrado caiu abaixo de 32 dB.")


def check_gif(streams, clip, quality):
    video, = streams
    if (video["codec_name"], video["width"], video["height"]) != ("gif", clip.width, clip.height):
        raise ValueError("Dimensões ou codec incorretos no GIF.")
    if (quality["frames"] != clip.frames or quality["loop"] != 0
            or int(video["nb_read_frames"]) != clip.frames):
        raise ValueError("Quantidade de quadros ou repetição incorreta no GIF.")
    if quality["alpha_mask_differences"] or quality["visible_rgb_differences"]:
        raise ValueError("Diferença de cor ou transparência nos quadros do GIF.")
    if quality["max_cumulative_drift_ms"] > 20:
        raise ValueError("O atraso acumulado do GIF excede 20 ms.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ffmpeg", type=Path, required=True, help="FFmpeg do perfil do piloto")
    parser.add_argument("--reader", default="ffmpeg", help="FFmpeg independente para decodificar")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--time-binary", type=Path, help="GNU time para medir RSS do encoder")
    parser.add_argument("--with-4k", action="store_true")
    parser.add_argument("--test-only-encoder", action="store_true",
                        help="usa outro FFmpeg apenas para testes; nunca aprova redistribuição")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = args.ffmpeg.resolve()
    build = run(ffmpeg, "-version").decode("utf-8").splitlines()
    license_text = run(ffmpeg, "-L").decode("utf-8")
    profile_ok = all(flag in "\n".join(build) for flag in (
            "--disable-gpl", "--disable-nonfree", "--disable-version3")) and (
            "Lesser General Public" in license_text)
    if not profile_ok and not args.test_only_encoder:
        parser.error("Use o FFmpeg do perfil LGPL 2.1+ medido no piloto.")
    cases = [(".mp4", Clip(320, 180, 24, 48)), (".mp4", Clip(1280, 720, 30, 60)),
             (".mp4", Clip(1920, 1080, 60, 120)), (".gif", Clip(320, 180, 24, 48)),
             (".gif", Clip(640, 360, 30, 60))]
    if args.with_4k:
        cases.extend((".mp4", Clip(3840, 2160, fps, fps)) for fps in (24, 30, 60))
    rows = []
    for extension, clip in cases:
        name = f"{clip.width}x{clip.height}-{clip.fps}fps"
        target = output / (name + extension)
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            work = Path(tmp)
            if extension == ".mp4":
                wav = work / "audio.wav"
                write_audio(wav, clip.duration)
                runs = [encode(ffmpeg, args.time_binary, clip, target, wav, ffprobe=args.ffprobe)]
            else:
                palette = work / "palette.png"
                runs = [encode(ffmpeg, args.time_binary, clip, palette),
                        encode(ffmpeg, args.time_binary, clip, target, palette=palette, ffprobe=args.ffprobe)]
        info = metadata(args.ffprobe, target)
        if extension == ".mp4":
            quality = mp4_quality(args.reader, target, clip)
            check_mp4(info["streams"], clip, quality)
        else:
            quality = gif_quality(target, clip)
            check_gif(info["streams"], clip, quality)
        fields = ("codec_name", "codec_type", "width", "height", "pix_fmt",
                  "avg_frame_rate", "r_frame_rate", "nb_read_frames", "duration",
                  "sample_rate", "channels")
        streams = [{key: stream[key] for key in fields if key in stream}
                   for stream in info["streams"]]
        rows.append(dict(file=target.name, expected_fps=clip.fps, expected_frames=clip.frames,
                         bytes=target.stat().st_size, sha256=sha256(target.read_bytes()).hexdigest(),
                         encode_runs=runs, streams=streams, verification=quality))
        print(target.name, quality, flush=True)
    report = dict(encoder_build=build[:3], encoder_license=license_text,
                  profile_lgpl_flags_ok=profile_ok, test_only_encoder=args.test_only_encoder,
                  reader=run(args.reader, "-version").decode("utf-8").splitlines()[0],
                  cases=rows)
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
