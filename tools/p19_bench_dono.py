#!/usr/bin/env python3
"""P19: medição de desempenho no PC do dono (perfil mínimo). Vai no pacote como medir.py.

Dê dois cliques. Leva uns 50 minutos. Precisa de internet só no começo (baixa o MediaPipe e os
modelos dele, conferidos pelo SHA-256) e de uma webcam.

O que ele faz:
1. anota o hardware (CPU, memória, GPU, OpenGL, plano de energia), sem nome do PC nem usuário;
2. prepara um ambiente Python só dele, nesta pasta (ambiente/), com versões fixadas;
3. abre o Aka e a Midori no editor 30 vezes cada e mede o tempo até a janela e a memória;
4. três sessões de 11 minutos "como numa live": o rastreamento lê a webcam (rosto, corpo e mãos)
   e o editor mexe o boneco mais pesado e manda para o OBS pelo Spout2. Mede, uma vez por
   segundo, CPU e GPU do PC e de cada programa, memória, quadros por segundo e atraso;
5. grava resultado-p19.json (só números, sem imagem nem caminhos) e copia para a área de
   transferência, para colar no chat.

Durante as sessões: fique na frente da câmera, mexa a cabeça e as mãos de vez em quando, como
numa live. Deixe o notebook na tomada. Se quiser, abra o OBS com a fonte "Spout2 Capture" do
"InochiVTuber" (como no teste da P15); senão, um receptor próprio faz o papel do OBS.

Opções para o teste automático (não precisa usar): --escala, --sessoes, --aberturas, --fonte,
--sem-pausas, --mesa, --modelo-oficial, --sem-ambiente.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
sys.path.insert(0, str(HERE / "tools" / "p19"))
VERSAO = 3
NOME_SPOUT = "InochiVTuber"
AQUECIMENTO_S = 60     # descartado: método das metas (60 s ou 10%, o maior)
SESSAO_S = 600         # 10 min medidos por sessão


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ambiente(fontes: dict, base: Path, sem_ambiente: bool) -> tuple[Path, Path, dict]:
    """Python isolado com as versões fixadas e os modelos do MediaPipe conferidos."""
    venv = base / "venv"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    info: dict = {}
    if sem_ambiente:
        py = Path(sys.executable)
    elif not py.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    if not sem_ambiente:
        t0 = time.perf_counter()
        r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", *fontes["pip"]],
                           capture_output=True, text=True)
        info["pip_rc"] = r.returncode
        info["s_instalar"] = round(time.perf_counter() - t0, 1)
        if r.returncode:
            info["pip_erro"] = (r.stdout + r.stderr)[-800:]
    modelos = base / "modelos"
    modelos.mkdir(parents=True, exist_ok=True)
    ok = {}
    for nome, m in fontes["modelos"].items():
        dest = modelos / nome
        if not dest.is_file() or sha256(dest) != m["sha256"]:
            try:
                urllib.request.urlretrieve(m["url"], dest)
            except OSError as exc:
                ok[nome] = f"download falhou ({exc.__class__.__name__})"
                continue
        ok[nome] = sha256(dest) == m["sha256"]
    info["modelos_sha256_ok"] = ok
    return py, modelos, info


def tasklist_pid(imagem: str) -> int | None:
    if os.name != "nt":
        return None
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {imagem}", "/FO", "CSV", "/NH"], capture_output=True, text=True)
    for linha in r.stdout.splitlines():
        partes = [x.strip('"') for x in linha.split('","')]
        if len(partes) > 1 and partes[0].lower() == imagem.lower() and partes[1].isdigit():
            return int(partes[1])
    return None


def roteiro(modelo: Path, dll: Path, aquec: float, medir: float) -> list[dict]:
    # caminho absoluto: o editor roda com a pasta do programa como diretório atual
    return [{"acao": "abrir", "arquivo": str(Path(modelo).resolve())}, {"acao": "esperar", "quadros": 30},
            {"acao": "spout", "dll": str(dll), "nome": NOME_SPOUT, "largura": 1280, "altura": 720},
            {"acao": "mover", "ligar": True, "hz": 0.5},
            {"acao": "spout_fase", "nome": "aquecimento"}, {"acao": "esperar_s", "segundos": aquec},
            {"acao": "spout_fase", "nome": "ao_vivo"}, {"acao": "esperar_s", "segundos": medir},
            {"acao": "mover", "ligar": False}, {"acao": "spout_fim"}]


def gravar(rel: dict, saida: Path) -> str:
    """Grava o que já foi medido. Chamado depois de cada parte: se algo der errado no meio, o que
    deu certo fica no arquivo (marcado como parcial)."""
    texto = json.dumps(rel, ensure_ascii=False, indent=1, allow_nan=False)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=saida.parent,
                                         prefix="p19-", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            f.write(texto)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(saida)
    except OSError as exc:
        raise OSError(f"Não foi possível salvar {saida.name}: {exc}") from exc
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return texto


def conferir_rastreio(py: Path, modelos_mp: Path, fonte: str, work: Path, segundos: float = 15.0) -> dict:
    """Uns 20 s de rastreamento antes das sessões longas: se a câmera ou o MediaPipe não funcionam,
    o dono fica sabendo agora, e não depois de 35 minutos."""
    w = work / "conferencia"
    w.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([str(py), "-I", str(HERE / "tools" / "p19" / "rastreio.py"), "--modelos", str(modelos_mp),
                            "--fonte", fonte, "--aquecimento", "3", "--segundos", str(segundos),
                            "--saida", str(w / "rastreio.json")], cwd=w, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=segundos + 180)
        err = r.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        err = f"{exc.__class__.__name__}: {exc}"
    out = ler_json(w / "rastreio.json")
    res = {"fps": out.get("fps"), "resolucao": out.get("resolucao"), "achou_pct": out.get("achou_pct"),
           "mediapipe": out.get("mediapipe"), "python": out.get("python")}
    if out.get("fps") is None:
        res["erro"] = out.get("erro") or (err or "").strip()[-600:] or "o rastreamento não gravou nada"
    return res


def ler_json(p: Path) -> dict:
    try:
        objeto = json.loads(p.read_text(encoding="utf-8"))
        return objeto if isinstance(objeto, dict) else {}
    except (OSError, ValueError):
        return {}


def parar_processo(p):
    if p.poll() is None:
        if os.name == "nt":
            # Only the children launched by this benchmark, including Windows venv redirector.
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        if p.poll() is None:
            p.kill()
    p.wait(timeout=10)


def verificar_previa(s, exigir_gpu=True, segundos=None, camera=False):
    from analise import erro_transporte_cpu, numero
    import math
    minimo = max(10, math.ceil((segundos or 0) * 0.9))
    r, e = s.get("rastreio") or {}, s.get("editor") or {}
    faltou = list(s.get("faltou") or [])
    if (not numero(r.get("fps"), 0.001) or r.get("parcial") or r.get("erro")
            or not numero((r.get("ms_captura_ate_resultado") or {}).get("p95"), 0)):
        faltou.append("FPS e latência do rastreamento")
    if camera and (r.get("fonte") != "camera" or not numero((r.get("achou_pct") or {}).get("rosto"), 0.001, 100)):
        faltou.append("webcam sem detecção de rosto")
    if not numero(s.get("latencia_estimada_p95_ms"), 0):
        faltou.append("latência estimada sem intervalo do editor ou rastreamento")
    if not numero(e.get("fps"), 0.001) or e.get("passos_com_falha"):
        faltou.append("editor/Spout2")
    erro = erro_transporte_cpu(e)
    if erro:
        faltou.append(erro)
    if s.get("amostrador_parcial") or s.get("amostrador_erro"):
        faltou.append("coleta de recursos interrompida")
    if s.get("editor_rc") != 0 or s.get("rastreio_rc") != 0 or s.get("amostrador_rc") != 0:
        faltou.append("processo terminou com erro")
    cpu = s.get("cpu_pc_pct") or {}
    if not numero(s.get("amostras"), minimo) or not numero(cpu.get("p95"), 0, 100) or not numero(cpu.get("n"), minimo):
        faltou.append("amostras de CPU")
    for nome in ("editor", "rastreio"):
        proc = (s.get("processos") or {}).get(nome) or {}
        if (not numero(proc.get("segundos_com_amostra"), minimo)
                or not numero(proc.get("memoria_ws_mb_max"), 0.001)
                or not numero((proc.get("cpu_pct_do_pc") or {}).get("p95"), 0)):
            faltou.append("memória/CPU do " + nome)
    gpu = s.get("gpu3d_pc_pct") or {}
    if exigir_gpu and (not s.get("gpu_contadores") or not numero(gpu.get("p95"), 0, 100)
                       or not numero(gpu.get("n"), minimo)):
        faltou.append("contador GPU")
    if s.get("obs_aberto") is True:
        obs = (s.get("processos") or {}).get("obs")
        if s.get("obs_interrompido") and s.get("amostrador_erro"):
            faltou.append(s["amostrador_erro"])
        if not isinstance(obs, dict) or not numero(obs.get("segundos_com_amostra"), minimo):
            faltou.append("amostras insuficientes do OBS")
    elif not (s.get("receptor") or {}).get("quadros_novos"):
        faltou.append("receptor sem quadros")
    return sorted(set(faltou))


def iniciar_rastreio(py, modelos_mp, fonte, aquec, medir, w, log):
    return subprocess.Popen([str(py), "-I", str(HERE / "tools" / "p19" / "rastreio.py"),
                             "--modelos", str(modelos_mp), "--fonte", fonte,
                             "--aquecimento", str(aquec), "--segundos", str(medir),
                             "--saida", str(w / "rastreio.json")], cwd=w,
                            stdout=subprocess.DEVNULL, stderr=log)


def sem_progresso(agora, ultimo_sinal, mtime):
    return agora - ultimo_sinal > (60 if mtime is None else 25)


class ProgressoSessao:
    """Mantém a coleta ativa separada das sessões usadas para calcular metas."""

    def __init__(self, rel, saida, numero):
        self.rel = rel
        self.saida = saida
        self.numero = numero
        self.ultimo = {}
        self.proxima = 0.0

    def atualizar(self, pasta, *, forcar=False):
        import analise
        agora = time.monotonic()
        if not forcar and agora < self.proxima:
            return
        self.proxima = agora + 2
        dados = dict(self.ultimo)
        amostras = ler_json(pasta / "amostras.json")
        rastreio = ler_json(pasta / "rastreio.json")
        if amostras.get("amostras"):
            resumo = analise.sessao(amostras, [], {})
            if resumo["amostras"] >= dados.get("amostras", 0):
                for chave in ("amostras", "cpu_pc_pct", "gpu3d_pc_pct", "gpu_contadores", "processos"):
                    dados[chave] = resumo.get(chave)
        if rastreio and rastreio.get("quadros", 0) >= dados.get("rastreio", {}).get("quadros", 0):
            dados["rastreio"] = {k: rastreio[k] for k in (
                "fase", "quadros", "segundos_medidos", "fps", "ms_captura_ate_resultado",
                "falhas_leitura") if k in rastreio}
            dados["rastreio"]["parcial"] = True
        if not dados or dados == self.ultimo:
            return
        dados.update(numero=self.numero, parcial=True,
                     tipo="diagnostico" if self.numero == 0 else "sessao")
        gravar(dict(self.rel, parcial=True, coleta_em_andamento=dados), self.saida)
        self.ultimo = dados


def sessao(n: int, app: Path, exe: str, py: Path, modelos_mp: Path, modelo: Path, fonte: str, aquec: float, medir: float,
           env: dict, work: Path, *, progresso_sessao=None) -> dict:
    import analise
    w = work / f"sessao{n}"
    w.mkdir(parents=True)
    config, rel_ed, rot = w / "config", w / "automacao.json", w / "roteiro.json"
    config.mkdir()
    (config / "settings.json").write_text(json.dumps({"hasDoneQuickSetup": True, "KeepLayerFolder": "Ask"}), encoding="utf-8")
    rot.write_text(json.dumps({"saida": str(rel_ed), "passos": roteiro(modelo, HERE / "p15" / "ivt_spout.dll", aquec, medir + 5)}),
                   encoding="utf-8")
    procs: dict[str, subprocess.Popen] = {}
    pids: dict[str, int] = {}
    log_r = None
    try:
        obs = tasklist_pid("obs64.exe")
        if obs:
            pids["obs"] = obs
        else:
            procs["receptor"] = subprocess.Popen([str(HERE / "p15" / "p15_receber.exe"), "--nome", NOME_SPOUT, "--livre", "--limite-fps", "30",
                                                  "--segundos", str(aquec + medir + 25), "--saida", str(w / "receptor.json")],
                                                 cwd=HERE / "p15", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            pids["receptor"] = procs["receptor"].pid
        t0 = time.monotonic()
        procs["editor"] = subprocess.Popen([str(app / exe)], cwd=app, env=dict(env, INOCHI_CONFIG_PATH=str(config), IVT_AUTOMACAO=str(rot)),
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pids["editor"] = procs["editor"].pid
        # o rastreamento começa junto com o aquecimento do editor (o modelo já aberto)
        while time.monotonic() - t0 < 300 and procs["editor"].poll() is None:
            if any(p.get("acao") == "spout_fase" for p in ler_json(rel_ed).get("passos", [])):
                break
            time.sleep(0.5)
        s_abrir = round(time.monotonic() - t0, 1)
        log_r = (w / "rastreio.stderr").open("w", encoding="utf-8")
        procs["rastreio"] = iniciar_rastreio(py, modelos_mp, fonte, aquec, medir, w, log_r)
        pids["rastreio"] = procs["rastreio"].pid
        # Drain native diagnostics to disk, never leave a pipe unread for eleven minutes.
        # The progress file is written atomically by the actual worker, including its PID.
        rp = w / "rastreio.json"
        inicio_r = time.monotonic()
        ultimo_sinal = inicio_r
        mtime = None
        erro_r = None
        while time.monotonic() - inicio_r < aquec:
            if procs["rastreio"].poll() is not None:
                break
            if progresso_sessao:
                progresso_sessao.atualizar(w)
            progresso = ler_json(rp)
            if rp.exists():
                novo = rp.stat().st_mtime_ns
                if novo != mtime:
                    mtime, ultimo_sinal = novo, time.monotonic()
            if sem_progresso(time.monotonic(), ultimo_sinal, mtime):
                erro_r = "rastreamento sem progresso durante aquecimento"
                parar_processo(procs["rastreio"])
                break
            if progresso.get("pid_real"):
                pids["rastreio"] = progresso["pid_real"]
            time.sleep(0.2)
        amostrador = subprocess.Popen([str(py), "-I", str(HERE / "tools" / "p19" / "amostrador.py"), "--pids",
                                     ",".join(f"{k}={v}" for k, v in pids.items()), "--segundos", str(medir),
                                     "--saida", str(w / "amostras.json")], stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        procs["amostrador"] = amostrador
        prazo = time.monotonic() + medir + 60
        aviso = time.monotonic()
        while amostrador.poll() is None or procs["rastreio"].poll() is None:
            agora = time.monotonic()
            if progresso_sessao:
                progresso_sessao.atualizar(w)
            if rp.exists():
                novo = rp.stat().st_mtime_ns
                if novo != mtime:
                    mtime, ultimo_sinal = novo, agora
            if procs["rastreio"].poll() is None and sem_progresso(agora, ultimo_sinal, mtime):
                erro_r = "rastreamento sem progresso; watchdog encerrou o processo"
                parar_processo(procs["rastreio"])
            if procs["rastreio"].poll() is not None:
                parcial_r = ler_json(rp)
                if procs["rastreio"].returncode != 0 or parcial_r.get("parcial") or not parcial_r.get("fps"):
                    erro_r = erro_r or parcial_r.get("erro") or "rastreamento terminou sem resultado final válido"
                    # No need to keep an invalid session running for 10 min.
                    for k in ("amostrador", "editor", "receptor"):
                        if k in procs:
                            parar_processo(procs[k])
                    break
            if amostrador.poll() is not None and amostrador.returncode != 0:
                for k in ("rastreio", "editor", "receptor"):
                    if k in procs:
                        parar_processo(procs[k])
                break
            if agora > prazo:
                erro_r = erro_r or "tempo limite da sessão excedido"
                for k in ("rastreio", "amostrador"):
                    parar_processo(procs[k])
                break
            if agora >= aviso:
                progresso = ler_json(rp)
                print(f"    andamento: {progresso.get('fase', 'iniciando')}, "
                      f"{progresso.get('quadros', 0)} quadros de rastreamento", flush=True)
                aviso = agora + 15
            time.sleep(0.5)
        if progresso_sessao:
            progresso_sessao.atualizar(w, forcar=True)
        log_r.close()
        with (w / "rastreio.stderr").open("rb") as f:
            f.seek(max(0, (w / "rastreio.stderr").stat().st_size - 4096))
            err_r = f.read().decode("utf-8", errors="replace")
        try:
            procs["editor"].wait(timeout=120)
        except subprocess.TimeoutExpired:
            parar_processo(procs["editor"])
        if "receptor" in procs:
            try:
                procs["receptor"].wait(timeout=45)
            except subprocess.TimeoutExpired:
                parar_processo(procs["receptor"])
        amostras = ler_json(w / "amostras.json")
        rastreio = ler_json(rp)
        rc_r = procs["rastreio"].returncode
        if erro_r or rc_r != 0 or not rastreio or rastreio.get("parcial") or (rastreio.get("segundos_medidos") or 0) < medir * 0.9:
            rastreio.update({"parcial": True, "erro": erro_r or rastreio.get("erro") or
                             f"rastreamento sem relatório final (rc={rc_r})"})
        passos = ler_json(rel_ed).get("passos", [])
        out = analise.sessao(amostras, passos, rastreio, procs["editor"].returncode)
        if out["rastreio"].get("fps") is None and err_r:
            out["rastreio_stderr"] = err_r.strip()[-600:]
        out.update({"s_ate_editor_pronto": s_abrir, "editor_rc": procs["editor"].returncode, "obs_aberto": bool(obs),
                    "amostrador_rc": amostrador.returncode, "rastreio_rc": rc_r})
        if obs:
            out["obs_interrompido"] = amostras.get("obs_interrompido") is True
        out["amostrador_parcial"] = amostras.get("parcial") is not False
        if amostrador.returncode or amostras.get("erro") or out["amostrador_parcial"]:
            out["amostrador_erro"] = (amostras.get("erro") or
                f"amostrador sem relatório final válido (rc={amostrador.returncode})")[-600:]
        if "receptor" in procs:
            rx = ler_json(w / "receptor.json")
            out["receptor"] = {k: rx.get(k) for k in ("quadros_novos", "fps_recebido", "limite_fps", "maior_intervalo_ms", "buracos_acima_de_100ms")}
        return out
    finally:
        if log_r is not None and not log_r.closed:
            log_r.close()
        for proc in reversed(list(procs.values())):
            parar_processo(proc)


def plano_retomada(antigo, atual, total, repeticoes):
    """Reaproveita apenas o prefixo completo, após um novo diagnóstico."""
    if (antigo.get("parcial") is not True or antigo.get("tipo") != "benchmark"
            or antigo.get("etapa") != "P19" or antigo.get("versao") != VERSAO):
        raise ValueError("A retomada exige um benchmark P19 v3 parcial.")
    for campo in ("perfil_retomada", "commit", "executaveis_sha256", "hardware",
                  "gl", "escala", "aquecimento_s", "sessao_s", "fonte",
                  "modelo_ao_vivo", "receptor_limite_fps"):
        if atual.get(campo) is None or antigo.get(campo) != atual[campo]:
            raise ValueError(f"Configuração incompatível para retomada ({campo}).")
    sessoes = antigo.get("sessoes", [])
    if not isinstance(sessoes, list) or len(sessoes) > total:
        raise ValueError("Quantidade de sessões inválida.")
    from analise import numero
    obs = atual["preflight"]["obs_aberto"]
    validas = []
    for i, s in enumerate(sessoes, 1):
        if not isinstance(s, dict) or s.get("numero") != i:
            raise ValueError("Sessões ausentes, repetidas ou fora de ordem.")
        if (s.get("amostrador_parcial") is not False or s.get("erro_sessao")
                or not numero((s.get("rastreio") or {}).get("segundos_medidos"), atual["sessao_s"] * 0.9)
                or verificar_previa(s, exigir_gpu=atual["gl"] != "Mesa (CI)",
                                    segundos=atual["sessao_s"], camera=atual["fonte"] == "camera")):
            if i != len(sessoes):
                raise ValueError("Sessão incompleta antes de outra sessão.")
            break
        if s.get("obs_aberto") is not obs:
            raise ValueError("Uso do OBS diferente da sessão anterior.")
        validas.append(s)
    ab = antigo.get("aberturas")
    modelos = atual["perfil_retomada"]["modelos"]
    if (not isinstance(ab, dict) or set(ab) != set(modelos)
            or not all(isinstance(v, dict) and v.get("abertas") == f"{repeticoes}/{repeticoes}"
                       for v in ab.values())):
        ab = None
    return validas, ab


def perfil_retomada(a, modelos):
    return {"sessoes": a.sessoes, "aberturas": a.aberturas, "fonte": a.fonte,
            "dlls": {f.name: sha256(f) for f in (HERE / "programa").glob("*.dll")},
            "sem_ambiente": a.sem_ambiente, "modelos": {m.name: sha256(m) for m in modelos},
            "arquivos": {nome: sha256(HERE / nome) for nome in (
                "fontes-p19.json", "programa/inochi-creator.exe", "programa/inochi-creator-automacao.exe", "p15/ivt_spout.dll",
                "p15/p15_receber.exe", "tools/p19/rastreio.py", "tools/p19/amostrador.py",
                "tools/p19/analise.py", "medir.py")}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P19: medição de desempenho no PC do dono")
    ap.add_argument("--escala", type=float, default=1.0, help="encurta aquecimento e sessões (teste)")
    ap.add_argument("--sessoes", type=int, default=3)
    ap.add_argument("--aberturas", type=int, default=30)
    ap.add_argument("--fonte", default="0", help="câmera (0, 1...), vídeo ou 'sintetica'")
    ap.add_argument("--sem-pausas", action="store_true")
    ap.add_argument("--mesa", action="store_true", help="só no CI: OpenGL por software")
    ap.add_argument("--modelo-oficial", type=Path, action="append", default=[], help="só no CI: Aka/Midori locais")
    ap.add_argument("--sem-ambiente", action="store_true", help="usa o Python atual (já com mediapipe e psutil)")
    ap.add_argument("--somente-preflight", action="store_true", help="só diagnóstico curto; não repete aberturas nem sessões longas")
    ap.add_argument("--retomar", type=Path, help="relatório parcial compatível, preservado em arquivo separado")
    ap.add_argument("--saida", type=Path)
    a = ap.parse_args(argv)
    if a.sessoes < 1 or a.aberturas < 1:
        ap.error("Use pelo menos uma sessão e uma abertura.")
    anterior = None
    if a.retomar:
        if a.somente_preflight:
            ap.error("--retomar requer o teste completo")
        try:
            original = a.retomar.read_bytes()
            anterior = json.loads(original.decode("utf-8-sig"))
            if not isinstance(anterior, dict):
                raise ValueError("esperado um objeto JSON")
            origem_sha = hashlib.sha256(original).hexdigest()
        except (OSError, ValueError) as exc:
            print("Não foi possível ler o relatório parcial.", exc)
            return 2
        if (anterior.get("parcial") is not True or anterior.get("tipo") != "benchmark"
                or not anterior.get("perfil_retomada")):
            print("Relatório incompatível. Use um parcial criado com suporte à retomada.")
            return 2
        if a.saida is None:
            a.saida = a.retomar.with_name(a.retomar.stem + "-retomado.json")
    saida = (a.saida or HERE / "resultado-p19.json").resolve()
    if saida.exists():
        print("Resultado anterior existente. Escolha outro arquivo com --saida.")
        return 2
    if platform.system() != "Windows":
        print("Esta medição roda no Windows.")
        return 2
    import a06_medicao_dono as a06
    import a06_open_models as opener
    import analise
    fontes = json.loads((HERE / "fontes-p19.json").read_text(encoding="utf-8"))
    pacote = json.loads((HERE / "pacote-medicao.json").read_text(encoding="utf-8-sig"))
    aquec, medir = max(3.0, AQUECIMENTO_S * a.escala), max(20.0, SESSAO_S * a.escala)
    rel: dict = {"versao": VERSAO, "etapa": "P19", "commit": pacote.get("commit"),
                 "executaveis_sha256": pacote.get("executaveis_sha256"), "inicio": time.strftime("%Y-%m-%d %H:%M"),
                 "gl": "Mesa (CI)" if a.mesa else "GPU da máquina", "escala": a.escala,
                 "aquecimento_s": aquec, "sessao_s": medir, "fonte": "camera" if a.fonte.isdigit() else a.fonte}
    print("InochiVTuber - medição de desempenho (P19). Leva uns 50 minutos.\n", flush=True)
    print("1/5 Lendo o hardware...", flush=True)
    rel["hardware"] = a06.hardware()
    print("2/5 Preparando o ambiente do rastreamento (só na primeira vez demora)...", flush=True)
    rel["parcial"] = True
    rel["tipo"] = "somente_preflight" if a.somente_preflight else "benchmark"
    rel["receptor_limite_fps"] = 30
    gravar(rel, saida)
    py, modelos_mp, rel["ambiente"] = ambiente(fontes, HERE / "ambiente", a.sem_ambiente)
    if rel["ambiente"].get("pip_rc"):
        print("  ATENÇÃO: a instalação do MediaPipe falhou. O rastreamento não vai medir. Erro:\n   ",
              rel["ambiente"].get("pip_erro", "")[-400:], flush=True)
    for nome, ok in rel["ambiente"].get("modelos_sha256_ok", {}).items():
        if ok is not True:
            print(f"  ATENÇÃO: modelo {nome}: {ok if isinstance(ok, str) else 'SHA-256 diferente'}", flush=True)
    gravar(rel, saida)
    if rel["ambiente"].get("pip_rc") or not all(v is True for v in rel["ambiente"]["modelos_sha256_ok"].values()):
        print("Ambiente inválido. Diagnóstico interrompido antes das sessões.")
        return 1
    with tempfile.TemporaryDirectory(prefix="ivt-p19-") as td:
        work = Path(td)
        oficiais, rel["avisos"] = a06.fetch_models(work, a.modelo_oficial)
        nomes = {m.name: m for m in oficiais}
        pesado = nomes.get("Midori.inx") or nomes.get("Aka.inx") or HERE / "modelos" / "assimetrico-400.inx"
        rel["modelo_ao_vivo"] = pesado.name
        modelos = list(nomes.values()) or [pesado]
        rel["perfil_retomada"] = perfil_retomada(a, modelos)
        if anterior is not None and anterior["perfil_retomada"] != rel["perfil_retomada"]:
            print("Pacote, modelo, fonte ou opções incompatíveis. Retomada cancelada.")
            return 2
        app_info = opener.prepare_app(HERE / "programa", work, a.mesa)
        env = dict(os.environ)
        if a.mesa:
            env["GALLIUM_DRIVER"] = "llvmpipe"
        print("  Diagnóstico curto: editor, câmera, rastreamento, receptor e contadores juntos. "
              "Fique diante da câmera (cerca de 1 minuto).", flush=True)
        # Measure the idle machine with the same sampler to identify background load.
        subprocess.run([str(py), "-I", str(HERE / "tools" / "p19" / "amostrador.py"),
                        "--segundos", "5", "--saida", str(work / "baseline.json")], timeout=30)
        base = analise.sessao(ler_json(work / "baseline.json"), [], {})
        rel["baseline"] = {k: base.get(k) for k in ("amostras", "cpu_pc_pct", "gpu3d_pc_pct", "gpu_contadores")}
        rel["preflight"] = sessao(0, work / "app", "inochi-creator-automacao.exe", py, modelos_mp,
                                  pesado, a.fonte, 10, 25, env, work,
                                  progresso_sessao=ProgressoSessao(rel, saida, 0))
        rel["preflight_faltou"] = verificar_previa(rel["preflight"], exigir_gpu=not a.mesa, segundos=25, camera=a.fonte.isdigit())
        gravar(rel, saida)
        if rel["preflight_faltou"]:
            print("Diagnóstico falhou. Sessões longas não iniciadas.", rel["preflight_faltou"], flush=True)
            return 1
        if a.somente_preflight:
            rel["tipo"] = "somente_preflight"
            rel["fim"] = time.strftime("%Y-%m-%d %H:%M")
            gravar(rel, saida)
            print("Diagnóstico curto concluído; resultado parcial em", saida.name)
            return 0
        anteriores, ab_salvas = [], None
        if anterior is not None:
            try:
                anteriores, ab_salvas = plano_retomada(anterior, rel, a.sessoes, a.aberturas)
            except (TypeError, ValueError, KeyError, AttributeError) as exc:
                print("Retomada cancelada.", exc)
                return 2
            rel["retomada"] = {"origem_sha256": origem_sha, "sessoes_reutilizadas": len(anteriores),
                               "aberturas_reutilizadas": ab_salvas is not None}
            print(f"Retomada: {len(anteriores)} de {a.sessoes} sessões aproveitadas.")
        rel["sessoes"] = list(anteriores)
        if ab_salvas is not None:
            rel["aberturas"] = ab_salvas
            print("3/5 Aberturas anteriores completas. Etapa reaproveitada.")
        else:
            print(f"3/5 Abrindo {', '.join(nomes) or 'os modelos de teste'} {a.aberturas} vezes cada. Não use o PC...", flush=True)
            common = ["--out-dir", str(HERE / "programa")] + (["--mesa"] if a.mesa else [])
            opener.main(common + [x for m in modelos for x in ("--fixture", str(m))] +
                        ["--repeat", str(a.aberturas), "--settle", "3", "--output", str(work / "aberturas.json")])
            ab = ler_json(work / "aberturas.json")
            rel["aberturas"] = {r.get("fixture"): {"abertas": f"{r.get('abertas')}/{r.get('repeticoes')}",
                                                   "s_ate_janela": r.get("tempo_ate_janela_s"), "pico_mib": r.get("pico_working_set_mib")}
                                for r in ab.get("fixtures", []) if isinstance(r, dict)}
        gravar(rel, saida)
        if not a.sem_pausas and len(anteriores) < a.sessoes:
            print(f"\n4/5 Sessões restantes: {a.sessoes - len(anteriores)} de {a.sessoes}.\n"
                  " - Deixe o notebook na tomada e feche jogos e vídeos.\n"
                  " - Mantenha o OBS como estava no diagnóstico (aberto ou fechado).\n"
                  " - Sente na frente da câmera. Mexa a cabeça, as mãos e os braços de vez em quando.\n"
                  " - O editor abre e fecha sozinho a cada sessão. Não feche nada.", flush=True)
            input("Aperte Enter para começar... ")
        for n in range(len(anteriores) + 1, a.sessoes + 1):
            print(f"  sessão {n} de {a.sessoes}...", flush=True)
            progresso_sessao = ProgressoSessao(rel, saida, n)
            try:
                s = sessao(n, work / "app", "inochi-creator-automacao.exe", py, modelos_mp, pesado, a.fonte, aquec, medir,
                           env, work, progresso_sessao=progresso_sessao)
            except Exception as exc:  # noqa: BLE001 - uma sessão ruim não pode levar as outras junto
                s = analise.sessao({}, [], {"erro": "sessão interrompida"})
                if progresso_sessao.ultimo:
                    s["coleta_interrompida"] = progresso_sessao.ultimo
                s["erro_sessao"] = f"{exc.__class__.__name__}: {exc}"[:500]
                s["faltou"] = ["sessão interrompida: " + s["erro_sessao"]]
            s["faltou"] = verificar_previa(s, exigir_gpu=not a.mesa, segundos=medir, camera=a.fonte.isdigit())
            s["numero"] = n
            if s.get("obs_aberto") is not rel["preflight"].get("obs_aberto"):
                s["faltou"].append("uso do OBS mudou após o diagnóstico")
            rel["sessoes"].append(s)
            print(f"    rastreamento {s['rastreio'].get('fps')} FPS, editor {s['editor'].get('fps')} FPS, "
                  f"CPU do PC p95 {(s.get('cpu_pc_pct') or {}).get('p95')}%", flush=True)
            for f in s.get("faltou", []):
                print(f"    faltou: {f[:300]}", flush=True)
            gravar(rel, saida)
            if s["faltou"]:
                rel["combinado"] = analise.combinar(rel["sessoes"])
                rel["faltou"] = [f"sessão {n}: {f}" for f in s["faltou"]]
                rel["interrompido"] = "sessão incompleta; não repetir as restantes"
                gravar(rel, saida)
                print("Sessão incompleta. Resultados preservados; teste interrompido.")
                return 1
        rel["app"] = app_info
    try:
        rel["combinado"] = analise.combinar(rel["sessoes"])
    except Exception as exc:  # noqa: BLE001
        rel["combinado"] = {"erro": f"{exc.__class__.__name__}: {exc}"[:300]}
    try:
        rel["metas"] = analise.metas(rel["sessoes"], modelo_pesado=rel.get("modelo_ao_vivo") == "Midori.inx")
    except Exception as exc:  # noqa: BLE001 - sem análise, tudo inconclusivo, e os números brutos ficam
        rel["metas"] = {k: {"valor": None, "resultado": "inconclusiva", "erro": f"{exc.__class__.__name__}: {exc}"[:300]}
                        for k in ("M01_fps_rastreio", "M01_latencia_p95_ms", "M02_cpu_p95_minimo",
                                  "M03_memoria_editor_mb", "M03_crescimento_mb_h")}
    if not a.fonte.isdigit() or a.escala != 1.0 or a.sessoes != 3 or a.mesa:
        rel["metas"] = {k: dict(v, resultado="inconclusiva", motivo="ensaio reduzido, simulado ou sem webcam") for k, v in rel["metas"].items()}
    rel["faltou"] = [f"sessão {i}: {f}" for i, s in enumerate(rel["sessoes"], 1) for f in s.get("faltou", [])]
    gravar(rel, saida)
    print("\n5/5 Duas perguntas:", flush=True)
    perguntas = [("na_tomada", "O notebook ficou na tomada o tempo todo? (s/n)"),
                 ("travou_ou_esquentou", "Algo travou, ficou lento ou o notebook esquentou muito? (s/n, e o quê)")]
    rel["respostas"] = {k: "nao_sei" if a.sem_pausas else input(t + " ").strip()[:120] for k, t in perguntas}
    rel["fim"] = time.strftime("%Y-%m-%d %H:%M")
    rel["parcial"] = False
    texto = gravar(rel, saida)
    copiado = False
    try:
        subprocess.run(["clip"], input=texto.encode("utf-16-le"), check=True, timeout=10)
        copiado = True
    except (OSError, subprocess.SubprocessError):
        pass
    print("\nResumo:")
    for k, v in rel["metas"].items():
        print(f"  {k}: {v.get('valor')} -> {v.get('resultado')}")
    if rel["faltou"]:
        print("Ficou inconclusivo por falta de dado:")
        for f in rel["faltou"]:
            print("  -", f[:300])
    print("\nPronto. Resultado em:", saida.name)
    print("Já está copiado: cole no chat (Ctrl+V)." if copiado else "Abra o arquivo e cole o conteúdo no chat.")
    if not a.sem_pausas:
        input("\nAperte Enter para fechar.")
    return 0


def principal() -> int:
    """Erro inesperado: mostra, deixa a janela aberta e lembra que o parcial ficou gravado."""
    try:
        return main()
    except KeyboardInterrupt:
        print("\nInterrompido. Confira o último relatório salvo, se disponível.")
        return 1
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("\nFalha na medição. Confira o último relatório salvo, se disponível, e o erro acima.")
        try:
            input("\nAperte Enter para fechar.")
        except EOFError:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(principal())
