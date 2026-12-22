"""Windows editor integration test with synthetic PSDs and a disposable project."""
import json
import math
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from a06_roundtrip import run_script, opener, texture_contents, texture_check, compare_rgba, SETTLE_FRAMES


def raw_pair(root):
    """Shift a 4x4 mask left and down. Outside it the coverage is zero."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/p17"))
    from test_preflight import make_layer, make_psd, pack, section
    record, data = make_layer("RawMask", width=4, height=4, mask=True)
    rect = section(pack("4iBBH", 0, 0, 4, 4, 0, 0, 0))
    shifted = section(pack("4iBBH", 1, -1, 5, 3, 0, 0, 0))
    if record.count(rect) != 1:
        raise RuntimeError("Retângulo de teste ambíguo.")
    values = bytes([0, 127, 128, 255] * 4)
    data = data[:-34] + bytes([128] * 16) + bytes(2) + values
    source = make_psd([(record.replace(rect, shifted), data)])
    plain, pixels = make_layer("RawMask", width=4, height=4)
    # Reference calculated independently: floor(128 * coverage / 255).
    alpha = bytes(4) + bytes([63, 64, 128, 0] * 3)
    (root/"raw.psd").write_bytes(source)
    (root/"plain.psd").write_bytes(make_psd([(plain, pixels[:-16] + alpha)]))
    # Same RGB with implicit and explicit opacity. RLE uses the same RGB value.
    for name, options in (("opaque", {}), ("rgb", dict(alpha=False)),
                          ("rgb-rle", dict(alpha=False, compression=1))):
        item = make_layer("Opaque", width=4, height=4, **options)
        (root/(name+".psd")).write_bytes(make_psd([item]))
    masked, rgb = make_layer("RawMask", width=4, height=4, mask=True, alpha=False)
    (root/"rgb-mask.psd").write_bytes(make_psd([(masked.replace(rect, shifted), rgb[:-16] + values)]))
    expected = bytes(4) + bytes([127, 128, 255, 0] * 3)
    (root/"mask-control.psd").write_bytes(make_psd([(plain, pixels[:-16] + expected)]))
    return source


def check_raw(root, exe):
    source = raw_pair(root)
    steps = []
    names = ("plain", "raw", "opaque", "rgb", "rgb-rle", "mask-control", "rgb-mask")
    for name in names:
        steps.extend([dict(acao="importar_psd", arquivo=str(root/(name+".psd")), aceitar=True, pastas=True),
                      dict(acao="salvar_como", arquivo=str(root/(name+".inx")))])
    run = run_script(root/"app", exe, root/"raw-session", steps, 90, False)
    print(json.dumps(run, ensure_ascii=False))
    if (not run["concluido"] or run["exit_code"] != 0 or run["timeout"] or run["crashdumps"]
            or len(run["passos"]) != len(steps) or not all(r["ok"] for r in run["passos"])):
        raise RuntimeError("Falha no controle RAW.")
    control = texture_contents(root/"plain.inx")[1]
    actual = texture_contents(root/"raw.inx")[1]
    if (len(control) != 1 or None in control or control != actual or
            (root/"raw.psd").read_bytes() != source):
        raise RuntimeError("Máscara RAW deslocada não corresponde à referência.")
    opaque = texture_contents(root/"opaque.inx")[1]
    masked = texture_contents(root/"mask-control.inx")[1]
    if (len(opaque) != 1 or None in opaque or len(masked) != 1 or None in masked
            or opaque == masked or masked == control):
        raise RuntimeError("Referências de opacidade inválidas.")
    for name, expected in (("rgb", opaque), ("rgb-rle", opaque), ("rgb-mask", masked)):
        if texture_contents(root/(name+".inx"))[1] != expected:
            raise RuntimeError(f"Alfa implícito incorreto em {name}.")
    return dict(shifted_raw_exact=True, texture_sha256=actual[0], implicit_alpha_cases=3)


def zip_cases(root):
    """Build independent 8-bit planes, including a stream crossing the input buffer."""
    import random
    import zlib
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/p17"))
    from test_preflight import make_layer, make_psd, pack

    w, h = 149, 127
    rng = random.Random(17)
    planes = [rng.randbytes(w*h) for _ in range(5)]
    record, _ = make_layer("ZIP", width=w, height=h, mask=True)

    def encode(code, fault=None):
        header = bytearray(record)
        channels = []
        for i, plane in enumerate(planes):
            mode = code if code != -1 else (0, 3, 2, 0, 3)[i]
            if mode == 3:
                plane = bytes((v - plane[j-1]) % 256 if j % w else v for j, v in enumerate(plane))
            payload = zlib.compress(plane) if mode else plane
            if i == 4 and fault:
                payload = fault(plane, payload)
            channel = pack("H", mode) + payload
            header[20+6*i:24+6*i] = pack("I", len(channel))
            channels.append(channel)
        return make_psd([(bytes(header), b"".join(channels))], width=w, height=h)

    valid = {"control": encode(0), "zip": encode(2), "prediction": encode(3), "mixed": encode(-1)}
    invalid = {
        "truncated": encode(2, lambda p, c: c[:-1]),
        "extra": encode(2, lambda p, c: c + b"x"),
        "small": encode(2, lambda p, c: zlib.compress(p[:-1])),
        "large": encode(3, lambda p, c: zlib.compress(p + b"x")),
        "checksum": encode(3, lambda p, c: c[:-1] + bytes([c[-1] ^ 1])),
    }
    for name, data in {**valid, **invalid}.items():
        (root/f"case-{name}.psd").write_bytes(data)
    return valid, invalid


def check_zip(root, exe):
    valid, invalid = zip_cases(root)
    steps = []
    for name in [*valid, *invalid]:
        steps.append(dict(acao="importar_psd", arquivo=str(root/f"case-{name}.psd"), aceitar=True, pastas=True))
        if name in valid:
            steps.append(dict(acao="salvar_como", arquivo=str(root/f"case-{name}.inx")))
        else:
            steps.append(dict(acao="estado"))
    log = run_script(root/"app", exe, root/"zip-session", steps, 120, False)
    print(json.dumps(log, ensure_ascii=False), flush=True)
    rows = log["passos"]
    if (not log["concluido"] or log["timeout"] or log["crashdumps"] or log["exit_code"] != 0
            or len(rows) != len(steps) or any("excecao" in r for r in rows)):
        raise RuntimeError("Sessão ZIP incompleta.")
    control = texture_contents(root/"case-control.inx")[1]
    if len(control) != 1 or None in control:
        raise RuntimeError("Referência ZIP sem textura.")
    for i, (name, data) in enumerate({**valid, **invalid}.items()):
        row, after = rows[2*i:2*i+2]
        if (root/f"case-{name}.psd").read_bytes() != data or not after["ok"]:
            raise RuntimeError(f"Arquivo alterado ou etapa incompleta em {name}.")
        if name in valid:
            if not row["ok"] or texture_contents(root/f"case-{name}.inx")[1] != control:
                raise RuntimeError(f"Textura divergente em {name}.")
        elif (row["ok"] or not row["mesmo_projeto"] or not row["mesmo_modelo"]
              or Path(after["projeto"]) != root/"case-mixed.inx"
              or not any("ZIP" in msg for msg in row["dialogos"])):
            raise RuntimeError(f"Falha ao recusar ZIP inválido em {name}.")
    return dict(exact=list(valid)[1:], rejected=list(invalid), texture_sha256=control[0])


def main():
    root = Path("build/native").resolve()
    exe = "inochi-creator-automacao.exe"
    import socket
    print("P17: preparando editor e Mesa (120 s por operação de rede)", flush=True)
    previous_timeout = socket.getdefaulttimeout()
    try:
        socket.setdefaulttimeout(120)
        info = opener.prepare_app(Path("out"), root, True, exe)
    finally:
        socket.setdefaulttimeout(previous_timeout)
    print("P17: Mesa verificado, iniciando importação", flush=True)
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
    reference = run_script(root/"app", exe, root/"reference", [
        dict(acao="abrir", arquivo=str(saved)), *capture("reference.rgba")], 180, False)
    if (not reference["concluido"] or reference["exit_code"] != 0 or reference["timeout"]
            or reference["crashdumps"] or len(reference["passos"]) != 3
            or not all(r["ok"] for r in reference["passos"])):
        raise RuntimeError("Falha ao abrir a referência.")
    shot = reference["passos"][-1]
    if (any(shot[k] != first[k] for k in ("largura", "altura", "limites"))
            or (root/"reference.rgba").read_bytes() != a):
        raise RuntimeError("A cena direta divergiu da cópia de referência.")
    checks["reference_exact"] = True
    checks["raw"] = check_raw(root, exe)
    checks["zip"] = check_zip(root, exe)
    from groups import check_groups
    checks["groups"] = check_groups(root, exe)
    log["comparacao"] = checks
    print(json.dumps(checks))
    (root/"report.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    if (not checks["textures"]["aprovado"] or checks["textures"]["nos_com_textura"] != 12
            or not checks["viewport"]["aprovado"]):
        raise RuntimeError("Divergência nas texturas ou na imagem após reabrir o INX.")


if __name__ == "__main__":
    main()
