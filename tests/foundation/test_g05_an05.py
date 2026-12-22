import copy
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "tools"))

import g05_an05 as an  # noqa: E402


class AN05Tests(unittest.TestCase):
    def setUp(self):
        self.rel = json.loads(an.GUARDADO.read_text(encoding="utf-8"))

    def test_resultado_guardado_passa(self):
        self.assertEqual(an.conferir(self.rel), [])

    def test_queda_em_arquivo_estragado_reprova(self):
        r = copy.deepcopy(self.rel)
        r["estragados"]["lixo.ogg"]["dr"]["queda"] = True
        self.assertTrue(any("derrubou" in e for e in an.conferir(r)))

    def test_sem_perda_diferente_reprova(self):
        r = copy.deepcopy(self.rel)
        r["formatos"]["flac"]["ma"]["igual_ao_original"] = False
        self.assertTrue(any("flac" in e for e in an.conferir(r)))

    def test_versao_diferente_pede_nova_medicao(self):
        r = copy.deepcopy(self.rel)
        r["bibliotecas"]["miniaudio.h"]["sha256"] = "0" * 64
        self.assertTrue(any("outra versão" in e for e in an.conferir(r)))

    def test_busca_inexata_e_corte_calado_aparecem_na_avaliacao(self):
        r = copy.deepcopy(self.rel)
        r["formatos"]["mp3"]["dr"]["busca"]["exatas"] = 21
        av = an.avaliar(r)
        self.assertIn("busca exata em 21/22", av["dr"]["mp3"])
        self.assertIn("cortado.wav", av["ma"]["estragados"])

    def test_sinal_tem_cliques_nos_quadros_certos(self):
        q = an.sinal(48000, 1)
        self.assertEqual(q[12_345], (round(0.95 * 32767), round(0.95 * 32767)))
        self.assertLess(max(abs(v) for par in q[:12_000] for v in par), 0.51 * 32767)


if __name__ == "__main__":
    unittest.main()
