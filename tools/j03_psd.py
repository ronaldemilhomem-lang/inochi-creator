#!/usr/bin/env python3
"""J03 (rascunho): exportar PSD — a arte do modelo em camadas, sem rig.

Decisões que esta etapa segue:
- **E01 / P17 / P20:** gravar com o **ag-psd** (candidata da P20; o PhotoshopAPI derruba o leitor do
  editor com ZIP e morre ao extrair, P17). Arte RGBA 8 bits; ordem, nomes, posição, opacidade e
  visibilidade. **Não promete rig em PSD.**
- **Volta:** o PSD gravado tem de voltar igual pelo próprio ag-psd e pelo **leitor do editor**
  (psd-d da base, o mesmo da P17), pixel a pixel.

Como cada Part vira camada:
- **Pixels:** a textura de cor da parte, no tamanho original da arte (TGA e PNG; PNG precisa do
  Pillow). Escala e rotação do nó **não** são aplicadas (iam reamostrar a arte): viram aviso.
- **Posição:** a malha diz onde a imagem fica: x = a·u + b por mínimos quadrados entre vértices e UVs
  (o mesmo para y). O centro da imagem é o centro desse retângulo, mais a soma das translações dos nós
  acima. O documento é a caixa de todas as camadas.
- **Ordem:** a do desenho do Inochi2D: zSort somado com o dos pais; maior zSort fica atrás (embaixo).
- **Nome** (Unicode), **opacidade** e **visibilidade** (`enabled` da parte e de todos os pais).
- Fica de fora, com aviso: MeshGroup, máscaras, modos de mistura além do Normal, deformações.
- **Limites:** o PSD aceita até 30.000 px por lado; acima disso, recusa com o motivo (o PSB fica para
  depois).

Uso:
  python tools/j03_psd.py                                   regras (sem Node)
  python tools/j03_psd.py --node-modules M --work D [--psd-d P] [--modelo X.inx ...] --output R
      grava com o ag-psd, relê com o ag-psd e (com --psd-d e ldc2) com o leitor do editor
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import h03_estrutura as h3  # noqa: E402
import q01_fixtures as q1  # noqa: E402

LACUNAS = ROOT / "docs/j03/lacunas.json"
NODE = ROOT / "tools/j03/psd.cjs"
PSD_MAX = 30000
NO_TEXTURE = h3.NO_TEXTURE


class Recusado(ValueError):
    pass


# ------------------------------------------------------------------ texturas

try:
    import numpy as np   # só acelera (modelos reais com atlas de 4096 px); as regras rodam sem ele
except ImportError:      # pragma: no cover - a fundação roda sem numpy
    np = None


def decodificar(blob: bytes) -> tuple[int, int, bytes]:
    """-> (largura, altura, RGBA). TGA sem compressão (o que o editor grava); PNG e TGA com RLE pelo Pillow."""
    if blob[:8] == b"\x89PNG\r\n\x1a\n" or blob[2] != 2:
        from PIL import Image  # PNG e TGA com RLE (tipo 10, a Aka) só nos modelos reais
        im = Image.open(io.BytesIO(blob)).convert("RGBA")
        return im.width, im.height, im.tobytes()
    idlen, cmap, tipo = blob[0], blob[1], blob[2]
    w, h, bpp, desc = struct.unpack_from("<HHBB", blob, 12)
    if cmap or tipo != 2 or bpp not in (24, 32):
        raise ValueError(f"TGA não suportado (tipo {tipo}, {bpp} bits)")
    n = bpp // 8
    px = blob[18 + idlen:18 + idlen + w * h * n]
    if np is not None:
        a = np.frombuffer(px, np.uint8).reshape(h, w, n)
        out = np.full((h, w, 4), 255, np.uint8)
        out[..., :3] = a[..., 2::-1]
        if n == 4:
            out[..., 3] = a[..., 3]
        if not desc & 0x20:
            out = out[::-1]
        return w, h, out.tobytes()
    linhas = [px[y * w * n:(y + 1) * w * n] for y in range(h)]
    if not desc & 0x20:          # origem embaixo: inverter
        linhas.reverse()
    out = bytearray(w * h * 4)
    k = 0
    for ln in linhas:
        for i in range(0, len(ln), n):
            out[k:k + 4] = bytes((ln[i + 2], ln[i + 1], ln[i], ln[i + 3] if n == 4 else 255))
            k += 4
    return w, h, bytes(out)


def despremultiplicar(rgba: bytes) -> bytes:
    """o .inx guarda a cor multiplicada pelo alfa (a importação faz inTexPremultiply e o SDK grava a
    textura como está). Mesma conta de inTexUnPremuliply do SDK, com teto em 255."""
    if np is not None:
        a = np.frombuffer(rgba, np.uint8).reshape(-1, 4).astype(np.int32)
        al = a[:, 3:4]
        c = np.where(al > 0, np.minimum(255, a[:, :3] * 255 // np.maximum(al, 1)), a[:, :3])
        a[:, :3] = c
        return a.astype(np.uint8).tobytes()
    out = bytearray(rgba)
    for i in range(0, len(out), 4):
        a = out[i + 3]
        if a and a != 255:
            out[i] = min(255, out[i] * 255 // a)
            out[i + 1] = min(255, out[i + 1] * 255 // a)
            out[i + 2] = min(255, out[i + 2] * 255 // a)
    return bytes(out)


def premultiplicar(rgba: bytes) -> bytes:
    """o que a importação do editor faz (inTexPremultiply)."""
    if np is not None:
        a = np.frombuffer(rgba, np.uint8).reshape(-1, 4).astype(np.int32)
        a[:, :3] = a[:, :3] * a[:, 3:4] // 255
        return a.astype(np.uint8).tobytes()
    out = bytearray(rgba)
    for i in range(0, len(out), 4):
        a = out[i + 3]
        if a != 255:
            out[i] = out[i] * a // 255
            out[i + 1] = out[i + 1] * a // 255
            out[i + 2] = out[i + 2] * a // 255
    return bytes(out)


def diferenca_volta(original: bytes, de_volta: bytes) -> dict:
    """original (como no .inx) x a camada lida e multiplicada de novo, como o editor importa."""
    volta = premultiplicar(de_volta)
    if np is not None:
        d = np.abs(np.frombuffer(original, np.uint8).astype(np.int16) - np.frombuffer(volta, np.uint8))
        return {"maior": int(d.max(initial=0)), "bytes_diferentes": int(np.count_nonzero(d))}
    difs = [abs(x - y) for x, y in zip(original, volta)]
    return {"maior": max(difs, default=0), "bytes_diferentes": sum(1 for d in difs if d)}


def fora_do_pre_multiplicado(rgba: bytes) -> int:
    """pixels com cor maior que o alfa: não vieram multiplicados (a conta de volta não vale para eles)."""
    if np is not None:
        a = np.frombuffer(rgba, np.uint8).reshape(-1, 4)
        return int(np.count_nonzero(a[:, :3].max(axis=1) > a[:, 3]))
    return sum(1 for i in range(0, len(rgba), 4) if max(rgba[i], rgba[i + 1], rgba[i + 2]) > rgba[i + 3])


def recorte(w: int, h: int, rgba: bytes, uvs: list, indices: list) -> tuple[int, int, int, int, bytes]:
    """o pedaço da textura que a parte usa (atlas): a caixa das UVs em pixels, com o que fica fora
    dos triângulos da malha apagado (num atlas, a caixa pega pedaços das vizinhas).
    -> (x0, y0, largura, altura, RGBA)."""
    us, vs = uvs[0::2], uvs[1::2]
    x0 = max(0, min(w - 1, math.floor(min(us) * w + 1e-6)))
    x1 = max(x0 + 1, min(w, math.ceil(max(us) * w - 1e-6)))
    y0 = max(0, min(h - 1, math.floor(min(vs) * h + 1e-6)))
    y1 = max(y0 + 1, min(h, math.ceil(max(vs) * h - 1e-6)))
    cw, ch = x1 - x0, y1 - y0
    tris = [(indices[i], indices[i + 1], indices[i + 2]) for i in range(0, len(indices) - 2, 3)
            if max(indices[i:i + 3]) < len(us)]
    if np is not None:
        img = np.frombuffer(rgba, np.uint8).reshape(h, w, 4)[y0:y1, x0:x1].copy()
        dentro = np.zeros((ch, cw), bool)
        for i, j, k in tris:
            ax, ay, bx, by, cx, cy = us[i], vs[i], us[j], vs[j], us[k], vs[k]
            d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-18:
                continue
            # só a caixa do triângulo (no Aka, centenas de triângulos por parte: a caixa inteira
            # a cada triângulo levava 44 s)
            tx0 = max(x0, math.floor(min(ax, bx, cx) * w) - 1)
            tx1 = min(x1, math.ceil(max(ax, bx, cx) * w) + 1)
            ty0 = max(y0, math.floor(min(ay, by, cy) * h) - 1)
            ty1 = min(y1, math.ceil(max(ay, by, cy) * h) + 1)
            if tx0 >= tx1 or ty0 >= ty1:
                continue
            X, Y = np.meshgrid((np.arange(tx0, tx1) + 0.5) / w, (np.arange(ty0, ty1) + 0.5) / h)
            l1 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / d
            l2 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / d
            dentro[ty0 - y0:ty1 - y0, tx0 - x0:tx1 - x0] |= (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
        img[~dentro] = 0
        return x0, y0, cw, ch, img.tobytes()
    out = bytearray(cw * ch * 4)
    for y in range(ch):
        Y = (y0 + y + 0.5) / h
        for x in range(cw):
            X = (x0 + x + 0.5) / w
            for i, j, k in tris:
                ax, ay, bx, by, cx, cy = us[i], vs[i], us[j], vs[j], us[k], vs[k]
                d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(d) < 1e-18:
                    continue
                l1 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / d
                l2 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / d
                if l1 >= -1e-9 and l2 >= -1e-9 and l1 + l2 <= 1 + 1e-9:
                    o = ((y0 + y) * w + x0 + x) * 4
                    out[(y * cw + x) * 4:(y * cw + x) * 4 + 4] = rgba[o:o + 4]
                    break
    return x0, y0, cw, ch, bytes(out)


# ------------------------------------------------------------------ camadas

def limpar_nome(nome: str) -> str:
    """a importação copia o nome do PSD como vem e o psd-d só tira um NUL do fim: a Midori tem nomes
    com até 4 NULs ("Eye Left:: Eyelash1\\0\\0\\0\\0"). O ag-psd e o psd-d tiram um ao reler, então o
    nome não volta igual. Sai sem os NULs; o resto do Unicode fica."""
    return nome.replace("\x00", "") or "?"


def _ajuste(vs, us):
    """x = a·u + b por mínimos quadrados."""
    n = len(vs)
    mu, mv = sum(us) / n, sum(vs) / n
    suu = sum((u - mu) ** 2 for u in us)
    if suu < 1e-12:
        return None
    a = sum((u - mu) * (v - mv) for u, v in zip(us, vs)) / suu
    return a, mv - a * mu


def camadas(puppet: dict, texturas: list[bytes]) -> tuple[list[dict], list[str]]:
    """-> (camadas de baixo para cima, avisos). Cada camada: nome, centro (x, y) no modelo, largura,
    altura, rgba (cor normal), original (como no .inx), opacidade, oculta, zsort."""
    avisos = []
    out = []
    cache: dict[int, tuple[int, int, bytes]] = {}

    def andar(n, tx, ty, z, visivel, pais):
        t = n.get("transform") or {}
        tr = t.get("trans") or [0, 0, 0]
        tx, ty = tx + float(tr[0]), ty + float(tr[1])
        z = z + float(n.get("zsort", 0) or 0)
        visivel = visivel and n.get("enabled", True) is not False
        caminho = pais + [str(n.get("name", "?"))]
        onde = "/".join(caminho)
        tipo = n.get("type", "Node")
        rot = [float(x) for x in (t.get("rot") or [0, 0, 0])]
        esc = [float(x) for x in (t.get("scale") or [1, 1])]
        if tipo in ("Part", "AnimatedPart"):
            slot = (n.get("textures") or [NO_TEXTURE])[0]
            mesh = n.get("mesh") or {}
            vs, uvs = mesh.get("verts") or [], mesh.get("uvs") or []
            fx = _ajuste(vs[0::2], uvs[0::2]) if len(vs) >= 6 and len(uvs) == len(vs) else None
            fy = _ajuste(vs[1::2], uvs[1::2]) if fx else None
            if slot == NO_TEXTURE or not isinstance(slot, int) or slot >= len(texturas):
                avisos.append(f"{onde}: sem textura, ficou de fora")
            elif not fx or not fy:
                avisos.append(f"{onde}: malha sem UV utilizável, ficou de fora")
            else:
                if slot not in cache:
                    cache[slot] = decodificar(texturas[slot])
                w, h, tex = cache[slot]
                x0, y0, cw, ch, original = recorte(w, h, tex, uvs, mesh.get("indices") or [])
                cx = tx + fx[0] * (x0 + cw / 2) / w + fx[1]
                cy = ty + fy[0] * (y0 + ch / 2) / h + fy[1]
                estica = (fx[0] / w, fy[0] / h)
                if any(abs(r) > 1e-6 for r in rot) or any(abs(abs(s) - 1) > 1e-6 for s in esc):
                    avisos.append(f"{onde}: escala {esc} / rotação {rot} do nó não aplicadas "
                                  "(vai a arte no tamanho original)")
                if any(abs(abs(e) - 1) > 0.01 for e in estica):
                    avisos.append(f"{onde}: a malha estica a arte ({estica[0]:.3f} x {estica[1]:.3f}); "
                                  "vai a arte no tamanho original")
                if n.get("blend_mode", "Normal") != "Normal":
                    avisos.append(f"{onde}: modo de mistura {n.get('blend_mode')} vira Normal")
                if n.get("masks"):
                    avisos.append(f"{onde}: máscara não vai para o PSD")
                nome = limpar_nome(str(n.get("name", "?")))
                if nome != str(n.get("name", "?")):
                    avisos.append(f"{onde}: nome com caractere nulo (sobra da importação do PSD) foi limpo")
                out.append({"nome": nome, "cx": cx, "cy": cy, "largura": cw, "altura": ch,
                            "rgba": despremultiplicar(original), "original": original,
                            "opacidade": max(0.0, min(1.0, float(n.get("opacity", 1)))),
                            "oculta": not visivel, "zsort": z, "ordem": len(out)})
        elif tipo == "MeshGroup":
            avisos.append(f"{onde}: MeshGroup (deformação) não vai para o PSD")
        for c in n.get("children") or []:
            andar(c, tx, ty, z, visivel, caminho)
    andar(puppet["nodes"], 0.0, 0.0, 0.0, True, [])
    # o Inochi2D desenha do maior zSort para o menor: o maior fica atrás (embaixo no PSD)
    out.sort(key=lambda c: (-c["zsort"], c["ordem"]))
    return out, avisos


def documento(cams: list[dict]) -> dict:
    """posições inteiras no documento (a caixa de todas as camadas)."""
    if not cams:
        raise Recusado("o modelo não tem nenhuma parte com textura")
    for c in cams:
        c["esquerda"] = int(math.floor(c["cx"] - c["largura"] / 2 + 0.5))
        c["topo"] = int(math.floor(c["cy"] - c["altura"] / 2 + 0.5))
    x0 = min(c["esquerda"] for c in cams)
    y0 = min(c["topo"] for c in cams)
    for c in cams:
        c["esquerda"] -= x0
        c["topo"] -= y0
    L = max(c["esquerda"] + c["largura"] for c in cams)
    A = max(c["topo"] + c["altura"] for c in cams)
    if L > PSD_MAX or A > PSD_MAX:
        raise Recusado(f"o documento teria {L}x{A} px; o PSD aceita até {PSD_MAX} por lado (o PSB fica para depois)")
    return {"largura": L, "altura": A, "camadas": cams}


def _ler_inx(dados: bytes) -> tuple[dict, list[bytes]]:
    puppet, slots = h3.ler_puppet(dados)
    # bytes de cada textura, na ordem dos slots (o mesmo leitor do inx_inspect)
    leitor = h3.ii.Reader(dados)
    leitor.take(8, "mágicos")
    leitor.take(leitor.u32("json"), "json")
    leitor.take(8, "TEX_SECT")
    n = leitor.u32("slots")
    tex = []
    for _ in range(n):
        tam = leitor.u32("textura")
        leitor.take(1, "tipo")
        tex.append(bytes(leitor.take(tam, "textura")))
    return puppet, tex


# ------------------------------------------------------------------ gravar e conferir

def gravar(node_modules: Path, doc: dict, destino: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    spec = {"largura": doc["largura"], "altura": doc["altura"], "camadas": []}
    for i, c in enumerate(doc["camadas"]):
        arq = work / f"c{i}.rgba"
        arq.write_bytes(c["rgba"])
        spec["camadas"].append({k: c[k] for k in ("nome", "esquerda", "topo", "largura", "altura", "opacidade", "oculta")}
                               | {"rgba": str(arq)})
    (work / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, NODE_PATH=str(node_modules))
    tmp = destino.with_name(destino.name + ".parcial")
    r = subprocess.run(["node", str(NODE), "gravar", str(work / "spec.json"), str(tmp)], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("ag-psd não gravou: " + r.stderr[-600:])
    os.replace(tmp, destino)


def ler_agpsd(node_modules: Path, psd: Path, work: Path) -> dict:
    env = dict(os.environ, NODE_PATH=str(node_modules))
    saida = work / (psd.stem + "-agpsd.json")
    r = subprocess.run(["node", str(NODE), "ler", str(psd), str(saida)], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("ag-psd não leu: " + r.stderr[-600:])
    return json.loads(saida.read_text(encoding="utf-8"))


def comparar(doc: dict, lido: dict, leitor: str) -> list[str]:
    erros = []
    if (lido["largura"], lido["altura"]) != (doc["largura"], doc["altura"]):
        erros.append(f"{leitor}: documento {lido['largura']}x{lido['altura']} x {doc['largura']}x{doc['altura']}")
    if len(lido["camadas"]) != len(doc["camadas"]):
        return erros + [f"{leitor}: {len(lido['camadas'])} camadas, esperado {len(doc['camadas'])}"]
    for c, l in zip(doc["camadas"], lido["camadas"]):
        dif = []
        for k in ("nome", "esquerda", "topo", "largura", "altura", "oculta"):
            if c[k] != l[k]:
                dif.append(f"{k} {l[k]!r} x {c[k]!r}")
        if abs(c["opacidade"] - l["opacidade"]) > 1 / 255 + 1e-6:
            dif.append(f"opacidade {l['opacidade']} x {c['opacidade']}")
        if l.get("sha256") and l["sha256"] != hashlib.sha256(c["rgba"]).hexdigest():
            dif.append("pixels diferentes")
        if dif:
            erros.append(f"{leitor}: camada {c['nome']!r}: " + "; ".join(dif))
    return erros


def ler_psdd(exe: Path, psd: Path, work: Path) -> dict:
    """o leitor do editor (psd-d, P17). Normaliza para o formato de comparar(): de baixo para cima."""
    import p17_psdd
    saida = work / (psd.stem + "-psdd.json")
    r = p17_psdd.ler(exe, psd, saida, False)
    if "documento" not in r:
        raise RuntimeError(f"psd-d não leu ({r['codigo_saida']}): {r['stderr']}")
    d = r["documento"]
    cams = []
    for c in reversed(d["layers"]):           # o psdd_ler lista da frente para trás
        cams.append({"nome": c["name"], "esquerda": c["left"], "topo": c["top"], "largura": c["width"],
                     "altura": c["height"], "opacidade": c["opacity"] / 255, "oculta": not c["visible"],
                     "sha256": hashlib.sha256(bytes.fromhex(c["rgba"])).hexdigest(), "rgba": bytes.fromhex(c["rgba"])})
    return {"largura": d["width"], "altura": d["height"], "camadas": cams}


# ------------------------------------------------------------------ modelo de teste

def tga_rgba(w: int, h: int, rgba: bytes) -> bytes:
    """TGA 32 bits sem compressão, origem em cima (o que o SDK grava)."""
    px = bytearray(rgba)
    px[0::4], px[2::4] = rgba[2::4], rgba[0::4]
    return struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, 32, 0x28) + bytes(px)


def modelo_teste() -> tuple[dict, list[bytes]]:
    """o modelo sintético da Q01 com o que a J03 tem de levar: nome Unicode e longo, parte oculta
    (pelo pai), opacidade, zSort fora da ordem da árvore, pai com translação, escala (aviso)."""
    m, tex = q1.make_model("j03", 8, 0.4)
    # as texturas da Q01 não vêm multiplicadas pelo alfa; o editor grava multiplicadas
    tex = [tga_rgba(*decodificar(t)[:2], premultiplicar(decodificar(t)[2])) for t in tex]
    partes = q1.parts(m)
    partes.sort(key=lambda p: p["uuid"])
    for p in partes:
        p["transform"]["scale"] = [1, 1]
    partes[0]["name"] = "Cabeça — 頭 🙂"
    partes[1]["name"] = "n" * 300
    partes[2]["opacity"] = 0.5
    partes[2]["name"] += "\x00\x00"   # como na Midori
    partes[3]["zsort"] = -5        # vai para a frente
    partes[4]["zsort"] = 3         # vai para trás
    partes[5]["transform"]["scale"] = [2, 2]
    grupos = m["nodes"]["children"]
    grupos[2]["enabled"] = False   # tudo do "Cabelo" fica oculto
    grupos[1]["transform"]["trans"] = [40, -25, 0]
    return m, tex


# ------------------------------------------------------------------ conferência

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    m, tex = modelo_teste()
    cams, avisos = camadas(m, tex)
    doc = documento(cams)
    nomes = [c["nome"] for c in doc["camadas"]]
    pos = {c["nome"]: i for i, c in enumerate(doc["camadas"])}
    if len(cams) != 8:
        erros.append(f"camadas: {len(cams)}")
    partes = sorted(q1.parts(m), key=lambda p: p["uuid"])
    if pos[limpar_nome(partes[4]["name"])] != 0 or pos[limpar_nome(partes[3]["name"])] != len(cams) - 1:
        erros.append(f"ordem pelo zSort: {nomes}")
    ocultas = {c["nome"] for c in doc["camadas"] if c["oculta"]}
    esperadas = {limpar_nome(p["name"]) for p in partes if any(p is x for x in q1.parts({"nodes": m["nodes"]["children"][2]}))}
    if ocultas != esperadas:
        erros.append(f"ocultas {ocultas} x {esperadas}")
    if any("\x00" in nm for nm in nomes) or not any("caractere nulo" in a for a in avisos):
        erros.append("nome com NUL não foi limpo")
    if not any("escala" in a for a in avisos):
        erros.append("escala sem aviso")
    # posição: o centro da parte 0 (64x64, UV cobrindo a malha toda) = translações somadas + centro da malha
    p0 = partes[0]
    grupo = next(g for g in m["nodes"]["children"] if any(x is p0 for x in g["children"]))
    c0 = next(c for c in cams if c["nome"] == p0["name"])
    xs = p0["mesh"]["verts"][0::2]
    ex = p0["transform"]["trans"][0] + grupo["transform"]["trans"][0] + (min(xs) + max(xs)) / 2
    if abs(c0["cx"] - ex) > 1:
        erros.append(f"centro x da parte 0: {c0['cx']} x {ex}")
    # TGA de volta: o primeiro pixel do TGA da Q01 e o do RGBA
    w, h, rgba = decodificar(tex[0])
    if (w, h) != (64, 64) or len(rgba) != 64 * 64 * 4:
        erros.append("TGA")
    # atlas: duas partes na mesma textura (metade esquerda vermelha, direita azul); a malha triangular
    # da esquerda não pode levar pixel da vizinha, e cada camada sai do tamanho do seu pedaço
    atlas = bytearray()
    for y in range(32):
        for x in range(64):
            atlas += bytes((255, 0, 0, 255)) if x < 32 else bytes((0, 0, 255, 255))
    tri = {"verts": [0, 0, 32, 0, 0, 32], "uvs": [0, 0, 0.5, 0, 0, 1], "indices": [0, 1, 2]}
    ret = {"verts": [0, 0, 32, 0, 32, 32, 0, 32], "uvs": [0.5, 0, 1, 0, 1, 1, 0.5, 1], "indices": [0, 1, 2, 0, 2, 3]}
    no = lambda nome, x, malha: {"name": nome, "type": "Part", "transform": {"trans": [x, 0, 0]}, "mesh": malha,
                                 "textures": [0]}
    am, aa = camadas({"nodes": {"name": "r", "type": "Node", "children": [no("tri", 0, tri), no("ret", 100, ret)]}},
                     [tga_rgba(64, 32, bytes(atlas))])
    tc = next(c for c in am if c["nome"] == "tri")
    rc = next(c for c in am if c["nome"] == "ret")
    if (tc["largura"], tc["altura"], rc["largura"], rc["altura"]) != (32, 32, 32, 32) or aa:
        erros.append(f"atlas: tamanhos {tc['largura']}x{tc['altura']} {rc['largura']}x{rc['altura']} {aa}")
    if any(tc["rgba"][i + 2] for i in range(0, len(tc["rgba"]), 4)) or tc["rgba"][-4:] != bytes(4) \
            or tc["rgba"][:4] != bytes((255, 0, 0, 255)):
        erros.append("atlas: a parte triangular levou pixel de fora da malha")
    if set(rc["rgba"][i:i + 4] for i in range(0, len(rc["rgba"]), 4)) != {bytes((0, 0, 255, 255))}:
        erros.append("atlas: a parte retangular não saiu inteira azul")
    if abs(rc["cx"] - 116) > 1e-6 or abs(tc["cx"] - 16) > 1e-6:
        erros.append(f"atlas: centros {tc['cx']} {rc['cx']}")
    # limite
    grande = dict(doc["camadas"][0], cx=PSD_MAX * 2, largura=10, altura=10)
    try:
        documento([dict(doc["camadas"][1]), grande])
        erros.append("documento maior que o PSD aceita devia ser recusado")
    except Recusado:
        pass
    return erros


def conferir_real(node_modules: Path, work: Path, psd_d: Path | None, modelos: list[Path],
                  corrigido: bool = False) -> dict:
    rel = {"casos": {}, "erros": []}
    exe = None
    if psd_d and shutil.which("ldc2"):
        import p17_psdd
        exe = work / ("psdd_ler.exe" if sys.platform == "win32" else "psdd_ler")
        rel["psd_d"] = p17_psdd.compilar(psd_d, exe, p17_psdd.PATCH if corrigido else None)
    casos = [("teste", *modelo_teste())] + [(p.stem, *_ler_inx(p.read_bytes())) for p in modelos]
    for nome, m, tex in casos:
        cams, avisos = camadas(m, tex)
        doc = documento(cams)
        psd = work / f"{nome}.psd"
        gravar(node_modules, doc, psd, work / f"{nome}-camadas")
        caso = {"camadas": len(cams), "documento": f"{doc['largura']}x{doc['altura']}", "bytes": psd.stat().st_size,
                "avisos": len(avisos), "exemplos_de_aviso": avisos[:4]}
        e = comparar(doc, ler_agpsd(node_modules, psd, work), "ag-psd")
        if exe:
            try:
                lido = ler_psdd(exe, psd, work)
                e += comparar(doc, lido, "psd-d")
                caso["psd_d"] = "lido"
                # a volta inteira: o editor importa este PSD (multiplica pelo alfa) e grava no .inx
                voltas = [diferenca_volta(c["original"], l["rgba"]) for c, l in zip(doc["camadas"], lido["camadas"])]
                caso["volta_ao_editor"] = {"maior_diferenca": max((v["maior"] for v in voltas), default=0),
                                           "bytes_diferentes": sum(v["bytes_diferentes"] for v in voltas),
                                           "bytes": sum(len(c["original"]) for c in doc["camadas"]),
                                           "pixels_nao_multiplicados_no_inx":
                                               sum(fora_do_pre_multiplicado(c["original"]) for c in doc["camadas"])}
                # só o modelo de teste é garantido multiplicado; nos reais a medida vai para o relatório
                if nome == "teste" and caso["volta_ao_editor"]["maior_diferenca"] > 1:
                    e.append(f"volta ao editor muda a cor em {caso['volta_ao_editor']['maior_diferenca']}")
            except RuntimeError as ex:
                e.append(str(ex))
        caso["erros"] = e
        rel["casos"][nome] = caso
        rel["erros"] += [f"{nome}: {x}" for x in e]
        shutil.rmtree(work / f"{nome}-camadas", ignore_errors=True)
    return rel


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--node-modules", type=Path)
    ap.add_argument("--psd-d", type=Path)
    ap.add_argument("--corrigido", action="store_true", help="psd-d com patches/psd-d (P17)")
    ap.add_argument("--modelo", type=Path, action="append", default=[])
    ap.add_argument("--work", type=Path)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    erros = conferir()
    rel: dict = {"j03": None, "erros_regras": erros}
    if a.node_modules:
        work = a.work or Path(tempfile.mkdtemp())
        work.mkdir(parents=True, exist_ok=True)
        r = conferir_real(a.node_modules, work, a.psd_d, a.modelo, a.corrigido)
        rel.update(r)
        erros = erros + r["erros"]
    rel["j03"] = "ok" if not erros else "falhou"
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto, encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
