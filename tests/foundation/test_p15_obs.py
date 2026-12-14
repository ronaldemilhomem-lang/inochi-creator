"""P15: avatar no OBS — o padrão de teste, os cenários e a avaliação do orquestrador, com respostas
conhecidas. Só biblioteca padrão; não compila nem abre o Spout2 (isso fica no passo do CI)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import p15_obs as po  # noqa: E402


def rec(**k):
    base = {"quadros_validos": 600, "perdidos": 0, "quadros_corrompidos": 0, "quadros_rasgados": 2, "cabecalho_invalido": 0,
            "fora_de_ordem": 0, "desconexoes": 0, "maior_intervalo_ms": 40, "tamanhos": ["1280x720"],
            "atualizacoes_de_remetente": 1, "primeiro_quadro_s": 4.2}
    base.update(k)
    return base


def env(**k):
    base = {"falhas_envio": 0, "ms_send_texture": {"max": 12.0}, "ok": True}
    base.update(k)
    return base


def cen(*procs):
    return {"processos": [{"rotulo": r, "tipo": r.split("_")[0], "rc": 0, "estourou_tempo": False, "relatorio": x}
                          for r, x in procs]}


class CenariosTests(unittest.TestCase):
    def test_todos_tem_remetente_e_receptor(self):
        cs = po.cenarios(600)
        self.assertIn("longo", cs)
        for nome, procs in cs.items():
            tipos = {p["tipo"].split("_")[0] for p in procs}
            self.assertEqual(tipos, {"enviar", "receber"}, nome)
            rot = [p["rotulo"] for p in procs]
            self.assertEqual(len(rot), len(set(rot)), nome)
        self.assertEqual(cs["longo"][1]["segundos"], 600)


class AvaliacaoTests(unittest.TestCase):
    def test_basico(self):
        self.assertTrue(po.avaliar("basico", cen(("enviar", env()), ("receber", rec())))["aprovado"])
        a = po.avaliar("basico", cen(("enviar", env()), ("receber", rec(quadros_corrompidos=1))))
        self.assertFalse(a["aprovado"])
        self.assertFalse(a["criterios"]["quadros_identicos_com_alfa"])
        a = po.avaliar("basico", cen(("enviar", env()), ("receber", rec(quadros_rasgados=7))))
        self.assertFalse(a["criterios"]["quadros_identicos_com_alfa"])  # 7 de 600 passa de 1%
        a = po.avaliar("basico", cen(("enviar", env()), ("receber", rec(perdidos=20))))
        self.assertFalse(a["criterios"]["perda_ate_2pct"])
        a = po.avaliar("basico", cen(("enviar", env()), ("receber", rec(maior_intervalo_ms=400))))
        self.assertFalse(a["criterios"]["sem_congelar_250ms"])

    def test_sem_relatorio_reprova(self):
        self.assertFalse(po.avaliar("basico", cen(("enviar", None), ("receber", None)))["aprovado"])

    def test_queda_remetente(self):
        c = cen(("enviar_morto", None), ("enviar_volta", env()), ("receber", rec(atualizacoes_de_remetente=2, desconexoes=1)))
        self.assertTrue(po.avaliar("queda_remetente", c)["aprovado"])
        c = cen(("enviar_morto", None), ("enviar_volta", env()), ("receber", rec(atualizacoes_de_remetente=1)))
        self.assertFalse(po.avaliar("queda_remetente", c)["aprovado"])

    def test_redimensiona_e_dois(self):
        r = rec(tamanhos=["1280x720", "1281x721", "1920x1080", "640x360"])
        e = env(falhas_envio=3, trocas_de_tamanho=[{}, {}, {}])
        self.assertTrue(po.avaliar("redimensiona", cen(("enviar", e), ("receber", r)))["aprovado"])
        e = env(falhas_envio=4, trocas_de_tamanho=[{}, {}, {}])
        self.assertFalse(po.avaliar("redimensiona", cen(("enviar", e), ("receber", r)))["aprovado"])
        c = cen(("receber_a", rec()), ("receber_b", rec(tamanhos=["640x480"])))
        self.assertTrue(po.avaliar("dois_remetentes", c)["aprovado"])
        c = cen(("receber_a", rec(tamanhos=["640x480"])), ("receber_b", rec(tamanhos=["640x480"])))
        self.assertFalse(po.avaliar("dois_remetentes", c)["aprovado"])

    def test_nome_repetido_e_achado(self):
        a = po.avaliar("nome_repetido", cen(("enviar_primeiro", env()), ("enviar_segundo", env()), ("receber", rec())))
        self.assertIsNone(a["aprovado"])
        self.assertIn("achado", a)

    def test_estouro_de_tempo_reprova(self):
        c = cen(("enviar", env()), ("receber", rec()))
        c["processos"][0]["estourou_tempo"] = True
        self.assertFalse(po.avaliar("basico", c)["aprovado"])


if __name__ == "__main__":
    unittest.main()


class DonoTests(unittest.TestCase):
    def test_roteiro_da_sessao(self):
        import p15_obs_dono as dono
        r = dono.roteiro(Path("m.inx"), Path("x.dll"), 1.0)
        acoes = [p["acao"] for p in r]
        self.assertEqual(acoes[0], "abrir")
        self.assertEqual(acoes[-1], "spout_fim")
        self.assertEqual([p["estado"] for p in r if p["acao"] == "janela"], ["minimizar", "restaurar"])
        self.assertEqual(sum(p["segundos"] for p in r if p["acao"] == "esperar_s"), 3300)  # 55 min
        curto = dono.roteiro(Path("m.inx"), Path("x.dll"), 0.0001)
        self.assertTrue(all(p["segundos"] >= 2 for p in curto if p["acao"] == "esperar_s"))
        # os avisos caem dentro da sessão
        self.assertTrue(all(t < 3300 for t, _ in dono.AVISOS))


class ComposicaoTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("sem numpy")
        sys.path.insert(0, str(ROOT / "tools" / "p15"))

    def test_premultiplicado_e_exato_e_padrao_escurece(self):
        import composicao as comp
        p = comp.avatar_sintetico()
        self.assertTrue((p[..., :3] <= p[..., 3:4]).all())
        m = comp.medir(p)["caminhos"]
        self.assertEqual(m["spout_premultiplicado"]["visivel_pct_total"], 0)
        self.assertEqual(m["spout_convertido"]["visivel_pct_total"], 0)
        self.assertGreater(m["spout_padrao"]["borda_translucido"]["medio"], 5)
        self.assertEqual(m["spout_opaco"]["fora"]["visivel_pct"], 100)
        # a roupa verde some no chroma verde: erro no interior
        self.assertGreater(m["chroma_verde"]["interior"]["visivel_pct"], m["chroma_magenta"]["interior"]["visivel_pct"])
