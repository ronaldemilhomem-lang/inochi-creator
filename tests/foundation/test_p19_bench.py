"""P19: resumo das sessões e metas com respostas conhecidas, filtro One Euro e roteiro do editor.
Só biblioteca padrão; não abre câmera, editor nem MediaPipe (isso fica no passo do CI)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p19"))

import analise  # noqa: E402
import amostrador  # noqa: E402
import p19_bench_dono as dono  # noqa: E402
import rastreio  # noqa: E402


def amostras(n=600, cpu=40.0, ws0=900.0, mb_h=0.0, gpu=None):
    out = []
    for i in range(n):
        t = float(i + 1)
        a = {"t": t, "cpu_pc": cpu + (i % 10), "mem_pc_usada_mb": 5000,
             "editor": {"cpu": 20.0, "ws_mb": ws0 + mb_h * t / 3600, "privada_mb": ws0 - 100 + mb_h * t / 3600},
             "rastreio": {"cpu": 15.0, "ws_mb": 300.0, "privada_mb": 250.0}}
        if gpu is not None:
            a["gpu3d_pc"] = gpu
            a["editor"]["gpu3d"] = gpu - 5
        out.append(a)
    return {"rotulos": ["editor", "rastreio"], "gpu_contadores": gpu is not None, "amostras": out}


PASSOS = [{"acao": "mover", "ok": True, "parametros": 40},
          {"acao": "mover", "ok": True, "quadros_movidos": 36000},
          {"acao": "spout_fim", "ok": True, "falhas": 0,
           "fases": [{"nome": "aquecimento", "fps": 59, "intervalo_ms": {"p95": 18}},
                     {"nome": "ao_vivo", "fps": 59.6, "quadros": 35800, "intervalo_ms": {"p50": 16.7, "p95": 20.0}}]}]
RASTREIO = {"fps": 29.8, "ms_captura_ate_resultado": {"p50": 30.0, "p95": 45.0}, "achou_pct": {"rosto": 99}}


class Analise(unittest.TestCase):
    def test_sessao_e_metas_aprovadas(self):
        s = analise.sessao(amostras(), PASSOS, RASTREIO)
        self.assertEqual(s["editor"]["fps"], 59.6)
        self.assertEqual(s["latencia_estimada_p95_ms"], 65.0)
        self.assertEqual(s["cpu_pc_pct"]["p95"], 49.0)
        self.assertEqual(s["processos"]["editor"]["crescimento_privada_mb_h"], 0.0)
        m = analise.metas([s, s, s], modelo_pesado=True)
        self.assertTrue(all(v["resultado"] == "aprovada" for v in m.values()), m)

    def test_reprovacoes_e_inconclusivas(self):
        ruim = analise.sessao(amostras(cpu=60.0, ws0=1700.0, mb_h=200.0), PASSOS, dict(RASTREIO, fps=24.0))
        m = analise.metas([ruim], modelo_pesado=True)
        for k in ("M01_fps_rastreio", "M02_cpu_p95_minimo", "M03_memoria_editor_mb", "M03_crescimento_mb_h"):
            self.assertEqual(m[k]["resultado"], "reprovada", k)
        self.assertAlmostEqual(ruim["processos"]["editor"]["crescimento_privada_mb_h"], 200.0, delta=1)
        # série curta (CI encurtado): crescimento por hora fica inconclusivo; modelo leve não vale para M03
        curta = analise.sessao(amostras(n=30), PASSOS, RASTREIO)
        m = analise.metas([curta], modelo_pesado=False)
        self.assertEqual(m["M03_crescimento_mb_h"]["resultado"], "inconclusiva")
        self.assertEqual(m["M03_memoria_editor_mb"]["resultado"], "inconclusiva")
        # sem rastreamento: inconclusiva, nunca aprovada
        sem = analise.sessao(amostras(), PASSOS, {"erro": "sem câmera"})
        self.assertEqual(analise.metas([sem], True)["M01_fps_rastreio"]["resultado"], "inconclusiva")

    def test_dado_faltando_vira_inconclusiva_sem_quebrar(self):
        # caso do dono em 16/12/2026: rastreamento sem FPS nas 3 sessões e, na 1ª, editor sem FPS nem
        # amostras do editor; a versão 1 quebrava em metas() (AttributeError em None.get)
        s1 = analise.sessao({"rotulos": ["rastreio"], "amostras": [{"t": float(i), "cpu_pc": 30.0} for i in range(600)]},
                            [], {"erro": "não abriu a câmera ou o vídeo"}, editor_rc=1)
        boas = [analise.sessao(amostras(), PASSOS, {"erro": "x"}) for _ in range(2)]
        self.assertIsNone(s1["processos"]["rastreio"])
        self.assertIn("editor sem FPS", " ".join(s1["faltou"]))
        self.assertIn("código de saída 1", s1["editor"]["motivo"])
        self.assertIn("não abriu a câmera", " ".join(s1["faltou"]))
        m = analise.metas([s1] + boas, modelo_pesado=True)
        self.assertEqual(m["M01_fps_rastreio"]["resultado"], "inconclusiva")
        self.assertEqual(m["M01_latencia_p95_ms"]["resultado"], "inconclusiva")
        # o que deu certo continua: CPU nas 3, memória e crescimento nas 2 com editor
        self.assertEqual(m["M02_cpu_p95_minimo"]["resultado"], "aprovada")
        self.assertEqual(m["M03_memoria_editor_mb"]["sessoes_com_dado"], "2/3")
        self.assertEqual(m["M03_memoria_editor_mb"]["resultado"], "inconclusiva")
        self.assertEqual(m["M03_crescimento_mb_h"]["resultado"], "inconclusiva")
        self.assertEqual(m["M03_crescimento_mb_h"]["sessoes_com_dado"], "2/3")
        c = analise.combinar([s1] + boas)
        self.assertIsNone(c["rastreio_fps"])
        self.assertEqual(c["editor_fps"]["sessoes"], "2/3")
        # reprovada vence a falta de dado
        ruim = analise.sessao(amostras(cpu=70.0), PASSOS, RASTREIO)
        self.assertEqual(analise.metas([s1, ruim], True)["M02_cpu_p95_minimo"]["resultado"], "reprovada")
        # lixo não derruba
        self.assertEqual(analise.metas([{}, {"processos": None, "rastreio": None}], False)["M01_fps_rastreio"]["resultado"],
                         "inconclusiva")
        analise.combinar([{}, {"editor": None}])
        vazia = analise.sessao({}, [], {})
        self.assertEqual(len(vazia["faltou"]), 4)
        self.assertIn("rastreamento sem latência", vazia["faltou"])

    def test_parcial_gravado(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            saida = Path(td) / "r.json"
            dono.gravar({"parcial": True, "sessoes": [1]}, saida)
            self.assertEqual(json.loads(saida.read_text(encoding="utf-8"))["sessoes"], [1])

    def test_combinar_mediana_e_pior(self):
        ss = [analise.sessao(amostras(cpu=c), PASSOS, RASTREIO) for c in (30.0, 40.0, 35.0)]
        c = analise.combinar(ss)
        self.assertEqual((c["cpu_pc_p95"]["mediana"], c["cpu_pc_p95"]["pior"]), (44.0, 49.0))
        self.assertIsNone(c["gpu3d_pc_p95"])

    def test_gpu_por_pid(self):
        inst = {"pid_10_luid_0x1_phys_0_eng_0_engtype_3D": 20.0, "pid_10_luid_0x1_phys_0_eng_1_engtype_Copy": 50.0,
                "pid_20_luid_0x1_phys_0_eng_0_engtype_3D": 15.0}
        g = amostrador.gpu_por_pid(inst, {"editor": 10, "rastreio": 20, "obs": 30}, "engtype_3D")
        self.assertEqual((g["editor"], g["rastreio"], g["obs"], g["_pc"]), (20.0, 15.0, 0.0, 35.0))

    def test_nearest_rank(self):
        self.assertEqual(analise.pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.95), 10)
        self.assertEqual(rastreio.pct(list(range(1, 101)), 0.5), 50)


class OneEuro(unittest.TestCase):
    def test_parado_fica_e_degrau_segue(self):
        f = rastreio.OneEuro(0.5, 0.1)
        for i in range(30):
            self.assertEqual(f(1.0, i / 30), 1.0)
        v = [f(2.0, (30 + i) / 30) for i in range(60)]
        self.assertTrue(1.0 < v[0] < v[10] < v[-1] <= 2.0)
        self.assertGreater(v[-1], 1.9)


class Roteiro(unittest.TestCase):
    def test_editor_mexe_manda_e_marca_fases(self):
        r = dono.roteiro(Path("Midori.inx"), Path("ivt_spout.dll"), 60, 605)
        acoes = [p["acao"] for p in r]
        self.assertEqual(acoes[0], "abrir")
        self.assertLess(acoes.index("spout"), acoes.index("mover"))
        fases = [p["nome"] for p in r if p["acao"] == "spout_fase"]
        self.assertEqual(fases, ["aquecimento", "ao_vivo"])
        self.assertEqual(acoes[-1], "spout_fim")
        self.assertEqual(sum(p.get("segundos", 0) for p in r if p["acao"] == "esperar_s"), 665)

    def test_fontes_fixadas(self):
        f = json.loads((ROOT / "docs/p19/fontes.json").read_text(encoding="utf-8"))
        self.assertTrue(all("==" in p for p in f["pip"]))
        self.assertEqual(sorted(f["modelos"]), ["face_landmarker.task", "hand.task", "pose_lite.task"])
        self.assertTrue(all(len(m["sha256"]) == 64 for m in f["modelos"].values()))


if __name__ == "__main__":
    unittest.main()

