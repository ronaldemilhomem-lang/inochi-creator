"""Refina o modelo de treinar_fonemas.py para separar melhor os sons parecidos.

O treino comum ensina cada som sozinho. Este compara todos: em cada quadro, aumenta a
nota do som certo e diminui a dos que disputam com ele. Mexe nas gaussianas e na
projeção; o formato do modelo é o mesmo e não vira rede neural.

Uso: python refinar_fonemas.py entrada.vzf saida.vzf dados.bin dados.txt [mais.bin mais.txt]...
     [--dividir] [--epocas 3] [--com-teste]
"""

import argparse
import struct
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import treinar_fonemas as T

NITIDEZ = 0.3  # quanto a nota dos quadros vale na disputa; 1 seria confiança demais
LOTE = 2048
PASSO = {"media": 0.012, "precisao": 0.006, "peso": 0.02, "projecao": 0.002}


def carregar(caminho):
    dados = open(caminho, "rb").read()
    n, M, D, _, mfcc = struct.unpack("<5I", dados[4:24])
    formas = {"prior": (mfcc,), "A": (D, mfcc * (2 * T.LADO + 1)), "b": (D,), "transicao": (n, n), "fica": (3 * n,),
              "peso": (3 * n, M), "media": (3 * n, M, D), "precisao": (3 * n, M, D), "calibracao": (18,)}
    numeros, i, saida = np.frombuffer(dados, "<f4", offset=24), 0, {}
    for nome, forma in formas.items():
        n = int(np.prod(forma))
        saida[nome] = numeros[i:i + n].reshape(forma).copy()
        i += n
    return saida


def misturas(m):
    r = T.Misturas(np.zeros(1), np.ones(1))
    r.peso, r.media, r.var = np.exp(m["peso"].astype(float)), m["media"].astype(float), 1 / m["precisao"].astype(float)
    return r


def quadros(m, frases):
    """As características de cada quadro e o estado certo, pelo alinhamento com o texto."""
    modelo = misturas(m)

    def um(f):
        x = T.emendar(T.normalizar(f, m["prior"])).astype(np.float32)
        rede = T.grafo(f["palavras"])
        c = T.alinhar(modelo.logs(x @ m["A"].T - m["b"]), rede)
        return None if c is None else (x, rede[0][c])
    with ThreadPoolExecutor(4) as fila:
        prontas = [p for p in fila.map(um, frases) if p]
    certo = np.concatenate([p[1] for p in prontas])
    # Milhões de linhas: uma por vez, para não ter duas cópias na memória.
    X = np.empty((len(certo), m["A"].shape[1]), np.float32)
    fim = len(X)
    while prontas:
        x = prontas.pop()[0]
        X[fim - len(x):fim] = x
        fim -= len(x)
    return X, certo


