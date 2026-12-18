"""Exercise nested folder masks through the Windows editor and a fresh INX session."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/p17"))
from test_preflight import make_layer, make_psd


def fixture(reference=False, overlap=False, hidden=False):
    # File order is bottom to top. Folder markers have no raster of their own.
    def end():
        return make_layer("Divider", kind=3, width=0, height=0)

    def group(name, width, kind, row, hidden=False):
        record, data = make_layer(name, kind=kind, width=width, height=64, mask=not reference,
                                  blend=b"pass", hidden=hidden)
        if reference:
            return record, data
        return record, data[:2] + row * 64

    def part(name, left, row, local=False):
        record, data = make_layer(name, left=left, width=64, height=64, mask=local and not reference)
        if reference:
            data = data[:-4096] + row * 64
        elif local:
            data = data[:-4096] + bytes([192]) * 4096
        return record, data

    solid = bytes([255]) * 64
    inner = bytes([255, 128, 0, 255]) * 16
    outer = bytes([128, 255, 255, 0]) * 32
    # 192 × 128 // 255 = 96. Inner and outer masks cover different columns.
    first = bytes([96, 96, 0, 0]) * 16
    return make_psd([
        end(), end(), part("Iris", 0, first, local=True),
        group("Olhos", 64, 2, inner, hidden),
        part("Cabelo", 0 if overlap else 64, outer[64:]),
        group("Rosto", 128, 1, outer),
        part("Fora", 128, solid),
    ], width=192, height=64)


def check_groups(root, exe):
    from a06_roundtrip import run_script, puppet_json, texture_contents, SETTLE_FRAMES

    def execute(label, steps):
        log = run_script(root/"app", exe, root/label, steps, 180, False)
        print(label, log, flush=True)
        if (not log["concluido"] or log["exit_code"] != 0 or log["timeout"] or log["crashdumps"]
                or len(log["passos"]) != len(steps) or any("excecao" in r for r in log["passos"])):
            raise RuntimeError(f"Sessão de grupos incompleta: {label}")
        return log["passos"]

    def capture(name):
        return [dict(acao="esperar", quadros=5*SETTLE_FRAMES),
                dict(acao="capturar", arquivo=str(root/(name+".rgba")))]

    def load(name, keep=True):
        return dict(acao="importar_psd", arquivo=str(root/(name+".psd")), aceitar=True, pastas=keep)

    def save(name):
        return dict(acao="salvar_como", arquivo=str(root/(name+".inx")))

    for name, data in [("nested", fixture()), ("expected", fixture(reference=True)),
                       ("overlap", fixture(overlap=True)), ("hidden", fixture(hidden=True))]:
        (root/(name+".psd")).write_bytes(data)

    rows = execute("groups", [load("expected"), save("expected"), *capture("expected"),
                              load("nested"), save("nested"), *capture("nested"),
                              load("overlap"), dict(acao="estado")])
    if not all(row["ok"] for row in rows[:8]):
        raise RuntimeError("Falha ao importar grupos.")
    rejected = rows[8]
    if (rejected["ok"] or not rejected["mesmo_projeto"] or not rejected["mesmo_modelo"]
            or not any("sobrepostas" in s for s in rejected["dialogos"])
            or Path(rows[9]["projeto"]) != root/"nested.inx"):
        raise RuntimeError("Sobreposição parcial não foi protegida.")
    reopened = execute("groups-reopen", [
        dict(acao="abrir", arquivo=str(root/"nested.inx")), save("again"), *capture("again"),
        load("hidden"), save("hidden"), load("hidden", False), save("flat")])
    if not all(row["ok"] for row in reopened):
        raise RuntimeError("Falha ao reabrir ou achatar grupos.")

    def read(name):
        path = root/(name+".inx")
        refs, hashes = texture_contents(path)
        nodes = {}
        def visit(node, parent):
            key = parent + "/" + node["name"]
            ids = refs.get(node["uuid"], [])
            nodes[key] = (node.get("enabled", True), hashes[ids[0]] if ids else None)
            for child in node.get("children") or []:
                visit(child, key)
        for child in puppet_json(path)["nodes"]["children"]:
            visit(child, "")
        return nodes

    expected = read("expected")
    if (set(expected) != {"/Rosto", "/Rosto/Olhos", "/Rosto/Olhos/Iris", "/Rosto/Cabelo", "/Fora"}
            or sum(v[1] is not None for v in expected.values()) != 3
            or read("nested") != expected or read("again") != expected):
        raise RuntimeError("Hierarquia ou textura divergente.")
    hidden, flat = read("hidden"), read("flat")
    if (hidden["/Rosto/Olhos"][0] or not hidden["/Rosto/Olhos/Iris"][0]
            or set(flat) != {"/Iris", "/Cabelo", "/Fora"} or flat["/Iris"][0]
            or not flat["/Cabelo"][0] or not flat["/Fora"][0]):
        raise RuntimeError("Visibilidade herdada incorreta.")
    image = (root/"expected.rgba").read_bytes()
    if (not any(image[3::4]) or image != (root/"nested.rgba").read_bytes()
            or image != (root/"again.rgba").read_bytes()):
        raise RuntimeError("Aparência dos grupos divergente.")
    return dict(paths=sorted(expected), textures=3, inherited_visibility=True,
                partial_overlap_rejected=True, reference_exact=True, reopen_exact=True)
