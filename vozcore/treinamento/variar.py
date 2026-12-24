"""Faz variações de gravações para o treino: outra voz (altura e velocidade), outro
microfone (equalização), outro volume e, em metade delas, ruído de fundo.

Uso: python variar.py saida gravacoes/*/*.wav [--semente 1] [--sortear 300]

O texto ao lado de cada WAV é ligado à variação. Mantém a pasta da pessoa, para
que o treino continue separando as pessoas.
"""

import argparse
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "validacao"))
from analise_em_condicoes import colorir, gravar, ler  # noqa: E402


def variar(saida, semente, numero_e_arquivo):
    numero, arquivo = numero_e_arquivo
    r = np.random.default_rng([semente, numero])
    x = resample_poly(ler(str(arquivo)), 1000, round(1000 * r.uniform(0.86, 1.18)))
    # Uma inclinação e três morros largos, como a diferença entre dois microfones.
    oitava = np.log2(np.maximum(np.fft.rfftfreq(len(x), 1 / 16000), 60) / 1000)
    ganho = r.uniform(-3, 3) * oitava
    for _ in range(3):
        ganho += r.uniform(-7, 7) * np.exp(-((oitava - r.uniform(-3, 3)) / r.uniform(0.4, 1.2)) ** 2)
    x = np.fft.irfft(np.fft.rfft(x) * 10 ** (ganho / 20), len(x))
    if r.random() < 0.5:
        ruido = colorir(r.normal(size=len(x)), -3 * r.integers(3))
        x = x + ruido / ruido.std() * x.std() * 10 ** (-r.uniform(14, 32) / 20)
    x *= 0.4 / max(np.abs(x).max(), 1e-6) * 10 ** (-r.uniform(0, 20) / 20)
    pasta = saida / arquivo.parent.name
    pasta.mkdir(parents=True, exist_ok=True)
    gravar(str(pasta / arquivo.name), x)
    (pasta / arquivo.name).with_suffix(".txt").write_bytes(arquivo.with_suffix(".txt").read_bytes())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("saida", type=Path)
    p.add_argument("gravacoes", nargs="+", type=lambda x: Path(x).resolve())
    p.add_argument("--semente", type=int, default=1)
    p.add_argument("--sortear", type=int, help="usa só esta quantidade, sorteada")
    a = p.parse_args()
    arquivos = sorted(a.gravacoes)
    if a.sortear:
        arquivos = random.Random(a.semente).sample(arquivos, a.sortear)
    with ProcessPoolExecutor(4) as fila:
        list(fila.map(partial(variar, a.saida, a.semente), enumerate(arquivos), chunksize=10))


if __name__ == "__main__":
    main()