def refinar(m, X, certo, epocas, semente=0):
    E, M, D = m["media"].shape
    # Sons raros pesam mais, sem chegar a valer o mesmo que os comuns.
    n = np.bincount(certo, minlength=E) + 100
    valor = np.sqrt(n.mean() / n)
    valor = (valor / valor[certo].mean()).astype(np.float32)
    p = {"media": m["media"].reshape(-1, D).copy(), "precisao": np.log(m["precisao"].reshape(-1, D)),
         "peso": m["peso"].reshape(-1).copy(), "A": m["A"].copy(), "b": m["b"].copy()}
    precisao0 = p["precisao"].copy()
    passo = {"media": PASSO["media"], "precisao": PASSO["precisao"], "peso": PASSO["peso"],
             "A": PASSO["projecao"] / X[:200_000].std(0), "b": PASSO["projecao"]}
    primeiro = {k: np.zeros_like(v) for k, v in p.items()}
    segundo = {k: np.zeros_like(v) for k, v in p.items()}
    sorteio, k, total = np.random.default_rng(semente), 0, epocas * (len(X) // LOTE)
    for epoca in range(epocas):
        ordem, perda, bons, comeco = sorteio.permutation(len(X)), 0.0, 0.0, time.time()
        for i in range(len(X) // LOTE):
            indices = ordem[i * LOTE:(i + 1) * LOTE]
            z, y = X[indices], certo[indices]
            x = z @ p["A"].T - p["b"]
            mu, prec = p["media"], np.exp(p["precisao"])
            c = p["peso"] + 0.5 * (p["precisao"].sum(1) - D * np.log(2 * np.pi) - (mu * mu * prec).sum(1))
            c = (c - 0.5 * (x * x) @ prec.T + x @ (mu * prec).T).reshape(LOTE, E, M)
            maior = c.max(2, keepdims=True)
            parte = np.exp(c - maior)
            soma = parte.sum(2)
            parte /= soma[..., None]
            q = NITIDEZ * (maior[..., 0] + np.log(soma))
            q = np.exp(q - q.max(1, keepdims=True))
            q /= q.sum(1, keepdims=True)
            perda -= np.mean(valor[y] * np.log(q[np.arange(LOTE), y] + 1e-9))
            bons += np.mean((q.argmax(1) // 3 == y // 3)[y > 2])
            q[np.arange(LOTE), y] -= 1
            q *= valor[y][:, None] * NITIDEZ / LOTE
            g = (q[..., None] * parte).reshape(LOTE, -1).astype(np.float32)
            n0, n1, n2 = g.sum(0), g.T @ x, g.T @ (x * x)
            dx = g @ (mu * prec) - x * (g @ prec)
            derivada = {"media": prec * (n1 - mu * n0[:, None]), "peso": n0, "A": dx.T @ z, "b": -dx.sum(0),
                        "precisao": 0.5 * n0[:, None] - 0.5 * prec * (n2 - 2 * mu * n1 + mu * mu * n0[:, None])}
            k += 1
            ritmo = 0.5 * (1 + np.cos(np.pi * k / total))
            for nome, d in derivada.items():  # Adam
                primeiro[nome] = 0.9 * primeiro[nome] + 0.1 * d
                segundo[nome] = 0.999 * segundo[nome] + 0.001 * d * d
                p[nome] -= (passo[nome] * ritmo * (primeiro[nome] / (1 - 0.9 ** k))
                            / (np.sqrt(segundo[nome] / (1 - 0.999 ** k)) + 1e-8)).astype(np.float32)
            np.clip(p["precisao"], precisao0 - 1.5, precisao0 + 1.5, out=p["precisao"])
        lotes = len(X) // LOTE
        print(f"Época {epoca + 1}: perda {perda / lotes:.4f}, quadros certos no treino {bons / lotes:.1%}, "
              f"{time.time() - comeco:.0f} s", flush=True)
    peso = p["peso"].reshape(E, M)
    return m | {"A": p["A"], "b": p["b"], "media": p["media"].reshape(E, M, D), "precisao": np.exp(p["precisao"]).reshape(E, M, D),
                "peso": peso - np.log(np.exp(peso).sum(1, keepdims=True))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("entrada")
    p.add_argument("saida")
    p.add_argument("dados", nargs="+", help="pares .bin e .txt de dados_treino")
    p.add_argument("--dividir", action="store_true", help="dobra as gaussianas antes de começar")
    p.add_argument("--epocas", type=int, default=3)
    p.add_argument("--com-teste", action="store_true", help="aprende também com as pessoas do teste do LapsBM")
    a = p.parse_args()
    m = carregar(a.entrada)
    fora = T.reservadas(a.com_teste)
    frases = [f for b, t in zip(a.dados[::2], a.dados[1::2]) for f in T.ler(b, t) if f["pessoa"] not in fora]
    X, certo = quadros(m, frases)
    print(f"{len(frases)} gravações de {len({f['pessoa'] for f in frases})} pessoas, {len(X)} quadros", flush=True)
    if a.dividir:
        d = 0.2 / np.sqrt(m["precisao"])
        m["media"] = np.concatenate([m["media"] - d, m["media"] + d], 1)
        m["precisao"] = np.concatenate([m["precisao"]] * 2, 1)
        m["peso"] = np.concatenate([m["peso"]] * 2, 1) - np.float32(np.log(2))
    m = refinar(m, X, certo, a.epocas)
    T.salvar(a.saida, misturas(m), m["A"], m["b"], m["prior"], m["transicao"], m["fica"], m["calibracao"])


if __name__ == "__main__":
    main()
