"""Confere a aceitação de amostras com voz real, em quatro condições.

Uso: python gravacoes.py caminho/gravacoes_wav modelo.vzf rotulos.jsonl

Recorta palavras das pessoas do teste, como em isoladas.py, e grava cada uma em um
arquivo. As boas deveriam ser aceitas. Depois estraga as mesmas gravações: ruído
branco a 5 dB da voz, corte por saturação e começo perdido. O som é real; o estrago
é feito por conta.
"""

import collections
import csv
import io
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from isoladas import ler, recortar

NOMES = {1: "sem voz", 2: "curta", 4: "longa", 8: "com ruído", 16: "saturada", 32: "cortada"}


def main():
    programa, modelo, rotulos = sys.argv[1:4]
    sorteio = np.random.default_rng(1)
    with tempfile.TemporaryDirectory() as pasta:
        listas = {c: [] for c in ("boa", "ruido", "saturada", "cortada")}
        for arquivo, itens in recortar(rotulos, "teste", pasta):
            x = ler(arquivo)
            for k, (palavra, i, f, _) in enumerate(itens):
                if len(palavra) < 4:
                    continue
                y = x[(i - 50) * 160 : (f + 50) * 160]
                voz = y[50 * 160 : -50 * 160]
                rms = np.sqrt((voz**2).mean())
                teto = np.quantile(np.abs(voz), 0.98)
                for nome, z in (("boa", y), ("ruido", y + sorteio.normal(0, rms * 10 ** (-5 / 20), len(y))),
                                ("saturada", np.clip(y, -teto, teto)), ("cortada", y[52 * 160 :])):
                    destino = f"{pasta}/{Path(arquivo).stem}-{k}-{nome}.wav"
                    with wave.open(destino, "wb") as w:
                        w.setparams((1, 2, 16000, 0, "NONE", ""))
                        w.writeframes(np.clip(z, -32768, 32767).astype("<i2").tobytes())
                    listas[nome].append(f"{palavra}\t{destino}\n")
        for nome, linhas in listas.items():
            lista = Path(pasta) / "lista.txt"
            lista.write_text("".join(linhas), "utf-8")
            r = subprocess.run([programa, modelo, str(lista)], check=True, capture_output=True, text=True)
            linhas = list(csv.DictReader(io.StringIO(r.stdout)))
            motivos = collections.Counter(n for q in linhas for b, n in NOMES.items() if int(q["problemas"]) & b)
            aceitas = sum(q["problemas"] == "0" for q in linhas)
            print(f"{nome}: {len(linhas)} gravações, {aceitas / len(linhas):.1%} aceitas; motivos: {dict(motivos)}")
            if nome == "boa":
                print(" ", r.stderr.strip())


if __name__ == "__main__":
    main()
