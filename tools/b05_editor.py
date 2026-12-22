#!/usr/bin/env python3
"""B05: desfazer e refazer no editor de verdade, ação por ação.

Faz cada edição pelas mesmas funções que os painéis chamam (ação "editar" da automação) e salva depois
de cada uma; desfaz uma por uma e refaz uma por uma, salvando sempre. Cada arquivo tem de ser igual ao
do mesmo ponto na ida: JSON do boneco e bytes de cada textura. Em todos, cada máscara tem de apontar para
um nó que existe; depois de trocar os IDs, o projeto é reaberto e as máscaras têm de ser as mesmas.

Subcomandos:
  gerar  --saida PASTA                       modelo.inx, camadas.psd e camadas.kra (determinísticos)
  testar --out-dir OUT --output r.json       todos os casos em sequência no editor de automação da A06
                                             (Windows com o Mesa; Linux dentro de dbus-run-session e xvfb-run)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import q01_fixtures as q01  # noqa: E402

LADO = 64


# ------------------------------------------------------------------ modelo e camadas de teste

def _cor(i: int, x: int, y: int) -> tuple[int, int, int, int]:
    """Borda transparente, faixa meio transparente (o pré-multiplicar muda) e miolo opaco."""
    d = min(x, y, LADO - 1 - x, LADO - 1 - y)
    a = 0 if d < 6 else 128 if d < 12 else 255
    return (40 + i * 37 % 200, 60 + i * 59 % 180, 200 - i * 23 % 150, a) if a else (0, 0, 0, 0)


def _rgba(i: int) -> bytes:
    return b"".join(bytes(_cor(i, x, y)) for y in range(LADO) for x in range(LADO))


def _tga(i: int) -> bytes:
    r = _rgba(i)
    bgra = b"".join(bytes((r[p + 2], r[p + 1], r[p], r[p + 3])) for p in range(0, len(r), 4))
    return struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, LADO, LADO, 32, 0x28) + bgra


def modelo() -> bytes:
    m, _ = q01.make_model("chibi-30", 3, 0.44)
    texturas: list[bytes] = []

    def malha(r: float) -> dict:
        return {"verts": [-r, -r, r, -r, r, r, -r, r], "uvs": [0, 0, 1, 0, 1, 1, 0, 1],
                "indices": [0, 1, 2, 0, 2, 3], "origin": [0, 0]}

    def parte(uuid: int, nome: str, x: float, y: float, filhos=(), emissiva=False, **mais) -> dict:
        n = q01.node(uuid, nome, x, y)
        texturas.append(_tga(len(texturas) + 1))
        slots = [len(texturas) - 1, q01.NO_TEXTURE, q01.NO_TEXTURE]
        if emissiva:
            texturas.append(_tga(len(texturas) + 1))
            slots[1] = len(texturas) - 1
        n.update(type="Part", mesh=malha(32), textures=slots, blend_mode="Normal", tint=[1, 1, 1],
                 screenTint=[0, 0, 0], emissionStrength=1, mask_threshold=0.5, opacity=1,
                 psdLayerPath="/" + nome, children=list(filhos))
        n.update(mais)
        return n

    def grupo(uuid: int, nome: str, x: float, y: float, filhos, **mais) -> dict:
        n = q01.node(uuid, nome, x, y)
        n.update(children=list(filhos), **mais)
        return n

    composto = grupo(40, "Composto", 10, -20, [parte(41, "Brilho", 5, 5)], type="Composite", blend_mode="Normal",
                     tint=[1, 1, 1], screenTint=[0, 0, 0], mask_threshold=0.5, opacity=1, propagate_meshgroup=True,
                     masks=[{"source": 31, "mode": "DodgeMask"}])
    m["nodes"]["children"] = [
        grupo(10, "Corpo", 13, 7, [
            parte(11, "Rosto", -60, -80, emissiva=True),
            parte(12, "Olho", -20, -90, masks=[{"source": 11, "mode": "Mask"}]),
            grupo(13, "Mecha", 30, 11, [parte(14, "Fio", 8, 9)])]),
        grupo(30, "Malha", 90, 60, [parte(31, "Cabelo", -15, 12), composto], type="MeshGroup", mesh=malha(120),
              dynamic_deformation=False, translate_children=True),
        parte(50, "Solta", -120, 100, zsort=2.5)]
    m["param"] = [{"uuid": 900, "name": "Girar", "is_vec2": False, "min": [-1, -1], "max": [1, 1], "defaults": [0, 0],
                   "axis_points": [[0, 0.5, 1], [0]], "bindings": [
                       {"node": 11, "param_name": "transform.t.x", "values": [[-9], [0], [9]],
                        "isSet": [[True], [True], [True]], "interpolate_mode": "Linear"}]}]
    return q01.pack_model(m, texturas)


# (nome, esquerda, topo, cor): a primeira troca a textura do Rosto; a segunda não existe no modelo
CAMADAS = (("Rosto", 10, 20, 9), ("Novo", 90, 70, 10))
TELA = 256


def psd() -> bytes:
    registros = pixels = b""
    for nome, x, y, i in CAMADAS:
        r = _rgba(i)
        registros += struct.pack(">iiiiH", y, x, y + LADO, x + LADO, 4)
        registros += b"".join(struct.pack(">hI", c, 2 + LADO * LADO) for c in (-1, 0, 1, 2))
        rot = nome.encode("ascii")
        rot = bytes([len(rot)]) + rot
        rot += b"\0" * (-len(rot) % 4)
        extra = struct.pack(">II", 0, 0) + rot
        registros += b"8BIMnorm" + bytes((255, 0, 0, 0)) + struct.pack(">I", len(extra)) + extra
        pixels += b"".join(b"\0\0" + r[c::4] for c in (3, 0, 1, 2))
    info = struct.pack(">h", len(CAMADAS)) + registros + pixels
    info += b"\0" * (-len(info) % 4)
    secao = struct.pack(">I", len(info)) + info + struct.pack(">I", 0)
    return (b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, TELA, TELA, 8, 3) + struct.pack(">II", 0, 0)
            + struct.pack(">I", len(secao)) + secao + b"\0\0" + bytes(3 * TELA * TELA))


def _lzf(dados: bytes) -> bytes:
    """LZF só com trechos literais: válido, sem comprimir."""
    return b"".join(bytes([len(p) - 1]) + p for p in (dados[i:i + 32] for i in range(0, len(dados), 32)))


def kra() -> bytes:
    arquivos = {"mimetype": b"application/x-krita"}
    xml = ""
    for k, (nome, x, y, i) in enumerate(CAMADAS):
        r = _rgba(i)
        bloco = b"\x01" + _lzf(b"".join(r[c::4] for c in (2, 1, 0, 3)))
        cab = f"VERSION 2\nTILEWIDTH {LADO}\nTILEHEIGHT {LADO}\nPIXELSIZE 4\nDATA 1\n0,0,LZF,{len(bloco)}\n"
        arquivos[f"teste/layers/layer{k}"] = cab.encode("ascii") + bloco + b"\0"
        xml += (f'<layer name="{nome}" nodetype="paintlayer" visible="1" opacity="255" uuid="{k}" x="{x}" y="{y}" '
                f'colorspacename="RGBA" filename="layer{k}" compositeop="normal"/>')
    arquivos["maindoc.xml"] = (f'<DOC><IMAGE width="{TELA}" height="{TELA}" name="teste" colorspacename="RGBA">'
                               f"<layers>{xml}</layers></IMAGE></DOC>").encode("utf-8")
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_STORED) as z:
        for nome, dados in arquivos.items():
            z.writestr(zipfile.ZipInfo(nome, (2026, 1, 1, 0, 0, 0)), dados)
    return saida.getvalue()


def gerar(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "modelo.inx").write_bytes(modelo())
    (pasta / "camadas.psd").write_bytes(psd())
    (pasta / "camadas.kra").write_bytes(kra())
    (pasta / "troca.tga").write_bytes(_tga(11))


# ------------------------------------------------------------------ no editor

def casos(pasta: Path) -> list[dict]:
    """Em sequência no mesmo projeto: desfazer uma ação também não pode atrapalhar as de antes."""
    def e(edicao: str, no: str | None = None, **mais) -> dict:
        return {"acao": "editar", "edicao": edicao, **({"no": no} if no else {}), **mais}
    return [
        e("renomear", "Rosto", valor="Face"), e("renomear", "Face", valor="Cara"),
        e("mistura", "Cara", valor="Multiply"), e("mistura", "Cara", valor="Screen"),
        e("mistura", "Composto", valor="Multiply"),
        e("textura", "Cara", slot="Emissive"), e("textura", "Olho", slot="Albedo", arquivo=str(pasta / "troca.tga")),
        # nós diferentes, e campos com o mesmo nome no mesmo nó, são passos separados
        e("arrastar", "Cara", campo="posicao", valor=6), e("arrastar", "Olho", campo="posicao", valor=-9),
        e("arrastar", "Olho", campo="malha", valor=3),
        e("propagar", "Composto", valor=False),
        e("visivel", "Cara", valor=False), e("visivel", "Malha", valor=False), e("visivel", "Malha", valor=True),
        e("centralizar", "Malha"), e("centralizar", "Corpo"),
        e("duplicar", "Cara"), e("duplicar", "Mecha"),
        e("ids"), e("mesclar_psd", arquivo=str(pasta / "camadas.psd")),
        e("premultiplicar"), e("sangrar"), e("reparo"),
        e("mesclar_kra", arquivo=str(pasta / "camadas.kra")), e("centralizar", "Composto")]


def ler(p: Path) -> tuple[dict, list[str]]:
    """JSON do boneco e SHA-256 de cada textura de um .inx."""
    d = p.read_bytes()
    n = struct.unpack_from(">I", d, 8)[0]
    boneco, pos = json.loads(d[12:12 + n]), 12 + n
    if d[:8] != q01.MAGIC or d[pos:pos + 8] != b"TEX_SECT":
        raise ValueError(f"{p.name}: não é um .inx")
    total, pos, texturas = struct.unpack_from(">I", d, pos + 8)[0], pos + 12, []
    for _ in range(total):
        tam = struct.unpack_from(">I", d, pos)[0]
        texturas.append(hashlib.sha256(d[pos + 5:pos + 5 + tam]).hexdigest())
        pos += 5 + tam
    return boneco, texturas


def diferencas(a, b, onde="") -> list[str]:
    """Caminhos do JSON que mudaram."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(a.keys() | b.keys()) for x in
                (diferencas(a[k], b[k], f"{onde}.{k}") if k in a and k in b else [f"{onde}.{k}"])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in diferencas(u, v, f"{onde}[{i}]")]
    return [] if a == b else [onde]


