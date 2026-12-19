"""Build the probe with every module of the pinned psd-d package."""
from pathlib import Path
import subprocess

src = Path(".deps/psd-d/source")
modules = sorted(str(p) for p in src.rglob("*.d"))
if not modules:
    raise SystemExit("Execute python tools/pinned_deps.py fetch --only psd-d")
subprocess.run(["ldc2", "-I"+str(src), "-boundscheck=on", "-of=reader.exe",
                "tools/p17_legacy/read_layers.d", *modules], check=True)
