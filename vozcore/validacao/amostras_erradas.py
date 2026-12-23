"""Escolhe os limites que separam uma amostra certa de uma errada no treinamento.

Uso: python amostras_erradas.py caminho/amostras_wav modelo.vzf rotulos.jsonl [--grupo calibracao]

Recorta palavras de frases reais, de pessoas fora do treino, e compara cada uma
com a própria escrita (certa) e com a de outra palavra da mesma pessoa (trocada).
"""

import argparse
import csv
import io
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    p.add_argument("--grupo", default="calibracao")
    p.add_argument("--maximo", type=int, default=40, help="palavras por pessoa")
    a = p.parse_args()
    pessoas = {}
    for r in map(json.loads, open(a.rotulos, encoding="utf-8")):
        if r["grupo"] != a.grupo:
            continue
        caminho = Path(r["arquivo"])
        dono = np.array(r["palavra"])
        for i, texto in enumerate(caminho.with_suffix(".txt").read_text("utf-8").split()):
            q = np.flatnonzero(dono == i)
            if len(texto) >= 3 and len(q) >= 15:
                pessoas.setdefault(caminho.parent.name, []).append((texto, r["arquivo"], q[0], q[-1] + 1 - q[0]))
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8") as f:
        for pessoa, palavras in pessoas.items():
            # As repetidas primeiro, porque só elas formam pares iguais.
            vezes = [t for t, *_ in palavras]
            palavras.sort(key=lambda x: (-vezes.count(x[0]), x[0]))
            for x in palavras[:a.maximo]:
                f.write("\t".join(map(str, (pessoa, *x))) + "\n")
        f.flush()
        texto = subprocess.run([a.programa, a.modelo, f.name], check=True, capture_output=True, text=True).stdout
    v = {}
    for r in csv.DictReader(io.StringIO(texto)):
        v.setdefault(r["tipo"], []).append(float(r["valor"]))
    v = {k: np.array(x) for k, x in v.items()}
    print(f"{len(pessoas)} pessoas; " + ", ".join(f"{len(x)} {k}" for k, x in v.items()))
    for corte in (-2.5, -3.0, -3.5, -4.0, -4.5, -5.0, -6.0):
        print(f"  nota mínima {corte}: aceita {np.mean(v['certa'] >= corte):.1%} das certas e {np.mean(v['trocada'] >= corte):.1%} das trocadas")
    if "par_igual" in v:
        for corte in (1.3, 1.5, 1.75, 2.0, 2.25, 2.5):
            print(f"  distância máxima {corte}: aceita {np.mean(v['par_igual'] <= corte):.1%} dos pares iguais "
                  f"e {np.mean(v['par_diferente'] <= corte):.1%} dos diferentes")


if __name__ == "__main__":
    main()
