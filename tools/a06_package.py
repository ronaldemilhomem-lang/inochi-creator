#!/usr/bin/env python3
"""A06: reference package of the Windows editor and its installation test. Stdlib only.

build
    Zips the reference build (out/inochi-creator.exe and the DLLs next to it) with LICENSE,
    THIRD-PARTY-NOTICES.txt, the SBOM and a LEIA-ME into InochiVTuber-referencia-<commit>.zip.
    The zip is deterministic: sorted entries, fixed timestamp and permissions. MANIFESTO.json
    inside lists the SHA-256 of every file. The package is for internal tests only: the license
    audit still blocks distribution (Inochi2D brand assets, Visual Studio terms; ADR-004).

install-test (Windows)
    Extracts the zip into a folder whose path has accents and spaces, checks every file against
    the manifest, starts the editor empty and with a model whose path also has accents, checks
    that nothing was written into the program folder, and removes the folder ("uninstall").
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import a06_open_models as opener  # noqa: E402

TOP = "InochiVTuber-referencia"
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
REPO_FILES = {"LICENSE": "LICENSE", "THIRD-PARTY-NOTICES.txt": "THIRD-PARTY-NOTICES.txt",
              "docs/licencas/sbom-windows-x64.spdx.json": "SBOM-windows-x64.spdx.json"}
INSTALL_PARENT = "Instalação de Teste"
INSTALL_DIR = "Programas Áudio e Vídeo"
MODEL_DIR = "Modelos do Usuário"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def program_files(out_dir: Path) -> tuple[dict[str, bytes], list[str]]:
    """The reference .exe and the DLLs next to it; anything else in out/ is reported, not packed."""
    chosen, ignored = {}, []
    for path in sorted(out_dir.iterdir()):
        if not path.is_file():
            ignored.append(path.name + "/")
        elif path.name == "inochi-creator.exe" or path.suffix.lower() == ".dll":
            chosen[path.name] = path.read_bytes()
        else:
            ignored.append(path.name)
    if "inochi-creator.exe" not in chosen:
        raise ValueError(f"{out_dir}: inochi-creator.exe ausente")
    return chosen, ignored


def distribution_blockers(inventory: dict) -> dict:
    """Same lists as license_audit.check, read straight from the inventory.

    The full audit also re-hashes notice texts and dependency checkouts, which depends on the
    machine (line endings on a Windows checkout, for example); the package only needs the lists."""
    components = inventory["componentes"]
    open_items = sorted(f"{c['id']}={c['status']}" for c in components
                        if c["distribuido"] == "sim" and c["status"] != "aprovado")
    blocked = sorted(c["id"] for c in components if c["distribuido"] == "bloqueado")
    return {"distributed_not_approved": open_items, "blocked_assets": blocked,
            "distribution_approved": not open_items and not blocked}


def readme(commit: str, audit: dict) -> str:
    blocked = ", ".join(audit.get("blocked_assets") or []) or "nenhum"
    pending = ", ".join(audit.get("distributed_not_approved") or []) or "nenhum"
    return f"""InochiVTuber - pacote de referência do editor (A06)
Commit: {commit}

USO INTERNO, SÓ PARA TESTES. NÃO DISTRIBUA ESTE PACOTE.
A auditoria de licenças ainda não libera a distribuição:
- ativos de marca bloqueados: {blocked};
- componentes sem aprovação para distribuir: {pending}.
(docs/decisoes/ADR-004-licencas-e-ativos.md)

Como usar: extraia a pasta e abra inochi-creator.exe. Não precisa instalar o runtime do
Visual C++ (CRT estático). Para remover, apague a pasta; as configurações ficam em
%APPDATA%\\inochi-creator.

