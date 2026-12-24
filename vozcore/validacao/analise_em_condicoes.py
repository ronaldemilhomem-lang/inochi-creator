"""Mede a análise acústica com vozes graves, agudas, fracas e fortes e com ruído.

Uso: python analise_em_condicoes.py caminho/quadros_wav rotulos.jsonl [--grupo teste] [--uma-a-cada N]
Requer: numpy e praat-parselmouth.

As gravações são de pessoas de verdade. O volume baixo, o corte por excesso de
volume e o ruído são acrescentados por conta, com volume conhecido, e por isso
não substituem um teste em ambiente barulhento de verdade. O burburinho é a
soma de outras seis gravações do corpus.

Referências: o Praat, sempre na gravação original, para o tom e os formantes;
o alinhamento da frase escrita com o áudio (`rotulos.jsonl`, do treino com
--rotulos) para saber onde há fala. As pausas usam só trechos sem fala de pelo
menos 200 ms, sem os 50 ms de cada ponta. Os formantes são conferidos só em
vogais orais, onde a medida faz sentido.
"""

import argparse
import collections
import csv
import io
import json
import subprocess
import tempfile
import wave
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import parselmouth

TAXA = 16000
VOGAIS = range(1, 8)
MUDO_S = 5


def ler(arquivo):
    with wave.open(arquivo) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768


def gravar(arquivo, x):
    with wave.open(str(arquivo), "w") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(TAXA)
        w.writeframes(np.clip(np.round(x * 32768), -32768, 32767).astype("<i2").tobytes())


def referencia(arquivo):
    som = parselmouth.Sound(arquivo)
    tom = som.to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=600)
    # Um teto por pessoa: 5000 Hz para vozes graves e 5500 Hz para agudas, como o manual do Praat recomenda.
    f0 = tom.selected_array["frequency"]
    mediana = np.median(f0[f0 > 0]) if (f0 > 0).any() else 0
    formantes = som.to_formant_burg(time_step=0.01, max_number_of_formants=5,
                                    maximum_formant=5500 if mediana > 165 else 5000)
    fins = np.arange(1, int(som.duration * 100) + 1) * 0.01
    # O centro da janela do YIN fica 21 ms antes do fim do quadro; o dos
    # formantes, 25 ms, mais 3 ms da conversão para 11 kHz.
    return (np.nan_to_num([tom.get_value_at_time(t - 0.021) for t in fins]),
            np.array([[formantes.get_value_at_time(k, t - 0.028) for k in (1, 2, 3)] for t in fins]), mediana)


def colorir(ruido, inclinacao):
    """Dá ao ruído branco a queda pedida, em dB por oitava, acima de 50 Hz."""
    F = np.fft.rfft(ruido)
    hz = np.maximum(np.fft.rfftfreq(len(ruido), 1 / TAXA), 50)
    return np.fft.irfft(F * (hz / 50) ** (inclinacao / 6.02), len(ruido))


def condicoes(x, fala, outras, sorteio):
    n = len(x)
    potencia = np.mean(x[fala] ** 2)
    branco = sorteio.normal(size=n)
    t = np.arange(n) / TAXA
    ventilador = colorir(sorteio.normal(size=n), -6)
    ventilador = ventilador / ventilador.std() + sum(0.5 * np.sin(2 * np.pi * h * t) for h in (60, 120, 180))
    burburinho = sum(np.resize(o, n) / o.std() for o in outras)
    saida = {"original": x, "20 dB mais baixa": x / 10, "35 dB mais baixa": x * 10 ** (-35 / 20),
             "cortada por excesso": np.clip(x * 0.99 / np.quantile(abs(x), 0.995) * 1.5, -1, 1)}
    for nome, ruido in (("ruído branco", branco), ("ventilador", ventilador), ("burburinho", burburinho)):
        for relacao in (20, 10, 5):
            saida[f"{nome}, {relacao} dB"] = x + ruido * np.sqrt(potencia / np.mean(ruido ** 2) / 10 ** (relacao / 10))
    saida["após 5 s em silêncio digital"] = np.concatenate([np.zeros(MUDO_S * TAXA), x])
    return saida


def rodar(programa, extras, arquivos):
    def lote(a):
        return subprocess.run([programa, *extras, *a], check=True, capture_output=True, text=True).stdout
    colunas = ("rms", "voz", "f0", "f1", "f2", "f3")
    quadros = collections.defaultdict(list)
    with ThreadPoolExecutor(4) as fila:
        for texto in fila.map(lote, [arquivos[i::4] for i in range(4) if arquivos[i::4]]):
            for r in csv.DictReader(io.StringIO(texto)):
                quadros[r["arquivo"]].append([float(r[c]) for c in colunas])
    return {k: np.array(v) for k, v in quadros.items()}


