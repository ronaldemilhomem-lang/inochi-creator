"""Alinha as frases de um corpus com o modelo pronto, para medir palavras nele.

Uso: python alinhar.py modelo.vzf dados.bin dados.txt rotulos.jsonl

Os dados vêm do programa `dados_treino`. A saída diz, para cada quadro, de que
palavra da frase ele é (-1 é silêncio). O alinhamento é automático.
"""

import json
import struct
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "treinamento"))
from treinar_fonemas import Misturas, alinhar, emendar, grafo, ler, normalizar  # noqa: E402


def carregar(caminho):
    b = Path(caminho).read_bytes()
    F, M, D, lado, C = struct.unpack("<5I", b[4:24])
    v, i = np.frombuffer(b, "<f4", offset=24), 0

    def pegar(*forma):
        nonlocal i
        n = int(np.prod(forma))
        i += n
        return v[i - n : i].reshape(forma)

    prior, A, base = pegar(C), pegar(D, (2 * lado + 1) * C), pegar(D)
    pegar(F, F), pegar(3 * F)  # a sequência e a duração não entram no alinhamento
    m = Misturas(np.zeros(D), np.ones(D))
    m.peso, m.media, m.var = np.exp(pegar(3 * F, M).astype(float)), pegar(3 * F, M, D).astype(float), 1 / pegar(3 * F, M, D).astype(float)
    return prior, A, base, m


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    prior, A, base, modelo = carregar(sys.argv[1])

    def um(f):
        rede = grafo(f["palavras"])
        c = alinhar(modelo.logs(emendar(normalizar(f, prior)) @ A.T - base), rede)
        return None if c is None else json.dumps({"arquivo": f["arquivo"], "palavra": rede[3][c].tolist()})

    with ThreadPoolExecutor() as fila, open(sys.argv[4], "w", encoding="utf-8") as s:
        s.writelines(linha + "\n" for linha in fila.map(um, ler(sys.argv[2], sys.argv[3])) if linha)


if __name__ == "__main__":
    main()
