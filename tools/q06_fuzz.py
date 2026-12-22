#!/usr/bin/env python3
"""Q06 (rascunho): fuzz de arquivos — entradas truncadas, corrompidas e grandes, com limites.

Critério da etapa: "Entradas truncadas, corrompidas e grandes com limites".

A A06 (QC09) já abre no editor 10 mutantes da ESTRUTURA do .inx (tools/inx_mutants.py: mágico,
tamanhos, seções). A Q06 vai além, com um corpus determinístico (semente fixa) a partir de um
modelo real:
- conteúdo: o JSON do puppet com tipos errados, índices fora da malha, NaN/infinito, nós repetidos,
  aninhamento muito fundo, parâmetro sem eixo, ligação para nó que não existe, textura que não existe;
- grande: 200 mil nós, textura TGA declarando 65535×65535 com os dados de 1548×1029;
- bytes: trocas aleatórias de byte no JSON e nas texturas e cortes em vários pontos.

Cada caso abre no editor de automação da A06 (um processo por caso, OpenGL por software) e é
classificado: recusou (o editor diz que não abre e continua), abriu (e desenhou 30 quadros), caiu
(código de saída ≠ 0 ou relatório incompleto), travou (passou do limite de tempo) ou memória
(pico acima de 4 GiB). Reprova: caiu, travou ou memória.

Subcomandos:
  gerar  --modelo Aka.inx --saida D       escreve o corpus e D/corpus.json (SHA-256 de cada caso)
  testar --out-dir OUT --corpus D --output r.json   (Windows) abre cada caso no editor
  (sem subcomando) regras: o corpus de um modelo sintético é determinístico e cada caso é o que diz
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import inx_inspect  # noqa: E402

CONHECIDOS = ROOT / "docs/q06/conhecidos.json"
SEMENTE = 20261221
EXE = "inochi-creator-automacao.exe"
LIMITE_S = 90.0
LIMITE_MEMORIA_MIB = 4096


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ contêiner

def partes(data: bytes) -> tuple[dict, list[tuple[int, bytes]], bytes]:
    """(puppet, [(codificação, dados)], resto depois das texturas)."""
    n = struct.unpack(">I", data[8:12])[0]
    puppet = json.loads(data[12:12 + n])
    pos = 12 + n + 8
    k = struct.unpack(">I", data[pos:pos + 4])[0]
    pos += 4
    tex = []
    for _ in range(k):
        t = struct.unpack(">I", data[pos:pos + 4])[0]
        enc = data[pos + 4]
        tex.append((enc, data[pos + 5:pos + 5 + t]))
        pos += 5 + t
    return puppet, tex, data[pos:]


def montar(puppet, tex: list[tuple[int, bytes]], resto: bytes = b"", bruto: bytes | None = None) -> bytes:
    j = bruto if bruto is not None else json.dumps(puppet, separators=(",", ":"), allow_nan=True).encode()
    out = [inx_inspect.MAGIC, struct.pack(">I", len(j)), j, inx_inspect.TEX_SECTION, struct.pack(">I", len(tex))]
    for enc, b in tex:
        out += [struct.pack(">I", len(b)), bytes([enc]), b]
    return b"".join(out) + resto


def _no(puppet: dict, tipo: str) -> dict:
    """primeiro nó do tipo, em profundidade (determinístico)."""
    pilha = [puppet["nodes"]]
    while pilha:
        n = pilha.pop(0)
        if n.get("type") == tipo:
            return n
        pilha = list(n.get("children") or []) + pilha
    raise ValueError(f"modelo sem nó {tipo}")


def _uuids(puppet: dict) -> list[int]:
    out, pilha = [], [puppet["nodes"]]
    while pilha:
        n = pilha.pop()
        out.append(n.get("uuid"))
        pilha += list(n.get("children") or [])
    return out


# ------------------------------------------------------------------ corpus

def casos(data: bytes) -> list[tuple[str, str, str, bytes]]:
    """(id, grupo, descrição, bytes). Mesma entrada, mesmo corpus."""
    inx_inspect.inspect(data)
    pup, tex, resto = partes(data)
    rnd = random.Random(SEMENTE)
    out: list[tuple[str, str, str, bytes]] = []

    def json_caso(cid: str, desc: str, mexer) -> None:
        p = copy.deepcopy(pup)
        mexer(p)
        out.append((cid, "conteudo", desc, montar(p, tex, resto)))

    def malha(p):
        return _no(p, "Part")["mesh"]

    json_caso("verts-texto", "vértices de uma malha viram texto",
              lambda p: malha(p).__setitem__("verts", "abc"))
    json_caso("indices-fora", "um índice de triângulo aponta para um vértice que não existe",
              lambda p: malha(p)["indices"].__setitem__(0, 999999))
    json_caso("indices-incompletos", "índices não fecham triângulo (sobra 1)",
              lambda p: malha(p)["indices"].pop())
    json_caso("uvs-curtas", "menos coordenadas de textura que vértices",
              lambda p: malha(p).__setitem__("uvs", malha(p)["uvs"][:2]))
    json_caso("malha-vazia", "malha sem vértices nem índices",
              lambda p: malha(p).update(verts=[], uvs=[], indices=[]))
    json_caso("nan", "posição de um nó NaN",
              lambda p: _no(p, "Part")["transform"].__setitem__("trans", [float("nan"), 0.0, 0.0]))
    json_caso("infinito", "opacidade infinita e escala infinita",
              lambda p: (_no(p, "Part").__setitem__("opacity", float("inf")),
                         _no(p, "Part")["transform"].__setitem__("scale", [float("inf"), float("-inf")])))
    json_caso("textura-inexistente", "parte aponta para a textura 99999",
              lambda p: _no(p, "Part").__setitem__("textures", [99999]))
    json_caso("uuid-repetido", "dois nós com o mesmo uuid",
              lambda p: _no(p, "Part").__setitem__("uuid", _uuids(p)[0]))
    json_caso("tipo-desconhecido", "nó de tipo que não existe",
              lambda p: _no(p, "Part").__setitem__("type", "TipoQueNaoExiste"))
    json_caso("parametro-sem-eixo", "parâmetro sem pontos de eixo",
              lambda p: p["param"][0].__setitem__("axis_points", [[], []]))
    json_caso("ligacao-no-inexistente", "ligação de parâmetro para um nó que não existe",
              lambda p: p["param"][0]["bindings"][0].__setitem__("node", 1))
    json_caso("ligacao-valores-vazios", "ligação de parâmetro sem valores",
              lambda p: p["param"][0]["bindings"][0].__setitem__("values", []))
    json_caso("parametro-min-maior", "mínimo do parâmetro maior que o máximo",
              lambda p: p["param"][0].update(min=[1.0, 1.0], max=[-1.0, -1.0]))
    json_caso("sem-nodes", "puppet sem a árvore de nós", lambda p: p.pop("nodes"))

    # JSON bruto que não é objeto
    out.append(("json-lista", "conteudo", "o JSON é uma lista, não um objeto", montar(None, tex, resto, b"[]")))

    # aninhamento fundo e muitos nós
    # montado como texto: o json do Python não serializa 20 mil níveis (recursão)
    p = copy.deepcopy(pup)
    p["nodes"]["children"].append("__FUNDO__")
    abre = "".join('{"type":"Node","name":"n%d","uuid":%d,"children":[' % (i, 4000000000 + i) for i in range(20000))
    fecha = "]}" * 20000
    bruto = json.dumps(p, separators=(",", ":")).replace('"__FUNDO__"', abre + fecha).encode()
    out.append(("aninhamento-20000", "grande", "20 mil nós um dentro do outro", montar(None, tex, resto, bruto)))
    p = copy.deepcopy(pup)
    p["nodes"]["children"] += [{"type": "Node", "name": f"m{i}", "uuid": 3000000000 + i, "children": []}
                               for i in range(200000)]
    out.append(("nos-200000", "grande", "200 mil nós na raiz", montar(p, tex, resto)))

    # textura TGA que declara um tamanho enorme com os dados pequenos
    enc, b = tex[0]
    if enc == 1 and len(b) >= 18:
        grande = b[:12] + struct.pack("<HH", 65535, 65535) + b[16:]
        zero = b[:12] + struct.pack("<HH", 0, 0) + b[16:]
        out.append(("tga-65535", "grande", "1ª textura TGA declara 65535×65535 (dados de verdade bem menores)",
                    montar(pup, [(enc, grande)] + tex[1:], resto)))
        out.append(("tga-zero", "conteudo", "1ª textura TGA com largura e altura zero",
                    montar(pup, [(enc, zero)] + tex[1:], resto)))
    out.append(("textura-codificacao-desconhecida", "conteudo", "1ª textura com codificação 7 (não existe)",
                montar(pup, [(7, tex[0][1])] + tex[1:], resto)))
    out.append(("textura-lixo", "conteudo", "1ª textura com 4 KiB de lixo",
                montar(pup, [(tex[0][0], bytes(rnd.randrange(256) for _ in range(4096)))] + tex[1:], resto)))

    # bytes: trocas no JSON e nas texturas, cortes
    n = struct.unpack(">I", data[8:12])[0]
    for i in range(8):
        pos = rnd.randrange(12, 12 + n)
        b2 = bytearray(data)
        b2[pos] = rnd.randrange(256)
        out.append((f"byte-json-{i + 1}", "bytes", f"byte {pos} do JSON trocado", bytes(b2)))
    for i in range(6):
        pos = rnd.randrange(12 + n + 12, len(data))
        b2 = bytearray(data)
        for k in range(16):
            if pos + k < len(b2):
                b2[pos + k] = rnd.randrange(256)
        out.append((f"bytes-textura-{i + 1}", "bytes", f"16 bytes trocados a partir de {pos} (texturas)", bytes(b2)))
    for frac in (0.01, 0.1, 0.33, 0.5, 0.9, 0.999):
        corte = max(12, int(len(data) * frac))
        out.append((f"corte-{int(frac * 1000):03d}", "bytes", f"arquivo cortado em {frac:.1%}", data[:corte]))
    return out


def gerar(modelo: Path, saida: Path) -> dict:
    saida.mkdir(parents=True, exist_ok=True)
    data = modelo.read_bytes()
    lista = []
    for cid, grupo, desc, b in casos(data):
        (saida / f"{cid}.inx").write_bytes(b)
        lista.append({"id": cid, "grupo": grupo, "descricao": desc, "bytes": len(b), "sha256": sha256(b)})
    corpus = {"modelo": modelo.name, "modelo_sha256": sha256(data), "semente": SEMENTE, "casos": lista}
    (saida / "corpus.json").write_text(json.dumps(corpus, ensure_ascii=False, indent=1), encoding="utf-8")
    return corpus


# ------------------------------------------------------------------ editor (Windows)

def _pico_mib(pid_handle_proc: subprocess.Popen) -> float | None:
    import ctypes
    from ctypes import wintypes

    class C(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    k = ctypes.WinDLL("kernel32")
    c = C()
    c.cb = ctypes.sizeof(C)
    h = int(pid_handle_proc._handle)  # noqa: SLF001 - o handle do Popen ainda vale depois de sair
    if not k.K32GetProcessMemoryInfo(wintypes.HANDLE(h), ctypes.byref(c), c.cb):
        return None
    return round(max(c.PeakPagefileUsage, c.PeakWorkingSetSize) / 2 ** 20, 1)


def abrir(app: Path, cfg: Path, arquivo: Path, work: Path) -> dict:
    rel, rot = work / "automacao.json", work / "roteiro.json"
    rel.unlink(missing_ok=True)
    rot.write_text(json.dumps({"saida": str(rel), "passos": [
        {"acao": "abrir", "arquivo": str(arquivo)}, {"acao": "esperar", "quadros": 30}, {"acao": "estado"}]}),
        encoding="utf-8")
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(cfg), IVT_AUTOMACAO=str(rot), GALLIUM_DRIVER="llvmpipe")
    t = time.monotonic()
    p = subprocess.Popen([str(app / EXE)], cwd=app, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        p.wait(timeout=LIMITE_S)
        travou = False
    except subprocess.TimeoutExpired:
        travou = True
    pico = _pico_mib(p) if os.name == "nt" else None
    if travou:
        p.kill()
        p.wait()
    s = round(time.monotonic() - t, 2)
    try:
        doc = json.loads(rel.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    passos = doc.get("passos") or []
    ab = next((x for x in passos if x.get("acao") == "abrir"), {})
    if travou:
        r = "travou"
    elif p.returncode != 0 or not doc.get("concluido"):
        r = "caiu"
    elif pico is not None and pico > LIMITE_MEMORIA_MIB:
        r = "memoria"
    else:
        r = "abriu" if ab.get("ok") else "recusou"
    return {"resultado": r, "s": s, "rc": p.returncode, "pico_mib": pico, "passos_gravados": len(passos),
            "erro": str(ab.get("erro", ""))[:200] or None}


def testar(out_dir: Path, corpus: Path) -> dict:
    import a06_open_models as opener
    doc = json.loads((corpus / "corpus.json").read_text(encoding="utf-8"))
    rel: dict = {"modelo": doc["modelo"], "semente": doc["semente"], "casos": []}
    with tempfile.TemporaryDirectory(prefix="ivt-q06-") as td:
        work = Path(td)
        opener.prepare_app(out_dir, work, True, EXE)
        app = work / "app"
        cfg = work / "config"
        cfg.mkdir()
        (cfg / "settings.json").write_text(json.dumps({**opener.SETTINGS, "AutosaveEnabled": False}), encoding="utf-8")
        for c in doc["casos"]:
            w = work / "casos" / c["id"]
            w.mkdir(parents=True)
            r = abrir(app, cfg, corpus / f"{c['id']}.inx", w)
            rel["casos"].append({"id": c["id"], "grupo": c["grupo"], **r})
            print(f"[q06] {c['id']}: {r['resultado']} ({r['s']} s, pico {r['pico_mib']} MiB)", file=sys.stderr, flush=True)
    # achado já registrado (com a proposta de correção) não derruba o CI; achado novo, sim
    doc_conhecidos = json.loads(CONHECIDOS.read_text(encoding="utf-8"))
    conhecidos = doc_conhecidos.get("casos", {})
    ruins = [c for c in rel["casos"] if c["resultado"] in ("caiu", "travou", "memoria")
             and (conhecidos.get(c["id"]) or {}).get("resultado") != c["resultado"]]
    rel["achados_conhecidos"] = sorted(c["id"] for c in rel["casos"] if c["resultado"] in ("caiu", "travou", "memoria")
                                       and c not in ruins)
    rel["contagem"] = {k: sum(c["resultado"] == k for c in rel["casos"])
                       for k in ("recusou", "abriu", "caiu", "travou", "memoria")}
    rel["erros"] = [f"{c['id']}: {c['resultado']} (rc {c['rc']})" for c in ruins]
    # caso já corrigido tem de continuar com o resultado combinado (recusar ou abrir)
    for cid, v in doc_conhecidos.get("corrigidos", {}).items():
        visto = next((c["resultado"] for c in rel["casos"] if c["id"] == cid), "não rodou")
        if visto != v["resultado"] and visto not in ("caiu", "travou", "memoria"):
            rel["erros"].append(f"{cid}: {visto}, devia ser {v['resultado']}")
    rel["resultado"] = "aprovado" if not rel["erros"] else "reprovado"
    return rel


# ------------------------------------------------------------------ regras (todo CI)

def _sintetico() -> bytes:
    tga = bytes([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0]) + struct.pack("<HH", 2, 2) + bytes([32, 8]) + b"\xff" * 16
    pup = {"meta": {"name": "q06"}, "physics": {}, "automation": [],
           "nodes": {"type": "Node", "name": "raiz", "uuid": 1, "children": [
               {"type": "Part", "name": "p", "uuid": 2, "children": [], "textures": [0], "opacity": 1.0,
                "transform": {"trans": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0], "scale": [1.0, 1.0]},
                "mesh": {"verts": [0, 0, 1, 0, 0, 1], "uvs": [0, 0, 1, 0, 0, 1], "indices": [0, 1, 2], "origin": [0, 0]}}]},
           "param": [{"uuid": 9, "name": "x", "is_vec2": False, "min": [0, 0], "max": [1, 1], "defaults": [0, 0],
                      "axis_points": [[0, 1], [0]], "bindings": [{"node": 2, "param_name": "opacity",
                                                                  "values": [[1.0], [0.5]]}]}]}
    return montar(pup, [(1, tga)])


def conferir() -> list[str]:
    erros = []
    base = _sintetico()
    a, b = casos(base), casos(base)
    if [(x[0], sha256(x[3])) for x in a] != [(x[0], sha256(x[3])) for x in b]:
        erros.append("o corpus não é determinístico")
    ids = [x[0] for x in a]
    if len(ids) != len(set(ids)):
        erros.append("id repetido no corpus")
    por = {x[0]: x[3] for x in a}
    pup, tex, _ = partes(por["indices-fora"])
    if 999999 not in _no(pup, "Part")["mesh"]["indices"]:
        erros.append("indices-fora não mexeu nos índices")
    if b"NaN" not in por["nan"] or b"Infinity" not in por["infinito"]:
        erros.append("nan/infinito não chegaram ao JSON")
    _, tex, _ = partes(por["tga-65535"])
    if inx_inspect.image_size(tex[0][1], 1) != (65535, 65535):
        erros.append("tga-65535 não declara 65535x65535")
    for cid in [x for x in ids if x.startswith(("corte-", "byte-json-"))]:
        if por[cid] == base:
            erros.append(f"{cid} igual ao original")
    if len(a) < 35:
        erros.append(f"corpus pequeno demais ({len(a)})")
    return erros


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    g = sub.add_parser("gerar")
    g.add_argument("--modelo", type=Path, required=True)
    g.add_argument("--saida", type=Path, required=True)
    t = sub.add_parser("testar")
    t.add_argument("--out-dir", type=Path, required=True)
    t.add_argument("--corpus", type=Path, required=True)
    t.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "gerar":
        c = gerar(a.modelo, a.saida)
        print(json.dumps({"casos": len(c["casos"])}, ensure_ascii=True))
        return 0
    if a.cmd == "testar":
        rel = testar(a.out_dir.resolve(), a.corpus.resolve())
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rel, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"contagem": rel["contagem"], "erros": rel["erros"]}, ensure_ascii=True, indent=1))
        return 1 if rel["erros"] else 0
    erros = conferir()
    print(json.dumps({"q06": "ok" if not erros else "falhou", "casos": len(casos(_sintetico())), "erros": erros},
                     ensure_ascii=True, indent=1))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
