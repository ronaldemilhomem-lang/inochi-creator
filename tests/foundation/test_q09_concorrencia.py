"""Q09: os contratos de concorrência (Fila J01, Supervisor I06, Gerente I01) sob linhas de verdade."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import i01_provedor as i1  # noqa: E402
import q09_concorrencia as q09  # noqa: E402


class Concorrencia(unittest.TestCase):
    def test_rodada_curta_sem_erros(self):
        rel = q09.rodar(rodadas=4)
        self.assertEqual(rel["erros"], [])
        self.assertGreater(rel["resumo"]["gerente_quadros"], 1000)

    def test_eventos_do_gerente_tem_limite(self):
        g = i1.Gerente()
        for k in range(1000):
            g.eventos.append(str(k))
        self.assertEqual(len(g.eventos), i1.Gerente.EVENTOS_MAX)
        self.assertEqual(g.eventos[-1], "999")


if __name__ == "__main__":
    unittest.main()
