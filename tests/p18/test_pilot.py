import sys
import os
import shutil
import subprocess
from threading import Event, Timer
from time import monotonic
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p18"))
from pilot import Clip, ExportCancelled, SAMPLE_RATE, check_gif, draw_frame, encode, metadata, write_audio


class ExportPilotTests(unittest.TestCase):
    def test_rgba_fixture_uses_both_sides_of_gif_alpha_threshold(self):
        clip = Clip(320, 180, 24, 48)
        frame = np.asarray(draw_frame(clip, 0))
        self.assertEqual(set(np.unique(frame[..., 3])), {0, 96, 172, 255})
        self.assertEqual(draw_frame(clip, 0, flatten=True).mode, "RGB")

    def test_audio_reference_has_exact_length_and_silent_margins(self):
        clip = Clip(320, 180, 30, 60)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.wav"
            write_audio(path, clip.duration)
            with wave.open(str(path), "rb") as wav:
                self.assertEqual(wav.getnframes(), 2 * SAMPLE_RATE)
                samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        margin = SAMPLE_RATE // 10
        self.assertFalse(samples[:margin].any())
        self.assertFalse(samples[-margin:].any())
        self.assertTrue(samples[margin:-margin].any())

    def test_failed_encoder_leaves_existing_destination_intact(self):
        clip = Clip(320, 180, 24, 48)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "existing.mp4"
            output.write_bytes(b"existing")
            # The Python interpreter rejects the flags passed to the encoder.
            with self.assertRaisesRegex(RuntimeError, "FFmpeg"):
                encode(sys.executable, None, clip, output, audio=Path("unused.wav"))
            self.assertEqual(output.read_bytes(), b"existing")
            self.assertEqual(list(output.parent.iterdir()), [output])

    def test_gif_validation_rejects_stale_pixels_from_previous_frames(self):
        clip = Clip(320, 180, 24, 48)
        streams = [dict(codec_name="gif", width=320, height=180, nb_read_frames="48")]
        quality = dict(frames=48, loop=0, alpha_mask_differences=1,
                       visible_rgb_differences=0, max_cumulative_drift_ms=5)
        with self.assertRaisesRegex(ValueError, "transparência"):
            check_gif(streams, clip, quality)


    def test_invalid_dimensions_and_empty_clip_rejected(self):
        for args in ((0, 180, 24, 48), (320, 180, 0, 48), (320, 180, 24, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                Clip(*args)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "pares"):
                encode(sys.executable, None, Clip(321, 180, 24, 48),
                       Path(directory) / "odd.mp4")

    def test_already_cancelled_does_not_start_encoder(self):
        cancel = Event()
        cancel.set()
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "old.gif"
            target.write_bytes(b"old")
            with patch("pilot.subprocess.Popen") as popen:
                with self.assertRaises(ExportCancelled):
                    encode(sys.executable, None, Clip(320, 180, 24, 48), target,
                           cancel=cancel)
                popen.assert_not_called()
            self.assertEqual(target.read_bytes(), b"old")

    def test_cancel_unblocks_pipe_when_encoder_stops_reading(self):
        # Child deliberately does not read stdin, so a full raw frame blocks writing.
        cancel = Event()
        real_popen = subprocess.Popen
        children = []

        def blocked(_args, **kwargs):
            child = real_popen([sys.executable, "-c", "import time; time.sleep(20)"], **kwargs)
            children.append(child)
            return child

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.mp4"
            output.write_bytes(b"previous")
            timer = Timer(0.2, cancel.set)
            timer.start()
            start = monotonic()
            try:
                with patch("pilot.subprocess.Popen", side_effect=blocked):
                    with self.assertRaises(ExportCancelled):
                        encode(sys.executable, None, Clip(640, 360, 30, 300), output,
                               cancel=cancel)
            finally:
                timer.cancel()
                timer.join()
            self.assertLess(monotonic() - start, 5)
            self.assertTrue(children)
            self.assertIsNotNone(children[0].poll())
            self.assertEqual(output.read_bytes(), b"previous")
            self.assertEqual(list(output.parent.iterdir()), [output])

    @unittest.skipUnless(os.getenv("P18_FFMPEG") or shutil.which("ffmpeg"),
                         "FFmpeg não encontrado")
    def test_real_cancel_preserves_mp4_and_gif_and_removes_temporary_files(self):
        ffmpeg = os.getenv("P18_FFMPEG") or shutil.which("ffmpeg")
        clip = Clip(320, 180, 24, 48)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            palette = root / "palette.png"
            encode(ffmpeg, None, clip, palette)
            for suffix in (".mp4", ".gif", ".png"):
                for after in (3, clip.frames):
                    with self.subTest(mode=suffix, after=after):
                        out = root / ("existing" + suffix)
                        out.write_bytes(b"previous")
                        cancel = Event()

                        def progress(count, total):
                            if count >= after:
                                cancel.set()

                        with self.assertRaises(ExportCancelled):
                            encode(ffmpeg, None, clip, out, palette=palette,
                                   cancel=cancel, progress=progress)
                        self.assertEqual(out.read_bytes(), b"previous")
                        self.assertEqual(set(root.iterdir()), {palette, out})
                        out.unlink()


    @unittest.skipUnless((os.getenv("P18_FFMPEG") or shutil.which("ffmpeg"))
                         and shutil.which("ffprobe"), "FFmpeg/FFprobe não encontrado")
    def test_mp4_without_audio(self):
        ffmpeg = os.getenv("P18_FFMPEG") or shutil.which("ffmpeg")
        clip = Clip(160, 90, 30, 30)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "silent.mp4"
            encode(ffmpeg, None, clip, target)
            info = metadata("ffprobe", target)
            video, = info["streams"]
            self.assertEqual(video["codec_type"], "video")
            self.assertEqual(int(video["nb_read_frames"]), clip.frames)
            self.assertAlmostEqual(float(video["duration"]), 1.0)


    def test_short_or_incomplete_report_never_publishes_output(self):
        real = subprocess.Popen
        clip = Clip(32, 32, 24, 3)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for suffix in (".mp4", ".gif", ".png"):
                for exists in (False, True):
                    for report in ("frame=0\nprogress=end", "frame=3\nprogress=continue",
                                   "frame=3\nprogress=continue\nprogress=end", ""):
                        with self.subTest(suffix=suffix, exists=exists, report=report):
                            target = root / ("teste" + suffix)
                            if exists:
                                target.write_bytes(b"previous")

                            def short(args, **kwargs):
                                code = ("import pathlib,sys; sys.stdin.buffer.read(); "
                                        "pathlib.Path(sys.argv[1]).write_bytes(b'short'); "
                                        "print(sys.argv[2])")
                                return real([sys.executable, "-c", code, args[-1], report], **kwargs)

                            with patch("pilot.subprocess.Popen", side_effect=short):
                                with self.assertRaisesRegex(RuntimeError, "quadros"):
                                    encode("fake", None, clip, target)
                            self.assertEqual(list(root.iterdir()), [target] if exists else [])
                            if exists:
                                self.assertEqual(target.read_bytes(), b"previous")
                                target.unlink()

    @unittest.skipUnless(shutil.which("ffprobe"), "requer FFprobe")
    def test_success_report_with_corrupt_file_never_publishes(self):
        real = subprocess.Popen
        clip = Clip(32, 32, 24, 3)

        def fake_encoder(args, **kwargs):
            if args[0] != "fake":
                return real(args, **kwargs)
            code = ("import pathlib,sys; sys.stdin.buffer.read(); "
                    "pathlib.Path(sys.argv[1]).write_bytes(b'corrupt'); "
                    "print('frame='+sys.argv[2]+'\\nprogress=end')")
            frames = 1 if args[-1].endswith(".png") else clip.frames
            return real([sys.executable, "-c", code, args[-1], str(frames)], **kwargs)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for suffix in (".mp4", ".gif", ".png"):
                for exists in (False, True):
                    with self.subTest(suffix=suffix, exists=exists):
                        target = root / ("result" + suffix)
                        if exists:
                            target.write_bytes(b"previous")
                        with patch("pilot.subprocess.Popen", side_effect=fake_encoder):
                            with self.assertRaisesRegex(RuntimeError, "Validação"):
                                encode("fake", None, clip, target)
                        self.assertEqual(list(root.iterdir()), [target] if exists else [])
                        if exists:
                            self.assertEqual(target.read_bytes(), b"previous")
                            target.unlink()

    @unittest.skipUnless((os.getenv("P18_FFMPEG") or shutil.which("ffmpeg"))
                         and shutil.which("ffprobe"), "requer FFmpeg/FFprobe")
    def test_valid_but_wrong_media_is_rejected(self):
        binary = os.getenv("P18_FFMPEG") or shutil.which("ffmpeg")
        real = subprocess.Popen
        clip = Clip(160, 90, 24, 24)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrong = root / "wrong.mp4"
            encode(binary, None, Clip(80, 90, 24, 24), wrong)
            target = root / "result.mp4"
            target.write_bytes(b"previous")

            def fake_encoder(args, **kwargs):
                if args[0] != "fake":
                    return real(args, **kwargs)
                code = ("import shutil,sys; sys.stdin.buffer.read(); "
                        "shutil.copyfile(sys.argv[1],sys.argv[2]); "
                        "print('frame=24\\nprogress=end')")
                return real([sys.executable, "-c", code, str(wrong), args[-1]], **kwargs)

            with patch("pilot.subprocess.Popen", side_effect=fake_encoder):
                with self.assertRaisesRegex(RuntimeError, "dimensões"):
                    encode("fake", None, clip, target)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual(set(root.iterdir()), {wrong, target})

    @unittest.skipUnless((os.getenv("P18_FFMPEG") or shutil.which("ffmpeg"))
                         and shutil.which("ffprobe"), "requer FFmpeg/FFprobe")
    def test_cancel_during_staged_validation_prevents_publication(self):
        binary = os.getenv("P18_FFMPEG") or shutil.which("ffmpeg")
        real = subprocess.Popen
        cancel = Event()
        probes = []

        def blocked_probe(args, **kwargs):
            if args[0] == binary:
                return real(args, **kwargs)
            child = real([sys.executable, "-c", "import time; time.sleep(20)"], **kwargs)
            probes.append(child)
            cancel.set()
            return child

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "result.mp4"
            target.write_bytes(b"previous")
            start = monotonic()
            with patch("pilot.subprocess.Popen", side_effect=blocked_probe):
                with self.assertRaises(ExportCancelled):
                    encode(binary, None, Clip(160, 90, 24, 24), target, cancel=cancel)
            self.assertTrue(probes)
            self.assertIsNotNone(probes[0].poll())
            self.assertLess(monotonic() - start, 10)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual(list(target.parent.iterdir()), [target])

    @unittest.skipUnless(os.getenv("P18_FFMPEG") or shutil.which("ffmpeg"), "requer FFmpeg")
    def test_real_short_input_preserves_destination(self):
        binary = os.getenv("P18_FFMPEG") or shutil.which("ffmpeg")
        clip = Clip(160, 90, 24, 12)
        class EmptyFrame:
            size = (160, 90)
            mode = "RGB"
            def tobytes(self):
                return b""

        def factory(c, i, flatten):
            return draw_frame(c, i, flatten) if i < 6 else EmptyFrame()

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "original.mp4"
            target.write_bytes(b"previous")
            with self.assertRaisesRegex(RuntimeError, "incompleto"):
                encode(binary, None, clip, target, frame_factory=factory)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertEqual(list(target.parent.iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
