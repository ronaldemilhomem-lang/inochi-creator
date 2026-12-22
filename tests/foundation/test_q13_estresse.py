"""Q13: roteiro do estresse e análise com respostas conhecidas. Só biblioteca padrão; não abre o
editor (isso fica no passo do CI no Windows)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import q13_estresse as q13  # noqa: E402


def amostras(horas=24.0, passo_s=60.0, mb_h=0.0, gdi=300, handles_h=0.0, travadas=()):
    out = []
    n = int(horas * 3600 / passo_s)
    for i in range(n + 1):
        t = i * passo_s
        out.append({"t": t, "privada_mb": 800 + mb_h * t / 3600, "ws_mb": 900 + mb_h * t / 3600,
                    "handles": int(400 + handles_h * t / 3600), "gdi": gdi, "user": 60, "cpu": 20.0,
                    "janelas": 1, "sem_resposta": i in travadas})
    return out


def relatorio(blocos=24, fps=(59.0,), salvou=True, reabriu=True, nos_reaberto=120, concluido=True):
    passos = [{"acao": "abrir", "ok": True, "indice": 1}, {"acao": "estado", "ok": True, "nos": 120, "parametros": 40,
                                                          "texturas": 3}]
    for b in range(1, blocos + 1):
        f = fps[min(b - 1, len(fps) - 1)]
        passos += [{"acao": "salvar_como", "ok": salvou},
                   {"acao": "estado", "ok": True, "nos": 120, "parametros": 40, "texturas": 3},
                   {"acao": "spout_fim", "ok": True, "falhas": 0,
                    "fases": [{"nome": "inicio", "fps": 0}, {"nome": f"bloco{b}", "fps": f, "intervalo_ms": {"max": 40}}]}]
    if reabriu:
        passos += [{"acao": "abrir", "ok": True}, {"acao": "estado", "ok": True, "nos": nos_reaberto, "parametros": 40,
                                                    "texturas": 3}]
    return {"concluido": concluido, "passos": passos}


class Roteiro(unittest.TestCase):
    def test_blocos_salvam_e_reabrem_o_ultimo(self):
        r = q13.roteiro(Path("Midori.inx"), Path("ivt_spout.dll"), Path("salvos"), 3, 3600)
        acoes = [p["acao"] for p in r]
        self.assertEqual(acoes.count("spout"), 3)
        self.assertEqual(acoes.count("spout_fim"), 3)
        self.assertEqual(acoes.count("salvar_como"), 3)
        self.assertEqual(acoes[-3:], ["abrir", "esperar", "estado"])
        self.assertTrue(r[-3]["arquivo"].endswith("salvo-03.inx"))
        # cada bloco dura o pedido: as esperas somam bloco_s
        b1 = r[r.index(next(p for p in r if p["acao"] == "spout_fase")):]
        esperas = []
        for p in b1:
            if p["acao"] == "spout_fim":
                break
            if p["acao"] == "esperar_s":
                esperas.append(p["segundos"])
        self.assertAlmostEqual(sum(esperas), 3600)
        self.assertIn({"acao": "janela", "estado": "minimizar"}, r)


class Analise(unittest.TestCase):
    def test_24h_limpas_aprovadas(self):
        out = q13.analisar(amostras(), relatorio(), 0, 0, None, 24)
        self.assertEqual(out["resultado"], "aprovada", out["criterios"])
        self.assertEqual(out["estado"]["ok"], True)
        self.assertEqual(len(out["por_hora"]), 25)  # a última amostra cai no começo da hora 25

    def test_vazamento_reprova_memoria(self):
        out = q13.analisar(amostras(mb_h=80), relatorio(), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["memoria_crescimento_mb_h"]["resultado"], "reprovada")
        self.assertAlmostEqual(out["criterios"]["memoria_crescimento_mb_h"]["valor"], 80, delta=0.5)
        self.assertEqual(out["resultado"], "reprovada")

    def test_janela_sem_responder_reprova(self):
        out = q13.analisar(amostras(travadas=(100, 101, 102)), relatorio(), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["sem_travamento"]["resultado"], "reprovada")
        self.assertEqual(out["sem_resposta"]["maior_sequencia"], 3)

    def test_queda_dump_e_roteiro_incompleto(self):
        self.assertEqual(q13.analisar(amostras(), relatorio(), 3221225477, 0, None, 24)["criterios"]["sem_queda"]["resultado"],
                         "reprovada")
        self.assertEqual(q13.analisar(amostras(), relatorio(), 0, 1, None, 24)["criterios"]["sem_queda"]["resultado"],
                         "reprovada")
        self.assertEqual(q13.analisar(amostras(), relatorio(concluido=False), 0, 0, None, 24)["criterios"]["sem_queda"]
                         ["resultado"], "reprovada")
        # parcial (editor ainda aberto): nunca aprovado
        self.assertEqual(q13.analisar(amostras(), relatorio(), None, 0, None, 24)["criterios"]["sem_queda"]["resultado"],
                         "inconclusiva")

    def test_perda_salvar_ou_reabrir_diferente(self):
        self.assertEqual(q13.analisar(amostras(), relatorio(salvou=False), 0, 0, None, 24)["criterios"]["sem_perda"]
                         ["resultado"], "reprovada")
        out = q13.analisar(amostras(), relatorio(nos_reaberto=119), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["sem_perda"]["resultado"], "reprovada")
        self.assertEqual(out["estado"]["diferencas"], {"nos": [120, 119]})
        self.assertEqual(q13.analisar(amostras(), relatorio(reabriu=False), 0, 0, None, 24)["criterios"]["sem_perda"]
                         ["resultado"], "inconclusiva")

    def test_fps_degradando_reprova(self):
        fps = tuple(60 - 1.0 * i for i in range(24))  # 60 -> 37
        out = q13.analisar(amostras(), relatorio(fps=fps), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["fps_ultimo_sobre_primeiro"]["resultado"], "reprovada")
        out = q13.analisar(amostras(), relatorio(fps=(60, 58)), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["fps_ultimo_sobre_primeiro"]["resultado"], "aprovada")

    def test_gdi_perto_do_limite_e_handles_crescendo(self):
        out = q13.analisar(amostras(gdi=9500), relatorio(), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["recursos_do_windows"]["resultado"], "reprovada")
        out = q13.analisar(amostras(handles_h=800), relatorio(), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["recursos_do_windows"]["resultado"], "reprovada")
        self.assertTrue(out["criterios"]["recursos_do_windows"]["avisos"])

    def test_curto_nunca_aprova(self):
        out = q13.analisar(amostras(horas=0.1, passo_s=5), relatorio(blocos=3), 0, 0, None, 3)
        self.assertEqual(out["resultado"], "inconclusiva")
        self.assertIn("23.5", out["motivo_inconclusiva"])
        self.assertEqual(out["criterios"]["memoria_crescimento_mb_h"]["resultado"], "inconclusiva")
        # o que dá para ver numa rodada curta continua valendo
        self.assertEqual(out["criterios"]["sem_queda"]["resultado"], "aprovada")
        self.assertEqual(out["criterios"]["sem_perda"]["resultado"], "aprovada")

    def test_aquecimento_descartado(self):
        a = amostras(horas=1, passo_s=5)
        a[0]["privada_mb"] = 50  # pico de carga antes do aquecimento não entra na inclinação
        m = q13.sem_aquecimento(a)
        self.assertGreaterEqual(m[0]["t"], 360)
        self.assertEqual(q13.serie(m, "privada_mb")["por_hora"], 0)

    def test_memoria_menos_de_3h_nao_reprova(self):
        # 53 min do notebook do dono: o sobe e desce do coletor de lixo não é vazamento ainda
        a = amostras(horas=0.9, passo_s=5)
        for x in a:
            x["privada_mb"] = 1100 + 160 * x["t"] / 3600
        out = q13.analisar(a, relatorio(blocos=1), 0, 0, None, 24)
        self.assertEqual(out["criterios"]["memoria_crescimento_mb_h"]["resultado"], "inconclusiva")

    def test_conferir_falha(self):
        bom = {"texto": "codigo=0xc0000005 endereco=0x0000000000000000\n"
                        "pilha+0x0000: inochi-creator-automacao.exe+0x1a2b  creator.automacao.incAutomacaoPasso+0x40\n",
               "dump_kib": 300}
        self.assertEqual(q13.conferir_falha(3221225477, bom, []), [])
        # o nome do .exe tem "automacao": sem nome de função não passa
        sem_nome = dict(bom, texto="endereco=0x0000000000000000\npilha+0x0000: inochi-creator-automacao.exe+0x1a2b\n")
        self.assertTrue(q13.conferir_falha(3221225477, sem_nome, []))
        self.assertTrue(q13.conferir_falha(0, bom, []))
        self.assertTrue(q13.conferir_falha(3221225477, dict(bom, dump_kib=0), []))
        self.assertTrue(q13.conferir_falha(3221225477, None, []))

    def test_limpar_usuario(self):
        t = r"Caminho: C:\Users\Fulano da Silva\AppData\Local\Temp\x.exe"
        self.assertEqual(q13.limpar_usuario(t), r"Caminho: C:\Users\*\AppData\Local\Temp\x.exe")

    def test_coletar_falha(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            w = Path(td)
            self.assertIsNone(q13.coletar_falha(w, w / "resultado-q13.json"))
            (w / "falha.txt").write_text("endereco=0x0\nC:\\Users\\ana\\x", encoding="utf-8")
            (w / "falha.dmp").write_bytes(b"MDMP" + b"0" * 4096)
            out = q13.coletar_falha(w, w / "resultado-q13.json")
            self.assertEqual(out["dump"], "falha-q13.dmp")
            self.assertNotIn("ana", out["texto"])
            self.assertTrue((w / "falha-q13.dmp").exists() and (w / "falha-q13.txt").exists())


if __name__ == "__main__":
    unittest.main()
