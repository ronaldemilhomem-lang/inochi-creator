"""G04 (rascunho): biblioteca de movimentos — clipes, busca e mapeamento de parâmetros."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g04_movimentos as m  # noqa: E402


class Movimentos(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_nomes_comuns_ligam(self):
        mapa, avisos = m.mapear([{"nome": "ParamAngleX", "faixas": [[-30, 30]]},
                                 {"nome": "ParamBodyAngleX", "faixas": [[-10, 10]]},
                                 {"nome": "Boca abrir", "faixas": [[0, 1]]}])
        self.assertEqual(mapa["cabeca.angulo_x"]["parametro"], "ParamAngleX")
        self.assertEqual(mapa["corpo.angulo_x"]["parametro"], "ParamBodyAngleX")
        self.assertIn("boca.abrir", mapa)
        self.assertEqual(avisos, [])

    def test_bipolar_com_padrao_fora_do_meio(self):
        lig = {"min": -45.0, "max": 45.0, "padrao": 5.0, "inverter": False}
        self.assertEqual(m.desnormalizar("cabeca.angulo_z", 0.0, lig), 5.0)
        self.assertEqual(m.desnormalizar("cabeca.angulo_z", 1.0, lig), 45.0)
        self.assertEqual(m.desnormalizar("cabeca.angulo_z", -1.0, lig), -45.0)

    def test_unipolar_invertido(self):
        lig = {"min": 0.0, "max": 1.0, "padrao": 0.0, "inverter": True}
        self.assertEqual(m.desnormalizar("boca.abrir", 1.0, lig), 0.0)

    def test_arquivo_sem_nome_e_erro(self):
        with self.assertRaises(ValueError):
            m.arquivo("!!!")

    def test_validar_pede_formato(self):
        self.assertEqual(m.validar({"formato": "outro"}), ["não é um movimento v1"])

    def test_transicao_vai_de_0_a_1_em_um_quarto(self):
        self.assertEqual(m.peso_transicao(0.0), 0.0)
        self.assertEqual(m.peso_transicao(0.25), 1.0)
        self.assertAlmostEqual(m.peso_transicao(0.125), 0.5)


if __name__ == "__main__":
    unittest.main()
