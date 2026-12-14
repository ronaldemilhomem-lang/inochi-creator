#!/usr/bin/env python3
"""P15: avatar no OBS — Spout2 com alfa, quedas e reconexão, medidos com o SDK oficial.

    python tools/p15_obs.py build --spout DIR --bin DIR [--mesa] --output build.json   (Windows, MSVC)
    python tools/p15_obs.py spout --bin DIR [--longo S] --output relatorio.json      (Windows)
    python tools/p15_obs.py resumo --report relatorio.json --output resumo.json

O remetente (tools/p15/p15_enviar.cpp) desenha com OpenGL numa janela oculta, como o editor, e
manda pelo SpoutGL. O receptor (tools/p15/p15_receber.cpp) só usa DirectX 11 (SpoutDX), como o
plug-in Spout2 do OBS, e compara cada quadro byte a byte com o esperado, inclusive o alfa
pré-multiplicado. Sem GPU (CI), o remetente usa o Mesa llvmpipe e o SDK cai no modo CPU; numa GPU
de verdade (PC do dono) ele usa o interop GL/DX.

Cenários independentes, cada um com processos que começam e terminam em tempos fixos:
- basico: 1280x720 a 60 FPS;
- cpu_forcado: o mesmo com o modo CPU ligado à força (no CI é igual; na GPU compara os dois);
- hd_1080p: 1920x1080 a 60 FPS (o custo do modo CPU);
- receptor_antes: o OBS aberto antes do editor;
- queda_remetente: o editor cai (processo morto) e volta com o mesmo nome;
- queda_receptor: o OBS cai e volta; o editor não pode travar nem atrasar;
- redimensiona: o viewport muda de tamanho três vezes;
- dois_remetentes: dois nomes ao mesmo tempo, cada receptor só vê o seu;
- nome_repetido: dois remetentes com o mesmo nome (achado, não critério);
- longo: uma sessão contínua (padrão 600 s no CI; 3.600 s no PC do dono).

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
P15 = ROOT / "tools" / "p15"
sys.path.insert(0, str(ROOT / "tools"))

# leadedge/Spout2, versão 2.007.018 (10/10/2026), BSD-2-Clause
SPOUT_REPO = "https://github.com/leadedge/Spout2.git"
SPOUT_SHA = "6b68a5b4fdeca6130b851e5f9366467a844860e5"
SPOUT_GL = ["Spout.cpp", "SpoutCopy.cpp", "SpoutDirectX.cpp", "SpoutFrameCount.cpp", "SpoutGL.cpp",
            "SpoutGLextensions.cpp", "SpoutReceiver.cpp", "SpoutSender.cpp", "SpoutSenderNames.cpp",
            "SpoutSharedMemory.cpp", "SpoutUtils.cpp"]
SPOUT_DX_COMUNS = ["SpoutCopy.cpp", "SpoutDirectX.cpp", "SpoutFrameCount.cpp", "SpoutSenderNames.cpp",
                   "SpoutSharedMemory.cpp", "SpoutUtils.cpp"]
LIBS = ["opengl32.lib", "d3d11.lib", "dxgi.lib", "user32.lib", "gdi32.lib", "winmm.lib", "shlwapi.lib",
        "comctl32.lib", "ole32.lib", "advapi32.lib", "shell32.lib", "version.lib", "psapi.lib", "comdlg32.lib",
        "winspool.lib"]
# Experimento (não é correção aprovada): o SDK só dá Flush depois de copiar para a textura
# compartilhada e solta o mutex; sem esperar a GPU, o outro lado pode copiar no meio da cópia
# (quadro com corte). Estas variantes esperam a GPU terminar (FlushWait, que o SDK já tem) antes
# de soltar o mutex: no remetente (SpoutGL::WriteTexture) e no receptor (spoutDX::ReceiveTexture).
ESPERA = {
    "SPOUTSDK/SpoutGL/SpoutGL.cpp": (
        "\t\tspoutdx.GetDX11Context()->CopyResource(m_pSharedTexture, *texture);\n"
        "\t\t// Flush after update of the shared texture on this device\n"
        "\t\tspoutdx.Flush();",
        "\t\tspoutdx.GetDX11Context()->CopyResource(m_pSharedTexture, *texture);\n"
        "\t\t// IVT P15: esperar a GPU antes de soltar o mutex\n"
        "\t\tspoutdx.FlushWait();"),
    "SPOUTSDK/SpoutDirectX/SpoutDX/SpoutDX.cpp": (
        "\t\t\t\tm_pImmediateContext->CopyResource(pTexture, m_pSharedTexture);\n"
        "\t\t\t\t// Testing has shown that Flush is needed here for the texture\n"
        "\t\t\t\t// to be immediately available for subsequent copy.\n"
        "\t\t\t\t// May be removed if the texture is not immediately copied.\n"
        "\t\t\t\t// Test for the individual application.\n"
        "\t\t\t\tm_pImmediateContext->Flush();",
        "\t\t\t\tm_pImmediateContext->CopyResource(pTexture, m_pSharedTexture);\n"
        "\t\t\t\t// IVT P15: esperar a GPU antes de soltar o mutex\n"
        "\t\t\t\tspoutdx.FlushWait(m_pd3dDevice, m_pImmediateContext);"),
}

CL = ["cl", "/nologo", "/std:c++17", "/O2", "/EHsc", "/MT", "/W3", "/DNDEBUG", "/DWIN32", "/D_WINDOWS",
      "/D_CRT_SECURE_NO_WARNINGS", "/utf-8"]

TAM = ["--largura", "1280", "--altura", "720"]


def proc(tipo: str, inicio: float, segundos: float, *args: str, matar_em: float | None = None, rotulo: str = "") -> dict:
    return {"tipo": tipo, "inicio": inicio, "segundos": segundos, "args": list(args), "matar_em": matar_em,
            "rotulo": rotulo or tipo}


def cenarios(longo: float) -> dict[str, list[dict]]:
    n = "IVT P15"
    return {
        "basico": [proc("enviar", 0, 20, "--nome", n, *TAM, "--semente", "1"),
                   proc("receber", 2, 15, "--nome", n, "--semente", "1")],
        "cpu_forcado": [proc("enviar", 0, 20, "--nome", n, *TAM, "--semente", "1", "--cpu"),
                        proc("receber", 2, 15, "--nome", n, "--semente", "1")],
        "hd_1080p": [proc("enviar", 0, 20, "--nome", n, "--largura", "1920", "--altura", "1080", "--semente", "3"),
                     proc("receber", 2, 15, "--nome", n, "--semente", "3")],
        "receptor_antes": [proc("receber", 0, 14, "--nome", n, "--semente", "1"),
                           proc("enviar", 4, 12, "--nome", n, *TAM, "--semente", "1")],
        "queda_remetente": [proc("enviar", 0, 30, "--nome", n, *TAM, "--semente", "1", matar_em=6, rotulo="enviar_morto"),
                            proc("enviar", 9, 10, "--nome", n, *TAM, "--semente", "1", rotulo="enviar_volta"),
                            proc("receber", 1, 16, "--nome", n, "--semente", "1")],
        "queda_receptor": [proc("enviar", 0, 16, "--nome", n, *TAM, "--semente", "1"),
                           proc("receber", 1, 30, "--nome", n, "--semente", "1", matar_em=6, rotulo="receber_morto"),
                           proc("receber", 9, 6, "--nome", n, "--semente", "1", rotulo="receber_volta")],
        "redimensiona": [proc("enviar", 0, 20, "--nome", n, "--semente", "4",
                              "--tamanhos", "1280x720@0,1920x1080@6,640x360@11,1281x721@15"),
                         proc("receber", 1, 18, "--nome", n, "--semente", "4")],
        "dois_remetentes": [proc("enviar", 0, 16, "--nome", n + " A", *TAM, "--semente", "5", rotulo="enviar_a"),
                            proc("enviar", 0, 16, "--nome", n + " B", "--largura", "640", "--altura", "480",
                                 "--semente", "6", rotulo="enviar_b"),
                            proc("receber", 2, 12, "--nome", n + " A", "--semente", "5", rotulo="receber_a"),
                            proc("receber", 2, 12, "--nome", n + " B", "--semente", "6", rotulo="receber_b")],
        "nome_repetido": [proc("enviar", 0, 16, "--nome", n, *TAM, "--semente", "7", rotulo="enviar_primeiro"),
                          proc("enviar", 3, 13, "--nome", n, *TAM, "--semente", "8", rotulo="enviar_segundo"),
                          proc("receber", 1, 13, "--nome", n, "--semente", "7")],
        # experimento: esperar a GPU antes de soltar o mutex (ver ESPERA)
        "espera_envio": [proc("enviar_espera", 0, 20, "--nome", n, *TAM, "--semente", "1", rotulo="enviar"),
                         proc("receber", 2, 15, "--nome", n, "--semente", "1")],
        "espera_ambos": [proc("enviar_espera", 0, 20, "--nome", n, *TAM, "--semente", "1", rotulo="enviar"),
                         proc("receber_espera", 2, 15, "--nome", n, "--semente", "1", rotulo="receber")],
        "longo": [proc("enviar", 0, longo + 8, "--nome", n, *TAM, "--semente", "9"),
                  proc("receber", 3, longo, "--nome", n, "--semente", "9")],
    }


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# --------------------------------------------------------------------------------------------
# build

def build(args) -> int:
    spout = Path(args.spout)
    bindir = Path(args.bin)
    bindir.mkdir(parents=True, exist_ok=True)
    rel: dict = {"spout_repo": SPOUT_REPO, "spout_sha": SPOUT_SHA, "passos": []}
    if not (spout / "SPOUTSDK").is_dir():
        subprocess.run(["git", "init", "-q", str(spout)], check=True)
        subprocess.run(["git", "-C", str(spout), "fetch", "-q", "--depth", "1", SPOUT_REPO, SPOUT_SHA], check=True)
        subprocess.run(["git", "-C", str(spout), "checkout", "-q", "FETCH_HEAD"], check=True)
    head = subprocess.run(["git", "-C", str(spout), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    rel["spout_head"] = head
    if head != SPOUT_SHA:
        rel["erro"] = "Spout2 fora do SHA fixado"
        Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
        return 1
    espera = bindir / "spout-espera"
    rel["experimento_espera"] = aplicar_espera(spout, espera)
    if not rel["experimento_espera"]["ok"]:
        rel["erro"] = "o trecho do experimento de espera não está no SDK fixado"
        Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
        return 1
    alvos = {}
    for raiz, suf in ((spout, ""), (espera, "_espera")):
        gl = raiz / "SPOUTSDK" / "SpoutGL"
        dx = raiz / "SPOUTSDK" / "SpoutDirectX" / "SpoutDX"
        alvos["p15_enviar" + suf] = (gl, dx, [str(P15 / "p15_enviar.cpp")] + [str(gl / f) for f in SPOUT_GL])
        alvos["p15_receber" + suf] = (gl, dx, [str(P15 / "p15_receber.cpp"), str(dx / "SpoutDX.cpp")]
                                      + [str(gl / f) for f in SPOUT_DX_COMUNS])
        if not suf:
            alvos["ivt_spout"] = (gl, dx, [str(P15 / "ivt_spout.cpp")] + [str(gl / f) for f in SPOUT_GL])
    ok = True
    for nome, (gl, dx, fontes) in alvos.items():
        obj = bindir / ("obj-" + nome)
        obj.mkdir(exist_ok=True)
        ext = ".dll" if nome == "ivt_spout" else ".exe"
        # o SpoutUtils importa TaskDialogIndirect, que só existe no comctl32 versão 6: o manifesto
        # (que o SDK pede por #pragma) tem de ir embutido; numa DLL, como recurso 2. Sem isso o
        # Windows recusa carregar (STATUS_ORDINAL_NOT_FOUND) fora da pasta do build
        manif = "/MANIFEST:EMBED,ID=2" if ext == ".dll" else "/MANIFEST:EMBED"
        cmd = CL + (["/LD"] if ext == ".dll" else []) + [f"/I{gl}", f"/I{dx}", f"/I{P15}", f"/Fo{obj}\\",
                                                         f"/Fe{bindir / (nome + ext)}"] + fontes + ["/link", manif] + LIBS
        t = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        saida = (r.stdout + r.stderr).splitlines()
        avisos = [l for l in saida if " warning " in l]
        passo = {"alvo": nome, "rc": r.returncode, "s": round(time.perf_counter() - t, 1), "avisos": len(avisos),
                 "avisos_exemplo": avisos[:15]}
        if r.returncode:
            passo["erros"] = [l for l in saida if " error " in l or "fatal" in l][:40]
            ok = False
        else:
            passo["sha256"] = sha256(bindir / (nome + ext))
        rel["passos"].append(passo)
    if args.mesa and ok:
        import a06_open_models as a06
        with tempfile.TemporaryDirectory() as td:
            arq = Path(td) / "mesa.7z"
            import urllib.request
            urllib.request.urlretrieve(a06.MESA_URL, arq)
            s = sha256(arq)
            if s != a06.MESA_SHA256:
                rel["erro"] = f"SHA-256 do Mesa divergente: {s}"
                ok = False
            else:
                subprocess.run(["7z", "e", "-y", f"-o{bindir}", str(arq)] + [f"x64\\{d}" for d in a06.MESA_DLLS],
                               check=True, capture_output=True)
                rel["mesa"] = {"url": a06.MESA_URL, "sha256": s, "dlls": list(a06.MESA_DLLS)}
    rel["ok"] = ok
    Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if ok else 1


def aplicar_espera(spout: Path, destino: Path) -> dict:
    """Copia o SDK e troca o Flush pela espera nos dois pontos (ver ESPERA)."""
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(spout / "SPOUTSDK", destino / "SPOUTSDK")
    out = {"ok": True, "arquivos": {}}
    for rel_, (antes, depois) in ESPERA.items():
        f = destino / rel_
        t = f.read_bytes().decode("utf-8")
        crlf = "\r\n" in t
        a, d = (antes.replace("\n", "\r\n"), depois.replace("\n", "\r\n")) if crlf else (antes, depois)
        n = t.count(a)
        out["arquivos"][rel_] = {"ocorrencias": n, "crlf": crlf}
        if n != 1:
            out["ok"] = False
            continue
        f.write_bytes(t.replace(a, d).encode("utf-8"))
        out["arquivos"][rel_]["sha256_depois"] = sha256(f)
    return out


# --------------------------------------------------------------------------------------------
# cenários

def rodar_cenario(bindir: Path, nome: str, procs: list[dict], work: Path) -> dict:
    env = dict(os.environ, GALLIUM_DRIVER="llvmpipe")
    t0 = time.perf_counter()
    vivos: list[tuple[dict, subprocess.Popen, Path]] = []
    pendentes = sorted(procs, key=lambda p: p["inicio"])
    resultados: list[dict] = []
    fim = max(p["inicio"] + p["segundos"] for p in procs if p["matar_em"] is None) + 30
    while pendentes or vivos:
        t = time.perf_counter() - t0
        while pendentes and pendentes[0]["inicio"] <= t:
            p = pendentes.pop(0)
            saida = work / f"{nome}-{p['rotulo']}.json"
            exe = bindir / f"p15_{p['tipo']}.exe"
            cmd = [str(exe), "--segundos", str(p["segundos"]), "--saida", str(saida)] + p["args"]
            pr = subprocess.Popen(cmd, cwd=bindir, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            p["iniciado"] = round(t, 3)
            vivos.append((p, pr, saida))
        for item in list(vivos):
            p, pr, saida = item
            if p["matar_em"] is not None and t >= p["matar_em"] and pr.poll() is None:
                pr.kill()  # TerminateProcess: queda sem limpeza, como um travamento
                p["morto_em"] = round(t, 3)
            if pr.poll() is not None or t > fim:
                if pr.poll() is None:
                    pr.kill()
                    p["estourou_tempo"] = True
                err = pr.stderr.read().decode(errors="replace")[-2000:] if pr.stderr else ""
                r = {"rotulo": p["rotulo"], "tipo": p["tipo"], "inicio": p.get("iniciado"), "rc": pr.returncode,
                     "morto_em": p.get("morto_em"), "estourou_tempo": p.get("estourou_tempo", False)}
                if saida.exists():
                    try:
                        r["relatorio"] = json.loads(saida.read_text(encoding="utf-8"))
                    except json.JSONDecodeError as e:
                        r["relatorio_invalido"] = str(e)
                if err.strip():
                    r["stderr"] = err
                resultados.append(r)
                vivos.remove(item)
        time.sleep(0.05)
    return {"processos": resultados, "segundos": round(time.perf_counter() - t0, 1)}


def _r(c: dict, rotulo: str) -> dict:
    for p in c["processos"]:
        if p["rotulo"] == rotulo:
            return p.get("relatorio") or {}
    return {}


def _rec_ok(r: dict) -> bool:
    """Recebeu quadros, nenhum corrompido (todo pixel conferido é do quadro dito no cabeçalho ou de
    um vizinho, com o alfa certo) e sem fora de ordem. O corte de quadro (metade de um, metade do
    vizinho) é do SDK sem espera pela GPU: é contado e medido à parte, e só reprova no cenário
    espera_ambos, que testa a correção."""
    v = r.get("quadros_validos", 0) if r else 0
    return v > 0 and r.get("quadros_corrompidos", 1) == 0 and r.get("cabecalho_invalido", 1) == 0 \
        and r.get("fora_de_ordem", 1) == 0


def _perda(r: dict) -> float:
    v, p = r.get("quadros_validos", 0), r.get("perdidos", 0)
    return p / (v + p) if v + p else 1.0


def avaliar(nome: str, c: dict) -> dict:
    """Critérios de cada cenário. Retorna {"aprovado": bool, "criterios": {...}}."""
    crit: dict[str, bool] = {}
    if nome in ("basico", "cpu_forcado", "hd_1080p", "longo", "espera_envio", "espera_ambos"):
        e, r = _r(c, "enviar"), _r(c, "receber")
        crit["remetente_sem_falha"] = bool(e) and e.get("falhas_envio", 1) == 0
        crit["quadros_identicos_com_alfa"] = _rec_ok(r)
        crit["perda_ate_2pct"] = bool(r) and _perda(r) <= 0.02
        crit["sem_queda"] = bool(r) and r.get("desconexoes", 1) == 0
        crit["sem_congelar_250ms"] = bool(r) and 0 < r.get("maior_intervalo_ms", 1e9) <= 250
        if nome == "espera_ambos":
            crit["sem_corte_com_espera"] = bool(r) and r.get("quadros_rasgados", 1) == 0
    elif nome == "receptor_antes":
        r = _r(c, "receber")
        crit["conecta_quando_remetente_aparece"] = _rec_ok(r) and r.get("primeiro_quadro_s", -1) >= 3.5
    elif nome == "queda_remetente":
        r, v = _r(c, "receber"), _r(c, "enviar_volta")
        crit["receptor_ve_a_queda"] = r.get("desconexoes", 0) >= 1 or r.get("atualizacoes_de_remetente", 0) >= 2
        crit["receptor_volta_sozinho"] = _rec_ok(r) and r.get("atualizacoes_de_remetente", 0) >= 2
        crit["receptor_nao_cai"] = any(p["rotulo"] == "receber" and p["rc"] in (0, 1) and not p["estourou_tempo"]
                                       for p in c["processos"])
        crit["remetente_volta_sem_falha"] = bool(v) and v.get("falhas_envio", 1) == 0
    elif nome == "queda_receptor":
        e, v = _r(c, "enviar"), _r(c, "receber_volta")
        crit["remetente_sem_falha"] = bool(e) and e.get("falhas_envio", 1) == 0
        crit["remetente_nao_atrasa"] = bool(e) and e.get("ms_send_texture", {}).get("max", 1e9) < 250
        crit["receptor_novo_recebe"] = _rec_ok(v)
    elif nome == "redimensiona":
        e, r = _r(c, "enviar"), _r(c, "receber")
        # o SDK recusa um envio em cada troca de tamanho (o remetente é recriado): aceito, contado
        crit["remetente_falha_so_na_troca"] = bool(e) and e.get("falhas_envio", 9) <= len(e.get("trocas_de_tamanho", []))
        crit["quatro_tamanhos_recebidos"] = len(r.get("tamanhos", [])) == 4
        crit["quadros_identicos_com_alfa"] = _rec_ok(r)
    elif nome == "dois_remetentes":
        crit["receptor_a_so_ve_a"] = _rec_ok(_r(c, "receber_a")) and _r(c, "receber_a").get("tamanhos") == ["1280x720"]
        crit["receptor_b_so_ve_b"] = _rec_ok(_r(c, "receber_b")) and _r(c, "receber_b").get("tamanhos") == ["640x480"]
    elif nome == "nome_repetido":
        # achado: o que acontece com dois remetentes de mesmo nome; o editor deve evitar o caso
        s, r = _r(c, "enviar_segundo"), _r(c, "receber")
        return {"aprovado": None, "achado": {
            "segundo_remetente_ok": s.get("ok"), "segundo_falhas_envio": s.get("falhas_envio"),
            "segundo_nome_final": s.get("nome"), "receptor_quadros_validos": r.get("quadros_validos"),
            "receptor_quadros_corrompidos": r.get("quadros_corrompidos"),
            "receptor_quadros_rasgados": r.get("quadros_rasgados"),
            "receptor_atualizacoes": r.get("atualizacoes_de_remetente")}}
    aprovado = bool(crit) and all(crit.values())
    for p in c["processos"]:
        if p.get("estourou_tempo"):
            crit["sem_estourar_tempo"] = aprovado = False
    return {"aprovado": aprovado, "criterios": crit}


def spout(args) -> int:
    if platform.system() != "Windows":
        raise SystemExit("o Spout2 só existe no Windows")
    bindir = Path(args.bin).resolve()
    rel: dict = {"sistema": platform.platform(), "spout_sha": SPOUT_SHA, "cenarios": {}}
    info = subprocess.run([str(bindir / "p15_enviar.exe"), "--info"], cwd=bindir, capture_output=True, text=True,
                          env=dict(os.environ, GALLIUM_DRIVER="llvmpipe"), timeout=60)
    try:
        rel["info"] = json.loads(info.stdout[info.stdout.index("{"):])  # o SDK escreve log antes
    except (json.JSONDecodeError, ValueError):
        rel["info"] = {"rc": info.returncode, "stdout": info.stdout[-2000:], "stderr": info.stderr[-2000:]}
    escolhidos = args.cenarios.split(",") if args.cenarios else list(cenarios(args.longo))
    with tempfile.TemporaryDirectory() as td:
        for nome in escolhidos:
            procs = cenarios(args.longo)[nome]
            c = rodar_cenario(bindir, nome, procs, Path(td))
            c["avaliacao"] = avaliar(nome, c)
            rel["cenarios"][nome] = c
            print(f"{nome}: {c['avaliacao'].get('aprovado')} {c['avaliacao'].get('criterios', c['avaliacao'].get('achado'))}",
                  flush=True)
            Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    aval = [c["avaliacao"]["aprovado"] for c in rel["cenarios"].values() if c["avaliacao"]["aprovado"] is not None]
    rel["aprovado"] = bool(aval) and all(aval)
    Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if rel["aprovado"] else 1


# --------------------------------------------------------------------------------------------
# editor de verdade

NOME_EDITOR = "IVT P15 Editor"
CONGELADO = (1282, 722)  # tamanho que só o quadro congelado tem: o receptor grava esse


def roteiro_editor(work: Path, modelo: Path, dll: Path, fase_s: int) -> tuple[list[dict], Path]:
    q = fase_s * 60
    dump = work / "editor-congelado.rgba"
    passos = [
        {"acao": "abrir", "arquivo": str(modelo)}, {"acao": "esperar", "quadros": 120},
        {"acao": "medir", "quadros": 300},                                    # editor sem envio
        # A: saída do tamanho do viewport (sem realocar o framebuffer do Inochi2D)
        {"acao": "spout", "dll": str(dll), "nome": NOME_EDITOR, "largura": 0, "altura": 0},
        {"acao": "spout_estado"},
        {"acao": "spout_fase", "nome": "viewport"}, {"acao": "esperar", "quadros": q},
        {"acao": "medir", "quadros": 300},
        {"acao": "spout_fim"},
        # B: saída 1280x720 própria; minimizar e voltar; congelar e gravar o que foi mandado
        {"acao": "spout", "dll": str(dll), "nome": NOME_EDITOR, "largura": 1280, "altura": 720},
        {"acao": "spout_estado"},
        {"acao": "spout_fase", "nome": "tamanho_proprio"}, {"acao": "esperar", "quadros": q},
        {"acao": "medir", "quadros": 300},
        {"acao": "janela", "estado": "minimizar"},
        {"acao": "spout_fase", "nome": "minimizada"}, {"acao": "esperar", "quadros": q},
        {"acao": "janela", "estado": "restaurar"},
        {"acao": "spout_fase", "nome": "restaurada"}, {"acao": "esperar", "quadros": 120},
        {"acao": "spout_congelar", "arquivo": str(dump), "largura": CONGELADO[0], "altura": CONGELADO[1]},
        {"acao": "spout_fase", "nome": "congelada"}, {"acao": "esperar", "quadros": 180},
        {"acao": "spout_fim"},
    ]
    return passos, dump


def editor(args) -> int:
    import a06_open_models
    import a06_roundtrip
    bindir = Path(args.bin).resolve()
    modelo = Path(args.inx).resolve()
    rel: dict = {"stage": "P15", "sistema": platform.platform(), "modelo": modelo.name}
    with tempfile.TemporaryDirectory(prefix="ivt-p15-") as td:
        work = Path(td)
        rel["app"] = a06_open_models.prepare_app(Path(args.out_dir), work, args.mesa, exe=args.exe)
        passos, dump = roteiro_editor(work, modelo, bindir / "ivt_spout.dll", args.fase)
        rx_json, rx_img = work / "receptor.json", work / "receptor-congelado.rgba"
        rx = subprocess.Popen([str(bindir / "p15_receber.exe"), "--nome", NOME_EDITOR, "--livre", "--gravar", str(rx_img),
                               "--gravar-tamanho", f"{CONGELADO[0]}x{CONGELADO[1]}", "--parar-ao-gravar",
                               "--segundos", str(args.timeout), "--saida", str(rx_json)],
                              cwd=bindir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run = a06_roundtrip.run_script(work / "app", args.exe, work / "processo", passos, args.timeout, False)
        try:
            rx.wait(timeout=30)
        except subprocess.TimeoutExpired:
            rx.kill()
        rel["processo"] = {k: run.get(k) for k in ("exit_code", "timeout", "concluido", "crashdumps", "relatorios_de_erro")}
        rel["passos"] = run["passos"]
        rel["receptor"] = json.loads(rx_json.read_text(encoding="utf-8")) if rx_json.is_file() else {"rc": rx.returncode}
        if dump.is_file() and rx_img.is_file():
            a = dump.read_bytes()
            rel["congelado"] = {"bytes": len(a), **comparar_rgba(a, rx_img.read_bytes(), *CONGELADO)}
            primeiro = rx_img.with_name(rx_img.name + ".primeiro")
            if primeiro.is_file():
                # o primeiro quadro do tamanho novo: só diagnóstico (pode ser o anterior ainda)
                rel["congelado"]["primeiro_quadro"] = comparar_rgba(a, primeiro.read_bytes(), *CONGELADO)
            if args.imagens:
                Path(args.imagens).mkdir(parents=True, exist_ok=True)
                shutil.copy2(dump, Path(args.imagens) / "p15-editor-aka.rgba")
        else:
            rel["congelado"] = {"dump": dump.is_file(), "receptor": rx_img.is_file()}
    rel["avaliacao"] = avaliar_editor(rel)
    Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if rel["avaliacao"]["aprovado"] else 1


def comparar_rgba(a: bytes, b: bytes, w: int, h: int) -> dict:
    """Compara o que o editor mandou (a) com o que o receptor leu (b), ambos RGBA de cima para
    baixo. Diz quantos bytes e pixels diferem, a maior diferença, se o alfa difere e se a imagem
    de cabeça para baixo bateria (inversão trocada)."""
    out: dict = {"bytes_receptor": len(b)}
    if len(a) != len(b) or len(a) != w * h * 4:
        out["bytes_diferentes"] = None
        return out
    import numpy as np
    x = np.frombuffer(a, np.uint8).reshape(h, w, 4).astype(np.int16)
    y = np.frombuffer(b, np.uint8).reshape(h, w, 4).astype(np.int16)
    d = np.abs(x - y)
    linhas = np.nonzero(d.any(axis=(1, 2)))[0]
    out.update({
        "bytes_diferentes": int((d > 0).sum()),
        "pixels_diferentes": int(d.any(axis=2).sum()),
        "maior_diferenca": int(d.max()),
        "bytes_diferentes_acima_de_1": int((d > 1).sum()),
        "alfa_diferente": int((d[..., 3] > 0).sum()),
        "linhas_diferentes": [int(linhas.min()), int(linhas.max())] if len(linhas) else [],
        "invertida_bateria": bool((x[::-1] == y).all()),
    })
    return out


def avaliar_editor(rel: dict) -> dict:
    passos = rel.get("passos", [])
    por = lambda a: [p for p in passos if p.get("acao") == a]  # noqa: E731
    fins, est = por("spout_fim"), por("spout_estado")
    fases = {f["nome"]: f for fim in fins for f in fim.get("fases", [])}
    crit = {
        "editor_concluiu": bool(rel.get("processo", {}).get("concluido")),
        # o SDK recusa só o quadro em que o tamanho muda (visto também sem o editor, em redimensiona)
        "duas_sessoes_sem_falha": len(fins) == 2 and all(
            f.get("ok") and f.get("falhas", 1) <= f.get("trocas_de_tamanho", 0) and f.get("quadros", 0) > 0 for f in fins),
        "estado_opengl_intacto": len(est) == 2 and all(e.get("ok") for e in est),
        "recebido_igual_ao_mandado": rel.get("congelado", {}).get("bytes_diferentes") == 0,
        "receptor_recebeu": rel.get("receptor", {}).get("quadros_novos", 0) > 0,
        # minimizado: o laço do editor continua e a saída não fica mais lenta que com a janela à
        # vista (sem GPU o número absoluto não diz nada; o OBS recebe o que o editor mandar)
        "minimizada_continua": fases.get("minimizada", {}).get("fps", 0) >= 0.9 * min(
            [fases[n]["fps"] for n in ("tamanho_proprio", "restaurada", "obs") if n in fases] or [1e9]),
    }
    return {"aprovado": all(crit.values()), "criterios": crit,
            "fps_por_fase": {k: round(v.get("fps", 0), 1) for k, v in fases.items()}}


# --------------------------------------------------------------------------------------------
# composição: Spout2 nos 4 modos do plug-in contra chroma key e captura sem alfa

def composicao(args) -> int:
    sys.path.insert(0, str(P15))
    import numpy as np
    import composicao as comp
    casos: dict = {"sintetico": comp.avatar_sintetico()}
    for item in args.rgba or []:
        caminho, tam = item.rsplit("@", 1)
        w, h = (int(x) for x in tam.split("x"))
        casos[Path(caminho).stem] = np.frombuffer(Path(caminho).read_bytes(), np.uint8).reshape(h, w, 4)
    rel: dict = {"stage": "P15", "parametros_obs_chroma": {"semelhanca": comp.OBS_SEMELHANCA, "suavidade": comp.OBS_SUAVIDADE,
                                                           "derramamento": comp.OBS_DERRAMAMENTO},
                 "casos": {}}
    for nome, prem in casos.items():
        # o Inochi2D compõe pré-multiplicado: a cor nunca passa do alfa (confere a premissa)
        rel["casos"][nome] = {"pre_multiplicado": bool((prem[..., :3] <= prem[..., 3:4]).all()),
                              "tamanho": [int(prem.shape[1]), int(prem.shape[0])], **comp.medir(prem)}
        if args.imagens:
            from PIL import Image
            Path(args.imagens).mkdir(parents=True, exist_ok=True)
            saidas = comp.compor(prem, comp.fundo_teste(*prem.shape[:2]))
            ordem = ["certo", "spout_premultiplicado", "spout_padrao", "spout_opaco", "chroma_verde", "chroma_magenta"]
            tiles = [np.clip(np.round(saidas[k] * 255), 0, 255).astype(np.uint8) for k in ordem]
            Image.fromarray(np.concatenate(tiles, axis=1)).save(Path(args.imagens) / f"p15-composicao-{nome}.png")
            rel["casos"][nome]["mosaico"] = ordem
    Path(args.output).write_text(json.dumps(rel, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({n: {k: v.get("visivel_pct_total") for k, v in c["caminhos"].items()} for n, c in rel["casos"].items()},
                     indent=1, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------------------------
# resumo

def resumir(rel: dict) -> dict:
    out: dict = {"aprovado": rel.get("aprovado"), "info": {k: rel.get("info", {}).get(k) for k in (
        "gl_renderer", "adaptador_dx11", "interop_gldx_disponivel", "modo_cpu", "versao_sdk")}, "cenarios": {}}
    for nome, c in rel.get("cenarios", {}).items():
        linha: dict = {"aprovado": c["avaliacao"].get("aprovado")}
        if "criterios" in c["avaliacao"]:
            linha["falhou"] = [k for k, v in c["avaliacao"]["criterios"].items() if not v]
        if "achado" in c["avaliacao"]:
            linha["achado"] = c["avaliacao"]["achado"]
        for p in c["processos"]:
            r = p.get("relatorio") or {}
            if p["tipo"].startswith("receber") and r:
                linha[p["rotulo"]] = {k: r.get(k) for k in (
                    "quadros_validos", "perdidos", "repetidos", "quadros_vazios", "quadros_rasgados", "quadros_corrompidos",
                    "fps_recebido",
                    "maior_intervalo_ms", "latencia_ms", "conexoes", "desconexoes", "tamanhos", "primeiro_quadro_s")}
            elif p["tipo"].startswith("enviar") and r:
                linha[p["rotulo"]] = {k: r.get(k) for k in (
                    "modo_cpu", "fps_medido", "enviados", "falhas_envio", "quadros_atrasados", "ms_send_texture")}
            else:
                linha[p["rotulo"]] = {"rc": p["rc"], "morto_em": p.get("morto_em"), "sem_relatorio": True}
        out["cenarios"][nome] = linha
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--spout", required=True)
    b.add_argument("--bin", required=True)
    b.add_argument("--mesa", action="store_true")
    b.add_argument("--output", required=True)
    s = sub.add_parser("spout")
    s.add_argument("--bin", required=True)
    s.add_argument("--longo", type=float, default=600)
    s.add_argument("--cenarios", default="")
    s.add_argument("--output", required=True)
    e = sub.add_parser("editor")
    e.add_argument("--out-dir", required=True)
    e.add_argument("--bin", required=True)
    e.add_argument("--inx", required=True)
    e.add_argument("--exe", default="inochi-creator-automacao.exe")
    e.add_argument("--mesa", action="store_true")
    e.add_argument("--fase", type=int, default=10, help="segundos de cada fase")
    e.add_argument("--timeout", type=float, default=900)
    e.add_argument("--imagens", default="")
    e.add_argument("--output", required=True)
    c = sub.add_parser("composicao")
    c.add_argument("--rgba", action="append", help="arquivo.rgba@LxA (RGBA pré-multiplicado, de cima para baixo)")
    c.add_argument("--imagens", default="")
    c.add_argument("--output", required=True)
    r = sub.add_parser("resumo")
    r.add_argument("--report", required=True)
    r.add_argument("--output", required=True)
    a = ap.parse_args()
    if a.cmd == "build":
        return build(a)
    if a.cmd == "spout":
        return spout(a)
    if a.cmd == "editor":
        return editor(a)
    if a.cmd == "composicao":
        return composicao(a)
    rel = json.loads(Path(a.report).read_text(encoding="utf-8"))
    res = resumir(rel)
    Path(a.output).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
