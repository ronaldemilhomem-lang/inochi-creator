#!/usr/bin/env python3
"""G06 (rascunho): sincronização labial — visemas editáveis e métodos testados em PT-BR.

A P16 já mediu os métodos com fala sintética em PT-BR (docs/evidencias/etapas/P16-tempo.md):
- energia/formantes + fechamento bilabial (`tools/p16_bilabial.py`): atraso 0 ms, 84/84
  bilabiais, pausas 10/10, ~25 ms por frase — **padrão**, serve ao vivo;
- Rhubarb 1.14 fonético: adiantado ~30 ms, 46% das bilabiais, 3/10 pausas, ~650 ms por frase —
  **alternativa** para áudio gravado, com compensação de +30 ms;
- a meta de 80% com três avaliadores e vozes reais (AN07) continua no protocolo do Codex.

O que este rascunho acrescenta (AN07: "visemas editáveis; sem prometer reconhecimento
perfeito"):

- `Trilha` de visemas (as formas A–H e X do Rhubarb) em tiques da P07, contínua de 0 ao fim.
  `importar` aceita a saída do Rhubarb e do piloto e **valida** (a P16 viu o Rhubarb devolver JSON
  quebrado no Windows): buraco, sobreposição, forma desconhecida ou número estranho são recusados
  com o motivo.
- Edição, cada uma uma ação desfazível (histórico com limite de memória, como a G02): trocar
  forma, mover fronteira, dividir, apagar (junta com a vizinha), deslocar a trilha inteira e
  "fechar aqui" (põe um A de 50 ms, o conserto mais comum da P16).
- `para_parametros`: visema → `boca.abrir` e `boca.forma` (ids da G04) por quadro, com
  coarticulação (transição de até 40 ms) e uma regra dura: **um fechamento (A) de 20 ms ou mais
  sempre aparece fechado em pelo menos um quadro**, em qualquer FPS (senão o p some a 24 FPS).
- `para_curvas`: as mesmas trilhas como chaves lineares da G03, iguais aos valores por quadro.
- `forma_em(tique)`: busca binária para tocar pela posição do relógio mestre da G05.

Uso: python tools/g06_visemas.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import bisect
from fractions import Fraction
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import g01_linha_tempo as g1  # noqa: E402
import g02_chaves as g2  # noqa: E402
import g03_curvas as g3  # noqa: E402

LACUNAS = ROOT / "docs/g06/lacunas.json"
TQ_S = g1.TIQUES
# forma: (boca.abrir 0..1, boca.forma -1 arredondada .. +1 esticada). Abertura igual à da P16.
VISEMAS = {
    "A": (0.0, 0.0),    # m b p: lábios fechados
    "B": (0.2, 0.5),    # k s t: dentes quase juntos
    "C": (0.7, 0.4),    # é, e
    "D": (1.0, 0.2),    # á
    "E": (0.7, -0.5),   # ó
    "F": (0.5, -1.0),   # u, w
    "G": (0.2, 0.2),    # f v
    "H": (0.5, 0.3),    # l
    "X": (0.0, 0.0),    # repouso
}
TRANSICAO = TQ_S * 40 // 1000
FECHAMENTO_MIN = TQ_S * 20 // 1000
DUR_MIN = TQ_S * 10 // 1000  # um passo do piloto
METODOS = {
    "energia_bilabial": {"padrao": True, "ao_vivo": True, "compensacao_ms": 0,
                         "p16": {"atraso_ms": 0, "bilabiais": "84/84", "pausas": "10/10", "custo_ms": 25}},
    "rhubarb_fonetico": {"padrao": False, "ao_vivo": False, "compensacao_ms": 30,
                         "p16": {"atraso_ms": -30, "bilabiais": "42/84", "pausas": "3/10", "custo_ms": 650}},
}


class Trilha:
    def __init__(self, segs: list[tuple[int, int, str]], metodo: str = "manual"):
        self.segs = segs
        self.metodo = metodo
        self.historico = g2.Historico()
        erro = self.problema()
        if erro:
            raise g2.Recusado(erro)

    @property
    def duracao(self) -> int:
        return self.segs[-1][1] if self.segs else 0

    def problema(self) -> str | None:
        if not self.segs:
            return "trilha vazia"
        if self.segs[0][0] != 0:
            return "a trilha tem de começar em 0"
        for k, (a, b, f) in enumerate(self.segs):
            if f not in VISEMAS:
                return f"forma desconhecida: {f!r}"
            if b - a < 1:
                return f"trecho {k} sem duração"
            if k and self.segs[k - 1][1] != a:
                return f"buraco ou sobreposição antes do trecho {k}"
        return None

    def _juntar(self, segs):
        out = []
        for a, b, f in segs:
            if out and out[-1][2] == f:
                out[-1] = (out[-1][0], b, f)
            else:
                out.append((a, b, f))
        return out

    def _acao(self, nome, novos):
        novos = self._juntar(novos)
        velho = self.segs
        t = Trilha.__new__(Trilha)
        t.segs = novos
        erro = t.problema()
        if erro:
            raise g2.Recusado(erro)
        if novos == velho:
            return
        self.segs = novos
        h = self.historico  # mesmo histórico da G02: limite de memória, a ação nova sempre fica
        h.feitas.append({"nome": nome, "segs": (velho, novos), "bytes": g2.BYTES_CHAVE * (len(velho) + len(novos))})
        h.desfeitas.clear()
        while len(h.feitas) > 1 and h.bytes() > h.limite:
            h.feitas.pop(0)

    def desfazer(self) -> bool:
        a = self.historico.desfazer()
        if a:
            self.segs = a["segs"][0]
        return bool(a)

    def refazer(self) -> bool:
        a = self.historico.refazer()
        if a:
            self.segs = a["segs"][1]
        return bool(a)

    def indice(self, t: int) -> int:
        k = bisect.bisect_right([a for a, _, _ in self.segs], t) - 1
        return max(0, min(k, len(self.segs) - 1))

    def forma_em(self, t: int) -> str:
        if t >= self.duracao:
            return "X"
        return self.segs[self.indice(t)][2]

    # ------------------------------------------------------------ edição

    def trocar(self, k: int, forma: str):
        if forma not in VISEMAS:
            raise g2.Recusado(f"forma desconhecida: {forma!r}")
        s = list(self.segs)
        a, b, _ = s[k]
        s[k] = (a, b, forma)
        self._acao("trocar visema", s)

    def mover_fronteira(self, k: int, t: int):
        """Fronteira entre os trechos k-1 e k vai para t; nenhum dos dois fica menor que 10 ms."""
        if not 0 < k < len(self.segs):
            raise g2.Recusado("fronteira inexistente")
        s = list(self.segs)
        a0, _, f0 = s[k - 1]
        _, b1, f1 = s[k]
        if not a0 + DUR_MIN <= t <= b1 - DUR_MIN:
            raise g2.Recusado("o trecho vizinho ficaria menor que 10 ms")
        s[k - 1], s[k] = (a0, t, f0), (t, b1, f1)
        self._acao("mover fronteira", s)

    def dividir(self, t: int, forma: str | None = None):
        k = self.indice(t)
        a, b, f = self.segs[k]
        if not a + DUR_MIN <= t <= b - DUR_MIN:
            raise g2.Recusado("dividir deixaria um trecho menor que 10 ms")
        s = list(self.segs)
        s[k:k + 1] = [(a, t, f), (t, b, forma or f)]
        self._acao("dividir visema", s)

    def apagar(self, k: int):
        """O trecho some e o anterior (ou o seguinte, se for o primeiro) ocupa o lugar."""
        if len(self.segs) == 1:
            raise g2.Recusado("a trilha precisa de pelo menos um trecho")
        s = list(self.segs)
        a, b, _ = s.pop(k)
        if k > 0:
            p = s[k - 1]
            s[k - 1] = (p[0], b, p[2])
        else:
            p = s[0]
            s[0] = (0, p[1], p[2])
        self._acao("apagar visema", s)

    def deslocar(self, delta: int):
        """A trilha inteira anda `delta` tiques (positivo = boca depois do som); o começo e o fim
        ficam em repouso (X) e a duração não muda."""
        dur = self.duracao
        s = []
        for a, b, f in self.segs:
            a2, b2 = min(max(a + delta, 0), dur), min(max(b + delta, 0), dur)
            if b2 > a2:
                s.append((a2, b2, f))
        if s and s[0][0] > 0:
            s.insert(0, (0, s[0][0], "X"))
        if s and s[-1][1] < dur:
            s.append((s[-1][1], dur, "X"))
        self._acao("deslocar trilha", s)

    def fechar_aqui(self, t: int, dur: int = TQ_S * 50 // 1000):
        """Põe um A centrado em t (o conserto de bilabial que faltou)."""
        a, b = max(0, t - dur // 2), min(self.duracao, t + dur // 2)
        s = []
        for x, y, f in self.segs:
            if y <= a or x >= b:
                s.append((x, y, f))
                continue
            if x < a:
                s.append((x, a, f))
            if y > b:
                s.append((b, y, f))
        s.append((a, b, "A"))
        s.sort()
        # tira restos menores que 10 ms deixados pelo corte
        limpo = []
        for x, y, f in s:
            if y - x < DUR_MIN and f != "A" and limpo:
                limpo[-1] = (limpo[-1][0], y, limpo[-1][2])
            else:
                limpo.append((x, y, f))
        self._acao("fechar boca", limpo)


# ---------------------------------------------------------------- entrada

def importar(doc: dict | str, metodo: str | None = None) -> Trilha:
    """Saída do Rhubarb (`mouthCues`) ou do piloto da P16, em segundos. Aplica a compensação do
    método (Rhubarb +30 ms, P16)."""
    if isinstance(doc, str):
        try:
            doc = json.loads(doc)
        except json.JSONDecodeError as e:
            raise g2.Recusado(f"saída do lipsync não é JSON válido ({e.msg}); rode de novo") from e
    cues = doc.get("mouthCues") if isinstance(doc, dict) else None
    if not isinstance(cues, list) or not cues:
        raise g2.Recusado("sem mouthCues")
    segs = []
    for c in cues:
        try:
            a, b, f = float(c["start"]), float(c["end"]), str(c["value"])
        except (KeyError, TypeError, ValueError) as e:
            raise g2.Recusado(f"trecho malformado: {c}") from e
        if not (math.isfinite(a) and math.isfinite(b)):
            raise g2.Recusado(f"tempo não é número: {c}")
        segs.append((round(a * TQ_S), round(b * TQ_S), f))
    t = Trilha(segs, metodo or doc.get("method", "importado"))
    comp = METODOS.get(t.metodo, {}).get("compensacao_ms", 0)
    if comp:
        t.deslocar(TQ_S * comp // 1000)
        t.historico = g2.Historico()  # a compensação faz parte da importação, não é edição
    return t


# ---------------------------------------------------------------- saída para parâmetros

def valor_em(tr: Trilha, t: int) -> tuple[float, float]:
    """(abrir, forma) com coarticulação: perto de uma fronteira, mistura linear com o vizinho
    numa janela de até 40 ms, nunca mais que metade de cada trecho."""
    k = tr.indice(t)
    a, b, f = tr.segs[k] if t < tr.duracao else (tr.duracao, tr.duracao + 1, "X")
    v = VISEMAS[f]
    for viz, borda in ((k - 1, a), (k + 1, b)):
        if not 0 <= viz < len(tr.segs) or t >= tr.duracao:
            continue
        va, vb, vf = tr.segs[viz]
        janela = min(TRANSICAO, (b - a) // 2, (vb - va) // 2)
        if janela <= 0 or abs(t - borda) >= janela:
            continue
        w = 0.5 * (1 - abs(t - borda) / janela)  # 0,5 na fronteira, 0 na ponta da janela
        o = VISEMAS[vf]
        v = (v[0] + (o[0] - v[0]) * w, v[1] + (o[1] - v[1]) * w)
    return v


def para_parametros(tr: Trilha, fps: Fraction) -> list[tuple[float, float]]:
    """Um (abrir, forma) por quadro. Fechamento de ≥ 20 ms que cruza um quadro é forçado fechado
    no quadro mais perto do meio dele."""
    tq = g1.tiques_por_quadro(fps)
    n = -(-tr.duracao // tq) + 1
    out = [valor_em(tr, q * tq) for q in range(n)]
    for a, b, f in tr.segs:
        if f != "A" or b - a < FECHAMENTO_MIN:
            continue
        qs = range(-(-a // tq), (b - 1) // tq + 1)
        if any(out[q][0] == 0.0 for q in qs if q < n):
            continue
        q = min(max(round((a + b) / 2 / tq), 0), n - 1)
        out[q] = (0.0, out[q][1])
    return out


def para_curvas(tr: Trilha, fps: Fraction) -> dict[str, g3.Curva]:
    """Chaves lineares da G03 nos quadros onde o valor muda de inclinação (iguais aos quadros)."""
    tq = g1.tiques_por_quadro(fps)
    vals = para_parametros(tr, fps)
    out = {}
    for j, nome in enumerate(("boca.abrir", "boca.forma")):
        ys = [v[j] for v in vals]
        ks = []
        for q, y in enumerate(ys):
            if 0 < q < len(ys) - 1 and abs((y - ys[q - 1]) - (ys[q + 1] - y)) < 1e-12:
                continue
            ks.append(g3.Chave(q * tq, y, "linear"))
        out[nome] = g3.Curva(ks)
    return out


# ---------------------------------------------------------------- conferência

def _sorteada(r: random.Random, segundos: float = 6.0) -> Trilha:
    t, segs = 0, []
    fim = int(segundos * TQ_S)
    while t < fim:
        d = TQ_S * r.choice([10, 20, 30, 40, 60, 80, 120, 200]) // 1000
        segs.append((t, min(fim, t + d), r.choice("ABCDEFGHX")))
        t += d
    tr = Trilha.__new__(Trilha)
    tr.segs = Trilha._juntar(tr, segs)
    tr.metodo = "sorteio"
    tr.historico = g2.Historico()
    return tr


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    rh = {"method": "rhubarb_fonetico", "mouthCues": [
        {"start": 0.0, "end": 0.15, "value": "X"}, {"start": 0.15, "end": 0.27, "value": "B"},
        {"start": 0.27, "end": 0.32, "value": "A"}, {"start": 0.32, "end": 0.6, "value": "D"},
        {"start": 0.6, "end": 0.8, "value": "X"}]}
    tr = importar(rh)
    if tr.segs[0][1] != round(0.18 * TQ_S) or tr.duracao != round(0.8 * TQ_S):
        erros.append(f"Rhubarb deveria vir compensado +30 ms e com a mesma duração: {tr.segs[:2]}")
    for ruim in ('{"mouthCues": [{"start": 0, "end": 0.1, "value": "A"},', json.dumps({"mouthCues": []}),
                 json.dumps({"mouthCues": [{"start": 0, "end": 0.1, "value": "Z"}]}),
                 json.dumps({"mouthCues": [{"start": 0, "end": 0.1, "value": "A"}, {"start": 0.12, "end": 0.2, "value": "B"}]}),
                 json.dumps({"mouthCues": [{"start": 0, "end": "x", "value": "A"}]})):
        try:
            importar(ruim)
            erros.append(f"deveria recusar: {ruim[:60]}")
        except g2.Recusado:
            pass

    # edição: 300 operações sorteadas, recusa sem rastro, desfazer tudo volta, refazer chega
    for sem in (1, 2):
        r = random.Random(sem)
        tr = _sorteada(r)
        inicio, estados = list(tr.segs), [list(tr.segs)]
        for _ in range(300):
            antes, n0 = list(tr.segs), len(tr.historico.feitas)
            op = r.choice(["trocar", "fronteira", "dividir", "apagar", "deslocar", "fechar"])
            try:
                k = r.randrange(len(tr.segs))
                t = r.randrange(tr.duracao)
                if op == "trocar":
                    tr.trocar(k, r.choice("ABCDEFGHX"))
                elif op == "fronteira":
                    tr.mover_fronteira(k, t)
                elif op == "dividir":
                    tr.dividir(t, r.choice("ABCDEFGHX"))
                elif op == "apagar":
                    tr.apagar(k)
                elif op == "deslocar":
                    tr.deslocar(r.randint(-60, 60) * TQ_S // 1000)
                else:
                    tr.fechar_aqui(t)
            except g2.Recusado:
                if tr.segs != antes or len(tr.historico.feitas) != n0:
                    erros.append(f"{op} recusado deixou rastro")
                    break
                continue
            if tr.problema():
                erros.append(f"{op} deixou a trilha inválida: {tr.problema()}")
                break
            if len(tr.historico.feitas) - n0 not in (0, 1):
                erros.append(f"{op} virou mais de uma ação")
                break
            if len(tr.historico.feitas) > n0:
                estados.append(list(tr.segs))
            if tr.duracao != inicio[-1][1]:
                erros.append(f"{op} mudou a duração")
                break
        fim = list(tr.segs)
        for k in range(len(estados) - 1, 0, -1):
            tr.desfazer()
            if tr.segs != estados[k - 1]:
                erros.append("desfazer não voltou ao estado anterior")
                break
        if tr.segs != inicio:
            erros.append("desfazer tudo não voltou ao início")
        while tr.refazer():
            pass
        if tr.segs != fim:
            erros.append("refazer tudo não chegou ao fim")

    # fechar aqui põe A; trilha continua válida
    tr = importar(rh, metodo="energia_bilabial")
    tr.fechar_aqui(round(0.45 * TQ_S))
    if tr.forma_em(round(0.45 * TQ_S)) != "A":
        erros.append("fechar aqui não fechou")

    # fechamentos aparecem em todo FPS; valores no catálogo; curvas = quadros
    r = random.Random(5)
    for _ in range(40):
        tr = _sorteada(r)
        for fps in (Fraction(24), Fraction(30000, 1001), Fraction(60)):
            vals = para_parametros(tr, fps)
            tq = g1.tiques_por_quadro(fps)
            for a, b, f in tr.segs:
                if f == "A" and b - a >= FECHAMENTO_MIN:
                    perto = range(max(0, a // tq - 1), min(len(vals), b // tq + 2))
                    if not any(vals[q][0] == 0.0 for q in perto):
                        erros.append(f"fechamento de {(b - a) * 1000 // TQ_S} ms sumiu a {fps} FPS")
                        break
            if any(not (0 <= v[0] <= 1 and -1 <= v[1] <= 1) for v in vals):
                erros.append("valor fora da faixa do catálogo")
            cs = para_curvas(tr, fps)
            pior = max(abs(g3.avaliar(cs["boca.abrir"], q * tq) - v[0]) for q, v in enumerate(vals))
            if pior > 1e-9:
                erros.append(f"curvas diferentes dos quadros ({pior:.3g})")
                break
    # coarticulação contínua: fora das trocas não há salto maior que um degrau inteiro
    tr = Trilha([(0, TQ_S // 5, "X"), (TQ_S // 5, TQ_S * 2 // 5, "D"), (TQ_S * 2 // 5, TQ_S * 3 // 5, "X")])
    vals = para_parametros(tr, Fraction(240))
    if max(abs(b[0] - a[0]) for a, b in zip(vals, vals[1:])) > 0.2:
        erros.append("transição de X para D sem coarticulação")
    # metodos: o padrão é o que serve ao vivo
    if [m for m, d in METODOS.items() if d["padrao"]] != ["energia_bilabial"] or not METODOS["energia_bilabial"]["ao_vivo"]:
        erros.append("método padrão deveria ser energia + bilabial (P16)")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"g06": "ok" if not erros else "falhou", "metodos": METODOS, "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
