"""P10: cabeça de referência 3D do projeto (glTF binário), gerada aqui, sem ativo de terceiros.

Uma cabeça (elipsoide, material iluminado cor de pele) e sete marcos (esferas pequenas, materiais
sem luz, `KHR_materials_unlit`, em cores puras) para conferir a projeção pela imagem: cada marco é
um nó com translação e escala que reaproveita a mesma esfera unitária (as primitivas dividem os
acessores). Eixos do glTF: Y para cima, a cabeça olha para +Z.

`MARCOS` dá o centro e a cor de cada marco, para a projeção esperada calculada em Python.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
import struct

RAIOS = (0.5, 0.6, 0.55)      # semi-eixos da cabeça (x, y, z)
RAIO_MARCO = 0.035
PELE = (0.80, 0.68, 0.60, 1.0)

# nome: (ponto na superfície aproximado em x, y; cor). z sai da superfície do elipsoide.
_MARCOS = {
    "olho_esquerdo": ((0.18, 0.08), (1, 0, 0)),     # esquerdo do personagem: +X
    "olho_direito": ((-0.18, 0.08), (0, 0, 1)),
    "nariz": ((0.0, -0.08), (0, 1, 0)),
    "boca": ((0.0, -0.30), (1, 1, 0)),
    "topo": ((0.0, 0.59), (1, 0, 1)),
    "orelha_esquerda": ((0.49, 0.0), (0, 1, 1)),
    "orelha_direita": ((-0.49, 0.0), (1, 1, 1)),
}


def _superficie(x: float, y: float) -> tuple[float, float, float]:
    a, b, c = RAIOS
    r = 1 - (x / a) ** 2 - (y / b) ** 2
    z = c * math.sqrt(max(r, 0.0))
    # normal do elipsoide; o centro do marco fica a 1,2 raio da pele: a bolinha flutua um pouco
    # acima dela e, de quase todos os ângulos, aparece inteira (sem a pele cortando a borda)
    n = (x / a ** 2, y / b ** 2, z / c ** 2)
    m = math.sqrt(sum(v * v for v in n))
    n = tuple(v / m for v in n)
    k = RAIO_MARCO * 1.2
    return (x + n[0] * k, y + n[1] * k, z + n[2] * k)


MARCOS = {nome: (_superficie(*xy), cor) for nome, (xy, cor) in _MARCOS.items()}


def _esfera(fatias: int, aneis: int, escala=(1.0, 1.0, 1.0)):
    pos, nor, idx = [], [], []
    for i in range(aneis + 1):
        teta = math.pi * i / aneis
        for j in range(fatias + 1):
            fi = 2 * math.pi * j / fatias
            nx, ny, nz = math.sin(teta) * math.cos(fi), math.cos(teta), math.sin(teta) * math.sin(fi)
            pos.append((nx * escala[0], ny * escala[1], nz * escala[2]))
            # normal do elipsoide
            gx, gy, gz = nx / escala[0], ny / escala[1], nz / escala[2]
            m = math.sqrt(gx * gx + gy * gy + gz * gz)
            nor.append((gx / m, gy / m, gz / m))
    for i in range(aneis):
        for j in range(fatias):
            a = i * (fatias + 1) + j
            b = a + fatias + 1
            # sentido anti-horário visto de fora
            idx += [a, a + 1, b, a + 1, b + 1, b]
    return pos, nor, idx


def gerar() -> bytes:
    """O .glb da cabeça de referência (bytes iguais a cada execução)."""
    bin_ = bytearray()
    views, accessors = [], []

    def add(dados: bytes, alvo: int | None) -> int:
        while len(bin_) % 4:
            bin_.append(0)
        views.append({"buffer": 0, "byteOffset": len(bin_), "byteLength": len(dados), **({"target": alvo} if alvo else {})})
        bin_.extend(dados)
        return len(views) - 1

    def acessor_vec3(pts) -> int:
        dados = b"".join(struct.pack("<3f", *p) for p in pts)
        mn = [min(p[k] for p in pts) for k in range(3)]
        mx = [max(p[k] for p in pts) for k in range(3)]
        accessors.append({"bufferView": add(dados, 34962), "componentType": 5126, "count": len(pts), "type": "VEC3",
                          "min": mn, "max": mx})
        return len(accessors) - 1

    def acessor_indices(idx) -> int:
        dados = b"".join(struct.pack("<H", i) for i in idx)
        accessors.append({"bufferView": add(dados, 34963), "componentType": 5123, "count": len(idx), "type": "SCALAR"})
        return len(accessors) - 1

    cp, cn, ci = _esfera(40, 30, RAIOS)
    cabeca = {"POSITION": acessor_vec3(cp), "NORMAL": acessor_vec3(cn)}
    cabeca_idx = acessor_indices(ci)
    ep, en, ei = _esfera(16, 12)
    esfera = {"POSITION": acessor_vec3(ep), "NORMAL": acessor_vec3(en)}
    esfera_idx = acessor_indices(ei)

    materials = [{"name": "pele", "pbrMetallicRoughness": {"baseColorFactor": list(PELE), "metallicFactor": 0}}]
    meshes = [{"name": "cabeca", "primitives": [{"attributes": cabeca, "indices": cabeca_idx, "material": 0}]}]
    nodes = [{"name": "cabeca", "mesh": 0}]
    for nome, (centro, cor) in MARCOS.items():
        materials.append({"name": nome, "pbrMetallicRoughness": {"baseColorFactor": [*map(float, cor), 1.0]},
                          "extensions": {"KHR_materials_unlit": {}}})
        meshes.append({"name": nome, "primitives": [{"attributes": esfera, "indices": esfera_idx,
                                                     "material": len(materials) - 1}]})
        nodes.append({"name": nome, "mesh": len(meshes) - 1, "translation": list(centro),
                      "scale": [RAIO_MARCO] * 3})
    raiz = {"name": "referencia", "children": list(range(len(nodes)))}
    nodes.append(raiz)
    doc = {"asset": {"version": "2.0", "generator": "InochiVTuber P10 (tools/p10/cabeca.py)",
                     "copyright": "Copyright (c) 2026, InochiVTuber contributors (BSD-2-Clause)"},
           "extensionsUsed": ["KHR_materials_unlit"], "scene": 0, "scenes": [{"nodes": [len(nodes) - 1]}],
           "nodes": nodes, "meshes": meshes, "materials": materials, "accessors": accessors, "bufferViews": views,
           "buffers": [{"byteLength": len(bin_)}]}
    js = json.dumps(doc, separators=(",", ":"), sort_keys=True).encode()
    js += b" " * (-len(js) % 4)
    while len(bin_) % 4:
        bin_.append(0)
    total = 12 + 8 + len(js) + 8 + len(bin_)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js
            + struct.pack("<I4s", len(bin_), b"BIN\0") + bytes(bin_))


# --------------------------------------------------------------------------------------------
# Projeção esperada (implementação independente da do D)

def _rot(ax: float, ay: float, az: float):
    """Rotação da cabeça pelos ângulos de VTuber, em graus: ax vira (o nariz vai para a direita da
    tela com ax > 0), ay acena (o nariz sobe com ay > 0), az inclina (o topo vai para a direita da
    tela com az > 0). R = Rz(-az) · Rx(-ay) · Ry(ax), aplicada à cabeça (vetores coluna)."""
    def ry(a):
        c, s = math.cos(a), math.sin(a)
        return ((c, 0, s), (0, 1, 0), (-s, 0, c))

    def rx(a):
        c, s = math.cos(a), math.sin(a)
        return ((1, 0, 0), (0, c, -s), (0, s, c))

    def rz(a):
        c, s = math.cos(a), math.sin(a)
        return ((c, -s, 0), (s, c, 0), (0, 0, 1))

    def mul(a, b):
        return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    r = math.radians
    return mul(rz(-r(az)), mul(rx(-r(ay)), ry(r(ax))))


def projetar(p, angulos, largura: int, altura: int, perspectiva: bool = True, fov: float = 30.0,
             distancia: float = 3.0, meia_altura: float = 0.8):
    """Pixel (x para a direita, y para baixo, origem no canto de cima) do ponto p da cabeça."""
    R = _rot(*angulos)
    q = [sum(R[i][k] * p[k] for k in range(3)) for i in range(3)]
    aspecto = largura / altura
    if perspectiva:
        z = distancia - q[2]  # câmera em (0, 0, distancia) olhando para -Z
        f = 1 / math.tan(math.radians(fov) / 2)
        nx, ny = f / aspecto * q[0] / z, f * q[1] / z
    else:
        nx, ny = q[0] / (meia_altura * aspecto), q[1] / meia_altura
    return ((nx * 0.5 + 0.5) * largura, (1 - (ny * 0.5 + 0.5)) * altura)


def _cabeca_antes(p, o, d) -> bool:
    """O raio o + t·d (t de 0 a 1 chega em p) bate na cabeça antes de chegar em p."""
    a, b, c = RAIOS
    s = (a, b, c)
    A = sum((d[i] / s[i]) ** 2 for i in range(3))
    B = 2 * sum(o[i] * d[i] / s[i] ** 2 for i in range(3))
    C = sum((o[i] / s[i]) ** 2 for i in range(3)) - 1
    disc = B * B - 4 * A * C
    if disc <= 0:
        return False
    t1 = (-B - math.sqrt(disc)) / (2 * A)
    return t1 < 0.999


def _origem(p, angulos, perspectiva: bool, distancia: float):
    """Origem do raio da câmera até p, no espaço da cabeça."""
    R = _rot(*angulos)
    Rt = [[R[j][i] for j in range(3)] for i in range(3)]
    if perspectiva:
        mundo = (0.0, 0.0, distancia)
    else:
        q = [sum(R[i][k] * p[k] for k in range(3)) for i in range(3)]
        mundo = (q[0], q[1], distancia)
    return [sum(Rt[i][k] * mundo[k] for k in range(3)) for i in range(3)]


def visivel(p, angulos, perspectiva: bool = True, distancia: float = 3.0) -> bool:
    """O ponto p não fica atrás da cabeça (raio da câmera até ele, contra o elipsoide)."""
    o = _origem(p, angulos, perspectiva, distancia)
    return not _cabeca_antes(p, o, [p[i] - o[i] for i in range(3)])


def situacao_marco(nome: str, angulos, perspectiva: bool = True, distancia: float = 3.0,
                   amostras: int = 32, folga: float = 1.05) -> str:
    """"inteiro" se o centro e toda a borda do disco do marco (vista da câmera, raio × folga) ficam
    à mostra; "oculto" se nada disso fica; "parcial" no resto. Só os inteiros têm o centroide igual
    à projeção do centro (um marco cortado pela borda da cabeça tem o centroide deslocado)."""
    p = MARCOS[nome][0]
    o = _origem(p, angulos, perspectiva, distancia)
    d = [p[i] - o[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in d))
    w = [v / n for v in d]
    aux = (1.0, 0.0, 0.0) if abs(w[0]) < 0.9 else (0.0, 1.0, 0.0)
    u = [w[1] * aux[2] - w[2] * aux[1], w[2] * aux[0] - w[0] * aux[2], w[0] * aux[1] - w[1] * aux[0]]
    m = math.sqrt(sum(v * v for v in u))
    u = [v / m for v in u]
    v_ = [w[1] * u[2] - w[2] * u[1], w[2] * u[0] - w[0] * u[2], w[0] * u[1] - w[1] * u[0]]
    pontos = [p]
    r = RAIO_MARCO * folga
    for k in range(amostras):
        t = 2 * math.pi * k / amostras
        pontos.append([p[i] + r * (math.cos(t) * u[i] + math.sin(t) * v_[i]) for i in range(3)])
    vis = []
    for q in pontos:
        oq = _origem(q, angulos, perspectiva, distancia)
        vis.append(not _cabeca_antes(q, oq, [q[i] - oq[i] for i in range(3)]))
    if all(vis):
        return "inteiro"
    return "oculto" if not any(vis) else "parcial"
