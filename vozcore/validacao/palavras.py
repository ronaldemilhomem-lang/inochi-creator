"""Mede a busca de palavras cadastradas dentro de frases reais.

Uso: python palavras.py caminho/palavras_wav modelo.vzf rotulos.jsonl [--calibrar]

Sorteia um vocabulário: metade das palavras aparece nas frases do grupo, metade
não. As pessoas do teste não participam do treino nem da calibração. Nenhuma
palavra tem amostra gravada; só a escrita é usada.
"""

import argparse
import collections
import csv
import io
import json
import random
import struct
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np


def carregar(rotulos, grupo):
    frases, textos = {}, collections.defaultdict(set)
    for r in map(json.loads, open(rotulos, encoding="utf-8")):
        texto = Path(r["arquivo"]).with_suffix(".txt").read_text("utf-8").split()
        for p in texto:
            textos[r["grupo"]].add(p)
        if r["grupo"] == grupo:
            dono = np.array(r["palavra"])
            trechos = [(p, *np.flatnonzero(dono == i)[[0, -1]]) for i, p in enumerate(texto) if (dono == i).any()]
            frases[r["arquivo"]] = (trechos, len(dono))
    return frases, textos


def procurar(a, vocabulario, arquivos):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as f:
        f.write("\n".join(vocabulario) + "\n")

    def lote(x):
        extras = ["--folga", a.folga] if a.folga else []
        return subprocess.run([a.programa, a.modelo, f.name, *extras, *x], check=True, capture_output=True, text=True).stdout
    with ThreadPoolExecutor(4) as fila:
        achados = [r for t in fila.map(lote, [arquivos[i::4] for i in range(4)]) for r in csv.DictReader(io.StringIO(t))]
    Path(f.name).unlink()
    return achados


def conferir(frases, vocabulario, achados, calibrar):
    """Um achado vale se for a palavra certa e cobrir metade do trecho dela."""
    pontos = []
    vistos = set()
    for r in achados:
        if r["isolada"] == "1" and calibrar:
            continue
        palavra, inicio = vocabulario[int(r["palavra"]) - 1], int(r["inicio"])
        fim = inicio + int(r["duracao"])
        certo = 0
        for k, (p, i, f) in enumerate(frases[r["arquivo"]][0]):
            if p == palavra and min(f + 1, fim) - max(i, inicio) >= 0.5 * (f + 1 - i):
                certo = 1
                vistos.add((r["arquivo"], k))
        pontos.append((float(r["confianca"]), certo, float(r["folga"]), float(r["media"]), float(r["pior"]),
                       float(r["fonemas"]), np.log(int(r["duracao"]))))
    return np.array(pontos), vistos


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    p.add_argument("--calibrar", action="store_true")
    p.add_argument("--tamanho", type=int, default=50)
    p.add_argument("--sorteios", type=int, default=4)
    p.add_argument("--folga")
    a = p.parse_args()
    grupo = "calibracao" if a.calibrar else "teste"
    frases, textos = carregar(a.rotulos, grupo)
    longa = lambda x: len(x) >= 5
    dentro = sorted(filter(longa, textos[grupo]))
    fora = sorted(filter(longa, set().union(*textos.values()) - textos[grupo]))
    horas = sum(n for _, n in frases.values()) / 360000
    todos, total, tempo = [], 0, 0.0
    for s in range(a.sorteios):
        sorteio = random.Random(s)
        vocabulario = sorteio.sample(dentro, a.tamanho // 2) + sorteio.sample(fora, a.tamanho // 2)
        inicio = time.time()
        achados = procurar(a, vocabulario, sorted(frases))
        tempo += time.time() - inicio
        pontos, _ = conferir(frases, vocabulario, achados, a.calibrar)
        todos.append(pontos)
        total += sum(p in vocabulario for t, _ in frases.values() for p, _, _ in t)
    x = np.concatenate(todos)
    horas *= a.sorteios
    if a.calibrar:
        X = np.column_stack([np.ones(len(x)), x[:, 2:]])
        w = np.zeros(6)
        for _ in range(50):
            q = 1 / (1 + np.exp(-X @ w))
            w += np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + 1e-3 * np.eye(6), X.T @ (x[:, 1] - q))
        with open(a.modelo, "r+b") as f:
            f.seek(-64, 2)  # depois vêm os dois números do DTW e os de isoladas.py
            f.write(struct.pack("<6f", *w))
        print("Confiança das palavras calibrada:", w.round(3))
    print(f"{len(frases)} frases; vocabulário de {a.tamanho} palavras, {a.sorteios} sorteios; {total} ocorrências; "
          f"{horas:.2f} h procuradas em {tempo:.0f} s")
    for corte in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        b = x[x[:, 0] >= corte]
        certos = b[:, 1].sum()
        print(f"  confiança >= {corte:.1f}: achou {certos / total:.1%}; {1 - certos / max(len(b), 1):.1%} dos avisos errados; "
              f"{(len(b) - certos) / horas:.1f} alarmes falsos por hora")


if __name__ == "__main__":
    main()
