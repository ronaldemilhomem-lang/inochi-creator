"""P12: poses de alto nível para o corpo de teste (braços, pulsos, dedos, cabeça e pernas).

Todos os ângulos em graus. Lado "L" é o esquerdo da pessoa. As rotações saem em "eixos de
repouso" (ver tools/p12/corpo.py) e entram num dicionário osso → matriz 3×3.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import math

import numpy as np

from corpo import Corpo, eixo_angulo, levar

DEDOS = ("polegar", "indicador", "medio", "anelar", "minimo")


def _dir(c: Corpo, osso_a: str, onde_a: str, osso_b: str, onde_b: str):
    a = (c.cabeca if onde_a == "head" else c.cauda)[c.indice[osso_a]]
    b = (c.cabeca if onde_b == "head" else c.cauda)[c.indice[osso_b]]
    d = b - a
    return d / np.linalg.norm(d)


def palmar(c: Corpo, lado: str):
    w = c.cabeca[c.indice[f"wrist.{lado}"]]
    i = c.cabeca[c.indice[f"finger2-1.{lado}"]] - w
    m = c.cabeca[c.indice[f"finger5-1.{lado}"]] - w
    n = np.cross(i, m)
    n /= np.linalg.norm(n)
    return n if n[1] < 0 else -n


def braco(c: Corpo, rot: dict, lado: str, elev: float, frente: float = 0, cotovelo: float = 0,
          torcao: float = 0, pulso_flex: float = 0, pulso_desvio: float = 0) -> None:
    """Braço por ângulos: elev 0 = caído junto ao corpo, 90 = na horizontal; frente 0 = para o
    lado, 90 = para a frente; cotovelo = flexão a partir do braço esticado (o antebraço vai para
    a frente do braço); torcao gira o antebraço (+ vira a palma para a frente quando o braço está
    caído); pulso_flex dobra a mão para o lado da palma."""
    s = 1 if lado == "L" else -1
    e, f = math.radians(elev), math.radians(frente)
    alvo = np.array([s * math.sin(e) * math.cos(f), -math.cos(e), math.sin(e) * math.sin(f)])
    u0 = _dir(c, f"upperarm01.{lado}", "head", f"upperarm02.{lado}", "tail")
    rot[f"upperarm01.{lado}"] = levar(u0, alvo)
    # cotovelo: no referencial de repouso do braço, o antebraço sai de u0 girado para a frente
    v0 = _dir(c, f"lowerarm01.{lado}", "head", f"lowerarm02.{lado}", "tail")
    ant = np.array([0, 0, 1.0]) - u0[2] * u0
    ant /= np.linalg.norm(ant)
    b = math.radians(cotovelo)
    alvo_ante = math.cos(b) * u0 + math.sin(b) * ant
    rot[f"lowerarm01.{lado}"] = levar(v0, alvo_ante)
    if torcao:
        eixo = _dir(c, f"lowerarm02.{lado}", "head", f"lowerarm02.{lado}", "tail")
        rot[f"lowerarm02.{lado}"] = eixo_angulo(eixo, -s * torcao)
    if pulso_flex or pulso_desvio:
        n = palmar(c, lado)
        h = _dir(c, f"wrist.{lado}", "head", f"finger3-1.{lado}", "head")
        R = np.eye(3)
        if pulso_flex:
            R = eixo_angulo(np.cross(h, n), pulso_flex) @ R
        if pulso_desvio:
            R = eixo_angulo(n, s * pulso_desvio) @ R
        rot[f"wrist.{lado}"] = R


def mao(c: Corpo, rot: dict, lado: str, curva: dict | float = 0, abertura: float = 0) -> None:
    """Dedos: curva 0 = esticado, 1 = fechado (por dedo ou um número só); abertura afasta os
    dedos (graus no indicador e no mínimo, metade no anelar, nada no médio)."""
    if not isinstance(curva, dict):
        curva = {d: float(curva) for d in DEDOS}
    n = palmar(c, lado)
    s = 1 if lado == "L" else -1
    maximos = {"polegar": (35, 45, 55), "indicador": (80, 95, 70), "medio": (80, 100, 70),
               "anelar": (80, 100, 70), "minimo": (80, 95, 70)}
    abre = {"polegar": 0.6, "indicador": -1.0, "medio": 0.0, "anelar": 0.5, "minimo": 1.0}
    for k, d in enumerate(DEDOS):
        q = curva.get(d, 0.0)
        for seg in (1, 2, 3):
            o = f"finger{k + 1}-{seg}.{lado}"
            f0 = c.cauda[c.indice[o]] - c.cabeca[c.indice[o]]
            f0 /= np.linalg.norm(f0)
            if d == "polegar":
                # o polegar dobra em direção ao mínimo, por cima da palma
                alvo = c.cabeca[c.indice[f"finger5-1.{lado}"]] - c.cabeca[c.indice[o]]
                eixo = np.cross(f0, alvo / np.linalg.norm(alvo) + n)
            else:
                eixo = np.cross(f0, n)
            R = eixo_angulo(eixo, q * maximos[d][seg - 1])
            if seg == 1 and abertura:
                R = R @ eixo_angulo(n, s * abre[d] * abertura)
            rot[o] = R


GESTOS = {
    "aberta": dict(curva=0.0, abertura=12),
    "punho": dict(curva=1.0),
    "aponta": dict(curva={"polegar": 0.8, "indicador": 0.0, "medio": 1.0, "anelar": 1.0, "minimo": 1.0}),
    "paz": dict(curva={"polegar": 0.8, "indicador": 0.0, "medio": 0.0, "anelar": 1.0, "minimo": 1.0}, abertura=10),
    "joinha": dict(curva={"polegar": 0.0, "indicador": 1.0, "medio": 1.0, "anelar": 1.0, "minimo": 1.0}),
    "meia": dict(curva=0.5),
    "garra": dict(curva={"polegar": 0.3, "indicador": 0.55, "medio": 0.55, "anelar": 0.55, "minimo": 0.55}, abertura=15),
}


def gesto(c: Corpo, rot: dict, lado: str, nome: str) -> None:
    mao(c, rot, lado, **GESTOS[nome])


def cabeca(c: Corpo, rot: dict, guinada: float = 0, inclina: float = 0, aceno: float = 0) -> None:
    """Cabeça: guinada (+ olha para a esquerda da pessoa), inclinação lateral e aceno (+ para baixo)."""
    rot["neck02"] = eixo_angulo([0, 1, 0], guinada) @ eixo_angulo([0, 0, 1], -inclina) @ eixo_angulo([1, 0, 0], aceno)


def tronco(c: Corpo, rot: dict, giro: float = 0, inclina: float = 0, flexao: float = 0) -> None:
    rot["spine03"] = eixo_angulo([0, 1, 0], giro) @ eixo_angulo([0, 0, 1], -inclina) @ eixo_angulo([1, 0, 0], flexao)


def perna(c: Corpo, rot: dict, lado: str, quadril: float = 0, abre: float = 0, joelho: float = 0) -> None:
    """Perna: quadril = flexão para a frente, abre = abdução, joelho = flexão (para trás)."""
    s = 1 if lado == "L" else -1
    rot[f"upperleg01.{lado}"] = eixo_angulo([1, 0, 0], -quadril) @ eixo_angulo([0, 0, 1], s * abre)
    rot[f"lowerleg01.{lado}"] = eixo_angulo([1, 0, 0], joelho)
