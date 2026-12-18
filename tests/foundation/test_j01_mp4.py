"""J01 (rascunho): exportar MP4 com fila, qps, tamanho, áudio e codec aprovado."""
from fractions import Fraction
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import j01_mp4 as m  # noqa: E402


class Regras(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_h264_recusado_com_motivo(self):
        with self.assertRaises(m.Recusado) as c:
            m.validar("x.mp4", 1920, 1080, "30", 10, "h264")
        self.assertIn("E02", str(c.exception))

    def test_2997_como_fracao(self):
        p = m.validar("x.mp4", 64, 64, "29.97", 10)
        self.assertEqual(p.fps, Fraction(30000, 1001))

    def test_wav_tem_a_duracao_exata(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "a.wav"
            n = m.gravar_wav(arq, 300, Fraction(30000, 1001), bipes_s=[1.0])
            with wave.open(str(arq)) as w:
                self.assertEqual(w.getnframes(), n)
            self.assertEqual(n, (300 * 48000 * 1001) // 30000)

    def test_linha_de_comando_sem_gpl(self):
        p = m.validar(Path("x.mp4"), 64, 64, "30", 10, audio="a.wav")
        cmd = m.linha_de_comando("ffmpeg", p, Path("t.mp4"), Path("p.txt"))
        self.assertIn("mpeg4", cmd)
        self.assertIn("aac", cmd)
        self.assertNotIn("-an", cmd)
        self.assertFalse(any("264" in c for c in cmd))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sem FFmpeg no sistema")
    def test_exporta_de_verdade(self):
        with tempfile.TemporaryDirectory() as d:
            p = m.validar(Path(d) / "a.mp4", 64, 48, "30", 15)
            r = m.exportar(shutil.which("ffmpeg"), p, m._gerador(64, 48, set()))
            self.assertEqual(r["quadros"], 15)
            self.assertTrue(p.destino.is_file())


if __name__ == "__main__":
    unittest.main()
