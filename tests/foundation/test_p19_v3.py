"""Regressions from the P19 v2 owner report; no camera or Windows required."""
import importlib.util
import json
import shutil
import subprocess
import time
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p19"))
import analise
import amostrador
import rastreio
import p19_bench_dono as bench


class P19V3(unittest.TestCase):
    def test_fps_higher_is_better(self):
        s = [{"editor": {"fps": f}, "rastreio": {"fps": f}} for f in (23.6, 34.7, 44.1)]
        for k in ("editor_fps", "rastreio_fps"):
            r = analise.combinar(s)[k]
            self.assertEqual((r["pior"], r["mediana"], r["melhor"]), (23.6, 34.7, 44.1))

    def test_partial_never_approves(self):
        r = analise.sessao({}, [], {"fps": 31, "parcial": True, "ms_captura_ate_resultado": {"p95": 20}})
        self.assertIsNone(r["rastreio"]["fps"])
        self.assertEqual(r["rastreio"]["checkpoint"]["fps"], 31)
        self.assertEqual(analise.metas([r], True)["M01_fps_rastreio"]["resultado"], "inconclusiva")

    def test_memory_missing(self):
        good = {"processos": {"editor": {"minutos": 10, "crescimento_privada_mb_h": 12}}}
        self.assertEqual(analise.metas([good, {}], True)["M03_crescimento_mb_h"]["resultado"], "inconclusiva")

    def test_memory_series(self):
        samples = [{"t": i, "editor": {"cpu": 20, "ws_mb": 1000, "privada_mb": 900 + i/10}} for i in range(600)]
        r = analise.processo(samples, "editor")
        self.assertAlmostEqual(r["crescimento_privada_mb_h"], 360)
        self.assertEqual(r["memoria_privada_variacao_mb"], 59.9)
        self.assertEqual(r["amostras"], 600)

    def test_gpu_engines_not_added(self):
        inst = {"pid_1_luid_X_phys_0_eng_0_engtype_3D": 40,
                "pid_2_luid_X_phys_0_eng_0_engtype_3D": 20,
                "pid_1_luid_X_phys_0_eng_1_engtype_3D": 50}
        r = amostrador.gpu_por_pid(inst, {"editor": 1}, "engtype_3D")
        self.assertEqual(r["_pc"], 60)
        self.assertEqual(r["editor"], 50)

    def test_falha_ao_publicar_preserva_ultimo_json(self):
        with tempfile.TemporaryDirectory() as td:
            destino = Path(td) / "medição.json"
            for func in (bench.gravar, lambda rel, path: amostrador.publicar(path, rel)):
                func({"parcial": True}, destino)
                with patch.object(Path, "replace", side_effect=PermissionError("arquivo ocupado")):
                    with self.assertRaises(OSError):
                        func({"parcial": False}, destino)
                self.assertEqual(bench.ler_json(destino), {"parcial": True})
                self.assertEqual(list(Path(td).iterdir()), [destino])

    def test_erro_do_amostrador_preserva_dados_e_reprova(self):
        def falhar(pids, segundos, *, checkpoint):
            checkpoint({"amostras": [{"t": 1, "cpu_pc": 44}], "parcial": True})
            raise RuntimeError("contador indisponível")

        with tempfile.TemporaryDirectory() as td, patch.object(amostrador, "amostrar", falhar):
            destino = Path(td) / "amostras.json"
            self.assertEqual(amostrador.main(["--segundos", "25", "--saida", str(destino)]), 1)
            r = bench.ler_json(destino)
            self.assertTrue(r["parcial"])
            self.assertIn("contador indisponível", r["erro"])
            self.assertEqual(r["amostras"][0]["cpu_pc"], 44)

    def test_parcial_nao_libera_sessao_mesmo_com_cobertura(self):
        for campo, valor in (("amostrador_parcial", True), ("amostrador_erro", "falhou")):
            s = self.previa()
            s[campo] = valor
            self.assertIn("coleta de recursos interrompida", bench.verificar_previa(s, segundos=25))

    @unittest.skipUnless(importlib.util.find_spec("psutil"), "psutil necessário para coleta real")
    def test_interrupcao_real_do_amostrador(self):
        with tempfile.TemporaryDirectory() as td:
            destino = Path(td) / "amostras.json"
            proc = subprocess.Popen([sys.executable, str(Path(amostrador.__file__).resolve()),
                                     "--segundos", "60", "--saida", str(destino)])
            try:
                limite = time.monotonic() + 15
                while not destino.exists() and proc.poll() is None and time.monotonic() < limite:
                    time.sleep(0.05)
                self.assertIsNone(proc.poll())
                self.assertTrue(destino.exists())
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=10)
            r = bench.ler_json(destino)
            self.assertTrue(r["parcial"])
            self.assertGreaterEqual(len(r["amostras"]), 1)
            self.assertIn("cpu_pc", r["amostras"][0])
            self.assertIn("mem_pc_usada_mb", r["amostras"][0])

    @unittest.skipUnless(importlib.util.find_spec("psutil"), "psutil necessário para coleta real")
    def test_amostrador_final_substitui_parcial(self):
        with tempfile.TemporaryDirectory() as td:
            destino = Path(td) / "amostras.json"
            self.assertEqual(amostrador.main(["--segundos", "1", "--saida", str(destino)]), 0)
            r = bench.ler_json(destino)
            self.assertIs(r["parcial"], False)
            self.assertGreaterEqual(len(r["amostras"]), 1)

    def test_parcial_separado_das_sessoes_e_sem_pid(self):
        with tempfile.TemporaryDirectory() as td:
            pasta = Path(td)
            destino = pasta / "resultado.json"
            rel = {"parcial": True, "sessoes": [{"amostras": 600}]}
            cp = bench.ProgressoSessao(rel, destino, 2)
            bench.gravar({"pid_real": 123, "quadros": 10, "fps": 30, "parcial": False,
                          "caminho": "privado"}, pasta / "rastreio.json")
            cp.atualizar(pasta)
            r = bench.ler_json(destino)
            self.assertEqual(r["sessoes"], rel["sessoes"])
            self.assertNotIn("coleta_em_andamento", rel)
            self.assertNotIn("metas", r)
            self.assertEqual(r["coleta_em_andamento"]["rastreio"],
                             {"quadros": 10, "fps": 30, "parcial": True})
            bench.gravar(rel, destino)
            self.assertNotIn("coleta_em_andamento", bench.ler_json(destino))

    def test_leitura_incompleta_nao_apaga_ultima_coleta(self):
        with tempfile.TemporaryDirectory() as td:
            pasta = Path(td)
            destino = pasta / "diagnóstico.json"
            cp = bench.ProgressoSessao({}, destino, 0)
            bench.gravar({"amostras": [{"t": 1, "cpu_pc": 55, "gpu3d_pc": 83}]},
                         pasta / "amostras.json")
            cp.atualizar(pasta)
            (pasta / "amostras.json").write_text("{", encoding="utf-8")
            bench.gravar({"quadros": 8}, pasta / "rastreio.json")
            cp.atualizar(pasta, forcar=True)
            dados = bench.ler_json(destino)["coleta_em_andamento"]
            self.assertEqual(dados["tipo"], "diagnostico")
            self.assertEqual(dados["cpu_pc_pct"]["p95"], 55)
            self.assertEqual(dados["gpu3d_pc_pct"]["p95"], 83)
            self.assertEqual(dados["rastreio"]["quadros"], 8)

    def test_sem_regravacao_de_dados_iguais(self):
        with tempfile.TemporaryDirectory() as td:
            pasta = Path(td)
            cp = bench.ProgressoSessao({}, pasta / "r.json", 1)
            bench.gravar({"quadros": 10}, pasta / "rastreio.json")
            with patch.object(bench, "gravar") as salvar:
                cp.atualizar(pasta)
                cp.atualizar(pasta, forcar=True)
                salvar.assert_called_once()

    def test_encerramento_forcado_do_supervisor_durante_sessao(self):
        # Supervisor real, subprocessos do editor e da câmera simulados.
        script = """
import sys, time
from pathlib import Path
from unittest.mock import Mock, patch
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / 'p19')]
import p19_bench_dono as b
raiz = Path(sys.argv[2])
destino = raiz / 'resultado.json'
rel = {'parcial': True, 'sessoes': [{'amostras': 600}]}
b.gravar(rel, destino)
cp = b.ProgressoSessao(rel, destino, 2)
def abrir(cmd, **kwargs):
    w = raiz / 'sessao2'
    if 'amostrador.py' in str(cmd):
        amostra = {'t': 1, 'cpu_pc': 42, 'gpu3d_pc': 80,
                   'editor': {'cpu': 11, 'ws_mb': 912, 'privada_mb': 811}}
        b.gravar({'rotulos': ['editor'], 'amostras': [amostra]}, w / 'amostras.json')
    elif 'rastreio.py' in str(cmd):
        b.gravar({'quadros': 19, 'fps': 22}, w / 'rastreio.json')
    else:
        b.gravar({'passos': [{'acao': 'spout_fase'}]}, w / 'automacao.json')
    return Mock(pid=123, poll=Mock(return_value=None))
with patch.object(b, 'tasklist_pid', return_value=123), patch.object(b.subprocess, 'Popen', abrir):
    b.sessao(2, raiz, 'teste', Path(sys.executable), raiz, raiz/'modelo', 'sintetica',
             0, 60, {}, raiz, progresso_sessao=cp)
"""
        with tempfile.TemporaryDirectory() as td:
            destino = Path(td) / "resultado.json"
            p = subprocess.Popen([sys.executable, "-c", script, str(ROOT / "tools"), td],
                                 stdout=subprocess.DEVNULL)
            try:
                limite = time.monotonic() + 12
                while time.monotonic() < limite and p.poll() is None:
                    if bench.ler_json(destino).get("coleta_em_andamento", {}).get("amostras"):
                        break
                    time.sleep(0.05)
                self.assertIsNone(p.poll())
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=10)
            shutil.rmtree(Path(td) / "sessao2")
            r = bench.ler_json(destino)
            self.assertTrue(r["parcial"])
            self.assertEqual(r["sessoes"], [{"amostras": 600}])
            dados = r["coleta_em_andamento"]
            self.assertEqual(dados["numero"], 2)
            self.assertEqual(dados["processos"]["editor"]["memoria_ws_mb_max"], 912)
            self.assertEqual(dados["cpu_pc_pct"]["p95"], 42)
            self.assertEqual(dados["gpu3d_pc_pct"]["p95"], 80)
            self.assertEqual(dados["rastreio"]["quadros"], 19)

    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"r.json"
            rastreio.gravar_json(p, {"parcial": True, "quadros": 10})
            rastreio.gravar_json(p, {"parcial": False, "quadros": 20})
            self.assertEqual(json.loads(p.read_text())["quadros"], 20)
            self.assertFalse(p.with_suffix(".json.tmp").exists())

    def previa(self):
        proc = {"cpu_pct_do_pc": {"p95": 10}, "memoria_ws_mb_max": 350, "segundos_com_amostra": 25}
        s = {"rastreio": {"fps": 15, "ms_captura_ate_resultado": {"p95": 75}},
             "editor": {"fps": 23, "falhas_envio": 0,
                        "spout": {"modo_cpu": True, "enviados": 40, "falhas": 0}}, "editor_rc": 0, "rastreio_rc": 0,
             "amostrador_rc": 0, "amostras": 25, "cpu_pc_pct": {"p95": 95, "n": 25},
             "processos": {"editor": dict(proc), "rastreio": dict(proc)},
             "gpu_contadores": True, "gpu3d_pc_pct": {"p95": 98, "n": 25},
             "receptor": {"quadros_novos": 40}}
        s["latencia_estimada_p95_ms"] = 120
        s["rastreio"].update(fonte="camera", achou_pct={"rosto": 50})
        return s

    def fixture_parcial(self):
        s = dict(self.previa(), numero=1, obs_aberto=False, amostrador_parcial=False)
        s["rastreio"]["segundos_medidos"] = 25
        return dict(versao=3, tipo="benchmark", etapa="P19", parcial=True, commit="abc",
                    executaveis_sha256={"editor": "abc"}, hardware={"cpu": "U300"},
                    gl="GPU da máquina", escala=1, aquecimento_s=10, sessao_s=25, fonte="camera",
                    modelo_ao_vivo="Aka.inx", receptor_limite_fps=30,
                    perfil_retomada={"modelos": {"Aka.inx": "abc"}}, preflight=s,
                    sessoes=[s], aberturas={"Aka.inx": {"abertas": "30/30"}})

    def test_perfil_real_detecta_alteracao_de_modelo_dll_e_camera(self):
        from types import SimpleNamespace
        a = SimpleNamespace(sessoes=3, aberturas=30, fonte="0", sem_ambiente=False)
        with tempfile.TemporaryDirectory() as td, patch.object(bench, "HERE", Path(td)):
            raiz = Path(td)
            for f in ("fontes-p19.json", "programa/inochi-creator.exe", "programa/inochi-creator-automacao.exe",
                      "p15/ivt_spout.dll", "p15/p15_receber.exe", "tools/p19/rastreio.py",
                      "tools/p19/amostrador.py", "tools/p19/analise.py", "medir.py", "programa/a.dll", "Aka.inx"):
                (raiz / f).parent.mkdir(exist_ok=True, parents=True)
                (raiz / f).write_bytes(b"abc")
            modelos = [raiz / "Aka.inx"]
            base = bench.perfil_retomada(a, modelos)
            for f in ("Aka.inx", "programa/a.dll", "medir.py"):
                (raiz / f).write_bytes(b"alterado")
                self.assertNotEqual(bench.perfil_retomada(a, modelos), base)
                (raiz / f).write_bytes(b"abc")
            a.fonte = "1"
            self.assertNotEqual(bench.perfil_retomada(a, modelos), base)

    def test_retomada_incompativel(self):
        for k, v in (("hardware", {}), ("commit", "novo"), ("perfil_retomada", {}),
                     ("fonte", "sintetica"), ("modelo_ao_vivo", "Midori.inx"),
                     ("parcial", False), ("tipo", "somente_preflight"), ("versao", 2)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                bench.plano_retomada(dict(self.fixture_parcial(), **{k: v}), self.fixture_parcial(), 3, 30)
        r = self.fixture_parcial()
        r["sessoes"][0]["obs_aberto"] = True
        r["sessoes"][0]["processos"]["obs"] = {"segundos_com_amostra": 25}
        with self.assertRaises(ValueError):
            bench.plano_retomada(r, self.fixture_parcial(), 3, 30)

    def test_retomada_descarta_so_ultima_incompleta(self):
        r = self.fixture_parcial()
        r["sessoes"].append(dict(r["sessoes"][0], numero=2, amostrador_parcial=True))
        validas, ab = bench.plano_retomada(r, self.fixture_parcial(), 3, 30)
        self.assertEqual(len(validas), 1)
        self.assertEqual(ab, r["aberturas"])
        r["sessoes"].append(dict(validas[0], numero=3))
        with self.assertRaises(ValueError):
            bench.plano_retomada(r, self.fixture_parcial(), 3, 30)

    def test_retomada_recusa_duplicatas_e_refaz_aberturas_incompletas(self):
        r = self.fixture_parcial()
        r["aberturas"]["Aka.inx"]["abertas"] = "29/30"
        self.assertIsNone(bench.plano_retomada(r, self.fixture_parcial(), 3, 30)[1])
        r["sessoes"].append(r["sessoes"][0])
        with self.assertRaises(ValueError):
            bench.plano_retomada(r, self.fixture_parcial(), 3, 30)

    def test_retomada_cli_preserva_original_e_refaz_diagnostico(self):
        from unittest.mock import Mock
        from contextlib import redirect_stdout
        from io import StringIO
        with tempfile.TemporaryDirectory() as td, redirect_stdout(StringIO()):
            raiz = Path(td)
            origem = raiz / "resultado.json"
            destino = raiz / "resultado-retomado.json"
            rel = self.fixture_parcial()
            rel.update(escala=0.04, aquecimento_s=3, sessao_s=24,
                       coleta_em_andamento={"numero": 2, "parcial": True})
            bench.gravar(rel, origem)
            original = origem.read_bytes()
            bench.gravar({}, raiz / "fontes-p19.json")
            bench.gravar({"commit": "abc", "executaveis_sha256": rel["executaveis_sha256"]},
                         raiz / "pacote-medicao.json")
            a06, opener = Mock(), Mock()
            a06.hardware.return_value = rel["hardware"]
            a06.fetch_models.return_value = ([raiz / "Aka.inx"], [])
            opener.prepare_app.return_value = {}
            chamadas = []

            def executar(n, *args, **kwargs):
                chamadas.append(n)
                return dict(self.previa(), obs_aberto=False, amostrador_parcial=False)

            with patch.dict(sys.modules, {"a06_medicao_dono": a06, "a06_open_models": opener}), \
                    patch.object(bench, "HERE", raiz), patch.object(bench.platform, "system", return_value="Windows"), \
                    patch.object(bench, "perfil_retomada", return_value=rel["perfil_retomada"]), \
                    patch.object(bench, "ambiente", return_value=("python", raiz, {"modelos_sha256_ok": {"a": True}})), \
                    patch.object(bench, "sessao", side_effect=executar), patch.object(bench.subprocess, "run"):
                args = ["--retomar", str(origem), "--sem-pausas", "--escala", "0.04"]
                self.assertEqual(bench.main(args), 0)
                self.assertEqual(chamadas, [0, 2, 3])
                opener.main.assert_not_called()
                final = bench.ler_json(destino)
                self.assertEqual(final["sessoes"][0], rel["sessoes"][0])
                self.assertEqual([s["numero"] for s in final["sessoes"]], [1, 2, 3])
                self.assertNotIn("coleta_em_andamento", final)
                self.assertFalse(final["parcial"])
                self.assertEqual(bench.main(args), 2)
                destino.unlink()
                with patch.object(bench, "sessao", return_value={}) as falha:
                    self.assertEqual(bench.main(args), 1)
                    self.assertEqual(falha.call_count, 1)
                self.assertEqual(origem.read_bytes(), original)

    def test_previa_exige_confirmacao_cpu(self):
        for dado in (None, [], {}, {"modo_cpu": False}, {"modo_cpu": 1}, {"modo_cpu": "true"}):
            with self.subTest(dado=dado):
                s = self.previa()
                s["editor"]["spout"] = dado
                self.assertIn("Spout2 sem confirmação do modo CPU", bench.verificar_previa(s))

    def test_previa_exige_envios_validos(self):
        for campo, valor in (("enviados", 0), ("enviados", True), ("enviados", 0.5),
                             ("falhas", 1), ("falhas", False), ("falhas", None),
                             ("falhas_envio", False), ("falhas_envio", 1)):
            with self.subTest(campo=campo, valor=valor):
                s = self.previa()
                e = s["editor"]
                alvo = e if campo == "falhas_envio" else e["spout"]
                alvo[campo] = valor
                self.assertIn("editor/Spout2", bench.verificar_previa(s))

    def test_retomada_nao_reutiliza_sessao_sem_modo_cpu(self):
        anterior = self.fixture_parcial()
        del anterior["sessoes"][0]["editor"]["spout"]["modo_cpu"]
        validas, aberturas = bench.plano_retomada(anterior, self.fixture_parcial(), 3, 30)
        self.assertEqual(validas, [])
        self.assertEqual(aberturas, anterior["aberturas"])

    @unittest.skipUnless(importlib.util.find_spec("psutil"), "psutil necessário para coleta real")
    def test_obs_encerrado_preserva_amostras_e_interrompe(self):
        # O processo substituto termina logo após o primeiro checkpoint.
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            def interromper(rel):
                proc.terminate()
                proc.wait(timeout=10)

            with patch.object(amostrador, "Pdh", side_effect=OSError("sem PDH")):
                rel = amostrador.amostrar({"obs": proc.pid}, 5, intervalo=0.05,
                                         checkpoint=interromper)
            self.assertTrue(rel["parcial"])
            self.assertIn("OBS", rel["erro"])
            self.assertEqual(len(rel["amostras"]), 1)
            self.assertIsNotNone(rel["amostras"][0]["obs"])
            s = dict(self.previa(), obs_aberto=True, amostrador_parcial=True,
                     obs_interrompido=rel["obs_interrompido"], amostrador_erro=rel["erro"])
            self.assertIn(rel["erro"], bench.verificar_previa(s))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)

    def test_obs_cobertura_diagnostico_e_retomada(self):
        for segundos in (None, 0, 22, True, 23, 25):
            with self.subTest(segundos=segundos):
                r = self.fixture_parcial()
                s = r["sessoes"][0]
                s["obs_aberto"] = True
                if segundos is not None:
                    s["processos"]["obs"] = {"segundos_com_amostra": segundos}
                completo = segundos in (23, 25)
                self.assertEqual(bench.verificar_previa(s, segundos=25) == [], completo)
                validas, _ = bench.plano_retomada(r, r, 3, 30)
                self.assertEqual(validas, [s] if completo else [])

    def test_preflight_fail_closed(self):
        self.assertIn("FPS e latência do rastreamento", bench.verificar_previa({}))
        s = self.previa()
        self.assertEqual(bench.verificar_previa(s, segundos=25, camera=True), [])
        s["rastreio_rc"] = 1
        self.assertTrue(bench.verificar_previa(s))

    def test_no_face_or_wrong_source(self):
        for source, face in (("camera", 0), ("camera", None), ("video", 99)):
            s = self.previa()
            s["rastreio"].update(fonte=source, achou_pct={"rosto": face})
            self.assertTrue(bench.verificar_previa(s, camera=True))
            self.assertFalse(bench.verificar_previa(s, camera=False))

    def test_invalid_numbers(self):
        for x in (float("nan"), float("inf"), -1, True):
            s = self.previa()
            s["rastreio"]["fps"] = x
            self.assertTrue(bench.verificar_previa(s))
        s = self.previa()
        s["latencia_estimada_p95_ms"] = None
        self.assertTrue(bench.verificar_previa(s))

    def test_counter_coverage(self):
        for k in ("cpu_pc_pct", "gpu3d_pc_pct"):
            s = self.previa()
            s[k]["n"] = 1
            self.assertTrue(bench.verificar_previa(s, segundos=25))
        s = self.previa()
        s["processos"]["rastreio"]["segundos_com_amostra"] = 22
        self.assertTrue(bench.verificar_previa(s, segundos=25))
        self.assertTrue(bench.verificar_previa(self.previa(), segundos=600))

    def test_missing_3d_is_not_zero(self):
        for engine, expected in (("Copy", None), ("3D", 0)):
            inst = {"pid_1_luid_X_phys_0_eng_0_engtype_" + engine: 0}
            self.assertEqual(amostrador.gpu_por_pid(inst, {"editor": 1}, "engtype_3D")["_pc"], expected)

    def test_sparse_memory_cannot_pass(self):
        for times in ([1, 300, 600], [1] * 599 + [600], range(1, 540)):
            samples = [{"t": t, "editor": {"cpu": 10, "ws_mb": 100, "privada_mb": 90}} for t in times]
            s = {"processos": {"editor": analise.processo(samples, "editor")}}
            self.assertEqual(analise.metas([s], True)["M03_crescimento_mb_h"]["resultado"], "inconclusiva")

    def test_stderr_flood_does_not_block_worker(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            script = root / "tools" / "p19" / "rastreio.py"
            script.parent.mkdir(parents=True)
            script.write_text("import sys, pathlib, json\n"
                              "sys.stderr.write('x' * 1000000)\n"
                              "pathlib.Path(sys.argv[sys.argv.index('--saida')+1]).write_text(json.dumps({'fps': 15}))\n",
                              encoding="utf-8")
            with patch.object(bench, "HERE", root), (root/"stderr").open("w") as log:
                p = bench.iniciar_rastreio(Path(sys.executable), root, "sintetica", 3, 20, root, log)
                try:
                    self.assertEqual(p.wait(timeout=10), 0)
                finally:
                    bench.parar_processo(p)
            self.assertEqual((root/"stderr").stat().st_size, 1000000)
            self.assertEqual(bench.ler_json(root/"rastreio.json")["fps"], 15)

    def test_watchdog_startup_and_stall(self):
        self.assertFalse(bench.sem_progresso(59, 0, None))
        self.assertTrue(bench.sem_progresso(61, 0, None))
        self.assertFalse(bench.sem_progresso(30, 10, 123))
        self.assertTrue(bench.sem_progresso(36, 10, 123))

    def test_cpu_transport_recipe_unchanged(self):
        steps = bench.roteiro(Path("model.inx"), Path("ivt_spout.dll"), 10, 25)
        spout = next(p for p in steps if p["acao"] == "spout")
        self.assertEqual((spout["nome"], spout["largura"], spout["altura"]), ("InochiVTuber", 1280, 720))


if __name__ == "__main__":
    unittest.main()
