"""Mede o ganho de cadastrar palavras com a voz da própria pessoa.

Uso: python palavras_com_amostras.py caminho/palavras_wav modelo.vzf rotulos.jsonl

Para cada pessoa fora do treino, cadastra 25 palavras usando UMA amostra de cada,
recortada de uma frase dela, e as procura nas OUTRAS frases dela. Dá prioridade
às palavras que a pessoa repete. São recortes de fala corrida, não gravações
feitas para o cadastro.
"""

import argparse
import collections
import csv
import io
import json
import random
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

VOCABULARIO = 25


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    a = p.parse_args()
    pessoas = collections.defaultdict(list)
    for r in map(json.loads, open(a.rotulos, encoding="utf-8")):
        if r["grupo"] == "treino":
            continue
        dono = np.array(r["palavra"])
        texto = Path(r["arquivo"]).with_suffix(".txt").read_text("utf-8").split()
        for i, palavra in enumerate(texto):
            t = np.flatnonzero(dono == i)
            if len(palavra) >= 4 and len(t) > 12:
                pessoas[str(Path(r["arquivo"]).parent)].append((palavra, r["arquivo"], int(t[0]), int(t[-1]) + 1))
    trabalhos = []
    for pasta, trechos in sorted(pessoas.items()):
        vezes = collections.Counter(t[0] for t in trechos)
        primeiro = {}
        for t in trechos:
            primeiro.setdefault(t[0], t)
        nomes = sorted(primeiro, key=lambda w: (-min(vezes[w], 2), random.Random(w).random()))[:VOCABULARIO]
        trabalhos.append((sorted({t[1] for t in trechos}), [primeiro[w] for w in nomes], trechos))
    horas = sum(sum(1 for _ in t[0]) for t in trabalhos)

    def rodar(trabalho, com):
        arquivos, amostras, _ = trabalho
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as f:
            for w, arq, i, fim in amostras:
                f.write(f"{w}\t{arq}\t{i}\t{fim - i}\n" if com else f"{w}\n")
        s = subprocess.run([a.programa, a.modelo, f.name, *arquivos], check=True, capture_output=True, text=True).stdout
        Path(f.name).unlink()
        return list(csv.DictReader(io.StringIO(s)))

    for com in (False, True):
        with ThreadPoolExecutor(4) as fila:
            achados = list(fila.map(lambda t: rodar(t, com), trabalhos))
        pontos, total = [], 0
        for (arquivos, amostras, trechos), lista in zip(trabalhos, achados):
            nomes = [x[0] for x in amostras]
            origem = {x[0]: x[1:] for x in amostras}
            alvo = [t for t in trechos if t[0] in origem and t[1:] != origem[t[0]]]
            total += len(alvo)
            for r in lista:
                w, i = nomes[int(r["palavra"]) - 1], int(r["inicio"])
                f = i + int(r["duracao"])
                certo = lambda t: t[1] == r["arquivo"] and min(f, t[3]) - max(i, t[2]) >= 0.5 * (t[3] - t[2])
                if certo((w, *origem[w])):
                    continue  # é a própria amostra; não conta
                pontos.append((float(r["confianca"]), any(t[0] == w and certo(t) for t in alvo)))
        x = np.array(pontos)
        print(f"{'Com uma amostra' if com else 'Sem amostra'}: {len(trabalhos)} pessoas, {VOCABULARIO} palavras cada, "
              f"{total} repetições, {horas} frases")
        for corte in (0.3, 0.5, 0.7, 0.8, 0.9):
            b = x[x[:, 0] >= corte]
            print(f"  confiança >= {corte}: achou {b[:, 1].sum() / total:.1%}; avisos errados: {int(len(b) - b[:, 1].sum())}")


if __name__ == "__main__":
    main()
