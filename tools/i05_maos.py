#!/usr/bin/env python3
"""I05 (rascunho): mãos — dedos, lateralidade, oclusão e limites, em cima do Hand Landmarker.

Decisões da P12 que esta etapa segue:
- **Imagem crua da câmera** (sem espelhar). Nela, o lado que o MediaPipe dá é o lado do corpo em
  99,4% das mãos; na imagem espelhada é o contrário em 100%. A prévia pode ser espelhada só na tela.
- **Curva dos dedos pelos pontos da imagem com o z relativo**, calibrada por pessoa com a mão
  aberta e fechada (97,7% dos dedos e 95,7% dos gestos certos).
- **Não há visibilidade por ponto nas mãos:** dedo tampado sai adivinhado. Então a confiança vem
  da geometria e do tempo.
- **Mão pequena se perde** (menos de 40 px do pulso à base do médio: só 74% achadas).
- **Orçamento:** rosto 7,6 + corpo 11,8 + mãos 16,4 ms = 36 ms, mais que 33 ms (30 qps num núcleo).

O que esta camada faz, por quadro:
1. **Lado de cada mão** com três pistas: o rótulo do MediaPipe (trocado se a imagem vier
   espelhada), o pulso do corpo da I04 quando existe, e a continuidade com o quadro anterior. Um
   rótulo que troca sozinho só vale depois de `CONFIRMA` quadros seguidos.
2. **Confiança por dedo** (não há visibilidade): pontos dentro da imagem, **comprimento dos ossos**
   do dedo igual ao da calibração (em palmos), e **continuidade** da curva (um dedo não fecha mais
   de `SALTO_GRAUS_S` por segundo). Depois de qualquer falha, o dedo só volta com `CONFIRMA`
   quadros bons seguidos. Mãos cruzadas (caixas sobrepostas) seguram as duas.
3. **Curva calibrada** 0 (aberta) a 1 (fechada), por dedo, e **gestos** com histerese (dedo
   esticado abaixo de 0,3, dobrado acima de 0,7) que só mudam depois de `GESTO_CONFIRMA` quadros.
4. **Suavização, perda e volta** iguais às da I02, dedo a dedo: One Euro de expressão da P13,
   segura 0,3 s, volta à mão relaxada (τ 0,25 s), rampa de 0,2 s.
5. **Meia taxa:** um quadro sem leitura nova das mãos (`None`) só segura; assim as mãos podem rodar
   a 15 qps enquanto o rosto e o corpo rodam a 30 (ver `orcamento`).

Uso: python tools/i05_maos.py      (confere com uma mão sintética de 21 pontos)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import i02_rosto as i2  # noqa: E402

LACUNAS = ROOT / "docs/i05/lacunas.json"
LARGURA, ALTURA = 640, 480
DEDOS = ("polegar", "indicador", "medio", "anelar", "minimo")
DEDO_IDX = {"polegar": (1, 2, 3, 4), "indicador": (5, 6, 7, 8), "medio": (9, 10, 11, 12),
            "anelar": (13, 14, 15, 16), "minimo": (17, 18, 19, 20)}
MIN_PX = 40.0               # P12: abaixo disso, só 74% das mãos achadas
SCORE_MIN = 0.5
MARGEM = 0.01
OSSO_TOL = 0.3              # osso do dedo 30% mais curto/comprido que na calibração = adivinhado
SALTO_GRAUS_S = 2400.0      # fechar a mão rápido dá ~1700°/s
CONFIRMA = 3
CRUZADAS_IOU = 0.2
FECHA_MIN = {"polegar": 40.0, "outros": 90.0}   # graus entre aberta e fechada na calibração
MEXEU_MAX = 20.0            # graus de desvio padrão aceitos com a mão parada
MIN_VALIDOS = 0.8
ESTICADO, DOBRADO = 0.3, 0.7
GESTO_CONFIRMA = 4
RELAXADA = 0.15             # curva da mão solta (neutro)
GESTOS = {  # dedo: "e" esticado, "d" dobrado, "-" tanto faz
    "aberta": {"polegar": "e", "indicador": "e", "medio": "e", "anelar": "e", "minimo": "e"},
    "joinha": {"polegar": "e", "indicador": "d", "medio": "d", "anelar": "d", "minimo": "d"},
    "aponta": {"polegar": "-", "indicador": "e", "medio": "d", "anelar": "d", "minimo": "d"},
    "paz": {"polegar": "-", "indicador": "e", "medio": "e", "anelar": "d", "minimo": "d"},
    "punho": {"polegar": "-", "indicador": "d", "medio": "d", "anelar": "d", "minimo": "d"},
}   # o primeiro que casa vale: os mais específicos vêm antes do punho
# P12: tempo por quadro no runner Windows (p50, ms)
TEMPO_P12 = {"rosto": 7.6, "corpo": 11.8, "maos": 16.4}


# ------------------------------------------------------------------ geometria

def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _norma(v):
    return math.sqrt(sum(x * x for x in v))


def _ang(p, q, w):
    """ângulo em q (graus) entre q->p e q->w."""
    u, v = _sub(p, q), _sub(w, q)
    nu, nv = _norma(u), _norma(v)
    if nu < 1e-9 or nv < 1e-9:
        return None
    c = sum(a * b for a, b in zip(u, v)) / (nu * nv)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def _px(pontos):
    """pontos normalizados do MediaPipe -> pixels (z na escala do x, como o MediaPipe)."""
    return [[p[0] * LARGURA, p[1] * ALTURA, p[2] * LARGURA] for p in pontos]


def palmo(X) -> float:
    """pulso à base do médio, em pixels (a medida de tamanho da P12)."""
    return _norma(_sub(X[9], X[0])[:2] + [0.0])


def curvas_graus(X) -> dict[str, float | None]:
    """soma das flexões das juntas de cada dedo (igual à P12); no polegar, MCP e IP."""
    r = {}
    for d, (a, b, c, t) in DEDO_IDX.items():
        js = [(a, b, c), (b, c, t)] if d == "polegar" else [(0, a, b), (a, b, c), (b, c, t)]
        s = 0.0
        for p, q, w in js:
            ang = _ang(X[p], X[q], X[w])
            if ang is None:
                s = None
                break
            s += 180 - ang
        r[d] = s
    return r


def ossos(X) -> dict[str, list[float]]:
    """comprimento 3D de cada osso do dedo, em palmos."""
    L = max(_norma(_sub(X[9], X[0])), 1e-9)
    return {d: [_norma(_sub(X[i], X[j])) / L for i, j in zip(idx, idx[1:])] for d, idx in DEDO_IDX.items()}


def _caixa(pontos):
    xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
    return min(xs), min(ys), max(xs), max(ys)


def _iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


# ------------------------------------------------------------------ calibração

class CalibracaoRecusada(ValueError):
    pass


def calibrar(passos: dict[str, list[dict]], lado: str) -> dict:
    """passos = {"aberta": [mão por quadro], "fechada": [...]} de uma mão (já com o lado certo).
    Cada mão = {"pontos": 21 x [x, y, z] normalizados} ou None."""
    med = {}
    razoes = {d: [] for d in DEDOS}
    for passo in ("aberta", "fechada"):
        qs = passos.get(passo) or []
        bons = [m for m in qs if m is not None]
        if not qs or len(bons) < MIN_VALIDOS * len(qs):
            raise CalibracaoRecusada(f"a mão sumiu na parte '{passo}'; mostre a mão inteira para a câmera, "
                                     "com a palma virada para ela")
        Xs = [_px(m["pontos"]) for m in bons]
        tam = sorted(palmo(X) for X in Xs)[len(Xs) // 2]
        if tam < MIN_PX:
            raise CalibracaoRecusada(f"a mão está pequena na imagem ({tam:.0f} px); levante a mão até o "
                                     "peito ou chegue mais perto")
        cs = [curvas_graus(X) for X in Xs]
        med[passo] = {}
        for d in DEDOS:
            v = sorted(c[d] for c in cs if c[d] is not None)
            m = v[len(v) // 2]
            dp = math.sqrt(sum((x - m) ** 2 for x in v) / len(v))
            if dp > MEXEU_MAX:
                raise CalibracaoRecusada(f"a mão mexeu na parte '{passo}' ({d}, {dp:.0f}° de desvio); "
                                         "fique parado 1 s em cada parte")
            med[passo][d] = m
        if passo == "aberta":
            for X in Xs:
                for d, v in ossos(X).items():
                    razoes[d].append(v)
    for d in DEDOS:
        if med["fechada"][d] - med["aberta"][d] < FECHA_MIN["polegar" if d == "polegar" else "outros"]:
            raise CalibracaoRecusada(f"o {d} quase não dobrou entre a mão aberta e a fechada; feche a mão "
                                     "toda, com o polegar por cima dos dedos")
    ossos_med = {d: [sorted(r[k] for r in razoes[d])[len(razoes[d]) // 2] for k in range(3)] for d in DEDOS}
    return {"versao": 1, "lado": lado, "aberta": med["aberta"], "fechada": med["fechada"], "ossos": ossos_med}


# ------------------------------------------------------------------ lados

def _lado_rotulo(rotulo: str, espelhada: bool) -> str:
    s = {"Left": "e", "Right": "d"}[rotulo]
    return ({"e": "d", "d": "e"}[s]) if espelhada else s


class Lados:
    """decide qual mão é a esquerda e qual é a direita da pessoa."""

    def __init__(self):
        self.antes: dict[str, list[float]] = {}   # lado -> pulso (px) do último quadro
        self.discorda = {"e": 0, "d": 0}
        self.trocas_seguradas = 0
        self.corrigidas_pelo_corpo = 0

    def decidir(self, maos: list[dict], espelhada: bool, pulsos: dict | None) -> dict[str, dict]:
        maos = sorted(maos, key=lambda m: -m.get("score", 1.0))[:2]
        info = []
        for m in maos:
            X = _px(m["pontos"])
            info.append((m, X[0], max(palmo(X), 1.0), _lado_rotulo(m["rotulo"], espelhada)))
        out: dict[str, dict] = {}
        if not info:
            self.antes = {}
            return out

        def dist(p, q):
            return math.hypot(p[0] - q[0], p[1] - q[1])

        pulsos_px = {k: [v[0] * LARGURA, v[1] * ALTURA] for k, v in (pulsos or {}).items() if v is not None}
        if len(info) == 2:
            (m1, w1, l1, r1), (m2, w2, l2, r2) = info
            opcoes = [("e", "d"), ("d", "e")]
            if len(pulsos_px) == 2:
                escolha = min(opcoes, key=lambda o: dist(w1, pulsos_px[o[0]]) + dist(w2, pulsos_px[o[1]]))
                if (r1, r2) != escolha:
                    self.corrigidas_pelo_corpo += 1
            elif len(self.antes) == 2:
                escolha = min(opcoes, key=lambda o: dist(w1, self.antes[o[0]]) + dist(w2, self.antes[o[1]]))
                if r1 != r2 and (r1, r2) != escolha:
                    self.trocas_seguradas += 1
            elif r1 != r2:
                escolha = (r1, r2)
            else:
                # mesmo rótulo e nada mais: na imagem crua, a mão esquerda da pessoa fica à direita (x maior)
                e_primeiro = (w1[0] > w2[0]) != espelhada
                escolha = ("e", "d") if e_primeiro else ("d", "e")
            out[escolha[0]], out[escolha[1]] = m1, m2
            self.antes = {escolha[0]: w1, escolha[1]: w2}
            self.discorda = {"e": 0, "d": 0}
            return out
        m, w, L, r = info[0]
        lado = r
        if pulsos_px:
            perto = min(pulsos_px, key=lambda k: dist(w, pulsos_px[k]))
            outro = [k for k in pulsos_px if k != perto]
            if dist(w, pulsos_px[perto]) < 1.5 * L and (not outro or dist(w, pulsos_px[outro[0]]) > 2 * dist(w, pulsos_px[perto])):
                if perto != r:
                    self.corrigidas_pelo_corpo += 1
                lado = perto
        elif len(self.antes) == 1:
            (lado_antes, w_antes), = self.antes.items()
            if r != lado_antes and dist(w, w_antes) < 1.0 * L:
                # o rótulo trocou mas a mão é a mesma (não andou): só troca se insistir CONFIRMA quadros
                self.discorda[lado_antes] += 1
                if self.discorda[lado_antes] < CONFIRMA:
                    lado = lado_antes
                    self.trocas_seguradas += 1
            else:
                self.discorda = {"e": 0, "d": 0}
        out[lado] = m
        self.antes = {lado: w}
        return out


# ------------------------------------------------------------------ o rastreamento

class Mao:
    """estado de uma mão (um lado)."""

    def __init__(self, cal: dict | None):
        self.cal = cal
        self.filtros = {d: i2.UmEuro(*i2.FILTRO_FORMA) for d in DEDOS}
        self.saida = {d: RELAXADA for d in DEDOS}
        self.visto: dict[str, float] = {}
        self.reentrada: dict[str, tuple[float, float]] = {}
        self.ultima_curva: dict[str, tuple[float, float]] = {}   # dedo -> (t, graus) do último bom
        self.seguidos = {d: CONFIRMA for d in DEDOS}
        self.estado = {d: "e" for d in DEDOS}
        self.gesto = "nenhum"
        self.candidato = ("nenhum", 0)

    def _calibrada(self, d, graus):
        if not self.cal:
            return min(max(graus / (60.0 if d == "polegar" else 200.0), 0.0), 1.0)
        a, f = self.cal["aberta"][d], self.cal["fechada"][d]
        return min(max((graus - a) / max(f - a, 1e-6), 0.0), 1.0)

    def ler(self, m: dict, t: float, cruzadas: bool) -> tuple[dict[str, float], dict[str, str]]:
        """devolve (curvas aceitas, avisos por dedo)."""
        avisos: dict[str, str] = {}
        X = _px(m["pontos"])
        if m.get("score", 1.0) < SCORE_MIN:
            return {}, {d: "mão incerta" for d in DEDOS}
        if cruzadas:
            return {}, {d: "mãos cruzadas" for d in DEDOS}
        graus = curvas_graus(X)
        razoes = ossos(X)
        aceitas = {}
        for d, idx in DEDO_IDX.items():
            pts = [m["pontos"][i] for i in idx]
            if not all(-MARGEM <= p[0] <= 1 + MARGEM and -MARGEM <= p[1] <= 1 + MARGEM for p in pts):
                avisos[d] = "fora da imagem"
                continue
            if graus[d] is None:
                avisos[d] = "pontos repetidos"
                continue
            if self.cal:
                ruim = [k for k, (v, c) in enumerate(zip(razoes[d], self.cal["ossos"][d])) if abs(v / c - 1) > OSSO_TOL]
                if ruim:
                    avisos[d] = "comprimento do dedo não bate"
                    continue
            antes = self.ultima_curva.get(d)
            self.ultima_curva[d] = (t, graus[d])
            if antes is not None:
                # um dedo adivinhado pula de quadro em quadro; um dedo de verdade que pulou (raro)
                # só perde este quadro e a quarentena
                vel = abs(graus[d] - antes[1]) / max(t - antes[0], 1e-3)
                if vel > SALTO_GRAUS_S and t - antes[0] < i2.SEGURA_S:
                    avisos[d] = "pulou"
                    continue
            self.seguidos[d] += 1
            if self.seguidos[d] < CONFIRMA:
                avisos[d] = "esperando confirmar"
                continue
            aceitas[d] = self._calibrada(d, graus[d])
        for d in DEDOS:
            if d in avisos and avisos[d] != "esperando confirmar":
                self.seguidos[d] = 0
        return aceitas, avisos

    def avancar(self, aceitas: dict[str, float], dt_q: float, agora: float, dt: float):
        for d in DEDOS:
            if d in aceitas:
                f = self.filtros[d]
                if agora - self.visto.get(d, -math.inf) > i2.SEGURA_S + 1e-9:
                    f.zerar()
                    self.reentrada[d] = (agora, self.saida[d])
                v = f.filtrar(aceitas[d], dt_q)
                self.visto[d] = agora
                if d in self.reentrada:
                    t0, v0 = self.reentrada[d]
                    u = (agora - t0) / i2.REENTRADA_S
                    if u >= 1:
                        del self.reentrada[d]
                    else:
                        v = v0 + (v - v0) * u * u * (3 - 2 * u)
                self.saida[d] = min(max(v, 0.0), 1.0)
            elif agora - self.visto.get(d, -math.inf) > i2.SEGURA_S + 1e-9:
                g = 1 - math.exp(-dt / i2.VOLTA_TAU_S) if dt > 0 else 0.0
                self.saida[d] += (RELAXADA - self.saida[d]) * g
                self.reentrada.pop(d, None)

    def classificar(self, vivos: set[str]):
        for d in DEDOS:
            v = self.saida[d]
            if v < ESTICADO:
                self.estado[d] = "e"
            elif v > DOBRADO:
                self.estado[d] = "d"
        achado = "nenhum"
        if len(vivos) == len(DEDOS):
            for nome, regra in GESTOS.items():
                if all(r == "-" or self.estado[d] == r for d, r in regra.items()):
                    achado = nome
                    break
        if achado == self.gesto:
            self.candidato = (achado, 0)
            return
        nome, n = self.candidato
        n = n + 1 if nome == achado else 1
        self.candidato = (achado, n)
        if n >= GESTO_CONFIRMA:
            self.gesto = achado
            self.candidato = (achado, 0)


class Maos:
    def __init__(self, calibracoes: dict[str, dict] | None = None, espelhar: bool = True):
        cal = calibracoes or {}
        self.espelhar = espelhar
        self.lados = Lados()
        self.mao = {"e": Mao(cal.get("e")), "d": Mao(cal.get("d"))}
        self.ultimo_t: float | None = None
        self._t_q: float | None = None

    def processar(self, quadro: dict | None, agora: float) -> dict:
        """quadro = {"t", "maos": [{"rotulo": "Left"|"Right", "score", "pontos": 21 x [x, y, z]}],
        "espelhada": bool, "pulsos": {"e": [x, y], "d": [x, y]} (opcional, da I04)}.
        None = sem leitura nova das mãos neste quadro (meia taxa): só segura."""
        dt = 0.0 if self.ultimo_t is None else max(agora - self.ultimo_t, 0.0)
        avisos = {"e": {}, "d": {}}
        aceitas = {"e": {}, "d": {}}
        dt_q = 0.0
        if quadro is not None and quadro["t"] != self._t_q:
            dt_q = quadro["t"] - (self._t_q if self._t_q is not None else quadro["t"])
            self._t_q = quadro["t"]
            por_lado = self.lados.decidir(quadro.get("maos", []), quadro.get("espelhada", False), quadro.get("pulsos"))
            cruzadas = len(por_lado) == 2 and _iou(_caixa(por_lado["e"]["pontos"]), _caixa(por_lado["d"]["pontos"])) > CRUZADAS_IOU
            for lado in ("e", "d"):
                m = por_lado.get(lado)
                if m is None:
                    avisos[lado] = {d: "mão sumiu" for d in DEDOS}
                    for d in DEDOS:
                        self.mao[lado].seguidos[d] = 0
                    continue
                aceitas[lado], avisos[lado] = self.mao[lado].ler(m, quadro["t"], cruzadas)
                if palmo(_px(m["pontos"])) < MIN_PX:
                    avisos[lado]["mao"] = "mão pequena na imagem: levante as mãos ou chegue mais perto"
        for lado in ("e", "d"):
            mao = self.mao[lado]
            mao.avancar(aceitas[lado], dt_q, agora, dt)
            vivos = {d for d in DEDOS if agora - mao.visto.get(d, -math.inf) <= i2.SEGURA_S + 1e-9}
            mao.classificar(vivos)
        self.ultimo_t = agora
        return {"curvas": {k: dict(v.saida) for k, v in self.mao.items()},
                "gestos": {k: v.gesto for k, v in self.mao.items()}, "avisos": avisos}

    def para_catalogo(self, curvas: dict[str, dict[str, float]]) -> dict[str, float]:
        """rig.dedo_<dedo>_<lado> em 0..1; com espelho, a mão esquerda da pessoa mexe a direita do personagem."""
        troca = {"e": "d", "d": "e"} if self.espelhar else {"e": "e", "d": "d"}
        return {f"rig.dedo_{d}_{troca[l]}": min(max(v, 0.0), 1.0) for l, cs in curvas.items() for d, v in cs.items()}


# ------------------------------------------------------------------ orçamento de tempo

def orcamento(qps: float = 30.0, tempos: dict | None = None) -> dict:
    """opções para caber rosto + corpo + mãos em um quadro (dados da P12). A I06 decide e mede."""
    t = dict(TEMPO_P12, **(tempos or {}))
    janela = 1000.0 / qps
    soma = t["rosto"] + t["corpo"] + t["maos"]
    op = {
        "tudo no mesmo quadro, uma linha": {"pior_ms": soma, "cabe": soma <= janela},
        "mãos a meia taxa, uma linha": {"media_ms": round(t["rosto"] + t["corpo"] + t["maos"] / 2, 1), "pior_ms": soma,
                                         "cabe": soma <= janela,
                                         "nota": "a média cabe, mas o quadro com mãos estoura: precisa de outra linha"},
        "mãos numa linha própria": {"pior_ms": max(t["rosto"] + t["corpo"], t["maos"]),
                                    "cabe": max(t["rosto"] + t["corpo"], t["maos"]) <= janela,
                                    "nota": "dois núcleos; as mãos chegam com até 1 quadro de atraso"},
        "mãos numa linha própria a meia taxa": {"pior_ms": max(t["rosto"] + t["corpo"], t["maos"]),
                                                "cabe": max(t["rosto"] + t["corpo"], t["maos"]) <= janela,
                                                "nota": "metade da CPU das mãos; a curva ainda pega gestos (ver conferir)"},
    }
    return {"janela_ms": round(janela, 1), "opcoes": op}


# ------------------------------------------------------------------ mão sintética

_MCP = {"indicador": (0.30, 0.93), "medio": (0.08, 1.0), "anelar": (-0.13, 0.95), "minimo": (-0.32, 0.84)}
_SEG = {"polegar": (0.32, 0.27, 0.22), "indicador": (0.42, 0.25, 0.2), "medio": (0.46, 0.28, 0.2),
        "anelar": (0.42, 0.26, 0.2), "minimo": (0.33, 0.2, 0.18)}
_FLEX = {"polegar": (0.0, 60.0, 80.0), "outros": (85.0, 100.0, 70.0)}


def mao_sintetica(curvas: dict[str, float] | float, lado: str = "e", cx: float = 0.5, cy: float = 0.6,
                  tam: float = 70.0, rolagem: float = 0.0, rng=None, ruido: float = 0.012, espelhada: bool = False,
                  tampados=(), score: float = 0.97, troca_rotulo: bool = False) -> dict:
    """mão de frente para a câmera, dedos para cima; curva 0 = aberta, 1 = fechada.
    tam = pulso à base do médio em pixels; ruido em palmos (P12: erro p50 de 4,9% da mão).
    tampados: dedos sob um cartão, que o MediaPipe adivinha (pontos com erro grande, quadro a quadro)."""
    rng = rng or random.Random(0)
    if not isinstance(curvas, dict):
        curvas = {d: float(curvas) for d in DEDOS}
    s = 1.0 if lado == "e" else -1.0   # na imagem crua, o polegar da mão esquerda fica do lado de x maior
    P = [[0.0, 0.0, 0.0] for _ in range(21)]
    for d, idx in DEDO_IDX.items():
        if d == "polegar":
            base = [0.22 * s, 0.18, 0.0]
            dirv = [0.62 * s, 0.78, 0.0]
            flex = _FLEX["polegar"]
        else:
            mx, my = _MCP[d]
            base = [mx * s, my, 0.0]
            n = math.hypot(mx, my)
            dirv = [mx * s / n, my / n, 0.0]
            flex = _FLEX["outros"]
        P[idx[0]] = base
        cur = base
        th = 0.0
        for k in range(3):
            th += math.radians(flex[k] * curvas[d])
            seg = _SEG[d][k]
            # dobra para a câmera (w, z do MediaPipe negativo) no plano da direção do dedo
            v = [dirv[0] * math.cos(th), dirv[1] * math.cos(th), math.sin(th)]
            cur = [cur[0] + seg * v[0], cur[1] + seg * v[1], cur[2] + seg * v[2]]
            P[idx[k + 1]] = cur
    r = math.radians(rolagem)
    out = []
    for i, (x, y, w) in enumerate(P):
        x, y = x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r)
        sig = ruido
        if any(i in DEDO_IDX[d][1:] for d in tampados):
            sig = 0.12
        x, y, w = (x + rng.gauss(0, sig), y + rng.gauss(0, sig), w + rng.gauss(0, sig)) if i else (x, y, w)
        px, py, pz = cx * LARGURA + x * tam, cy * ALTURA - y * tam, -w * tam
        if espelhada:
            px = LARGURA - px
        out.append([px / LARGURA, py / ALTURA, pz / LARGURA])
    rot = {"e": "Left", "d": "Right"}[lado]
    if espelhada:
        rot = {"Left": "Right", "Right": "Left"}[rot]   # P12: na imagem espelhada o rótulo sai trocado
    if troca_rotulo:
        rot = {"Left": "Right", "Right": "Left"}[rot]
    return {"rotulo": rot, "score": score, "pontos": out}


def _calibracao_sintetica(lado, rng, tam=70.0):
    return calibrar({"aberta": [mao_sintetica(0.0, lado, tam=tam, rng=rng) for _ in range(30)],
                     "fechada": [mao_sintetica(1.0, lado, tam=tam, rng=rng) for _ in range(30)]}, lado)


def _q(t, *maos, espelhada=False, pulsos=None):
    return {"t": t, "maos": list(maos), "espelhada": espelhada, "pulsos": pulsos}


# ------------------------------------------------------------------ conferência

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    rng = random.Random(7)
    cal = {"e": _calibracao_sintetica("e", rng), "d": _calibracao_sintetica("d", rng)}
    # recusas da calibração
    for nome, passos in {
        "não fechou": {"aberta": [mao_sintetica(0.0, rng=rng) for _ in range(30)],
                       "fechada": [mao_sintetica(0.2, rng=rng) for _ in range(30)]},
        "pequena": {"aberta": [mao_sintetica(0.0, tam=28, rng=rng) for _ in range(30)],
                    "fechada": [mao_sintetica(1.0, tam=28, rng=rng) for _ in range(30)]},
        "sumiu": {"aberta": [None] * 30, "fechada": [mao_sintetica(1.0, rng=rng) for _ in range(30)]},
        "mexeu": {"aberta": [mao_sintetica(0.5 * (k % 2), rng=rng) for k in range(30)],
                  "fechada": [mao_sintetica(1.0, rng=rng) for _ in range(30)]},
    }.items():
        try:
            calibrar(passos, "e")
            erros.append(f"calibração deveria recusar: {nome}")
        except CalibracaoRecusada:
            pass
    # 1. curva calibrada: meia mão lida como ~0,5; erro p50 de todos os dedos
    m = Maos(cal)
    for k in range(30):
        out = m.processar(_q(k / 30, mao_sintetica(0.5, "e", rng=rng)), k / 30)
    erro = sorted(abs(v - 0.5) for v in out["curvas"]["e"].values())
    if erro[2] > 0.1:
        erros.append(f"curva calibrada: {out['curvas']['e']}")
    # 2. gestos (as duas mãos, gestos diferentes)
    for g_e, g_d in (("aberta", "punho"), ("aponta", "paz"), ("joinha", "aberta")):
        ce = {d: (0.0 if r == "e" else 1.0 if r == "d" else 0.8) for d, r in GESTOS[g_e].items()}
        cd = {d: (0.0 if r == "e" else 1.0 if r == "d" else 0.8) for d, r in GESTOS[g_d].items()}
        m = Maos(cal)
        for k in range(30):
            out = m.processar(_q(k / 30, mao_sintetica(ce, "e", cx=0.7, rng=rng), mao_sintetica(cd, "d", cx=0.3, rng=rng)), k / 30)
        if out["gestos"] != {"e": g_e, "d": g_d}:
            erros.append(f"gestos: esperado {g_e}/{g_d}, saiu {out['gestos']}")
    # 3. lados: imagem espelhada inverte o rótulo; rótulo trocado num quadro só é segurado
    m = Maos(cal)
    for k in range(20):
        out = m.processar(_q(k / 30, mao_sintetica(1.0, "e", cx=0.7, rng=rng, espelhada=True), espelhada=True), k / 30)
    if out["gestos"]["e"] != "punho":
        erros.append(f"espelhada: {out['gestos']}")
    m = Maos(cal)
    serie = []
    for k in range(40):
        out = m.processar(_q(k / 30, mao_sintetica(1.0, "e", rng=rng, troca_rotulo=(k == 25))), k / 30)
        serie.append(out["gestos"]["e"])
    if serie[25:31] != ["punho"] * 6 or m.lados.trocas_seguradas < 1:
        erros.append(f"rótulo trocado num quadro mudou o lado: {serie[22:32]}")
    # duas mãos com o mesmo rótulo: resolvidas pela posição e pelo pulso do corpo
    m = Maos(cal)
    for k in range(20):
        out = m.processar(_q(k / 30, mao_sintetica(1.0, "e", cx=0.75, rng=rng),
                             mao_sintetica(0.0, "d", cx=0.25, rng=rng, troca_rotulo=True)), k / 30)
    if out["gestos"] != {"e": "punho", "d": "aberta"}:
        erros.append(f"mesmo rótulo nas duas: {out['gestos']}")
    m = Maos(cal)
    for k in range(20):
        out = m.processar(_q(k / 30, mao_sintetica(1.0, "e", cx=0.3, rng=rng, troca_rotulo=True),
                             pulsos={"e": [0.3, 0.6], "d": [0.8, 0.6]}), k / 30)
    if out["gestos"]["e"] != "punho" or m.lados.corrigidas_pelo_corpo < 1:
        erros.append(f"pulso do corpo não corrigiu o lado: {out['gestos']}")
    # 4. oclusão: cartão sobre os dedos (adivinhados): segura e não inventa gesto
    taxa, falsos = taxa_oclusao(30)
    if taxa > 0.03:
        erros.append(f"oclusão: {taxa:.1%} dos dedos adivinhados entraram (máximo 3%)")
    if falsos:
        erros.append(f"oclusão: {falsos} gestos falsos")
    # 5. mão sai da imagem e volta: neutro (relaxada), sem salto, sem NaN
    m = Maos(cal)
    serie = []
    for k in range(150):
        q = _q(k / 30) if 40 <= k < 100 else _q(k / 30, mao_sintetica(1.0, "e", rng=rng))
        serie.append(m.processar(q, k / 30)["curvas"]["e"]["indicador"])
    if abs(serie[99] - RELAXADA) > 0.05:
        erros.append(f"perda: indicador em {serie[99]:.2f} depois de 2 s")
    salto = max(abs(b - a) for a, b in zip(serie[98:130], serie[99:131]))
    if salto > 0.3:
        erros.append(f"volta: salto de {salto:.2f}")
    if any(not math.isfinite(v) for v in serie):
        erros.append("apareceu NaN")
    # 6. dedos cortados pela borda: só eles seguram; mão pequena avisa
    m = Maos(cal)
    for k in range(30):
        out = m.processar(_q(k / 30, mao_sintetica(0.0, "e", cx=0.5, cy=0.25, tam=90, rng=rng)), k / 30)
    if "fora da imagem" not in out["avisos"]["e"].get("medio", "") or out["avisos"]["e"].get("polegar"):
        erros.append(f"borda: {out['avisos']['e']}")
    m = Maos(cal)
    out = m.processar(_q(0.0, mao_sintetica(0.0, "e", tam=30, rng=rng)), 0.0)
    if "pequena" not in out["avisos"]["e"].get("mao", ""):
        erros.append(f"mão pequena sem aviso: {out['avisos']['e']}")
    # 7. mãos cruzadas: seguram as duas
    m = Maos(cal)
    for k in range(10):
        out = m.processar(_q(k / 30, mao_sintetica(1.0, "e", cx=0.52, rng=rng), mao_sintetica(0.0, "d", cx=0.48, rng=rng)), k / 30)
    if "cruzadas" not in out["avisos"]["e"].get("indicador", ""):
        erros.append(f"mãos cruzadas: {out['avisos']['e']}")
    # 8. meia taxa (mãos a 15 qps): a curva acompanha e o gesto muda em até 0,3 s
    m = Maos(cal)
    mudou = None
    for k in range(60):
        alvo = min(max((k - 30) / 6, 0.0), 1.0)   # fecha a mão em 0,2 s
        q = _q(k / 30, mao_sintetica(alvo, "e", rng=rng)) if k % 2 == 0 else None
        out = m.processar(q, k / 30)
        if k >= 30 and mudou is None and out["gestos"]["e"] == "punho":
            mudou = (k - 30) / 30
    if mudou is None or mudou > 0.3:
        erros.append(f"meia taxa: o punho apareceu em {mudou} s")
    # 9. espelho no catálogo
    cat = Maos(cal).para_catalogo({"e": {d: 1.0 for d in DEDOS}, "d": {d: 0.0 for d in DEDOS}})
    if cat["rig.dedo_indicador_d"] != 1.0 or cat["rig.dedo_indicador_e"] != 0.0:
        erros.append(f"espelho: {cat}")
    # 10. orçamento: uma linha só não cabe (P12), linha própria cabe
    o = orcamento()["opcoes"]
    if o["tudo no mesmo quadro, uma linha"]["cabe"] or not o["mãos numa linha própria"]["cabe"]:
        erros.append(f"orçamento: {o}")
    return erros


def taxa_oclusao(sementes: int) -> tuple[float, int]:
    """fração das leituras de dedos tampados (adivinhados) que entram, e gestos falsos."""
    aceitos = total = falsos = 0
    for sem in range(sementes):
        rng = random.Random(2000 + sem)
        cal = {"e": _calibracao_sintetica("e", rng)}
        m = Maos(cal)
        alvo = {"polegar": 0.8, "indicador": 0.0, "medio": 1.0, "anelar": 1.0, "minimo": 1.0}   # aponta
        for k in range(30):
            m.processar(_q(k / 30, mao_sintetica(alvo, "e", rng=rng)), k / 30)
        tampa = ("indicador", "medio", "anelar", "minimo")
        for k in range(30, 90):
            out = m.processar(_q(k / 30, mao_sintetica(alvo, "e", rng=rng, tampados=tampa)), k / 30)
            for d in tampa:
                total += 1
                aceitos += d not in out["avisos"]["e"]
            falsos += out["gestos"]["e"] not in ("aponta", "nenhum")
    return aceitos / total, falsos


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    taxa, falsos = taxa_oclusao(30)
    print(json.dumps({"i05": "ok" if not erros else "falhou", "erros": erros,
                      "oclusao": {"aceitos": round(taxa, 4), "gestos_falsos": falsos},
                      "orcamento": orcamento()}, ensure_ascii=True))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
