"""E04 (rascunho): guias do rosto e do corpo passam pelos marcos, somem atrás da cabeça e giram com a pose."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import e02_manequins as e2  # noqa: E402
import e03_controles as e3  # noqa: E402
import e04_guias as m  # noqa: E402

ADULTA = e2.PREDEFINICOES["adulto-feminino"]


def cena(cab=(0, 0, 0), crp=(0, 0, 0), enq="rosto", md=ADULTA):
    est = e3.novo()
    for e, v in zip(e3.EIXOS, cab):
        e3.definir(est, "cabeca", e, v)
    for e, v in zip(e3.EIXOS, crp):
        e3.definir(est, "corpo", e, v)
    return m.Cena(md, est, enquadramento=enq)


class PassaPelosMarcos(unittest.TestCase):
    def test_conferir_tres_manequins_varias_poses(self):
        self.assertEqual(m.conferir(), [])

    def test_neutro_centro_vertical_e_olhos_horizontais(self):
        c = cena()
        g = m.guias(c)
        xs = {round(x, 6) for t in g["centro"] for x, _ in t}
        self.assertEqual(xs, {256.0})
        ys = {round(y, 6) for t in g["olhos"] for _, y in t}
        self.assertEqual(len(ys), 1)
        (xe, ye), _ = m.marco_na_tela(c, "olho_e")
        self.assertGreater(xe, 256)  # esquerdo do personagem à direita da tela
        self.assertAlmostEqual(ye, ys.pop(), places=6)


class Pose(unittest.TestCase):
    def test_inclinar_gira_a_linha_dos_olhos_pelo_mesmo_angulo(self):
        for z in (-20, 10, 25):
            c = cena((0, 0, z))
            (x1, y1), _ = m.marco_na_tela(c, "olho_d")
            (x2, y2), _ = m.marco_na_tela(c, "olho_e")
            ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))  # y da tela para baixo
            self.assertAlmostEqual(ang, -z, places=6)  # topo para a direita = olhos descem à direita

    def test_virar_esconde_a_parte_de_tras(self):
        frente = sum(len(t) for t in m.guias(cena())["olhos"])
        virado = m.guias(cena((60, 0, 0)))["olhos"]
        self.assertLess(sum(len(t) for t in virado), frente + 3)
        # nariz para a direita da tela: a orelha esquerda (+X, à direita) vai para trás
        _, vis = m.marco_na_tela(cena((60, 0, 0)), "orelha_e")
        self.assertFalse(vis)
        _, vis = m.marco_na_tela(cena((60, 0, 0)), "orelha_d")
        self.assertTrue(vis)

    def test_corpo_gira_a_cabeca_junto(self):
        # inclinar 20° no pescoço ou 10° no pescoço + 10° no quadril: mesma inclinação, lugar diferente
        a = m.marco_na_tela(cena((0, 0, 20)), "nariz")[0]
        b = m.marco_na_tela(cena((0, 0, 10), (0, 0, 10)), "nariz")[0]
        self.assertGreater(abs(a[0] - b[0]), 1.0)
        c = cena((0, 0, 0), (0, 0, 0))
        d = cena((0, 0, 0), (0, 0, 0))
        self.assertEqual(m.guias(c), m.guias(d))


class Corpo(unittest.TestCase):
    def test_regua_de_cabecas(self):
        for nome, md in e2.PREDEFINICOES.items():
            c = cena(enq="corpo", md=md)
            r = m.guias(c)["regua_cabecas"]
            self.assertEqual(len(r), int(md["altura_cabecas"]) + 1, nome)
            ys = sorted(t[0][1] for t in r)
            passo = c.H * c.escala
            for a, b in zip(ys, ys[1:]):
                self.assertAlmostEqual(b - a, passo, places=6)

    def test_corpo_cabe_no_quadro(self):
        for md in e2.PREDEFINICOES.values():
            c = cena(enq="corpo", md=md)
            for t in m.guias(c)["centro_corpo"]:
                for _, y in t:
                    self.assertTrue(0 <= y <= c.altura)


class Entradas(unittest.TestCase):
    def test_grade_e_enquadramento_invalidos(self):
        with self.assertRaises(ValueError):
            m.guias(cena(), grade=1)
        with self.assertRaises(ValueError):
            m.guias(cena(), grade=40)
        with self.assertRaises(ValueError):
            m.Cena(ADULTA, enquadramento="pes")

    def test_filtrar_guias(self):
        self.assertEqual(set(m.guias(cena(), quais={"olhos", "boca"})), {"olhos", "boca"})


if __name__ == "__main__":
    unittest.main()
