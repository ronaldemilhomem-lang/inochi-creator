"""E03 (rascunho): convenção X/Y/Z, limites, reset, parâmetros e persistência."""
import math
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import e03_controles as m  # noqa: E402


def perto(a, b, tol=1e-9):
    return max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(3)) <= tol


class Convencao(unittest.TestCase):
    def test_bate_com_p10_e_p11(self):
        self.assertEqual(m.conferir(), [])

    def test_ida_e_volta_aleatoria(self):
        rnd = random.Random(3)
        for _ in range(500):
            x, y, z = rnd.uniform(-179, 179), rnd.uniform(-89, 89), rnd.uniform(-179, 179)
            a = m.angulos(m.matriz(x, y, z))
            self.assertTrue(perto(m.matriz(*a), m.matriz(x, y, z), 1e-9))
            self.assertAlmostEqual(a[1], y, places=7)

    def test_trava_em_y_90(self):
        for x, z in ((30, 20), (-50, 10), (0, 0)):
            r = m.matriz(x, 90, z)
            a = m.angulos(r)
            self.assertEqual(a[2], 0.0)
            self.assertAlmostEqual(a[1], 90.0)
            self.assertTrue(perto(m.matriz(*a), r, 1e-9))

    def test_eixo_puro_gira_so_no_seu_plano(self):
        r = m.matriz(30, 0, 0)
        self.assertEqual(m.aplicar(r, (0, 1, 0)), (0.0, 1.0, 0.0))  # virar não mexe no topo


class Limites(unittest.TestCase):
    def setUp(self):
        self.e = m.novo()

    def test_fora_do_limite_prende_e_avisa(self):
        av = m.definir(self.e, "cabeca", "x", 75)
        self.assertEqual(self.e["valores"]["cabeca"]["x"], 60.0)
        self.assertTrue(av and "preso" in av[0])
        self.assertEqual(m.definir(self.e, "cabeca", "x", 10), [])

    def test_limite_novo_dentro_do_teto(self):
        m.definir(self.e, "cabeca", "x", 50)
        av = m.definir_limite(self.e, "cabeca", "x", -40, 40)
        self.assertEqual(self.e["valores"]["cabeca"]["x"], 40.0)
        self.assertTrue(av)
        with self.assertRaisesRegex(ValueError, "teto"):
            m.definir_limite(self.e, "cabeca", "x", -100, 40)
        with self.assertRaisesRegex(ValueError, "inválido"):
            m.definir_limite(self.e, "cabeca", "y", 10, -10)
        with self.assertRaises(ValueError):
            m.definir(self.e, "cabeca", "z", float("nan"))

    def test_passo_do_teclado(self):
        m.passo(self.e, "corpo", "z", +1)
        m.passo(self.e, "corpo", "z", +1, shift=True)
        self.assertEqual(self.e["valores"]["corpo"]["z"], 6.0)
        for _ in range(20):
            m.passo(self.e, "corpo", "z", +1, shift=True)
        self.assertEqual(self.e["valores"]["corpo"]["z"], 15.0)


class Reset(unittest.TestCase):
    def test_reset_eixo_grupo_tudo(self):
        e = m.novo()
        for g in m.GRUPOS:
            for x in m.EIXOS:
                m.definir(e, g, x, 10)
        m.definir_limite(e, "cabeca", "x", -20, 20)
        m.reset(e, "cabeca", "x")
        self.assertEqual(e["valores"]["cabeca"]["x"], 0.0)
        self.assertEqual(e["valores"]["cabeca"]["y"], 10.0)
        m.reset(e, "corpo")
        self.assertEqual(set(e["valores"]["corpo"].values()), {0.0})
        self.assertEqual(e["valores"]["cabeca"]["z"], 10.0)
        m.reset(e)
        self.assertEqual(e["valores"], m.novo()["valores"])
        self.assertEqual(e["limites"]["cabeca"]["x"], [-20.0, 20.0])  # reset não mexe em limite
        m.reset_limites(e)
        self.assertEqual(e["limites"], m.PADRAO)
        self.assertTrue(perto(m.cabeca_no_mundo(e), m.matriz(0, 0, 0)))

    def test_cabeca_relativa_ao_corpo(self):
        e = m.novo()
        m.definir(e, "corpo", "x", 20)
        m.definir(e, "cabeca", "x", 15)
        self.assertTrue(perto(m.cabeca_no_mundo(e), m.matriz(35, 0, 0)))
        m.reset(e, "corpo")
        self.assertTrue(perto(m.cabeca_no_mundo(e), m.matriz(15, 0, 0)))


class Parametros(unittest.TestCase):
    def test_limite_vira_extremo_e_volta(self):
        e = m.novo()
        m.definir_limite(e, "cabeca", "y", -20, 30)
        for ang in (-20, -10, 0, 15, 30):
            m.definir(e, "cabeca", "y", ang)
            p = m.para_parametro(e, "cabeca", "y", (-30, 30))
            m.de_parametro(e, "cabeca", "y", p, (-30, 30))
            self.assertAlmostEqual(e["valores"]["cabeca"]["y"], ang)
        m.definir(e, "cabeca", "y", 30)
        self.assertAlmostEqual(m.para_parametro(e, "cabeca", "y"), 1.0)
        m.definir(e, "cabeca", "y", -20)
        self.assertAlmostEqual(m.para_parametro(e, "cabeca", "y"), -1.0)
        self.assertEqual(m.PARAMETRO[("cabeca", "x")], "cabeca.angulo_x")

    def test_parametro_fora_da_faixa_prende(self):
        e = m.novo()
        self.assertTrue(m.de_parametro(e, "cabeca", "x", 1.5))
        self.assertEqual(e["valores"]["cabeca"]["x"], 60.0)


class Persistencia(unittest.TestCase):
    def test_ida_e_volta(self):
        e = m.novo()
        m.definir_limite(e, "corpo", "x", -10, 25)
        m.definir(e, "corpo", "x", 12.5)
        texto = m.salvar(e)
        e2, av = m.carregar(texto)
        self.assertEqual(av, [])
        self.assertEqual(m.salvar(e2), texto)

    def test_arquivo_com_valor_fora_avisa(self):
        e = m.novo()
        e["valores"]["cabeca"]["z"] = 80.0
        e2, av = m.carregar(m.salvar(e))
        self.assertEqual(e2["valores"]["cabeca"]["z"], 30.0)
        self.assertTrue(av)
        e["versao"] = 7
        with self.assertRaisesRegex(ValueError, "versão"):
            m.carregar(m.salvar(e))


if __name__ == "__main__":
    unittest.main()
