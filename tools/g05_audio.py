#!/usr/bin/env python3
"""G05 (rascunho): áudio — forma de onda, seek e relógio mestre.

Hoje o editor nem liga o áudio do SDL (`SDL_INIT_EVERYTHING & ~SDL_INIT_AUDIO`) e a exportação de
vídeo sai com `-an`. Este rascunho define as três peças que a G05 pede e as confere:

- **Tempo:** o tique da P07 (1/705.600.000 s) divide as taxas de áudio comuns (8 a 192 kHz), então
  amostra ↔ tique ↔ quadro é conta inteira, sem arredondar.
- **Forma de onda** (`Onda`): pirâmide de mínimo/máximo por blocos (256 amostras, depois ×4). A
  consulta de uma faixa de tempo em N pixels devolve, para cada pixel, o mínimo e o máximo
  **exatos** das amostras daquele pixel (blocos inteiros da pirâmide + amostras soltas nas
  bordas), com custo proporcional aos pixels, não à duração.
- **Relógio mestre** (AN06, decidido: o áudio manda; tolerância ≤ 1 quadro a 60 qps em 10 min):
  `RelogioAudio` conta as amostras que o dispositivo consumiu e interpola entre os callbacks pelo
  relógio do sistema, sem nunca andar para trás nem passar do que o dispositivo já tocou mais um
  período. Sem dispositivo (exportação), o relógio é o contador de amostras.
- **Seek:** em tique, quadro ou amostra; vai para a amostra exata e zera o relógio no ponto novo.
- **Claquete** (aceite do AN06): na exportação, o quadro i leva as amostras
  [⌊i·sr/fps⌋, ⌊(i+1)·sr/fps⌋); bipe e clarão no começo e aos 10 min ficam alinhados.

AN05 (formatos e bibliotecas: miniaudio × dr_libs, FFmpeg para converter) fica para o
incremento seguinte: ele precisa compilar as bibliotecas em C no CI.

Uso: python tools/g05_audio.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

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

LACUNAS = ROOT / "docs/g05/lacunas.json"
TAXAS_AUDIO = (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000)
BLOCO = 256
FATOR = 4
TOLERANCIA_S = 1 / 60  # AN06


def tiques_por_amostra(sr: int) -> int:
    if g1.TIQUES % sr:
        raise ValueError(f"{sr} Hz não divide o tique")
    return g1.TIQUES // sr


def amostra_de(tique: int, sr: int) -> int:
    return tique // tiques_por_amostra(sr)


def amostras_do_quadro(i: int, fps: Fraction, sr: int) -> tuple[int, int]:
    """Amostras do quadro i na exportação: [⌊i·sr/fps⌋, ⌊(i+1)·sr/fps⌋)."""
    return math.floor(i * sr / fps), math.floor((i + 1) * sr / fps)


# ---------------------------------------------------------------- forma de onda

class Onda:
    def __init__(self, amostras: list[float]):
        self.a = amostras
        self.niveis = []  # cada nível: (tamanho do bloco em amostras, [(min, max)])
        tam, blocos = BLOCO, [(min(amostras[k:k + BLOCO]), max(amostras[k:k + BLOCO]))
                              for k in range(0, len(amostras) - BLOCO + 1, BLOCO)]
        while blocos:
            self.niveis.append((tam, blocos))
            tam *= FATOR
            blocos = [(min(b[0] for b in blocos[k:k + FATOR]), max(b[1] for b in blocos[k:k + FATOR]))
                      for k in range(0, len(blocos) - FATOR + 1, FATOR)]
        self.lidas = 0  # custo da última consulta (amostras + blocos visitados)

    def faixa(self, s0: int, s1: int) -> tuple[float, float] | None:
        """Mínimo e máximo exatos de a[s0:s1]."""
        s0, s1 = max(0, s0), min(len(self.a), s1)
        if s0 >= s1:
            return None
        lo, hi = math.inf, -math.inf
        nivel = None
        for tam, blocos in reversed(self.niveis):
            if s1 - s0 >= 2 * tam:
                nivel = (tam, blocos)
                break
        if nivel:
            tam, blocos = nivel
            b0, b1 = -(-s0 // tam), s1 // tam
            for b in range(b0, min(b1, len(blocos))):
                lo, hi = min(lo, blocos[b][0]), max(hi, blocos[b][1])
                self.lidas += 1
            esq = self.faixa(s0, b0 * tam) if b0 * tam > s0 else None
            dir_ = self.faixa(min(b1, len(blocos)) * tam, s1) if min(b1, len(blocos)) * tam < s1 else None
            for r in (esq, dir_):
                if r:
                    lo, hi = min(lo, r[0]), max(hi, r[1])
            return lo, hi
        trecho = self.a[s0:s1]
        self.lidas += len(trecho)
        return min(trecho), max(trecho)

    def desenhar(self, t0: int, t1: int, largura: int, sr: int) -> list[tuple[float, float] | None]:
        """Um (min, max) por pixel entre os tiques t0 e t1."""
        self.lidas = 0
        tpa = tiques_por_amostra(sr)
        out = []
        for px in range(largura):
            a = (t0 + (t1 - t0) * px // largura) // tpa
            b = (t0 + (t1 - t0) * (px + 1) // largura) // tpa
            out.append(self.faixa(a, max(b, a + 1)))
        return out

    def memoria(self) -> int:
        return sum(len(b) for _, b in self.niveis) * 8


# ---------------------------------------------------------------- relógio mestre

class RelogioAudio:
    """Posição de reprodução a partir das amostras consumidas pelo dispositivo."""

    def __init__(self, sr: int, latencia_s: float = 0.0):
        self.sr = sr
        self.latencia = latencia_s
        self.base_amostra = 0     # amostra do ponto do último seek
        self.consumidas = 0       # desde o seek
        self.t_callback = None    # relógio do sistema no último callback
        self.periodo = 0.0
        self.ultima = 0.0         # última posição devolvida (nunca anda para trás)
        self.pausado = False

    def callback(self, t_sistema: float, quadros: int):
        """O dispositivo pediu mais `quadros` amostras em `t_sistema`."""
        self.periodo = quadros / self.sr
        self.consumidas += quadros
        self.t_callback = t_sistema

    def seek(self, amostra: int):
        self.base_amostra = amostra
        self.consumidas = 0
        self.t_callback = None
        self.ultima = amostra / self.sr

    def posicao(self, t_sistema: float) -> float:
        """Segundos do arquivo tocando agora no alto-falante."""
        if self.t_callback is None or self.pausado:
            return self.ultima
        # o callback entrega o bloco que vai tocar a seguir: o que soa agora é o fim do bloco
        # anterior mais o tempo passado, limitado a um período
        anterior = (self.consumidas * 1.0 - self.periodo * self.sr) / self.sr
        passou = min(max(0.0, t_sistema - self.t_callback), self.periodo)
        p = self.base_amostra / self.sr + anterior + passou - self.latencia
        if p < self.ultima:
            p = self.ultima
        self.ultima = p
        return p


def simular(minutos: float = 10, sr_disp: int = 48000, bloco: int = 512, ppm: float = 50.0,
            jitter_s: float = 0.002, fps_tela: float = 60.0, semente: int = 1) -> dict:
    """Dispositivo com cristal `ppm` fora do relógio do sistema e callbacks com atraso aleatório.
    A tela pede a posição a `fps_tela` (com atraso aleatório). Compara o quadro mostrado com o
    quadro do som que sai de verdade, pelo relógio mestre e por um relógio somado na tela."""
    r = random.Random(semente)
    rel = RelogioAudio(sr_disp)
    taxa_real = sr_disp * (1 + ppm * 1e-6)  # amostras por segundo do sistema
    fim = minutos * 60
    prox_cb = 0.0
    tocadas_ate = []  # (t_sistema, amostra que soa)
    pior_mestre = pior_soma = 0.0
    soma = 0.0
    t_tela, ultimo_t, para_tras = 0.0, None, 0
    anterior = 0.0
    n_cb = 0
    while t_tela < fim:
        while prox_cb <= t_tela:
            rel.callback(prox_cb + r.uniform(0, jitter_s), bloco)
            n_cb += 1
            prox_cb = n_cb * bloco / taxa_real
        verdade = t_tela * taxa_real / sr_disp  # segundos do arquivo soando agora
        p = rel.posicao(t_tela)
        if p < anterior:
            para_tras += 1
        anterior = p
        if ultimo_t is not None:
            soma += t_tela - ultimo_t
        ultimo_t = t_tela
        if t_tela > 1.0:
            pior_mestre = max(pior_mestre, abs(p - verdade))
            pior_soma = max(pior_soma, abs(soma - verdade))
        t_tela += 1 / fps_tela + r.uniform(-0.002, 0.002)
    return {"pior_mestre_ms": pior_mestre * 1000, "pior_soma_ms": pior_soma * 1000, "para_tras": para_tras}


# ---------------------------------------------------------------- claquete (exportação)

def claquete(fps: Fraction, sr: int, segundos_marca=(0, 600)) -> dict:
    """Na exportação, bipe e clarão no mesmo instante. Devolve o maior desvio (s) entre o
    primeiro quadro com clarão e o primeiro do bipe, e a soma de amostras contra a duração."""
    pior = 0.0
    for s in segundos_marca:
        q = math.ceil(s * fps)              # primeiro quadro em que o clarão aparece
        amostra_bipe = s * sr               # primeira amostra do bipe
        a0, _ = amostras_do_quadro(q, fps, sr)
        pior = max(pior, abs(a0 - amostra_bipe) / sr)
    n = int(600 * fps) + 1
    total = sum(b - a for a, b in (amostras_do_quadro(i, fps, sr) for i in range(n)))
    return {"pior_s": pior, "amostras_batem": total == math.floor(n * sr / fps)}


# ---------------------------------------------------------------- conferência

def _sinal(n: int, semente: int) -> list[float]:
    r = random.Random(semente)
    x, out = 0.0, []
    for k in range(n):
        x = 0.995 * x + r.uniform(-0.05, 0.05)
        out.append(max(-1.0, min(1.0, x + 0.5 * math.sin(k * 0.003))))
    return out


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    for sr in TAXAS_AUDIO:
        tiques_por_amostra(sr)
    # amostra ↔ quadro exato em todas as combinações
    for fps in g1.TAXAS:
        for sr in TAXAS_AUDIO:
            q = int(fps * 600)
            t = g1.quadro_para_tique(q, fps)
            if Fraction(amostra_de(t, sr)) != math.floor(Fraction(q) * sr / fps):
                erros.append(f"{fps} FPS × {sr} Hz: quadro {q} não cai na amostra exata")

    # forma de onda: exata contra a conta direta; custo pelos pixels
    sr = 48000
    a = _sinal(sr * 20, 3)
    o = Onda(a)
    r = random.Random(9)
    for _ in range(300):
        s0 = r.randrange(0, len(a) - 2)
        s1 = r.randrange(s0 + 1, min(len(a), s0 + r.choice([3, 300, 30000, 900000])) + 1)
        if o.faixa(s0, s1) != (min(a[s0:s1]), max(a[s0:s1])):
            erros.append(f"faixa [{s0}, {s1}) diferente da conta direta")
            break
    tpa = tiques_por_amostra(sr)
    px = o.desenhar(0, len(a) * tpa, 800, sr)
    if o.lidas > 800 * 2 * (BLOCO * 2 + FATOR * 2 * len(o.niveis)):
        erros.append(f"desenhar 20 s em 800 px leu {o.lidas} (deveria depender dos pixels)")
    for k in (0, 399, 799):
        a0, a1 = k * len(a) // 800, (k + 1) * len(a) // 800
        if px[k] != (min(a[a0:a1]), max(a[a0:a1])):
            erros.append(f"pixel {k} diferente da conta direta")
    zoom = o.desenhar(1000 * tpa, 1100 * tpa, 400, sr)  # menos de 1 amostra por pixel
    if any(z is None for z in zoom):
        erros.append("zoom além de 1 amostra por pixel deixou pixel vazio")
    if o.memoria() > len(a) * 8 * 2 / BLOCO:
        erros.append("pirâmide grande demais")

    # relógio mestre: ≤ 1 quadro a 60 qps em 10 min, nunca para trás; o relógio somado passa
    for sem in (1, 2):
        s = simular(semente=sem)
        if s["pior_mestre_ms"] > TOLERANCIA_S * 1000 or s["para_tras"]:
            erros.append(f"relógio mestre: {s}")
        if s["pior_soma_ms"] <= TOLERANCIA_S * 1000:
            erros.append(f"o relógio somado deveria passar da tolerância com 50 ppm em 10 min: {s}")
    s = simular(minutos=2, bloco=4096)
    if s["pior_mestre_ms"] > TOLERANCIA_S * 1000:
        erros.append(f"bloco grande (85 ms): {s}")

    # seek: vai para a amostra exata; pausa segura a posição
    rel = RelogioAudio(48000)
    rel.callback(0.0, 512)
    rel.callback(512 / 48000, 512)
    alvo = g1.quadro_para_tique(1234, Fraction(30000, 1001))
    rel.seek(amostra_de(alvo, 48000))
    if abs(rel.posicao(0.1) - amostra_de(alvo, 48000) / 48000) > 1e-12:
        erros.append("seek não foi para a amostra exata")
    rel.callback(0.2, 512)
    p = rel.posicao(0.2 + 0.005)
    rel.pausado = True
    if rel.posicao(5.0) != p:
        erros.append("pausa deveria segurar a posição")

    # claquete na exportação (aceite do AN06), em todas as taxas
    for fps in g1.TAXAS:
        for sr in (44100, 48000):
            c = claquete(fps, sr)
            if c["pior_s"] > 1 / float(fps) or not c["amostras_batem"]:
                erros.append(f"claquete {fps} FPS × {sr} Hz: {c}")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    s = simular()
    print(json.dumps({"g05": "ok" if not erros else "falhou", "relogio_10min": {k: round(v, 3) for k, v in s.items()},
                      "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
