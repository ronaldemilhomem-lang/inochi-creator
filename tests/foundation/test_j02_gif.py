"""J02 (rascunho): exportar GIF com paleta, repetição, transparência e limites."""
from fractions import Fraction
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import j02_gif as m  # noqa: E402


class Regras(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_60_qps_vira_50(self):
        p = m.validar("a.gif", 10, 10, "60", 600)
        self.assertEqual((p.fps, p.quadros), (Fraction(50), 500))

    def test_atrasos_sem_erro_acumulado(self):
        at = m.atrasos_cs(3000, Fraction(30))
        self.assertEqual(sum(at), 10000)
        self.assertEqual(set(at), {3, 4})

    def test_ler_gif_minimo(self):
        # GIF 1x1 com NETSCAPE (repetir 2) e um quadro com atraso de 5 cs e transparência
        g = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00" + b"\x00\x00\x00\xff\xff\xff"
             + b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x02\x00\x00"
             + b"\x21\xf9\x04\x01\x05\x00\x00\x00"
             + b"\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00" + b"\x3b")
        r = m.ler_gif(g)
        self.assertEqual((r["repeticao"], r["quadros"], r["atrasos_cs"], r["transparente"]), (2, 1, [5], [True]))

    @unittest.skipUnless(shutil.which("ffmpeg"), "sem FFmpeg no sistema")
    def test_exporta_de_verdade(self):
        with tempfile.TemporaryDirectory() as d:
            p = m.validar(Path(d) / "a.gif", 32, 24, "24", 6, repetir=2)
            r = m.exportar(shutil.which("ffmpeg"), p, m.cena(32, 24, 6))
            self.assertEqual((r["gif"]["quadros"], r["gif"]["repeticao"]), (6, 2))


if __name__ == "__main__":
    unittest.main()
