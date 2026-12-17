#!/usr/bin/env python3
"""D06 (rascunho): pesos (normalizar, pintar), skinning no runtime estendido e plano de bake sem
perda calada.

Decisões que vêm da P06 e não mudam aqui: os ossos são avaliados no runtime estendido
(`ivt.rig`, skinning exato LBS, 20 µs por peça); o bake em ligações do Inochi2D é só exportação
para o runtime padrão, com lista de perdas. Pesos: 4 influências, nada negativo, soma 1 (R08).

Este rascunho acrescenta:

- `normalizar`: uma linha de pesos qualquer vira uma linha R08 (ou erro, nunca zero calado);
- `preencher`: vértice sem influência vai para o osso mais próximo **e entra no relatório**;
- `pintar`: pincel que soma peso a um osso e tira dos outros na proporção, respeitando ossos
  travados, sempre com soma 1 e no máximo 4 influências;
- `skin`: LBS 2D sobre o `rig.ivt.json` da D04;
- `plano`: para cada peça, como ela sai no runtime padrão, com perdas explícitas. Achado novo:
  os ossos que são ancestrais de **todas** as influências da peça movem a peça inteira como
  corpo rígido; viram rotação de um nó pai, que o Inochi2D já anima, e saem **exatos**. Só o
  que sobra abaixo deles precisa de ligação de deformação (1D, grade 2D ou perda).

Uso: python tools/d06_pesos.py            (confere o exemplo e as lacunas)
     python tools/d06_pesos.py --plano    (imprime o plano do exemplo)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import d04_esqueleto as d4  # noqa: E402
import b05_desfazer as b5  # noqa: E402

PARAMETROS = ROOT / "docs/d06/parametros.json"
LACUNAS = ROOT / "docs/d06/pesos.json"
MAX_INF = d4.MAX_INFLUENCIAS
CHAVES = 17  # P06: 17 chaves por eixo
# P06 (peças reais, pior caso medido contra o skinning exato)
ERRO_1D_CUBICA_17 = 0.18
ERRO_2D_LINEAR_17 = 12.0


# ---------------------------------------------------------------- pesos

def normalizar(linha: dict[str, float]) -> tuple[dict[str, float] | None, list[str]]:
    """Tira negativos, zeros e não-finitos, fica com as 4 maiores (empate por id) e renormaliza.
    Devolve None se nada sobra: o vértice fica sem influência e isso é erro, não peso zero."""
    notas = []
    boas = {b: float(w) for b, w in linha.items() if isinstance(w, (int, float)) and math.isfinite(w) and w > 0}
    if len(boas) < len(linha):
        notas.append(f"{len(linha) - len(boas)} peso(s) negativo(s), zero(s) ou inválido(s) removido(s)")
    if len(boas) > MAX_INF:
        corte = sorted(boas.items(), key=lambda bw: (-bw[1], bw[0]))
        perdido = sum(w for _, w in corte[MAX_INF:])
        notas.append(f"{len(boas) - MAX_INF} influência(s) além de {MAX_INF} cortada(s) (peso {perdido:.3f} redistribuído)")
        boas = dict(corte[:MAX_INF])
    s = sum(boas.values())
    if s <= 0:
        return None, notas + ["sem influência"]
    return {b: w / s for b, w in boas.items()}, notas


def _dist_segmento(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def segmentos(rig: dict, desvios: dict | None = None) -> dict[str, tuple[list[float], list[float]]]:
    q = d4.fk(rig, desvios)
    comp = {o["id"]: o["comprimento"] for o in rig["ossos"]}
    return {i: (p, [p[0] + comp[i] * math.cos(a), p[1] + comp[i] * math.sin(a)]) for i, (p, a) in q.items()}


def preencher(rig: dict, linhas: list[dict | None], posicoes, ossos: list[str] | None = None):
    """Vértice sem influência fica inteiro no osso mais próximo (política da P05/P06), e o
    relatório diz quais foram. Devolve (linhas, vértices preenchidos)."""
    seg = segmentos(rig)
    cand = ossos or [i for i in seg if rig_osso(rig, i)["comprimento"] > 0]
    out, feitos = [], []
    for v, (linha, p) in enumerate(zip(linhas, posicoes)):
        if linha:
            out.append(linha)
            continue
        b = min(cand, key=lambda i: (_dist_segmento(p, *seg[i]), i))
        out.append({b: 1.0})
        feitos.append(v)
    return out, feitos


def rig_osso(rig: dict, i: str) -> dict:
    return next(o for o in rig["ossos"] if o["id"] == i)


def pesos_distancia(rig: dict, posicoes, ossos: list[str], potencia: float = 4.0):
    """Pesos simples para o exemplo (inverso da distância ao osso). Não é o método do produto:
    o produto usa BBW com 4 influências (P05/P06); aqui só serve para ter uma peça de teste."""
    seg = segmentos(rig)
    linhas = []
    for p in posicoes:
        bruto = {b: 1.0 / (1.0 + _dist_segmento(p, *seg[b])) ** potencia for b in ossos}
        linhas.append(normalizar(bruto)[0])
    return linhas


def queda(dist: float, raio: float) -> float:
    """A mesma queda linear do pincel circular do editor (circlebrush.weightAt)."""
    return min(1.0, max(1.0 - abs(dist) / raio, 0.0))


def pintar(linhas: list[dict], posicoes, centro, raio: float, osso: str, forca: float,
           travados: set[str] | frozenset = frozenset()) -> tuple[list[dict], dict]:
    """Uma pincelada. forca > 0 soma peso ao `osso`; forca < 0 tira. O que entra ou sai do osso
    pintado sai ou entra nos outros ossos não travados, na proporção. Ossos travados nunca mudam.
    Garante soma 1 e no máximo 4 influências; o relatório conta vértices bloqueados."""
    if osso in travados:
        return [dict(l) for l in linhas], {"alterados": 0, "bloqueados": 0, "recusado": f"{osso} está travado"}
    novas, alterados, bloqueados = [], 0, 0
    for original, p in zip(linhas, posicoes):
        linha = original
        a = forca * queda(math.dist(p, centro), raio)
        linha = dict(linha)
        if a == 0:
            novas.append(linha)
            continue
        preso = sum(w for b, w in linha.items() if b in travados)
        livre = 1.0 - preso
        atual = linha.get(osso, 0.0)
        outros = {b: w for b, w in linha.items() if b != osso and b not in travados}
        if a > 0:
            alvo = atual + min(a, 1.0) * (livre - atual)
        else:
            alvo = atual * (1.0 - min(-a, 1.0))
            if sum(outros.values()) <= 0:
                # não há para onde mandar o peso tirado: não muda (seria soma < 1)
                bloqueados += atual > 0
                novas.append(linha)
                continue
        resto = livre - alvo
        s = sum(outros.values())
        for b in outros:
            linha[b] = outros[b] * resto / s if s > 0 else 0.0
        linha[osso] = alvo
        linha = {b: w for b, w in linha.items() if w > 1e-12 or b in travados}
        # limite de 4: corta o menor não travado (nunca o pintado) e devolve o peso aos outros livres
        while len(linha) > MAX_INF:
            soltos = [b for b in linha if b not in travados and b != osso]
            menor = min(soltos, key=lambda b: (linha[b], b))
            w = linha.pop(menor)
            fica = [b for b in linha if b not in travados and b != osso] or [osso]
            sf = sum(linha[b] for b in fica)
            for b in fica:
                linha[b] += w * (linha[b] / sf if sf > 0 else 1.0 / len(fica))
        if linha != original:
            alterados += 1
        novas.append(linha)
    return novas, {"alterados": alterados, "bloqueados": bloqueados}


def para_rig(linhas: list[dict]) -> dict:
    """Linhas {osso: peso} no formato `pesos` do rig.ivt.json (D04)."""
    return {"vertices": len(linhas), "influencias": [[[b, w] for b, w in sorted(l.items())] for l in linhas]}


def de_rig(pw: dict) -> list[dict]:
    return [{b: w for b, w in linha} for linha in pw["influencias"]]


# ---------------------------------------------------------------- skinning (runtime estendido)

def _transf(q_rest, q_pose):
    (p0, a0), (p1, a1) = q_rest, q_pose
    da = a1 - a0
    c, s = math.cos(da), math.sin(da)

    def f(v):
        x, y = v[0] - p0[0], v[1] - p0[1]
        return [p1[0] + c * x - s * y, p1[1] + s * x + c * y]
    return f


def skin(rig: dict, linhas: list[dict], posicoes, desvios: dict[str, float]) -> list[list[float]]:
    rest, pose = d4.fk(rig), d4.fk(rig, desvios)
    tf = {i: _transf(rest[i], pose[i]) for i in rest}
    out = []
    for linha, v in zip(linhas, posicoes):
        x = y = 0.0
        for b, w in linha.items():
            px, py = tf[b](v)
            x += w * px
            y += w * py
        out.append([x, y])
    return out


def desvios_de(parametros: dict, valores: dict[str, float]) -> dict[str, float]:
    """Valor de parâmetro em [-1, 1] vira desvio de ângulo, linear entre os extremos de cada osso."""
    d: dict[str, float] = {}
    for nome, par in parametros.items():
        t = valores.get(nome, 0.0)
        for osso, (lo, hi) in par["ossos"].items():
            d[osso] = d.get(osso, 0.0) + (hi * t if t >= 0 else -lo * t)
    return d


# ---------------------------------------------------------------- plano de exportação

def ancestrais(rig: dict, osso: str) -> list[str]:
    """Da raiz até o osso (inclusive)."""
    por_id = {o["id"]: o for o in rig["ossos"]}
    out, atual = [], osso
    while atual is not None:
        out.append(atual)
        atual = por_id[atual].get("pai")
    return out[::-1]


def plano(rig: dict, parametros: dict, parte: str, linhas: list[dict]) -> dict:
    """Como a peça sai no runtime padrão do Inochi2D. Cada parâmetro que mexe na peça cai em
    exatamente um destino: nó (exato), 1D, grade 2D ou perda. Nada some sem estar na lista."""
    usados = sorted({b for l in linhas for b, w in l.items() if w > 0})
    cadeias = [ancestrais(rig, b) for b in usados]
    comum = []
    for nivel in zip(*cadeias):
        if len(set(nivel)) == 1:
            comum.append(nivel[0])
        else:
            break
    dono: dict[str, list[str]] = {}
    for nome, par in parametros.items():
        for osso in par["ossos"]:
            dono.setdefault(osso, []).append(nome)
    toca = sorted({n for c in cadeias for o in c for n in dono.get(o, [])})
    perdas, avisos, destinos = [], [], {}
    ik = sorted(n for n in toca if parametros[n].get("modo") == "ik")
    for n in ik:
        destinos[n] = "perda-ik"
        perdas.append(f"{n}: IK só existe no runtime estendido; no padrão a peça fica na pose neutra desses ossos")
    fk_ = [n for n in toca if n not in ik]
    no = [n for n in fk_ if any(o in comum for o in parametros[n]["ossos"])]
    for n in no:
        destinos[n] = "no-rotacao"
    # o que sobra abaixo do ancestral comum: quais parâmetros mexem em cada influência
    conjuntos = []
    for c in cadeias:
        s = {n for o in c if o not in comum for n in dono.get(o, []) if n in fk_}
        if s:
            conjuntos.append(s)
    # componentes: parâmetros que aparecem juntos na mesma influência ficam ligados
    comps: list[set[str]] = []
    for s in conjuntos:
        juntos = [c for c in comps if c & s]
        novo = set(s).union(*juntos) if juntos else set(s)
        comps = [c for c in comps if not (c & s)] + [novo]
    n_vert = len(linhas)
    bytes_ = 0
    deform: dict[str, str] = {}
    for c in sorted(comps, key=lambda c: sorted(c)):
        nomes = sorted(c)
        if len(nomes) == 1:
            deform[nomes[0]] = "1d-cubica-17"
            bytes_ += CHAVES * n_vert * 2 * 4
        elif len(nomes) == 2:
            deform.update({n: "2d-linear-17x17" for n in nomes})
            bytes_ += CHAVES * CHAVES * n_vert * 2 * 4
            avisos.append(f"{' + '.join(nomes)}: ossos encadeados viram um parâmetro 2D no legado; "
                          f"erro até ~{ERRO_2D_LINEAR_17:g} px (P06)")
        else:
            deform.update({n: "perda-3+" for n in nomes})
            perdas.append(f"{' + '.join(nomes)}: {len(nomes)} parâmetros encadeados; uma ligação do Inochi2D tem "
                          "no máximo 2 eixos, e somar 1D erra centenas de px (P06). Recusar ou congelar no neutro")
    for n, d in deform.items():
        if n in destinos:  # mexe no ancestral comum e também abaixo dele
            destinos[n] = f"{destinos[n]}+{d}"
            avisos.append(f"{n}: mexe em ossos dentro e abaixo do ancestral comum; sai em nó e deformação juntos")
        else:
            destinos[n] = d
    for o in comum:
        quem = [n for n in no if o in parametros[n]["ossos"]]
        if quem:
            avisos.append(f"nó pai novo com pivô na junta de {o}, girado por {', '.join(quem)}")
    return {"parte": parte, "vertices": n_vert, "ancestral_comum": comum, "destinos": destinos,
            "bytes_deformacao": bytes_, "perdas": perdas, "avisos": avisos,
            "exato": not perdas and all(p in ("no-rotacao", "1d-cubica-17") for d in destinos.values() for p in d.split("+"))}


# ---------------------------------------------------------------- exemplo e conferência

def malha_faixa(rig: dict, ossos: list[str], largura: float = 30.0, passos: int = 6):
    """Faixa de vértices ao longo de uma lista de ossos (pose neutra), para testes."""
    seg = segmentos(rig)
    pts = []
    for b in ossos:
        a, c = seg[b]
        dx, dy = c[0] - a[0], c[1] - a[1]
        l = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / l, dx / l
        for k in range(passos + 1):
            t = k / passos
            for lado in (-1, 1):
                pts.append([a[0] + t * dx + lado * largura * nx, a[1] + t * dy + lado * largura * ny])
    return pts


def exemplo():
    rig = json.loads(d4.EXEMPLO.read_text(encoding="utf-8"))
    doc = json.loads(PARAMETROS.read_text(encoding="utf-8"))
    partes = {}
    for nome, ossos in doc["partes"].items():
        pos = malha_faixa(rig, ossos)
        partes[nome] = (pos, pesos_distancia(rig, pos, ossos))
    return rig, doc["parametros"], partes, doc


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    rig, params, partes, doc = exemplo()
    r = dict(rig)
    r["pesos"] = {n: para_rig(l) for n, (_, l) in partes.items()}
    v = d4.validar(r)
    erros += [f"R08: {e}" for e in v["erros"]]
    esperado = doc["plano_esperado"]
    for nome, (pos, linhas) in partes.items():
        pl = plano(rig, params, nome, linhas)
        if pl["destinos"] != esperado[nome]:
            erros.append(f"plano {nome}: {pl['destinos']} != esperado {esperado[nome]}")
        perdidos = [n for n, d in pl["destinos"].items() if d.startswith("perda")]
        if perdidos and not pl["perdas"]:
            erros.append(f"plano {nome}: perda sem texto")
        # o ancestral comum é mesmo rígido: girar só os ossos dele = um giro só na peça inteira
        if pl["ancestral_comum"]:
            j = pl["ancestral_comum"][-1]
            dv = {o: 0.3 for o in pl["ancestral_comum"]}
            got = skin(rig, linhas, pos, dv)
            rest, pose = d4.fk(rig), d4.fk(rig, dv)
            f = _transf(rest[j], pose[j])
            pior = max(math.dist(g, f(p)) for g, p in zip(got, pos))
            if pior > 1e-9:
                erros.append(f"{nome}: ancestral comum não é rígido ({pior:.3g} px)")
    return erros


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--plano" in args:
        rig, params, partes, _ = exemplo()
        for nome, (_, linhas) in partes.items():
            print(json.dumps(plano(rig, params, nome, linhas), ensure_ascii=False))
        return 0
    erros = conferir()
    print(json.dumps({"d06": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