def comparar(a: Path, b: Path) -> list[str]:
    (ja, ta), (jb, tb) = ler(a), ler(b)
    return diferencas(ja, jb) + (["texturas"] if ta != tb else [])


def mascaras(boneco: dict) -> list[tuple]:
    """(nó, nome do nó que o recorta, modo), na ordem da árvore; None se o nó da máscara não existe."""
    nos: list[dict] = []

    def descer(n: dict) -> None:
        nos.append(n)
        for f in n.get("children", []):
            descer(f)
    descer(boneco["nodes"])
    nomes = {n["uuid"]: n["name"] for n in nos}
    return [(n["name"], nomes.get(m["source"]), m["mode"]) for n in nos for m in n.get("masks", [])]


def testar(out_dir: Path, limite=240.0, mesa=True) -> dict:
    """`mesa` só vale no Windows: sem ele, usa a placa de vídeo do computador."""
    import a06_open_models as opener
    erros: list[str] = []
    rel: dict = {"edicoes": []}
    with tempfile.TemporaryDirectory(prefix="ivt-b05-") as td:
        work = Path(td)
        gerar(work)
        if sys.platform == "win32":
            opener.prepare_app(out_dir, work / "mesa", mesa, "inochi-creator-automacao.exe")
            exe = work / "mesa/app/inochi-creator-automacao.exe"
        else:
            exe = out_dir / "inochi-creator-automacao"
        ed = casos(work)

        def salvar(nome: str) -> dict:
            return {"acao": "salvar_como", "arquivo": str(work / f"{nome}.inx")}
        passos = [{"acao": "abrir", "arquivo": str(work / "modelo.inx")}, salvar("ida-0")]
        for i, x in enumerate(ed, 1):
            passos += [x, {"acao": "esperar", "quadros": 40 if x["edicao"] == "sangrar" else 2}, {"acao": "historico"},
                       salvar(f"ida-{i}")]
        for i in range(len(ed) - 1, -1, -1):
            passos += [{"acao": "desfazer"}, salvar(f"desfeito-{i}")]
        for i in range(1, len(ed) + 1):
            passos += [{"acao": "refazer"}, salvar(f"refeito-{i}")]
        troca_ids = [i for i, x in enumerate(ed, 1) if x["edicao"] in ("ids", "reparo")]
        for i in troca_ids:
            passos += [{"acao": "abrir", "arquivo": str(work / f"ida-{i}.inx")}, salvar(f"reaberto-{i}")]
        cfg = work / "config"
        cfg.mkdir()
        (cfg / "settings.json").write_text(json.dumps({**opener.SETTINGS, "AutosaveEnabled": False}), encoding="utf-8")
        (work / "home/.local/state").mkdir(parents=True)
        saida, roteiro = work / "automacao.json", work / "roteiro.json"
        roteiro.write_text(json.dumps({"saida": str(saida), "passos": passos}), encoding="utf-8")
        env = dict(os.environ, INOCHI_CONFIG_PATH=str(cfg), IVT_AUTOMACAO=str(roteiro), GALLIUM_DRIVER="llvmpipe")
        if sys.platform != "win32":
            env.update(HOME=str(work / "home"), LIBGL_ALWAYS_SOFTWARE="1")
        with open(work / "editor.txt", "wb") as log:
            try:
                rc = subprocess.run([str(exe)], cwd=exe.parent, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=limite).returncode
            except subprocess.TimeoutExpired:
                rc = None
        feitos = json.loads(saida.read_text(encoding="utf-8"))["passos"] if saida.is_file() else []
        for f in feitos:
            if not f.get("ok", True):
                erros.append(f"passo {f['indice']} ({f['acao']}): {f.get('excecao') or f.get('erro') or 'falhou'}")
        if rc != 0 or len(feitos) != len(passos):
            erros.append(f"o editor parou em {len(feitos)} de {len(passos)} passos (rc {rc}): "
                         + (work / "editor.txt").read_text(encoding="utf-8", errors="replace")[-600:])
            return {**rel, "erros": erros, "resultado": "reprovado"}
        posicoes = [f["posicao"] for f in feitos if f["acao"] == "historico"]
        for i, x in enumerate(ed, 1):
            nome = f"{i} {x['edicao']} {x.get('no', '')}".rstrip()
            mudou = comparar(work / f"ida-{i - 1}.inx", work / f"ida-{i}.inx")
            volta = comparar(work / f"ida-{i - 1}.inx", work / f"desfeito-{i - 1}.inx")
            refeito = comparar(work / f"ida-{i}.inx", work / f"refeito-{i}.inx")
            rel["edicoes"].append({"edicao": nome, "mudou": len(mudou), "desfez": not volta, "refez": not refeito})
            if not mudou:
                erros.append(f"{nome}: não mudou nada (o caso não testa)")
            if posicoes[i - 1] != i:
                erros.append(f"{nome}: devia ser a ação {i} do histórico, é a {posicoes[i - 1]}")
            if volta:
                erros.append(f"{nome}: desfazer não voltou {volta[:5]}")
            if refeito:
                erros.append(f"{nome}: refazer não repetiu {refeito[:5]}")
        for p in sorted(work.glob("*-*.inx")):
            soltas = [no for no, fonte, _ in mascaras(ler(p)[0]) if fonte is None]
            if soltas:
                erros.append(f"{p.stem}: máscara aponta para um nó que não existe em {soltas}")
        rel["mascaras"] = []
        for i in troca_ids:
            antes, depois, reaberto = (mascaras(ler(work / f"{n}.inx")[0])
                                       for n in (f"ida-{i - 1}", f"ida-{i}", f"reaberto-{i}"))
            rel["mascaras"].append({"edicao": f"{i} {ed[i - 1]['edicao']}", "antes": len(antes), "reaberto": len(reaberto)})
            if not antes or not antes == depois == reaberto:
                erros.append(f"{i} {ed[i - 1]['edicao']}: máscaras {antes} viraram {depois}; ao reabrir, {reaberto}")
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("gerar")
    s.add_argument("--saida", type=Path, required=True)
    s = sub.add_parser("testar")
    s.add_argument("--out-dir", type=Path, required=True)
    s.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "gerar":
        gerar(a.saida)
        return 0
    rel = testar(a.out_dir.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(rel, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rel, ensure_ascii=True, indent=1))
    return 1 if rel["erros"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
