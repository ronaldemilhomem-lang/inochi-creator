"""Mede a boca do personagem: a forma certa, na hora certa, sem tremer.

Uso: python boca.py modelo.vzf dados.bin dados.txt formas.txt [--detalhes]

`dados.bin` e `dados.txt` saem de `dados_treino` com as gravações e as frases;
`formas.txt`, de VozCore.ProvaDaBoca com os mesmos arquivos, na mesma ordem. A
referência é o alinhamento automático da frase com o áudio, que não foi conferido por
foneticistas. O atraso é o que faz a boca e a referência combinarem mais.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "treinamento"))
import refinar_fonemas as R  # noqa: E402
import treinar_fonemas as T  # noqa: E402

FORMAS = "fechada A E I O U nasal labial labiodental dental palatal velar comum".split()
FORMA = dict(zip("sil a eh e i oh o u an en in on un y w p b m f v t d n l r s z ch j tch dj nh lh k g rr".split(),
                 [0, 1, 2, 2, 3, 4, 4, 5, 6, 6, 6, 6, 6, 3, 5, 7, 7, 7, 8, 8, 9, 9, 9, 9, 9, 9, 9, 10, 10, 10, 10, 10, 10, 11, 11, 11]))
LABIAL, COMUM = 7, 12


def referencias(modelo, frases):
    m = R.carregar(modelo)
    misturas = R.misturas(m)
    forma = np.array([FORMA[f] for f in T.FONEMAS])

    def uma(f):
        x = T.emendar(T.normalizar(f, m["prior"])).astype(np.float32)
        rede = T.grafo(f["palavras"])
        c = T.alinhar(misturas.logs(x @ m["A"].T - m["b"]), rede)
        return None if c is None else forma[rede[0][c] // 3]
    with ThreadPoolExecutor(4) as fila:
        return list(fila.map(uma, frases))


def trechos(r):
    limites = np.flatnonzero(np.diff(r)) + 1
    return zip(np.r_[0, limites], np.r_[limites, len(r)])


def medir(pares, atraso):
    r = np.concatenate([r[:len(h) - atraso] for r, h in pares])
    h = np.concatenate([h[atraso:atraso + len(r)] for r, h in pares])
    return r[r > 0], h[r > 0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("modelo")
    p.add_argument("bin")
    p.add_argument("txt")
    p.add_argument("formas")
    p.add_argument("--detalhes", action="store_true", help="o acerto de cada forma")
    a = p.parse_args()
    ouvidas = [np.array(linha.split(), int) for linha in open(a.formas)]
    pares = [(r, h) for r, h in zip(referencias(a.modelo, T.ler(a.bin, a.txt)), ouvidas) if r is not None]
    certo = {d: np.mean(np.equal(*medir(pares, d))) for d in range(30)}
    d = max(certo, key=certo.get)
    r, h = medir(pares, d)
    fala = len(r) / 100
    trocas = sum(int(np.sum(np.diff(h) != 0)) for _, h in pares)
    aberta = np.mean([(np.mean(h[r > 0] != 0)) for r, h in [(r, h[d:d + len(r)]) for r, h in pares] if len(h) == len(r)])
    fecham = [np.isin(h[max(0, i + d - 2):j + d + 2], (0, LABIAL)).any() for r, h in pares for i, j in trechos(r) if r[i] == LABIAL]
    print(f"{len(pares)} frases, {fala:.0f} s de fala. Atraso da boca: {10 * d} ms")
    print(f"  forma certa {np.mean(r == h):.1%}, boca comum (sem certeza) {np.mean(h == COMUM):.1%}, outra forma {np.mean((r != h) & (h != COMUM)):.1%}")
    print(f"  boca aberta durante a fala {aberta:.1%}; lábios fecham em {np.mean(fecham):.1%} dos p, b e m; {trocas / fala:.1f} trocas por segundo de fala")
    if a.detalhes:
        for f in range(1, COMUM):
            if (r == f).any():
                print(f"  {FORMAS[f]:12s} {np.sum(r == f) / 100:5.0f} s  certa {np.mean(h[r == f] == f):.1%}")


if __name__ == "__main__":
    main()
