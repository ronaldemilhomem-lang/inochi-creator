"""Mede palavras ditas entre pausas, como o personagem as usa, e os enganos em frases inteiras.

Uso: python entre_pausas.py caminho/palavras_wav modelo.vzf rotulos.jsonl [--amostras 5]

Os rótulos vêm de alinhar.py. Para cada pessoa (uma pasta), cadastra 10 palavras que
ela repete, com amostras da voz dela, e procura as outras vezes. Cada uma é recortada
da frase e posta entre dois trechos do ruído de fundo da mesma gravação, misturada com
palavras que não estão cadastradas. Depois ouve frases inteiras da mesma pessoa.
"""

import argparse
import collections
import csv
import io
import json
import random
import subprocess
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from isoladas import PAUSA, ler

VOCABULARIO, REPETICOES, OUTRAS = 10, 12, 150


def montar(destino, itens):
    """Escreve a gravação montada e devolve (palavra, início, fim) de cada recorte."""
    partes, lugares, total = [], [], 0
    for palavra, (arquivo, de, ate, comeco) in itens:
        x = ler(arquivo)
        fundo = x[: max(comeco - 8, 0) * 160]
        if len(fundo) < 1600:
            continue
        fundo = np.concatenate([fundo, fundo[::-1]])  # ida e volta, sem emenda audível
        fundo = np.tile(fundo, PAUSA * 160 // len(fundo) + 1)[: PAUSA * 160]
        som, rampa = x[de * 160 : ate * 160].copy(), np.linspace(0, 1, 80)
        som[:80] *= rampa
        som[-80:] *= rampa[::-1]
        partes += [fundo, som]
        lugares.append((palavra, total + PAUSA, total + PAUSA + ate - de))
        total += PAUSA + ate - de
    if lugares:
        with wave.open(str(destino), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(np.concatenate(partes + [fundo]).astype("<i2").tobytes())
    return lugares


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    p.add_argument("--amostras", type=int, default=5)
    p.add_argument("--frases", type=int, default=250)
    a = p.parse_args()
    pessoas = collections.defaultdict(list)
    with open(a.rotulos, encoding="utf-8") as linhas:
        for r in map(json.loads, linhas):
            pessoas[Path(r["arquivo"]).parent.name].append(r)

    def medir(caso):
        nome, frases = caso
        sorteio, vezes = random.Random(nome), collections.defaultdict(list)
        for r in frases:
            dono = np.array(r["palavra"])
            texto = Path(r["arquivo"]).with_suffix(".txt").read_text("utf-8").lower().split()
            if dono.max() + 1 != len(texto):
                continue
            for i, w in enumerate(texto):
                t = np.flatnonzero(dono == i)
                if len(t) >= 8:
                    vezes[w].append((r["arquivo"], int(t[0]), int(t[-1]) + 1, int(np.flatnonzero(dono >= 0)[0])))
        boas = sorted(w for w, v in vezes.items() if len(w) >= 5 and len({x[0] for x in v}) >= a.amostras + 3
                      and np.median([x[2] - x[1] for x in v]) >= 25)
        if len(boas) < VOCABULARIO:
            return None
        palavras, amostras, itens = sorteio.sample(boas, VOCABULARIO), {}, []
        for w in palavras:
            v = sorteio.sample(vezes[w], len(vezes[w]))
            amostras[w] = v[: a.amostras]
            itens += [(w, x) for x in v[a.amostras : a.amostras + REPETICOES]]
        outras = [(w, x) for w, v in vezes.items() if w not in palavras and len(w) >= 4 for x in v]
        itens += sorteio.sample(outras, min(OUTRAS, len(outras)))
        sorteio.shuffle(itens)
        usadas = {x[0] for v in amostras.values() for x in v}
        inteiras = [r["arquivo"] for r in frases if r["arquivo"] not in usadas]
        inteiras = sorteio.sample(inteiras, min(a.frases, len(inteiras)))
        with tempfile.TemporaryDirectory() as pasta:
            montada, lista = str(Path(pasta) / "montada.wav"), Path(pasta) / "lista.txt"
            lugares = montar(montada, itens)
            if not lugares:
                return None
            lista.write_text("".join(w + "".join(f"\t{x[0]}\t{x[1]}\t{x[2] - x[1]}" for x in amostras[w]) + "\n" for w in palavras), "utf-8")
            s = subprocess.run([a.programa, a.modelo, str(lista), montada, *inteiras], check=True, capture_output=True, text=True).stdout
        n = collections.Counter()
        achadas = [(r["arquivo"], palavras[int(r["palavra"]) - 1], int(r["inicio"]), int(r["inicio"]) + int(r["duracao"]))
                   for r in csv.DictReader(io.StringIO(s)) if r["isolada"] == "1" and float(r["confianca"]) >= 0.5]
        for w, i, f in lugares:
            ouvidas = {o for arq, o, de, ate in achadas if arq == montada and de < f + 8 and ate > i - 8}
            grupo = "cadastradas" if w in palavras else "outras"
            n[grupo] += 1
            n["certas"] += w in ouvidas
            n["trocadas" if w in palavras else "enganos"] += bool(ouvidas - {w})
        for arq, o, de, ate in achadas:
            if arq != montada:
                n["erradas em frases"] += not any(arq == x[0] and min(ate, x[2]) > max(de, x[1]) for x in vezes[o])
        for arq in inteiras:
            with wave.open(arq) as w:
                n["amostras de som"] += w.getnframes()
        return nome, n

    with ThreadPoolExecutor(4) as fila:
        casos = [x for x in fila.map(medir, sorted(pessoas.items())) if x]
    total = sum((n for _, n in casos), collections.Counter())
    for nome, n in casos:
        print(f"  {nome}: {n['certas']} de {n['cadastradas']}")
    print(f"{len(casos)} pessoas: certas {total['certas'] / total['cadastradas']:.1%} de {total['cadastradas']}, "
          f"trocadas {total['trocadas'] / total['cadastradas']:.1%}, outras aceitas {total['enganos'] / total['outras']:.1%} de {total['outras']}, "
          f"{total['erradas em frases']} disparos errados em {total['amostras de som'] / 16000 / 3600:.1f} h de frases")


if __name__ == "__main__":
    main()
