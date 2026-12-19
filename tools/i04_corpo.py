#!/usr/bin/env python3
"""I04 (rascunho): corpo — pose do MediaPipe com calibração, oclusão e confiança.

Decisão da P12: Pose Landmarker **lite** como padrão (full como "qualidade"), calibração de 2 s
parado de frente com os braços soltos, e **não confiar só na visibilidade** do MediaPipe (pontos
atrás de um objeto saem "visíveis" em 55% das vezes; fora da imagem, em 24%). Esta etapa é o que
vem depois do MediaPipe, em cima dos 33 pontos de cada quadro:

1. **Confiança por ponto** = três provas juntas: visibilidade ≥ 0,5, ponto dentro da imagem (com
   margem) e **continuidade** (não pulou mais que `SALTO_TRONCOS` comprimentos de tronco por
   segundo desde o último ponto bom). Ponto que falha em qualquer uma não entra.
2. **Calibração** (2 s, de frente, braços soltos): guarda o viés de cada ângulo e o comprimento 2D
   do tronco, do braço e do antebraço. Recusa com o motivo se a pessoa mexeu, se falta ponto ou se
   está de lado.
3. **Ângulos** para o rig (D06) e para o catálogo da H01: ombro e cotovelo de cada lado, giro,
   inclinação e aceno do tronco. Com espelho (padrão, como a I01), o braço esquerdo da pessoa mexe
   o braço direito do personagem.
4. **Antebraço para a câmera**: a P12 mediu 30° a 45° de erro no cotovelo quando o antebraço
   aponta para a câmera (a profundidade sai de uma imagem só). Quando o antebraço aparece com
   menos de `ENCURTADO` do comprimento calibrado, o cotovelo **segura o último valor confiável**
   e a saída diz por quê.
5. **Suavização, perda e volta** iguais às da I02: One Euro da P13 (0,5 Hz, beta 0,1), segurar
   0,3 s, voltar ao neutro (τ 0,25 s), rampa de 0,2 s na volta. Valem por ângulo: um braço fora
   da imagem volta ao neutro enquanto o tronco continua rastreado.

Uso: python tools/i04_corpo.py      (confere com um corpo sintético de palitos)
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

LACUNAS = ROOT / "docs/i04/lacunas.json"
# índices do Pose Landmarker (33 pontos)
NARIZ, OMBRO_E, OMBRO_D, COTOVELO_E, COTOVELO_D, PULSO_E, PULSO_D, QUADRIL_E, QUADRIL_D = 0, 11, 12, 13, 14, 15, 16, 23, 24
USADOS = [NARIZ, OMBRO_E, OMBRO_D, COTOVELO_E, COTOVELO_D, PULSO_E, PULSO_D, QUADRIL_E, QUADRIL_D]
VIS_MIN = 0.5
MARGEM = 0.02
SALTO_TRONCOS = 6.0        # comprimentos de tronco por segundo (um braço rápido faz ~3)
ENCURTADO = 0.6
COMPRIMENTO_TOL = 0.25     # osso 25% mais curto ou mais comprido que na calibração = ponto adivinhado
CONFIRMA = 3               # quadros seguidos coerentes para aceitar um ponto que pulou
NEUTRO_MAX_DESVIO = 3.0    # graus
DE_LADO_MAX = 20.0         # graus de giro do tronco aceitos na calibração
MIN_VALIDOS = 0.8
FAIXA = {"ombro_e": 180.0, "ombro_d": 180.0, "cotovelo_e": 150.0, "cotovelo_d": 150.0,
         "tronco_giro": 25.0, "tronco_incl": 12.0, "tronco_aceno": 15.0}   # graus = fim do parâmetro
NEUTRO = {k: 0.0 for k in FAIXA}


# ------------------------------------------------------------------ geometria

def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _norma(v):
    return math.sqrt(sum(x * x for x in v))


def _ang_vet(u, w):
    nu, nw = _norma(u), _norma(w)
    if nu < 1e-9 or nw < 1e-9:
        return None
    c = sum(a * b for a, b in zip(u, w)) / (nu * nw)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def _meio(a, b):
    return [(x + y) / 2 for x, y in zip(a, b)]


def angulos(mundo: dict[int, list[float]]) -> dict[str, float]:
    """ângulos de pontos de mundo já no sentido da câmera (x para a direita da imagem, y para
    cima, z para a câmera), como a P12 converte o MediaPipe."""
    r = {}
    tem = lambda *i: all(k in mundo for k in i)  # noqa: E731
    for lado, (o, c, p) in {"e": (OMBRO_E, COTOVELO_E, PULSO_E), "d": (OMBRO_D, COTOVELO_D, PULSO_D)}.items():
        if tem(o, c, p):
            a = _ang_vet(_sub(mundo[o], mundo[c]), _sub(mundo[p], mundo[c]))
            if a is not None:
                r[f"cotovelo_{lado}"] = 180 - a
        if tem(o, c, OMBRO_E, OMBRO_D, QUADRIL_E, QUADRIL_D):
            baixo = _sub(_meio(mundo[QUADRIL_E], mundo[QUADRIL_D]), _meio(mundo[OMBRO_E], mundo[OMBRO_D]))
            a = _ang_vet(_sub(mundo[c], mundo[o]), baixo)
            if a is not None:
                r[f"ombro_{lado}"] = a
    if tem(OMBRO_E, OMBRO_D):
        d = _sub(mundo[OMBRO_E], mundo[OMBRO_D])   # da direita para a esquerda da pessoa
        # positivo = a pessoa vira para a esquerda dela / inclina para a esquerda dela (como a cabeça na I01)
        r["tronco_giro"] = math.degrees(math.atan2(-d[2], d[0]))
        r["tronco_incl"] = math.degrees(math.atan2(-d[1], d[0]))
    if tem(OMBRO_E, OMBRO_D, QUADRIL_E, QUADRIL_D):
        cima = _sub(_meio(mundo[OMBRO_E], mundo[OMBRO_D]), _meio(mundo[QUADRIL_E], mundo[QUADRIL_D]))
        r["tronco_aceno"] = math.degrees(math.atan2(cima[2], cima[1]))   # positivo = inclina para a câmera
    return r


def _len2(img, a, b):
    return math.hypot(img[a][0] - img[b][0], img[a][1] - img[b][1])


# ------------------------------------------------------------------ confiança por ponto

class Confianca:
    """visibilidade + dentro da imagem + continuidade, por ponto."""

    def __init__(self):
        self.ultimo: dict[int, tuple[float, list[float]]] = {}
        self.candidato: dict[int, list[float]] = {}
        self.tronco = None   # comprimento 2D do tronco (fração da imagem), da calibração ou medido

    def avaliar(self, quadro: dict, t: float) -> dict[int, str]:
        """{índice: 'ok' | motivo}."""
        out = {}
        pts = quadro["pontos"]
        if self.tronco is None and all(k in pts for k in (OMBRO_E, OMBRO_D, QUADRIL_E, QUADRIL_D)):
            self.tronco = _len2({k: pts[k]["img"] for k in pts}, OMBRO_E, QUADRIL_E) or None
        for k in USADOS:
            p = pts.get(k)
            if p is None:
                out[k] = "faltou"
                continue
            x, y = p["img"][0], p["img"][1]
            if p["vis"] < VIS_MIN:
                out[k] = "invisível"
            elif not (-MARGEM <= x <= 1 + MARGEM and -MARGEM <= y <= 1 + MARGEM):
                out[k] = "fora da imagem"
            else:
                antes = self.ultimo.get(k)
                if antes and self.tronco:
                    dt = max(t - antes[0], 1e-3)
                    salto = math.hypot(x - antes[1][0], y - antes[1][1]) / self.tronco / dt
                    if salto > SALTO_TRONCOS:
                        # pulou em relação ao último ponto bom: só volta a valer se o quadro seguinte
                        # confirmar a posição nova (ponto adivinhado atrás de objeto pula todo quadro)
                        cand = self.candidato.get(k)
                        seguido = cand is not None and math.hypot(x - cand[1], y - cand[2]) / self.tronco / \
                            max(t - cand[0], 1e-3) <= SALTO_TRONCOS
                        n = cand[3] + 1 if seguido else 1
                        self.candidato[k] = [t, x, y, n]
                        if n < CONFIRMA:
                            out[k] = "pulou"
                            continue
                out[k] = "ok"
                self.candidato.pop(k, None)
                self.ultimo[k] = (t, [x, y])
        return out


# ------------------------------------------------------------------ calibração

class CalibracaoRecusada(ValueError):
    pass


def calibrar(quadros: list[dict]) -> dict:
    """2 s parado, de frente, braços soltos."""
    conf = Confianca()
    bons = []
    for q in quadros:
        if q is None:
            continue
        st = conf.avaliar(q, q["t"])
        if all(st[k] == "ok" for k in USADOS):
            bons.append(q)
    if len(bons) < MIN_VALIDOS * len(quadros):
        raise CalibracaoRecusada("não deu para ver ombros, cotovelos, pulsos e quadril o tempo todo; "
                                 "afaste-se até aparecer da cabeça ao quadril")
    angs = [angulos({k: q["pontos"][k]["mundo"] for k in USADOS}) for q in bons]
    chaves = set.intersection(*(set(a) for a in angs))
    vies = {k: sum(a[k] for a in angs) / len(angs) for k in chaves}
    mexeu = max(math.sqrt(sum((a[k] - vies[k]) ** 2 for a in angs) / len(angs)) for k in chaves)
    if mexeu > NEUTRO_MAX_DESVIO:
        raise CalibracaoRecusada(f"você mexeu ({mexeu:.1f}° de desvio); fique parado 2 s com os braços soltos")
    if abs(vies.get("tronco_giro", 0.0)) > DE_LADO_MAX:
        raise CalibracaoRecusada(f"o corpo está de lado ({vies['tronco_giro']:.0f}°); fique de frente para a câmera")
    img = [{k: q["pontos"][k]["img"] for k in USADOS} for q in bons]
    med = lambda a, b: sorted(_len2(i, a, b) for i in img)[len(img) // 2]  # noqa: E731
    mm = [{k: q["pontos"][k]["mundo"] for k in USADOS} for q in bons]
    med3 = lambda a, b: sorted(_norma(_sub(m[a], m[b])) for m in mm)[len(mm) // 2]  # noqa: E731
    return {"versao": 1, "vies": vies, "ruido": round(mexeu, 3),
            "ossos": {"braco_e": med3(OMBRO_E, COTOVELO_E), "antebraco_e": med3(COTOVELO_E, PULSO_E),
                      "braco_d": med3(OMBRO_D, COTOVELO_D), "antebraco_d": med3(COTOVELO_D, PULSO_D)},
            "tronco": med(OMBRO_E, QUADRIL_E),
            "antebraco": {"e": med(COTOVELO_E, PULSO_E), "d": med(COTOVELO_D, PULSO_D)}}


# ------------------------------------------------------------------ o rastreamento

ANG_PONTOS = {"cotovelo_e": (OMBRO_E, COTOVELO_E, PULSO_E), "cotovelo_d": (OMBRO_D, COTOVELO_D, PULSO_D),
              "ombro_e": (OMBRO_E, COTOVELO_E, OMBRO_D, QUADRIL_E, QUADRIL_D),
              "ombro_d": (OMBRO_D, COTOVELO_D, OMBRO_E, QUADRIL_E, QUADRIL_D),
              "tronco_giro": (OMBRO_E, OMBRO_D), "tronco_incl": (OMBRO_E, OMBRO_D),
              "tronco_aceno": (OMBRO_E, OMBRO_D, QUADRIL_E, QUADRIL_D)}


class Corpo:
    def __init__(self, calibracao: dict | None = None, espelhar: bool = True):
        self.cal = calibracao
        self.espelhar = espelhar
        self.conf = Confianca()
        if calibracao:
            self.conf.tronco = calibracao["tronco"]
        self.filtros = {k: i2.UmEuro(*i2.FILTRO_CABECA) for k in FAIXA}
        self.saida = dict(NEUTRO)
        self.visto: dict[str, float] = {}
        self.reentrada: dict[str, tuple[float, float]] = {}
        self.ultimo_t: float | None = None
        self._t_q: float | None = None
        self.avisos: dict[str, str] = {}
        self.seguidos = {k: CONFIRMA for k in FAIXA}   # quadros bons seguidos por ângulo

    def processar(self, quadro: dict | None, agora: float) -> dict:
        """quadro = {"t", "pontos": {i: {"img": [x, y], "vis", "mundo": [x, y, z]}}} ou None (ninguém).
        Devolve {"angulos": graus por nome, "avisos": {nome: motivo}}."""
        dt = 0.0 if self.ultimo_t is None else max(agora - self.ultimo_t, 0.0)
        self.avisos = {}
        alvo = {}
        if quadro is not None and quadro["t"] != self._t_q:
            dt_q = quadro["t"] - (self._t_q if self._t_q is not None else quadro["t"])
            self._t_q = quadro["t"]
            st = self.conf.avaliar(quadro, quadro["t"])
            bons = {k: quadro["pontos"][k]["mundo"] for k, s in st.items() if s == "ok"}
            angs = angulos(bons)
            for nome, v in angs.items():
                if self.cal:
                    v -= self.cal["vies"].get(nome, 0.0)
                if any(st[k] != "ok" for k in ANG_PONTOS[nome]):
                    continue
                if self.cal and nome[:-2] in ("cotovelo", "ombro"):
                    # quarta prova: o osso tem o comprimento da calibração (ponto adivinhado atrás de
                    # objeto costuma encurtar ou esticar o braço)
                    lado = nome[-1]
                    o, c, p_ = ANG_PONTOS[f"cotovelo_{lado}"]
                    errado = []
                    for osso, (a_, b_) in ((f"braco_{lado}", (o, c)), (f"antebraco_{lado}", (c, p_))):
                        if nome.startswith("ombro") and osso.startswith("ante"):
                            continue
                        L = _norma(_sub(bons[a_], bons[b_]))
                        if abs(L / self.cal["ossos"][osso] - 1) > COMPRIMENTO_TOL:
                            errado.append(osso)
                    if errado:
                        self.avisos[nome] = "comprimento do osso não bate (" + ", ".join(errado) + ")"
                        continue
                if nome.startswith("cotovelo") and self.cal:
                    lado = nome[-1]
                    p = quadro["pontos"]
                    img = {k: p[k]["img"] for k in (ANG_PONTOS[nome][1], ANG_PONTOS[nome][2])}
                    razao = _len2(img, ANG_PONTOS[nome][1], ANG_PONTOS[nome][2]) / max(self.cal["antebraco"][lado], 1e-9)
                    if razao < ENCURTADO:
                        self.avisos[nome] = f"antebraço apontado para a câmera ({razao:.0%} do comprimento): segurando"
                        continue
                # quarentena: depois de qualquer falha, o ângulo só volta com CONFIRMA quadros bons
                # seguidos (um ponto adivinhado às vezes passa nas quatro provas por acaso, mas não
                # três vezes seguidas)
                self.seguidos[nome] += 1
                if self.seguidos[nome] < CONFIRMA:
                    self.avisos[nome] = "esperando confirmar"
                    continue
                f = self.filtros[nome]
                if agora - self.visto.get(nome, -math.inf) > i2.SEGURA_S + 1e-9:
                    f.zerar()
                    self.reentrada[nome] = (agora, self.saida[nome])
                alvo[nome] = f.filtrar(v, dt_q)
                self.visto[nome] = agora
            for nome in FAIXA:
                if nome not in alvo and self.avisos.get(nome) != "esperando confirmar":
                    self.seguidos[nome] = 0
                if nome not in alvo and nome not in self.avisos:
                    ruins = sorted({st[k] for k in ANG_PONTOS[nome] if st[k] != "ok"})
                    if ruins:
                        self.avisos[nome] = "ponto " + ", ".join(ruins)
        for nome in FAIXA:
            if nome in alvo:
                v = alvo[nome]
                if nome in self.reentrada:
                    t0, v0 = self.reentrada[nome]
                    u = (agora - t0) / i2.REENTRADA_S
                    if u >= 1:
                        del self.reentrada[nome]
                    else:
                        v = v0 + (v - v0) * u * u * (3 - 2 * u)
                self.saida[nome] = v
            elif nome in self.avisos and self.avisos[nome].startswith("antebraço"):
                self.visto[nome] = agora   # segura o último valor confiável enquanto encurtado
            elif agora - self.visto.get(nome, -math.inf) > i2.SEGURA_S + 1e-9:
                g = 1 - math.exp(-dt / i2.VOLTA_TAU_S) if dt > 0 else 0.0
                self.saida[nome] += (NEUTRO[nome] - self.saida[nome]) * g
                self.reentrada.pop(nome, None)
        self.ultimo_t = agora
        return {"angulos": dict(self.saida), "avisos": dict(self.avisos)}

    def para_catalogo(self, angs: dict[str, float]) -> dict[str, float]:
        """ids da H01 (corpo.angulo_*) e osso a osso para o rig (D06), em -1..1 / 0..1."""
        s = -1.0 if self.espelhar else 1.0
        cl = lambda v, lo=-1.0, hi=1.0: min(max(v, lo), hi)  # noqa: E731
        lado = {"e": "d", "d": "e"} if self.espelhar else {"e": "e", "d": "d"}
        out = {"corpo.angulo_x": cl(s * angs["tronco_giro"] / FAIXA["tronco_giro"]),
               "corpo.angulo_y": cl(angs["tronco_aceno"] / FAIXA["tronco_aceno"]),
               "corpo.angulo_z": cl(s * angs["tronco_incl"] / FAIXA["tronco_incl"])}
        for p in ("e", "d"):
            out[f"rig.braco_{lado[p]}"] = cl(angs[f"ombro_{p}"] / FAIXA[f"ombro_{p}"], 0, 1)
            out[f"rig.antebraco_{lado[p]}"] = cl(angs[f"cotovelo_{p}"] / FAIXA[f"cotovelo_{p}"], 0, 1)
        return out


# ------------------------------------------------------------------ corpo sintético (palitos)

def corpo_sintetico(t, ombro_e=10.0, ombro_d=10.0, cotovelo_e=0.0, cotovelo_d=0.0, giro=0.0, incl=0.0,
                    antebraco_frente_e=False, desloc_x=0.0, rng=None, ruido=0.002, vies_cotovelo=0.0,
                    tampados=(), fora=()):
    """pose de frente a 1,25 m; ângulos em graus. Devolve o quadro no formato do MediaPipe."""
    rng = rng or random.Random(0)
    g, i = math.radians(giro), -math.radians(incl)
    larg, tronco, braco, ante = 0.36, 0.5, 0.28, 0.25

    def gira(p):  # giro em y e inclinação em z, em volta do meio do quadril
        x, y, z = p
        x, y = x * math.cos(i) - y * math.sin(i), x * math.sin(i) + y * math.cos(i)
        x, z = x * math.cos(g) + z * math.sin(g), -x * math.sin(g) + z * math.cos(g)
        return [x + desloc_x, y, z]
    P = {QUADRIL_E: [larg * 0.4, 0, 0], QUADRIL_D: [-larg * 0.4, 0, 0],
         OMBRO_E: [larg / 2, tronco, 0], OMBRO_D: [-larg / 2, tronco, 0], NARIZ: [0, tronco + 0.2, 0.08]}
    for lado, sx, om, co, frente in (("e", 1, ombro_e, cotovelo_e, antebraco_frente_e), ("d", -1, ombro_d, cotovelo_d, False)):
        o = P[OMBRO_E if sx > 0 else OMBRO_D]
        a = math.radians(om)
        c = [o[0] + sx * braco * math.sin(a), o[1] - braco * math.cos(a), 0.0]
        if frente:   # antebraço na direção da câmera
            b = math.radians(co + vies_cotovelo)
            dirb = [sx * math.sin(a), -math.cos(a), 0.0]
            w = [c[0] + ante * (math.cos(b) * dirb[0]), c[1] + ante * math.cos(b) * dirb[1], ante * math.sin(b)]
        else:
            b = a + math.radians(co + vies_cotovelo)
            w = [c[0] + sx * ante * math.sin(b), c[1] - ante * math.cos(b), 0.0]
        P[COTOVELO_E if sx > 0 else COTOVELO_D] = c
        P[PULSO_E if sx > 0 else PULSO_D] = w
    pts = {}
    for k, p in P.items():
        m = gira(p)
        z = 1.25 - m[2]
        f = 0.9   # distância focal em fração da altura da imagem
        x, y = 0.5 + f * m[0] / z * 0.75, 0.85 - f * m[1] / z   # x da imagem cresce com o x do mundo
        vis = 0.95
        img = [x + rng.gauss(0, ruido), y + rng.gauss(0, ruido)]
        mundo = [m[0] + rng.gauss(0, ruido), m[1] + rng.gauss(0, ruido), m[2] + rng.gauss(0, ruido)]
        if k in tampados:   # MediaPipe: atrás do objeto, "visível" mas adivinhado (pula)
            u, v = rng.uniform(-1, 1), rng.uniform(-1, 1)
            img = [img[0] + 0.15 * u, img[1] + 0.15 * v]
            mundo = [mundo[0] + 0.25 * u, mundo[1] - 0.25 * v, mundo[2]]   # o mesmo erro, no mundo
            vis = 0.8
        if k in fora:
            img = [1.2, img[1]]
            vis = 0.7
        pts[k] = {"img": img, "vis": vis, "mundo": mundo}
    return {"t": t, "pontos": pts}


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    rng = random.Random(5)
    neutro = [corpo_sintetico(k / 30, rng=rng, vies_cotovelo=6.0) for k in range(60)]
    cal = calibrar(neutro)
    if abs(cal["vies"]["cotovelo_e"] - 6.0) > 1.0 or abs(cal["vies"]["ombro_e"] - 10.0) > 1.0:
        erros.append(f"calibração: viés {cal['vies']}")
    # recusas
    for nome, quadros in {
        "mexeu": [corpo_sintetico(k / 30, ombro_e=10 + 15 * math.sin(k / 4), rng=rng) for k in range(60)],
        "de lado": [corpo_sintetico(k / 30, giro=40, rng=rng) for k in range(60)],
        "faltou ponto": [corpo_sintetico(k / 30, rng=rng, fora=(PULSO_E,)) for k in range(60)],
    }.items():
        try:
            calibrar(quadros)
            erros.append(f"calibração deveria recusar: {nome}")
        except CalibracaoRecusada:
            pass
    # 1. ângulos depois da calibração: cotovelo 90° lido como ~90°, braço levantado 90° como ~80 (90 - viés 10)
    c = Corpo(cal)
    for k in range(30):
        out = c.processar(corpo_sintetico(k / 30, ombro_e=90, cotovelo_e=90, rng=rng, vies_cotovelo=6.0), k / 30)
    a = out["angulos"]
    if abs(a["cotovelo_e"] - 90) > 3 or abs(a["ombro_e"] - 80) > 3:
        erros.append(f"ângulos calibrados: cotovelo {a['cotovelo_e']:.1f}, ombro {a['ombro_e']:.1f}")
    # 2. giro e inclinação do tronco
    c = Corpo(cal)
    for k in range(30):
        out = c.processar(corpo_sintetico(k / 30, giro=20, incl=-8, rng=rng, vies_cotovelo=6.0), k / 30)
    if abs(out["angulos"]["tronco_giro"] - 20) > 2 or abs(out["angulos"]["tronco_incl"] + 8) > 2:
        erros.append(f"tronco: giro {out['angulos']['tronco_giro']:.1f}, incl {out['angulos']['tronco_incl']:.1f}")
    # 3. oclusão: pulso esquerdo atrás de um objeto (MediaPipe diz visível e adivinha): não entra
    c = Corpo(cal)
    for k in range(30):
        c.processar(corpo_sintetico(k / 30, cotovelo_e=40, rng=rng, vies_cotovelo=6.0), k / 30)
    antes = c.saida["cotovelo_e"]
    serie = []
    for k in range(30, 60):
        out = c.processar(corpo_sintetico(k / 30, cotovelo_e=40, rng=rng, vies_cotovelo=6.0, tampados=(PULSO_E,)), k / 30)
        serie.append(out["angulos"]["cotovelo_e"])
    # enquanto tampado: segura o valor bom por 0,3 s e depois só desce para o neutro, sem pular
    curto = max(abs(v - antes) for v in serie[:8])
    sobe = max(b_ - a_ for a_, b_ in zip(serie, serie[1:]))
    if curto > 2.0 or sobe > 0.5:
        erros.append(f"oclusão: andou {curto:.1f}° nos primeiros 0,27 s, subiu {sobe:.1f}° num quadro")
    if not out["avisos"].get("cotovelo_e"):
        erros.append(f"oclusão: aviso {out['avisos']}")
    # 3b. taxa: em 50 sementes, quantos quadros com o pulso adivinhado (visibilidade 0,8) entram
    taxa = taxa_oclusao(50)
    if taxa > 0.02:
        erros.append(f"oclusão: {taxa:.1%} dos quadros adivinhados entraram (máximo 2%)")
    # 4. braço fora da imagem: só ele volta ao neutro; o tronco segue
    c = Corpo(cal)
    for k in range(30):
        c.processar(corpo_sintetico(k / 30, giro=15, ombro_e=60, rng=rng, vies_cotovelo=6.0), k / 30)
    for k in range(30, 90):
        out = c.processar(corpo_sintetico(k / 30, giro=15, ombro_e=60, rng=rng, vies_cotovelo=6.0,
                                          fora=(COTOVELO_E, PULSO_E)), k / 30)
    if abs(out["angulos"]["ombro_e"]) > 3 or abs(out["angulos"]["tronco_giro"] - 15) > 2:
        erros.append(f"braço fora: ombro_e {out['angulos']['ombro_e']:.1f} (devia ir a 0), giro {out['angulos']['tronco_giro']:.1f}")
    if "fora da imagem" not in out["avisos"].get("ombro_e", ""):
        erros.append(f"braço fora: aviso {out['avisos']}")
    # 5. antebraço para a câmera: segura o último cotovelo bom, com aviso
    c = Corpo(cal)
    for k in range(30):
        c.processar(corpo_sintetico(k / 30, cotovelo_e=30, rng=rng, vies_cotovelo=6.0), k / 30)
    bom = c.saida["cotovelo_e"]
    for k in range(30, 60):
        out = c.processar(corpo_sintetico(k / 30, cotovelo_e=70, antebraco_frente_e=True, rng=rng, vies_cotovelo=6.0),
                          k / 30)
    if abs(out["angulos"]["cotovelo_e"] - bom) > 1e-9 or "câmera" not in out["avisos"].get("cotovelo_e", ""):
        erros.append(f"antebraço para a câmera: {out['angulos']['cotovelo_e']:.1f} vs {bom:.1f}, {out['avisos']}")
    # 6. ninguém na imagem por 2 s e volta: neutro, sem salto, sem NaN
    c = Corpo(cal)
    serie = []
    for k in range(180):
        q = None if 60 <= k < 120 else corpo_sintetico(k / 30, ombro_e=70, rng=rng, vies_cotovelo=6.0)
        serie.append(c.processar(q, k / 30)["angulos"]["ombro_e"])
    if abs(serie[119]) > 0.05 * abs(serie[59]):
        erros.append(f"perda: ombro em {serie[119]:.1f} depois de 2 s")
    salto = max(abs(b - a) for a, b in zip(serie[118:150], serie[119:151]))
    if salto > 0.3 * abs(serie[59]):
        erros.append(f"volta: salto de {salto:.1f}°")
    if any(not math.isfinite(v) for v in serie):
        erros.append("apareceu NaN")
    # 7. espelho: braço esquerdo da pessoa vira o direito do personagem
    m = Corpo(cal).para_catalogo({**NEUTRO, "ombro_e": 90.0})
    if not (m["rig.braco_d"] > 0.4 and m["rig.braco_e"] == 0):
        erros.append(f"espelho: {m}")
    return erros


def taxa_oclusao(sementes: int) -> float:
    """fração dos quadros com o pulso tampado (MediaPipe 'vê' e adivinha) que entram no cotovelo."""
    aceitos = total = 0
    for sem in range(sementes):
        rng = random.Random(1000 + sem)
        cal = calibrar([corpo_sintetico(k / 30, rng=rng, vies_cotovelo=6.0) for k in range(60)])
        c = Corpo(cal)
        for k in range(30):
            c.processar(corpo_sintetico(k / 30, cotovelo_e=40, rng=rng, vies_cotovelo=6.0), k / 30)
        for k in range(30, 60):
            out = c.processar(corpo_sintetico(k / 30, cotovelo_e=40, rng=rng, vies_cotovelo=6.0,
                                              tampados=(PULSO_E,)), k / 30)
            total += 1
            aceitos += not out["avisos"].get("cotovelo_e")
    return aceitos / total


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"i04": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=True))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
