"""Windows editor integration test with synthetic PSDs and a disposable project."""
import json
import math
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from a06_roundtrip import run_script, opener, texture_contents, texture_check, compare_rgba, SETTLE_FRAMES


def main():
    root = Path("build/native").resolve()
    exe = "inochi-creator-automacao.exe"
    info = opener.prepare_app(Path("out"), root, True, exe)
    (root/"broken.psd").write_bytes(b"8BPS")
    original = root/"roundtrip-4k.psd"
    raw = bytearray(original.read_bytes())
    source_hash = sha256(raw).hexdigest()
    # First layer of the controlled fixture has a simple 20-byte mask.
    def field(offset, width=4):
        return int.from_bytes(raw[offset:offset+width], "big")
    offset = 26
    for _ in range(2):
        offset += 4 + field(offset)
    record = offset + 10
    mask = record + 18 + 6 * field(record+16, 2) + 16
    if field(mask) != 20:
        raise RuntimeError("Máscara de controle não encontrada.")
    raw[mask+4+17] = 4  # invert: psd-d discards this flag
    (root/"unsupported.psd").write_bytes(raw)
    state = dict(acao="estado")
    saved = root/"Salvo.inx"

    def load(name, accept=True, keep=True):
        return dict(acao="importar_psd", arquivo=str(root/name), aceitar=accept, pastas=keep)

    def capture(name):
        return [dict(acao="esperar", quadros=5 * SETTLE_FRAMES),
                dict(acao="capturar", arquivo=str(root/name), medir_camera=True)]

    steps = [load("copy.psd"), state, dict(acao="salvar_como", arquivo=str(saved)), state,
             load("roundtrip-4k.psd", False), state, load("broken.psd"), state,
             load("unsupported.psd"), state, load("roundtrip-4k.psd", keep=False), state]
    steps += capture("before.rgba") + [dict(acao="salvar_como", arquivo=str(root/"Base.inx"))]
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
    for i in range(1, 12, 2):
        r = rows[i]
        if not r["ok"] or r["nos"] != 13 or r["texturas"] != 12:
            raise RuntimeError(f"Camadas ou texturas divergentes no passo {i}.")
        if i in (3, 5, 7, 9) and Path(r["projeto"]) != saved:
            raise RuntimeError("O caminho do projeto salvo mudou.")
        if i in (1, 11) and r["projeto"]:
            raise RuntimeError("A importação manteve o caminho do projeto anterior.")

    if not all(r["ok"] for r in rows[12:]):
        raise RuntimeError("Falha ao registrar o modelo importado.")
    baseline, second = root/"Base.inx", root/"Reaberto.inx"
    if sha256(original.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError("O editor modificou o PSD original.")
    if rows[4]["dialogos"] or not any("Opções de máscara" in msg for msg in rows[8]["dialogos"]):
        raise RuntimeError("Cancelamento ou máscara incompatível seguiram o caminho errado.")
    # The two independent imports generate different node UUIDs. Compare each
    # texture in slot order, then use the stable UUIDs for the INX round trip.
    control = texture_contents(saved)[1]
    direct = texture_contents(baseline)[1]
    if len(control) != 12 or None in control or control != direct:
        raise RuntimeError("Texturas diferentes entre importação direta e cópia de referência.")
    log["mascaras"] = dict(source_sha256=source_hash, unchanged=True, matching_slots=len(control))
    print(json.dumps(log["mascaras"]))
    digest = sha256(baseline.read_bytes()).hexdigest()
    reopen = [dict(acao="abrir", arquivo=str(baseline)), state, *capture("after.rgba"),
              dict(acao="salvar_como", arquivo=str(second))]
    run = run_script(root/"app", exe, root/"reopen", reopen, 180, False)
    log["reabertura"] = run
    print(json.dumps(run, ensure_ascii=False))
    if (not run["concluido"] or run["timeout"] or run["exit_code"] != 0 or run["crashdumps"]
            or len(run["passos"]) != len(reopen) or not all(r["ok"] for r in run["passos"])):
        raise RuntimeError("Falha na segunda sessão do editor.")
    status = run["passos"][1]
    if (Path(status["projeto"]) != baseline or status["nos"] != 13 or status["texturas"] != 12
            or sha256(baseline.read_bytes()).hexdigest() != digest):
        raise RuntimeError("Modelo ou arquivo original alterado na reabertura.")
    first, last = rows[13], run["passos"][3]
    if any(first[k] != last[k] for k in ("largura", "altura")):
        raise RuntimeError("Tamanho da captura mudou.")
    # Validate the real camera after its animated transition, not just the requested zoom.
    if first["limites"] != last["limites"] or first["camera"][3:] != last["camera"][3:]:
        raise RuntimeError("Limites ou destino da câmera divergentes.")
    for shot in (first, last):
        x, y, zoom, goal, tx, ty = shot["camera"]
        if not all(math.isfinite(n) for n in shot["camera"]) or max(
                abs(x-tx), abs(y-ty), abs(zoom-goal)*max(shot["largura"], shot["altura"])) > 0.01:
            raise RuntimeError("A câmera ainda está em movimento.")
    a, b = (root/"before.rgba").read_bytes(), (root/"after.rgba").read_bytes()
    checks = dict(textures=texture_check(baseline, second),
                  viewport=compare_rgba(a, b, first["largura"], first["altura"]),
                  identical=a == b, sha256_before=sha256(a).hexdigest(), sha256_after=sha256(b).hexdigest())
    log["comparacao"] = checks
    print(json.dumps(checks))
    (root/"report.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    if (not checks["textures"]["aprovado"] or checks["textures"]["nos_com_textura"] != 12
            or not checks["viewport"]["aprovado"]):
        raise RuntimeError("Divergência nas texturas ou na imagem após reabrir o INX.")


if __name__ == "__main__":
    main()
