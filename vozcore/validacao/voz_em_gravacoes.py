"""Mede a detecção de voz em gravações reais.

Uso: python voz_em_gravacoes.py caminho/quadros_wav pasta-com-wavs [--rigor N]

Não há marcação manual de onde a voz começa e termina. Por isso o resultado usa
dois indicadores: quanto dos quadros altos (até 15 dB do percentil 95) foi
marcado como voz, e quanto do fundo (até 3 dB do percentil 5) também foi.
"""

import argparse
import collections
import csv
import io
import subprocess
from pathlib import Path

import numpy as np


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("pasta", type=Path)
    p.add_argument("--rigor", default="2")
    a = p.parse_args()
    arquivos = sorted(map(str, a.pasta.rglob("*.wav")))
    if not arquivos:
        p.error("nenhum WAV encontrado")
    quadros = collections.defaultdict(list)
    for i in range(0, len(arquivos), 100):
        saida = subprocess.run([a.programa, "--rigor", a.rigor, *arquivos[i:i + 100]],
                               check=True, capture_output=True, text=True).stdout
        for r in csv.DictReader(io.StringIO(saida)):
            quadros[r["arquivo"]].append((float(r["rms"]), int(r["saturacao"]), int(r["voz"])))
    altos, fundo, sem_voz, saturadas = [], [], 0, 0
    for linhas in quadros.values():
        rms, saturacao, voz = np.array(linhas).T
        p5, p95 = np.percentile(rms, [5, 95])
        altos.append(voz[rms > p95 - 15].mean())
        if p95 - p5 > 25:
            fundo.append(voz[rms < p5 + 3].mean())
        sem_voz += not voz.any()
        saturadas += saturacao.any()
    print(f"Gravações: {len(quadros)}")
    print(f"Sem nenhuma voz detectada: {sem_voz}")
    print(f"Quadros altos marcados como voz: {np.mean(altos):.1%} (pior gravação: {min(altos):.1%})")
    print(f"Quadros de fundo marcados como voz: {np.mean(fundo):.1%} (em {len(fundo)} gravações)")
    print(f"Gravações com saturação na entrada: {saturadas}")


if __name__ == "__main__":
    main()
