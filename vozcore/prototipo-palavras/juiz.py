"""Treina e mede o juiz que decide se um trecho entre pausas é a palavra cadastrada.

Uso: python juiz.py pasta_dos_casos... [--guardar juiz.json] [--usar juiz.json]

Cada pasta de caso precisa de hoje.tsv (trechos --adaptar: o aplicativo como é) e novo.tsv
(trechos --pausa-geral --adaptar-sons). Sem --usar, cada pessoa é medida por um juiz
treinado só com as outras. O juiz é uma regressão logística.
"""

import argparse
import collections
import json
import wave
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

# O que sai do programa `trechos`, na ordem.
nomes = ["folga", "media", "pior", "rival", "dtw", "dtw_media", "relativa", "pior_relativa", "sons", "quadros", "dtw_sons", "dtw_sem_media"]
SONS = ["folga", "media", "pior", "logT"]            # o que a regra de hoje já olha, junto do dtw
REGUA = ["regua", "sobra", "relativa", "pior_relativa", "ritmo"]
RIVAIS = ["rival", "contra_dtw", "contra_media"]
CHANCES = ["dtw_sons", "sobra_sons", "contra_sons", "dtw_sem_media", "sobra_sem_media"]
GRUPOS = {
    "sons e dtw": SONS + ["dtw"],
    "+ régua": SONS + ["dtw"] + REGUA,
    "+ rivais": SONS + ["dtw"] + RIVAIS,
    "+ régua e rivais": SONS + ["dtw", "dtw_media"] + REGUA + RIVAIS,
    "+ chances": SONS + ["dtw", "dtw_media"] + REGUA + RIVAIS + CHANCES,
    "+ motor": SONS + ["dtw", "dtw_media"] + REGUA + RIVAIS + CHANCES + ["motor", "sons"],
}
LIMITES_DE_ENGANO = (0.006, 0.01, 0.02)
QUASE = 0.05  # o limite da segunda chance: o que deixaria passar 5% de outras palavras

BONUS_DO_MOTOR = 1.0  # na escala do juiz; escolhido nas vozes de ajuste


def ler_caso(pasta):
    pasta = Path(pasta)
    caso = json.load(open(pasta / "caso.json", encoding="utf-8"))
    normal, trechos, medidas, novo = {}, [], collections.defaultdict(dict), []
    corrigido = []
    for linha in open(pasta / "novo.tsv", encoding="utf-8"):
        c = linha.rstrip("\n").split("\t")
        if c[0] == "A":
            normal[int(c[1])] = [float(v) for v in c[2:]]
        elif c[0] == "T":
            trechos.append((c[1], c[2], int(c[3]), int(c[3]) + int(c[4])))
        elif c[0] == "M":
            certeza = min(max(float(c[5]), 1e-3), 1 - 1e-3)
            novo.append((c[1], int(c[3]), int(c[3]) + int(c[4]), int(c[2]), np.log(certeza / (1 - certeza))))
            if c[6] == "1":
                corrigido.append((*novo[-1][:4], float(c[5])))
        elif c[0] == "P":
            medidas[c[1], c[2]][int(c[3])] = dict(zip(nomes, map(float, c[4:])))
    saida = []
    for arquivo, n, de, ate in trechos:
        m = medidas[arquivo, n]
        for w, v in m.items():
            entre, outras, _, duracao, entre_sons, entre_sem_media = normal[w]
            v["logT"] = np.log(v["quadros"])
            v["regua"] = (v["dtw"] - entre) / max(outras - entre, 0.05)  # 0: igual às suas amostras; 1: como outra palavra
            v["sobra"] = v["dtw"] - entre
            v["sobra_sons"] = v["dtw_sons"] - entre_sons
            v["sobra_sem_media"] = v["dtw_sem_media"] - entre_sem_media
            v["ritmo"] = abs(v["logT"] - duracao)
            v["rival"] = np.arcsinh(v["rival"] / 10)
            v["folga"] = max(v["folga"], -10)
            v["contra_dtw"] = v["dtw"] - min((o["dtw"] for k, o in m.items() if k != w), default=3)
            v["contra_sons"] = v["dtw_sons"] - min((o["dtw_sons"] for k, o in m.items() if k != w), default=3)
            v["contra_media"] = v["media"] - max((o["media"] for k, o in m.items() if k != w), default=-8)
            v["motor"] = max((x[4] for x in novo if x[0] == arquivo and x[3] == w and x[1] < ate and x[2] > de), default=-8)
        saida.append((arquivo, de, ate, m))
    motor = []
    for linha in open(pasta / "hoje.tsv", encoding="utf-8"):
        c = linha.rstrip("\n").split("\t")
        if c[0] == "M" and c[6] == "1":
            motor.append((c[1], int(c[3]), int(c[3]) + int(c[4]), int(c[2]), float(c[5])))
    horas = sum(wave.open(f).getnframes() for f in caso["frases"]) / 16000 / 3600 if caso["frases"] else 0
    return {"pasta": pasta, "pessoa": caso["pessoa"], "caso": caso, "trechos": saida, "motor": motor, "corrigido": corrigido, "horas": horas}


