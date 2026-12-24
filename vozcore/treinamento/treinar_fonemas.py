"""Treina o modelo fonético do VozCore: um HMM de três estados por fonema, com
misturas de gaussianas. Não usa rede neural.

Uso: python treinar_fonemas.py dados.bin dados.txt modelo.vzf [--mais a.bin a.txt]...
     [--com-teste] [--rotulos rotulos.jsonl]

Os dados vêm do programa `dados_treino`; os de --mais (outros corpora, variações)
só entram no treino. As pessoas são separadas em três grupos sem repetição: treino,
calibração da confiança e teste. Depois passe o modelo por refinar_fonemas.py.
"""

import argparse
import json
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numba
import numpy as np

FONEMAS = ("sil a eh e i oh o u an en in on un y w p b t d k g tch dj f v s z ch j rr m n nh l lh r").split()
INDICE = {f: i for i, f in enumerate(FONEMAS)}
ESTADOS = 3 * len(FONEMAS)
LADO = 4  # quadros de contexto de cada lado
DIMENSAO = 36
CALIBRACAO = [f"LapsBM-{p}" for p in ("F035", "M007", "M016", "M030")]
TESTE = [f"LapsBM-{p}" for p in ("F006", "F014", "F026", "M002", "M009", "M018", "M024", "M033")]


def reservadas(com_teste):
    """As pessoas que o treino não pode ouvir."""
    return set(CALIBRACAO if com_teste else CALIBRACAO + TESTE)


def ler(bin_, txt):
    dados = np.fromfile(bin_, "<f4").reshape(-1, 14)
    frases, inicio = [], 0
    for linha in Path(txt).read_text("utf-8").splitlines():
        arquivo, n, texto = linha.split("\t")
        n = int(n)
        palavras = [[[[INDICE[s] for s in forma.split("+") if s] for forma in posicao.split("|")]
                     for posicao in palavra.split()] for palavra in texto.split("/")]
        frases.append({"arquivo": arquivo, "pessoa": Path(arquivo).parent.name,
                       "mfcc": dados[inicio:inicio + n, :13], "voz": dados[inicio:inicio + n, 13] > 0,
                       "palavras": palavras})
        inicio += n
    return frases


def normalizar(frase, prior):
    """Média móvel só dos quadros com voz. O motor faz a mesma conta ao vivo."""
    media, vistos = prior.copy(), 0
    saida = np.empty_like(frase["mfcc"])
    for t, x in enumerate(frase["mfcc"]):
        if frase["voz"][t]:
            vistos += 1
            media += (x - media) / min(vistos + 50, 300)
        saida[t] = x - media
    return saida


def emendar(x):
    t = np.arange(len(x))
    return np.concatenate([x[np.clip(t + d, 0, len(x) - 1)] for d in range(-LADO, LADO + 1)], axis=1)


def grafo(palavras):
    """Rede de estados com todas as formas de dizer a frase e silêncio opcional."""
    estado, antes, dono = [], [], []

    def fonema(f, entradas, palavra=-1):
        dono.extend([palavra] * 3)
        for k in range(3):
            i = len(estado)
            estado.append(3 * f + k)
            antes.append([i] + (entradas if k == 0 else [i - 1]))
        return i

    saidas = [fonema(0, [-1]), -1]  # -1 é o começo da frase
    for indice, palavra in enumerate(palavras):
        for posicao in palavra:
            novas = []
            for forma in posicao:
                e = list(saidas)
                for f in forma:
                    e = [fonema(f, e, indice)]
                novas += e
            saidas = sorted(set(novas))
        saidas = saidas + [fonema(0, list(saidas))]
    largura = max(map(len, antes))
    matriz = np.array([a + [a[0]] * (largura - len(a)) for a in antes])
    return np.array(estado), matriz, saidas, np.array(dono)


