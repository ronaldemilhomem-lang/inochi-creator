"""P11: cenas de teste do rastreamento facial com a pose conhecida.

A cabeça é o escaneamento "Infinite, 3D Head Scan" de Lee Perry-Smith (CC BY 3.0, baixado do
three.js num commit fixado, ver docs/p11/candidatos.json), renderizada por tools/p11/p11_cena.d
na pose pedida. Este módulo lê o GLB e a textura, centra a cabeça, põe em metros e escreve os
arquivos que o rasterizador lê; depois aplica as degradações (ruído, pouca luz, JPEG) com
semente fixa.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path

# O escaneamento é um busto (cabeça, pescoço e ombros), em unidades próprias, de frente para +z.
# Medidas tiradas do perfil de largura e profundidade por altura (ver docs/evidencias/etapas/P11.md):
TOPO_BRUTO = 3.9725        # topo da cabeça
QUEIXO_BRUTO = -0.48       # onde a frente do rosto acaba
ALTURA_CABECA = 0.22       # metros, do queixo ao topo (adulto)
PIVO_BRUTO = (0.0, 0.75, -0.35)       # articulação da cabeça com o pescoço, um pouco atrás e abaixo da orelha
PESCOCO_BRUTO = (-1.6, -0.5)          # a rotação vai de 0 (ombros) a 1 (queixo para cima) nessa faixa
FOV = 44.0                 # graus na vertical: webcam comum (cerca de 70 graus na diagonal em 16:9)


def ler_glb(caminho: Path):
    import numpy as np
    d = caminho.read_bytes()
    n = struct.unpack_from("<I", d, 12)[0]
    j = json.loads(d[20:20 + n])
    off = 20 + n
    bn = struct.unpack_from("<I", d, off)[0]
    binario = d[off + 8:off + 8 + bn]
    tipos = {5126: ("<f4", 4), 5123: ("<u2", 2), 5125: ("<u4", 4)}
    comps = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}

    def acessor(i):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        dt, tam = tipos[a["componentType"]]
        c = comps[a["type"]]
        ini = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        arr = np.frombuffer(binario, dtype=dt, count=a["count"] * c, offset=ini)
        return arr.reshape(a["count"], c) if c > 1 else arr

    p = j["meshes"][0]["primitives"][0]
    return (acessor(p["attributes"]["POSITION"]).astype("float32"), acessor(p["attributes"]["NORMAL"]).astype("float32"),
            acessor(p["attributes"]["TEXCOORD_0"]).astype("float32"), acessor(p["indices"]).astype("uint32").reshape(-1, 3))


def normalizar(pos):
    """Põe em metros pela altura da cabeça, com a origem no pivô do pescoço, e dá o peso da rotação
    de cada vértice (1 na cabeça, 0 nos ombros, suave no pescoço)."""
    import numpy as np
    escala = ALTURA_CABECA / (TOPO_BRUTO - QUEIXO_BRUTO)
    p = ((pos - np.array(PIVO_BRUTO, dtype="float32")) * escala).astype("float32")
    a, b = PESCOCO_BRUTO
    t = np.clip((pos[:, 1] - a) / (b - a), 0, 1)
    peso = (t * t * (3 - 2 * t)).astype("float32")
    return p, escala, peso


def escrever_malha(glb: Path, destino: Path) -> dict:
    import numpy as np
    pos, nor, uv, idx = ler_glb(glb)
    pos_n, escala, peso = normalizar(pos)
    destino.write_bytes(b"IVTM" + struct.pack("<II", len(pos), len(idx)) + pos_n.tobytes() + nor.tobytes()
                        + uv.tobytes() + peso.tobytes() + idx.astype("<u4").tobytes())
    # a ponta do nariz: o vértice mais à frente perto do eixo do meio (referência para os marcos)
    meio = (np.abs(pos_n[:, 0]) < 0.006) & (peso > 0.999)
    nariz = pos_n[meio][np.argmax(pos_n[meio][:, 2])]
    return {"vertices": int(len(pos)), "triangulos": int(len(idx)), "escala": escala,
            "caixa_m": (pos_n.max(axis=0) - pos_n.min(axis=0)).round(4).tolist(), "nariz": nariz.round(5).tolist()}


def escrever_textura(jpg: Path, destino: Path) -> tuple[int, int]:
    from PIL import Image
    im = Image.open(jpg).convert("RGB")
    destino.write_bytes(im.tobytes())
    return im.size


def projetar(p, angulos, dist, desloc, W, H, fov=FOV):
    """Mesma conta do rasterizador: ponto da cabeça (metros) para pixel (y para baixo)."""
    import math
    ax, ay, az = [math.radians(a) for a in angulos]
    a, b, c = ax, -ay, -az
    ry = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]
    rx = [[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]]
    rz = [[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]]
    mul = lambda P, Q: [[sum(P[i][k] * Q[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    R = mul(rz, mul(rx, ry))
    q = [sum(R[i][k] * p[k] for k in range(3)) for i in range(3)]
    q = [q[0] + desloc[0], q[1] + desloc[1], q[2] - dist]
    f = (H / 2) / math.tan(math.radians(fov / 2))
    return W / 2 + f * q[0] / -q[2], H / 2 - f * q[1] / -q[2]


def degradar(quadro, tipo: str, semente: int):
    """Ruído de sensor, pouca luz ou compressão JPEG (webcam em MJPEG), sempre com a mesma semente."""
    import numpy as np
    rng = np.random.default_rng(semente)
    q = quadro.astype("float32")
    if tipo == "limpo":
        return quadro
    if tipo == "ruido":
        q = q + rng.normal(0, 3.0, q.shape)
    elif tipo == "ruido_forte":   # P13: webcam barata com pouca luz (ganho alto)
        q = q + rng.normal(0, 9.0, q.shape)
    elif tipo == "escuro":
        q = (q / 255.0) ** 1.6 * 255.0 * 0.45 + rng.normal(0, 4.0, q.shape)
    elif tipo == "jpeg":
        from PIL import Image
        buf = io.BytesIO()
        Image.fromarray(quadro).save(buf, format="JPEG", quality=40)
        return np.array(Image.open(io.BytesIO(buf.getvalue())).convert("RGB"))
    else:
        raise ValueError(tipo)
    return np.clip(q + 0.5, 0, 255).astype("uint8")
