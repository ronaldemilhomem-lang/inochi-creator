#!/usr/bin/env python3
"""Q04: regressão contra o upstream fixado (BASE.lock -> creator.commit).

Subcomandos:

`estatico`  Confere que o código do editor só diverge do upstream onde foi revisado. Para cada
            arquivo do diff (source/, res/, dub.sdl, dub.selections.json), tira os trechos que
            só existem no build de automação (`version (InAutomation)`) e calcula o SHA-256 do
            que sobra (só as linhas trocadas, sem números de linha). O resultado tem de bater com
            docs/q04/divergencias.json, onde cada divergência tem motivo e origem. Arquivo novo
            no diff, hash diferente ou divergência registrada que sumiu reprovam: toda mudança no
            comportamento do editor normal passa por revisão aqui.

`visual`    (Windows) Abre cada modelo no editor normal do upstream e no do fork, com o mesmo
            OpenGL (Mesa no CI), o mesmo tamanho de janela e as mesmas configurações. Compara o
            que acontece (abriu, erro, queda, memória) e a imagem da janela pela M13 (>= 99% dos
            pixels com diferença <= 4/255 e SSIM >= 0,98). Antes, mede o ruído de cada build
            contra ele mesmo (duas capturas), para separar regressão de variação natural.
            docs/q04/visual.json diz com que arranjo de painéis o fork abre e que pedaço da janela
            muda de propósito (máscara, sempre com motivo, origem e data).

`resumo`    Junta os dois relatórios.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
DIVERGENCIAS = ROOT / "docs" / "q04" / "divergencias.json"
VISUAL = ROOT / "docs" / "q04" / "visual.json"
MASCARA_MAXIMA = 0.02   # da janela: máscara é para um pedaço que mudou, não para a tela
CAMINHOS = ["source", "res", "dub.sdl", "dub.selections.json"]
LARGURA, ALTURA = 960, 720   # mínimo do editor; cabe na tela 1024x768 do runner
AUTOMACAO = re.compile(r"^\s*version\s*\(\s*InAutomation\s*\)")


# --------------------------------------------------------------------------------------------
# estático

RAIZ = ROOT  # trocada nos testes por um repositório de mentira




def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=RAIZ, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def base_commit() -> str:
    return json.loads((RAIZ / "BASE.lock").read_text(encoding="utf-8"))["creator"]["commit"]


def blocos_automacao(linhas: list[str]) -> list[bool]:
    """Marca as linhas adicionadas que pertencem a um `version (InAutomation)`: a linha única
    (`version (InAutomation) import x;`) ou o bloco `{ ... }` inteiro que começa nela."""
    marca = [False] * len(linhas)
    i = 0
    while i < len(linhas):
        if not AUTOMACAO.match(linhas[i]):
            i += 1
            continue
        resto = AUTOMACAO.sub("", linhas[i]).strip()
        if resto.startswith("{") or (not resto and i + 1 < len(linhas) and linhas[i + 1].strip().startswith("{")):
            prof, j = 0, i
            while j < len(linhas):
                prof += linhas[j].count("{") - linhas[j].count("}")
                if prof <= 0 and "{" in "".join(linhas[i:j + 1]):
                    break
                j += 1
            if j < len(linhas):
                for k in range(i, j + 1):
                    marca[k] = True
                i = j + 1
                continue
        elif resto:
            marca[i] = True   # declaração ou comando de uma linha
        i += 1
    return marca


def blocos_config_automacao(linhas: list[str]) -> list[bool]:
    """dub.sdl: `configuration "...-automacao" { ... }` inteiro só existe para o build de testes."""
    marca = [False] * len(linhas)
    i = 0
    while i < len(linhas):
        if re.match(r'^\s*configuration\s+"[^"]*automacao"\s*\{', linhas[i]):
            prof, j = 0, i
            while j < len(linhas):
                prof += linhas[j].count("{") - linhas[j].count("}")
                if prof <= 0:
                    break
                j += 1
            for k in range(i, min(j, len(linhas) - 1) + 1):
                marca[k] = True
            i = j + 1
            continue
        i += 1
    return marca


def comentario(linha: str) -> bool:
    """Linha só de comentário (D ou SDL): não muda o comportamento."""
    t = linha.strip()
    return t.startswith("//") or t.startswith("/*") or t.startswith("*") or t.startswith("+/")


def hunks(diff: str) -> list[dict]:
    out, cur = [], None
    for linha in diff.splitlines():
        if linha.startswith("@@"):
            cur = {"cabecalho": linha, "menos": [], "mais": []}
            out.append(cur)
        elif cur is not None and linha.startswith("-") and not linha.startswith("---"):
            cur["menos"].append(linha[1:])
        elif cur is not None and linha.startswith("+") and not linha.startswith("+++"):
            cur["mais"].append(linha[1:])
    return out


def divergencia(caminho: str, base: str) -> dict:
    """O que sobra do diff de um arquivo fora do build de automação, e o hash disso."""
    diff = git("diff", "--no-color", "-U0", base, "HEAD", "--", caminho)
    novo = git("show", f"HEAD:{caminho}") if git("ls-tree", "HEAD", "--", caminho).strip() else ""
    # módulo inteiro só da automação: `version (InAutomation):` no topo
    if novo and not git("ls-tree", base, "--", caminho).strip() and \
            any(re.match(r"^\s*version\s*\(\s*InAutomation\s*\)\s*:", ln) for ln in novo.splitlines()[:400]):
        return {"so_automacao": True, "linhas": 0, "sha256": None}
    resto: list[str] = []
    automacao = 0
    for h in hunks(diff):
        marca = blocos_automacao(h["mais"])
        if caminho.endswith(".sdl"):
            marca = [a or b for a, b in zip(marca, blocos_config_automacao(h["mais"]))]
        automacao += sum(marca)
        mais = [ln for ln, m in zip(h["mais"], marca) if not m and ln.strip() and not comentario(ln)]
        menos = [ln for ln in h["menos"] if ln.strip() and not comentario(ln)]
        if mais or menos:
            resto += ["-" + ln.rstrip() for ln in menos] + ["+" + ln.rstrip() for ln in mais]
    if not resto:
        return {"so_automacao": True, "linhas": 0, "linhas_automacao": automacao, "sha256": None}
    return {"so_automacao": False, "linhas": len(resto), "linhas_automacao": automacao,
            "sha256": hashlib.sha256("\n".join(resto).encode("utf-8")).hexdigest()}


def estatico(base: str | None = None, registro: Path = DIVERGENCIAS) -> dict:
    base = base or base_commit()
    reg = json.loads(registro.read_text(encoding="utf-8"))["divergencias"]
    arquivos = [ln.split("\t") for ln in git("diff", "--name-status", "--no-renames", base, "HEAD", "--", *CAMINHOS).splitlines() if ln]
    rel: dict = {"base": base, "head": git("rev-parse", "HEAD").strip(), "arquivos": {}, "problemas": []}
    vistos = set()
    for estado, caminho in arquivos:
        d = divergencia(caminho, base) if estado != "D" else {"so_automacao": False, "removido": True,
                                                                 "sha256": "removido"}
        d["estado_git"] = estado
        rel["arquivos"][caminho] = d
        if d["so_automacao"]:
            continue
        vistos.add(caminho)
        r = reg.get(caminho)
        if r is None:
            rel["problemas"].append(f"{caminho}: diverge do upstream e não está em divergencias.json")
        elif r.get("sha256") != d["sha256"]:
            rel["problemas"].append(f"{caminho}: a divergência mudou desde a revisão ({r.get('sha256', '')[:12]} -> "
                                    f"{(d['sha256'] or '')[:12]}); revise e atualize divergencias.json")
        else:
            d["motivo"], d["origem"] = r.get("motivo"), r.get("origem")
    for caminho in sorted(set(reg) - vistos):
        rel["problemas"].append(f"{caminho}: registrado em divergencias.json mas não diverge mais (tire do registro)")
    rel["divergencias_revisadas"] = len(vistos) - sum(1 for p in rel["problemas"] if "não está" in p or "mudou" in p)
    rel["so_automacao"] = sorted(c for c, d in rel["arquivos"].items() if d["so_automacao"])
    rel["aprovado"] = not rel["problemas"]
    return rel


# --------------------------------------------------------------------------------------------
# visual (Windows)

def capturar(hwnd: int) -> tuple[bytes, int, int, str]:
    """Área cliente da janela em RGBA (de cima para baixo). PrintWindow com o conteúdo
    renderizado; se vier tudo preto, copia da tela (a janela está na frente)."""
    import ctypes
    from ctypes import wintypes
    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    # tipos explícitos: sem eles os handles de 64 bits estouram o int do ctypes
    H, HDC = wintypes.HANDLE, wintypes.HDC
    u.GetDC.argtypes, u.GetDC.restype = [wintypes.HWND], HDC
    u.ReleaseDC.argtypes = [wintypes.HWND, HDC]
    u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.PrintWindow.argtypes, u.PrintWindow.restype = [wintypes.HWND, HDC, wintypes.UINT], wintypes.BOOL
    g.CreateCompatibleDC.argtypes, g.CreateCompatibleDC.restype = [HDC], HDC
    g.CreateDIBSection.argtypes = [HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), H, wintypes.DWORD]
    g.CreateDIBSection.restype = wintypes.HBITMAP
    g.SelectObject.argtypes, g.SelectObject.restype = [HDC, H], H
    g.BitBlt.argtypes = [HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, HDC, ctypes.c_int, ctypes.c_int,
                         wintypes.DWORD]
    g.DeleteObject.argtypes = [H]
    g.DeleteDC.argtypes = [HDC]
    r = wintypes.RECT()
    u.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top

    class BMIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
    bi = BMIH(ctypes.sizeof(BMIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    hdc = u.GetDC(wintypes.HWND(hwnd))
    mem = g.CreateCompatibleDC(hdc)
    bits = ctypes.c_void_p()
    bmp = g.CreateDIBSection(hdc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
    g.SelectObject(mem, bmp)
    metodo = "PrintWindow"
    ok = u.PrintWindow(wintypes.HWND(hwnd), mem, 3)  # PW_CLIENTONLY | PW_RENDERFULLCONTENT
    buf = ctypes.string_at(bits, w * h * 4)
    if not ok or not any(buf[i] for i in range(0, len(buf), 4093)):
        g.BitBlt(mem, 0, 0, w, h, hdc, 0, 0, 0x00CC0020)  # SRCCOPY
        buf = ctypes.string_at(bits, w * h * 4)
        metodo = "BitBlt"
    g.DeleteObject(bmp)
    g.DeleteDC(mem)
    u.ReleaseDC(wintypes.HWND(hwnd), hdc)
    px = bytearray(buf)
    px[0::4], px[2::4] = buf[2::4], buf[0::4]
    px[3::4] = b"\xff" * (w * h)
    return bytes(px), w, h, metodo


def arranjo() -> tuple[dict, Path]:
    """Configurações e imgui.ini para o fork abrir com os painéis no lugar em que o upstream abre."""
    a = json.loads(VISUAL.read_text(encoding="utf-8"))["arranjo"]
    return a["ajustes"], ROOT / a["arquivo"]


def mascaras() -> list[list[int]]:
    return [m["retangulo"] for m in json.loads(VISUAL.read_text(encoding="utf-8"))["mascaras"]]


def validar_visual(doc: dict) -> list[str]:
    problemas = []
    for i, x in enumerate([doc["arranjo"], *doc["mascaras"]]):
        problemas += [f"visual.json, item {i}: falta '{c}'" for c in ("motivo", "origem", "data") if not x.get(c)]
    if not (ROOT / doc["arranjo"]["arquivo"]).is_file():
        problemas.append("visual.json: o arquivo do arranjo não existe")
    area = 0
    for m in doc["mascaras"]:
        x, y, l, h = m["retangulo"]
        if min(x, y) < 0 or min(l, h) <= 0 or x + l > LARGURA or y + h > ALTURA:
            problemas.append(f"visual.json: máscara fora da janela {m['retangulo']}")
        area += l * h
    if area > MASCARA_MAXIMA * LARGURA * ALTURA:
        problemas.append("visual.json: máscaras cobrem mais de 2% da janela")
    return problemas


def janela(pid: int, titulos: tuple[str, ...]) -> int | None:
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    achou: list[int] = []
    cb_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        dono = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(dono))
        if dono.value == pid and u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            b = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, b, n + 1)
            if any(t in b.value for t in titulos):
                achou.append(hwnd)
        return True
    u.EnumWindows(cb_t(cb), 0)
    return achou[0] if achou else None



ACHADOS_CONHECIDOS = {"aberto": "Q02-SER-VALIDA", "queda": "A06-QC09-RELATORIO"}


def reacao_invalido(estados, quedas):
    """Compara a reação dos dois builds a um arquivo inválido. Aprovado = mesma reação."""
    mesma = len(set(estados.values())) == 1 and ("upstream" in quedas) == ("fork" in quedas)
    achados = sorted({ACHADOS_CONHECIDOS["aberto"] for e in estados.values() if e == "aberto"}
                     | ({ACHADOS_CONHECIDOS["queda"]} if quedas else set()))
    return {"mesma_reacao": mesma, "achados_do_upstream": achados if mesma else [], "aprovado": mesma}


def abrir_e_capturar(app: Path, modelo: Path, work: Path, espera: float, timeout: float = 180,
                      como_upstream: bool = False) -> dict:
    import a06_open_models as ao
    work.mkdir(parents=True)
    config = work / "config"
    config.mkdir()
    ajustes: dict = {}
    if como_upstream:
        ajustes, ini = arranjo()
        shutil.copyfile(ini, config / "imgui.ini")
    (config / "settings.json").write_text(json.dumps(dict(ao.SETTINGS, WinW=LARGURA, WinH=ALTURA, WinMax=False, **ajustes)),
                                          encoding="utf-8")
    copia = work / "modelo" / modelo.name
    copia.parent.mkdir()
    shutil.copy2(modelo, copia)
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(config), GALLIUM_DRIVER="llvmpipe")
    antes = ao._dumps()
    quer = ao.expected_titles(copia)
    t0 = time.perf_counter()
    p = subprocess.Popen([str(app / "inochi-creator.exe"), str(copia)], cwd=app, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out: dict = {"estado": "tempo_esgotado", "titulos": []}
    try:
        hwnd = None
        while time.perf_counter() - t0 < timeout:
            if p.poll() is not None:
                out["estado"] = f"saiu_{p.returncode}"
                break
            for t in ao._window_titles(p.pid):
                if t not in out["titulos"]:
                    out["titulos"].append(t)
            hwnd = janela(p.pid, quer)
            if hwnd:
                out.update(estado="aberto", s_ate_janela=round(time.perf_counter() - t0, 2))
                break
            time.sleep(0.1)
        if hwnd and espera >= 0:
            time.sleep(espera)
            a, w, h, m = capturar(hwnd)
            time.sleep(1.0)
            b, w2, h2, _ = capturar(hwnd)
            out.update(largura=w, altura=h, metodo=m, imagem=a, imagem_2=b if (w2, h2) == (w, h) else None)
            pico, priv = ao._memory_mib(p.pid)
            out["pico_mib"] = round(pico, 1) if pico else None
            if p.poll() is not None:
                out["estado"] = f"saiu_depois_de_abrir_{p.returncode}"
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(30)
    out["crashdumps"] = sorted(ao._dumps() - antes)
    out["copia_intacta"] = ao.sha256(copia) == ao.sha256(modelo)
    return out


def png(caminho: Path, px: bytes, w: int, h: int) -> None:
    from PIL import Image
    Image.frombytes("RGBA", (w, h), px).convert("RGB").save(caminho)


def diferenca(a: bytes, b: bytes) -> bytes:
    """Mapa da diferença: preto onde igual, vermelho onde passa de 4/255."""
    out = bytearray(len(a))
    for i in range(0, len(a), 4):
        d = max(abs(a[i] - b[i]), abs(a[i + 1] - b[i + 1]), abs(a[i + 2] - b[i + 2]))
        out[i], out[i + 3] = (255 if d > 4 else min(255, d * 40)), 255
    return bytes(out)


def visual(a) -> dict:
    import a06_open_models as ao
    from a06_roundtrip import compare_rgba
    from q05_visual import aplicar_mascaras
    rel: dict = {"etapa": "Q04", "largura_janela": LARGURA, "altura_janela": ALTURA, "espera_s": a.espera, "mascaras": mascaras(), "modelos": {}}
    imgs = Path(a.imagens) if a.imagens else None
    if imgs:
        imgs.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ivt-q04-") as td:
        work = Path(td)
        apps = {}
        for nome, d in (("upstream", a.original), ("fork", a.fork)):
            w = work / nome
            w.mkdir()
            rel[f"app_{nome}"] = ao.prepare_app(Path(d), w, a.mesa)
            apps[nome] = w / "app"
        for modelo in [Path(m) for m in a.modelo]:
            linha: dict = {}
            caps = {}
            for nome, app in apps.items():
                r = abrir_e_capturar(app, modelo, work / "runs" / f"{modelo.stem}-{nome}", a.espera,
                                     como_upstream=nome == "fork")
                caps[nome] = r
                linha[nome] = {k: v for k, v in r.items() if not k.startswith("imagem")}
                if r.get("imagem") and r.get("imagem_2"):
                    linha[nome]["ruido_proprio"] = {k: v for k, v in compare_rgba(r["imagem"], r["imagem_2"], r["largura"], r["altura"]).items()
                                                    if k in ("pixels_dentro_4", "ssim_blocos_8", "identico")}
            u, f = caps["upstream"], caps["fork"]
            linha["mesmo_resultado"] = u["estado"] == f["estado"] and not u["crashdumps"] and not f["crashdumps"]
            if u.get("imagem") and f.get("imagem"):
                if (u["largura"], u["altura"]) == (f["largura"], f["altura"]):
                    fork = aplicar_mascaras(u["imagem"], f["imagem"], u["largura"], u["altura"], mascaras())
                    linha["m13"] = compare_rgba(u["imagem"], fork, u["largura"], u["altura"])
                    linha["sem_mascara"] = {k: v for k, v in compare_rgba(u["imagem"], f["imagem"], u["largura"], u["altura"]).items()
                                            if k in ("pixels_dentro_4", "ssim_blocos_8")}
                    if imgs:
                        for nome, c in (("upstream", u), ("fork", f)):
                            png(imgs / f"q04-{modelo.stem}-{nome}.png", c["imagem"], c["largura"], c["altura"])
                        png(imgs / f"q04-{modelo.stem}-diferenca.png", diferenca(u["imagem"], f["imagem"]), u["largura"], u["altura"])
                else:
                    linha["m13"] = {"comparavel": False, "motivo": "janelas de tamanhos diferentes", "aprovado": False}
            linha["aprovado"] = bool(linha["mesmo_resultado"] and (linha.get("m13") or {}).get("aprovado")
                                     or (linha["mesmo_resultado"] and u["estado"] != "aberto"))
            rel["modelos"][modelo.name] = linha
            print(json.dumps({"modelo": modelo.name, "upstream": u["estado"], "fork": f["estado"],
                              "m13": {k: (linha.get("m13") or {}).get(k) for k in ("pixels_dentro_4", "ssim_blocos_8", "aprovado")}}),
                  flush=True)
        # arquivos inválidos: regressão é o fork reagir diferente do upstream (mesmo estado,
        # e cai nos dois ou em nenhum). O que o upstream já faz de errado vira achado, não regressão:
        # abrir arquivo inválido é o Q02-SER-VALIDA; o relatório de erro com saída 0xC0000005 é o
        # A06-QC09-RELATORIO.
        rel["invalidos"] = {}
        for inv in [Path(m) for m in (a.invalido or [])]:
            r = {nome: abrir_e_capturar(app, inv, work / "inv" / f"{inv.stem}-{nome}", -1, timeout=a.timeout_invalido)
                 for nome, app in apps.items()}
            estados = {n: x["estado"] for n, x in r.items()}
            quedas = {n: x["crashdumps"] for n, x in r.items() if x["crashdumps"]}
            rel["invalidos"][inv.name] = {"estados": estados, "quedas": quedas,
                                          **reacao_invalido(estados, quedas)}
    rel["aprovado"] = (all(x["aprovado"] for x in rel["modelos"].values()) and bool(rel["modelos"])
                       and all(x["aprovado"] for x in rel["invalidos"].values()))
    return rel


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("estatico")
    e.add_argument("--base")
    e.add_argument("--output", required=True)
    v = sub.add_parser("visual")
    v.add_argument("--original", required=True, help="pasta out/ do build do upstream")
    v.add_argument("--fork", required=True, help="pasta out/ do build do fork")
    v.add_argument("--modelo", action="append", required=True)
    v.add_argument("--invalido", action="append", default=[])
    v.add_argument("--timeout-invalido", type=float, default=20.0)
    v.add_argument("--espera", type=float, default=8.0)
    v.add_argument("--mesa", action="store_true")
    v.add_argument("--imagens")
    v.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "estatico":
        rel = estatico(a.base)
    else:
        if os.name != "nt":
            print("o visual roda no Windows", file=sys.stderr)
            return 2
        rel = visual(a)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rel.get(k) for k in ("aprovado", "problemas", "so_automacao") if k in rel}, ensure_ascii=False))
    return 0 if rel["aprovado"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
