#!/usr/bin/env python3
"""J05 (rascunho): auditoria de segurança — entradas, dependências, permissões e isolamento.

Três verificações que rodam em todo CI, para que a superfície de ataque só cresça com revisão:

1. **Fonte do editor** (`source/**/*.d`): toda chamada que abre processo, mexe com rede ou abre
   link/arquivo no sistema tem de estar em `docs/j05/permitidos.json`, com o motivo (e a lacuna,
   quando o uso é aceito hoje mas tem correção proposta). Chamada nova sem entrada reprova; entrada
   que não acha mais a chamada também (lista velha engana). Links com texto fixo `https://` ou com
   as constantes `INC_*` do `config.d` passam sozinhos, e as constantes têm de ser `https://`.
2. **Dependências** (`BASE.lock`): cada dependência DUB vem de `https://` e é fixada por commit
   (40 hex) e árvore. O que o registro DUB entregaria não conta.
3. **Ações do CI**: nos workflows desta linha (fundação e P15), toda ação externa é fixada por SHA
   de 40 hex. Nos workflows de publicação herdados do upstream, as ações soltas (`@v4`, `@main`,
   `@master`) entram no relatório: são o que roda com os segredos de publicação (J06).

As lacunas (`docs/j05/lacunas.json`) são conferidas contra o código como nas outras etapas.

Uso: python tools/j05_seguranca.py [--output R.json]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import pinned_deps  # noqa: E402

LACUNAS = ROOT / "docs/j05/lacunas.json"
PERMITIDOS = ROOT / "docs/j05/permitidos.json"
NOSSOS_WORKFLOWS = ("foundation.yml", "p15-obs.yml")

REGRAS = {
    "processo": re.compile(r"\b(pipeProcess|spawnProcess|executeShell|spawnShell|pipeShell)\s*\("
                           r"|\bexecute\s*\(\s*\[|\bsystem\s*\("),
    "rede": re.compile(r'"0\.0\.0\.0"|\bparseAddress\s*\(|\bnew\s+(UdpSocket|TcpSocket|Socket)\b'
                       r"|\bstd\.net\.curl\b|\bHTTP\s*\("),
    "link": re.compile(r'(?<!void )\bincOpenLink\s*\((?!\s*"https://)(?!\s*INC_[A-Z_]+\s*\))|\bbrowse\s*\('),
}
SHA = re.compile(r"^[0-9a-f]{40}$")


def _linhas_codigo(texto: str):
    """(número, código, linha original), sem comentários // e /* */ (simples, suficiente para o fonte do editor)."""
    dentro = False
    for n, linha in enumerate(texto.splitlines(), 1):
        s = linha
        if dentro:
            if "*/" not in s:
                continue
            s, dentro = s.split("*/", 1)[1], False
        while "/*" in s:
            antes, depois = s.split("/*", 1)
            if "*/" in depois:
                s = antes + depois.split("*/", 1)[1]
            else:
                s, dentro = antes, True
        i = s.find("//")
        while i >= 0:
            if s[:i].count('"') % 2 == 0:     # fora de texto entre aspas
                s = s[:i]
                break
            i = s.find("//", i + 2)
        if s.strip():
            yield n, s, linha


