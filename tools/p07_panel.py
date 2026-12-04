#!/usr/bin/env python3
"""Exercise the Creator timeline with an ImGui context after a linux-full build."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from p07_pilot import ROOT, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dub-home", type=Path, required=True)
    parser.add_argument("--stage", choices=("p07", "p08"), default="p07")
    args = parser.parse_args()
    build = ROOT / "build" / args.stage
    environment = dict(os.environ, DUB_HOME=str(args.dub_home.resolve()))
    command = ["dub", "describe", "--skip-registry=all", "--compiler=ldc2",
               "--arch=x86_64", "--build=release", "--config=linux-full"]
    description = subprocess.run(command, cwd=ROOT, env=environment, check=True, capture_output=True,
                                 encoding="utf-8", timeout=60)
    targets = json.loads(description.stdout)["targets"]
    settings = next(target["buildSettings"] for target in targets if target["rootPackage"] == "inochi-creator")

    app = ROOT / "source/app.d"
    # Keep app's module for the widgets that import it, using the test as the entry point.
    app_text = app.read_text(encoding="utf-8")
    if "\nint main(string[] args)" not in app_text:
        raise RuntimeError("Não foi possível localizar a entrada do editor no teste do painel")
    app_copy = build / "app.d"
    app_copy.write_text(app_text.replace("\nint main(string[] args)", "\nint creatorMain(string[] args)", 1),
                        encoding="utf-8")
    binary = build / f"{args.stage}_panel"
    cimgui = ROOT / ".deps/i2d-imgui/libs/x86_64/linux/Static/cimgui.a"
    libraries = ["SDL2" if name == "sdl2" else name for name in settings["libs"]]
    run(["ldc2", "-release", f"-of={binary}", *settings["dflags"],
         *(f"-I{path}" for path in settings["importPaths"]), *(f"-J{path}" for path in settings["stringImportPaths"]),
         *(f"-d-version={item}" for item in settings["versions"]), str(ROOT / "tests" / args.stage / "painel.d"),
         str(app_copy),
         *(path for path in settings["sourceFiles"] if path.endswith(".d") and Path(path) != app),
         *settings["linkerFiles"], str(cimgui),
         *(f"-L=-l{lib}" for lib in libraries), *(f"-L={flag}" for flag in settings["lflags"])])
    result = json.loads(run([str(binary), str(build / "animacao.inp")], capture=True))
    output = ROOT / "artifacts" / f"{args.stage}-painel.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