@numba.njit(nogil=True, cache=True)
def _viterbi(obs, antes, finais):
    T, S = obs.shape
    d = np.full(S + 1, -np.inf)
    d[S] = 0  # a posição extra (índice -1) é o começo da frase
    novo = np.empty(S + 1)
    novo[S] = -np.inf
    volta = np.empty((T, S), np.int32)
    for t in range(T):
        for s in range(S):
            melhor, de = -np.inf, antes[s, 0]
            for k in range(antes.shape[1]):
                v = d[antes[s, k]]
                if v > melhor:
                    melhor, de = v, antes[s, k]
            novo[s] = melhor + obs[t, s]
            volta[t, s] = de
        d[:] = novo
    s = finais[0]
    for f in finais:
        if d[f] > d[s]:
            s = f
    caminho = np.empty(T, np.int32)
    if d[s] == -np.inf:
        caminho[:] = -1
        return caminho
    for t in range(T - 1, -1, -1):
        caminho[t] = s
        s = volta[t, s]
    return caminho


def alinhar(logs, rede):
    estado, antes, saidas, _ = rede
    caminho = _viterbi(logs[:, estado].astype(np.float64), antes, np.array(saidas))
    return None if caminho[0] < 0 else caminho


class Misturas:
    def __init__(self, media, variancia):
        self.peso = np.ones((ESTADOS, 1))
        self.media = np.repeat(media[None, None], ESTADOS, 0)
        self.var = np.repeat(variancia[None, None], ESTADOS, 0)
        self.piso = variancia * 0.02

    def componentes(self, x):
        E, M, D = self.media.shape
        p = 1 / self.var.reshape(-1, D)
        m = self.media.reshape(-1, D)
        c = np.log(self.peso.reshape(-1) + 1e-30) - 0.5 * (D * np.log(2 * np.pi) - np.log(p).sum(1) + (m * m * p).sum(1))
        return (c - 0.5 * (x * x) @ p.T + x @ (m * p).T).reshape(len(x), E, M)

    def logs(self, x):
        c = self.componentes(x)
        maior = c.max(2)
        return maior + np.log(np.exp(c - maior[..., None]).sum(2))

    def reestimar(self, X, rotulo):
        E, M, D = self.media.shape
        n, s1, s2 = np.zeros((E, M)), np.zeros((E, M, D)), np.zeros((E, M, D))
        for e in range(E):
            x = X[rotulo == e]
            if len(x) == 0:
                continue
            p = 1 / self.var[e]
            c = np.log(self.peso[e] + 1e-30) + 0.5 * np.log(p).sum(1) - 0.5 * (
                (x * x) @ p.T - 2 * x @ (self.media[e] * p).T + (self.media[e] ** 2 * p).sum(1))
            g = np.exp(c - c.max(1, keepdims=True))
            g /= g.sum(1, keepdims=True)
            n[e], s1[e], s2[e] = g.sum(0), g.T @ x, g.T @ (x * x)
        ok = n > 8
        m = s1 / np.maximum(n, 1)[..., None]
        v = np.maximum(s2 / np.maximum(n, 1)[..., None] - m * m, self.piso)
        self.media[ok], self.var[ok] = m[ok], v[ok]
        self.peso = np.where(ok, n, 1e-6)
        self.peso /= self.peso.sum(1, keepdims=True)

    def dividir(self):
        d = 0.2 * np.sqrt(self.var)
        self.media = np.concatenate([self.media - d, self.media + d], 1)
        self.var = np.concatenate([self.var] * 2, 1)
        self.peso = np.concatenate([self.peso / 2] * 2, 1)


def passo(modelo, frases, chave, fila):
    def um(f):
        c = alinhar(modelo.logs(f[chave]), f["rede"])
        return None if c is None else f["rede"][0][c]
    rotulos = list(fila.map(um, frases))
    usadas = [i for i, r in enumerate(rotulos) if r is not None]
    X = np.concatenate([frases[i][chave] for i in usadas])
    r = np.concatenate([rotulos[i] for i in usadas])
    modelo.reestimar(X, r)
    for i in usadas:
        frases[i]["rotulo"] = rotulos[i]
    return len(frases) - len(usadas)


