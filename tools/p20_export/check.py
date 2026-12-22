"""Exercise the packaged PSD adapter without a global Node installation."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "build/p17/tools/p17"
sys.path.insert(0, str(PILOT))


def sample():
    base = dict(name="Base", visible=True, opacity=255, blend="normal", left=0, top=0,
                width=8, height=8, rgba="243f80ff" * 64)
    mask = dict(left=2, top=1, width=4, height=4, right=6, bottom=5, defaultColor=0,
                rgba="000000ff808080ffffffffffffffffff" * 4)
    detail = dict(base, name="Franja çã", left=1, top=1, width=6, height=5,
                  rgba="ff8040ff4080ff80" * 15, mask=mask)
    hidden = dict(base, name="Oculta", visible=False, left=-2, rgba="008080ff" * 64)
    group = dict(name="Cabelo", visible=True, opacity=255, blend="normal", children=[detail, hidden])
    return dict(width=8, height=8, layers=[base, group])


def invoke(package, command, source, dest):
    node = package / ("node.exe" if os.name == "nt" else "node")
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
    env["PATH"] = ""
    subprocess.run([str(node), "--no-global-search-paths", "--no-addons",
                    str(package / "tree_adapter.cjs"), command, str(source), str(dest)],
                   cwd=package, env=env, check=True, timeout=45, stderr=subprocess.PIPE)


def main():
    from notices import prepare, verify
    from export_matrix import read_composite, verify_channels
    from export_verified import verified_export

    # A short Windows TEMP alias (RUNNER~1) is not a valid firewall program path.
    folder = ROOT / "build" if "--windows-offline" in sys.argv else None
    with tempfile.TemporaryDirectory(prefix="P20 PSD ", dir=folder) as tmp:
        root = Path(tmp)
        package = root / "Conversor local"
        package.mkdir()
        node = Path(shutil.which("node")).resolve()
        shutil.copy2(node, package / ("node.exe" if os.name == "nt" else "node"))
        shutil.copy2(PILOT / "tree_adapter.cjs", package)
        shutil.copytree(Path(__file__).parent / "node_modules", package / "node_modules")
        runtime = subprocess.check_output([str(package / ("node.exe" if os.name == "nt" else "node")),
                                           "--version"], text=True).strip()
        print("Runtime privado", runtime, flush=True)
        if runtime != "v24.24.0":
            raise RuntimeError("Versão inesperada do Node")
        hashes = prepare(package, ROOT / "build/node-source/LICENSE")
        isolation = nullcontext()
        if "--windows-offline" in sys.argv:
            from offline_windows import blocked
            isolation = blocked((package / "node.exe").resolve(strict=True))
        with isolation:
            result = exercise(root, package, verified_export, verify_channels, read_composite)
        verify(package / "licenses", hashes)
        shutil.copytree(package / "licenses", ROOT / "build/p20-notices", dirs_exist_ok=True)
        print("P20 PSD OK", json.dumps(result))


def exercise(root, package, verified_export, verify_channels, read_composite):
    doc = sample()
    target = root / "Modelo teste.psd"
    def adapter(*args):
        invoke(package, *args)
    result = verified_export(doc, target, invoke=adapter)
    result["pixels"] = verify_channels(target, doc)
    result["preview"] = read_composite(target, doc)
    if not result["preview"]["passed"]:
        raise RuntimeError("Composição divergente")
    original = target.read_bytes()
    (package / "node_modules/ag-psd").rename(package / "removido")
    try:
        verified_export(doc, target, replace=True, invoke=adapter)
    except subprocess.CalledProcessError as exc:
        if b"Cannot find module 'ag-psd'" not in exc.stderr:
            raise
        if target.read_bytes() != original:
            raise RuntimeError("O destino foi alterado após falha")
    else:
        raise RuntimeError("Dependência externa encontrada")
    return result



if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        if exc.stderr:
            print(exc.stderr.decode("utf-8", "replace")[-1200:], file=sys.stderr)
        raise
