"""Conferência da escolha do leitor de PSD na P20."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REVISAO = "eb5190104e0c958149c87b24049d206a6912883a"
ARQUIVOS = ["BASE.lock","source/creator/io/psd.d","tools/p17_editor/check.py","tests/p17/test_preflight.py"]
PATCH = "patches/psd-d/0001-zip-mascara-alfa.patch"


def validar(dep, lock, prova):
    erros = []
    if (dep.get("decisao") != "so_teste" or dep.get("distribuicao") != "nao_distribuido"
            or dep.get("fonte") != "BASE.lock" or set(dep.get("sha256") or {}) != {PATCH}):
        erros.append("P17: patch do psd-d reservado ao piloto comparativo")
    pacotes = [p for p in lock["dub_dependencies"] if p["name"] == "psd-d"]
    if (len(pacotes) != 1 or pacotes[0].get("patches")
            or pacotes[0].get("commit") != dep.get("commit")
            or pacotes[0].get("version") != dep.get("versao")):
        erros.append("P17: psd-d divergente ou modificado no BASE.lock")
    if (prova.get("commit") != REVISAO or prova.get("execucao") != 51167811296
            or set(prova.get("arquivos", {})) != set(ARQUIVOS)):
        erros.append("P17: revisão ou arquivos de referência incompatíveis")
    raw, zip_info = prova.get("raw", {}), prova.get("zip", {})
    if (raw.get("shifted_raw_exact") is not True or raw.get("implicit_alpha_cases") != 3
            or zip_info.get("exact") != ["zip", "prediction", "mixed"]
            or zip_info.get("rejected") != ["truncated", "extra", "small", "large", "checksum"]):
        erros.append("P17: resultados incompletos para máscara, alfa ou ZIP")
    return erros


def conferir(raiz, dep, checkout=None):
    try:
        prova = json.loads((raiz / "docs/p20/psd.json").read_text(encoding="utf-8"))
        lock = json.loads((raiz / "BASE.lock").read_text(encoding="utf-8"))
        erros = validar(dep, lock, prova)
        if not (raiz / PATCH).is_file():
            erros.append("P17: patch de comparação ausente")
        if checkout is not None:
            piloto = json.loads((checkout / "BASE.lock").read_text(encoding="utf-8"))
            erros += validar(dep, piloto, prova)
            for nome in ARQUIVOS:
                dados = (checkout / nome).read_bytes().replace(b"\r\n", b"\n")
                if hashlib.sha256(dados).hexdigest() != prova["arquivos"].get(nome):
                    erros.append(f"P17: arquivo diferente da revisão testada: {nome}")
        return erros
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return [f"P17: evidência ausente ou inválida ({exc})"]


if __name__ == "__main__":
    reg = json.loads((ROOT / "docs/p20/registro.json").read_text(encoding="utf-8"))
    item = next(d for d in reg["dependencias"] if d["id"] == "psd-d-patch-p17")
    falhas = conferir(ROOT, item, Path(sys.argv[1]))
    if falhas:
        raise SystemExit("\n".join(falhas))
    print(f"P17 {REVISAO}: leitor, testes e psd-d sem patch conferidos.")
