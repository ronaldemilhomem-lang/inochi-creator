#!/usr/bin/env python3
"""Install the exact experimental compiler from the official release, by hash."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))["toolchain"]
    version = lock["ldc"]
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        parser.error("Este candidato da toolchain atende somente x64")
    if platform.system() == "Windows":
        archive_name = f"ldc2-{version}-windows-x64.7z"
        checksum = lock["windows_archive_sha256"]
    elif platform.system() == "Linux":
        archive_name = f"ldc2-{version}-linux-x86_64.tar.xz"
        checksum = lock["linux_archive_sha256"]
    else:
        parser.error("Plataforma não coberta por esta fundação")
    destination = args.destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / archive_name
    url = f"https://github.com/ldc-developers/ldc/releases/download/v{version}/{archive_name}"
    with urllib.request.urlopen(url, timeout=60) as response, archive.open("wb") as stream:
        shutil.copyfileobj(response, stream)
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != checksum:
        parser.exit(1, "SHA-256 divergente: compiler não será extraído ou executado\n")
    if platform.system() == "Windows":
        sevenzip = shutil.which("7z")
        if not sevenzip:
            parser.exit(1, "7-Zip necessário para extrair a release oficial Windows\n")
        subprocess.run([sevenzip, "x", "-y", f"-o{destination}", str(archive)], check=True,
                       stdout=subprocess.DEVNULL)
        executable_name = "ldc2.exe"
    else:
        with tarfile.open(archive) as source:
            source.extractall(destination, filter="data")
        executable_name = "ldc2"
    candidates = list(destination.glob(f"*/bin/{executable_name}"))
    if len(candidates) != 1:
        parser.exit(1, "Estrutura inesperada no pacote LDC\n")
    binary_dir = candidates[0].parent
    if os.environ.get("GITHUB_PATH"):
        with open(os.environ["GITHUB_PATH"], "a", encoding="utf-8") as stream:
            stream.write(str(binary_dir) + "\n")
    print(json.dumps({"compiler_bin": str(binary_dir), "sha256": actual,
                      "version": version, "production_approved": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
