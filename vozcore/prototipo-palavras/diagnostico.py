"""Conta onde o motor de hoje perde cada palavra dita entre pausas.

Uso: python diagnostico.py medidas.tsv pasta_do_caso...
"""

import collections
import json
import sys
from pathlib import Path


def main():
    grupos = collections.defaultdict(collections.Counter)
    for pasta in map(Path, sys.argv[2:]):
        caso, motor, trechos = json.load(open(pasta / "caso.json", encoding="utf-8")), [], []
        for linha in open(pasta / sys.argv[1], encoding="utf-8"):
            c = linha.rstrip("\n").split("\t")
            if len(c) > 1 and c[1].endswith("montada.wav"):
                if c[0] == "M":
                    motor.append((caso["palavras"][int(c[2]) - 1], int(c[3]), int(c[3]) + int(c[4]), float(c[5]), c[6] == "1"))
                elif c[0] == "T":
                    trechos.append((int(c[3]), int(c[3]) + int(c[4])))
        n = grupos[pasta.parent.name]
        for w, de, quadros in caso["itens"]:
            if w not in caso["palavras"]:
                continue
            ate = de + quadros
            aqui = [m for m in motor if m[1] < ate + 8 and m[2] > de - 8]
            certas = [m for m in aqui if m[0] == w]
            n["total"] += 1
            n["trecho separado pelas pausas"] += any(abs(t[0] - de) < 15 and abs(t[1] - ate) < 25 for t in trechos)
            melhor = max(certas, key=lambda m: (m[4], m[3]), default=None)
            if melhor and melhor[4] and melhor[3] >= 0.5:
                n["1 aceita"] += 1
            elif melhor and melhor[4]:
                n["2 achada, nota baixa"] += 1
            elif melhor:
                n["3 achada, pausa não percebida"] += 1
            elif aqui:
                n["4 outra palavra ganhou"] += 1
            else:
                n["5 não foi achada"] += 1
    for nome, n in sorted(grupos.items()):
        print(f"{nome}: {n['total']} repetições")
        for k in sorted(n):
            if k != "total":
                print(f"  {k}: {n[k] / n['total']:.1%}")


if __name__ == "__main__":
    main()