def rotulo(c, arquivo, de, ate):
    """O que foi dito ali: a palavra do recorte da montagem, ou nada."""
    if not arquivo.endswith("montada.wav"):
        return None
    melhor = max(c["caso"]["itens"], key=lambda i: min(ate, i[1] + i[2]) - max(de, i[1]))
    return melhor[0] if min(ate, melhor[1] + melhor[2]) > max(de, melhor[1]) else None


def exemplos(casos, campos):
    X, y = [], []
    for c in casos:
        for arquivo, de, ate, m in c["trechos"]:
            certa = rotulo(c, arquivo, de, ate)
            for w, v in m.items():
                palavra = c["caso"]["palavras"][w - 1]
                if not arquivo.endswith("montada.wav") and any(d[0] == palavra and min(ate, d[2]) > max(de, d[1]) for d in c["caso"]["frases"][arquivo]):
                    continue
                X.append([v[k] for k in campos])
                y.append(palavra == certa)
    return np.array(X), np.array(y)


class Juiz:
    def __init__(self, campos):
        self.campos = campos

    def treinar(self, casos):
        X, y = exemplos(casos, self.campos)
        self.escala = StandardScaler().fit(X)
        self.regra = LogisticRegression(alpha=3, max_iter=2000).fit(self.escala.transform(X), y)
        self.media, self.desvio = self.escala.mean_, self.escala.scale_
        self.peso, self.base = self.regra.coef_[0], self.regra.intercept_[0]
        return self

    def nota(self, m):
        return {w: float((np.array([v[k] for k in self.campos]) - self.media) / self.desvio @ self.peso + self.base) for w, v in m.items()}

    def guardar(self, caminho, limites):
        json.dump({"campos": self.campos, "media": list(self.media), "desvio": list(self.desvio), "peso": list(self.peso), "base": float(self.base),
                   "limites": limites}, open(caminho, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    @classmethod
    def abrir(cls, caminho):
        d = json.load(open(caminho, encoding="utf-8"))
        j = cls(d["campos"])
        j.media, j.desvio, j.peso, j.base, j.limites = np.array(d["media"]), np.array(d["desvio"]), np.array(d["peso"]), d["base"], d["limites"]
        return j


def respostas(c, juiz):
    """(arquivo, de, até, palavra, nota) de cada trecho. O motor também pode aceitar sozinho,
    com o silêncio corrigido: ele acha a palavra quando a pausa não separou o trecho direito."""
    saida = []
    for arquivo, de, ate, m in c["trechos"]:
        if m:
            notas = juiz.nota(m)
            w = max(notas, key=notas.get)
            saida.append((arquivo, de, ate, w, notas[w]))
    saida += [(arquivo, de, ate, w, np.log(p / (1 - p + 1e-6) + 1e-6) + BONUS_DO_MOTOR) for arquivo, de, ate, w, p in c["corrigido"]]
    return sorted(saida, key=lambda r: (r[0], r[1]))


def tabela(c, lista):
    """Por item dito: (é cadastrada, nota da certa, maior nota de uma errada). E as notas dos disparos nas frases."""
    itens = []
    for w, de, n in c["caso"]["itens"]:
        aqui = [r for r in lista if r[0].endswith("montada.wav") and r[1] < de + n and r[2] > de]
        nota = lambda certa: max((r[4] for r in aqui if (c["caso"]["palavras"][r[3] - 1] == w) == certa), default=-1e9)
        itens.append((w in c["caso"]["palavras"], nota(True), nota(False)))
    frases = [r[4] for r in lista if not r[0].endswith("montada.wav")
              and not any(d[0] == c["caso"]["palavras"][r[3] - 1] and min(r[2], d[2]) > max(r[1], d[1]) for d in c["caso"]["frases"][r[0]])]
    return np.array(itens, float), np.array(frases)


def medir(t, frases, horas, limite):
    dentro, fora = t[t[:, 0] == 1], t[t[:, 0] == 0]
    return {"certas": np.mean(dentro[:, 1] >= limite), "trocadas": np.mean(dentro[:, 2] >= limite), "enganos": np.mean(fora[:, 2] >= limite),
            "por hora": np.sum(frases >= limite) / horas if horas else float("nan")}


def limite_para(t, engano):
    fora = np.sort(t[t[:, 0] == 0][:, 2])[::-1]
    return np.nextafter(fora[int(engano * len(fora))], np.inf)


def segunda_chance(casos, f, limite, quase):
    """A pessoa diz a palavra e, se nada acontece, diz de novo. Junta de duas em duas as vezes
    em que ela disse a mesma coisa; as frases contam dois quase seguidos em até 4 s."""
    n = collections.Counter()
    for c in casos:
        lista, vezes = f(c), collections.defaultdict(list)
        for w, de, quadros in c["caso"]["itens"]:
            aqui = [r for r in lista if r[0].endswith("montada.wav") and r[1] < de + quadros and r[2] > de]
            vezes[w].append(max(aqui, key=lambda r: r[4], default=(0, 0, 0, 0, -1e9))[3:5])
        for w, notas in vezes.items():
            for (p1, n1), (p2, n2) in zip(notas[::2], notas[1::2]):
                tipo = "certas" if w in c["caso"]["palavras"] else "outras"
                bate = lambda p: p > 0 and (tipo == "outras" or c["caso"]["palavras"][p - 1] == w)
                primeira, segunda = n1 >= limite and bate(p1), n2 >= limite and bate(p2)
                n[tipo] += 1
                n[tipo, "em uma"] += primeira
                n[tipo, "em duas, sem a regra"] += primeira or segunda
                n[tipo, "em duas, com a regra"] += primeira or segunda or (p1 == p2 and min(n1, n2) >= quase and bate(p1))
        for a, b in zip(lista, lista[1:]):
            if a[0] == b[0] and not a[0].endswith("montada.wav") and a[3] == b[3] and b[1] - a[2] <= 400 and quase <= min(a[4], b[4]) and max(a[4], b[4]) < limite:
                n["frases"] += 1
    for tipo in ("certas", "outras"):
        print(f"    {tipo}, {n[tipo]} pares: " + ", ".join(f"{k} {n[tipo, k] / max(n[tipo], 1):.1%}" for k in ("em uma", "em duas, sem a regra", "em duas, com a regra")))
    print(f"    disparos a mais nas frases: {n['frases']}")


def mostrar(nome, m):
    print(f"  {nome:28} certas {m['certas']:.1%}  trocadas {m['trocadas']:.1%}  outras aceitas {m['enganos']:.1%}  por hora de frases {m['por hora']:.1f}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("casos", nargs="+")
    p.add_argument("--guardar")
    p.add_argument("--usar")
    a = p.parse_args()
    grupos = collections.defaultdict(list)
    for pasta in a.casos:
        c = ler_caso(pasta)
        grupos[c["pasta"].parent.name].append(c)
    todos = [c for g in grupos.values() for c in g]

    def juntar(casos, f):
        r = [tabela(c, f(c)) for c in casos]
        return np.vstack([x[0] for x in r]), np.concatenate([x[1] for x in r])

    if a.usar:
        pronto = Juiz.abrir(a.usar)
        juizes = {"protótipo": lambda c: respostas(c, pronto)}
    else:
        pessoas, juizes = sorted({c["pessoa"] for c in todos}), {}
        for nome, campos in GRUPOS.items():
            por_pessoa = {q: Juiz(campos).treinar([c for c in todos if c["pessoa"] != q]) for q in pessoas}
            juizes[nome] = (lambda d: lambda c: respostas(c, d[c["pessoa"]]))(por_pessoa)
    for g, casos in sorted(grupos.items()):
        horas = sum(c["horas"] for c in casos)
        t, f = juntar(casos, lambda c: c["motor"])
        print(f"{g}: {len({c['pessoa'] for c in casos})} pessoas, {int(t[:, 0].sum())} repetições, {int((1 - t[:, 0]).sum())} outras palavras, {horas:.1f} h de frases")
        for nome in ("motor", "corrigido"):
            t, f = juntar(casos, lambda c: c[nome])
            for corte in (0.5, 0.1):
                mostrar(f"{'hoje' if nome == 'motor' else 'silêncio corrigido'}, certeza {corte:.0%}", medir(t, f, horas, corte))
        for nome, responder in juizes.items():
            t, f = juntar(casos, responder)
            if a.usar:
                for corte, limite in pronto.limites.items():
                    if corte != "quase":
                        mostrar(f"{nome}, limite {corte}", medir(t, f, horas, limite))
                segunda_chance(casos, responder, pronto.limites["1.0%"], pronto.limites["quase"])
                for pessoa in sorted({c["pessoa"] for c in casos}):
                    dela = [c for c in casos if c["pessoa"] == pessoa]
                    antes, agora = juntar(dela, lambda c: c["motor"])[0], juntar(dela, responder)[0]
                    print(f"    {pessoa}: {medir(antes, np.array([]), 0, 0.5)['certas']:.0%} para {medir(agora, np.array([]), 0, pronto.limites['1.0%'])['certas']:.0%} de {int(agora[:, 0].sum())}")
            else:
                for e in LIMITES_DE_ENGANO:
                    mostrar(f"{nome}, {e:.1%} de engano", medir(t, f, horas, limite_para(t, e)))
        if not a.usar:
            segunda_chance(casos, responder, limite_para(t, 0.01), limite_para(t, QUASE))
    if a.guardar:  # os limites vêm de pessoas que o juiz de cada volta não ouviu
        t, _ = juntar(todos, juizes["+ motor"])
        limites = {f"{e:.1%}": float(limite_para(t, e)) for e in LIMITES_DE_ENGANO} | {"quase": float(limite_para(t, QUASE))}
        Juiz(GRUPOS["+ motor"]).treinar(todos).guardar(a.guardar, limites)


if __name__ == "__main__":
    main()
