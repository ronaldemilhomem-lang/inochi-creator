"""F03 (rascunho): gravidade vetorial, vento e rajada no passo fixo; perdas no INP declaradas."""
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import f03_vento as m  # noqa: E402


class Conta(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_sem_vento_igual_a_replica(self):
        ref = json.loads(m.REFERENCIA.read_text(encoding="utf-8"))
        q = [tuple(x) for x in ref["quadros"]]
        o = m.passo_fixo(m.Pendulo(150, 0.5, m.Ambiente()), q)
        for a, b, qq in zip(o, ref["saida"], q):
            self.assertLess(abs(m.angulo(a, qq[1:]) - m.angulo(b, qq[1:])), 1e-3)

    def test_gravidade_inclinada_e_vento(self):
        self.assertAlmostEqual(m.assentar(120, 0.6, m.Ambiente(direcao_graus=-25)), 25.0, places=2)
        self.assertAlmostEqual(m.assentar(120, 0.6, m.Ambiente(vento=(-0.3, 0))), math.degrees(math.atan(0.3)), places=2)

    def test_gravidade_mais_fraca_balanca_mais_devagar(self):
        def periodo(esc):
            p = m.Pendulo(100, 0.0, m.Ambiente(gravidade=esc))
            p.bob = (-math.sin(0.1) * 100, math.cos(0.1) * 100)
            prev, cruz, t = p.th, [], 0.0
            for _ in range(int(4 / m.PASSO)):
                p.tick(m.PASSO)
                t += m.PASSO
                if prev > 0 >= p.th:
                    cruz.append(t)
                prev = p.th
            return cruz[1] - cruz[0]
        self.assertAlmostEqual(periodo(0.25) / periodo(1.0), 2.0, places=1)


class Rajada(unittest.TestCase):
    def test_deterministica_e_limitada(self):
        a = [m.rajada(t / 10, 5) for t in range(200)]
        self.assertEqual(a, [m.rajada(t / 10, 5) for t in range(200)])
        self.assertNotEqual(a, [m.rajada(t / 10, 6) for t in range(200)])
        self.assertTrue(all(-1 <= v <= 1 for v in a))

    def test_video_e_ao_vivo_iguais(self):
        amb = m.Ambiente(rajada=0.3, semente=7)
        q60, q120 = m.quadros(60, 4), m.quadros(120, 4)
        o60 = m.passo_fixo(m.Pendulo(200, 0.35, amb), q60)
        o120 = m.passo_fixo(m.Pendulo(200, 0.35, amb), q120)
        for k in range(len(q60)):
            self.assertLess(abs(m.angulo(o60[k]) - m.angulo(o120[2 * k])), 0.05)


class Inp(unittest.TestCase):
    def test_exato_sem_vento(self):
        r = m.plano_inp(m.Ambiente(gravidade=0.5))
        self.assertTrue(r["exato"])
        self.assertAlmostEqual(r["puppet.physics.gravity"], 4.9)

    def test_perdas_declaradas(self):
        r = m.plano_inp(m.Ambiente(direcao_graus=10, vento=(0.1, 0)))
        self.assertFalse(r["exato"])
        self.assertEqual(len(r["perdas"]), 2)
        self.assertEqual(len(m.plano_inp(m.Ambiente(rajada=0.2))["perdas"]), 1)


if __name__ == "__main__":
    unittest.main()
