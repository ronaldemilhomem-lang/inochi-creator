"""H05 (rascunho): sugerir correções com explicação, prévia, confiança e desfazer."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import h05_sugestoes as m  # noqa: E402


def caso(nome):
    mod, tex, cod = m.casos()[nome]
    return mod, tex, cod, m.sugerir(mod, tex)


class Sugestoes(unittest.TestCase):
    def test_conferir(self):
        self.assertEqual(m.conferir(), [])

    def test_toda_sugestao_tem_as_quatro_partes(self):
        for nome in m.ESPERADO:
            mod, tex, _, r = caso(nome)
            for s in r["sugestoes"]:
                self.assertTrue(s["explicacao"], nome)
                self.assertIn(s["confianca"], (m.ALTA, m.MEDIA, m.BAIXA))
                self.assertTrue(s["motivo_confianca"])
                self.assertTrue(s["previa"]["resolve"])
                novo, acao = m.aplicar(mod, s)
                self.assertEqual(json.dumps(m.desfazer(novo, acao), sort_keys=True),
                                 json.dumps(mod, sort_keys=True))

    def test_problema_sem_correcao_diz_por_que(self):
        _, _, _, r = caso("h03 uuid repetido")
        self.assertEqual(r["sugestoes"], [])
        self.assertTrue(any(x["problema"]["codigo"] == "R01" and x["motivo"] for x in r["sem_sugestao"]))

    def test_cubico_tem_duas_opcoes_e_linear_vem_primeiro(self):
        _, _, _, r = caso("h04 cubico_entre_chaves")
        titulos = [s["titulo"] for s in r["sugestoes"] if s["problema"]["codigo"] == "D01"]
        self.assertIn("Linear", titulos[0])
        self.assertGreaterEqual(len(titulos), 2)

    def test_assimetria_oferece_os_dois_lados(self):
        _, _, _, r = caso("h04 assimetrico")
        self.assertEqual(len(r["sugestoes"]), 2)
        self.assertTrue(all(s["confianca"] == m.BAIXA for s in r["sugestoes"]))

    def test_soma_reduz_e_deixa_margem(self):
        _, _, _, r = caso("h04 soma_inverte")
        f = r["sugestoes"][0]["fator"]
        self.assertTrue(0 < f < 1)

    def test_suavizar_local_e_media_e_mexe_pouco(self):
        _, _, _, r = caso("dobra_local")
        s = r["sugestoes"][0]
        self.assertEqual(s["confianca"], m.MEDIA)
        self.assertLess(s["fracao_mudada"], 0.1)

    def test_correcao_que_piora_e_recusada(self):
        mod, tex, _, _ = caso("h03 ligação sem nó")
        original = m.GERADORES["R02"]

        def piora(puppet, prob, nos):
            out = original(puppet, prob, nos)
            for s in out:
                s["mudancas"].append({"caminho": ["param", 1, "axis_points"], "depois": [[0, 0, 1], [0]]})
            return out
        m.GERADORES["R02"] = piora
        try:
            r = m.sugerir(mod, tex)
        finally:
            m.GERADORES["R02"] = original
        self.assertEqual([s for s in r["sugestoes"] if s["problema"]["codigo"] == "R02"], [])
        self.assertIn("erro novo", r["recusadas"][0]["motivo_recusa"])

if __name__ == "__main__":
    unittest.main()
