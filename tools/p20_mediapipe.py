"""P20: conferir o recorte revisado do MediaPipe sem executar código externo."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/google-ai-edge/mediapipe"
COMMIT = "dd1d0716a979cc3c94803df6c65c0cde3c53726e"
ALVO = "//mediapipe/tasks/c:mediapipe_source"
CORE = "mediapipe/tasks/cc/core/"
ARQUIVOS = (
    ".bazelversion", "mediapipe/tasks/c/BUILD", CORE + "BUILD", CORE + "task_runner.cc",
    CORE + "logging/factory/BUILD", CORE + "logging/factory/logging_factory.cc",
    CORE + "logging/tasks_dummy_logger.h",
)


def validar(dep, manifesto):
    erros = []
    if (dep.get("repositorio") != REPO or dep.get("commit") != COMMIT
            or dep.get("versao") != "1.3.0" or dep.get("alvo_bazel") != ALVO):
        erros.append("mediapipe: origem, revisão ou alvo de compilação diferente do revisado")
    if not isinstance(manifesto, dict) or manifesto.get("commit") != COMMIT:
        return erros + ["mediapipe: manifesto de fonte ausente ou incompatível"]
    hashes = manifesto.get("sha256")
    if (not isinstance(hashes, dict) or set(hashes) != set(ARQUIVOS)
            or any(not isinstance(h, str) or len(h) != 64 or set(h) - set("0123456789abcdef")
                   for h in hashes.values())):
        erros.append("mediapipe: inventário de arquivos da fonte inválido")
    return erros


def conferir_arquivos(raiz, manifesto):
    erros = []
    for nome in ARQUIVOS:
        try:
            dados = (raiz / nome).read_bytes().replace(b"\r\n", b"\n")
        except OSError:
            erros.append(f"mediapipe: arquivo ausente {nome}")
            continue
        if hashlib.sha256(dados).hexdigest() != manifesto["sha256"][nome]:
            erros.append(f"mediapipe: arquivo diferente do revisado {nome}")
    return erros


def main(raiz):
    reg = json.loads((ROOT / "docs/p20/registro.json").read_text(encoding="utf-8"))
    dep = next(d for d in reg["dependencias"] if d["id"] == "mediapipe")
    manifesto = json.loads((ROOT / "docs/p20/mediapipe.json").read_text(encoding="utf-8"))
    erros = validar(dep, manifesto)
    revisao = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=raiz, text=True).strip()
    if revisao != COMMIT:
        erros.append("mediapipe: commit inesperado no checkout")
    if not erros:
        erros.extend(conferir_arquivos(raiz, manifesto))
    if erros:
        raise SystemExit("\n".join(erros))
    print(f"MediaPipe {revisao}: {len(ARQUIVOS)} arquivos conferidos, alvo {ALVO}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
