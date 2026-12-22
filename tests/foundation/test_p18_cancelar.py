"""P18 (parte do Claude): a exportação corrigida e a avaliação do cancelamento, sem FFmpeg.
O teste com o FFmpeg do perfil do piloto fica no job cancelar-p18 do CI."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import p18_cancelar as c  # noqa: E402
import p18_exportar as e  # noqa: E402

CLIP = SimpleNamespace(width=64, height=36, fps=30, frames=10)


class Opcoes(unittest.TestCase):
    def test_saida_por_ultimo_e_progresso_antes(self):
        o = e.opcoes("ffmpeg", CLIP, Path("x.mp4"), audio="a.wav", progresso=Path("p.txt"))
        self.assertEqual(o[-1], "x.mp4")
        self.assertEqual(o[o.index("-progress") + 1], "p.txt")
        self.assertIn("mpeg4", o)
        g = e.opcoes("ffmpeg", CLIP, Path("x.gif"), palette="p.png")
        self.assertIn("rgba", g)
        with self.assertRaises(ValueError):
            e.opcoes("ffmpeg", CLIP, Path("x.avi"))

    def test_quadros_do_progresso(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "p.txt"
            p.write_text("frame=3\nprogress=continue\nframe=10\nprogress=end\n", encoding="utf-8")
            self.assertEqual(e.quadros_do_progresso(p), 10)
            self.assertIsNone(e.quadros_do_progresso(Path(td) / "nao"))


class Avaliacao(unittest.TestCase):
    def base(self, **k):
        d = {"modo": "cancelar", "destino_antes": "existia", "destino": "intacto", "sobras_na_pasta": [],
             "ffmpeg_vivo_depois": False, "avisou_erro": True, "ms_do_cancelamento_ate_voltar": 5.0,
             "quadros_pedidos": 300}
        d.update(k)
        return d

    def test_cancelamento_bom(self):
        self.assertTrue(c.avaliar(self.base())["ok"])

    def test_arquivo_curto_no_lugar_do_antigo(self):
        r = c.avaliar(self.base(modo="parar_de_mandar", destino="substituido", quadros_no_destino=120,
                                avisou_erro=False))
        self.assertFalse(r["ok"])
        self.assertIn("120 de 300", r["problemas"][0])
        self.assertIn("como se tivesse exportado", r["problemas"][1])

    def test_sobras_ffmpeg_vivo_e_demora(self):
        r = c.avaliar(self.base(sobras_na_pasta=["tmpx"], ffmpeg_vivo_depois=True, ms_do_cancelamento_ate_voltar=1500))
        self.assertEqual(len(r["problemas"]), 3)

    def test_sem_cancelar_exige_todos_os_quadros(self):
        ok = self.base(modo="sem_cancelar", destino="criado", quadros_no_destino=300, avisou_erro=False)
        self.assertTrue(c.avaliar(ok)["ok"])
        self.assertFalse(c.avaliar(dict(ok, quadros_no_destino=299))["ok"])


if __name__ == "__main__":
    unittest.main()
