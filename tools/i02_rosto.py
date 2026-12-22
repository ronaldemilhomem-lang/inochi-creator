#!/usr/bin/env python3
"""I02 (rascunho): rastreamento facial — calibração, suavização, perda e reconexão.

Recebe as amostras do protocolo da I01 (qualquer provedor) e entrega os valores dos ids do
catálogo da H01, prontos para os parâmetros.

1. **Calibração guiada** (a P11 mostrou que nenhum rastreador acerta escala nem eixos, e a I01
   deixou os sinais de cada app sem medir). Ela tem quatro passos:
   - "neutro": 2 s parado, olhando a tela. Dá a pose de descanso da cabeça e o descanso de cada
     expressão.
   - "vire para a sua esquerda", "levante o queixo" e "incline a cabeça para a esquerda", cada
     um até onde for confortável, segurando 1 s. Cada passo diz **qual eixo do app** mexeu e
     **com que sinal**. Assim a convenção de qualquer app sai medida, sem tabela, como a P11 fez
     entre as 24 trocas de eixo. O tamanho do movimento vira a escala daquele eixo: o máximo
     confortável chega ao fim do parâmetro.
   - "feche os olhos" (opcional): o máximo da piscada. A P11 viu o MediaPipe dar só 0,73 a 0,76
     com o olho fechado. Sem esse passo vale 0,75.
   A calibração recusa e diz o motivo quando a pessoa mexeu no neutro, quando o rosto sumiu,
   quando o movimento foi pequeno, quando é ambíguo (dois eixos mexeram parecido) ou quando dois
   passos caíram no mesmo eixo.
2. **Suavização**: One Euro por canal (P13), rodando na chegada de cada amostra. Cabeça: 0,5 Hz,
   beta 0,1, derivada 1 Hz. Expressões: 0,5 Hz, beta 1.
3. **Perda**: sem amostra (ou sem aquele canal), o valor fica parado por 0,3 s e depois volta ao
   neutro do catálogo com constante de tempo de 0,25 s. Nunca congela para sempre e nunca dá NaN.
4. **Reconexão**: quando volta, os filtros recomeçam (sem velocidade velha) e a saída vai do valor
   atual ao rastreado em 0,2 s, sem salto.

Uso: python tools/i02_rosto.py      (confere com séries sintéticas, inclusive 10 min com quedas)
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
import h01_catalogo as h1  # noqa: E402
import i01_provedor as i1  # noqa: E402

LACUNAS = ROOT / "docs/i02/lacunas.json"
EIXOS = ("giro", "aceno", "inclinacao")
PASSOS = {"vire_esquerda": "giro", "levante_queixo": "aceno", "incline_esquerda": "inclinacao"}
FILTRO_CABECA = (0.5, 0.1, 1.0)     # P13: corte mínimo (Hz), beta, corte da derivada (Hz)
FILTRO_FORMA = (0.5, 1.0, 1.0)
SEGURA_S = 0.3
VOLTA_TAU_S = 0.25
REENTRADA_S = 0.2
PISCADA_MAX_PADRAO = 0.75           # P11: olho fechado no MediaPipe deu 0,73 a 0,76
NEUTRO_MAX_DESVIO = 2.0             # graus de desvio padrão aceitos no passo neutro
MIN_MOVIMENTO = 8.0                 # graus: menos que isso não dá para saber o eixo
AMBIGUO = 0.6                       # segundo eixo com mais de 60% do primeiro = ambíguo
MIN_VALIDAS = 0.8


# ------------------------------------------------------------------ One Euro (igual ao ivt_filtros.d da P13)

class UmEuro:
    def __init__(self, min_corte, beta, corte_d=1.0):
        self.min_corte, self.beta, self.corte_d = min_corte, beta, corte_d
        self.zerar()

    def zerar(self):
        self.xa, self.dxa = math.nan, 0.0

    @staticmethod
    def _alfa(corte, dt):
        tau = 1.0 / (2 * math.pi * corte)
        return 1.0 / (1.0 + tau / dt)

    def filtrar(self, x, dt):
        if math.isnan(x):
            return self.xa
        if math.isnan(self.xa) or dt <= 0:
            if math.isnan(self.xa):
                self.xa, self.dxa = x, 0.0
            return self.xa
        dx = (x - self.xa) / dt
        self.dxa += self._alfa(self.corte_d, dt) * (dx - self.dxa)
        corte = self.min_corte + self.beta * abs(self.dxa)
        self.xa += self._alfa(corte, dt) * (x - self.xa)
        return self.xa


# ------------------------------------------------------------------ calibração

class CalibracaoRecusada(ValueError):
    pass


def _media(v):
    return sum(v) / len(v)


def _desvio(v):
    m = _media(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def _ok(amostras):
    return [a for a in amostras if a["estado"] == "ok"]


def calibrar(passos: dict[str, list[dict]]) -> dict:
    """passos: {"neutro": [amostras], "vire_esquerda": [...], ...}. As amostras do segundo final de
    cada passo de pose (a pessoa segurando). Devolve a calibração ou levanta CalibracaoRecusada."""
    neutro = passos.get("neutro") or []
    boas = _ok(neutro)
    if not neutro or len(boas) < MIN_VALIDAS * len(neutro):
        raise CalibracaoRecusada("neutro: o rosto sumiu em muitos quadros; olhe para a câmera com boa luz")
    cab = {e: [a["canais"][f"cabeca.{e}"] for a in boas if f"cabeca.{e}" in a["canais"]] for e in EIXOS}
    if any(len(v) < MIN_VALIDAS * len(boas) for v in cab.values()):
        raise CalibracaoRecusada("neutro: este app não manda a pose da cabeça")
    mexeu = {e: _desvio(v) for e, v in cab.items()}
    if max(mexeu.values()) > NEUTRO_MAX_DESVIO:
        raise CalibracaoRecusada(f"neutro: a cabeça mexeu ({max(mexeu.values()):.1f}° de desvio); fique parado 2 s")
    base_cab = {e: _media(v) for e, v in cab.items()}
    formas = {}
    for a in boas:
        for k, v in a["canais"].items():
            if not k.startswith("cabeca."):
                formas.setdefault(k, []).append(v)
    base_formas = {k: _media(v) for k, v in formas.items()}
    # passos de pose: qual eixo do app mexeu, com que sinal e quanto
    mapa, escala, usados = {}, {}, {}
    for passo, eixo in PASSOS.items():
        amostras = passos.get(passo)
        if amostras is None:
            raise CalibracaoRecusada(f"falta o passo '{passo}'")
        b = [a for a in _ok(amostras) if all(f"cabeca.{e}" in a["canais"] for e in EIXOS)]
        if len(b) < MIN_VALIDAS * len(amostras):
            raise CalibracaoRecusada(f"{passo}: o rosto sumiu; não vire tanto que a câmera perca o rosto")
        delta = {e: _media([a["canais"][f"cabeca.{e}"] for a in b]) - base_cab[e] for e in EIXOS}
        ordem = sorted(EIXOS, key=lambda e: -abs(delta[e]))
        maior, segundo = abs(delta[ordem[0]]), abs(delta[ordem[1]])
        if maior < MIN_MOVIMENTO:
            raise CalibracaoRecusada(f"{passo}: movimento pequeno ({maior:.1f}°); vá até onde for confortável")
        if segundo > AMBIGUO * maior:
            raise CalibracaoRecusada(f"{passo}: dois eixos mexeram parecido ({ordem[0]} e {ordem[1]}); faça só esse movimento")
        if ordem[0] in usados:
            raise CalibracaoRecusada(f"{passo} e {usados[ordem[0]]} mexeram o mesmo eixo do app")
        usados[ordem[0]] = passo
        mapa[eixo] = (ordem[0], 1.0 if delta[ordem[0]] > 0 else -1.0)
        escala[eixo] = maior
    piscada = {}
    fechado = passos.get("feche_os_olhos")
    if fechado:
        b = _ok(fechado)
        for lado in ("Left", "Right"):
            v = [a["canais"][f"eyeBlink{lado}"] for a in b if f"eyeBlink{lado}" in a["canais"]]
            if v and _media(v) - base_formas.get(f"eyeBlink{lado}", 0) > 0.2:
                piscada[lado] = _media(v)
    return {"versao": 1, "base_cabeca": base_cab, "mapa": mapa, "escala": escala,
            "base_formas": base_formas, "piscada_max": piscada,
            "ruido_neutro": {e: round(v, 3) for e, v in mexeu.items()}}


def aplicar_calibracao(a: dict, cal: dict) -> dict:
    """amostra da I01 -> amostra calibrada: cabeça relativa ao neutro, nos eixos certos, e piscada
    de 0 (olho aberto em descanso) a 1 (fechado)."""
    c = a["canais"]
    out = dict(a)
    novo = {}
    for eixo, (fonte, sinal) in cal["mapa"].items():
        k = f"cabeca.{fonte}"
        if k in c:
            novo[f"cabeca.{eixo}"] = sinal * (c[k] - cal["base_cabeca"][fonte])
    for k, v in c.items():
        if k.startswith("cabeca."):
            continue
        if k.startswith("eyeBlink"):
            lado = k[len("eyeBlink"):]
            base = cal["base_formas"].get(k, 0.0)
            topo = cal["piscada_max"].get(lado, PISCADA_MAX_PADRAO)
            v = (v - base) / max(topo - base, 1e-3)
        novo[k] = min(max(v, 0.0), 1.0)
    out["canais"] = novo
    return out


# ------------------------------------------------------------------ o rastreamento

class Rosto:
    """amostras da I01 -> valores dos ids da H01, com filtro, perda e volta."""

    def __init__(self, calibracao: dict | None = None, espelhar: bool = True):
        self.cal = calibracao
        self.espelhar = espelhar
        cat = h1.carregar()["parametros"]
        self.neutro = {}
        for p in cat:
            if p.get("rastreamento") and "gerado" not in p["rastreamento"]["fonte"]:
                self.neutro[p["id"]] = 1.0 if p["id"].endswith(".abrir") and p["id"].startswith("olho") else p["neutro"]
        self.filtros: dict[str, UmEuro] = {}
        self.saida = dict(self.neutro)
        self.visto: dict[str, float] = {}       # último instante com valor rastreado, por id
        self.ultimo_t: float | None = None
        self.reentrada: dict[str, tuple[float, float]] = {}  # id -> (início, valor de partida)
        self.perdido = True
        self.contagem = {"amostras": 0, "perdas": 0, "voltas": 0}

    def _filtro(self, canal):
        if canal not in self.filtros:
            p = FILTRO_CABECA if canal.startswith("cabeca.") else FILTRO_FORMA
            self.filtros[canal] = UmEuro(*p)
        return self.filtros[canal]

    def processar(self, a: dict, agora: float) -> dict:
        """chamado a cada quadro com o que o Gerente da I01 devolve. Devolve {id: valor}."""
        dt = 0.0 if self.ultimo_t is None else max(agora - self.ultimo_t, 0.0)
        nova = a["estado"] == "ok" and a["t"] != getattr(self, "_t_amostra", None)
        alvo = {}
        if nova:
            self._t_amostra = a["t"]
            self.contagem["amostras"] += 1
            if self.perdido:
                self.contagem["voltas"] += 1
                for f in self.filtros.values():
                    f.zerar()
            self.perdido = False
            am = aplicar_calibracao(a, self.cal) if self.cal else a
            filtrado = dict(am)
            dt_am = a["t"] - getattr(self, "_t_ant", a["t"])
            self._t_ant = a["t"]
            filtrado["canais"] = {k: self._filtro(k).filtrar(v, dt_am) for k, v in am["canais"].items()}
            alvo = i1.para_catalogo(filtrado, self.espelhar, escalas=self._escalas())
            for k in alvo:
                if agora - self.visto.get(k, -math.inf) > SEGURA_S + 1e-9:   # estava perdido: entra suave
                    self.reentrada[k] = (agora, self.saida.get(k, self.neutro.get(k, 0.0)))
                self.visto[k] = agora
        elif a["estado"] != "ok" and not self.perdido:
            self.perdido = True
            self.contagem["perdas"] += 1
        for k, neutro in self.neutro.items():
            if k in alvo:
                v = alvo[k]
                if k in self.reentrada:
                    t0, v0 = self.reentrada[k]
                    u = (agora - t0) / REENTRADA_S
                    if u >= 1:
                        del self.reentrada[k]
                    else:
                        s = u * u * (3 - 2 * u)
                        v = v0 + (v - v0) * s
                self.saida[k] = v
            elif agora - self.visto.get(k, -math.inf) > SEGURA_S + 1e-9:
                ganho = 1 - math.exp(-dt / VOLTA_TAU_S) if dt > 0 else 0.0
                self.saida[k] += (neutro - self.saida[k]) * ganho
                self.reentrada.pop(k, None)
        self.ultimo_t = agora
        return dict(self.saida)

    def _escalas(self):
        if not self.cal:
            return None
        return {e: self.cal["escala"][e] for e in EIXOS}


# ------------------------------------------------------------------ séries sintéticas

def _amostra(t, giro=0.0, aceno=0.0, incl=0.0, piscada=0.1, boca=0.0, estado="ok", app=None):
    """amostra I01 do jeito que um app com eixos 'app' (perm, sinais) mandaria."""
    real = {"giro": giro, "aceno": aceno, "inclinacao": incl}
    cab = {}
    if app:
        for eixo, (fonte, sinal) in app.items():
            cab[fonte] = sinal * real[eixo]
    else:
        cab = real
    a = i1.normalizar(t, {"eyeBlinkLeft": piscada, "eyeBlinkRight": piscada, "jawOpen": boca}, cab)
    a["estado"] = estado
    if estado != "ok":
        a["canais"] = {}
    return a


def roteiro_calibracao(app=None, rng=None, ruido=0.3, neutro_desloc=(4.0, -3.0, 1.0), mexe_no_neutro=0.0,
                       amplitude=(25.0, 15.0, 18.0)):
    rng = rng or random.Random(1)
    n0 = neutro_desloc

    def serie(n, t0, g, ac, inc, pisc=0.12):
        out = []
        for k in range(n):
            j = mexe_no_neutro * math.sin(k / 3)
            out.append(_amostra(t0 + k / 30, n0[0] + g + j + rng.gauss(0, ruido), n0[1] + ac + rng.gauss(0, ruido),
                                n0[2] + inc + rng.gauss(0, ruido), pisc + rng.gauss(0, 0.01), app=app))
        return out
    return {"neutro": serie(60, 0, 0, 0, 0), "vire_esquerda": serie(30, 3, amplitude[0], 0, 0),
            "levante_queixo": serie(30, 5, 0, amplitude[1], 0), "incline_esquerda": serie(30, 7, 0, 0, amplitude[2]),
            "feche_os_olhos": serie(30, 9, 0, 0, 0, pisc=0.74)}


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    # 1. calibração acha os eixos e sinais de um app com eixos trocados e invertidos
    app = {"giro": ("aceno", -1.0), "aceno": ("giro", 1.0), "inclinacao": ("inclinacao", -1.0)}
    cal = calibrar(roteiro_calibracao(app))
    esperado = {"giro": ("aceno", -1.0), "aceno": ("giro", 1.0), "inclinacao": ("inclinacao", -1.0)}
    if cal["mapa"] != esperado:
        erros.append(f"calibração achou {cal['mapa']}, esperava {esperado}")
    if any(abs(cal["escala"][e] - a) > 1.0 for e, a in zip(EIXOS, (25.0, 15.0, 18.0))):
        erros.append(f"escala {cal['escala']}")
    r = aplicar_calibracao(_amostra(0, 4 + 10, -3, 1, app=app), cal)
    if abs(r["canais"]["cabeca.giro"] - 10) > 0.6 or abs(r["canais"]["cabeca.aceno"]) > 0.6:
        erros.append(f"amostra calibrada: {r['canais']}")
    if abs(r["canais"]["eyeBlinkLeft"]) > 0.05:
        erros.append("piscada em descanso deveria virar ~0")
    if abs(aplicar_calibracao(_amostra(0, 4, -3, 1, piscada=0.74, app=app), cal)["canais"]["eyeBlinkLeft"] - 1) > 0.05:
        erros.append("olho fechado (0,74 no app) deveria virar ~1")
    # 2. recusas com motivo
    recusas = {
        "mexeu no neutro": roteiro_calibracao(mexe_no_neutro=6.0),
        "pequeno": roteiro_calibracao(amplitude=(5.0, 15.0, 18.0)),
    }
    amb = roteiro_calibracao()
    amb["vire_esquerda"] = [_amostra(3 + k / 30, 4 + 20, -3 + 16, 1) for k in range(30)]
    recusas["ambíguo"] = amb
    sumiu = roteiro_calibracao()
    sumiu["neutro"] = [_amostra(k / 30, estado="perdido") for k in range(60)]
    recusas["sumiu"] = sumiu
    for nome, roteiro in recusas.items():
        try:
            calibrar(roteiro)
            erros.append(f"calibração deveria recusar: {nome}")
        except CalibracaoRecusada:
            pass
    # 3. suavização: parado com ruído perde tremor; degrau chega rápido
    rng = random.Random(3)
    ro = Rosto(cal)
    saida = []
    for k in range(300):
        t = k / 30
        saida.append(ro.processar(aplicar_inversa(app, t, 0.0, rng.gauss(0, 0.5)), t)["cabeca.angulo_x"])
    tremor_in = 0.5 / cal["escala"]["giro"]
    tremor_out = _desvio(saida[60:])
    if not tremor_out < 0.6 * tremor_in:
        erros.append(f"suavização: tremor {tremor_out:.4f} vs entrada {tremor_in:.4f}")
    # 4. perda e volta
    ro = Rosto(cal)
    log = []
    for k in range(240):
        t = k / 30
        estado = "perdido" if 60 <= k < 120 else "ok"
        log.append(ro.processar(aplicar_inversa(app, t, 20.0, 0.0, estado), t))
    giro = [x["cabeca.angulo_x"] for x in log]
    if any(not math.isfinite(v) for x in log for v in x.values()):
        erros.append("perda: apareceu valor não finito")
    alto = giro[59]
    if abs(giro[59 + round(SEGURA_S * 30)] - alto) > 1e-9 or abs(giro[60 + round(SEGURA_S * 30)] - alto) < 1e-6:
        erros.append("perda: deveria segurar 0,3 s")
    if abs(giro[119]) > 0.05 * abs(alto):
        erros.append(f"perda: depois de 2 s deveria estar no neutro, está em {giro[119]:.3f}")
    saltos = [abs(b - a) for a, b in zip(giro[118:140], giro[119:141])]
    if max(saltos) > 0.25 * abs(alto):
        erros.append(f"volta: salto de {max(saltos):.3f} num quadro (alvo {alto:.3f})")
    if abs(giro[120 + int(0.4 * 30)] - alto) > 0.05 * abs(alto):
        erros.append(f"volta: 0,4 s depois deveria estar no rastreado ({giro[132]:.3f} vs {alto:.3f})")
    if ro.contagem["perdas"] != 1 or ro.contagem["voltas"] != 2:
        erros.append(f"contagem {ro.contagem}")
    # 5. dez minutos com quedas aleatórias: sempre finito e dentro da faixa
    erros += dez_minutos(cal, app)
    return erros


def aplicar_inversa(app, t, giro, ruido, estado="ok"):
    return _amostra(t, 4 + giro + ruido, -3, 1, app=app, estado=estado)


def dez_minutos(cal, app, segundos=600, semente=11) -> list[str]:
    rng = random.Random(semente)
    ro = Rosto(cal)
    perdido_ate = -1.0
    fora = 0
    for k in range(int(segundos * 30)):
        t = k / 30
        if t > perdido_ate and rng.random() < 0.002:
            perdido_ate = t + rng.uniform(0.1, 5.0)
        g = 25 * math.sin(t * 0.7) + rng.gauss(0, 0.5)
        estado = "perdido" if t <= perdido_ate else "ok"
        if estado == "ok" and rng.random() < 0.001:
            a = _amostra(t, math.nan, app=app)   # app mandou NaN: a I01 já descarta
        else:
            a = _amostra(t, 4 + g, -3 + 5 * math.sin(t), 1, piscada=0.1 + 0.6 * (math.sin(t * 2) > 0.95), app=app,
                         estado=estado)
        for i, v in ro.processar(a, t).items():
            if not math.isfinite(v) or not -1.0001 <= v <= 1.0001:
                fora += 1
    out = []
    if fora:
        out.append(f"dez minutos: {fora} valores não finitos ou fora da faixa")
    if ro.contagem["perdas"] < 3:
        out.append(f"dez minutos: só {ro.contagem['perdas']} perdas simuladas")
    return out


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"i02": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=True))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