def lda(frases):
    X = np.concatenate([f["emenda"] for f in frases if "rotulo" in f]).astype(np.float64)
    r = np.concatenate([f["rotulo"] for f in frases if "rotulo" in f])
    media = X.mean(0)
    dentro = np.zeros((X.shape[1],) * 2)
    entre = np.zeros_like(dentro)
    for e in range(ESTADOS):
        x = X[r == e]
        if len(x) < 10:
            continue
        m = x.mean(0)
        dentro += (x - m).T @ (x - m)
        entre += len(x) * np.outer(m - media, m - media)
    dentro = dentro / len(X) + 1e-6 * np.eye(len(dentro))
    raiz = np.linalg.inv(np.linalg.cholesky(dentro))
    _, vetores = np.linalg.eigh(raiz @ (entre / len(X)) @ raiz.T)
    A = vetores[:, ::-1][:, :DIMENSAO].T @ raiz
    return A.astype(np.float32), (A @ media).astype(np.float32)


def treinar(frases, fila, misturas):
    X = np.concatenate([f["simples"] for f in frases]).astype(np.float64)
    modelo = Misturas(X.mean(0), X.var(0))
    # Partida: silêncio onde não há voz; na voz, os sons divididos por igual.
    for f in frases:
        primeira = [s for p in f["palavras"] for pos in p for s in pos[0]]
        r = np.zeros(len(f["voz"]), np.int64)
        voz = np.flatnonzero(f["voz"])
        lista = np.array([3 * s + k for s in primeira for k in range(3)])
        r[voz] = lista[np.arange(len(voz)) * len(lista) // len(voz)]
        mudo = np.flatnonzero(~f["voz"])
        r[mudo] = np.arange(len(mudo)) % 3
        f["rotulo"] = r
    modelo.reestimar(X, np.concatenate([f["rotulo"] for f in frases]))
    for i in range(16):
        if i in (8, 12):
            modelo.dividir()
        passo(modelo, frases, "simples", fila)
    for rodada in range(2):
        A, b = lda(frases)
        for f in frases:
            f["final"] = f["emenda"] @ A.T - b
        X = np.concatenate([f["final"] for f in frases]).astype(np.float64)
        modelo = Misturas(X.mean(0), X.var(0))
        modelo.reestimar(X, np.concatenate([f["rotulo"] for f in frases]))
        while True:
            for _ in range(3):
                perdidas = passo(modelo, frases, "final", fila)
            print(f"LDA {rodada + 1}, {modelo.media.shape[1]} misturas; frases sem alinhamento: {perdidas}", flush=True)
            if modelo.media.shape[1] >= (misturas if rodada else 4):
                break
            modelo.dividir()
    return modelo, A, b


def bigramas(frases):
    """Probabilidade de um fonema vir depois de outro e a duração dos estados."""
    N = len(FONEMAS)
    n = np.full((N, N), 0.5)
    fica = np.zeros(ESTADOS)
    total = np.zeros(ESTADOS)
    for f in frases:
        r = f["rotulo"]
        muda = r[1:] != r[:-1]
        np.add.at(total, r[:-1], 1)
        np.add.at(fica, r[:-1][~muda], 1)
        novo = muda & (r[1:] % 3 == 0) & (r[:-1] % 3 == 2)
        np.add.at(n, (r[:-1][novo] // 3, r[1:][novo] // 3), 1)
    return np.log(n / n.sum(1, keepdims=True)), np.clip((fica + 1) / (total + 2), 0.05, 0.98)


def salvar(caminho, modelo, A, b, prior, transicao, fica, calibracao):
    E, M, D = modelo.media.shape
    with open(caminho, "wb") as f:
        f.write(b"VZF1" + struct.pack("<5I", len(FONEMAS), M, D, LADO, 13))
        for v in (prior, A, b, transicao, fica, np.log(modelo.peso + 1e-30), modelo.media, 1 / modelo.var, calibracao):
            np.ascontiguousarray(v, "<f4").tofile(f)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bin")
    p.add_argument("txt")
    p.add_argument("modelo")
    p.add_argument("--misturas", type=int, default=16)
    p.add_argument("--rotulos", help="grava o alinhamento de cada frase, para avaliar")
    p.add_argument("--mais", nargs=2, action="append", default=[], metavar=("BIN", "TXT"))
    p.add_argument("--com-teste", action="store_true", help="aprende também com as pessoas do teste; meça depois em outro corpus")
    a = p.parse_args()
    fora = reservadas(a.com_teste)
    frases = ler(a.bin, a.txt)
    treino = [f for f in frases if f["pessoa"] not in fora]
    prior = np.concatenate([f["mfcc"][f["voz"]] for f in treino]).mean(0)
    mais = [f for par in a.mais for f in ler(*par) if f["pessoa"] not in fora]
    treino += mais
    for f in frases + mais:
        x = normalizar(f, prior)
        f["emenda"] = emendar(x)
        d = np.gradient(x, axis=0)
        f["simples"] = np.concatenate([x, d, np.gradient(d, axis=0)], 1)
        f["rede"] = grafo(f["palavras"])
    print(f"Treino: {len(treino)} frases de {len({f['pessoa'] for f in treino})} pessoas", flush=True)
    with ThreadPoolExecutor(4) as fila:
        modelo, A, b = treinar(treino, fila, a.misturas)
        transicao, fica = bigramas(treino)
        # Alinhamento de referência das pessoas que o treino não viu.
        for f in frases:
            f["final"] = f["emenda"] @ A.T - b

        def rotular(f):
            c = alinhar(modelo.logs(f["final"]), f["rede"])
            f["rotulo"] = None if c is None else f["rede"][0][c]
            f["dono"] = None if c is None else f["rede"][3][c]
        list(fila.map(rotular, frases))
    # Confiança: dois números dos fonemas e seis das palavras, ajustados depois pelos
    # programas de validação, e dois da comparação com amostras (DTW). Estes vieram
    # de 222 pares da mesma palavra dita pela mesma pessoa contra 10.878 diferentes.
    # Os oito seguintes repetem os das palavras, para quando são ditas sozinhas.
    salvar(a.modelo, modelo, A, b, prior, transicao, fica,
           np.array([1.0, 0.0, 0.0, 0.05, 1.0, 0.0, 0.0, 0.0, 8.87, -7.01] + [0.0, 0.05, 1.0, 0.0, 0.0, 0.0, 8.87, -7.01]))
    if a.rotulos:
        with open(a.rotulos, "w", encoding="utf-8") as s:
            for f in frases:
                if f["rotulo"] is None:
                    continue
                grupo = "teste" if f["pessoa"] in TESTE else "calibracao" if f["pessoa"] in CALIBRACAO else "treino"
                s.write(json.dumps({"arquivo": f["arquivo"], "grupo": grupo, "estados": f["rotulo"].tolist(),
                                    "palavra": f["dono"].tolist()}) + "\n")
    certos = [np.mean(modelo.logs(f["final"]).argmax(1) // 3 == f["rotulo"] // 3) for f in frases
              if f["pessoa"] in TESTE and f["rotulo"] is not None]
    # Sons recortados: os limites já são conhecidos, só falta dizer qual é o som.
    bons = total = 0
    for f in frases:
        if f["pessoa"] not in TESTE or f["rotulo"] is None:
            continue
        fonema = f["rotulo"] // 3
        corte = np.flatnonzero(np.diff(fonema)) + 1
        logs = modelo.logs(f["final"]).reshape(len(fonema), -1, 3).max(2)
        for a_, b_ in zip([0, *corte], [*corte, len(fonema)]):
            if fonema[a_]:
                total += 1
                bons += logs[a_:b_, 1:].sum(0).argmax() + 1 == fonema[a_]
    print(f"Sons recortados da fala, com limites conhecidos: {bons / total:.1%} de {total}")
    print(f"Quadros de teste com o fonema certo, sem contexto: {np.mean(certos):.1%}")


if __name__ == "__main__":
    main()
