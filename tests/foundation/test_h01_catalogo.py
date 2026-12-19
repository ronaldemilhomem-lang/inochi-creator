"""H01 (rascunho): catálogo de parâmetros, ids na seção EXT e convenções."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g04_movimentos as g4  # noqa: E402
import h01_catalogo as m  # noqa: E402


class Catalogo(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_nome_japones_liga(self):
        mapa, _ = g4.mapear([{"nome": "顔の角度X", "faixas": [[-30, 30]]}])
        self.assertEqual(list(mapa), ["cabeca.angulo_x"])

    def test_mouth_shape_do_editor(self):
        mapa, _ = g4.mapear([{"nome": "Mouth #4\0", "faixas": [[-1, 1], [0, 1]]}])
        self.assertEqual(mapa["boca.forma"]["eixo"], 0)
        self.assertEqual(mapa["boca.abrir"]["eixo"], 1)

    def test_criar_par_2d(self):
        p = m.criar(("cabeca.angulo_x", "cabeca.angulo_y"), "inochi2d")
        self.assertEqual(p["nome"], "Head:: Yaw-Pitch")
        self.assertTrue(p["is_vec2"])
        self.assertEqual(p["padrao"], [0.0, 0.0])

    def test_par_inexistente(self):
        with self.assertRaises(ValueError):
            m.criar(("boca.abrir", "cabeca.angulo_x"))

    def test_secao_ilegivel_cai_no_nome(self):
        mapa, limpa, avisos = m.resolver([{"uuid": "a", "nome": "ParamAngleX", "faixas": [[-30, 30]]}], b"\xff")
        self.assertIn("cabeca.angulo_x", mapa)
        self.assertTrue(avisos)

    def test_olho_aberto_e_o_neutro(self):
        p = m.criar(("olho_esq.abrir",))
        self.assertEqual(p["padrao"], [1.0])



class ExtComUuidMisturado(unittest.TestCase):
    def test_uuid_inteiro_e_texto_juntos(self):
        import json as _j
        d = _j.loads(m.gravar_ext({3: [None, None], "novo-1": ["corpo.angulo_x", None]}).decode("utf-8"))
        self.assertEqual(set(d["ids"]), {"3", "novo-1"})


if __name__ == "__main__":
    unittest.main()
