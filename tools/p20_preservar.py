"""Confere o ZIP arquivado da P20 e, opcionalmente, os quatro binários."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

import p20_ffmpeg as ff

# Digest externo do artefato 17617005919 da execução 51222302952.
ARCHIVE = "388ede1d05fbf7579b436930bbe2c01704c0d4c036d2c5e7ce4c65f1ef90bedc"


def manifest(text):
    files = {}
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) [ *]([A-Za-z0-9][A-Za-z0-9_.-]*)", line)
        if not match or match[2].lower() in files:
            raise ValueError(f"Entrada inválida ou repetida: {line}")
        files[match[2].lower()] = match[1]
    return files


def check_binaries(folder, inventory):
    for name in ("ffmpeg", "ffprobe"):
        if ff.digest(folder / (name + ".exe")) != inventory["programas"][name]["sha256"]:
            raise ValueError(f"Executável divergente: {name}")
    for name in ff.RUNTIME:
        if ff.digest(folder / name) != inventory["dependencias"][name]["sha256"]:
            raise ValueError(f"DLL divergente: {name}")


def verify(path, folder=None):
    if ff.digest(path) != ARCHIVE:
        raise ValueError("ZIP diferente do piloto arquivado")
    with ZipFile(path) as archive:
        hashes = manifest(archive.read("SHA256SUMS").decode())
        names = [name for name in archive.namelist() if name != "SHA256SUMS"]
        if len(names) != len(hashes) or {n.lower() for n in names} != hashes.keys():
            raise ValueError("Conteúdo divergente do manifesto")
        for name in names:
            if hashlib.sha256(archive.read(name)).hexdigest() != hashes[name.lower()]:
                raise ValueError(f"Arquivo divergente: {name}")
        if hashes[ff.SOURCE] != ff.SHA or hashes["build_ffmpeg.sh"] != ff.RECIPE:
            raise ValueError("Fonte ou receita incompatível com a P18")
        inventory = json.loads(archive.read("inventario.json"))
        if folder is not None:
            check_binaries(folder, inventory)
        return len(names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--binarios", type=Path)
    args = parser.parse_args()
    try:
        count = verify(args.zip, args.binarios)
    except (OSError, BadZipFile, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"P20: ZIP e {count} arquivos conferidos.")
    if args.binarios is not None:
        print("FFmpeg, FFprobe e as duas DLLs correspondem ao inventário.")
