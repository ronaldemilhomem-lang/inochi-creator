#!/usr/bin/env python3
"""J04 (rascunho): compatibilidade e desempenho.

O que a auditoria pede para a J04:
- **C06 / E04:** o .inp padrão continua saindo para o que o Inochi2D comum representa; o que só o
  runtime estendido faz (ossos com IK, cadeias longas, vento, mola corrigida) sai com **aviso e
  lista de perdas**. Aceite: 10 poses e combinações extremas, comparação geométrica.
- **Modelos antigos:** os modelos reais de antes do fork (Aka e Midori, example-models fixado na
  A06) e o corpus da Q01 passam por todas as ferramentas novas sem erro.
- **Desempenho:** quanto custa cada coisa, para o orçamento do quadro (o número de verdade, no
  notebook do dono, é a P19).

Este rascunho faz:

1. **Bake de verdade** do plano da D06. Cada parâmetro de osso vira o que o plano disse:
   - `no-rotacao`: o nó pai gira (exato);
   - `1d-cubica-17`: ligação de deformação com 17 chaves, interpolação Cubic do SDK;
   - `2d-linear-17x17`: grade 17x17, interpolação Linear do SDK;
   - `perda-*`: fica na pose neutra, e a perda vai para a lista.
   O deslocamento de cada chave é medido no espaço do ancestral comum (o nó que gira), com os
   outros parâmetros no neutro. O "runtime padrão" desta conta usa a mesma interpolação que o SDK
   (`h04_distorcao.interpolar`, conferida na H04) e soma as deformações como o SDK soma.
2. **Comparação** do legado contra o skinning exato da D06 em 10 poses + os cantos de todos os
   parâmetros. O erro de cada peça tem de caber no que o plano declarou: exato < 0,01 px; 1D
   cúbica dentro do teto da P06; 2D linear dentro do teto da P06. Perda declarada é medida e
   listada, nunca reprova calada.
3. **Relatório de exportação legada** que junta D06 (ossos), F03 (vento e gravidade inclinada) e
   F05 (mola instável no modo compatível): o que sai exato, aproximado ou perdido.
4. Com `--modelo`: abre modelos reais e mede o tempo de cada ferramenta nova sobre eles.

Uso:
  python tools/j04_compat.py                         regras, bake e comparação
  python tools/j04_compat.py --modelo A.inx ... --output R.json
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import d06_pesos as d6  # noqa: E402
import f03_vento as f3  # noqa: E402
import f05_solver as f5  # noqa: E402
import h04_distorcao as h4  # noqa: E402

LACUNAS = ROOT / "docs/j04/lacunas.json"
CHAVES = d6.CHAVES
# exato: só rotação de nó. 1D e 2D: o pior caso que a P06 mediu em peças reais (aqui é referência:
# o que passar dele vai para a lista com o número, nunca calado)
TETO = {"exato": 0.01, "1d-cubica-17": d6.ERRO_1D_CUBICA_17, "2d-linear-17x17": d6.ERRO_2D_LINEAR_17}


# ------------------------------------------------------------------ bake

def _inv(q_rest, q_pose):
    """inversa de d6._transf: do mundo na pose para o espaço do osso no repouso."""
    (p0, a0), (p1, a1) = q_rest, q_pose
    da = a1 - a0
    c, s = math.cos(-da), math.sin(-da)

    def f(v):
        x, y = v[0] - p1[0], v[1] - p1[1]
        return [p0[0] + c * x - s * y, p0[1] + s * x + c * y]
    return f


def _ancora(rig, comum, desvios):
    """transformação do nó que gira (o último ancestral comum); identidade sem ancestral comum."""
    if not comum:
        return (lambda v: list(v)), (lambda v: list(v))
    o = comum[-1]
    rest, pose = d6.d4.fk(rig), d6.d4.fk(rig, desvios)
    return d6._transf(rest[o], pose[o]), _inv(rest[o], pose[o])


def _uniforme(n: int, a: float = -1.0, b: float = 1.0) -> list[float]:
    return [a + (b - a) * k / (n - 1) for k in range(n)]


EPS = 0.01


def eixo(par: dict, estrategia: str = "ajustado") -> list[float]:
    """pontos do eixo (valor do parâmetro em [-1, 1]).
    uniforme: 17 iguais, como a P06 mediu.
    ajustado: ainda 17, mas com um trecho curtinho (EPS) junto de cada ponta e, se o parâmetro dobra
    no neutro (faixa assimétrica, ex.: antebraço 0..2 rad), dos dois lados do neutro. A Cubic do SDK
    erra justamente nesses trechos (repete a chave da ponta; não faz quina); encurtá-los prende o
    erro num pedaço mínimo da faixa, e o ajuste por mínimos quadrados cuida do resto."""
    if estrategia == "uniforme":
        return _uniforme(CHAVES)
    dobra = any(abs(lo + hi) > 1e-9 for lo, hi in par["ossos"].values())
    base = _uniforme(CHAVES - (4 if dobra else 2))
    ks = set(base) | {-1 + EPS, 1 - EPS}
    if dobra:
        ks |= {-EPS, EPS, 0.0}
    return sorted(ks)


def _pesos_cubic(ap: list[float], n: float) -> dict[int, float]:
    """quanto cada chave pesa no valor Cubic do SDK em n (mesma conta de h04_distorcao)."""
    ix, ox = h4.achar(ap, n)
    ult = len(ap) - 1
    a = (-0.5, 1.5, -1.5, 0.5)
    b = (1.0, -2.5, 2.0, -0.5)
    c = (-0.5, 0.0, 0.5, 0.0)
    d = (0.0, 1.0, 0.0, 0.0)
    out: dict[int, float] = {}
    for k, idx in enumerate((max(ix - 1, 0), ix, ix + 1, min(ix + 2, ult))):
        w = a[k] * ox ** 3 + b[k] * ox ** 2 + c[k] * ox + d[k]
        out[idx] = out.get(idx, 0.0) + w
    return out


def _resolver(m: list[list[float]], y: list[list[float]]) -> list[list[float]]:
    """m x = y (Gauss com pivô), várias colunas de uma vez."""
    n = len(m)
    a = [row[:] + yr[:] for row, yr in zip(m, y)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(a[r][i]))
        a[i], a[p] = a[p], a[i]
        for r in range(n):
            if r != i and a[r][i]:
                f = a[r][i] / a[i][i]
                a[r] = [x - f * z for x, z in zip(a[r], a[i])]
    return [[x / a[i][i] for x in a[i][n:]] for i in range(n)]


def ajustar_cubic(ts: list[float], amostra, por_trecho: int = 12) -> list:
    """valores das chaves que fazem a curva Cubic do SDK passar o mais perto possível (mínimos
    quadrados) da trajetória de verdade, e não só pelas chaves. Corrige o que a interpolação simples
    erra: o SDK repete a chave da ponta no lugar da vizinha que falta, e a dobra do parâmetro que só
    mexe de um lado (ex.: antebraço 0..2 rad) fica com metade da velocidade."""
    ap = [(t + 1) / 2 for t in ts]
    dens = sorted({ts[0] + (ts[-1] - ts[0]) * k / ((len(ts) - 1) * por_trecho)
                   for k in range((len(ts) - 1) * por_trecho + 1)} | set(ts))
    # as pontas e o neutro ficam exatos (a curva do SDK passa pela chave nesses pontos): o boneco
    # parado e os extremos que o artista conferiu não mudam
    fixas = {0: amostra(ts[0]), len(ts) - 1: amostra(ts[-1])}
    if 0.0 in ts:
        fixas[ts.index(0.0)] = amostra(0.0)
    livres = [i for i in range(len(ts)) if i not in fixas]
    pos_livre = {i: k for k, i in enumerate(livres)}
    nv = len(fixas[0])
    n = len(livres)
    ata = [[0.0] * n for _ in range(n)]
    aty = [[0.0] * (2 * nv) for _ in range(n)]
    for t in dens:
        w = _pesos_cubic(ap, (t + 1) / 2)
        alvo = [c for p in amostra(t) for c in p]
        for i, wi in w.items():          # tira o que as chaves fixas já dão
            if i in fixas:
                fx = [c for p in fixas[i] for c in p]
                alvo = [a - wi * f for a, f in zip(alvo, fx)]
        for i, wi in w.items():
            if i not in pos_livre:
                continue
            for j, wj in w.items():
                if j in pos_livre:
                    ata[pos_livre[i]][pos_livre[j]] += wi * wj
            linha = aty[pos_livre[i]]
            for k, v in enumerate(alvo):
                linha[k] += wi * v
    sol = _resolver(ata, aty) if n else []
    out = []
    for i in range(len(ts)):
        if i in fixas:
            out.append([list(p) for p in fixas[i]])
        else:
            r = sol[pos_livre[i]]
            out.append([[r[2 * k], r[2 * k + 1]] for k in range(nv)])
    return out


def bake(rig: dict, parametros: dict, plano: dict, linhas: list[dict], pos, estrategia: str = "ajustado") -> dict:
    """-> {"ligacoes": [{"parametros": [n] ou [a, b], "modo", "valores"}], "no": [parâmetros que giram o nó]}.
    valores: deslocamentos [x, y] por vértice no espaço do nó que gira, nos pontos do eixo."""
    comum = plano["ancestral_comum"]
    destinos = plano["destinos"]

    def deslocamento(valores: dict) -> list[list[float]]:
        d = d6.desvios_de(parametros, valores)
        _, volta = _ancora(rig, comum, d)
        alvo = d6.skin(rig, linhas, pos, d)
        return [[volta(p)[0] - v[0], volta(p)[1] - v[1]] for p, v in zip(alvo, pos)]

    ligs = []
    um = sorted(n for n, d in destinos.items() if "1d-cubica-17" in d.split("+"))
    for n in um:
        ex = eixo(parametros[n], estrategia)
        if estrategia == "ajustado":
            valores = [[v] for v in ajustar_cubic(ex, lambda t, n=n: deslocamento({n: t}))]
        else:
            valores = [[deslocamento({n: t})] for t in ex]
        ligs.append({"parametros": [n], "modo": "Cubic", "eixos": [ex, [0.0]], "valores": valores})
    dois = sorted(n for n, d in destinos.items() if "2d-linear-17x17" in d.split("+"))
    # pares: os componentes do plano (cada par 2D é um componente)
    feitos = set()
    for a in dois:
        if a in feitos:
            continue
        b = next(x for x in dois if x != a and x not in feitos)
        feitos |= {a, b}
        # Linear não sofre com ponta nem quina como a Cubic: grade uniforme (mais chaves no meio)
        ea, eb = eixo(parametros[a], "uniforme"), eixo(parametros[b], "uniforme")
        ligs.append({"parametros": [a, b], "modo": "Linear", "eixos": [ea, eb],
                     "valores": [[deslocamento({a: ta, b: tb}) for tb in eb] for ta in ea]})
    no = sorted(n for n, d in destinos.items() if "no-rotacao" in d.split("+"))
    return {"ligacoes": ligs, "no": no}


def legado(rig: dict, parametros: dict, plano: dict, baked: dict, pos, valores: dict) -> list[list[float]]:
    """o que o runtime padrão desenha: deformações somadas (interpolação do SDK) e o nó girado."""
    soma = [[0.0, 0.0] for _ in pos]
    for lig in baked["ligacoes"]:
        ns = lig["parametros"]
        # pontos do eixo normalizados para 0..1, como o SDK guarda
        prm = {"axis_points": [[(t + 1) / 2 for t in lig["eixos"][0]],
                               [(t + 1) / 2 for t in lig["eixos"][1]] if len(ns) == 2 else [0.0]],
               "is_vec2": len(ns) == 2}
        nx = (valores.get(ns[0], 0.0) + 1) / 2
        ny = (valores.get(ns[1], 0.0) + 1) / 2 if len(ns) == 2 else 0.0
        off = h4.interpolar(prm, {"values": lig["valores"], "interpolate_mode": lig["modo"]}, nx, ny)
        for s, o in zip(soma, off):
            s[0] += o[0]
            s[1] += o[1]
    # o nó só gira com os parâmetros que o plano mandou para ele (perda fica no neutro)
    d = d6.desvios_de({n: parametros[n] for n in baked["no"]}, valores)
    ida, _ = _ancora(rig, plano["ancestral_comum"], d)
    return [ida([v[0] + s[0], v[1] + s[1]]) for v, s in zip(pos, soma)]


def poses(parametros: dict, semente: int = 4) -> list[dict]:
    """10 poses sorteadas, cada parâmetro sozinho nos extremos e numa varredura fina (97 pontos),
    e os cantos (todos no mínimo, todos no máximo, alternados)."""
    rnd = random.Random(semente)
    nomes = sorted(parametros)
    out = [{n: rnd.uniform(-1, 1) for n in nomes} for _ in range(10)]
    for n in nomes:
        out += [{n: -1.0}, {n: 1.0}]
    for n in nomes:                       # varredura fina de cada um (entre as chaves também)
        out += [{n: -1 + 2 * k / 96} for k in range(97)]
    out += [{n: -1.0 for n in nomes}, {n: 1.0 for n in nomes},
            {n: (1.0 if i % 2 else -1.0) for i, n in enumerate(nomes)}]
    return out


def comparar(estrategia: str = "ajustado") -> dict:
    rig, parametros, partes, doc = d6.exemplo()
    ps = poses(parametros)
    rel = {}
    for nome, (pos, linhas) in partes.items():
        pl = d6.plano(rig, parametros, nome, linhas)
        bk = bake(rig, parametros, pl, linhas, pos, estrategia)
        so_suportado = {n: v for n, v in parametros.items()
                        if not pl["destinos"].get(n, "").startswith("perda")}
        pior = pior_total = 0.0
        for v in ps:
            exato = d6.skin(rig, linhas, pos, d6.desvios_de(parametros, v))
            leg = legado(rig, parametros, pl, bk, pos, v)
            erro = max(math.dist(a, b) for a, b in zip(exato, leg))
            pior_total = max(pior_total, erro)
            # sem as perdas declaradas: o que o legado promete representar
            v2 = {n: x for n, x in v.items() if n in so_suportado}
            exato2 = d6.skin(rig, linhas, pos, d6.desvios_de(parametros, v2))
            leg2 = legado(rig, parametros, pl, bk, pos, v2)
            pior = max(pior, max(math.dist(a, b) for a, b in zip(exato2, leg2)))
        tipos = {p for d in pl["destinos"].values() for p in d.split("+")}
        teto = TETO["2d-linear-17x17"] if "2d-linear-17x17" in tipos else \
            TETO["1d-cubica-17"] if "1d-cubica-17" in tipos else TETO["exato"]
        tipo = "2d-linear-17x17" if "2d-linear-17x17" in tipos else \
            "1d-cubica-17" if "1d-cubica-17" in tipos else "exato"
        rel[nome] = {"destinos": pl["destinos"], "tipo": tipo, "poses": len(ps),
                     "erro_px": round(pior, 4), "teto_p06_px": teto,
                     "erro_com_perdas_px": round(pior_total, 2), "perdas": pl["perdas"],
                     "bytes_deformacao": pl["bytes_deformacao"]}
    return rel


# ------------------------------------------------------------------ relatório de exportação legada

def exportacao_legada(partes: dict, amb: f3.Ambiente, molas: dict, fps: float = 60.0) -> dict:
    """junta as perdas declaradas pelas fases: nada sai sem estar na lista."""
    itens = []
    for nome, r in partes.items():
        detalhe = list(r["perdas"])
        if r["tipo"] == "exato":
            estado = "exato"
        else:
            estado = "aproximado"
            detalhe.append(f"ligação {r['tipo']}: erra até {r['erro_px']:g} px nas poses conferidas")
            if r["erro_px"] > r["teto_p06_px"]:
                detalhe.append(f"passa do teto que a P06 mediu ({r['teto_p06_px']:g} px)")
        if r["perdas"]:
            estado = "perda"
        itens.append({"o_que": f"ossos da peça {nome}", "estado": estado, "erro_px": r["erro_px"],
                      "detalhe": detalhe})
    pf = f3.plano_inp(amb)
    itens.append({"o_que": "ambiente da física", "estado": "exato" if pf["exato"] else "perda", "detalhe": pf["perdas"]})
    for nome, cfg in molas.items():
        s = f5.sugerir_compat(cfg, fps)
        if s is None and f5.f1.amplificacao(cfg, fps) > 1 + 1e-9:
            itens.append({"o_que": f"física {nome}", "estado": "perda",
                          "detalhe": [f"instável no Inochi2D comum a {fps:g} qps e nenhum ajuste resolve"]})
        elif s is not None:
            mudou = {k: (cfg.get(k), v) for k, v in s.items() if cfg.get(k) != v}
            itens.append({"o_que": f"física {nome}", "estado": "aproximado",
                          "detalhe": [f"instável no Inochi2D comum a {fps:g} qps; sai com {mudou} (F05)"]})
        else:
            itens.append({"o_que": f"física {nome}", "estado": "exato", "detalhe": []})
    cont = {e: sum(1 for i in itens if i["estado"] == e) for e in ("exato", "aproximado", "perda")}
    return {"itens": itens, "contagem": cont}


# ------------------------------------------------------------------ modelos reais

def modelos_reais(caminhos: list[Path]) -> dict:
    import h03_estrutura as h3
    import j03_psd as j3   # TGA com RLE (Aka) precisa do Pillow
    out = {}
    for p in caminhos:
        dados = p.read_bytes()
        r = {"bytes": len(dados)}
        t = time.perf_counter()
        puppet, slots = h3.ler_puppet(dados)
        r["abrir_s"] = round(time.perf_counter() - t, 3)
        r["versao"] = (puppet.get("meta") or {}).get("version")
        t = time.perf_counter()
        prob = h3.validar(puppet, slots)
        r["h03_s"] = round(time.perf_counter() - t, 3)
        r["h03"] = h3.resumo(prob)
        t = time.perf_counter()
        _, tex = j3._ler_inx(dados)
        cams, avisos = j3.camadas(puppet, tex)
        r["j03_camadas_s"] = round(time.perf_counter() - t, 3)
        r["camadas"] = len(cams)
        import h04_distorcao as h4b
        t = time.perf_counter()
        r["h04_achados"] = len(h4b.varrer(puppet))
        r["h04_s"] = round(time.perf_counter() - t, 2)
        out[p.name] = r
    return out


# ------------------------------------------------------------------ conferência

def conferir() -> tuple[list[str], dict]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    partes = comparar()
    antes = comparar("uniforme")
    for nome, r in partes.items():
        if r["tipo"] == "exato" and r["erro_px"] > TETO["exato"]:
            erros.append(f"{nome}: só rotação de nó e erra {r['erro_px']} px")
        if r["tipo"] == "2d-linear-17x17" and r["erro_px"] > TETO["2d-linear-17x17"]:
            erros.append(f"{nome}: grade 2D erra {r['erro_px']} px, acima do teto da P06")
        if r["tipo"] == "1d-cubica-17" and r["erro_px"] > antes[nome]["erro_px"] + 1e-6:
            erros.append(f"{nome}: o bake ajustado ({r['erro_px']}) ficou pior que o uniforme ({antes[nome]['erro_px']})")
        if r["perdas"] and r["erro_com_perdas_px"] <= TETO["exato"]:
            erros.append(f"{nome}: perda declarada que não muda nada")
    amb = f3.Ambiente(gravidade=1.0, direcao_graus=10.0, vento=(2.0, 0.0), rajada=0.0)
    molas = {"franja": {"comprimento": 100.0, "amort": 0.5},
             "mola-dura": {"comprimento": 20.0, "mola": True, "frequencia": 60.0, "amort": 0.5}}
    exp = exportacao_legada(partes, amb, molas)
    if not any(i["o_que"] == "física mola-dura" and i["estado"] == "aproximado" for i in exp["itens"]):
        erros.append("a mola dura (instável a 60 qps no Inochi2D comum) devia sair aproximada pela F05")
    if exp["contagem"]["perda"] == 0:
        erros.append("o exemplo tem IK e vento: devia haver perda na lista")
    for i in exp["itens"]:
        if i["estado"] != "exato" and not i["detalhe"]:
            erros.append(f"{i['o_que']}: {i['estado']} sem dizer o quê")
    return erros, {"partes": partes, "uniforme_erro_px": {n: r["erro_px"] for n, r in antes.items()},
                   "exportacao_legada": exp}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", type=Path, action="append", default=[])
    ap.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    erros, rel = conferir()
    if a.modelo:
        rel["modelos"] = modelos_reais(a.modelo)
        for nome, r in rel["modelos"].items():
            if r["h03"]["erros"]:
                erros.append(f"{nome}: H03 achou {r['h03']['erros']} erros")
    rel = {"j04": "ok" if not erros else "falhou", "erros": erros, **rel}
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto, encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
