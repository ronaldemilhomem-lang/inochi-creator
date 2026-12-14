import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p16"))
from lipsync import RATE, acoustic_track, make_track, read_audio, rhubarb_track


class LipSyncTests(unittest.TestCase):
    def test_silent_audio_preserves_fractional_last_frame(self):
        track = acoustic_track(np.zeros(481))
        self.assertEqual(track["mouthCues"], [
            {"start": 0, "end": 481 / RATE, "value": "X"},
        ])

    def test_detects_voiced_region_between_silences(self):
        time = np.arange(RATE // 4) / RATE
        voice = 0.2 * np.sin(2 * np.pi * 140 * time)
        track = acoustic_track(np.r_[np.zeros(1600), voice, np.zeros(1600)])
        cues = track["mouthCues"]
        self.assertEqual((cues[0]["value"], cues[-1]["value"]), ("X", "X"))
        self.assertTrue(any(cue["value"] != "X" for cue in cues[1:-1]))

    def test_manual_edit_preserves_coverage(self):
        cues = [{"start": 0, "end": 0.25, "value": "A"},
                {"start": 0.25, "end": 0.50, "value": "F"}]
        self.assertEqual(make_track("manual", 0.50, cues)["mouthCues"][0]["value"], "A")
        cues[1]["start"] = 0.35
        with self.assertRaisesRegex(ValueError, "contíguos"):
            make_track("manual", 0.50, cues)

    def test_rhubarb_rounding_preserves_interior_boundary(self):
        output = '{"mouthCues":[{"start":0,"end":0.2,"value":"X"},' \
                 '{"start":0.2,"end":0.43,"value":"D"}]}'
        with patch("lipsync.subprocess.run") as process:
            process.return_value.stdout = output
            cues = rhubarb_track(Path("rhubarb"), Path("test.wav"), 0.432)["mouthCues"]
            self.assertEqual(cues[0]["end"], 0.2)
            self.assertEqual(cues[1]["end"], 0.432)
            self.assertIn("phonetic", process.call_args.args[0])
            with self.assertRaisesRegex(ValueError, "diverge"):
                rhubarb_track(Path("rhubarb"), Path("test.wav"), 1.0)

    def test_rejects_wrong_sample_rate(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wrong.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                wav.writeframes(b"\0\0")
            with self.assertRaisesRegex(ValueError, "16 kHz"):
                read_audio(path)


if __name__ == "__main__":
    unittest.main()
