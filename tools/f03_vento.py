#!/usr/bin/env python3
"""F03 (rascunho): vento e gravidade — no editor, no runtime estendido e no vídeo, com as
limitações do arquivo do Inochi2D comum explícitas.

Decidido na P09 (item 6): no passo fixo do runtime estendido, a gravidade vira um **vetor** e o
vento uma **aceleração** dentro do `eval`. Este rascunho é a referência em Python dessa conta:

- pêndulo do Inochi2D (mesma equação, mesmo amortecimento) com aceleração total a = g + vento;
  θ'' = (a · t) / L − ζ·2√(|g|/L)·θ', com t = (−cos θ, −sin θ) a direção do movimento do bob;
- passo fixo de 1/240 s com a âncora em reta dentro do quadro e a saída avançada até o fim do
  quadro (o modelo de tempo da P09);
- **rajada determinística**: soma de três senos com fases tiradas de uma semente. Depende só do
  tempo, então o vídeo exportado (relógio fixo) e o ao vivo (FPS qualquer) veem o mesmo vento;
- `plano_inp`: o que sai num arquivo do Inochi2D comum. A intensidade da gravidade sai exata (a
  gravidade do boneco); a direção diferente de "para baixo" e o vento não existem lá e viram
  **perda declarada**.

Sem vento e com a gravidade para baixo, a conta é a do Inochi2D: o CI confere contra a réplica
bit a bit da P09 em passo fixo (`docs/f03/referencia_fixo.json`).

Uso: python tools/f03_vento.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import f02_predefinicoes as f2  # noqa: E402

PASSO = 1 / 240
G = 9.8 * 1000
REFERENCIA = ROOT / "docs/f03/referencia_fixo.json"


@dataclass
class Ambiente:
    gravidade: float = 1.0          # escala da gravidade (1 = a do boneco)
    direcao_graus: float = 0.0      # 0 = para baixo; positivo gira para a direita da tela
    vento: tuple = (0.0, 0.0)       # aceleração constante, em g (x para a direita, y para baixo)
    rajada: float = 0.0             # amplitude da rajada, em g, somada no x
    semente: int = 0

    def g(self):
        a = math.radians(self.direcao_graus)
        return (G * self.gravidade * math.sin(a), G * self.gravidade * math.cos(a))

    def aceleracao(self, t: float):
        gx, gy = self.g()
        wx, wy = self.vento[0] * G, self.vento[1] * G
        if self.rajada:
            wx += self.rajada * G * rajada(t, self.semente)
        return gx + wx, gy + wy


def rajada(t: float, semente: int) -> float:
    """Ruído suave em [-1, 1], só função do tempo e da semente."""
    rnd = random.Random(semente)
    comps = [(rnd.uniform(0.15, 0.4), rnd.uniform(0, 2 * math.pi)),
             (rnd.uniform(0.5, 0.9), rnd.uniform(0, 2 * math.pi)),
             (rnd.uniform(1.0, 1.6), rnd.uniform(0, 2 * math.pi))]
    pesos = (0.5, 0.3, 0.2)
    return sum(w * math.sin(2 * math.pi * f * t + p) for w, (f, p) in zip(pesos, comps))


class Pendulo:
    """O pêndulo do Inochi2D com aceleração vetorial. Estado: ângulo e velocidade angular."""

    def __init__(self, comprimento: float, zeta: float, amb: Ambiente, ancora=(0.0, 0.0)):
        self.L, self.zeta, self.amb = comprimento, zeta, amb
        self.ancora = ancora
        self.th, self.w, self.t = 0.0, 0.0, 0.0
        self.bob = (ancora[0], ancora[1] + comprimento)

    def _dd(self, th, w, t):
        ax, ay = self.amb.aceleracao(t)
        g_mod = G * self.amb.gravidade
        crit = 2 * math.sqrt(abs(g_mod) / self.L) if g_mod else 2 * math.sqrt(math.hypot(ax, ay) / self.L)
        return (ax * -math.cos(th) + ay * -math.sin(th)) / self.L - w * self.zeta * crit

    def tick(self, h: float):
        dx, dy = self.bob[0] - self.ancora[0], self.bob[1] - self.ancora[1]
        th = math.atan2(-dx, dy)
        w, t = self.w, self.t
        k1 = (w, self._dd(th, w, t))
        k2 = (w + h * k1[1] / 2, self._dd(th + h * k1[0] / 2, w + h * k1[1] / 2, t + h / 2))
        k3 = (w + h * k2[1] / 2, self._dd(th + h * k2[0] / 2, w + h * k2[1] / 2, t + h / 2))
        k4 = (w + h * k3[1], self._dd(th + h * k3[0], w + h * k3[1], t + h))
        th += h * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]) / 6
        self.w = w + h * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]) / 6
        self.t = t + h
        self.th = th
        self.bob = (self.ancora[0] - math.sin(th) * self.L, self.ancora[1] + math.cos(th) * self.L)

    def copia(self):
        c = Pendulo(self.L, self.zeta, self.amb, self.ancora)
        c.th, c.w, c.t, c.bob = self.th, self.w, self.t, self.bob
        return c


def passo_fixo(p: Pendulo, quadros, passo: float = PASSO):
    """quadros: [(t, ax, ay)]. Saída (x, y) do bob por quadro, como `passoFixo` da P09."""
    out, acc = [], 0.0
    for i, (t, x, y) in enumerate(quadros):
        if i == 0:
            p.ancora = (x, y)
            out.append(p.bob)
            continue
        t0, x0, y0 = quadros[i - 1]
        dq = min(t - t0, 10.0)
        acc += dq
        while acc >= passo:
            u = min(1.0, (dq - (acc - passo)) / dq) if dq > 0 else 1.0
            p.ancora = (x0 + (x - x0) * u, y0 + (y - y0) * u)
            p.tick(passo)
            acc -= passo
        if acc > 1e-12:
            c = p.copia()
            c.ancora = (x, y)
            c.tick(acc)
            out.append(c.bob)
        else:
            p.ancora = (x, y)
            out.append(p.bob)
    return out


def angulo(bob, ancora=(0.0, 0.0)) -> float:
    """Graus; 0 = pendurado para baixo, positivo = bob para a esquerda da tela (sentido do SDK)."""
    return math.degrees(math.atan2(-(bob[0] - ancora[0]), bob[1] - ancora[1]))


def assentar(comprimento: float, zeta: float, amb: Ambiente, segundos: float = 6.0) -> float:
    p = Pendulo(comprimento, zeta, amb)
    n = int(segundos / PASSO)
    for _ in range(n):
        p.tick(PASSO)
    return angulo(p.bob)


def quadros(fps: float, segundos: float, cenario: str = "parado"):
    out = []
    for i in range(int(segundos * fps) + 1):
        t = i / fps
        x = 60 * math.sin(2 * math.pi * 0.5 * t) if cenario == "balanco" else 0.0
        out.append((t, x, 0.0))
    return out


def plano_inp(amb: Ambiente) -> dict:
    """O que sai no arquivo do Inochi2D comum: perdas sempre declaradas."""
    perdas = []
    if abs(amb.direcao_graus) > 1e-9:
        perdas.append(f"gravidade inclinada {amb.direcao_graus:g}°: o Inochi2D só tem gravidade para baixo; "
                      "sai para baixo com a mesma intensidade")
    if any(abs(v) > 1e-12 for v in amb.vento) or amb.rajada:
        perdas.append("vento e rajada não existem no Inochi2D comum; saem sem vento")
    return {"puppet.physics.gravity": 9.8 * amb.gravidade, "perdas": perdas, "exato": not perdas}


def conferir() -> list[str]:
    erros = []
    # 1) sem vento, gravidade para baixo: igual à réplica da P09 em passo fixo
    ref = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    p = Pendulo(ref["config"]["comprimento"], ref["config"]["amort_angulo"], Ambiente())
    q = [tuple(x) for x in ref["quadros"]]
    out = passo_fixo(p, q)
    pior = max(abs(angulo(a, (qq[1], qq[2])) - angulo(b, (qq[1], qq[2]))) for a, b, qq in zip(out, ref["saida"], q))
    if pior > 0.01:
        erros.append(f"difere da réplica da P09 em {pior:.4f}°")
    # 2) gravidade inclinada e vento: assenta no ângulo certo
    for amb, esperado in ((Ambiente(direcao_graus=30), -30.0), (Ambiente(vento=(0.2, 0.0)), -math.degrees(math.atan(0.2))),
                          (Ambiente(direcao_graus=-15, vento=(-0.1, 0.0)), None)):
        a = assentar(150, 0.5, amb)
        if esperado is None:
            ax, ay = amb.aceleracao(0)
            esperado = math.degrees(math.atan2(-ax, ay))
        if abs(a - esperado) > 0.05:
            erros.append(f"{amb}: assentou em {a:.2f}°, esperado {esperado:.2f}°")
    # 3) rajada: vídeo (60 FPS fixo) e ao vivo (30 e 144 FPS) iguais nos mesmos instantes
    amb = Ambiente(rajada=0.3, semente=7)
    base = {round(t, 6): b for (t, _, _), b in zip(quadros(60, 8), passo_fixo(Pendulo(200, 0.35, amb), quadros(60, 8)))}
    for fps in (30, 144):
        qs = quadros(fps, 8)
        o = passo_fixo(Pendulo(200, 0.35, amb), qs)
        d = max((abs(angulo(b) - angulo(base[round(t, 6)])) for (t, _, _), b in zip(qs, o) if round(t, 6) in base), default=0)
        if d > 0.05:
            erros.append(f"rajada: {fps} FPS difere do vídeo em {d:.3f}°")
    # 4) predefinições de pêndulo da F02 com rajada forte: nada diverge (a mola fica para o D)
    amb = Ambiente(rajada=0.5, vento=(0.2, 0.0), semente=3)
    for cat in f2.PREDEFINICOES:
        cfg = f2.no(cat, 400)
        if cfg["model_type"] != "pendulum":
            continue
        o = passo_fixo(Pendulo(cfg["length"], cfg["angle_damping"], amb), quadros(60, 10, "balanco"))
        pior = max(abs(angulo(b, (x, y))) for b, (_, x, y) in zip(o, quadros(60, 10, "balanco")))
        if not math.isfinite(pior) or pior > 90:
            erros.append(f"{cat}: com rajada forte chegou a {pior:.0f}°")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"f03": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
