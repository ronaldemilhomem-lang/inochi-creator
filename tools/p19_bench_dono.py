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
VERSAO = 2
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
    texto = json.dumps(rel, ensure_ascii=False, indent=1)
    try:
        Path(saida).write_text(texto, encoding="utf-8")
    except OSError as exc:
        print(f"  (não consegui gravar {Path(saida).name}: {exc})", flush=True)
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
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def sessao(n: int, app: Path, exe: str, py: Path, modelos_mp: Path, modelo: Path, fonte: str, aquec: float, medir: float,
           env: dict, work: Path) -> dict:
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
    obs = tasklist_pid("obs64.exe")
    if obs:
        pids["obs"] = obs
    else:
        procs["receptor"] = subprocess.Popen([str(HERE / "p15" / "p15_receber.exe"), "--nome", NOME_SPOUT, "--livre",
                                              "--segundos", str(aquec + medir + 60), "--saida", str(w / "receptor.json")],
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
    procs["rastreio"] = subprocess.Popen([str(py), "-I", str(HERE / "tools" / "p19" / "rastreio.py"), "--modelos", str(modelos_mp),
                                          "--fonte", fonte, "--aquecimento", str(aquec), "--segundos", str(medir),
                                          "--saida", str(w / "rastreio.json")], cwd=w,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                         errors="replace")
    pids["rastreio"] = procs["rastreio"].pid
    time.sleep(aquec)
    amostrador = subprocess.run([str(py), "-I", str(HERE / "tools" / "p19" / "amostrador.py"), "--pids",
                                 ",".join(f"{k}={v}" for k, v in pids.items()), "--segundos", str(medir),
                                 "--saida", str(w / "amostras.json")], capture_output=True, text=True, timeout=medir + 120)
    try:
        _, err_r = procs["rastreio"].communicate(timeout=aquec + 120)
    except subprocess.TimeoutExpired:
        procs["rastreio"].kill()
        _, err_r = procs["rastreio"].communicate()
    try:
        procs["editor"].wait(timeout=120)
    except subprocess.TimeoutExpired:
        procs["editor"].kill()
    if "receptor" in procs:
        try:
            procs["receptor"].wait(timeout=90)
        except subprocess.TimeoutExpired:
            procs["receptor"].kill()
    amostras = ler_json(w / "amostras.json")
    rastreio = ler_json(w / "rastreio.json") or {"erro": (err_r or "")[-600:]}
    passos = ler_json(rel_ed).get("passos", [])
    out = analise.sessao(amostras, passos, rastreio, procs["editor"].returncode)
    if out["rastreio"].get("fps") is None and err_r:
        out["rastreio_stderr"] = err_r.strip()[-600:]
    out.update({"s_ate_editor_pronto": s_abrir, "editor_rc": procs["editor"].returncode, "obs_aberto": bool(obs),
                "amostrador_rc": amostrador.returncode})
    if amostrador.returncode:
        out["amostrador_erro"] = (amostrador.stderr or amostras.get("erro") or "")[-600:]
    if "receptor" in procs:
        rx = ler_json(w / "receptor.json")
        out["receptor"] = {k: rx.get(k) for k in ("quadros_novos", "fps_recebido", "maior_intervalo_ms", "buracos_acima_de_100ms")}
    return out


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
    ap.add_argument("--saida", default=str(HERE / "resultado-p19.json"))
    a = ap.parse_args(argv)
    if os.name != "nt":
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
    saida = Path(a.saida)
    rel["parcial"] = True
    py, modelos_mp, rel["ambiente"] = ambiente(fontes, HERE / "ambiente", a.sem_ambiente)
    if rel["ambiente"].get("pip_rc"):
        print("  ATENÇÃO: a instalação do MediaPipe falhou. O rastreamento não vai medir. Erro:\n   ",
              rel["ambiente"].get("pip_erro", "")[-400:], flush=True)
    for nome, ok in rel["ambiente"].get("modelos_sha256_ok", {}).items():
        if ok is not True:
            print(f"  ATENÇÃO: modelo {nome}: {ok if isinstance(ok, str) else 'SHA-256 diferente'}", flush=True)
    gravar(rel, saida)
    with tempfile.TemporaryDirectory(prefix="ivt-p19-") as td:
        work = Path(td)
        oficiais, rel["avisos"] = a06.fetch_models(work, a.modelo_oficial)
        nomes = {m.name: m for m in oficiais}
        print(f"3/5 Abrindo {', '.join(nomes) or 'os modelos de teste'} {a.aberturas} vezes cada. Não use o PC...", flush=True)
        modelos = list(nomes.values()) or [HERE / "modelos" / "assimetrico-400.inx"]
        common = ["--out-dir", str(HERE / "programa")] + (["--mesa"] if a.mesa else [])
        opener.main(common + [x for m in modelos for x in ("--fixture", str(m))] +
                    ["--repeat", str(a.aberturas), "--settle", "3", "--output", str(work / "aberturas.json")])
        ab = ler_json(work / "aberturas.json")
        rel["aberturas"] = {r.get("fixture"): {"abertas": f"{r.get('abertas')}/{r.get('repeticoes')}",
                                               "s_ate_janela": r.get("tempo_ate_janela_s"), "pico_mib": r.get("pico_working_set_mib")}
                            for r in ab.get("fixtures", []) if isinstance(r, dict)}
        gravar(rel, saida)
        pesado = nomes.get("Midori.inx") or nomes.get("Aka.inx") or HERE / "modelos" / "assimetrico-400.inx"
        rel["modelo_ao_vivo"] = pesado.name
        app_info = opener.prepare_app(HERE / "programa", work, a.mesa)
        env = dict(os.environ)
        if a.mesa:
            env["GALLIUM_DRIVER"] = "llvmpipe"
        print("  conferindo a câmera e o rastreamento (uns 20 s; fique na frente da câmera)...", flush=True)
        rel["conferencia_rastreio"] = conferir_rastreio(py, modelos_mp, a.fonte, work)
        c = rel["conferencia_rastreio"]
        if c.get("fps") is not None:
            print(f"    ok: {c['fps']} FPS, rosto em {(c.get('achou_pct') or {}).get('rosto')}% dos quadros", flush=True)
        else:
            print("    ATENÇÃO: o rastreamento não funcionou. Erro:\n    " + str(c.get("erro"))[-400:], flush=True)
            print("    Se continuar, as sessões medem o editor, mas o rastreamento fica inconclusivo.", flush=True)
        gravar(rel, saida)
        if c.get("fps") is None and not a.sem_pausas:
            if input("    Continuar mesmo assim? (s/n) ").strip().lower() not in ("s", "sim"):
                rel["interrompido"] = "dono parou depois da conferência do rastreamento"
                gravar(rel, saida)
                print("\nParado. O que já foi medido está em", saida.name, "- cole no chat.")
                input("\nAperte Enter para fechar.")
                return 1
        if not a.sem_pausas:
            print("\n4/5 Agora vêm 3 sessões de 11 minutos, como numa live (uns 35 minutos no total).\n"
                  " - Deixe o notebook na tomada e feche jogos e vídeos.\n"
                  " - Se quiser, abra o OBS com a fonte Spout2 'InochiVTuber' (como na P15).\n"
                  " - Sente na frente da câmera. Mexa a cabeça, as mãos e os braços de vez em quando.\n"
                  " - O editor abre e fecha sozinho a cada sessão. Não feche nada.", flush=True)
            input("Aperte Enter para começar... ")
        rel["sessoes"] = []
        for n in range(1, a.sessoes + 1):
            print(f"  sessão {n} de {a.sessoes}...", flush=True)
            try:
                s = sessao(n, work / "app", "inochi-creator-automacao.exe", py, modelos_mp, pesado, a.fonte, aquec, medir,
                           env, work)
            except Exception as exc:  # noqa: BLE001 - uma sessão ruim não pode levar as outras junto
                s = analise.sessao({}, [], {"erro": "sessão interrompida"})
                s["erro_sessao"] = f"{exc.__class__.__name__}: {exc}"[:500]
                s["faltou"] = ["sessão interrompida: " + s["erro_sessao"]]
            rel["sessoes"].append(s)
            print(f"    rastreamento {s['rastreio'].get('fps')} FPS, editor {s['editor'].get('fps')} FPS, "
                  f"CPU do PC p95 {(s.get('cpu_pc_pct') or {}).get('p95')}%", flush=True)
            for f in s.get("faltou", []):
                print(f"    faltou: {f[:300]}", flush=True)
            gravar(rel, saida)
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
        print("\nInterrompido. O que já foi medido ficou em resultado-p19.json.")
        return 1
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("\nDeu erro. O que já foi medido ficou em resultado-p19.json (marcado como parcial).\n"
              "Cole no chat esse arquivo e as linhas de erro acima.")
        try:
            input("\nAperte Enter para fechar.")
        except EOFError:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(principal())
