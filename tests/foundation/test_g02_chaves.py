"""G02 (rascunho): edição múltipla, copiar, colar e desfazer de quadros-chave."""
from fractions import Fraction
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import g01_linha_tempo as g1  # noqa: E402
import g02_chaves as m  # noqa: E402

TQ = g1.tiques_por_quadro(Fraction(60))


class Chaves(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_mover_e_desfazer_e_uma_acao(self):
        an = m.exemplo()
        antes = an.estado()
        nova = an.mover({("Cabeca X.X", 0), ("Olho.X", TQ)}, 5 * TQ)
        self.assertEqual(nova, {("Cabeca X.X", 5 * TQ), ("Olho.X", 6 * TQ)})
        self.assertEqual(len(an.historico.feitas), 1)
        an.desfazer()
        self.assertEqual(an.estado(), antes)

    def test_escalar_em_volta_do_pivo(self):
        an = m.exemplo()
        an.escalar({("Cabeca X.X", 30 * TQ), ("Cabeca X.X", 60 * TQ)}, Fraction(4, 3), 0)
        ts = [c.tique // TQ for c in an.trilhas["Cabeca X.X"].chaves]
        self.assertTrue({40, 80} <= set(ts))
        self.assertFalse({30, 60} & set(ts))
        with self.assertRaises(m.Recusado):  # 120 iria para 90, onde já há chave
            an.escalar({("Cabeca X.X", 0), ("Cabeca X.X", 120 * TQ)}, Fraction(3, 4), 0)

    def test_valor_preso_na_faixa_conta(self):
        an = m.exemplo()
        presas = an.valor({("Olho.X", TQ)}, definir=3.0)
        self.assertEqual(presas, 1)
        self.assertEqual(an.trilhas["Olho.X"].em(TQ).valor, 1.0)

    def test_inserir_troca_valor_existente(self):
        an = m.exemplo()
        an.inserir(0, {"Cabeca X.X": 0.25})
        self.assertEqual(an.trilhas["Cabeca X.X"].em(0).valor, 0.25)
        self.assertEqual(len([c for c in an.trilhas["Cabeca X.X"].chaves if c.tique == 0]), 1)

    def test_nada_mudou_nao_vira_acao(self):
        an = m.exemplo()
        an.interpolacao({"Cabeca X.X"}, "linear")
        self.assertEqual(an.historico.feitas, [])

    def test_refazer_some_depois_de_nova_acao(self):
        an = m.exemplo()
        an.tensao({("Cabeca X.X", 0)}, 0.9)
        an.desfazer()
        an.tensao({("Cabeca X.X", 0)}, 0.1)
        self.assertFalse(an.refazer())

    def test_colar_substitui_e_lista(self):
        an = m.exemplo()
        texto = an.copiar({("Cabeca X.X", 0)})
        rel = an.colar(texto, 30 * TQ)
        self.assertEqual(rel["substituidas"], [("Cabeca X.X", 30 * TQ)])

    def test_colar_passando_do_fim_recusa(self):
        an = m.exemplo()
        texto = an.copiar({("Cabeca X.X", 0), ("Cabeca X.X", 30 * TQ)})
        with self.assertRaises(m.Recusado):
            an.colar(texto, 590 * TQ)


if __name__ == "__main__":
    unittest.main()