def pausas(fala):
    saida = np.zeros(len(fala), bool)
    limites = np.flatnonzero(np.diff(np.concatenate([[1], fala.astype(int), [1]])))
    for a, b in zip(limites[::2], limites[1::2]):
        if b - a >= 20:
            saida[a + 5:b - 5] = True
    return saida


def resumo(partes):
    """Cada parte: quadros medidos, tom e formantes de referência, fala, pausa e vogal."""
    q, f0, fmt, fala, pausa, vogal = (np.concatenate(p) for p in zip(*partes))
    meu = np.where(q[:, 1] > 0, q[:, 2], 0)
    ambos = fala & (meu > 0) & (f0 > 0)
    r = meu[ambos] / f0[ambos]
    v = vogal & (f0 > 0) & (q[:, 3] > 0) & (q[:, 5] > 0) & ~np.isnan(fmt).any(1)
    d = abs(q[v, 3:6] / fmt[v] - 1)
    return [np.mean(q[fala, 1] > 0), np.mean(q[pausa, 1] > 0), np.mean((meu > 0)[fala] == (f0 > 0)[fala]),
            np.mean(abs(r - 1) < 0.05), np.mean(abs(r - 1) > 0.2), *np.mean(d < 0.1, 0)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("rotulos")
    p.add_argument("--grupo", default="teste")
    p.add_argument("--uma-a-cada", type=int, default=2)
    p.add_argument("--filtro", default="1", help="0 desligado, 1 graves, 2 graves e ruído")
    p.add_argument("--rigor", default="2")
    a = p.parse_args()
    linhas = [json.loads(x) for x in open(a.rotulos, encoding="utf-8")]
    linhas = [r for r in linhas if r["grupo"] == a.grupo][::a.uma_a_cada]
    sons = [ler(r["arquivo"]) for r in linhas]
    with ProcessPoolExecutor() as fila:
        refs = list(fila.map(referencia, [r["arquivo"] for r in linhas], chunksize=4))
    sorteio = np.random.default_rng(1)
    partes = collections.defaultdict(list)
    with tempfile.TemporaryDirectory() as pasta:
        arquivos = {}
        for i, (r, x) in enumerate(zip(linhas, sons)):
            fala = np.array(r["estados"]) >= 3
            amostras = np.repeat(fala, TAXA // 100)
            amostras = np.pad(amostras, (0, max(0, len(x) - len(amostras))))[:len(x)]
            outras = [sons[(i + k * 7) % len(sons)] for k in range(1, 7)]
            for nome, y in condicoes(x, amostras, outras, sorteio).items():
                caminho = f"{pasta}/{len(arquivos)}.wav"
                gravar(caminho, y)
                arquivos[caminho] = (nome, i)
        medidas = rodar(a.programa, ["--filtro", a.filtro, "--rigor", a.rigor], list(arquivos))
    for caminho, (nome, i) in arquivos.items():
        q = medidas[caminho][int(a.filtro == "2"):]  # a redução de ruído atrasa um quadro
        if "digital" in nome:
            q = q[MUDO_S * 100:]
        estados = np.array(linhas[i]["estados"])
        f0, fmt, mediana = refs[i]
        n = min(len(q), len(estados), len(f0))
        fala = estados[:n] >= 3
        parte = [q[:n], f0[:n], fmt[:n], fala, pausas(fala), np.isin(estados[:n] // 3, VOGAIS)]
        partes[nome].append(parte)
        if nome != "original":
            continue
        partes["  vozes graves (até 130 Hz)" if mediana < 130 else
               "  vozes agudas (acima de 200 Hz)" if mediana > 200 else "  vozes médias"].append(parte)
        alto = np.percentile(q[:, 0], 95)
        for faixa, dentro in (("  trechos fortes", q[:n, 0] > alto - 6), ("  trechos fracos", q[:n, 0] < alto - 18)):
            partes[faixa].append(parte[:3] + [fala & dentro, parte[4], parte[5] & dentro])
    print(f"{len(linhas)} gravações de {len({Path(r['arquivo']).parent for r in linhas})} pessoas")
    print(f"{'condição':34s} fala   pausa  vozeio F0<5% F0>20%  F1    F2    F3")
    print(f"{'':34s} achada c/voz  igual                a menos de 10%")
    for nome, ps in partes.items():
        print(f"{nome:34s}" + " ".join(f"{100 * v:5.1f}" for v in resumo(ps)))


if __name__ == "__main__":
    main()
