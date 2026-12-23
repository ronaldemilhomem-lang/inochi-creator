"""Avalia o reconhecedor de fonemas em fala contínua, em pessoas fora do treino.

Uso: python fonemas.py caminho/fonemas_wav modelo.vzf rotulos.jsonl [--calibrar]

`rotulos.jsonl` sai do treino com --rotulos. A referência é o alinhamento
automático da frase escrita com o áudio, não uma transcrição feita por
foneticistas. Quando a palavra admite mais de uma pronúncia, vale a que o
próprio modelo achou mais provável, o que favorece um pouco o resultado.
"""

import argparse
import collections
import csv
import io
import json
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

FONEMAS = ("sil a eh e i oh o u an en in on un y w p b t d k g tch dj f v s z ch j rr m n nh l lh r").split()
CLASSES = {"vogal": "a eh e i oh o u", "vogal nasal": "an en in on un", "semivogal": "y w",
           "plosiva": "p b t d k g", "africada": "tch dj", "fricativa": "f v s z ch j rr",
           "nasal": "m n nh", "lateral": "l lh", "vibrante": "r"}
CLASSE = {f: c for c, fs in CLASSES.items() for f in fs.split()}


def sequencia(estados):
    s, antes = [], None
    for t, e in enumerate(estados):
        if antes is None or e // 3 != antes // 3 or (e % 3 == 0 and antes % 3 == 2):
            s.append([FONEMAS[e // 3], t, 0])
        s[-1][2] += 1
        antes = e
    return [x for x in s if x[0] != "sil"]


def distancia(ref, hip):
    """Alinha as duas sequências; devolve pares (referência, ouvido)."""
    R, H = len(ref), len(hip)
    d = np.zeros((R + 1, H + 1), int)
    d[:, 0], d[0] = np.arange(R + 1), np.arange(H + 1)
    for i in range(1, R + 1):
        for j in range(1, H + 1):
            d[i, j] = min(d[i - 1, j - 1] + (ref[i - 1] != hip[j - 1]), d[i - 1, j] + 1, d[i, j - 1] + 1)
    pares, i, j = [], R, H
    while i or j:
        if i and j and d[i, j] == d[i - 1, j - 1] + (ref[i - 1] != hip[j - 1]):
            i, j = i - 1, j - 1
            pares.append((i, j))
        elif i and d[i, j] == d[i - 1, j] + 1:
            i -= 1
            pares.append((i, None))
        else:
            j -= 1
            pares.append((None, j))
    return pares


def ouvir(programa, modelo, arquivos, extras):
    def lote(a):
        return subprocess.run([programa, modelo, *extras, *a], check=True, capture_output=True, text=True).stdout
    saida = collections.defaultdict(list)
    with ThreadPoolExecutor(4) as fila:
        for texto in fila.map(lote, [arquivos[i::4] for i in range(4) if arquivos[i::4]]):
            for r in csv.DictReader(io.StringIO(texto)):
                if r["fonema"] != "sil":
                    saida[r["arquivo"]].append((r["fonema"], float(r["confianca"])))
    return saida


def avaliar(rotulos, ouvidos):
    erros = collections.Counter()
    porclasse = collections.defaultdict(lambda: [0, 0, 0])
    conf = []
    trocas = collections.Counter()
    for r in rotulos:
        ref = [x[0] for x in sequencia(r["estados"])]
        hip = ouvidos[r["arquivo"]]
        erros["total"] += len(ref)
        for i, j in distancia(ref, [h[0] for h in hip]):
            if i is None:
                erros["inserido"] += 1
                conf.append((hip[j][1], 0))
                continue
            c = porclasse[CLASSE[ref[i]]]
            c[0] += 1
            if j is None:
                erros["perdido"] += 1
                continue
            certo = ref[i] == hip[j][0]
            erros["trocado"] += not certo
            c[1] += certo
            c[2] += CLASSE[ref[i]] == CLASSE[hip[j][0]]
            conf.append((hip[j][1], certo))
            if not certo:
                trocas[(ref[i], hip[j][0])] += 1
    return erros, porclasse, np.array(conf), trocas


def calibrar(caminho, conf):
    """Ajusta por regressão logística a confiança gravada no modelo."""
    with open(caminho, "r+b") as f:
        f.seek(-72, 2)  # seguido pelos oito números das palavras
        a, b = struct.unpack("<2f", f.read(8))
        p = np.clip(conf[:, 0], 1e-4, 1 - 1e-4)
        folga = (np.log(p / (1 - p)) - b) / a
        X = np.stack([folga, np.ones(len(p))], 1)
        w = np.zeros(2)
        for _ in range(50):
            q = 1 / (1 + np.exp(-X @ w))
            w += np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + 1e-6 * np.eye(2), X.T @ (conf[:, 1] - q))
        f.seek(-72, 2)  # seguido pelos oito números das palavras
        f.write(struct.pack("<2f", *w))
    print(f"Confiança calibrada com {len(conf)} fonemas: escala {w[0]:.3f}, base {w[1]:.3f}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("programa")
    p.add_argument("modelo")
    p.add_argument("rotulos")
    p.add_argument("--grupo", default="teste")
    p.add_argument("--calibrar", action="store_true", help="ajusta a confiança no grupo de calibração")
    p.add_argument("--sequencia")
    p.add_argument("--troca")
    p.add_argument("--sem-voz")
    a = p.parse_args()
    grupo = "calibracao" if a.calibrar else a.grupo
    rotulos = [r for r in map(json.loads, open(a.rotulos, encoding="utf-8")) if r["grupo"] == grupo]
    extras = [x for n in ("sequencia", "troca", "sem_voz") if getattr(a, n) for x in (f"--{n.replace(chr(95), chr(45))}", getattr(a, n))]
    e, classes, conf, trocas = avaliar(rotulos, ouvir(a.programa, a.modelo, [r["arquivo"] for r in rotulos], extras))
    n = e["total"]
    print(f"{len(rotulos)} frases, {n} fonemas; erro {(e['trocado'] + e['perdido'] + e['inserido']) / n:.1%} "
          f"(trocados {e['trocado'] / n:.1%}, perdidos {e['perdido'] / n:.1%}, inseridos {e['inserido'] / n:.1%})")
    if a.calibrar:
        calibrar(a.modelo, conf)
        return
    for c, (t, certo, mesma) in classes.items():
        print(f"  {c:12s} {t:5d}  fonema certo {certo / t:.1%}  classe certa {mesma / t:.1%}")
    print("Trocas mais comuns:", ", ".join(f"{x}->{y} {k}" for (x, y), k in trocas.most_common(10)))
    faixas = np.clip((conf[:, 0] * 10).astype(int), 0, 9)
    ece = sum(abs(conf[faixas == b].mean(0) @ [1, -1]) * np.mean(faixas == b) for b in set(faixas))
    print(f"Erro de calibração da confiança: {ece:.1%}")
    for corte in (0.0, 0.3, 0.5, 0.7):
        aceitos = conf[conf[:, 0] >= corte]
        if len(aceitos):
            print(f"  aceitando confiança >= {corte:.1f}: {len(aceitos) / len(conf):.1%} dos fonemas, {aceitos[:, 1].mean():.1%} certos")


if __name__ == "__main__":
    main()
