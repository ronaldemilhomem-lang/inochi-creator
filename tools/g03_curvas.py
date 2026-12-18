#!/usr/bin/env python3
"""G03 (rascunho): curvas — linear, constante e Bézier; tangentes e limites.

A P08 decidiu o modelo (`tools/p08/ivt_curvas.d`): tempo em tiques, interpolação por trecho
(constante, linear, Bézier no tempo) e alças em quatro modos (automática, limitada — o padrão —,
alinhada e livre). Este rascunho é o mesmo modelo em Python, conferido contra o protótipo em D
(`docs/g03/referencia_p08.json`), e acrescenta o que a G03 pede além da P08:

- **Tangentes** (`arrastar_alca`, `plana`, `quebrar`): arrastar uma alça automática ou limitada a
  deixa alinhada (a outra gira junto e mantém o comprimento); na livre, a outra fica. A alça
  guardada já é a que aparece: o tempo dela é preso ao trecho (nunca passa da vizinha), então
  o que se vê é o que toca.
- **Limites de valor** (`limitar`): com alça livre ou alinhada, o Bézier pode passar da faixa do
  parâmetro, e o player prende calado (patamar). `limitar` encurta só as alças que saem da faixa,
  até os quatro pontos do trecho caberem nela; pela propriedade do casco convexo, a curva inteira
  cabe. Devolve quais trechos mudaram (aviso, nunca correção calada).
- **Limites de tempo**: uma curva é função do tempo; alça com tempo ao contrário é recusada.
- **Copiar e colar**: as chaves da G03 levam `interp`, `modo` e as alças no recorte
  `inochivtuber.chaves` v1 da G02, como campos a mais; a G02 os ignora e cola só o valor.
- **Para o formato original** (`para_legado`, regra da P08): só linear ou só constante em quadros
  inteiros passa direto; o resto vira uma chave linear por quadro, com a perda descrita.

Uso: python tools/g03_curvas.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import bisect
import copy
from dataclasses import dataclass, field
from fractions import Fraction
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import g01_linha_tempo as g1  # noqa: E402
import g02_chaves as g2  # noqa: E402

LACUNAS = ROOT / "docs/g03/lacunas.json"
REFERENCIA = ROOT / "docs/g03/referencia_p08.json"
INTERP = ("constante", "linear", "bezier")
MODOS = ("automatico", "limitado", "alinhado", "livre")


@dataclass
class Alca:
    dt: float = 0.0  # entrada: dt <= 0; saída: dt >= 0
    dv: float = 0.0


@dataclass
class Chave:
    tique: int
    valor: float
    interp: str = "bezier"     # do trecho que começa nesta chave
    modo: str = "limitado"
    entrada: Alca = field(default_factory=Alca)
    saida: Alca = field(default_factory=Alca)


@dataclass
class Curva:
    chaves: list
    a_esquerda: bool = False  # semântica do original (P08); a curva nova usa a comum

    def __post_init__(self):
        self.chaves.sort(key=lambda c: c.tique)
        recalcular(self)


# ---------------------------------------------------------------- modelo da P08

def recalcular(c: Curva):
    """Alças das chaves automáticas (Bessel) e limitadas (Fritsch–Carlson), a 1/3 do intervalo."""
    k, n = c.chaves, len(c.chaves)
    for i in range(n):
        if k[i].modo not in ("automatico", "limitado"):
            continue
        lim = k[i].modo == "limitado"
        h0 = k[i].tique - k[i - 1].tique if i > 0 else 0
        h1 = k[i + 1].tique - k[i].tique if i + 1 < n else 0
        d0 = (k[i].valor - k[i - 1].valor) / h0 if i > 0 else 0.0
        d1 = (k[i + 1].valor - k[i].valor) / h1 if i + 1 < n else 0.0
        if i == 0 or i + 1 == n:
            m = 0.0 if lim else (d1 if i == 0 else d0)
        else:
            m = (d0 * h1 + d1 * h0) / (h0 + h1)
            if lim:
                if d0 * d1 <= 0:
                    m = 0.0
                else:
                    teto = 3 * min(abs(d0), abs(d1))
                    if abs(m) > teto:
                        m = teto if m > 0 else -teto
        if n == 1:
            m = 0.0
        k[i].entrada = Alca(-h0 / 3, -m * h0 / 3)
        k[i].saida = Alca(h1 / 3, m * h1 / 3)


def _clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


class Segmento:
    def __init__(self, a: Chave, b: Chave):
        h = b.tique - a.tique
        sdt, edt = _clamp(a.saida.dt, 0.0, h), _clamp(-b.entrada.dt, 0.0, h)
        sdv = a.saida.dv * sdt / a.saida.dt if a.saida.dt > 0 else 0.0
        edv = b.entrada.dv * edt / -b.entrada.dt if b.entrada.dt < 0 else 0.0
        self.base = a.tique
        self.x1, self.x2, self.x3 = sdt, h - edt, h
        self.y0, self.y1, self.y2, self.y3 = a.valor, a.valor + sdv, b.valor + edv, b.valor

    def x_rel(self, u):
        v = 1 - u
        return 3 * v * v * u * self.x1 + 3 * v * u * u * self.x2 + u * u * u * self.x3

    def y(self, u):
        v = 1 - u
        return v * v * v * self.y0 + 3 * v * v * u * self.y1 + 3 * v * u * u * self.y2 + u * u * u * self.y3

    def resolver(self, t):
        alvo, tol = t - self.base, self.x3 * 1e-12 + 1e-9
        lo, hi, u = 0.0, 1.0, _clamp(alvo / self.x3, 0.0, 1.0)
        for _ in range(100):
            f = self.x_rel(u) - alvo
            if abs(f) <= tol:
                return u
            if f > 0:
                hi = u
            else:
                lo = u
            v = 1 - u
            dx = 3 * v * v * self.x1 + 6 * v * u * (self.x2 - self.x1) + 3 * u * u * (self.x3 - self.x2)
            nu = u - f / dx if dx != 0 else (lo + hi) / 2
            if not lo < nu < hi:
                nu = (lo + hi) / 2
            if hi - lo < 1e-15:
                return u
            u = nu
        return u


def avaliar(c: Curva, t: float) -> float:
    k = c.chaves
    if not k:
        return 0.0
    if t <= k[0].tique or len(k) == 1:
        return k[0].valor
    if t > k[-1].tique or (not c.a_esquerda and t == k[-1].tique):
        return k[-1].valor
    ts = [x.tique for x in k]
    i = (bisect.bisect_left(ts, t) if c.a_esquerda else bisect.bisect_right(ts, t)) - 1
    a, b = k[i], k[i + 1]
    if a.interp == "constante":
        return a.valor
    if a.interp == "linear":
        return a.valor + (b.valor - a.valor) * (t - a.tique) / (b.tique - a.tique)
    s = Segmento(a, b)
    return s.y(s.resolver(t))


# ---------------------------------------------------------------- tangentes

def arrastar_alca(c: Curva, i: int, lado: str, dt: float, dv: float) -> None:
    """Põe a alça `lado` ("entrada"/"saida") da chave i em (dt, dv). Tempo ao contrário é
    recusado; tempo além da vizinha é preso a ela. Automática/limitada vira alinhada."""
    k = c.chaves[i]
    if (lado == "saida" and dt < 0) or (lado == "entrada" and dt > 0):
        raise g2.Recusado("alça com o tempo ao contrário: a curva deixaria de ser função do tempo")
    viz = c.chaves[i + 1].tique - k.tique if lado == "saida" and i + 1 < len(c.chaves) else \
        k.tique - c.chaves[i - 1].tique if lado == "entrada" and i > 0 else 0
    if abs(dt) > viz:
        f = viz / abs(dt) if dt else 0.0
        dt, dv = dt * f, dv * f
    if k.modo in ("automatico", "limitado"):
        k.modo = "alinhado"
    nova = Alca(dt, dv)
    setattr(k, lado, nova)
    if k.modo == "alinhado":
        outro = "entrada" if lado == "saida" else "saida"
        o = getattr(k, outro)
        comp = math.hypot(o.dt, o.dv)
        n = math.hypot(dt, dv)
        if n > 0 and comp > 0:
            setattr(k, outro, Alca(-dt / n * comp, -dv / n * comp))
    recalcular(c)


def plana(c: Curva, i: int):
    k = c.chaves[i]
    k.modo = "alinhado"
    k.entrada = Alca(k.entrada.dt, 0.0)
    k.saida = Alca(k.saida.dt, 0.0)


def quebrar(c: Curva, i: int):
    c.chaves[i].modo = "livre"


def inclinacao(k: Chave, lado: str) -> float | None:
    a = getattr(k, lado)
    return a.dv / a.dt if a.dt else None


# ---------------------------------------------------------------- limites

def limitar(c: Curva, lo: float, hi: float) -> list[int]:
    """Encurta (no valor e no tempo, mantendo a direção) as alças que levam o casco do trecho
    para fora de [lo, hi]. Devolve os índices dos trechos que mudaram. Chave fora da faixa é
    recusada (a G02 já prende o valor)."""
    for k in c.chaves:
        if not lo <= k.valor <= hi:
            raise g2.Recusado(f"chave no tique {k.tique} com valor {k.valor} fora de [{lo}, {hi}]")
    mudou = []
    for i in range(len(c.chaves) - 1):
        a, b = c.chaves[i], c.chaves[i + 1]
        if a.interp != "bezier":
            continue
        s = Segmento(a, b)
        tocou = False
        for k, lado, ref, y in ((a, "saida", a.valor, s.y1), (b, "entrada", b.valor, s.y2)):
            if lo - 1e-12 <= y <= hi + 1e-12:
                continue
            alca = getattr(k, lado)
            limite = hi if y > hi else lo
            # fator em cima da alça já presa ao trecho (Segmento usa a presa)
            f = (limite - ref) / (y - ref)
            preso_dt = s.x1 if lado == "saida" else -(s.x3 - s.x2)
            escala = (preso_dt / alca.dt) if alca.dt else 1.0
            setattr(k, lado, Alca(alca.dt * escala * f, alca.dv * escala * f))
            if k.modo in ("automatico", "limitado"):
                k.modo = "livre"
            tocou = True
        if tocou:
            mudou.append(i)
    return mudou


def extremos(c: Curva, amostras: int = 64) -> tuple[float, float]:
    lo, hi = math.inf, -math.inf
    for i in range(len(c.chaves) - 1):
        a, b = c.chaves[i], c.chaves[i + 1]
        for j in range(amostras + 1):
            v = avaliar(c, a.tique + (b.tique - a.tique) * j / amostras)
            lo, hi = min(lo, v), max(hi, v)
    for k in c.chaves:
        lo, hi = min(lo, k.valor), max(hi, k.valor)
    return lo, hi


# ---------------------------------------------------------------- recorte e formato original

def para_recorte(c: Curva, parametro: str, eixo: int, selecao: list[int]) -> str:
    t0 = min(c.chaves[i].tique for i in selecao)
    chaves = []
    for i in selecao:
        k = c.chaves[i]
        chaves.append({"parametro": parametro, "eixo": eixo, "dt": k.tique - t0, "valor": k.valor, "tensao": 0.5,
                       "interp": k.interp, "modo": k.modo, "entrada": [k.entrada.dt, k.entrada.dv],
                       "saida": [k.saida.dt, k.saida.dv]})
    return json.dumps({"formato": g2.FORMATO, "versao": 1, "tiques_por_s": g1.TIQUES, "chaves": chaves}, ensure_ascii=False)


def para_legado(c: Curva, fps: Fraction) -> dict:
    tq = g1.tiques_por_quadro(fps)
    tipos = {k.interp for k in c.chaves[:-1]} or {"linear"}
    inteiros = all(k.tique % tq == 0 for k in c.chaves)
    if inteiros and len(tipos) == 1 and tipos <= {"linear", "constante"} and not c.a_esquerda:
        modo = "Linear" if tipos == {"linear"} else "Stepped"
        if modo == "Stepped":
            # o Stepped do original troca um quadro depois quando travado (P08): só vale exato
            # sem travar no FPS
            return {"modo": modo, "frames": [(k.tique // tq, k.valor) for k in c.chaves],
                    "perdas": ["constante vira Stepped: com 'travar no FPS' o original troca um quadro depois (P08)"]}
        return {"modo": modo, "frames": [(k.tique // tq, k.valor) for k in c.chaves], "perdas": []}
    q0, q1 = c.chaves[0].tique // tq, -(-c.chaves[-1].tique // tq)
    frames = [(q, avaliar(c, q * tq)) for q in range(q0, q1 + 1)]
    return {"modo": "Linear", "frames": frames,
            "perdas": [f"curva com {'Bézier' if 'bezier' in tipos else 'interpolação mista'} vira uma chave linear por quadro ({len(frames)} chaves)"]}


# ---------------------------------------------------------------- referência da P08

def gerador(semente: int) -> list[Curva]:
    """As mesmas curvas que `tools/g03/p08_ref.d` monta (LCG de 64 bits)."""
    estado = [semente]

    def rnd():
        estado[0] = (estado[0] * 6364136223846793005 + 1442695040888963407) % (1 << 64)
        return (estado[0] >> 11) / float(1 << 53)

    curvas = []
    for _ in range(12):
        n = 2 + int(rnd() * 8)
        t, ks = 0, []
        for _ in range(n):
            t += 1 + int(rnd() * 40) * 11_760_000
            ks.append(Chave(t, rnd() * 2 - 1, INTERP[int(rnd() * 3)], MODOS[int(rnd() * 2)]))
        c = Curva(ks)
        for k in c.chaves:
            if rnd() < 0.3:
                k.modo = "livre"
                k.saida = Alca(rnd() * 20_000_000, rnd() * 2 - 1)
                k.entrada = Alca(-rnd() * 20_000_000, rnd() * 2 - 1)
        curvas.append(c)
    return curvas


def amostras(c: Curva, n: int = 40) -> list[float]:
    t0, t1 = c.chaves[0].tique, c.chaves[-1].tique
    return [t0 - 5 + (t1 - t0 + 10) * j / n for j in range(n + 1)]


# ---------------------------------------------------------------- conferência

def _aleatoria(r: random.Random, n: int, modo: str) -> Curva:
    t, ks = 0, []
    for _ in range(n):
        t += r.randint(1, 60) * 11_760_000
        ks.append(Chave(t, r.uniform(-1, 1), "bezier", modo))
    return Curva(ks)


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))

    # 0) igual ao protótipo da P08 em D
    ref = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    pior = 0.0
    for semente, valores in ref["valores"].items():
        for c, vs in zip(gerador(int(semente)), valores):
            for t, v in zip(amostras(c), vs):
                pior = max(pior, abs(avaliar(c, t) - v))
    if pior > 1e-9:
        erros.append(f"difere do protótipo da P08 em {pior:.3g}")

    r = random.Random(4)
    # 1) limitada não passa das chaves vizinhas; automática é C1; alinhada continua G1
    for _ in range(200):
        c = _aleatoria(r, r.randint(3, 10), "limitado")
        for i in range(len(c.chaves) - 1):
            a, b = c.chaves[i], c.chaves[i + 1]
            lo, hi = min(a.valor, b.valor), max(a.valor, b.valor)
            for j in range(1, 32):
                v = avaliar(c, a.tique + (b.tique - a.tique) * j / 32)
                if not lo - 1e-9 <= v <= hi + 1e-9:
                    erros.append(f"limitada passou das chaves: {v} fora de [{lo}, {hi}]")
                    break
        c = _aleatoria(r, r.randint(3, 10), "automatico")
        for k in c.chaves[1:-1]:
            if abs(inclinacao(k, "entrada") - inclinacao(k, "saida")) > 1e-12:
                erros.append("automática não é C1")
                break
    c = _aleatoria(r, 5, "limitado")
    arrastar_alca(c, 2, "saida", 5_000_000, 0.4)
    k = c.chaves[2]
    if k.modo != "alinhado" or abs(inclinacao(k, "entrada") - inclinacao(k, "saida")) > 1e-12:
        erros.append("arrastar alça limitada deveria deixar alinhada e G1")
    comp = math.hypot(k.entrada.dt, k.entrada.dv)
    arrastar_alca(c, 2, "saida", 9_000_000, -0.3)
    if abs(math.hypot(k.entrada.dt, k.entrada.dv) - comp) > 1e-6 * comp:
        erros.append("alinhada deveria manter o comprimento da outra alça")
    quebrar(c, 2)
    e = copy.deepcopy(k.entrada)
    arrastar_alca(c, 2, "saida", 3_000_000, 0.9)
    if k.entrada != e:
        erros.append("livre: a outra alça deveria ficar")
    arrastar_alca(c, 2, "saida", 10 ** 12, 1.0)
    if k.saida.dt > c.chaves[3].tique - k.tique + 1e-6:
        erros.append("alça guardada passou da vizinha")
    try:
        arrastar_alca(c, 2, "saida", -10, 0.0)
        erros.append("alça com tempo ao contrário deveria ser recusada")
    except g2.Recusado:
        pass
    plana(c, 1)
    if inclinacao(c.chaves[1], "saida") != 0 or inclinacao(c.chaves[1], "entrada") != 0:
        erros.append("plana deveria zerar as inclinações")

    # 2) limites: depois de limitar, a curva cabe na faixa; trecho que já cabia não muda
    passou = 0
    for _ in range(300):
        c = _aleatoria(r, r.randint(2, 8), "livre")
        for k in c.chaves:
            k.saida = Alca(r.uniform(0, 4e8), r.uniform(-3, 3))
            k.entrada = Alca(-r.uniform(0, 4e8), r.uniform(-3, 3))
        lo0, hi0 = extremos(c)
        passou += lo0 < -1 or hi0 > 1
        antes = copy.deepcopy(c)
        mudou = limitar(c, -1.0, 1.0)
        lo, hi = extremos(c, 128)
        if lo < -1 - 1e-9 or hi > 1 + 1e-9:
            erros.append(f"limitar deixou a curva em [{lo:.4f}, {hi:.4f}]")
            break
        for i in range(len(c.chaves) - 1):
            if i not in mudou and (c.chaves[i].saida != antes.chaves[i].saida or
                                   c.chaves[i + 1].entrada != antes.chaves[i + 1].entrada):
                if not (i + 1 in mudou or i - 1 in mudou):
                    erros.append(f"limitar mexeu no trecho {i} sem avisar")
                    break
    if passou < 100:
        erros.append(f"só {passou} curvas livres passaram da faixa: teste fraco")
    try:
        limitar(Curva([Chave(0, 2.0), Chave(10, 0.0)]), -1, 1)
        erros.append("chave fora da faixa deveria ser recusada")
    except g2.Recusado:
        pass

    # 3) constante: a chave vale a partir do seu quadro (convenção nova); legado com a_esquerda
    tq = g1.tiques_por_quadro(Fraction(60))
    c = Curva([Chave(0, 0.0, "constante"), Chave(10 * tq, 1.0, "constante")])
    if avaliar(c, 10 * tq) != 1.0 or avaliar(c, 10 * tq - 1) != 0.0:
        erros.append("constante: a chave deveria valer a partir do seu quadro")
    c.a_esquerda = True
    if avaliar(c, 10 * tq) != 0.0:
        erros.append("legado (a_esquerda): no quadro exato vale o trecho anterior")

    # 4) recorte com alças cola na G02 (que ignora os campos a mais)
    c = _aleatoria(r, 4, "limitado")
    texto = para_recorte(c, "Cabeca X", 0, [0, 1])
    an = g2.exemplo()
    rel = an.colar(texto, 100 * tq)
    if rel["coladas"] != 2:
        erros.append(f"recorte da G03 não colou na G02: {rel}")

    # 5) formato original
    c = Curva([Chave(0, 0.0, "linear"), Chave(30 * tq, 1.0, "linear"), Chave(60 * tq, 0.0, "linear")])
    p = para_legado(c, Fraction(60))
    if p["modo"] != "Linear" or p["perdas"] or len(p["frames"]) != 3:
        erros.append(f"só linear deveria passar direto: {p['modo']} {p['perdas']}")
    c = Curva([Chave(0, 0.0), Chave(30 * tq, 1.0), Chave(60 * tq, 0.0)])
    p = para_legado(c, Fraction(60))
    if len(p["frames"]) != 61 or not p["perdas"]:
        erros.append("Bézier deveria virar uma chave por quadro, com perda")
    if any(abs(v - avaliar(c, q * tq)) > 1e-12 for q, v in p["frames"]):
        erros.append("chaves por quadro diferentes da curva")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"g03": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
