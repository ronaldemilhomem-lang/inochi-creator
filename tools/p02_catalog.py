#!/usr/bin/env python3
"""P02: confere o catálogo de editores de rigging (somente stdlib e git).

`check` roda sem rede: esquema, política de licenças, etapas do plano e ausência
de arquivos externos copiados para este repositório.

`verify` busca cada candidato no commit fixado (clone parcial, sem conteúdo
além dos arquivos citados), recalcula o SHA-256 da licença e de cada arquivo
mapeado, confere o símbolo na linha indicada e mede a maturidade a partir do
histórico até esse commit. A medida não depende da data em que é executada.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "docs" / "p02" / "catalogo.json"

DECISOES = ("reaproveitar", "adaptar", "referencia", "rejeitar")
EIXOS = ("malha", "deformacao", "ossos", "pesos", "ik", "fisica", "parametros", "autorig", "importacao", "formato")
CATEGORIAS = ("permissiva", "copyleft", "nao_livre", "ausente")
# ADR-004/C07: permissivas aceitas; LGPL/GPL exigem avaliação; nonfree bloqueado.
PERMITIDAS = {
    "permissiva": set(DECISOES),
    "copyleft": {"referencia", "rejeitar"},
    "nao_livre": {"rejeitar"},
    "ausente": {"rejeitar"},
}
MATURIDADE = ("commits", "autores_total", "primeiro_commit", "data_commit", "commits_365d", "autores_365d")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
REPO = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
LICENCA_RAIZ = re.compile(r"^(licen[cs]e|copying|unlicense)", re.IGNORECASE)
IGNORAR = {".git", ".deps", "build", "artifacts", "node_modules", "__pycache__"}


class CatalogError(ValueError):
    pass


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def plan_steps(root: Path) -> set[str]:
    with (root / "docs" / "dependencias.csv").open(encoding="utf-8", newline="") as stream:
        return {row["etapa"] for row in csv.DictReader(stream)}


def check(catalog: dict, root: Path = ROOT, allow_local: bool = False) -> dict:
    """Valida o catálogo sem rede. Devolve um resumo; levanta CatalogError."""
    if catalog.get("schema_version") != 1:
        raise CatalogError("schema_version deve ser 1")
    steps = plan_steps(root)
    candidates = catalog.get("candidatos")
    if not isinstance(candidates, list) or not candidates:
        raise CatalogError("catálogo sem candidatos")
    seen, hashes, axes = set(), {}, set()
    symbols = 0
    for cand in candidates:
        cid = cand.get("id", "")
        if not re.fullmatch(r"[a-z0-9-]+", cid) or cid in seen:
            raise CatalogError(f"id inválido ou duplicado: {cid!r}")
        seen.add(cid)
        repo = cand.get("repositorio", "")
        if not (REPO.match(repo) or (allow_local and repo.startswith("file://"))):
            raise CatalogError(f"{cid}: repositório deve ser https://github.com/dono/nome")
        if not HEX40.match(cand.get("commit", "")):
            raise CatalogError(f"{cid}: commit deve ter 40 hexadecimais")
        lic = cand.get("licenca") or {}
        cat = lic.get("categoria")
        if cat not in CATEGORIAS or not lic.get("spdx"):
            raise CatalogError(f"{cid}: licença sem categoria/SPDX válidos")
        if cat == "ausente":
            if lic.get("arquivo") is not None or lic.get("sha256") is not None:
                raise CatalogError(f"{cid}: licença ausente não pode citar arquivo")
        else:
            if not lic.get("arquivo") or not HEX64.match(lic.get("sha256") or ""):
                raise CatalogError(f"{cid}: licença sem arquivo/SHA-256")
            hashes[lic["sha256"]] = f"{cid}:{lic['arquivo']}"
        decision = cand.get("decisao")
        if decision not in DECISOES:
            raise CatalogError(f"{cid}: decisão desconhecida {decision!r}")
        if decision not in PERMITIDAS[cat]:
            raise CatalogError(f"{cid}: decisão {decision} incompatível com licença {cat}")
        if not cand.get("riscos"):
            raise CatalogError(f"{cid}: riscos não registrados")
        for risk in cand["riscos"]:
            if not risk.get("id") or not risk.get("descricao"):
                raise CatalogError(f"{cid}: risco sem id/descrição")
        mat = cand.get("maturidade")
        if not isinstance(mat, dict) or any(key not in mat for key in MATURIDADE):
            raise CatalogError(f"{cid}: maturidade incompleta")
        entries = cand.get("simbolos", [])
        if decision != "rejeitar" and not entries:
            raise CatalogError(f"{cid}: candidato não rejeitado precisa de símbolos mapeados")
        keys = set()
        for entry in entries:
            label = f"{cid}:{entry.get('arquivo')}:{entry.get('simbolo')}"
            if entry.get("eixo") not in EIXOS:
                raise CatalogError(f"{label}: eixo desconhecido")
            if entry.get("decisao") not in PERMITIDAS[cat]:
                raise CatalogError(f"{label}: decisão {entry.get('decisao')} incompatível com licença {cat}")
            if entry.get("etapa") not in steps:
                raise CatalogError(f"{label}: etapa inexistente no plano")
            path = Path(entry.get("arquivo", ""))
            if not entry.get("arquivo") or path.is_absolute() or ".." in path.parts:
                raise CatalogError(f"{label}: caminho inválido")
            if not entry.get("simbolo") or not isinstance(entry.get("linha"), int) or entry["linha"] < 1:
                raise CatalogError(f"{label}: símbolo/linha inválidos")
            if not HEX64.match(entry.get("sha256", "")):
                raise CatalogError(f"{label}: SHA-256 inválido")
            if (entry["arquivo"], entry["simbolo"]) in keys:
                raise CatalogError(f"{label}: entrada duplicada")
            keys.add((entry["arquivo"], entry["simbolo"]))
            hashes[entry["sha256"]] = label
            axes.add(entry["eixo"])
            symbols += 1
    copied = copied_files(root, hashes)
    if copied:
        raise CatalogError("código externo copiado para o repositório: " + "; ".join(copied))
    return {"candidatos": len(candidates), "simbolos": symbols, "eixos": sorted(axes),
            "decisoes": {d: sum(c["decisao"] == d for c in candidates) for d in DECISOES},
            "arquivos_externos_no_repositorio": 0}


def copied_files(root: Path, hashes: dict[str, str]) -> list[str]:
    """Arquivos deste repositório idênticos (SHA-256) a um arquivo externo mapeado."""
    found = []
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = [d for d in subdirs if d not in IGNORAR]
        for name in files:
            path = Path(directory) / name
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                continue
            if digest in hashes:
                found.append(f"{path.relative_to(root).as_posix()} = {hashes[digest]}")
    return found


def git(repo: Path, *args: str, binary: bool = False, timeout: int = 900):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1", LC_ALL="C")
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=timeout, env=env)
    if result.returncode != 0:
        raise CatalogError(f"git {' '.join(args[:3])}: {result.stderr.decode(errors='replace').strip()[:300]}")
    return result.stdout if binary else result.stdout.decode("utf-8", errors="replace")


def fetch(cand: dict, work: Path) -> Path:
    repo = work / cand["id"]
    if not (repo / ".git").is_dir():
        repo.mkdir(parents=True, exist_ok=True)
        git(repo, "init", "-q")
        git(repo, "remote", "add", "origin", cand["repositorio"])
        git(repo, "config", "remote.origin.promisor", "true")
        git(repo, "config", "remote.origin.partialclonefilter", "tree:0")
    elif git(repo, "config", "--get", "remote.origin.url").strip() != cand["repositorio"]:
        raise CatalogError(f"{cand['id']}: pasta de trabalho aponta para outro repositório")
    # Histórico até o commit fixado, sem árvores nem arquivos; o resto vem sob demanda.
    git(repo, "fetch", "-q", "--filter=tree:0", "origin", cand["commit"])
    return repo


def iso(text: str) -> dt.datetime:
    """Data ISO do Git. O Git 2.56 escreve UTC como 'Z'; o 2.43, como '+00:00'."""
    text = text.strip()
    return dt.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)


def measure(repo: Path, commit: str) -> dict:
    when = iso(git(repo, "log", "-1", "--format=%cI", commit))
    roots = git(repo, "rev-list", "--max-parents=0", commit).split()
    # Compara instantes, não texto: fusos diferentes não podem mudar a ordem.
    first = min(iso(git(repo, "log", "-1", "--format=%cI", r)) for r in roots).isoformat()
    date = when.isoformat()
    since = (when - dt.timedelta(days=365)).isoformat()
    recent = git(repo, "log", f"--since={since}", "--format=%aE", commit).split()
    authors = git(repo, "log", "--format=%aE", commit).split()
    return {
        "commits": int(git(repo, "rev-list", "--count", commit).strip()),
        "autores_total": len({a.lower() for a in authors}),
        "primeiro_commit": first,
        "data_commit": date,
        "commits_365d": len(recent),
        "autores_365d": len({a.lower() for a in recent}),
    }


def symbol_at(content: bytes, symbol: str, line: int) -> bool:
    lines = content.decode("utf-8", errors="replace").splitlines()
    index = line - 1
    return 0 <= index < len(lines) and symbol in "\n".join(lines[index:index + 3])


def verify_candidate(cand: dict, work: Path, metrics: bool = True) -> dict:
    problems, checked = [], 0
    try:
        repo = fetch(cand, work)
        commit = cand["commit"]
        lic = cand["licenca"]
        if lic["categoria"] == "ausente":
            root_files = git(repo, "ls-tree", "--name-only", commit).split("\n")
            present = [name for name in root_files if LICENCA_RAIZ.match(name)]
            if present:
                problems.append(f"licença declarada ausente, mas a raiz contém {present}")
        else:
            blob = git(repo, "cat-file", "blob", f"{commit}:{lic['arquivo']}", binary=True)
            if hashlib.sha256(blob).hexdigest() != lic["sha256"]:
                problems.append(f"SHA-256 divergente na licença {lic['arquivo']}")
        for entry in cand.get("simbolos", []):
            blob = git(repo, "cat-file", "blob", f"{commit}:{entry['arquivo']}", binary=True)
            if hashlib.sha256(blob).hexdigest() != entry["sha256"]:
                problems.append(f"SHA-256 divergente em {entry['arquivo']}")
            elif not symbol_at(blob, entry["simbolo"], entry["linha"]):
                problems.append(f"símbolo {entry['simbolo']} ausente em {entry['arquivo']}:{entry['linha']}")
            checked += 1
        measured = measure(repo, commit) if metrics else None
        if measured is not None and measured != cand["maturidade"]:
            diff = {k: [cand["maturidade"].get(k), measured[k]] for k in MATURIDADE
                    if cand["maturidade"].get(k) != measured[k]}
            problems.append(f"maturidade divergente (registrado, medido): {diff}")
    except (CatalogError, subprocess.TimeoutExpired) as exc:
        problems.append(str(exc))
        measured = None
    return {"id": cand["id"], "commit": cand["commit"], "simbolos_conferidos": checked,
            "maturidade_medida": measured, "ok": not problems, "problemas": problems}


# Registro integral conferido em 46928736683 (Linux e Windows).
# Uma alteração de qualquer campo exige revisão, inclusive dos símbolos rejeitados.
HISTORICO_ID = "openbone-samlinb"
HISTORICO_SHA256 = "d92adc78ecd2b440555002b50b991e3070df58474bbad3ea020bb104d6728bc0"


def evidencia_historica(cand: dict) -> dict:
    raw = json.dumps(cand, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    if (cand["id"] != HISTORICO_ID or cand["decisao"] != "rejeitar"
            or hashlib.sha256(raw).hexdigest() != HISTORICO_SHA256):
        raise CatalogError("registro histórico da P02 divergiu da evidência aprovada em 02/12/2026")
    return {"id": cand["id"], "commit": cand["commit"], "decisao": "rejeitar",
            "estado": "historico_sem_revalidacao_remota", "sha256_registro": HISTORICO_SHA256,
            "simbolos_historicos": len(cand["simbolos"]), "execucao": 46928736683,
            "jobs": [143631109516, 143631109852], "motivo": "GitHub HTTP 451 em 15/12/2026"}


def verify(catalog: dict, work: Path, only: set[str] | None = None, metrics: bool = True,
           historico: bool = False) -> dict:
    candidatos = catalog["candidatos"]
    ids = {c["id"] for c in candidatos}
    if only is not None and (not only or only - ids):
        raise CatalogError("seleção vazia ou candidato desconhecido")
    if historico and HISTORICO_ID not in ids:
        raise CatalogError("registro histórico obrigatório ausente")
    arquivos, results = [], []
    for c in candidatos:
        if only is not None and c["id"] not in only:
            continue
        if historico and c["id"] == HISTORICO_ID:
            arquivos.append(evidencia_historica(c))
        else:
            results.append(verify_candidate(c, work, metrics))
    if not results:
        raise CatalogError("nenhum candidato selecionado para conferência remota")
    return {
        "ferramenta": "tools/p02_catalog.py verify",
        "git": git(Path("."), "--version").strip(),
        "python": sys.version.split()[0],
        "candidatos": len(results),
        "simbolos_conferidos": sum(r["simbolos_conferidos"] for r in results),
        "aprovados": sum(r["ok"] for r in results),
        "reprovados": [r["id"] for r in results if not r["ok"]],
        "historicos": arquivos,
        "resultados": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("comando", choices=("check", "verify"))
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--work", type=Path, help="pasta de trabalho para os clones parciais (verify)")
    parser.add_argument("--output", type=Path, help="relatório JSON (verify)")
    parser.add_argument("--only", help="ids separados por vírgula")
    parser.add_argument("--historico-p02", action="store_true",
                        help="separa a evidência histórica do OpenBone Samlinb bloqueado pelo GitHub")
    parser.add_argument("--sem-maturidade", action="store_true", help="não recalcular a maturidade")
    args = parser.parse_args()
    try:
        catalog = load(args.catalog)
        summary = check(catalog, args.root)
        if args.comando == "check":
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0
        if args.work is None:
            parser.error("verify exige --work")
        args.work.mkdir(parents=True, exist_ok=True)
        only = set(args.only.split(",")) if args.only else None
        report = verify(catalog, args.work.resolve(), only, not args.sem_maturidade, historico=args.historico_p02)
        report["check"] = summary
        text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
        print(json.dumps({k: report[k] for k in ("candidatos", "simbolos_conferidos", "aprovados", "reprovados", "historicos")},
                         ensure_ascii=False))
        return 0 if not report["reprovados"] else 1
    except (CatalogError, OSError, ValueError, KeyError) as exc:
        print(f"Catálogo P02 reprovado: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
