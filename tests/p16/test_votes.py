import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/p16"))
import votes


class VoteTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name) / "votos"
        self.data = {"corpus": "real", "acoustic_candidate": "bilabial",
                     "samples": [{"id": x, "voice": x.split("-")[0]} for x in votes.CLIPS]}
        votes.templates(self.data, self.folder)
        self.files = sorted(self.folder.glob("*.csv"))
        for path in self.files:
            with path.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            for row in rows[1:]:
                number = int(row[1].split("-")[1])
                acoustic = row[2] == ("A" if number % 2 else "B")
                row[3] = str(int(number <= 16 and (acoustic or row[0] != "1" or row[1] != "voz1-01")))
            self.write(path, rows)

    def write(self, path, rows):
        with path.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(rows)

    def test_threshold_and_alternation(self):
        result = votes.tally(self.data, self.files)["metodos"]
        self.assertEqual(result["bilabial"]["coerentes"], 96)
        self.assertTrue(result["bilabial"]["atingiu_80_porcento"])
        self.assertEqual(result["rhubarb"]["coerentes"], 95)
        self.assertFalse(result["rhubarb"]["atingiu_80_porcento"])

    def test_mixed_sessions_and_synthetic_rejected(self):
        for change in ({"acoustic_candidate": "baseline"}, {"corpus": "synthetic"},
                       {"samples": self.data["samples"][::-1]}):
            with self.assertRaises(ValueError):
                votes.tally({**self.data, **change}, self.files)

    def test_invalid_missing_and_duplicate(self):
        path = self.files[0]
        with path.open(newline="") as f:
            rows = list(csv.reader(f))
        for bad in (rows[:-1], rows + [rows[1]], rows[:-1] + [rows[-1][:3] + ["2"] + rows[-1][4:]]):
            self.write(path, bad)
            with self.assertRaises(ValueError):
                votes.tally(self.data, self.files)

    def test_preparation_does_not_erase_votes(self):
        with self.assertRaises(FileExistsError):
            votes.templates(self.data, self.folder)
        self.assertEqual(votes.tally(self.data, self.files)["votos"], 240)
