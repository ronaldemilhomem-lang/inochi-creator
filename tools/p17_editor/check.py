"""Windows editor integration test with synthetic PSDs and a disposable project."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from a06_roundtrip import run_script, opener


def main():
    root = Path("build/native").resolve()
    exe = "inochi-creator-automacao.exe"
    info = opener.prepare_app(Path("out"), root, True, exe)
    (root/"broken.psd").write_bytes(b"8BPS")
    state = dict(acao="estado")
    saved = root/"Salvo.inx"

    def load(name, accept=True, keep=True):
        return dict(acao="importar_psd", arquivo=str(root/name), aceitar=accept, pastas=keep)

    steps = [load("copy.psd"), state, dict(acao="salvar_como", arquivo=str(saved)), state,
             load("copy.psd", False), state, load("broken.psd"), state,
             load("roundtrip-4k.psd"), state, load("copy.psd", keep=False), state]
    log = run_script(root/"app", exe, root/"session", steps, 180, False)
    log["editor"] = info
    (root/"report.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(log, ensure_ascii=False))
    rows = log["passos"]
    if (not log["concluido"] or log["timeout"] or log["crashdumps"] or log["exit_code"] != 0
            or len(rows) != len(steps) or any("excecao" in r for r in rows)):
        raise RuntimeError("Execução incompleta ou erro no editor.")
    for i in (0, 4, 6, 8, 10):
        success = i in (0, 10)
        r = rows[i]
        if (r["ok"] != success or r["mesmo_projeto"] == success or r["mesmo_modelo"] == success):
            raise RuntimeError(f"Troca de projeto incorreta no passo {i}.")
    if not rows[2]["ok"] or not saved.is_file():
        raise RuntimeError("O projeto de controle não foi salvo.")
    for i in range(1, len(rows), 2):
        r = rows[i]
        if not r["ok"] or r["nos"] != 13 or r["texturas"] != 12:
            raise RuntimeError(f"Camadas ou texturas divergentes no passo {i}.")
        if i in (3, 5, 7, 9) and Path(r["projeto"]) != saved:
            raise RuntimeError("O caminho do projeto salvo mudou.")
        if i in (1, 11) and r["projeto"]:
            raise RuntimeError("A importação manteve o caminho do projeto anterior.")


if __name__ == "__main__":
    main()
