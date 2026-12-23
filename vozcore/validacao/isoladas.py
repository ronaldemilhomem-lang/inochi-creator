"""Mede palavras e sílabas ditas sozinhas, com vocabulário limitado.

Uso: python isoladas.py caminho/palavras_wav modelo.vzf rotulos.jsonl [--calibrar]

O corpus só tem frases. Cada palavra é recortada da gravação e colocada entre dois
trechos do ruído de fundo da mesma gravação. O som é real, mas o recorte é mais
difícil que uma palavra dita sozinha: vem mais curta e com restos das vizinhas.
Com amostra, usa-se outra vez em que a mesma pessoa disse a palavra.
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
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

PAUSA = 60  # quadros


def ler(arquivo):
    with wave.open(arquivo) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)


def recortar(rotulos, grupo, pasta):
    """Por pessoa: arquivo montado, lista de (palavra, início, fim, origem) nele."""
    pessoas = collections.defaultdict(list)
    for r in map(json.loads, open(rotulos, encoding="utf-8")):
        if r["grupo"] == grupo:
            pessoas[str(Path(r["arquivo"]).parent.name)].append(r)
    for nome, frases in sorted(pessoas.items()):
        partes, itens, total = [], [], 0
        for r in frases:
            x, dono = ler(r["arquivo"]), np.array(r["palavra"])
            texto = Path(r["arquivo"]).with_suffix(".txt").read_text("utf-8").split()
            comeco = int(np.flatnonzero(dono >= 0)[0])
            fundo = x[: max(comeco - 8, 0) * 160]
            if len(fundo) < 1600:
                continue
            fundo = np.concatenate([fundo, fundo[::-1]])  # ida e volta, sem emenda audível
            fundo = np.tile(fundo, PAUSA * 160 // len(fundo) + 1)[: PAUSA * 160]
            for i, palavra in enumerate(texto):
                t = np.flatnonzero(dono == i)
                if len(t) < 8:
                    continue
                de, ate = int(t[0]), int(t[-1]) + 1
                som = x[de * 160 : ate * 160].copy()
                rampa = np.linspace(0, 1, 80)
                som[:80] *= rampa
                som[-80:] *= rampa[::-1]
                partes += [fundo, som]
                total += PAUSA
                itens.append((palavra, total, total + ate - de, (r["arquivo"], de, ate - de)))
                total += ate - de
        destino = Path(pasta) / f"{nome}.wav"
        with wave.open(str(destino), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(np.concatenate(partes + [fundo]).astype("<i2").tobytes())
        yield str(destino), itens


def ajustar(X, y, base):
    """Regressão logística com uma parcela fixa."""
    w = np.zeros(X.shape[1])
    for _ in range(50):
        q = 1 / (1 + np.exp(-X @ w - base))
        w += np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + 1e-3 * np.eye(len(w)), X.T @ (y - q) - 1e-3 * w)
    return w


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    p.add_argument("--calibrar", action="store_true")
    p.add_argument("--tamanho", type=int, default=30)
    p.add_argument("--sorteios", type=int, default=4)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as pasta:
        pessoas = list(recortar(a.rotulos, "calibracao" if a.calibrar else "teste", pasta))

        def rodar(trabalho):
            (arquivo, itens), semente, repetidas, com = trabalho
            sorteio = random.Random(semente)
            vezes = collections.defaultdict(list)
            for i in itens:
                vezes[i[0]].append(i)
            if repetidas:  # precisa ter sido dita ao menos duas vezes
                nomes = sorted(w for w, v in vezes.items() if len(v) > 1)
            else:
                nomes = sorted(vezes)
            nomes = sorted(sorteio.sample(nomes, min(a.tamanho, len(nomes))))
            lista = Path(pasta) / f"{Path(arquivo).stem}-{semente}-{repetidas}-{com}.txt"
            origem = {w: vezes[w][0] for w in nomes}
            lista.write_text("".join(w + ("\t%s\t%d\t%d" % origem[w][3] if com else "") + "\n" for w in nomes), "utf-8")
            s = subprocess.run([a.programa, a.modelo, str(lista), arquivo], check=True, capture_output=True, text=True).stdout
            achados = list(csv.DictReader(io.StringIO(s)))
            saida = []
            for w, i, f, o in itens:
                if repetidas and w in origem and o == origem[w][3]:
                    continue
                meus = [r for r in achados if int(r["inicio"]) < f + 8 and int(r["inicio"]) + int(r["duracao"]) > i - 8]
                r = max(meus, key=lambda r: float(r["confianca"]), default=None)
                saida.append((w in origem, w == nomes[int(r["palavra"]) - 1] if r else False,
                              float(r["confianca"]) if r else -1.0, f - i, float(r["fonemas"]) if r else 0,
                              nomes[int(r["palavra"]) - 1] if r else "", w,
                              [1, float(r["folga"]), float(r["media"]), float(r["pior"]), float(r["fonemas"]),
                               np.log(int(r["duracao"]))] if r else None, float(r["dtw"]) if r else 0))
            return saida

        w = np.zeros(8)
        for repetidas, com in ((False, False), (True, False), (True, True)):
            with ThreadPoolExecutor(4) as fila:
                x = [r for s in fila.map(rodar, [(q, s, repetidas, com) for q in pessoas for s in range(a.sorteios)]) for r in s]
            if a.calibrar:
                g = [r for r in x if r[7]]
                X, y = np.array([r[7] for r in g]), np.array([r[1] for r in g], float)
                if com:  # só o peso do DTW, somado ao que a escrita já diz
                    w[6:] = ajustar(np.column_stack([np.ones(len(g)), [r[8] for r in g]]), y, X @ w[:6])
                elif not repetidas:
                    w[:6] = ajustar(X, y, 0)
            dentro, fora = [r for r in x if r[0]], [r for r in x if not r[0]]
            print(f"{'Com uma amostra' if com else 'Só com a escrita'}{', palavras que a pessoa repete' if repetidas else ''}: {len(pessoas)} pessoas, até {a.tamanho} palavras; "
                  f"{len(dentro)} cadastradas ditas, {len(fora)} não cadastradas ditas")
            for corte in (0.0, 0.3, 0.5, 0.7, 0.8, 0.9):
                certo = sum(r[1] and r[2] >= corte for r in dentro)
                troca = sum(not r[1] and r[2] >= corte for r in dentro)
                falso = sum(r[2] >= corte for r in fora)
                print(f"  confiança >= {corte}: certas {certo / len(dentro):.1%}, trocadas {troca / len(dentro):.1%}, "
                      f"desconhecidas aceitas {falso / len(fora):.1%}")
            trocas = collections.Counter((r[6], r[5]) for r in dentro if not r[1] and r[2] >= 0.3)
            print("  trocas mais comuns:", ", ".join(f"{d} por {o} ({n})" for (d, o), n in trocas.most_common(6)))
            for curta in (True, False):
                g = [r for r in x if (0 < r[4] < 4) == curta and r[2] >= 0]
                q = np.array([(r[2], r[1]) for r in g])
                faixas = [(q[:, 0] >= i / 5) & (q[:, 0] < (i + 1) / 5 + 1e-9) for i in range(5)]
                print(f"  {'curtas' if curta else 'longas'}, confiança dada e acerto real:",
                      "; ".join(f"{q[f, 0].mean():.2f}={q[f, 1].mean():.2f} ({f.sum()})" for f in faixas if f.any()))

        if a.calibrar:
            with open(a.modelo, "r+b") as f:
                f.seek(-32, 2)
                f.write(struct.pack("<8f", *w))
            print("Confiança calibrada:", w.round(3), "(os números acima são de antes)")


if __name__ == "__main__":
    main()
