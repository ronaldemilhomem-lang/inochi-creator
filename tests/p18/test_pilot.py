import sys
import tempfile
import unittest
from pathlib import Path
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p18"))
from pilot import Clip, SAMPLE_RATE, check_gif, draw_frame, encode, write_audio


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


if __name__ == "__main__":
    unittest.main()
