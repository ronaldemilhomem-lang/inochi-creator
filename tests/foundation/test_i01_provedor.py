"""I01 (rascunho): provedor substituível e protocolo documentado."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import i01_provedor as m  # noqa: E402


class Provedor(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_nomes_dos_apps(self):
        for n in ("EyeBlinkLeft", "eyeBlinkLeft", "eyeBlink_L", "ftEyeBlinkLeft"):
            self.assertEqual(m.canonico(n)[0], "eyeBlinkLeft", n)
        self.assertEqual(m.canonico("mouthLeft")[0], "mouthLeft")
        self.assertIsNone(m.canonico("ftA")[0])
        self.assertIsNone(m.canonico("Inventado")[0])

    def test_ausente_nao_vira_zero(self):
        a = m.normalizar(0.0, {"jawOpen": 0.3})
        self.assertNotIn("eyeBlinkLeft", a["canais"])
        self.assertNotIn("olho_esq.abrir", m.para_catalogo(a))

    def test_nan_nao_passa(self):
        a = m.de_ifm("jawOpen-nan|eyeBlink_L-50|", 0.0)
        self.assertEqual(a["canais"], {"eyeBlinkLeft": 0.5})
        self.assertEqual(a["descartes"]["nao_finito"], 1)

    def test_cabeca_em_graus_dos_dois_lados(self):
        """o bug do editor: radianos presos em 0..1 só deixam um lado."""
        for giro in (-25.0, 25.0):
            q = m._quat((giro, 0.0, 0.0))
            a = m.de_facetrack({}, {"Head": q}, 0.0)
            self.assertAlmostEqual(a["canais"]["cabeca.giro"], giro, places=6)
            v = m.para_catalogo(a, espelhar=False)["cabeca.angulo_x"]
            self.assertAlmostEqual(v, giro / 30, places=6)

    def test_espelho(self):
        a = m.normalizar(0.0, {"eyeBlinkLeft": 1.0, "eyeBlinkRight": 0.0}, {"giro": 15.0})
        e = m.para_catalogo(a, espelhar=True)
        s = m.para_catalogo(a, espelhar=False)
        self.assertEqual((e["olho_dir.abrir"], e["olho_esq.abrir"]), (0.0, 1.0))
        self.assertEqual((s["olho_esq.abrir"], s["olho_dir.abrir"]), (0.0, 1.0))
        self.assertEqual(e["cabeca.angulo_x"], -s["cabeca.angulo_x"])

    def test_rosto_nao_encontrado_e_perdido(self):
        a = m.de_vts({"FaceFound": False, "BlendShapes": []}, 0.0)
        self.assertEqual(a["estado"], "perdido")

    def test_gerente_aguenta_provedor_quebrado(self):
        g = m.Gerente()
        g.trocar("quebrado")
        for k in range(5):
            self.assertEqual(g.quadro(k / 30)["estado"], "perdido")
        self.assertEqual(g.falhas, 5)

    def test_todo_provedor_documentado_esta_registrado(self):
        for nome in m.protocolo()["provedores"]:
            self.assertIn(nome, m.disponiveis())
            self.assertIsNone(m.criar(nome).ler(0.0))

    def test_amostra_valida_pelo_protocolo(self):
        a = m.normalizar(0.0, {f: 0.5 for f in m.FORMAS}, {"giro": 1.0, "aceno": 2.0, "inclinacao": 3.0})
        self.assertEqual(m.validar_amostra(a), [])
        a["canais"]["jawOpen"] = math.nan
        self.assertTrue(m.validar_amostra(a))


if __name__ == "__main__":
    unittest.main()
