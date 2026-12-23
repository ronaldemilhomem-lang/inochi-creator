"""Inventário de suporte do GCC a partir dos mapas GNU ld do piloto Windows."""
import json
from pathlib import Path
import re

OUT = Path(__file__).resolve().parents[1] / "build/p20-religacao"


def analyze(text):
    header, sep, _ = text.partition("Discarded input sections")
    if not sep:
        header, sep, _ = text.partition("Memory Configuration")
    if not sep or "Archive member included" not in header:
        raise ValueError("Mapa de ligação incompleto")
    pattern = r"^(?:.*[/\\])?(lib[\w.-]+\.a)\(([^)]+)\)"
    members = {}
    for lib, obj in re.findall(pattern, header, re.M):
        members.setdefault(lib, set()).add(obj)
    if "version.o" not in members.get("libavutil.a", set()):
        raise ValueError("Mapa sem version.o da libavutil")
    loaded = re.findall(r"^LOAD (.+)$", text, re.M)
    files = {path.strip().replace("\\", "/").split("/")[-1] for path in loaded}
    if not any(name.startswith("libatomic") for name in files):
        raise ValueError("Mapa sem resolução de -latomic")
    return {name: sorted(members.get(name, set())) for name in sorted(files | members.keys())
            if name.startswith(("libatomic", "libgcc", "libmingw", "libmsvcrt", "libucrt"))}


def check_changes(before, after):
    expected = {"libavutil/libavutil.a", "ffmpeg.exe", "ffprobe.exe"}
    for data in (before, after):
        if set(data) != expected or not all(re.fullmatch("[0-9a-f]{64}", h) for h in data.values()):
            raise ValueError("Registro de hashes incompleto")
    for name in expected:
        if before[name] == after[name]:
            raise ValueError(f"Arquivo sem alteração: {name}")


def main():
    def hashes(stage):
        lines = (OUT / (stage + ".sha256")).read_text().splitlines()
        return {line[66:]: line[:64] for line in lines}

    check_changes(hashes("antes"), hashes("depois"))
    report = {}
    for prog in ("ffmpeg", "ffprobe"):
        data = analyze((OUT / (prog + ".map")).read_text(encoding="utf-8", errors="replace"))
        report[prog] = data
        print("P20 objetos", prog, {key: len(value) for key, value in data.items()})
    (OUT / "objetos.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
