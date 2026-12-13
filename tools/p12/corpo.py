"""P12: corpo de teste com pose conhecida (malha base, esqueleto e pesos do MakeHuman, CC0).

Lê os três arquivos do MakeHuman (base.obj, default.mhskel e default_weights.mhw), monta a malha
do corpo com cores de roupa e pele, põe o esqueleto em pose e devolve:

- as matrizes de pele de cada osso para o rasterizador em D (tools/p12/p12_cena.d);
- os pontos verdadeiros de cada quadro no espaço da câmera (articulações e alguns vértices da
  pele), na numeração dos 33 pontos do Pose Landmarker e dos 21 de cada mão do Hand Landmarker.

Rotações em "eixos de repouso": a rotação de cada osso é dada nos eixos do mundo na pose de
repouso e gira em torno da cabeça do osso; o osso filho herda a rotação do pai. Unidades em
metros; o corpo olha para +z e a câmera, na origem, olha para −z (o lado esquerdo da pessoa fica
à direita da imagem, como numa webcam sem espelho).

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np

ESCALA = 0.1  # o MakeHuman usa decímetros

# --- pontos verdadeiros -------------------------------------------------------------------
# Pose Landmarker: índice -> ("osso", "head"|"tail") ou ("v", vértice da pele); "L" é o lado
# esquerdo da pessoa, como no MediaPipe (LEFT_SHOULDER = 11 etc.).
POSE_JUNTAS = {
    11: ("upperarm01.L", "head"), 12: ("upperarm01.R", "head"),
    13: ("lowerarm01.L", "head"), 14: ("lowerarm01.R", "head"),
    15: ("wrist.L", "head"), 16: ("wrist.R", "head"),
    17: ("finger5-1.L", "head"), 18: ("finger5-1.R", "head"),
    19: ("finger2-1.L", "head"), 20: ("finger2-1.R", "head"),
    21: ("finger1-2.L", "head"), 22: ("finger1-2.R", "head"),
    23: ("upperleg01.L", "head"), 24: ("upperleg01.R", "head"),
    25: ("lowerleg01.L", "head"), 26: ("lowerleg01.R", "head"),
    27: ("foot.L", "head"), 28: ("foot.R", "head"),
    2: ("eye.L", "head"), 5: ("eye.R", "head"),
}
NOMES_POSE = {0: "nariz", 2: "olho_e", 5: "olho_d", 7: "orelha_e", 8: "orelha_d", 11: "ombro_e", 12: "ombro_d",
              13: "cotovelo_e", 14: "cotovelo_d", 15: "pulso_e", 16: "pulso_d", 17: "mindinho_e", 18: "mindinho_d",
              19: "indicador_e", 20: "indicador_d", 21: "polegar_e", 22: "polegar_d", 23: "quadril_e", 24: "quadril_d",
              25: "joelho_e", 26: "joelho_d", 27: "tornozelo_e", 28: "tornozelo_d", 29: "calcanhar_e", 30: "calcanhar_d",
              31: "pe_e", 32: "pe_d"}

# Hand Landmarker: 0 pulso; polegar 1–4; indicador 5–8; médio 9–12; anelar 13–16; mínimo 17–20.
# finger1 do MakeHuman é o polegar, finger2 o indicador … finger5 o mínimo.
def juntas_mao(lado: str) -> dict[int, tuple[str, str]]:
    j = {0: (f"wrist.{lado}", "head")}
    for d in range(5):
        base = 1 + 4 * d
        j[base] = (f"finger{d + 1}-1.{lado}", "head")
        j[base + 1] = (f"finger{d + 1}-2.{lado}", "head")
        j[base + 2] = (f"finger{d + 1}-3.{lado}", "head")
        j[base + 3] = (f"finger{d + 1}-3.{lado}", "tail")
    return j


def _ler_obj(caminho: Path):
    v, faces = [], []
    grupo = None
    with open(caminho, encoding="utf-8") as f:
        for ln in f:
            if ln.startswith("v "):
                v.append([float(x) for x in ln.split()[1:4]])
            elif ln.startswith("g "):
                grupo = ln.split()[1]
            elif ln.startswith("f ") and grupo == "body":
                faces.append([int(t.split("/")[0]) - 1 for t in ln.split()[1:]])
    return np.asarray(v, dtype=np.float64), faces


class Corpo:
    def __init__(self, pasta_mh: Path):
        pasta_mh = Path(pasta_mh)
        v, faces = _ler_obj(pasta_mh / "data/3dobjs/base.obj")
        esq = json.loads((pasta_mh / "data/rigs/default.mhskel").read_text(encoding="utf-8"))
        pesos = json.loads((pasta_mh / "data/rigs/default_weights.mhw").read_text(encoding="utf-8"))["weights"]
        self.nv = 1 + max(i for f in faces for i in f)
        self.v_repouso = v[: self.nv] * ESCALA
        tris = []
        for f in faces:
            for k in range(1, len(f) - 1):
                tris.append((f[0], f[k], f[k + 1]))
        self.tris = np.asarray(tris, dtype=np.uint32)
        juntas = {k: v[idx].mean(axis=0) * ESCALA for k, idx in esq["joints"].items()}
        # ossos em ordem de pai antes do filho
        ossos = esq["bones"]
        ordem: list[str] = []
        restantes = dict(ossos)
        while restantes:
            for nome, b in sorted(restantes.items()):
                if b["parent"] is None or b["parent"] in ordem:
                    ordem.append(nome)
                    del restantes[nome]
                    break
            else:
                raise ValueError("esqueleto com ciclo")
        self.ossos = ordem
        self.indice = {n: i for i, n in enumerate(ordem)}
        self.pai = np.array([self.indice[ossos[n]["parent"]] if ossos[n]["parent"] else -1 for n in ordem])
        self.cabeca = np.array([juntas[ossos[n]["head"]] for n in ordem])
        self.cauda = np.array([juntas[ossos[n]["tail"]] for n in ordem])
        # pesos por vértice (todos os ossos, normalizados)
        por_v: list[list[tuple[int, float]]] = [[] for _ in range(self.nv)]
        for nome, lista in pesos.items():
            if nome not in self.indice:
                continue
            for i, w in lista:
                if i < self.nv and w > 0:
                    por_v[i].append((self.indice[nome], float(w)))
        ofs, idx, val = [0], [], []
        for lst in por_v:
            s = sum(w for _, w in lst) or 1.0
            for b, w in lst:
                idx.append(b)
                val.append(w / s)
            ofs.append(len(idx))
        self.wofs = np.asarray(ofs, dtype=np.uint32)
        self.widx = np.asarray(idx, dtype=np.uint32)
        self.wval = np.asarray(val, dtype=np.float32)
        # osso dominante de cada vértice (para as cores)
        self.dominante = np.array([max(lst, key=lambda t: t[1])[0] if lst else 0 for lst in por_v])
        self.normais = self._normais(self.v_repouso)
        self.cores = self._cores()
        self.vert = self._vertices_marcos()

    # ---------------------------------------------------------------------------------------
    def _normais(self, p):
        n = np.zeros_like(p)
        a, b, c = p[self.tris[:, 0]], p[self.tris[:, 1]], p[self.tris[:, 2]]
        fn = np.cross(b - a, c - a)
        for k in range(3):
            np.add.at(n, self.tris[:, k], fn)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        return n

    def _cores(self):
        pele = np.array([214, 168, 138.0])
        camisa = np.array([46, 104, 150.0])
        calca = np.array([52, 54, 70.0])
        sapato = np.array([34, 30, 30.0])
        cabelo = np.array([48, 34, 28.0])
        labio = np.array([176, 98, 96.0])
        cor = np.tile(pele, (self.nv, 1))
        nomes = [self.ossos[i] for i in self.dominante]
        for i, n in enumerate(nomes):
            if n.startswith(("spine", "clavicle", "shoulder", "breast", "upperarm01", "root", "special01")) or n == "upperarm02.L" or n == "upperarm02.R":
                cor[i] = camisa
            elif n.startswith(("pelvis", "upperleg", "lowerleg")):
                cor[i] = calca
            elif n.startswith(("foot", "toe")):
                cor[i] = sapato
            elif n.startswith(("oris", "levator06", "risorius03")):
                cor[i] = labio if n.startswith("oris") else cor[i]
        p = self.v_repouso
        cab = self.cabeca[self.indice["head"]]
        olhos = [self.cabeca[self.indice["eye.L"]], self.cabeca[self.indice["eye.R"]]]
        cabeca_v = np.array([n in ("head",) or n.startswith(("temporalis", "special03", "special04", "special05", "special06", "oculi", "orbicularis", "eye")) for n in nomes])
        # cabelo: alto da cabeça e nuca
        topo = cab[1] + 0.105
        nuca = (p[:, 2] < cab[2] - 0.02) & (p[:, 1] > cab[1] - 0.01)
        cabelo_m = cabeca_v & ((p[:, 1] > topo) | nuca)
        cor[cabelo_m] = cabelo
        # sobrancelhas e contorno escuro dos olhos (a malha base não tem os globos)
        for o in olhos:
            d = np.linalg.norm(p - o, axis=1)
            cor[(d < 0.016) & (p[:, 2] > o[2] - 0.01)] = np.array([60, 44, 40.0])
            sob = (np.abs(p[:, 0] - o[0]) < 0.022) & (p[:, 1] > o[1] + 0.012) & (p[:, 1] < o[1] + 0.02) & (p[:, 2] > o[2] - 0.005)
            cor[sob & cabeca_v] = cabelo
        return cor

    def _vertices_marcos(self):
        """Vértices da pele usados como pontos verdadeiros que não são articulações."""
        p = self.v_repouso
        frente = p[:, 2]
        cab = self.cabeca[self.indice["head"]]
        perto = np.linalg.norm(p[:, [0, 1]] - cab[[0, 1]] - np.array([0, 0.03]), axis=1) < 0.08
        nariz = int(np.argmax(np.where(perto & (np.abs(p[:, 0]) < 0.004), frente, -9)))
        res = {"nariz": nariz}
        for lado, s in (("L", 1), ("R", -1)):
            # orelha: vértice mais para fora na altura dos olhos
            olho = self.cabeca[self.indice[f"eye.{lado}"]]
            faixa = (np.abs(p[:, 1] - olho[1]) < 0.01) & (np.abs(p[:, 2] - cab[2]) < 0.05) & (np.abs(p[:, 0]) < 0.1)
            res[f"orelha.{lado}"] = int(np.argmax(np.where(faixa, s * p[:, 0], -9)))
            pe = self.cabeca[self.indice[f"foot.{lado}"]]
            mao = np.abs(p[:, 0] - pe[0]) < 0.05
            res[f"calcanhar.{lado}"] = int(np.argmin(np.where(mao & (p[:, 1] < pe[1] + 0.02), p[:, 2], 9)))
            res[f"ponta_pe.{lado}"] = int(np.argmax(np.where(mao & (p[:, 1] < pe[1]), p[:, 2], -9)))
        return res

    # --- arquivo para o rasterizador ---------------------------------------------------------
    def gravar_bin(self, caminho: Path) -> None:
        with open(caminho, "wb") as f:
            f.write(b"IVTC" + struct.pack("<4I", self.nv, len(self.tris), len(self.ossos), len(self.widx)))
            f.write(self.v_repouso.astype("<f4").tobytes())
            f.write(self.normais.astype("<f4").tobytes())
            f.write(self.cores.astype("<f4").tobytes())
            f.write(self.wofs.astype("<u4").tobytes())
            f.write(self.widx.astype("<u4").tobytes())
            f.write(self.wval.astype("<f4").tobytes())
            f.write(self.tris.astype("<u4").tobytes())

    # --- pose ---------------------------------------------------------------------------------
    def globais(self, rot: dict[str, np.ndarray], R_corpo: np.ndarray, t_corpo: np.ndarray):
        """Matrizes 4×4 globais (repouso → câmera) de cada osso, já com a cabeça do osso na origem
        local: G_b leva um ponto em coordenadas "relativas à cabeça" para a câmera."""
        nb = len(self.ossos)
        G = np.zeros((nb, 4, 4))
        piv = self.cabeca[self.indice["root"]]
        for b in range(nb):
            M = np.eye(4)
            M[:3, :3] = rot.get(self.ossos[b], np.eye(3))
            p = self.pai[b]
            if p < 0:
                W = np.eye(4)
                W[:3, :3] = R_corpo
                W[:3, 3] = R_corpo @ (self.cabeca[b] - piv) + t_corpo
                G[b] = W @ M
            else:
                T = np.eye(4)
                T[:3, 3] = self.cabeca[b] - self.cabeca[p]
                G[b] = G[p] @ T @ M
        return G

    def matrizes_pele(self, G):
        S = G.copy()
        for b in range(len(self.ossos)):
            T = np.eye(4)
            T[:3, 3] = -self.cabeca[b]
            S[b] = G[b] @ T
        return S[:, :3, :]

    def ponto_osso(self, G, osso: str, onde: str):
        b = self.indice[osso]
        q = (self.cabeca if onde == "head" else self.cauda)[b] - self.cabeca[b]
        return G[b, :3, :3] @ q + G[b, :3, 3]

    def vertice(self, S, i: int):
        a, b = self.wofs[i], self.wofs[i + 1]
        p = np.append(self.v_repouso[i], 1.0)
        return sum(float(self.wval[e]) * (S[self.widx[e]] @ p) for e in range(a, b))

    def marcos(self, G):
        """Pontos verdadeiros no espaço da câmera: 33 do corpo (NaN onde não há equivalente) e
        21 de cada mão."""
        S = self.matrizes_pele(G)
        pose = np.full((33, 3), np.nan)
        for k, (o, onde) in POSE_JUNTAS.items():
            pose[k] = self.ponto_osso(G, o, onde)
        pose[0] = self.vertice(S, self.vert["nariz"])
        pose[7] = self.vertice(S, self.vert["orelha.L"])
        pose[8] = self.vertice(S, self.vert["orelha.R"])
        pose[29] = self.vertice(S, self.vert["calcanhar.L"])
        pose[30] = self.vertice(S, self.vert["calcanhar.R"])
        pose[31] = self.vertice(S, self.vert["ponta_pe.L"])
        pose[32] = self.vertice(S, self.vert["ponta_pe.R"])
        maos = {}
        for lado in ("L", "R"):
            m = np.zeros((21, 3))
            for k, (o, onde) in juntas_mao(lado).items():
                m[k] = self.ponto_osso(G, o, onde)
            maos[lado] = m
        return pose, maos


# --- utilidades de rotação ------------------------------------------------------------------
def eixo_angulo(eixo, graus: float) -> np.ndarray:
    e = np.asarray(eixo, dtype=float)
    e = e / np.linalg.norm(e)
    a = math.radians(graus)
    K = np.array([[0, -e[2], e[1]], [e[2], 0, -e[0]], [-e[1], e[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def levar(de, para) -> np.ndarray:
    """Menor rotação que leva a direção `de` à direção `para`."""
    a = np.asarray(de, float) / np.linalg.norm(de)
    b = np.asarray(para, float) / np.linalg.norm(para)
    c = np.cross(a, b)
    s = np.linalg.norm(c)
    d = float(np.dot(a, b))
    if s < 1e-9:
        if d > 0:
            return np.eye(3)
        ortho = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
        return eixo_angulo(ortho, 180)
    return eixo_angulo(c, math.degrees(math.atan2(s, d)))


def rot_corpo(guinada: float = 0, inclinacao: float = 0, flexao: float = 0) -> np.ndarray:
    """Rotação do corpo inteiro: guinada (+ vira o rosto para a esquerda da pessoa), inclinação
    lateral (+ tomba para a esquerda da pessoa) e flexão para a frente (+)."""
    return eixo_angulo([0, 1, 0], guinada) @ eixo_angulo([0, 0, 1], -inclinacao) @ eixo_angulo([1, 0, 0], flexao)
