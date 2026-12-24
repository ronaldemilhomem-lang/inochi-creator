"""Mede o ganho de adaptar o modelo à voz de cada pessoa.

Uso: python adaptacao.py caminho/fonemas_wav modelo.vzf rotulos.jsonl

Para cada pessoa do teste, usa palavras recortadas das 10 primeiras frases como
exemplos e mede o erro nas outras 10.
"""

import argparse
import collections
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from fonemas import avaliar, ouvir


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    a = p.parse_args()
    pessoas = collections.defaultdict(list)
    for r in map(json.loads, open(a.rotulos, encoding="utf-8")):
        if r["grupo"] == "teste":
            pessoas[Path(r["arquivo"]).parent.name].append(r)

    def medir(caso):
        frases, quantas = caso
        extras = []
        if quantas:
            exemplos = []
            for r in frases[:10]:
                dono = np.array(r["palavra"])
                for i, w in enumerate(Path(r["arquivo"]).with_suffix(".txt").read_text("utf-8").split()):
                    t = np.flatnonzero(dono == i)
                    if len(w) >= 3 and len(t) > 9:
                        exemplos.append(f"{w}\t{r['arquivo']}\t{t[0]}\t{len(t)}\n")
            exemplos = exemplos[::max(1, len(exemplos) // quantas)][:quantas]
            with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as f:
                f.writelines(exemplos)
            extras = ["--adaptar", f.name]
        e = avaliar(frases[10:], ouvir(a.programa, a.modelo, [r["arquivo"] for r in frases[10:]], extras))[0]
        if quantas:
            Path(f.name).unlink()
        return (e["trocado"] + e["perdido"] + e["inserido"]) / e["total"]

    for quantas in (0, 10, 30, 60):
        with ThreadPoolExecutor(4) as fila:
            erros = list(fila.map(medir, [(f, quantas) for f in pessoas.values()]))
        print(f"{quantas:2d} palavras de exemplo: erro médio {np.mean(erros):.1%}; por pessoa",
              " ".join(f"{x:.0%}" for x in erros))


if __name__ == "__main__":
    main()
