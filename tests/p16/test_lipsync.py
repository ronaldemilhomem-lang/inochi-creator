import sys
import json
import subprocess
from types import SimpleNamespace
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p16"))
from lipsync import RATE, acoustic_track, improved_acoustic_track, make_track, read_audio, rhubarb_track, validate


class LipSyncTests(unittest.TestCase):
    def test_sample_contract(self):
        cases = json.loads(Path(__file__).with_name("sample_cases.json").read_text(encoding="utf-8"))
        for name, valid, start, end, duration in cases:
            with self.subTest(name=name):
                cues = [{"start": start, "end": end, "value": "X"}]
                if valid:
                    self.assertEqual(make_track("manual", duration, cues)["mouthCues"], cues)
                else:
                    with self.assertRaises(ValueError):
                        make_track("manual", duration, cues)

    def test_bad_track_structure(self):
        track = make_track("manual", 1, [{"start": 0, "end": 1, "value": "X"}])
        for bad in (None, [], dict(track, schema_version=True), dict(track, mouthCues=[None]),
                    dict(track, mouthCues=[{}]), dict(track, duration=10**400)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate(bad)

    def test_rhubarb_rejects_half_sample_without_retry(self):
        data = {"mouthCues": [{"start": 0, "end": 0.01003125, "value": "A"},
                              {"start": 0.01003125, "end": 1, "value": "X"}]}
        with patch("lipsync.subprocess.run", return_value=SimpleNamespace(stdout=json.dumps(data))) as run:
            with self.assertRaises(ValueError):
                rhubarb_track("rhubarb", "test.wav", 1)
            self.assertEqual(run.call_count, 1)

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

    def test_rhubarb_retries_malformed_json_once(self):
        valid = json.dumps({"mouthCues": [{"start": 0, "end": 1, "value": "A"}]})
        with patch("lipsync.subprocess.run", side_effect=[
            SimpleNamespace(stdout='{"mouthCues": ['),
            SimpleNamespace(stdout=valid),
        ]) as process:
            with self.assertWarns(RuntimeWarning):
                track = rhubarb_track("rhubarb", "test.wav", 1.0)
            self.assertEqual(track["rhubarb_retries"], 1)
            self.assertEqual(process.call_count, 2)
            self.assertEqual(track["mouthCues"][0]["value"], "A")

    def test_rhubarb_twice_invalid_json_fails(self):
        with patch("lipsync.subprocess.run", return_value=SimpleNamespace(stdout="{")) as process:
            with self.assertWarns(RuntimeWarning), self.assertRaisesRegex(ValueError, "duas tentativas"):
                rhubarb_track("rhubarb", "test.wav", 1.0)
            self.assertEqual(process.call_count, 2)

    def test_rhubarb_rejects_invalid_semantics_without_retry(self):
        invalid = [None, [], {}, {"mouthCues": []},
                   {"mouthCues": [{"start": False, "end": 1, "value": "A"}]},
                   {"mouthCues": [{"start": 0, "end": float("nan"), "value": "A"}]},
                   {"mouthCues": [{"start": 0, "end": 1, "value": "Z"}]},
                   {"mouthCues": [{"start": 0, "end": .9, "value": "A"}]},
                   {"mouthCues": [{"start": 0, "end": .2, "value": "A"},
                                  {"start": .3, "end": 1, "value": "X"}]}]
        for obj in invalid:
            with self.subTest(obj=obj), patch("lipsync.subprocess.run", return_value=SimpleNamespace(stdout=json.dumps(obj))) as process:
                with self.assertRaises(ValueError):
                    rhubarb_track("rhubarb", "test.wav", 1.0)
                self.assertEqual(process.call_count, 1)

    def test_rhubarb_process_failure_is_not_retried(self):
        with patch("lipsync.subprocess.run", side_effect=subprocess.CalledProcessError(1, "rhubarb")) as process:
            with self.assertRaises(subprocess.CalledProcessError):
                rhubarb_track("rhubarb", "test.wav", 1.0)
            self.assertEqual(process.call_count, 1)

    def test_bilabial_candidate_preserves_silence_and_duration(self):
        track = improved_acoustic_track(np.zeros(481))
        self.assertEqual(track["mouthCues"], [
            {"start": 0, "end": 481 / RATE, "value": "X"},
        ])
        self.assertEqual(track["method"], "energia-formantes+bilabial")

    def test_bilabial_candidate_closes_detected_regions(self):
        # Inject a controlled feature decision; validate integration and silence.
        with patch("p16_bilabial.quadros_fechados", return_value=np.array([True] * 6)):
            samples = np.zeros(960)
            original = make_track("energia-formantes", len(samples) / RATE, [
                {"start": 0, "end": 0.01, "value": "X"},
                {"start": 0.01, "end": 0.05, "value": "D"},
                {"start": 0.05, "end": 0.06, "value": "X"},
            ])
            with patch("lipsync.acoustic_track", return_value=original):
                candidate = improved_acoustic_track(samples)
            self.assertEqual([c["value"] for c in candidate["mouthCues"]], ["X", "A", "X"])
            self.assertEqual(candidate["duration"], original["duration"])
            self.assertEqual(original["mouthCues"][1]["value"], "D")

    def test_bilabial_candidate_detects_synthetic_low_frequency_valley(self):
        time = np.arange(RATE) / RATE
        signal = 0.22 * np.sin(2 * np.pi * 900 * time)
        signal[6400:7360] = 0.06 * np.sin(2 * np.pi * 140 * time[6400:7360])
        candidate = improved_acoustic_track(signal)
        closures = [c for c in candidate["mouthCues"] if c["value"] == "A"]
        self.assertTrue(closures)
        self.assertTrue(all(0.40 <= c["start"] < c["end"] <= 0.46 for c in closures))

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
