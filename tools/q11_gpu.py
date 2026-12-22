#!/usr/bin/env python3
"""Q11 (rascunho): compatibilidade de GPU sem ter as placas na mão.

Três partes:

1. `mapa`: lê as ligações do OpenGL fixadas (i2d-opengl, em .deps/) e monta, para cada função
   gl*, o que ela exige: uma versão do núcleo (3.2, 3.3, 4.x), uma extensão (com a função has*()
   que diz se ela veio) ou "obsoleta" (não existe no perfil core que o editor pede). Grava em
   docs/q11/mapa-gl.json, para o CI não precisar das dependências.

2. `inventario`/`conferir`: acha cada chamada gl* no editor (source/), nos protótipos que entram no
   build de automação (tools/p07, p08, p10, p15, q13) e no SDK (.deps/inochi2d, quando existe) e
   cruza com o mapa. O editor pede um contexto core 3.3
   (source/creator/core/package.d); a conferência segue mais rígida, a partir de 3.1. Com bindbc, uma função que o contexto não tem fica com o
   ponteiro NULO: chamá-la derruba o editor no endereço 0, sem mensagem. São achados:
   - acima de 3.1/3.2 sem conferir a versão do contexto;
   - extensão sem conferir has*() por perto;
   - obsoleta (no core ela nunca é carregada);
   - função que o mapa não conhece.
   `conferir` reprova o CI só com achado novo (fora de docs/q11/conhecidos.json).

3. `editor` (CI Windows com Mesa): abre o editor com o OpenGL forçado para versões menores e sem
   extensões (MESA_GL_VERSION_OVERRIDE / MESA_EXTENSION_OVERRIDE) e anota se abriu, recusou com
   mensagem ou caiu. É o "fallback" da Q11 medido sem hardware.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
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
MAPA = ROOT / "docs" / "q11" / "mapa-gl.json"
CONHECIDOS = ROOT / "docs" / "q11" / "conhecidos.json"
FONTES_EDITOR = ("source", "tools/p07", "tools/p08", "tools/p10", "tools/p15", "tools/q13")
CONTEXTO_PEDIDO = (3, 2)
CONTEXTO_RESERVA = (3, 1)
JANELA_GUARDA = 25     # linhas acima da chamada onde se procura a conferência
GUARDAS_VERSAO = re.compile(r"(?:GLSupport\.gl|g_GlVersion\s*>=\s*)(\d)(\d)0?\b")
# variáveis que o código usa no lugar da has*() (copiadas dela uma vez, na inicialização)
APELIDOS_HAS = {"hasKHRBlendEquationAdvanced": ("inAdvancedBlending",),
                "hasKHRBlendEquationAdvancedCoherent": ("inAdvancedBlendingCoherent", "inAdvancedBlending")}
NAO_SAO_GL = {"glTF"}   # palavras em comentário/documentação
CHAMADA = re.compile(r"(?<![\w.])(gl[A-Z]\w*)\s*\(")
DECL = re.compile(r"bind\w*Symbol\(\s*(?:\w+\s*,\s*)?cast\(void\*\*\)\s*&(gl\w+)")
HAS = re.compile(r"bool\s+(has\w+)\s*\(\s*\)")


# ---------------------------------------------------------------- mapa das ligações

def mapa(deps: Path) -> dict:
    """{função: {"exige": "3.3" | "extensao" | "obsoleta" | "1.1".., "has": nome?, "arquivo": ...}}"""
    base = deps / "i2d-opengl" / "source" / "bindbc" / "opengl" / "bind"
    if not base.is_dir():
        raise SystemExit(f"sem as ligações do OpenGL em {base} (rode tools/pinned_deps.py fetch)")
    out: dict = {}
    for f in sorted(base.rglob("*.d")):
        rel = f.relative_to(base).as_posix()
        texto = f.read_text(encoding="utf-8", errors="replace")
        m = re.fullmatch(r"gl(\d)(\d)\.d", f.name)
        for linha_has, (tipo, nome) in _decls_com_has(texto):
            if nome in out:
                continue
            if rel.startswith("dep/"):
                ex = {"exige": "obsoleta"}
            elif m:
                ex = {"exige": f"{m.group(1)}.{m.group(2)}"}
            elif rel.startswith("arb/core_"):
                v = re.search(r"core_(\d)(\d)", rel)
                ex = {"exige": f"{v.group(1)}.{v.group(2)}", "ou_extensao": linha_has}
            else:
                ex = {"exige": "extensao", "has": linha_has}
            ex["arquivo"] = rel
            out[nome] = ex
    return dict(sorted(out.items()))


def _decls_com_has(texto: str):
    """Cada declaração de função com a última has*() declarada antes dela no arquivo."""
    eventos = [(m.start(), "has", m.group(1)) for m in HAS.finditer(texto)]
    eventos += [(m.start(), "decl", m.group(1)) for m in DECL.finditer(texto)]
    atual = None
    for _, tipo, nome in sorted(eventos):
        if tipo == "has":
            atual = nome
        else:
            yield atual, (tipo, nome)


# ---------------------------------------------------------------- inventário

def versao(s: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d)\.(\d)", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def chamadas(raizes: list[Path], base: Path) -> list[dict]:
    out = []
    for raiz in raizes:
        if not raiz.exists():
            continue
        for f in sorted(raiz.rglob("*.d")):
            linhas = f.read_text(encoding="utf-8", errors="replace").splitlines()
            for i, l in enumerate(linhas):
                s = l.lstrip()
                if s.startswith("//") or s.startswith("*"):
                    continue
                for m in CHAMADA.finditer(l.split("//")[0]):
                    out.append({"funcao": m.group(1), "arquivo": f.relative_to(base).as_posix(), "linha": i + 1,
                                "contexto": "\n".join(linhas[max(0, i - JANELA_GUARDA):i + 1])})
    return out


def classificar(cs: list[dict], mp: dict) -> list[dict]:
    achados = []
    for c in cs:
        f = c["funcao"]
        info = mp.get(f)
        ctx = c["contexto"]
        base = {"funcao": f, "onde": f"{c['arquivo']}:{c['linha']}"}
        if info is None:
            # gl* que não é OpenGL (funções do próprio projeto com nome glXxx) não entram
            if f in NAO_SAO_GL or f.startswith(("glfw", "glad", "glm")):
                continue
            achados.append(dict(base, tipo="desconhecida", exige=None))
            continue
        ex = info["exige"]
        if ex == "obsoleta":
            achados.append(dict(base, tipo="obsoleta", exige="perfil compatibilidade"))
        elif ex == "extensao":
            h = info.get("has")
            if not h or not any(n in ctx for n in (h,) + APELIDOS_HAS.get(h, ())):
                achados.append(dict(base, tipo="extensao_sem_conferir", exige=h))
        else:
            v = versao(ex)
            # conferência da versão por perto que cubra o que a função exige (g_GlVersion >= 330 etc.)
            guardada = any((int(a), int(b)) >= v for a, b in GUARDAS_VERSAO.findall(ctx)) if v else False
            if v and v > CONTEXTO_RESERVA and not guardada and not (info.get("ou_extensao") or "-") in ctx:
                achados.append(dict(base, tipo="acima_do_contexto", exige=ex,
                                    risco="cai no contexto 3.1 de reserva" if v <= CONTEXTO_PEDIDO
                                    else f"cai se o driver der só {CONTEXTO_PEDIDO[0]}.{CONTEXTO_PEDIDO[1]}"))
    # um achado por função e lugar
    vistos, unicos = set(), []
    for a in achados:
        k = (a["funcao"], a["onde"])
        if k not in vistos:
            vistos.add(k)
            unicos.append(a)
    return unicos


def resumo(cs: list[dict], mp: dict) -> dict:
    usadas = sorted({c["funcao"] for c in cs if c["funcao"] in mp})
    maior = max((versao(mp[f]["exige"]) for f in usadas if versao(mp[f]["exige"])), default=None)
    por_exige: dict = {}
    for f in usadas:
        por_exige.setdefault(mp[f]["exige"], []).append(f)
    return {"funcoes_usadas": len(usadas), "chamadas": len(cs),
            "maior_versao_do_nucleo": f"{maior[0]}.{maior[1]}" if maior else None,
            "por_exigencia": {k: sorted(v) for k, v in sorted(por_exige.items())}}


def inventario(deps: Path | None) -> dict:
    mp = json.loads(MAPA.read_text(encoding="utf-8"))["funcoes"]
    raizes = [ROOT / r for r in FONTES_EDITOR]
    sdk = deps / "inochi2d" / "source" if deps else None
    cs = chamadas(raizes, ROOT)
    out = {"editor": {"resumo": resumo(cs, mp), "achados": classificar(cs, mp)}}
    if sdk and sdk.is_dir():
        cs2 = chamadas([sdk], deps)
        out["sdk_inochi2d"] = {"resumo": resumo(cs2, mp), "achados": classificar(cs2, mp)}
    return out


def chave(a: dict) -> str:
    # sem número de linha: mudar o arquivo de lugar não vira achado novo
    return f"{a['tipo']}:{a['funcao']}:{a['onde'].rsplit(':', 1)[0]}"


def conferir(inv: dict) -> list[str]:
    conhecidos = json.loads(CONHECIDOS.read_text(encoding="utf-8")) if CONHECIDOS.exists() else {"achados": {}}
    erros = []
    for parte, d in inv.items():
        for a in d["achados"]:
            if chave(a) not in conhecidos["achados"]:
                erros.append(f"{parte}: achado novo {chave(a)} ({a['onde']}, exige {a.get('exige')})")
    sobra = set(conhecidos["achados"]) - {chave(a) for d in inv.values() for a in d["achados"]}
    for k in sorted(sobra):
        # só vale para o que foi conferido nesta rodada (o SDK só existe com .deps)
        if "sdk_inochi2d" in inv or not k.split(":")[2].startswith("inochi2d/"):
            erros.append(f"conhecido que não aparece mais (tirar de conhecidos.json): {k}")
    return erros


# ---------------------------------------------------------------- editor com OpenGL forçado (Windows/Mesa)

PERFIS = [
    {"id": "mesa-padrao", "env": {}},
    {"id": "gl-3.3", "env": {"MESA_GL_VERSION_OVERRIDE": "3.3", "MESA_GLSL_VERSION_OVERRIDE": "330"}},
    {"id": "gl-3.2", "env": {"MESA_GL_VERSION_OVERRIDE": "3.2", "MESA_GLSL_VERSION_OVERRIDE": "150"}},
    {"id": "gl-3.1", "env": {"MESA_GL_VERSION_OVERRIDE": "3.1", "MESA_GLSL_VERSION_OVERRIDE": "140"}},
    {"id": "gl-3.0", "env": {"MESA_GL_VERSION_OVERRIDE": "3.0", "MESA_GLSL_VERSION_OVERRIDE": "130"}},
    {"id": "gl-2.1", "env": {"MESA_GL_VERSION_OVERRIDE": "2.1", "MESA_GLSL_VERSION_OVERRIDE": "120"}},
    {"id": "sem-blend-avancado", "env": {"MESA_EXTENSION_OVERRIDE":
                                         "-GL_KHR_blend_equation_advanced -GL_KHR_blend_equation_advanced_coherent"}},
    {"id": "sem-anisotropico", "env": {"MESA_EXTENSION_OVERRIDE": "-GL_ARB_texture_filter_anisotropic -GL_EXT_texture_filter_anisotropic"}},
]


def rodar_perfil(app: Path, exe: str, modelo: Path, perfil: dict, work: Path, timeout: float) -> dict:
    sys.path.insert(0, str(ROOT / "tools"))
    import a06_open_models as opener
    w = work / perfil["id"]
    (w / "config").mkdir(parents=True)
    (w / "config" / "settings.json").write_text(json.dumps(opener.SETTINGS), encoding="utf-8")
    copia = w / modelo.name
    shutil.copyfile(modelo, copia)
    os.chmod(copia, 0o644)
    rot = w / "roteiro.json"
    rel = w / "automacao.json"
    rot.write_text(json.dumps({"saida": str(rel), "passos": [
        {"acao": "abrir", "arquivo": str(copia)}, {"acao": "esperar", "quadros": 30}, {"acao": "estado"}]}),
        encoding="utf-8")
    env = dict(os.environ, GALLIUM_DRIVER="llvmpipe", INOCHI_CONFIG_PATH=str(w / "config"),
               IVT_AUTOMACAO=str(rot), IVT_FALHA_DIR=str(w), **perfil["env"])
    antes = set(_crashdumps())
    t0 = time.monotonic()
    try:
        p = subprocess.run([str(app / exe)], cwd=app, env=env, capture_output=True, timeout=timeout)
        rc, saida = p.returncode, (p.stdout + p.stderr).decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired as e:
        subprocess.run(["taskkill", "/F", "/IM", exe], capture_output=True)
        rc, saida = None, ((e.stdout or b"") + (e.stderr or b"")).decode("utf-8", errors="replace")
    s = round(time.monotonic() - t0, 2)
    r = json.loads(rel.read_text(encoding="utf-8")) if rel.exists() else {}
    falha = (w / "falha.txt").read_text(encoding="utf-8", errors="replace") if (w / "falha.txt").exists() else None
    concluido = bool(r.get("concluido"))
    # o editor mostra a exceção numa caixa (MessageBoxW, que espera um clique) e grava
    # inochi-creator-crashdump-*.txt na Área de Trabalho (source/creator/utils/crashdump.d)
    novos = [f for f in _crashdumps() if f not in antes]
    excecao = None
    if novos:
        t = novos[0].read_text(encoding="utf-8", errors="replace")
        excecao = t.split("=== Exception ===", 1)[-1].strip()[:800]
        for f in novos:
            f.unlink(missing_ok=True)
    if excecao and rc is None:
        res = "recusou_com_caixa"     # a pessoa vê a mensagem; o teste precisa matar a caixa
    elif rc is None:
        res = "travou"
    elif falha or (rc & 0xFFFFFFFF) >= 0xC0000000:
        res = "caiu"
    elif concluido and rc == 0:
        res = "abriu"
    else:
        res = "recusou"
    return {"id": perfil["id"], "env": perfil["env"], "resultado": res, "rc": rc, "s": s,
            "mensagem": saida.strip()[-600:] or None, "excecao": excecao, "falha": falha[:3000] if falha else None,
            "passos_gravados": len(r.get("passos", []))}


def _crashdumps() -> list[Path]:
    d = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    return sorted(d.glob("*crashdump*.txt")) if d.is_dir() else []


def editor(out_dir: Path, modelo: Path, timeout: float) -> dict:
    sys.path.insert(0, str(ROOT / "tools"))
    import a06_open_models as opener
    exe = "inochi-creator-automacao.exe"
    with tempfile.TemporaryDirectory(prefix="ivt-q11-") as td:
        work = Path(td)
        app = opener.prepare_app(out_dir, work, True, exe)
        perfis = []
        for p in PERFIS:
            r = rodar_perfil(work / "app", exe, modelo, p, work, timeout)
            print(f"[q11] {r['id']}: {r['resultado']} (rc {r['rc']}, {r['s']} s)", flush=True)
            perfis.append(r)
    # o mínimo de verdade é 3.3: os shaders do SDK são "#version 330" (achado da Q11, 22/12). Abaixo
    # disso o editor tem de recusar (com caixa ou mensagem), nunca cair ou travar sem dizer nada
    esperado = {"mesa-padrao": "abriu", "gl-3.3": "abriu", "sem-blend-avancado": "abriu", "sem-anisotropico": "abriu"}
    erros = [f"{p['id']}: {p['resultado']}, esperado {esperado[p['id']]}" for p in perfis
             if p["id"] in esperado and p["resultado"] != esperado[p["id"]]]
    erros += [f"{p['id']}: {p['resultado']} (deveria recusar com mensagem)" for p in perfis if p["resultado"] in ("caiu", "travou")
              and p["id"] not in esperado and p["id"] not in _conhecidos_editor()]
    # e a recusa tem de ser o aviso de OpenGL, não um erro de shader
    erros += [f"{p['id']}: recusou sem o aviso de OpenGL 3.3" for p in perfis if p["id"] not in esperado
              and p["resultado"].startswith("recusou") and "UnsupportedOpenGLException" not in (p["excecao"] or "")]
    return {"app": app, "perfis": perfis, "erros": erros}


def _conhecidos_editor() -> set[str]:
    if not CONHECIDOS.exists():
        return set()
    return set(json.loads(CONHECIDOS.read_text(encoding="utf-8")).get("editor", {}))


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("mapa")
    a.add_argument("--deps", type=Path, default=ROOT / ".deps")
    a = sub.add_parser("inventario")
    a.add_argument("--deps", type=Path, default=ROOT / ".deps")
    a.add_argument("--output", type=Path)
    a = sub.add_parser("conferir")
    a.add_argument("--deps", type=Path, default=ROOT / ".deps")
    a.add_argument("--output", type=Path)
    a = sub.add_parser("editor")
    a.add_argument("--out-dir", type=Path, required=True)
    a.add_argument("--modelo", type=Path, required=True)
    a.add_argument("--timeout", type=float, default=90)
    a.add_argument("--output", type=Path, required=True)
    args = ap.parse_args(argv)

    if args.cmd == "mapa":
        mp = mapa(args.deps)
        MAPA.parent.mkdir(parents=True, exist_ok=True)
        MAPA.write_text(json.dumps({"origem": "i2d-opengl (BASE.lock), bind/*.d", "funcoes": mp},
                                   ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
        print(f"{len(mp)} funções em {MAPA.relative_to(ROOT)}")
        return 0
    if args.cmd in ("inventario", "conferir"):
        inv = inventario(args.deps if args.deps.is_dir() else None)
        erros = conferir(inv) if args.cmd == "conferir" else []
        texto = json.dumps(dict(inv, erros=erros), ensure_ascii=True, indent=1)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(texto + "\n", encoding="utf-8")
        for parte, d in inv.items():
            print(f"{parte}: {d['resumo']['funcoes_usadas']} funções, maior núcleo {d['resumo']['maior_versao_do_nucleo']}, "
                  f"{len(d['achados'])} achado(s)".encode("ascii", "replace").decode())
        for e in erros:
            print("ERRO:", e.encode("ascii", "replace").decode())
        return 1 if erros else 0
    r = editor(args.out_dir, args.modelo, args.timeout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(r, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
    for e in r["erros"]:
        print("ERRO:", e)
    return 1 if r["erros"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