def varrer_fonte(raiz: Path = ROOT) -> tuple[list[dict], list[str]]:
    perm = json.loads(PERMITIDOS.read_text(encoding="utf-8"))["permitidos"]
    usados = [0] * len(perm)
    achados, erros = [], []
    for arq in sorted((raiz / "source").rglob("*.d")):
        rel = arq.relative_to(raiz).as_posix()
        for n, codigo, linha in _linhas_codigo(arq.read_text(encoding="utf-8", errors="replace")):
            for regra, rx in REGRAS.items():
                if not rx.search(codigo):
                    continue
                quem = [i for i, p in enumerate(perm)
                        if p["regra"] == regra and p["arquivo"] == rel and p["trecho"] in linha]
                achados.append({"regra": regra, "onde": f"{rel}:{n}", "linha": linha.strip()[:160],
                                "permitido": bool(quem)})
                if quem:
                    for i in quem:
                        usados[i] += 1
                else:
                    erros.append(f"{rel}:{n}: {regra} sem revisão em docs/j05/permitidos.json: {linha.strip()[:120]}")
    for p, u in zip(perm, usados):
        if not u:
            erros.append(f"permitidos.json: '{p['trecho']}' ({p['arquivo']}) não aparece mais no código")
    ids = {l["id"] for l in json.loads(LACUNAS.read_text(encoding="utf-8"))["lacunas"]}
    for p in perm:
        if p.get("lacuna") and p["lacuna"] not in ids:
            erros.append(f"permitidos.json: lacuna '{p['lacuna']}' não existe em docs/j05/lacunas.json")
    # as constantes de link passam sozinhas: então têm de ser https://
    cfg = (raiz / "source/creator/config.d").read_text(encoding="utf-8")
    for nome, valor in re.findall(r'enum\s+(INC_[A-Z_]+)\s*=\s*"([^"]*)"', cfg):
        if (nome.endswith("_URI") or nome.endswith("_URL") or nome.endswith("_PAGE")) and valor and not valor.startswith("https://"):   # vazio = link desligado
            erros.append(f"config.d: {nome} não é https:// ({valor})")
    return achados, erros


def dependencias(raiz: Path = ROOT) -> tuple[dict, list[str]]:
    lock = pinned_deps.load_lock(raiz / "BASE.lock")
    erros = []
    deps = lock["dub_dependencies"]
    for d in deps:
        if not str(d.get("repository", "")).startswith("https://"):
            erros.append(f"BASE.lock: {d['name']} não vem de https:// ({d.get('repository')})")
        if not SHA.match(str(d.get("commit", ""))):
            erros.append(f"BASE.lock: {d['name']} sem commit fixo")
        if not SHA.match(str(d.get("tree", ""))):
            erros.append(f"BASE.lock: {d['name']} sem árvore fixa")
    return {"dependencias_dub": len(deps), "todas_fixadas": not erros}, erros


def acoes(raiz: Path = ROOT) -> tuple[dict, list[str]]:
    erros = []
    soltas: dict[str, list[str]] = {}
    total = 0
    for wf in sorted((raiz / ".github/workflows").glob("*.yml")):
        for n, linha in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
            m = re.search(r"uses:\s*([^\s#]+)", linha)
            if not m or m.group(1).startswith("./"):
                continue
            total += 1
            ref = m.group(1).rsplit("@", 1)
            if len(ref) == 2 and SHA.match(ref[1]):
                continue
            if wf.name in NOSSOS_WORKFLOWS:
                erros.append(f"{wf.name}:{n}: ação sem SHA fixo: {m.group(1)}")
            else:
                soltas.setdefault(wf.name, []).append(m.group(1))
    galho = sorted({a for v in soltas.values() for a in v if a.endswith("@main") or a.endswith("@master")})
    return {"acoes": total, "soltas_nos_workflows_herdados": soltas, "seguem_um_galho": galho}, erros


def razao_deflate(mib: int = 32) -> dict:
    """quanto um arquivo compactado com zeros encolhe (o que um .kra ou um PNG dentro do .inx pode
    pedir de memória por byte do arquivo). Mede de verdade com zlib, nível 9."""
    import zlib
    bloco = bytes(1 << 20)
    c = zlib.compressobj(9)
    tam = sum(len(c.compress(bloco)) for _ in range(mib)) + len(c.flush())
    return {"descompactado_mib": mib, "compactado_bytes": tam, "razao": round(mib * (1 << 20) / tam)}


def conferir() -> tuple[list[str], dict]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    achados, e1 = varrer_fonte()
    deps, e2 = dependencias()
    ac, e3 = acoes()
    erros += e1 + e2 + e3
    por_regra = {r: sum(1 for a in achados if a["regra"] == r) for r in REGRAS}
    bomba = razao_deflate()
    if bomba["razao"] < 500:
        erros.append(f"razão do deflate {bomba['razao']}: a lacuna das texturas conta com ~1000:1")
    return erros, {"fonte": {"por_regra": por_regra, "achados": achados}, "dependencias": deps, "ci": ac,
                   "bomba_de_compressao": bomba}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    erros, rel = conferir()
    rel = {"j05": "ok" if not erros else "falhou", "erros": erros, **rel}
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto, encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
