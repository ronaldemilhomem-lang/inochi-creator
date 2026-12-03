#!/usr/bin/env python3
"""Q01 readiness gate: corpus, release criteria and reference hardware records. Stdlib only.

Adapted from tools/check_q01.py of PR #2 (commit 9f6920e) to the unified Q01 records:
docs/qualidade/metas.json (profiles, hardware rules, stable release), the procedural corpus
manifest and profiles written by tools/hardware_profile.py or tools/hardware_profile.ps1 (same JSON). Passing verifies records; it
never approves the application. Q01 cannot be marked complete while a profile is missing
or does not qualify.

Only the recommended profile may be deferred, by an owner decision recorded in an ADR
(metas.json -> perfis_hardware -> "adiado"). The deferral names the stage that needs the
record ("prazo_etapa"); that stage cannot be marked complete while the record is missing.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
METAS = Path("docs/qualidade/metas.json")
MANIFEST = Path("tests/fixtures/q01/manifest.json")
STABLE_RELEASE = {"S1_conhecidos": 0, "S2_conhecidos": 0, "testes_obrigatorios_aprovados_pct": 100,
                  "estresse_continuo_h": 24}


def version_tuple(text: str) -> tuple[int, int] | None:
    match = re.match(r"\s*(\d+)\.(\d+)", text or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def profile_blockers(profile: dict, record: dict, rules: dict) -> list[str]:
    name = profile["id"]
    missing = [field for field in rules["campos_obrigatorios"] if field not in record]
    if missing:
        return [f"{name}: registro sem os campos {missing}"]
    blockers = []
    if record.get("role") != name:
        blockers.append(f"{name}: registro gravado com -Role {record.get('role')}")
    caption = (record.get("windows") or {}).get("caption") or ""
    if not any(system in caption for system in rules["sistemas_aceitos"]):
        blockers.append(f"{name}: sistema '{caption}' não é Windows 10/11 (CI e servidor não qualificam)")
    if record.get("virtual_machine"):
        blockers.append(f"{name}: máquina virtual não qualifica")
    gpus = [g for g in record.get("gpus") or [] if isinstance(g, dict) and "error" not in g]
    if not record.get("cpu") or not gpus or not (record.get("memory") or {}).get("total_bytes") or not record.get("disks"):
        blockers.append(f"{name}: CPU, GPU, memória ou disco não observados")
    if any(not g.get("driver_version") for g in gpus):
        blockers.append(f"{name}: driver de GPU não registrado")
    graphics = record.get("graphics_api") or {}
    observed = version_tuple(graphics.get("opengl_version") or "")
    if not observed or not graphics.get("renderer"):
        blockers.append(f"{name}: OpenGL não observado ({graphics.get('error') or 'sem versão'})")
    else:
        if observed < version_tuple(rules["opengl_minimo"]):
            blockers.append(f"{name}: OpenGL {graphics['opengl_version']} abaixo de {rules['opengl_minimo']}")
        if any(software in graphics["renderer"].lower() for software in rules["renderizadores_por_software"]):
            blockers.append(f"{name}: renderizador por software ({graphics['renderer']}) não qualifica GPU física")
    power = record.get("power_plan")
    if not power or isinstance(power, dict):
        blockers.append(f"{name}: plano de energia não observado")
    workload = record.get("workload") or {}
    if any(not workload.get(key) for key in ("backend", "resolution", "capture_mode")):
        blockers.append(f"{name}: condições de ensaio ausentes")
    return blockers


def relabel_blockers(root: Path, name: str, record: dict) -> list[str]:
    """A record whose role was corrected must point to the untouched original and differ only in role."""
    fix = record.get("correcao_de_papel")
    if fix is None:
        return []
    if not isinstance(fix, dict) or not fix.get("autorizacao") or not fix.get("papel_original"):
        return [f"{name}: correção de papel sem autorização ou papel original"]
    path = (root / (fix.get("arquivo_original") or "")).resolve()
    if not fix.get("arquivo_original") or not path.is_relative_to(root.resolve()) or not path.is_file():
        return [f"{name}: correção de papel sem o arquivo original no repositório"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != fix.get("sha256_original"):
        return [f"{name}: arquivo original da correção de papel com hash divergente"]
    original = json.loads(path.read_text(encoding="utf-8-sig"))
    if original.get("role") != fix["papel_original"]:
        return [f"{name}: papel original declarado não confere com o arquivo"]
    if ({k: v for k, v in record.items() if k not in ("role", "correcao_de_papel")}
            != {k: v for k, v in original.items() if k != "role"}):
        return [f"{name}: registro difere do original além do papel"]
    return []


def hardware_fingerprint(record: dict) -> tuple:
    """Hardware without identifiers: CPU, GPUs, memory rounded to GiB and internal disks.

    USB disks (pen drives) are left out, so plugging one in does not make the same PC look
    like another machine."""
    cpus = record.get("cpu") or []
    cpus = [cpus] if isinstance(cpus, dict) else cpus
    cpu = tuple(sorted((str(c.get("name")), str(c.get("cores")), str(c.get("logical")))
                       for c in cpus if isinstance(c, dict)))
    gpus = tuple(sorted(str(g.get("name")) for g in record.get("gpus") or []
                        if isinstance(g, dict) and "error" not in g))
    memory = round(((record.get("memory") or {}).get("total_bytes") or 0) / 2**30)
    disks = tuple(sorted((str(d.get("model")), str(d.get("size_bytes"))) for d in record.get("disks") or []
                         if isinstance(d, dict) and d.get("bus") != "USB"))
    return cpu, gpus, memory, disks


def deferral(root: Path, profile: dict, stages: dict) -> dict:
    """Validate an owner-approved deferral of the recommended profile."""
    name, info = profile["id"], profile["adiado"] or {}
    if name != "recomendado":
        raise ValueError(f"o perfil {name} não pode ser adiado; só o recomendado")
    decision, stage = info.get("decisao") or "", info.get("prazo_etapa") or ""
    path = (root / decision).resolve()
    if not decision or not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"adiamento do {name} sem decisão registrada no repositório: {decision!r}")
    if stage not in stages or stage == "Q01":
        raise ValueError(f"adiamento do {name} com etapa-prazo inválida: {stage!r}")
    if stages[stage]["status"] == "concluido":
        raise ValueError(f"{stage} marcada como concluída sem o perfil {name} registrado")
    return {"id": name, "prazo_etapa": stage, "decisao": decision}


def check(root: Path) -> dict:
    metas = json.loads((root / METAS).read_text(encoding="utf-8"))
    if metas.get("liberacao_estavel") != STABLE_RELEASE:
        raise ValueError("critério de liberação estável foi relaxado ou removido")
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    valid = [entry for entry in manifest["files"].values() if entry["valid"]]
    if sorted(entry["layers"] for entry in valid) != [30, 150, 400]:
        raise ValueError("as três fixtures procedurais (30/150/400 camadas) não estão no manifesto")
    if not (root / manifest["license_file"]).is_file():
        raise ValueError("licença das fixtures procedurais ausente")
    profiles, rules = metas["perfis_hardware"], metas["regras_hardware"]
    if {p["id"] for p in profiles} != {"minimo", "recomendado"}:
        raise ValueError("perfis mínimo e recomendado não definidos")
    with (root / "docs/dependencias.csv").open(encoding="utf-8", newline="") as stream:
        stages = {row["etapa"]: row for row in csv.DictReader(stream)}
    blockers, records, deferred = [], {}, []
    for profile in profiles:
        if not profile.get("registro"):
            if "adiado" in profile:
                deferred.append(deferral(root, profile, stages))
            else:
                blockers.append(f"{profile['id']}: máquina real ainda não registrada")
            continue
        path = (root / profile["registro"]).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError(f"registro inexistente ou fora do repositório: {profile['registro']}")
        record = json.loads(path.read_text(encoding="utf-8-sig"))  # PowerShell 5.1 grava com BOM
        records[profile["id"]] = record
        blockers += profile_blockers(profile, record, rules)
        blockers += relabel_blockers(root, profile["id"], record)
    if len(records) == 2 and hardware_fingerprint(records["minimo"]) == hardware_fingerprint(records["recomendado"]):
        blockers.append("recomendado: mesmo hardware do perfil mínimo (CPU, GPU, memória e discos internos); "
                        "o recomendado precisa ser outro PC")
    q01 = stages["Q01"]
    ready = not blockers
    if q01["status"] == "concluido" and not ready:
        raise ValueError("Q01 marcada como concluída sem perfis de referência válidos")
    return {"schema_version": 1, "stage": "Q01", "synthetic_models": len(valid),
            "invalid_inputs": len(manifest["files"]) - len(valid), "hardware_blockers": blockers,
            "deferred_profiles": deferred,
            "q01_ready": ready, "q01_status": q01["status"], "application_validated": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--require-ready", action="store_true", help="Falhar enquanto houver bloqueio")
    args = parser.parse_args(argv)
    try:
        result = check(args.root)
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        parser.exit(1, f"Q01: verificação falhou: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 1 if args.require_ready and not result["q01_ready"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
