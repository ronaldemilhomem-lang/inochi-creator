"""Treina o detector de voz: uma regressão logística sobre medidas que o motor
calcula. Não usa rede neural.

Uso: python treinar_voz.py caminho/dados_voz rotulos.jsonl ../motor/src/pesos_da_voz.hpp

Usa só as pessoas do grupo de treino. Cada gravação entra limpa e com ruído
branco, rosa, de ventilador e de outras vozes, em volumes sorteados. O teste,
com outras pessoas, é o validacao/analise_em_condicoes.py.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "validacao"))
from analise_em_condicoes import TAXA, colorir, gravar, ler, pausas  # noqa: E402

VERSOES = 9


def ruido(tipo, n, sorteio, sons):
    if tipo < 3:
        r = colorir(sorteio.normal(size=n), (0, -3, -sorteio.uniform(4, 8))[tipo])
        if tipo == 2:
            t = np.arange(n) / TAXA
            r = r / r.std() + sum(sorteio.uniform(0, 0.6) * np.sin(2 * np.pi * h * t) for h in (60, 120, 180, 240))
    else:
        r = sum(np.resize(s, n) / s.std() for s in (sons[sorteio.integers(len(sons))] for _ in range(6)))
    return r / r.std()


def variar(i, x, fala, sons):
    """Devolve (som, quadros de silêncio digital acrescentados antes) para cada versão."""
    sorteio = np.random.default_rng(i)
    amostras = np.pad(np.repeat(fala, TAXA // 100), (0, len(x)))[:len(x)]
    potencia = np.mean(x[amostras] ** 2)
    for v in range(VERSOES):
        y = x
        if v:
            y = y + ruido((v - 1) % 4, len(x), sorteio, sons) * np.sqrt(potencia / 10 ** (sorteio.uniform(3, 28) / 10))
        if v % 3:
            y = y * 10 ** (-sorteio.uniform(0, 35) / 20)
        antes = int(sorteio.integers(100, 300)) if v % 4 == 1 else 0
        yield np.concatenate([np.zeros(antes * TAXA // 100), y]), antes


def ajustar(X, y, peso, rigidez=1e-3):
    X = np.c_[X, np.ones(len(X))]
    b = np.zeros(X.shape[1])
    prior = rigidez * len(y) * np.r_[np.ones(len(b) - 1), 0]
    for _ in range(25):
        q = 1 / (1 + np.exp(-X @ b))
        passo = np.linalg.solve((X * (peso * q * (1 - q))[:, None]).T @ X + np.diag(prior), X.T @ (peso * (y - q)) - prior * b)
        b += passo
        if abs(passo).max() < 1e-6:
            break
    return b


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("rotulos")
    p.add_argument("saida", type=Path)
    a = p.parse_args()
    linhas = [r for r in map(json.loads, open(a.rotulos, encoding="utf-8")) if r["grupo"] == "treino"][::2]
    sons = [ler(r["arquivo"]) for r in linhas]

    def medir(i):
        fala = np.array(linhas[i]["estados"]) >= 3
        with tempfile.TemporaryDirectory() as pasta:
            nomes, cortes = [], []
            for x, antes in variar(i, sons[i], fala, sons):
                nomes.append(f"{pasta}/{len(nomes)}.wav")
                gravar(nomes[-1], x)
                cortes.append((antes, len(x) // (TAXA // 100)))
            subprocess.run([a.programa, f"{pasta}/m", *nomes], check=True)
            tudo = np.fromfile(f"{pasta}/m", "<f4").reshape(sum(t for _, t in cortes), -1)
        usar = fala | pausas(fala)
        X, inicio = [], 0
        for antes, total in cortes:
            m = tudo[inicio + antes:inicio + total]
            X.append(m[:len(fala)][usar[:len(m)]])
            inicio += total
        y = fala[:len(m)][usar[:len(m)]]
        return np.concatenate(X), np.tile(y, VERSOES)

    with ThreadPoolExecutor(4) as fila:
        partes = list(fila.map(medir, range(len(linhas))))
    X = np.concatenate([q[0] for q in partes]).astype(float)
    y = np.concatenate([q[1] for q in partes]).astype(float)
    peso = np.where(y > 0, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    b = ajustar(X, y, peso)
    print(f"{len(linhas)} gravações, {len(y)} quadros; certos: fala {np.mean((X @ b[:-1] + b[-1] > 0)[y > 0]):.1%}, "
          f"pausa {np.mean((X @ b[:-1] + b[-1] <= 0)[y == 0]):.1%}")
    numeros = [f"{v:.5f}F" for v in b]
    corpo = ",\n".join("    " + ", ".join(numeros[i:i + 8]) for i in range(0, len(numeros), 8))
    a.saida.write_text(f"""// Gerado por treinamento/treinar_voz.py. O último número é a base.
#pragma once

#include <array>

namespace vozcore {{

inline constexpr std::array<float, {len(b)}> pesos_da_voz{{
{corpo}}};

}} // namespace vozcore
""", "utf-8")


if __name__ == "__main__":
    main()
