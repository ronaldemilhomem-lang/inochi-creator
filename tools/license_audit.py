#!/usr/bin/env python3
"""License inventory checks, SPDX 2.3 SBOM and third-party notices (P01). Stdlib only.

docs/licencas/inventario.json holds curated decisions; BASE.lock holds the pinned
revisions. `check` verifies coverage (every pinned package, every native submodule and
every file under res/), evidence hashes, SPDX syntax and the policy status of each
component. `sbom` and `notices` generate deterministic outputs; with --check they fail
if the committed file is stale. Nothing here approves a distribution by itself.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/licencas/inventario.json"
SBOM = ROOT / "docs/licencas/sbom-windows-x64.spdx.json"
NOTICES = ROOT / "THIRD-PARTY-NOTICES.txt"
KNOWN_IDS = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "BSL-1.0", "Zlib", "ISC", "Apache-2.0", "OFL-1.1",
             "MPL-2.0", "FTL", "GPL-2.0-or-later", "Bitstream-Vera", "SunPro", "CC-BY-4.0", "NOASSERTION",
             "OpenSSL", "SSLeay-standalone"}
DECLARED_ALIASES = {"boost": "BSL-1.0", "bsd 2-clause": "BSD-2-Clause", "bsd-2-clause": "BSD-2-Clause"}
STATUSES = {"aprovado", "proposto", "pendente_ci", "requer_decisao", "bloqueado", "nao_distribuido", "aprovado_teste"}
PLACEHOLDER = re.compile(r"^\s*Copyright \(c\) <year> <copyright holders>\s*$", re.M)


class AuditError(ValueError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def license_ids(expression: str) -> list[str]:
    tokens = re.findall(r"\(|\)|[A-Za-z0-9.+\-]+", expression)
    ids, expect_id, depth = [], True, 0
    for token in tokens:
        if token == "(":
            depth += 1
            continue
        if token == ")":
            depth -= 1
            if depth < 0:
                raise AuditError(f"Parênteses inválidos em '{expression}'")
            continue
        if expect_id:
            if token in {"AND", "OR", "WITH"}:
                raise AuditError(f"Operador fora de lugar em '{expression}'")
            if token not in KNOWN_IDS and not token.startswith("LicenseRef-"):
                raise AuditError(f"Identificador SPDX desconhecido '{token}' em '{expression}'")
            ids.append(token)
            expect_id = False
        else:
            if token not in {"AND", "OR"}:
                raise AuditError(f"Esperado AND/OR em '{expression}'")
            expect_id = True
    if expect_id or depth:
        raise AuditError(f"Expressão incompleta '{expression}'")
    return ids


def expected_status(component: dict, policy: dict) -> str:
    ids = set(license_ids(component["licenca_concluida"]))
    if component["tipo"] == "modelo-teste":
        # Test fixtures may also use a license already approved for distribution.
        # Proposed/restricted licenses still require an explicit decision.
        allowed_tests = set(policy["teste_apenas"]) | set(policy["aprovadas"])
        return "aprovado_teste" if ids <= allowed_tests else "requer_decisao"
    if component["distribuido"] == "nao":
        return "nao_distribuido"
    if ids & set(policy["bloqueadas"]):
        return "bloqueado"
    if "NOASSERTION" in ids:
        return "pendente_ci"
    allowed = set(policy["aprovadas"]) | set(policy["propostas_permissivas"])
    if ids - allowed:
        return "requer_decisao"
    if ids & set(policy["propostas_permissivas"]):
        return "proposto"
    return "aprovado"


class Context:
    def __init__(self, root: Path, deps_dir: Path, skip: set[str]):
        self.root, self.deps_dir, self.skip = root, deps_dir, skip
        self.inventory = json.loads((root / "docs/licencas/inventario.json").read_text(encoding="utf-8"))
        self.lock = json.loads((root / "BASE.lock").read_text(encoding="utf-8"))
        self.deps = {d["name"]: d for d in self.lock["dub_dependencies"]}

    def notice_path(self, notice: dict) -> Path | None:
        if "texto_padrao" in notice:
            return self.root / self.inventory["textos_padrao"][notice["texto_padrao"]]
        if "pacote" in notice:
            return self.deps_dir / notice["pacote"] / notice["caminho"]
        if "submodulo" in notice:
            return self.deps_dir / "i2d-imgui" / notice["submodulo"] / notice["caminho"]
        return self.root / notice["caminho"]

    def needs_deps(self, notice: dict) -> str | None:
        if "pacote" in notice:
            return notice["pacote"]
        if "submodulo" in notice:
            return "i2d-imgui"
        return None

    def notice_bytes(self, notice: dict) -> bytes:
        data = self.notice_path(notice).read_bytes()
        if "linhas" in notice:
            start, end = notice["linhas"]
            lines = data.split(b"\n")
            if not 1 <= start <= end <= len(lines):
                raise AuditError(f"Intervalo {start}-{end} fora do arquivo {notice['caminho']}")
            data = b"\n".join(lines[start - 1:end]) + b"\n"
        if "texto_padrao" in notice:
            data = PLACEHOLDER.sub("", data.decode("utf-8")).lstrip("\n").encode("utf-8")
        return data


def check(ctx: Context) -> dict:
    errors, warnings = [], []
    inv, policy = ctx.inventory, ctx.inventory["politica"]
    components = inv["componentes"]
    ids = [c["id"] for c in components]
    if len(ids) != len(set(ids)):
        errors.append("IDs de componente duplicados")
    for path, digest in inv["textos_sha256"].items():
        if sha256_bytes((ctx.root / path).read_bytes()) != digest:
            errors.append(f"Texto padrão alterado: {path}")
    # Coverage: pinned packages, native submodules and every file under res/.
    by_id = {c["id"]: c for c in components}
    for name in ctx.deps:
        if f"dub:{name}" not in by_id:
            errors.append(f"Pacote do BASE.lock sem inventário: {name}")
    for sub in ctx.deps.get("i2d-imgui", {}).get("submodules", []):
        if f"nativo:{sub['path'].split('/')[-1]}" not in by_id:
            errors.append(f"Submódulo sem inventário: {sub['path']}")
    covered = {a["caminho"] for c in components for a in c.get("arquivos", []) if c["origem"]["type"] == "repositorio"}
    covered |= {a["caminho"] for c in components for a in c["avisos"] if set(a) & {"pacote", "submodulo", "texto_padrao"} == set()}
    for path in sorted((ctx.root / "res").rglob("*")):
        rel = path.relative_to(ctx.root).as_posix()
        if path.is_file() and rel not in covered:
            errors.append(f"Arquivo em res/ sem inventário: {rel}")
    for imported in sorted(set(re.findall(r'import\("([^"]+)"\)', "".join(
            p.read_text(encoding="utf-8", errors="replace") for p in (ctx.root / "source").rglob("*.d"))))):
        candidates = {f"res/{imported}", imported}
        if not candidates & covered:
            errors.append(f"Recurso embutido via import() sem inventário: {imported}")
        for c in components:
            if c["distribuido"] == "nao" and candidates & {a["caminho"] for a in c.get("arquivos", [])}:
                errors.append(f"{c['id']}: marcado como não distribuído, mas embutido via import(): {imported}")
    for rc in sorted((ctx.root / "build-aux").rglob("*.rc")):
        for icon in re.findall(r'\bICON\s+"([^"]+)"', rc.read_text(encoding="utf-8", errors="replace")):
            target = (rc.parent / icon).resolve()
            rel = target.relative_to(ctx.root.resolve()).as_posix() if target.is_relative_to(ctx.root.resolve()) else icon
            owner = next((c for c in components if rel in {a["caminho"] for a in c.get("arquivos", [])}), None)
            if owner is None:
                errors.append(f"Ícone de {rc.name} sem inventário: {rel}")
            elif owner["distribuido"] == "nao":
                errors.append(f"{owner['id']}: marcado como não distribuído, mas é o ícone de {rc.name}")
    counts: dict[str, int] = {}
    for c in components:
        try:
            status = expected_status(c, policy)
        except AuditError as exc:
            errors.append(f"{c['id']}: {exc}")
            continue
        if c["status"] not in STATUSES:
            errors.append(f"{c['id']}: status desconhecido {c['status']}")
        elif c["status"] != status and not (status == "requer_decisao" and c["status"] == "requer_decisao"):
            errors.append(f"{c['id']}: status {c['status']} incoerente com a política (esperado {status})")
        if c["distribuido"] == "sim" and c["status"] in {"aprovado", "proposto"} and not c["avisos"]:
            errors.append(f"{c['id']}: distribuído sem aviso de licença")
        for f in c.get("arquivos", []):
            if c["origem"]["type"] == "repositorio" and sha256_bytes((ctx.root / f["caminho"]).read_bytes()) != f["sha256"]:
                errors.append(f"{c['id']}: hash divergente em {f['caminho']}")
        for notice in c["avisos"]:
            package = ctx.needs_deps(notice)
            if package in ctx.skip:
                warnings.append(f"{c['id']}: aviso não conferido ({package} ignorado)")
                continue
            path = ctx.notice_path(notice)
            if not path.is_file():
                errors.append(f"{c['id']}: aviso ausente {path}")
                continue
            digest = sha256_bytes(ctx.notice_bytes(notice)) if "texto_padrao" not in notice else None
            if digest and digest != notice.get("sha256"):
                errors.append(f"{c['id']}: aviso divergente {notice.get('caminho')}")
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    distributed = [c for c in components if c["distribuido"] == "sim"]
    open_items = sorted(f"{c['id']}={c['status']}" for c in distributed if c["status"] != "aprovado")
    blocked = sorted(c["id"] for c in components if c["distribuido"] == "bloqueado")
    return {"schema_version": 1, "components": len(components), "status_counts": dict(sorted(counts.items())),
            "distributed": len(distributed), "distributed_not_approved": open_items, "blocked_assets": blocked,
            "errors": errors, "warnings": warnings, "distribution_approved": not errors and not open_items and not blocked}


def notices_text(ctx: Context) -> str:
    inv = ctx.inventory
    chosen = [c for c in inv["componentes"] if c["distribuido"] == "sim" and c["status"] in {"aprovado", "proposto"}]
    chosen.sort(key=lambda c: (c["tipo"], c["nome"].lower()))
    texts: dict[str, tuple[str, str]] = {}
    lines = ["THIRD-PARTY NOTICES / AVISOS DE TERCEIROS", "",
             "InochiVTuber (baseado no Inochi Creator) inclui os componentes abaixo. Cada um é usado sob a licença",
             "indicada; os textos completos estão no fim deste arquivo. Gerado por tools/license_audit.py a partir de",
             "docs/licencas/inventario.json; não edite à mão.", ""]
    for c in chosen:
        refs = []
        for notice in c["avisos"]:
            data = ctx.notice_bytes(notice)
            digest = sha256_bytes(data)
            if digest not in texts:
                label = notice.get("texto_padrao") or notice["caminho"]
                if "linhas" in notice:
                    label += f" (linhas {notice['linhas'][0]}-{notice['linhas'][1]})"
                if "pacote" in notice or "submodulo" in notice:
                    label = f"{notice.get('pacote') or 'i2d-imgui/' + notice['submodulo']}: {label}"
                texts[digest] = (f"T{len(texts) + 1:02d}", label, data.decode("utf-8", errors="replace"))
            refs.append(texts[digest][0])
        lines.append(f"* {c['nome']}")
        lines.append(f"  Licença: {c['licenca_concluida']}")
        for holder in c.get("copyright", []):
            lines.append(f"  {holder}".rstrip())
        lines.append(f"  Textos: {', '.join(refs)}")
        lines.append("")
    lines += ["=" * 78, "TEXTOS DE LICENÇA", "=" * 78, ""]
    for digest, (ref, label, text) in texts.items():
        body = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).rstrip()
        lines += [f"[{ref}] {label}", "-" * 78, body, "", ""]
    return "\n".join(lines).rstrip() + "\n"


def spdx_id(text: str) -> str:
    return "SPDXRef-" + re.sub(r"[^A-Za-z0-9.-]", "-", text)


def download_location(ctx: Context, c: dict) -> str:
    origin = c["origem"]
    if origin["type"] == "dub":
        dep = ctx.deps[origin["pacote"]]
        return f"git+{dep['repository']}@{dep['commit']}" if dep.get("commit") else "NOASSERTION"
    if origin["type"] == "submodulo":
        for sub in ctx.deps.get("i2d-imgui", {}).get("submodules", []):
            if sub["path"] == origin["caminho"]:
                return f"git+{sub['repository']}@{sub['commit']}"
    if origin["type"] == "repositorio" and origin.get("url"):   # arquivo do fork, que o upstream não tem
        return f"git+{origin['url']}"
    if origin["type"] == "repositorio":
        return f"git+{ctx.lock['creator']['repository']}@{ctx.lock['creator']['commit']}"
    if origin["type"] == "externo" and origin.get("revisao"):
        return f"git+{origin['url']}@{origin['revisao']}"
    return "NOASSERTION"


def declared(c: dict) -> str:
    raw = c["licenca_declarada"]
    normalized = DECLARED_ALIASES.get(raw.lower(), raw)
    try:
        license_ids(normalized)
        return normalized
    except AuditError:
        return "NOASSERTION"


def sbom_document(ctx: Context) -> dict:
    inv, lock = ctx.inventory, ctx.lock
    windows = lock["reproducibility"]["windows"]
    inventory_digest = sha256_bytes((ctx.root / "docs/licencas/inventario.json").read_bytes())[:16]
    doc = {"spdxVersion": "SPDX-2.3", "dataLicense": "CC0-1.0", "SPDXID": "SPDXRef-DOCUMENT",
           "name": "InochiVTuber-base-windows-x64",
           "documentNamespace": f"https://github.com/ronaldemilhomem-lang/inochi-creator/spdx/windows-x64/"
                                f"{windows['inputs']['source_tree']}-{inventory_digest}",
           "creationInfo": {"created": f"{inv['registrado_em']}T00:00:00Z",
                            "creators": ["Tool: tools/license_audit.py", "Organization: InochiVTuber"],
                            "comment": "Artefato de referência do build win32-full (com InBranding); não é distribuível "
                                       "enquanto houver componentes bloqueados ou pendentes."},
           "packages": [], "relationships": [], "hasExtractedLicensingInfos": []}
    # Build outputs are packages: SPDX 2.3 files require SHA1, and CI records SHA-256 only.
    for name, digest in sorted(windows["reference_outputs_sha256"].items()):
        doc["packages"].append({"name": name, "SPDXID": spdx_id("File-" + name), "downloadLocation": "NOASSERTION",
                                "filesAnalyzed": False, "packageFileName": f"./{name}",
                                "primaryPackagePurpose": "APPLICATION" if name.endswith(".exe") else "LIBRARY",
                                "checksums": [{"algorithm": "SHA256", "checksumValue": digest}],
                                "licenseConcluded": "NOASSERTION", "licenseDeclared": "NOASSERTION",
                                "copyrightText": "NOASSERTION",
                                "comment": "Saída de referência do build Windows reproduzível (BASE.lock: reproducibility)."})
        doc["relationships"].append({"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES",
                                     "relatedSpdxElement": spdx_id("File-" + name)})
    refs = set()
    for c in sorted(inv["componentes"], key=lambda c: c["id"]):
        package = {"name": c["nome"], "SPDXID": spdx_id(c["id"]), "downloadLocation": download_location(ctx, c),
                   "filesAnalyzed": False, "licenseConcluded": c["licenca_concluida"], "licenseDeclared": declared(c),
                   "copyrightText": "\n".join(c.get("copyright", [])) or "NOASSERTION",
                   "comment": f"status={c['status']}; distribuido={c['distribuido']}; vinculo={c['vinculo']}. {c.get('nota', '')}".strip()}
        if c["origem"]["type"] == "dub":
            package["versionInfo"] = ctx.deps[c["origem"]["pacote"]]["version"]
        doc["packages"].append(package)
        refs |= {t for t in re.findall(r"LicenseRef-[A-Za-z0-9.-]+", c["licenca_concluida"])}
        artifact = c.get("artefato") or ("inochi-creator.exe" if c["distribuido"] in {"sim", "bloqueado"} else None)
        relation = {"estatico": "STATIC_LINK", "embutido": "CONTAINS", "executavel": "GENERATED_FROM",
                    "dinamico": "DYNAMIC_LINK"}.get(c["vinculo"])
        if artifact and relation:
            doc["relationships"].append({"spdxElementId": spdx_id("File-" + artifact), "relationshipType": relation,
                                         "relatedSpdxElement": spdx_id(c["id"])})
        elif c["tipo"] == "modelo-teste":
            doc["relationships"].append({"spdxElementId": spdx_id(c["id"]), "relationshipType": "TEST_OF",
                                         "relatedSpdxElement": spdx_id("File-inochi-creator.exe")})
        else:
            doc["relationships"].append({"spdxElementId": spdx_id(c["id"]), "relationshipType": "OTHER",
                                         "relatedSpdxElement": "SPDXRef-DOCUMENT",
                                         "comment": f"não distribuído no Windows ({c['vinculo']})"})
    descriptions = {"LicenseRef-Inochi2D-Branding": "Ativos de marca do Inochi2D Project; o README do upstream exige permissão para uso em pacotes não oficiais.",
                    "LicenseRef-MSVC-Runtime": "Runtime Visual C++ da Microsoft, redistribuível conforme os termos de licença do Visual Studio.",
                    "LicenseRef-Windows-OS": "Componente do sistema operacional Windows; não redistribuído."}
    for ref in sorted(refs):
        doc["hasExtractedLicensingInfos"].append({"licenseId": ref, "extractedText": descriptions.get(ref, ref), "name": ref})
    return doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "sbom", "notices"])
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--deps-dir", type=Path)
    parser.add_argument("--skip", action="append", default=[], help="Pacote não obtido neste ambiente")
    parser.add_argument("--check", action="store_true", help="sbom/notices: falhar se o arquivo versionado divergir")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--require-distributable", action="store_true",
                        help="check: falhar se algum componente distribuído não estiver aprovado")
    args = parser.parse_args(argv)
    ctx = Context(args.root, args.deps_dir if args.deps_dir else args.root / ".deps", set(args.skip))
    if args.command == "check":
        report = check(ctx)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if report["errors"]:
            return 1
        return 1 if args.require_distributable and not report["distribution_approved"] else 0
    if args.command == "sbom":
        content = json.dumps(sbom_document(ctx), ensure_ascii=False, indent=2) + "\n"
        target = args.output or args.root / SBOM.relative_to(ROOT)
    else:
        content = notices_text(ctx)
        target = args.output or args.root / NOTICES.relative_to(ROOT)
    if args.check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        if current != content:
            print(f"{target.name} desatualizado: rode tools/license_audit.py {args.command}", file=sys.stderr)
            return 1
        print(json.dumps({"file": str(target.name), "status": "atualizado"}))
        return 0
    target.write_text(content, encoding="utf-8")
    print(json.dumps({"file": str(target.name), "sha256": sha256_bytes(content.encode("utf-8"))}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