Licenças: LICENSE (editor), THIRD-PARTY-NOTICES.txt (terceiros) e SBOM-windows-x64.spdx.json.
MANIFESTO.json traz o SHA-256 de cada arquivo deste pacote.
"""


def build(out_dir: Path, output: Path, commit: str, audit: dict) -> dict:
    program, ignored = program_files(out_dir)
    files = dict(program)
    for source, name in REPO_FILES.items():
        files[name] = (ROOT / source).read_bytes()
    files["LEIA-ME.txt"] = readme(commit, audit).encode("utf-8")
    manifest = {"schema_version": 1, "stage": "A06", "commit": commit, "uso": "interno, somente testes",
                "distribuicao_aprovada": bool(audit.get("distribution_approved")),
                "bloqueios": {"ativos": audit.get("blocked_assets") or [],
                              "componentes": audit.get("distributed_not_approved") or []},
                "arquivos": {name: {"bytes": len(data), "sha256": sha256(data)} for name, data in sorted(files.items())},
                "ignorados_de_out": ignored}
    files["MANIFESTO.json"] = (json.dumps(manifest, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"{TOP}-{commit[:12]}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{TOP}/{name}", date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 0
            archive.writestr(info, files[name])
    data = target.read_bytes()
    return {"zip": target.name, "zip_bytes": len(data), "zip_sha256": sha256(data), "manifesto": manifest}


def verify_extracted(root: Path, manifest: dict) -> list[str]:
    problems = []
    for name, info in manifest["arquivos"].items():
        path = root / name
        if not path.is_file():
            problems.append(f"ausente: {name}")
        elif sha256(path.read_bytes()) != info["sha256"]:
            problems.append(f"hash divergente: {name}")
    expected = set(manifest["arquivos"]) | {"MANIFESTO.json"}
    problems += [f"inesperado: {p.name}" for p in root.iterdir() if p.name not in expected]
    return problems


def snapshot(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): sha256(p.read_bytes()) for p in sorted(folder.rglob("*")) if p.is_file()}


def start_empty(app: Path, work: Path, timeout: float, settle: float) -> dict:
    """Editor without a model: the window must appear and stay open."""
    config = work / "config"
    config.mkdir(parents=True)
    (config / "settings.json").write_text(json.dumps(opener.SETTINGS), encoding="utf-8")
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(config), GALLIUM_DRIVER="llvmpipe")
    before = opener._dumps()
    start = time.perf_counter()
    process = subprocess.Popen([str(app / "inochi-creator.exe")], cwd=app, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = {"state": "timeout", "seconds_to_window": None, "titles_seen": []}
    try:
        while time.perf_counter() - start < timeout:
            if process.poll() is not None:
                result["state"] = f"exited_code_{process.returncode}"
                break
            titles = opener._window_titles(process.pid)
            result["titles_seen"] = sorted(set(result["titles_seen"]) | set(titles))
            if any(t.startswith("Inochi Creator") for t in titles):
                result.update(state="opened", seconds_to_window=round(time.perf_counter() - start, 3))
                break
            time.sleep(0.05)
        if result["state"] == "opened":
            end = time.perf_counter() + settle
            while time.perf_counter() < end and process.poll() is None:
                time.sleep(0.1)
            if process.poll() is not None:
                result["state"] = f"exited_after_open_code_{process.returncode}"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(30)
    result["crashdumps"] = sorted(opener._dumps() - before)
    return result


def install_test(package: Path, model: Path, mesa: bool, timeout: float, settle: float) -> dict:
    with tempfile.TemporaryDirectory(prefix="ivt-a06-inst-") as temp:
        base = Path(temp) / INSTALL_PARENT
        install = base / INSTALL_DIR
        install.mkdir(parents=True)
        with zipfile.ZipFile(package) as archive:
            archive.extractall(install)
        app = install / TOP
        manifest = json.loads((app / "MANIFESTO.json").read_text(encoding="utf-8"))
        problems = verify_extracted(app, manifest)
        report = {"caminho_de_instalacao": str(app), "arquivos_conferidos": len(manifest["arquivos"]),
                  "problemas_de_extracao": problems}
        if mesa:  # o runner não tem GPU; as DLLs do Mesa entram antes da fotografia da pasta
            info = opener.prepare_app(app, Path(temp) / "mesa", True)
            for dll in opener.MESA_DLLS:
                shutil.copy2(Path(temp) / "mesa" / "app" / dll, app / dll)
            report["gl_backend"] = info["gl_backend"]
        before = snapshot(app)
        report["abrir_vazio"] = start_empty(app, base / "execucao-vazia", timeout, settle)
        report["abrir_modelo"] = opener.open_once(app, model, base / MODEL_DIR / "execucao", timeout, settle)
        after = snapshot(app)
        report["pasta_do_programa_inalterada"] = before == after
        report["arquivos_novos_na_pasta"] = sorted(set(after) - set(before))
        report["arquivos_alterados_na_pasta"] = sorted(k for k in before if k in after and before[k] != after[k])
        shutil.rmtree(install)
        report["desinstalado"] = not install.exists()
    failures = list(report["problemas_de_extracao"])
    if report["abrir_vazio"]["state"] != "opened" or report["abrir_vazio"]["crashdumps"]:
        failures.append(f"abrir vazio: {report['abrir_vazio']['state']}")
    if report["abrir_modelo"]["state"] != "opened" or report["abrir_modelo"]["crashdumps"]:
        failures.append(f"abrir modelo: {report['abrir_modelo']['state']}")
    if not report["pasta_do_programa_inalterada"]:
        failures.append("o editor gravou na pasta do programa")
    if not report["desinstalado"]:
        failures.append("a pasta não pôde ser removida")
    report.update(failures=failures, result="aprovado" if not failures else "reprovado",
                  clean_windows_validated=False, gpu_validated=False)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out-dir", type=Path, required=True)
    b.add_argument("--output", type=Path, required=True)
    b.add_argument("--commit", required=True)
    b.add_argument("--report", type=Path, required=True)
    t = sub.add_parser("install-test")
    t.add_argument("--zip", type=Path, required=True)
    t.add_argument("--model", type=Path, required=True)
    t.add_argument("--mesa", action="store_true")
    t.add_argument("--timeout", type=float, default=180)
    t.add_argument("--settle", type=float, default=5)
    t.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "build":
        audit = distribution_blockers(json.loads((ROOT / "docs/licencas/inventario.json").read_text(encoding="utf-8")))
        report = build(args.out_dir, args.output, args.commit, audit)
        code = 0
    else:
        if os.name != "nt":
            print("o teste de instalação precisa do Windows", file=sys.stderr)
            return 2
        report = install_test(args.zip, args.model, args.mesa, args.timeout, args.settle)
        code = 0 if report["result"] == "aprovado" else 1
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {k: report[k] for k in ("zip", "zip_bytes", "zip_sha256", "result", "failures") if k in report}
    print(f"::notice title=a06_pacote_{args.command}::" + json.dumps(summary, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
