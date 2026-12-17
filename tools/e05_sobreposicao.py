#!/usr/bin/env python3
"""E05 (rascunho): sobrepor a referência 3D ao desenho 2D — escala, opacidade, projeção e
alinhamento.

L04: comparar o alinhamento por pontos anatômicos com os controles manuais de escala, posição e
rotação; mínimos quadrados como candidato; erro medido em casos com resolução fixa, meta inicial
de 3 px.

- `alinhar(origem, destino)`: semelhança 2D (escala, rotação, deslocamento) por mínimos
  quadrados (Umeyama), dos marcos da referência projetados (E04) para os pontos do desenho
  (clicados pelo usuário ou vindos das camadas da D01). Com `robusto=True`, um ponto que fica
  que o consenso dos outros não explica (cada par propõe um encaixe; fica o que mais pontos
  aceitam a até 10 px) sai e é **listado**, nunca some calado. Menos de 2 pontos, ou pontos todos no mesmo lugar, é erro.
- `Ajuste`: os controles manuais (escala, rotação, deslocamento, opacidade), com faixa; o
  automático só preenche os mesmos controles, e o usuário mexe por cima.
- `misturar`: a cor da referência por cima do desenho com a opacidade escolhida.
- Projeção: o desenho 2D é plano, então a sobreposição usa a ortográfica da E04. A função
  `diferenca_perspectiva` mede quanto a perspectiva da P10 (fov 30°) desloca os marcos em relação
  à ortográfica, para a interface avisar quando a diferença passa da meta.

Uso: python tools/e05_sobreposicao.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import e02_manequins as e2  # noqa: E402
import e03_controles as e3  # noqa: E402
import e04_guias as e4  # noqa: E402

META_PX = 3.0
LIMIAR_PX = 10.0  # resíduo acima disso, num par que explica os outros, é ponto errado
FAIXAS = {"escala": (0.05, 20.0), "rotacao": (-180.0, 180.0), "opacidade": (0.0, 1.0)}
MARCOS_ROSTO = ["olho_e", "olho_d", "nariz", "boca", "queixo", "topo", "orelha_e", "orelha_d"]


@dataclass
class Ajuste:
    escala: float = 1.0
    rotacao: float = 0.0  # graus, sentido horário na tela (y para baixo)
    dx: float = 0.0
    dy: float = 0.0
    opacidade: float = 0.5
    avisos: list = field(default_factory=list)

    def validar(self) -> "Ajuste":
        for k, (lo, hi) in FAIXAS.items():
            v = getattr(self, k)
            if not math.isfinite(v):
                raise ValueError(f"{k} não é número")
            if not lo <= v <= hi:
                setattr(self, k, min(hi, max(lo, v)))
                self.avisos.append(f"{k} {v:g} preso em {getattr(self, k):g}")
        if not (math.isfinite(self.dx) and math.isfinite(self.dy)):
            raise ValueError("deslocamento não é número")
        return self

    def aplicar(self, p):
        a = math.radians(self.rotacao)
        c, s = math.cos(a), math.sin(a)
        return (self.escala * (c * p[0] - s * p[1]) + self.dx, self.escala * (s * p[0] + c * p[1]) + self.dy)

    def inverso(self, q):
        a = math.radians(self.rotacao)
        c, s = math.cos(a), math.sin(a)
        x, y = (q[0] - self.dx) / self.escala, (q[1] - self.dy) / self.escala
        return (c * x + s * y, -s * x + c * y)


def _umeyama(o, d) -> Ajuste:
    n = len(o)
    mo = (sum(p[0] for p in o) / n, sum(p[1] for p in o) / n)
    md = (sum(p[0] for p in d) / n, sum(p[1] for p in d) / n)
    a = b = var = 0.0
    for p, q in zip(o, d):
        px, py = p[0] - mo[0], p[1] - mo[1]
        qx, qy = q[0] - md[0], q[1] - md[1]
        a += px * qx + py * qy
        b += px * qy - py * qx
        var += px * px + py * py
    if var < 1e-12:
        raise ValueError("pontos da referência todos no mesmo lugar")
    ang = math.atan2(b, a)
    esc = math.hypot(a, b) / var
    c, s = math.cos(ang), math.sin(ang)
    return Ajuste(escala=esc, rotacao=math.degrees(ang),
                  dx=md[0] - esc * (c * mo[0] - s * mo[1]), dy=md[1] - esc * (s * mo[0] + c * mo[1]))


def alinhar(origem: dict, destino: dict, robusto: bool = True, opacidade: float = 0.5) -> tuple[Ajuste, dict]:
    """origem e destino: {marco: (x, y)}. Usa só os marcos dos dois lados."""
    nomes = sorted(set(origem) & set(destino))
    if len(nomes) < 2:
        raise ValueError(f"precisa de 2 pontos em comum, tem {len(nomes)}")
    usados, fora = list(nomes), []
    aj = _umeyama([origem[n] for n in usados], [destino[n] for n in usados])
    if robusto and len(usados) > 3:
        # consenso: cada par de pontos propõe um encaixe; fica o que mais pontos explicam (até
        # LIMIAR_PX), e o encaixe final usa só esses. O que sai é listado.
        melhor = None
        for i, a in enumerate(nomes):
            for b in nomes[i + 1:]:
                try:
                    t = _umeyama([origem[a], origem[b]], [destino[a], destino[b]])
                except ValueError:
                    continue
                res = {n: math.dist(t.aplicar(origem[n]), destino[n]) for n in nomes}
                bons = [n for n in nomes if res[n] <= LIMIAR_PX]
                chave = (len(bons), -sum(res[n] for n in bons))
                if melhor is None or chave > melhor[0]:
                    melhor = (chave, bons)
        if melhor and len(melhor[1]) >= 3 and len(melhor[1]) < len(nomes):
            usados = melhor[1]
            fora = [n for n in nomes if n not in usados]
            aj = _umeyama([origem[k] for k in usados], [destino[k] for k in usados])
    aj.opacidade = opacidade
    aj.validar()
    res = {n: math.dist(aj.aplicar(origem[n]), destino[n]) for n in nomes}
    return aj, {"usados": usados, "fora": fora, "residuo_px": res,
                "erro_max_px": max(res[n] for n in usados), "faltando": sorted(set(origem) ^ set(destino))}


def misturar(fundo, frente, opacidade: float):
    """RGB(A) 0–255: a referência (frente) por cima do desenho (fundo). Alfa da frente conta."""
    af = (frente[3] / 255 if len(frente) > 3 else 1.0) * opacidade
    return tuple(round(frente[i] * af + fundo[i] * (1 - af)) for i in range(3))


def marcos_2d(medidas: dict, cab=(0, 0, 0), crp=(0, 0, 0), largura=1024, altura=1024, nomes=MARCOS_ROSTO):
    est = e3.novo()
    for e, v in zip(e3.EIXOS, cab):
        e3.definir(est, "cabeca", e, v)
    for e, v in zip(e3.EIXOS, crp):
        e3.definir(est, "corpo", e, v)
    cena = e4.Cena(medidas, est, largura, altura, "rosto")
    out = {}
    for n in nomes:
        px, vis = e4.marco_na_tela(cena, n)
        if vis:
            out[n] = px
    return out, cena


def diferenca_perspectiva(medidas: dict, cab=(0, 0, 0), largura=1024) -> float:
    """Maior deslocamento (px) entre a ortográfica da E04 e a perspectiva da P10 (câmera a 3
    alturas de cabeça), com a mesma escala no centro da cabeça."""
    orto, cena = marcos_2d(medidas, cab, largura=largura, altura=largura)
    dist = 3 * cena.H
    pior = 0.0
    for n, (ox, oy) in orto.items():
        p = cena.no_mundo_cabeca(cena.marcos[n])
        rel = (p[0], p[1] - cena.alvo_y, p[2] - cena.centro_cab[2])
        k = dist / (dist - rel[2])
        q = (largura / 2 + rel[0] * k * cena.escala, largura / 2 - rel[1] * k * cena.escala)
        pior = max(pior, math.dist(q, (ox, oy)))
    return pior


# ---------------------------------------------------------------- casos medidos

def casos(semente: int = 5) -> list[dict]:
    """Desenhos sintéticos com resposta conhecida: os marcos da referência numa pose, levados por
    uma semelhança conhecida, com ruído de clique (σ 1,5 px) e, em alguns, um ponto errado."""
    rnd = random.Random(semente)
    out = []
    for nome, md in e2.PREDEFINICOES.items():
        for cab in [(0, 0, 0), (25, 0, 0), (-15, 10, 8), (0, -15, -12)]:
            for erro in (False, True):
                o, _ = marcos_2d(md, cab)
                certo = Ajuste(escala=rnd.uniform(0.6, 1.6), rotacao=rnd.uniform(-20, 20),
                               dx=rnd.uniform(-150, 150), dy=rnd.uniform(-150, 150))
                d = {n: tuple(v + rnd.gauss(0, 1.5) for v in certo.aplicar(p)) for n, p in o.items()}
                if erro:
                    n = rnd.choice(sorted(d))
                    d[n] = (d[n][0] + rnd.choice((-1, 1)) * rnd.uniform(40, 90), d[n][1] + rnd.uniform(-60, 60))
                out.append({"manequim": nome, "cabeca": cab, "ponto_errado": erro, "origem": o, "destino": d,
                            "certo": certo})
    return out


def medir() -> dict:
    """Erro do alinhamento até a resposta certa, nos pontos da referência (px, imagem de 1024)."""
    res = {"simples": [], "robusto": [], "pontos_tirados_certos": 0, "pontos_errados": 0}
    for c in casos():
        for modo in ("simples", "robusto"):
            aj, rel = alinhar(c["origem"], c["destino"], robusto=(modo == "robusto"))
            erro = max(math.dist(aj.aplicar(p), c["certo"].aplicar(p)) for p in c["origem"].values())
            res[modo].append(erro)
            if modo == "robusto" and c["ponto_errado"]:
                res["pontos_errados"] += 1
                bom = {n: p for n, p in c["destino"].items()
                       if math.dist(p, c["certo"].aplicar(c["origem"][n])) < 10}
                res["pontos_tirados_certos"] += set(rel["fora"]) == set(c["destino"]) - set(bom)
    resumo = {m: {"casos": len(v), "mediana_px": round(statistics.median(v), 2), "pior_px": round(max(v), 2),
                  "acima_da_meta": sum(e > META_PX for e in v)} for m, v in res.items() if isinstance(v, list)}
    resumo["ponto_errado_detectado"] = f"{res['pontos_tirados_certos']}/{res['pontos_errados']}"
    resumo["perspectiva_vs_orto_px"] = {n: round(diferenca_perspectiva(md, (30, 0, 0)), 1)
                                        for n, md in e2.PREDEFINICOES.items()}
    return resumo


def main(argv: list[str] | None = None) -> int:
    r = medir()
    # régua do rascunho: mediana dentro da meta, pior caso até 2× a meta (o ruído de clique de
    # 1,5 px com 5 a 8 pontos ainda passa um pouco), e todo ponto errado achado
    rb = r["robusto"]
    achados, total = map(int, r["ponto_errado_detectado"].split("/"))
    ok = rb["mediana_px"] <= META_PX and rb["pior_px"] <= 2 * META_PX and achados == total
    print(json.dumps({"e05": "ok" if ok else "falhou", **r}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
