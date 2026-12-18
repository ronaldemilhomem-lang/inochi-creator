#!/usr/bin/env python3
"""G02 (rascunho): quadros-chave — edição múltipla, copiar, colar e desfazer.

Hoje o editor põe ou tira **uma** chave no quadro atual (duplo clique, ou N/Insert e R/Delete em
**todas** as trilhas de uma vez), sem seleção e sem desfazer. Este rascunho define o modelo de
edição de chaves que a G02 liga no painel da G01 (tempo em tiques da P07):

- `Animacao`/`Trilha`/`Chave`: chave = (tique, valor, tensão); trilha = parâmetro + eixo, com a
  faixa do parâmetro, a interpolação e a trava da G01.
- **Edição múltipla** sobre uma seleção de várias trilhas: mover no tempo, escalar no tempo em
  volta de um pivô, mudar valor (somar ou definir), tensão e interpolação, apagar e duplicar. Uma
  operação é tudo ou nada: se uma chave colidir com outra que fica, sair da animação, ou cair numa
  trilha travada, nada muda e o erro diz qual.
- **Copiar e colar** por texto (`inochivtuber.chaves` v1), entre animações e projetos: tempo
  relativo à primeira chave, trilhas pelo nome do parâmetro e eixo; uma trilha copiada colada numa
  trilha selecionada vai para ela mesmo com outro nome; taxa diferente prende ao quadro e lista o
  que andou ou se fundiu; valor fora da faixa do destino é preso, com aviso; chave que já existe
  no mesmo tique é substituída e listada.
- **Desfazer**: cada operação é **uma** ação no histórico, que guarda só as trilhas que mudaram.
  O histórico tem limite de memória (a proposta da B05), não de número de ações.
- `plano_original`: o que vai para a `Animation` do Inochi2D (quadros inteiros, sem trilha
  vazia — uma trilha vazia faz o player empurrar 0 para o parâmetro).

Uso: python tools/g02_chaves.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from fractions import Fraction
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import g01_linha_tempo as g1  # noqa: E402

LACUNAS = ROOT / "docs/g02/lacunas.json"
FORMATO = "inochivtuber.chaves"
INTERP = ("nearest", "stepped", "linear", "cubic", "bezier")
BYTES_CHAVE = 24
LIMITE_BYTES = 64 * 1024 * 1024


class Recusado(ValueError):
    """Operação recusada: nada mudou."""


@dataclass
class Chave:
    tique: int
    valor: float
    tensao: float = 0.5


@dataclass
class Trilha:
    parametro: str
    eixo: int = 0
    faixa: tuple = (-1.0, 1.0)
    interp: str = "linear"
    travada: bool = False
    chaves: list = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.parametro}.{'XY'[self.eixo]}"

    def em(self, t: int) -> Chave | None:
        return next((c for c in self.chaves if c.tique == t), None)

    def ordenar(self):
        self.chaves.sort(key=lambda c: c.tique)


class Animacao:
    def __init__(self, fps: Fraction, quadros: int, trilhas: list[Trilha]):
        self.fps = fps
        self.duracao = g1.quadro_para_tique(quadros, fps)
        self.trilhas = {t.id: t for t in trilhas}
        self.historico = Historico()

    # ------------------------------------------------------------ estado e ações

    def estado(self) -> dict:
        return {i: [(c.tique, c.valor, c.tensao) for c in t.chaves] + [t.interp] for i, t in self.trilhas.items()}

    def _acao(self, nome: str, ids: set[str], fazer):
        """Roda `fazer` numa cópia das trilhas tocadas; se recusar, nada muda. Se mudar algo,
        vira uma ação do histórico."""
        for i in ids:
            if i not in self.trilhas:
                raise Recusado(f"trilha {i} não existe")
            if self.trilhas[i].travada:
                raise Recusado(f"trilha {i} está travada")
        antes = {i: copy.deepcopy(self.trilhas[i]) for i in ids}
        novas = copy.deepcopy(antes)
        resultado = fazer(novas)
        for t in novas.values():
            t.ordenar()
        depois = {i: t for i, t in novas.items() if self._chave_estado(t) != self._chave_estado(antes[i])}
        if not depois:
            return resultado
        for i, t in depois.items():
            self.trilhas[i] = copy.deepcopy(t)
        self.historico.empurrar(nome, {i: antes[i] for i in depois}, depois)
        return resultado

    @staticmethod
    def _chave_estado(t: Trilha):
        return ([(c.tique, c.valor, c.tensao) for c in t.chaves], t.interp)

    def desfazer(self) -> bool:
        a = self.historico.desfazer()
        if a:
            for i, t in a["antes"].items():
                self.trilhas[i] = copy.deepcopy(t)
        return bool(a)

    def refazer(self) -> bool:
        a = self.historico.refazer()
        if a:
            for i, t in a["depois"].items():
                self.trilhas[i] = copy.deepcopy(t)
        return bool(a)

    # ------------------------------------------------------------ edição

    def inserir(self, tique: int, valores: dict[str, float]) -> None:
        """Uma chave em cada trilha dada, no tique (preso ao quadro). Se já há chave ali, troca o
        valor (como o editor faz hoje)."""
        t = g1.prender(tique, self.fps)
        if not 0 <= t <= self.duracao:
            raise Recusado("fora da animação")

        def f(tr):
            for i, v in valores.items():
                lo, hi = tr[i].faixa
                v = min(hi, max(lo, v))
                c = tr[i].em(t)
                if c:
                    c.valor = v
                else:
                    tr[i].chaves.append(Chave(t, v))
        self._acao("inserir chave", set(valores), f)

    def apagar(self, selecao: set) -> None:
        def f(tr):
            for i, t in selecao:
                tr[i].chaves = [c for c in tr[i].chaves if c.tique != t]
        self._acao("apagar chaves", {i for i, _ in selecao}, f)

    def _remapear(self, selecao: set, novo_tique, nome: str, duplicar: bool = False):
        selecao = set(selecao)
        for i, t in selecao:
            if i not in self.trilhas or not self.trilhas[i].em(t):
                raise Recusado(f"{i}: não há chave no tique {t}")

        def f(tr):
            for i in {i for i, _ in selecao}:
                sel = sorted(t for j, t in selecao if j == i)
                movidas = {t: novo_tique(t) for t in sel}
                for t, n in movidas.items():
                    if not 0 <= n <= self.duracao:
                        raise Recusado(f"{i}: a chave do quadro {t // g1.tiques_por_quadro(self.fps)} sairia da animação")
                if len(set(movidas.values())) < len(movidas):
                    raise Recusado(f"{i}: duas chaves cairiam no mesmo quadro")
                ficam = {c.tique for c in tr[i].chaves} if duplicar else {c.tique for c in tr[i].chaves} - set(sel)
                bate = ficam & set(movidas.values())
                if bate:
                    raise Recusado(f"{i}: colidiria com a chave do quadro {min(bate) // g1.tiques_por_quadro(self.fps)}")
                velhas = {c.tique: c for c in tr[i].chaves}
                novas = [Chave(movidas[t], velhas[t].valor, velhas[t].tensao) for t in sel]
                if duplicar:
                    tr[i].chaves += novas
                else:
                    tr[i].chaves = [c for c in tr[i].chaves if c.tique not in movidas] + novas
            return {(i, novo_tique(t)) for i, t in selecao}
        return self._acao(nome, {i for i, _ in selecao}, f)

    def mover(self, selecao: set, delta: int) -> set:
        """Move tudo junto por `delta` tiques (preso ao quadro). Devolve a seleção nova."""
        d = g1.prender(delta, self.fps)
        return self._remapear(selecao, lambda t: t + d, "mover chaves")

    def duplicar(self, selecao: set, delta: int) -> set:
        d = g1.prender(delta, self.fps)
        if d == 0:
            raise Recusado("duplicar no mesmo lugar")
        return self._remapear(selecao, lambda t: t + d, "duplicar chaves", duplicar=True)

    def escalar(self, selecao: set, fator: Fraction, pivo: int) -> set:
        if fator <= 0:
            raise Recusado("fator de escala precisa ser positivo")
        return self._remapear(selecao, lambda t: g1.prender(pivo + (t - pivo) * fator, self.fps), "escalar no tempo")

    def valor(self, selecao: set, somar: float | None = None, definir: float | None = None) -> int:
        """Soma ou define o valor. Devolve quantas chaves foram presas na faixa."""
        def f(tr):
            presas = 0
            for i, t in selecao:
                c = tr[i].em(t)
                if not c:
                    raise Recusado(f"{i}: não há chave no tique {t}")
                v = definir if definir is not None else c.valor + (somar or 0.0)
                lo, hi = tr[i].faixa
                if not lo <= v <= hi:
                    presas += 1
                c.valor = min(hi, max(lo, v))
            return presas
        return self._acao("mudar valor", {i for i, _ in selecao}, f) or 0

    def tensao(self, selecao: set, tensao: float) -> None:
        if not 0 <= tensao <= 1:
            raise Recusado("tensão vai de 0 a 1")

        def f(tr):
            for i, t in selecao:
                tr[i].em(t).tensao = tensao
        self._acao("mudar tensão", {i for i, _ in selecao}, f)

    def interpolacao(self, ids: set, modo: str) -> None:
        if modo not in INTERP:
            raise Recusado(f"interpolação {modo} não existe")

        def f(tr):
            for i in ids:
                tr[i].interp = modo
        self._acao("mudar interpolação", set(ids), f)

    # ------------------------------------------------------------ copiar e colar

    def copiar(self, selecao: set) -> str:
        if not selecao:
            raise Recusado("nada selecionado")
        t0 = min(t for _, t in selecao)
        chaves = []
        for i, t in sorted(selecao):
            tr, c = self.trilhas[i], self.trilhas[i].em(t)
            chaves.append({"parametro": tr.parametro, "eixo": tr.eixo, "dt": t - t0, "valor": c.valor, "tensao": c.tensao})
        return json.dumps({"formato": FORMATO, "versao": 1, "fps": str(self.fps), "tiques_por_s": g1.TIQUES,
                           "chaves": chaves}, ensure_ascii=False)

    def colar(self, texto: str, cursor: int, destino: str | None = None) -> dict:
        """Cola no cursor. `destino`: a trilha selecionada, usada quando o recorte tem uma trilha só.
        Devolve o relatório (coladas, substituídas, presas na faixa, andaram/fundiram no quadro,
        sem destino)."""
        try:
            d = json.loads(texto)
        except json.JSONDecodeError as e:
            raise Recusado(f"a área de transferência não tem chaves ({e.msg})") from e
        if d.get("formato") != FORMATO or d.get("versao") != 1:
            raise Recusado("a área de transferência não tem chaves desta versão")
        if d.get("tiques_por_s") != g1.TIQUES:
            raise Recusado("tique diferente: recorte de outra versão")
        origens = sorted({(c["parametro"], c["eixo"]) for c in d["chaves"]})
        rel = {"coladas": 0, "substituidas": [], "presas": 0, "andaram": 0, "fundidas": 0, "sem_destino": []}
        mapa = {}
        for p, e in origens:
            i = f"{p}.{'XY'[e]}"
            if len(origens) == 1 and destino:
                mapa[(p, e)] = destino
            elif i in self.trilhas:
                mapa[(p, e)] = i
            else:
                rel["sem_destino"].append(i)
        base = g1.prender(cursor, self.fps)
        alvos: dict[str, dict[int, dict]] = {}
        for c in d["chaves"]:
            i = mapa.get((c["parametro"], c["eixo"]))
            if not i:
                continue
            bruto = base + c["dt"]
            t = g1.prender(bruto, self.fps)
            rel["andaram"] += t != bruto
            if t in alvos.setdefault(i, {}):
                rel["fundidas"] += 1
            alvos[i][t] = c
        for i, ks in alvos.items():
            if max(ks) > self.duracao:
                raise Recusado(f"{i}: o recorte passa do fim da animação")

        def f(tr):
            for i, ks in alvos.items():
                lo, hi = tr[i].faixa
                for t, c in ks.items():
                    v = c["valor"]
                    if not lo <= v <= hi:
                        rel["presas"] += 1
                        v = min(hi, max(lo, v))
                    velha = tr[i].em(t)
                    if velha:
                        rel["substituidas"].append((i, t))
                        tr[i].chaves.remove(velha)
                    tr[i].chaves.append(Chave(t, v, c["tensao"]))
                    rel["coladas"] += 1
        self._acao("colar chaves", set(alvos), f)
        return rel

    # ------------------------------------------------------------ formato original

    def plano_original(self) -> dict:
        tq = g1.tiques_por_quadro(self.fps)
        lanes, perdas = [], []
        for i, t in self.trilhas.items():
            if not t.chaves:
                perdas.append(f"{i}: trilha sem chaves não vai para o arquivo (o player empurraria 0)")
                continue
            frames = [{"frame": c.tique // tq, "value": c.valor, "tension": c.tensao} for c in t.chaves]
            if any(c.tique % tq for c in t.chaves):
                perdas.append(f"{i}: chave fora do quadro arredondada")
            lanes.append({"param": t.parametro, "axis": t.eixo, "interpolation": t.interp, "frames": frames})
        return {"lanes": lanes, "avisos": perdas}


class Historico:
    """Pilha de ações com limite de memória (B05): as mais velhas saem quando a soma passa do
    limite; a ação mais nova sempre fica."""

    def __init__(self, limite_bytes: int = LIMITE_BYTES):
        self.limite = limite_bytes
        self.feitas: list[dict] = []
        self.desfeitas: list[dict] = []

    @staticmethod
    def custo(a: dict) -> int:
        return BYTES_CHAVE * sum(len(t.chaves) + 1 for lado in ("antes", "depois") for t in a[lado].values())

    def empurrar(self, nome: str, antes: dict, depois: dict):
        a = {"nome": nome, "antes": copy.deepcopy(antes), "depois": copy.deepcopy(depois)}
        a["bytes"] = self.custo(a)
        self.feitas.append(a)
        self.desfeitas.clear()
        while len(self.feitas) > 1 and self.bytes() > self.limite:
            self.feitas.pop(0)

    def bytes(self) -> int:
        return sum(a["bytes"] for a in self.feitas)

    def desfazer(self):
        if not self.feitas:
            return None
        a = self.feitas.pop()
        self.desfeitas.append(a)
        return a

    def refazer(self):
        if not self.desfeitas:
            return None
        a = self.desfeitas.pop()
        self.feitas.append(a)
        return a


# ---------------------------------------------------------------- conferência

def exemplo(fps: Fraction = Fraction(60), quadros: int = 600) -> Animacao:
    tq = g1.tiques_por_quadro(fps)
    trs = [Trilha("Cabeca X", 0), Trilha("Olho", 0, (0.0, 1.0)), Trilha("Corpo", 0), Trilha("Corpo", 1),
           Trilha("Boca", 0, (0.0, 1.0), "stepped")]
    for k, t in enumerate(trs):
        lo, hi = t.faixa
        t.chaves = [Chave(q * tq, lo + (hi - lo) * ((q * 7 + k) % 10) / 10) for q in range(k, quadros, 30)]
    return Animacao(fps, quadros, trs)


def _sorteio(an: Animacao, r: random.Random):
    tq = g1.tiques_por_quadro(an.fps)
    todas = [(i, c.tique) for i, t in an.trilhas.items() for c in t.chaves]
    sel = set(r.sample(todas, min(len(todas), r.randint(1, 6)))) if todas else set()
    op = r.choice(["inserir", "apagar", "mover", "escalar", "valor", "tensao", "interp", "duplicar", "colar"])
    if op == "inserir":
        an.inserir(r.randint(0, 600) * tq, {i: r.uniform(-1.5, 1.5) for i in r.sample(sorted(an.trilhas), 2)})
    elif op == "apagar":
        an.apagar(sel)
    elif op == "mover":
        an.mover(sel, r.randint(-20, 20) * tq)
    elif op == "escalar":
        an.escalar(sel, Fraction(r.choice([1, 2, 3]), r.choice([1, 2])), r.randint(0, 600) * tq)
    elif op == "valor":
        an.valor(sel, somar=r.uniform(-0.5, 0.5))
    elif op == "tensao":
        an.tensao(sel, r.random())
    elif op == "interp":
        an.interpolacao({r.choice(sorted(an.trilhas))}, r.choice(INTERP))
    elif op == "duplicar":
        an.duplicar(sel, r.randint(1, 40) * tq)
    else:
        an.colar(an.copiar(sel), r.randint(0, 560) * tq)


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    fps = Fraction(60)
    tq = g1.tiques_por_quadro(fps)

    # 1) desfazer/refazer: 400 operações sorteadas; cada uma é 0 ou 1 ação, recusa não muda nada;
    #    desfazer tudo volta ao início e refazer tudo chega ao fim
    for semente in (1, 2, 3):
        an, r = exemplo(), random.Random(semente)
        inicio, estados = an.estado(), [an.estado()]
        recusas = 0
        for _ in range(400):
            n0, antes = len(an.historico.feitas), an.estado()
            try:
                _sorteio(an, r)
            except Recusado:
                recusas += 1
                if an.estado() != antes or len(an.historico.feitas) != n0:
                    erros.append(f"semente {semente}: operação recusada mudou algo")
                    break
                continue
            n1 = len(an.historico.feitas)
            if n1 - n0 not in (0, 1) or (n1 == n0) != (an.estado() == antes):
                erros.append(f"semente {semente}: uma operação virou {n1 - n0} ações")
                break
            if n1 > n0:
                estados.append(an.estado())
        fim = an.estado()
        for k in range(len(estados) - 1, 0, -1):
            an.desfazer()
            if an.estado() != estados[k - 1]:
                erros.append(f"semente {semente}: desfazer {len(estados) - k} não voltou ao estado anterior")
                break
        if an.estado() != inicio:
            erros.append(f"semente {semente}: desfazer tudo não voltou ao início")
        while an.refazer():
            pass
        if an.estado() != fim:
            erros.append(f"semente {semente}: refazer tudo não chegou ao fim")
        if recusas == 0 or recusas == 400:
            erros.append(f"semente {semente}: sorteio sem recusas ou só recusas ({recusas})")
        for t in an.trilhas.values():
            ts = [c.tique for c in t.chaves]
            if ts != sorted(set(ts)) or any(not t.faixa[0] <= c.valor <= t.faixa[1] for c in t.chaves):
                erros.append(f"semente {semente}: {t.id} com chave repetida, fora de ordem ou fora da faixa")

    # 2) tudo ou nada: colisão, fim da animação e trilha travada
    an = exemplo()
    e0 = an.estado()
    sel = {("Cabeca X.X", 0), ("Corpo.X", 2 * tq)}
    for f, msg in ((lambda: an.mover(sel, 30 * tq), "colidiria"), (lambda: an.mover(sel, -tq), "sairia"),
                   (lambda: an.escalar({("Cabeca X.X", 0), ("Cabeca X.X", 30 * tq)}, Fraction(1, 100), 0), "mesmo quadro")):
        try:
            f()
            erros.append(f"deveria recusar ({msg})")
        except Recusado as e:
            if msg not in str(e):
                erros.append(f"recusa com mensagem errada: {e}")
    an.trilhas["Olho.X"].travada = True
    try:
        an.apagar({("Cabeca X.X", 0), ("Olho.X", tq)})
        erros.append("trilha travada aceitou edição")
    except Recusado:
        pass
    if an.estado() != e0 or an.historico.feitas:
        erros.append("recusas deixaram rastro")

    # 3) colar: entre animações com outra taxa, trilha única em outra trilha, faixa, substituição
    a60 = exemplo()
    sel = {(i, c.tique) for i in ("Corpo.X", "Corpo.Y") for c in a60.trilhas[i].chaves[:3]}
    texto = a60.copiar(sel)
    b = exemplo(Fraction(24000, 1001), 240)
    rel = b.colar(texto, g1.quadro_para_tique(10, b.fps))
    if rel["coladas"] != 6 or rel["sem_destino"] or len(b.historico.feitas) != 1:
        erros.append(f"colar entre animações: {rel}")
    q24 = g1.tiques_por_quadro(b.fps)
    if any(c.tique % q24 for c in b.trilhas["Corpo.X"].chaves):
        erros.append("colar em 23,976 deixou chave fora do quadro")
    if rel["andaram"] == 0:
        erros.append("60 → 23,976 deveria prender chaves ao quadro e contar")
    b.desfazer()
    if b.estado() != exemplo(Fraction(24000, 1001), 240).estado():
        erros.append("desfazer o colar não voltou")
    um = a60.copiar({("Cabeca X.X", 0), ("Cabeca X.X", 30 * tq)})
    rel = a60.colar(um, 300 * tq, destino="Olho.X")
    if rel["presas"] == 0 or a60.trilhas["Olho.X"].em(300 * tq) is None:
        erros.append(f"trilha única em outra trilha com outra faixa: {rel}")
    if not rel["substituidas"] and a60.trilhas["Olho.X"].em(330 * tq) is None:
        erros.append("colar não pôs a segunda chave")
    rel = a60.colar(json.dumps({"formato": FORMATO, "versao": 1, "tiques_por_s": g1.TIQUES,
                                "chaves": [{"parametro": "Asa", "eixo": 0, "dt": 0, "valor": 0.1, "tensao": 0.5}]}), 0)
    if rel["sem_destino"] != ["Asa.X"] or rel["coladas"]:
        erros.append("parâmetro que não existe deveria ir para sem_destino")
    for ruim in ("oi", json.dumps({"formato": "outro"})):
        try:
            a60.colar(ruim, 0)
            erros.append("colar texto estranho deveria recusar")
        except Recusado:
            pass

    # 4) histórico com limite de memória: a ação grande empurra as velhas, nunca a nova
    an = exemplo()
    an.historico.limite = 3000
    for k in range(20):
        an.valor({("Cabeca X.X", 0)}, definir=k / 40)
    if an.historico.bytes() > 3000 and len(an.historico.feitas) > 1:
        erros.append("histórico passou do limite")
    todas = {(i, c.tique) for i, t in an.trilhas.items() for c in t.chaves}
    an.valor(todas, somar=0.01)
    if len(an.historico.feitas) != 1:
        erros.append("ação maior que o limite deveria ficar sozinha")

    # 5) formato original: quadros inteiros, sem trilha vazia
    an = exemplo()
    an.apagar({("Boca.X", c.tique) for c in an.trilhas["Boca.X"].chaves})
    p = an.plano_original()
    if any(l["param"] == "Boca" for l in p["lanes"]) or not any("Boca" in a for a in p["avisos"]):
        erros.append("trilha vazia não deveria ir para o arquivo")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"g02": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
