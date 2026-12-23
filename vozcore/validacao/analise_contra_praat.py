"""Compara F0 e formantes do VozCore com os do Praat em gravações reais.

Uso: python analise_contra_praat.py caminho/quadros_wav pasta-com-wavs [--uma-a-cada N]
Requer: numpy e praat-parselmouth.

O Praat é uma referência independente e muito usada em fonética, mas não é a
verdade: os dois programas também podem errar juntos.
"""

import argparse
import collections
import csv
import io
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import parselmouth


def comparar(par):
    arquivo, linhas = par
    som = parselmouth.Sound(arquivo)
    tom = som.to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=600)
    formantes = som.to_formant_burg(time_step=0.01, max_number_of_formants=5, maximum_formant=5500)
    pares, tons = [], []
    for i, r in enumerate(linhas):
        if r["voz"] == "0":
            continue
        fim = (i + 1) * 0.01
        # O centro da janela do YIN fica 21 ms antes do fim do quadro; o dos
        # formantes, 25 ms, mais 3 ms da conversão para 11 kHz.
        ref = tom.get_value_at_time(fim - 0.021)
        meu = float(r["f0"])
        tons.append((meu, 0 if np.isnan(ref) else ref))
        if meu > 0 and not np.isnan(ref):
            pares.append([float(r[f"f{k}"]) for k in (1, 2, 3)] +
                         [formantes.get_value_at_time(k, fim - 0.028) for k in (1, 2, 3)])
    return tons, pares


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("pasta", type=Path)
    p.add_argument("--uma-a-cada", type=int, default=1)
    a = p.parse_args()
    arquivos = sorted(map(str, a.pasta.rglob("*.wav")))[::a.uma_a_cada]
    if not arquivos:
        p.error("nenhum WAV encontrado")
    quadros = collections.defaultdict(list)
    for i in range(0, len(arquivos), 100):
        saida = subprocess.run([a.programa, *arquivos[i:i + 100]], check=True, capture_output=True, text=True).stdout
        for r in csv.DictReader(io.StringIO(saida)):
            quadros[r["arquivo"]].append(r)
    with ProcessPoolExecutor() as fila:
        resultados = list(fila.map(comparar, quadros.items(), chunksize=8))
    tons = np.array([t for r in resultados for t in r[0]])
    formantes = np.array([f for r in resultados for f in r[1]])
    meu, ref = tons.T
    ambos = (meu > 0) & (ref > 0)
    razao = meu[ambos] / ref[ambos]
    print(f"Gravações: {len(arquivos)}; quadros com voz: {len(tons)}; vozeados nos dois: {ambos.sum()}")
    print(f"Mesma decisão de vozeamento: {np.mean((meu > 0) == (ref > 0)):.1%}")
    print(f"F0 a menos de 5% do Praat: {np.mean(abs(razao - 1) < 0.05):.1%}")
    print(f"F0 a mais de 20% do Praat: {np.mean(abs(razao - 1) > 0.2):.1%}")
    print(f"Diferença mediana de F0: {np.median(abs(razao - 1)):.2%}")
    for k in range(3):
        x, y = formantes[:, k], formantes[:, k + 3]
        bons = (x > 0) & ~np.isnan(y)
        d = abs(x[bons] - y[bons])
        print(f"F{k + 1}: diferença mediana {np.median(d):.0f} Hz; até 10%: {np.mean(d < 0.1 * y[bons]):.1%}")


if __name__ == "__main__":
    main()
