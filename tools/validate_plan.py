#!/usr/bin/env python3
"""Validate the two plan namespaces and print runnable roadmap steps (stdlib only)."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATUSES = {"pendente", "em_andamento", "bloqueado", "concluido"}


def ids(prefix: str, count: int) -> set[str]:
    return {f"{prefix}{number:02}" for number in range(1, count + 1)}


EXPECTED_STEPS = ids("A", 6) | ids("P", 20) | ids("Q", 20)
for phase in "BCDEFGHIJ":
    EXPECTED_STEPS |= ids(phase, 6)
EXPECTED_AUDIT = set().union(*(ids(prefix, count) for prefix, count in (
    ("C", 10), ("A", 10), ("U", 8), ("R", 12), ("L", 6),
    ("F", 5), ("AN", 8), ("T", 10), ("E", 8), ("Q", 12),
)))


class PlanError(ValueError):
    pass


def local_file(root: Path, value: str, namespace: str) -> Path:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise PlanError(f"Caminho inválido: {value}")
    expected = root / "docs" / "evidencias" / namespace
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(expected.resolve()):
        raise PlanError(f"Evidência fora do namespace {namespace}: {value}")
    if not resolved.is_file() or not resolved.read_text(encoding="utf-8").strip():
        raise PlanError(f"Evidência ausente ou vazia: {value}")
    return resolved


def validate(steps: list[dict], audit: list[dict], root: Path) -> dict:
    for label, records, key, expected in (
        ("etapas", steps, "etapa", EXPECTED_STEPS),
        ("auditoria", audit, "id", EXPECTED_AUDIT),
    ):
        actual = [record[key] for record in records]
        if len(actual) != len(set(actual)):
            raise PlanError(f"IDs duplicados em {label}")
        if set(actual) != expected:
            raise PlanError(f"IDs divergentes em {label}: faltam {sorted(expected-set(actual))}; extras {sorted(set(actual)-expected)}")

    by_id = {row["etapa"]: row for row in steps}
    graph = {}
    for step, row in by_id.items():
        dependencies = [item for item in row["depende_de"].split(";") if item]
        if len(set(dependencies)) != len(dependencies):
            raise PlanError(f"Dependência duplicada em {step}")
        if step != "A01" and not dependencies:
            raise PlanError(f"Etapa sem predecessora: {step}")
        if any(dep not in by_id for dep in dependencies):
            raise PlanError(f"Dependência desconhecida em {step}")
        if not row["trabalho"].strip() or not row["criterio"].strip():
            raise PlanError(f"Trabalho/critério vazio em {step}")
        if row["status"] not in STATUSES:
            raise PlanError(f"Status desconhecido em {step}")
        graph[step] = dependencies

    visited, visiting, order = set(), set(), []

    def visit(step: str) -> None:
        if step in visiting:
            raise PlanError(f"Ciclo de dependências em {step}")
        if step in visited:
            return
        visiting.add(step)
        for dep in graph[step]:
            visit(dep)
        visiting.remove(step)
        visited.add(step)
        order.append(step)

    for step in graph:
        visit(step)

    for step, row in by_id.items():
        if row["status"] in {"em_andamento", "concluido"}:
            pending = [dep for dep in graph[step] if by_id[dep]["status"] != "concluido"]
            if pending:
                raise PlanError(f"{step} iniciou antes da aprovação de {pending}")
        if row["status"] == "concluido":
            if not row["evidencia"]:
                raise PlanError(f"Conclusão sem evidência em {step}")
            local_file(root, row["evidencia"], "etapas")

    for row in audit:
        if row["evidence_namespace"] != "auditoria":
            raise PlanError(f"Namespace incorreto na pendência {row['id']}")
        if row["execution_status"] not in STATUSES:
            raise PlanError(f"Status de execução inválido em auditoria/{row['id']}")
        if not row["resolution"].strip() or not row["acceptance"].strip():
            raise PlanError(f"Pendência sem resolução/critério: {row['id']}")
        if any(step not in by_id for step in row["steps"]):
            raise PlanError(f"Pendência aponta para etapa inexistente: {row['id']}")
        if row["execution_status"] == "concluido":
            local_file(root, row.get("evidence", ""), "auditoria")
            if any(by_id[step]["status"] != "concluido" for step in row["steps"]):
                raise PlanError(f"Pendência concluída antes das etapas vinculadas: {row['id']}")

    return {
        "etapas": len(steps), "pendencias": len(audit), "grafo_aciclico": True,
        "status": dict(Counter(row["status"] for row in steps)),
        "liberadas": [step for step in order if by_id[step]["status"] != "concluido"
                      and all(by_id[dep]["status"] == "concluido" for dep in graph[step])],
    }


def validate_source_map(root: Path) -> int:
    with (root / "docs/mapa-codigo.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        path = (root / row["arquivo"]).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise PlanError(f"Arquivo inválido no mapa: {row['arquivo']}")
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise PlanError(f"Mapa desatualizado: {row['arquivo']}; revise a âncora e o hash")
        lines = content.decode("utf-8").splitlines()
        index = int(row["linha"]) - 1
        # A declaration can start with whitespace on the preceding blank line.
        if not 0 <= index < len(lines) or row["simbolo"] not in "\n".join(lines[index:index+3]):
            raise PlanError(f"Símbolo/linha divergente: {row['arquivo']}:{row['linha']}")
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        with (args.root / "docs/dependencias.csv").open(encoding="utf-8", newline="") as stream:
            steps = list(csv.DictReader(stream))
        audit = json.loads((args.root / "docs/plano/auditoria.json").read_text(encoding="utf-8"))["items"]
        result = validate(steps, audit, args.root)
        result["pontos_integracao"] = validate_source_map(args.root)
    except (PlanError, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Validação falhou: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
