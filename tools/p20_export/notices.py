"""Collect the original notices for the exact private PSD runtime."""
import hashlib
import json
from pathlib import Path

NODE_LICENSE = "0d3371e921ea91519c5fb046f169eb2fb3ac3a9cee53d06a7e87604425dc491b"
EXPECTED = {"ag-psd": ("34.2.6", "MIT"), "base64-js": ("1.5.1", "MIT"),
            "pako": ("2.1.0", "(MIT AND Zlib)")}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def collect(modules, node_license, lock):
    node = read(node_license)
    if sha(node) != NODE_LICENSE:
        raise ValueError("LICENSE do Node 24.24.0 divergente")
    entries = {"node-24.24.0.txt": node}
    packages = lock["packages"]
    installed = {p.name for p in modules.iterdir() if not p.name.startswith(".")}
    if installed != set(EXPECTED) or set(packages) != {"", *("node_modules/" + n for n in EXPECTED)}:
        raise ValueError("Conjunto de dependências inesperado")
    for name, (version, license_id) in EXPECTED.items():
        folder = modules / name
        metadata = json.loads(read(folder / "package.json"))
        pinned = packages["node_modules/" + name]
        if (metadata["name"] != name or (folder / "node_modules").exists()
                or any((m["version"], m["license"]) != (version, license_id)
                       for m in (metadata, pinned))):
            raise ValueError(f"{name}: versão, licença ou dependências divergentes")
        files = [p for p in folder.iterdir() if p.name.lower() in ("license", "license.md", "license.txt")]
        if len(files) != 1:
            raise ValueError(f"{name}: arquivo de licença ausente ou ambíguo")
        text = read(files[0])
        if b"permission is hereby granted" not in text.lower() or b"copyright" not in text.lower():
            raise ValueError(f"{name}: aviso MIT incompleto")
        entries[f"{name}-{version}.txt"] = text
    source = read(modules / "pako/lib/zlib/deflate.js")
    start = source.index(b"// (C)")
    end = source.index(b"\n\n", start)
    notice = source[start:end]
    if b"This notice may not be removed" not in notice:
        raise ValueError("Aviso Zlib incompleto")
    entries["pako-2.1.0-zlib.txt"] = notice + b"\n"
    return entries


def verify(folder, hashes):
    actual = {p.name: sha(p.read_bytes()) for p in folder.iterdir()}
    if actual != hashes:
        raise ValueError("Avisos ausentes, alterados ou extras no exportador")


def prepare(package, node_license):
    lock = json.loads(Path(__file__).with_name("package-lock.json").read_bytes())
    notices = collect(package / "node_modules", node_license, lock)
    folder = package / "licenses"
    folder.mkdir()
    for name, data in notices.items():
        (folder / name).write_bytes(data)
    hashes = {name: sha(data) for name, data in notices.items()}
    reference = Path(__file__).resolve().parents[2] / "docs/p20/avisos-psd.json"
    if hashes != json.loads(reference.read_bytes())["sha256"]:
        raise ValueError("Avisos do pacote diferentes da revisão da P20")
    verify(folder, hashes)
    print("P20 LICENSE", json.dumps(hashes, sort_keys=True), flush=True)
    return hashes
