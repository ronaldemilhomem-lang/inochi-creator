"""Monta, para cada pessoa, o que o protótipo ouve: amostras, palavras soltas e frases.

Uso: python montagens.py livro  rotulos.jsonl destino [--sorteios 6] [--pessoas A,B]
     python montagens.py mswc   pasta_do_mswc destino [--sorteios 3]

`livro` recorta palavras de frases alinhadas (validacao/alinhar.py), uma pasta por
pessoa. `mswc` usa o Multilingual Spoken Words Corpus em português, que já vem com as
palavras recortadas de gravações de microfones comuns, com a pessoa identificada.

Cada caso vira uma pasta: amostras.wav, lista.txt, montada.wav e caso.json. Os sons são
reais; o que é montado é a pausa em volta deles, feita com ruído de fundo.
"""

import argparse
import collections
import csv
import json
import random
import subprocess
import sys
import wave
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "validacao"))
from isoladas import PAUSA, ler  # noqa: E402

VOCABULARIO, AMOSTRAS, REPETICOES, OUTRAS = 10, 5, 12, 120


def escrever(destino, sons):
    """Emenda (som, fundo) com pausas e devolve o lugar de cada som, em quadros."""
    partes, lugares, total = [], [], 0
    for som, fundo in sons:
        fundo = np.concatenate([fundo, fundo[::-1]])
        fundo = np.tile(fundo, PAUSA * 160 // len(fundo) + 1)[: PAUSA * 160]
        som, rampa = som[: len(som) // 160 * 160].copy(), np.linspace(0, 1, 80)
        som[:80] *= rampa
        som[-80:] *= rampa[::-1]
        partes += [fundo, som]
        n = len(som) // 160
        lugares.append((total + PAUSA, n))
        total += PAUSA + n
    with wave.open(str(destino), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(np.concatenate(partes + [fundo]).clip(-32768, 32767).astype("<i2").tobytes())
    return lugares


def do_livro(comecos):
    """`comecos`: quadros de silêncio no começo de cada frase da pessoa. Quando a gravação já
    começa falando, o fundo vem da que tem o silêncio mais longo."""
    def fundo_de(x, comeco):
        return x[: max(comeco - 8, 0) * 160]

    maior = max(comecos, key=comecos.get)
    reserva = fundo_de(ler(maior), comecos[maior])

    def pegar(item):
        arquivo, de, ate, comeco = item
        x = ler(arquivo)
        fundo = fundo_de(x, comeco)
        fundo = fundo if len(fundo) >= 1600 else reserva
        return (x[de * 160 : ate * 160], fundo) if len(fundo) >= 1600 else None

    return pegar


def sala(pasta, nome):
    """O meio segundo mais quieto de cada frase de uma pessoa do LapsBM: fundo de verdade, igual no caso inteiro."""
    pessoas = sorted(p for p in Path(pasta).iterdir() if p.name.startswith("LapsBM-"))
    trechos = []
    for f in sorted(pessoas[zlib.crc32(nome.encode()) % len(pessoas)].glob("*.wav")):
        x = ler(str(f))
        x = x - x.mean()
        blocos = [x[i : i + 4800] for i in range(0, len(x) - 4800, 1600)]
        blocos = [b for b in blocos if b.std() > 1]
        if blocos:
            trechos.append(min(blocos, key=lambda b: b.std()))
    return min(trechos, key=lambda b: b.std())


def do_mswc(pasta, fundo):
    def pegar(item):
        b = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{pasta}/pt/clips/{item}", "-ar", "16000", "-ac", "1", "-f", "s16le", "-"],
                           check=True, capture_output=True).stdout
        x = np.frombuffer(b, "<i2").astype(float)
        fala = np.flatnonzero(np.abs(x) > 8)  # o corpus completa o segundo com zeros
        if len(fala) < 3200:
            return None
        x = x[fala[0] : fala[-1] + 1]
        # O corpus não traz o fundo da gravação: usa o de uma sala de verdade, 35 dB abaixo da palavra.
        return x, fundo * (np.sqrt(np.mean(x**2)) * 10 ** (-35 / 20) / fundo.std())

    return pegar


def casos_do_livro(a):
    pessoas = collections.defaultdict(list)
    for linha in open(a.fonte, encoding="utf-8"):
        r = json.loads(linha)
        pessoas[Path(r["arquivo"]).parent.name].append(r)
    for nome, frases in sorted(pessoas.items()):
        if a.pessoas and nome not in a.pessoas.split(","):
            continue
        vezes = collections.defaultdict(list)
        for r in frases:
            dono, texto = np.array(r["palavra"]), Path(r["arquivo"]).with_suffix(".txt").read_text("utf-8").lower().split()
            if dono.max() + 1 != len(texto):
                continue
            for i, w in enumerate(texto):
                t = np.flatnonzero(dono == i)
                if len(t) >= 8:
                    vezes[w].append((r["arquivo"], int(t[0]), int(t[-1]) + 1, int(np.flatnonzero(dono >= 0)[0])))
        boas = [w for w, v in vezes.items() if len(w) >= 5 and len({x[0] for x in v}) >= AMOSTRAS + 3 and np.median([x[2] - x[1] for x in v]) >= 25]
        comecos = {x[0]: x[3] for v in vezes.values() for x in v}
        yield nome, vezes, boas, do_livro(comecos), [r["arquivo"] for r in frases]


def casos_do_mswc(a):
    pessoas = collections.defaultdict(lambda: collections.defaultdict(list))
    with open(f"{a.fonte}/s/pt_splits.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["VALID"] == "True" and r["WORD"].isalpha():
                pessoas[r["SPEAKER"][:12]][r["WORD"]].append(r["LINK"])
    for nome, vezes in sorted(pessoas.items()):
        yield nome, vezes, [w for w, v in vezes.items() if len(w) >= 5 and len(v) >= AMOSTRAS + 2], do_mswc(a.fonte, sala(a.salas, nome)), []


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tipo", choices=("livro", "mswc"))
    p.add_argument("fonte")
    p.add_argument("destino")
    p.add_argument("--sorteios", type=int, default=1)
    p.add_argument("--salas", default="lapsbm16k", help="pasta do LapsBM, de onde sai o fundo do mswc")
    p.add_argument("--pessoas")
    p.add_argument("--frases", type=int, default=120, help="frases inteiras por caso")
    p.add_argument("--minimo", type=int, default=5, help="palavras que a pessoa precisa ter")
    a = p.parse_args()

    def montar(caso):
        (nome, vezes, boas, pegar, arquivos), k = caso
        sorteio = random.Random(f"{nome}{k}")
        palavras = sorteio.sample(sorted(boas), min(VOCABULARIO, len(boas)))
        amostras, itens = [], []
        for w in palavras:
            v = sorteio.sample(vezes[w], len(vezes[w]))
            sons = [(x, s) for x in v if (s := pegar(x))]
            amostras += [(w, x, s) for x, s in sons[:AMOSTRAS]]
            itens += [(w, s) for _, s in sons[AMOSTRAS : AMOSTRAS + REPETICOES]]
        fora = [(w, x) for w, v in vezes.items() if w not in palavras and len(w) >= 4 for x in v]
        itens += [(w, s) for w, x in sorteio.sample(fora, min(OUTRAS, len(fora))) if (s := pegar(x))]
        sorteio.shuffle(itens)
        pasta = Path(a.destino) / f"{nome}-{k}"
        pasta.mkdir(parents=True, exist_ok=True)
        lugares = escrever(pasta / "amostras.wav", [s for _, _, s in amostras])
        linhas = collections.defaultdict(str)
        for (w, _, _), (de, n) in zip(amostras, lugares):
            linhas[w] += f"\t{de}\t{n}"
        (pasta / "lista.txt").write_text("".join(f"{w}{linhas[w]}\n" for w in palavras), "utf-8")
        usadas = {x[0] for _, x, _ in amostras if arquivos}
        livres = [x for x in arquivos if x not in usadas]
        frases = sorteio.sample(livres, min(a.frases, len(livres)))
        ditas = {f: [(w, x[1], x[2]) for w in palavras for x in vezes[w] if x[0] == f] for f in frases}
        lugares = escrever(pasta / "montada.wav", [s for _, s in itens])
        json.dump({"pessoa": nome, "palavras": palavras, "itens": [(w, de, n) for (w, _), (de, n) in zip(itens, lugares)], "frases": ditas},
                  open(pasta / "caso.json", "w", encoding="utf-8"), ensure_ascii=False)
        return f"{pasta.name}: {len(palavras)} palavras, {sum(w in palavras for w, _ in itens)} repetições"

    casos = []
    for c in (casos_do_livro if a.tipo == "livro" else casos_do_mswc)(a):
        if len(c[2]) >= a.minimo:
            casos += [(c, k) for k in range(max(1, min(a.sorteios, len(c[2]) // VOCABULARIO)))]
    with ThreadPoolExecutor(4) as fila:
        for linha in fila.map(montar, casos):
            print(linha, flush=True)


if __name__ == "__main__":
    main()
