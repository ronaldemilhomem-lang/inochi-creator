"""E06 (rascunho): L05 (30°/20°/30° -> -1..1), ligação por nome, volta e rastreamento."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import e03_controles as e3  # noqa: E402
import e06_sincronizar as m  # noqa: E402

LIG, AVISOS = m.ligar(m.MODELO_EXEMPLO)


def est_com(**kw):
    e = e3.novo()
    for chave, v in kw.items():
        g, x = chave.split("_")
        e3.definir(e, g, x, v)
    return e


class L05(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_aceite_30_graus_da_exatamente_1(self):
        vals, av = m.para_modelo(est_com(cabeca_x=30), LIG)
        self.assertEqual(vals["Head:: Yaw-Pitch"][0], 1.0)
        self.assertEqual(av, [])

    def test_meio_caminho_e_saturacao(self):
        vals, _ = m.para_modelo(est_com(cabeca_y=-10), LIG)
        self.assertAlmostEqual(vals["Head:: Yaw-Pitch"][1], -0.5)
        vals, av = m.para_modelo(est_com(cabeca_x=50), LIG)
        self.assertEqual(vals["Head:: Yaw-Pitch"][0], 1.0)
        self.assertTrue(av and "extremo" in av[0])

    def test_escala_configuravel_com_faixa(self):
        vals, _ = m.para_modelo(est_com(cabeca_x=15), LIG, {"x": 15})
        self.assertEqual(vals["Head:: Yaw-Pitch"][0], 1.0)
        with self.assertRaises(ValueError):
            m.para_modelo(est_com(), LIG, {"x": 1})
        with self.assertRaises(ValueError):
            m.validar_escala({"z": float("nan")})

    def test_faixa_do_parametro_do_modelo(self):
        vals, _ = m.para_modelo(est_com(corpo_x=15), LIG)
        self.assertAlmostEqual(vals["Body:: Yaw"][0], 5.0)  # 15/30 = 0,5 -> metade de [-10, 10]


class Ligar(unittest.TestCase):
    def test_exemplo(self):
        self.assertEqual(LIG[("cabeca", "x")]["parametro"], "Head:: Yaw-Pitch")
        self.assertEqual(LIG[("cabeca", "y")]["componente"], 1)
        self.assertEqual(LIG[("cabeca", "z")]["parametro"], "Head:: Roll")
        self.assertEqual(LIG[("corpo", "x")]["parametro"], "Body:: Yaw")
        self.assertNotIn("Eye:: Left:: Blink", {v["parametro"] for v in LIG.values()})

    def test_conflito_nao_liga_nenhum(self):
        lig, av = m.ligar([{"nome": "ParamAngleX", "faixas": [[-30, 30]]},
                           {"nome": "Head Yaw", "faixas": [[-1, 1]]}])
        self.assertNotIn(("cabeca", "x"), lig)
        self.assertTrue(any("2 candidatos" in a for a in av))

    def test_eixo_faltando_e_aviso(self):
        lig, av = m.ligar([{"nome": "ParamAngleX", "faixas": [[-30, 30]]}])
        self.assertIn(("cabeca", "x"), lig)
        self.assertTrue(any("cabeca.z" in a for a in av))

    def test_yaw_pitch_1d_nao_liga(self):
        lig, av = m.ligar([{"nome": "Head:: Yaw-Pitch", "faixas": [[-1, 1]]}])
        self.assertNotIn(("cabeca", "x"), lig)
        self.assertTrue(any("1 eixo" in a for a in av))

    def test_estilo_live2d_e_japones(self):
        lig, _ = m.ligar([{"nome": "ParamAngleX", "faixas": [[-30, 30]]},
                          {"nome": "角度 Y", "faixas": [[-30, 30]]},
                          {"nome": "ParamBodyAngleZ", "faixas": [[-10, 10]]}])
        self.assertIn(("cabeca", "x"), lig)
        self.assertIn(("cabeca", "y"), lig)
        self.assertIn(("corpo", "z"), lig)


class Volta(unittest.TestCase):
    def test_parametro_mexe_na_referencia_e_prende(self):
        e = e3.novo()
        m.do_modelo(e, LIG, {"Head:: Yaw-Pitch": [0.5, -1.0]})
        self.assertAlmostEqual(e["valores"]["cabeca"]["x"], 15.0)
        self.assertAlmostEqual(e["valores"]["cabeca"]["y"], -20.0)
        e3.definir_limite(e, "cabeca", "x", -10, 10)
        av = m.do_modelo(e, LIG, {"Head:: Yaw-Pitch": [1.0, 0.0]})
        self.assertEqual(e["valores"]["cabeca"]["x"], 10.0)
        self.assertTrue(av)

    def test_inverter(self):
        lig = {k: dict(v) for k, v in LIG.items()}
        lig[("cabeca", "x")]["inverter"] = True
        vals, _ = m.para_modelo(est_com(cabeca_x=30), lig)
        self.assertEqual(vals["Head:: Yaw-Pitch"][0], -1.0)
        e = e3.novo()
        m.do_modelo(e, lig, vals)
        self.assertAlmostEqual(e["valores"]["cabeca"]["x"], 30.0)

    def test_duas_voltas_param_estavel(self):
        e = est_com(cabeca_x=7, cabeca_y=3, cabeca_z=-11, corpo_x=4)
        v1, _ = m.para_modelo(e, LIG)
        for _ in range(3):
            m.do_modelo(e, LIG, v1)
            v2, _ = m.para_modelo(e, LIG)
            self.assertEqual(v1, v2)


class Rastreamento(unittest.TestCase):
    def test_cabeca_relativa_ao_corpo(self):
        corpo = e3.matriz(10, 0, 5)
        cab_rel = e3.matriz(20, -8, 3)
        e = e3.novo()
        self.assertEqual(m.de_rastreamento(e, e3.mul(corpo, cab_rel), corpo), [])
        for x, v in zip(e3.EIXOS, (20, -8, 3)):
            self.assertAlmostEqual(e["valores"]["cabeca"][x], v, places=9)
        for x, v in zip(e3.EIXOS, (10, 0, 5)):
            self.assertAlmostEqual(e["valores"]["corpo"][x], v, places=9)


if __name__ == "__main__":
    unittest.main()
