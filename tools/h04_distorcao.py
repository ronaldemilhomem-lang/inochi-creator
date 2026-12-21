#!/usr/bin/env python3
"""H04 (rascunho): detectar distorção — inversão de triângulos, alongamento e simetria.

A D03 mede **uma** pose que o usuário acabou de editar. A H04 varre o **modelo inteiro**, do jeito
que o SDK do Inochi2D 0.8.7 monta a deformação na hora de animar:

- cada ligação `deform` é interpolada entre as chaves (Nearest, Linear ou Cubic, igual a
  `binding.d`; o Cubic é o Catmull-Rom do `inmath.cubic`, que passa do ponto entre chaves);
- as deformações de parâmetros diferentes no mesmo nó **somam** (`DeformationStack.push`);
- então uma pose pode ser boa em todas as chaves e ruim no meio delas ou na soma de dois
  parâmetros. É isso que a H04 procura.

Varredura, por peça com malha:
1. cada parâmetro sozinho (os outros no padrão), nas chaves e em `SUB` pontos entre elas;
2. cada par de parâmetros que deforma a mesma peça, nos cantos (mínimo, padrão, máximo).

Problemas (régua da P05 por triângulo; limites iguais aos da D03):
- D01 **erro**: triângulo invertido (determinante ≤ 0).
- D02 aviso: alongamento (σ1/σ2) acima de `ESTICADO`.
- D03 aviso: área encolhe para menos de 1/`AREA` ou cresce mais de `AREA` vezes.
- D04 aviso: escala do nó (transform.s.x/y) zera ou troca de sinal: a peça inteira some ou espelha.
Cada um diz se acontece **só entre chaves** ("entre_chaves") ou **só na soma** ("combinacao").
- S01 aviso: assimetria — peças em par (esquerda/direita, pela D02/D01) ligadas ao mesmo parâmetro
  se deformam diferente: deslocamento médio espelhado ou alongamento diferem mais que a tolerância.
  Parâmetros de giro/olhar no eixo X (ids `*_x` do catálogo da H01) não são simétricos por natureza
  e ficam de fora.

Uso: python tools/h04_distorcao.py [modelo.inx ...]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import copy
import itertools
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import d02_espelhar as d2  # noqa: E402
import h01_catalogo as h1  # noqa: E402
import h03_estrutura as h3  # noqa: E402
import p05_deform as p5  # noqa: E402
import q01_fixtures as q1  # noqa: E402

LACUNAS = ROOT / "docs/h04/lacunas.json"
D03_REGRAS = json.loads((ROOT / "docs/d03/distorcoes.json").read_text(encoding="utf-8"))["regras"]
ESTICADO = D03_REGRAS["conformal_max"]  # 4.0, o mesmo da D03
AREA = 8.0
ESPESSURA = 2.0   # px: dobra mais fina que isso é a peça afinando até virar linha (D05), não se vê
SUB = 8
SIMETRIA_PX = 2.0
SIMETRIA_REL = 0.2
ERRO, AVISO = h3.ERRO, h3.AVISO


# ------------------------------------------------------------------ interpolação igual ao SDK

def _sub(a, b):
    return [[x[0] - y[0], x[1] - y[1]] for x, y in zip(a, b)] if isinstance(a, list) else a - b


def _comb(pesos_vals):
    """soma ponderada de valores (números ou listas de [x, y])."""
    pesos_vals = list(pesos_vals)
    v0 = pesos_vals[0][1]
    if isinstance(v0, list):
        out = [[0.0, 0.0] for _ in v0]
        for w, v in pesos_vals:
            for i, p in enumerate(v):
                out[i][0] += w * p[0]
                out[i][1] += w * p[1]
        return out
    return sum(w * v for w, v in pesos_vals)


def _cubic(p0, p1, p2, p3, t):
    a = (-0.5, 1.5, -1.5, 0.5)
    b = (1.0, -2.5, 2.0, -0.5)
    c = (-0.5, 0.0, 0.5, 0.0)
    d = (0.0, 1.0, 0.0, 0.0)
    w = [a[k] * t ** 3 + b[k] * t ** 2 + c[k] * t + d[k] for k in range(4)]
    return _comb(zip(w, (p0, p1, p2, p3)))


def achar(pontos: list[float], v: float) -> tuple[int, float]:
    """findOffset do SDK (sem a divisão por zero: a H03 já reprova pontos repetidos)."""
    for i in range(len(pontos) - 1):
        if pontos[i + 1] > v or i == len(pontos) - 2:
            return i, (v - pontos[i]) / (pontos[i + 1] - pontos[i])
    return 0, 0.0


def interpolar(prm: dict, b: dict, nx: float, ny: float = 0.0):
    """valor da ligação com o parâmetro na posição normalizada (nx, ny) em 0..1."""
    vals = b["values"]
    ap = prm["axis_points"]
    ix, ox = achar(ap[0], nx)
    vec2 = bool(prm.get("is_vec2"))
    iy, oy = achar(ap[1], ny) if vec2 else (0, 0.0)
    modo = b.get("interpolate_mode", "Linear")
    if modo == "Nearest":
        return vals[ix + (ox >= 0.5)][iy + (oy >= 0.5) if vec2 else 0]
    if modo == "Cubic":
        xl, yl = len(vals) - 1, len(vals[0]) - 1

        def linha(y):
            return _cubic(vals[max(ix - 1, 0)][y], vals[ix][y], vals[ix + 1][y], vals[min(ix + 2, xl)][y], ox)
        if vec2:
            return _cubic(*[linha(min(max(iy + k - 1, 0), yl)) for k in range(4)], oy)
        return linha(0)
    if vec2:
        p0 = _comb([(1 - oy, vals[ix][iy]), (oy, vals[ix][iy + 1])])
        p1 = _comb([(1 - oy, vals[ix + 1][iy]), (oy, vals[ix + 1][iy + 1])])
    else:
        p0, p1 = vals[ix][0], vals[ix + 1][0]
    return _comb([(1 - ox, p0), (ox, p1)])


def normalizar(prm: dict, eixo: int, valor: float) -> float:
    mn, mx = prm["min"][eixo], prm["max"][eixo]
    return min(max((valor - mn) / (mx - mn), 0.0), 1.0)


def padrao(prm: dict) -> tuple[float, float]:
    return (normalizar(prm, 0, prm["defaults"][0]),
            normalizar(prm, 1, prm["defaults"][1]) if prm.get("is_vec2") else 0.0)


# ------------------------------------------------------------------ medição por triângulo

def preparar(rest, idx) -> list:
    """por triângulo: os índices e a inversa da forma de repouso (None se degenerado). A mesma malha é
    medida em milhares de poses; isto não muda entre elas."""
    pre = []
    for t in range(0, len(idx) - 2, 3):
        ia, ib, ic = idx[t:t + 3]
        a, b, c = rest[ia], rest[ib], rest[ic]
        u = (b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1])
        det0 = u[0] * u[3] - u[2] * u[1]
        pre.append(None if abs(det0) < 1e-12 else
                   (ia, ib, ic, u[3] / det0, -u[2] / det0, -u[1] / det0, u[0] / det0))
    return pre


def medir_tris(rest, idx, pos, pre=None) -> list[dict]:
    out = []
    for tri in (pre if pre is not None else preparar(rest, idx)):
        if tri is None:
            out.append(None)
            continue
        ia, ib, ic, i0, i1, i2, i3 = tri
        p, q, r = pos[ia], pos[ib], pos[ic]
        w0, w1, w2, w3 = q[0] - p[0], q[1] - p[1], r[0] - p[0], r[1] - p[1]
        j00, j01 = w0 * i0 + w2 * i2, w0 * i1 + w2 * i3
        j10, j11 = w1 * i0 + w3 * i2, w1 * i1 + w3 * i3
        det = j00 * j11 - j01 * j10
        if det <= 1e-9:
            # espessura da dobra: altura do triângulo virado (quanto um lado passou por cima do outro)
            lado = max(math.dist(p, q), math.dist(q, r), math.dist(r, p))
            area = abs(w0 * w3 - w2 * w1)
            out.append({"invertido": True, "espessura": area / lado if lado > 0 else 0.0})
            continue
        s1, s2 = p5.singular_values(j00, j01, j10, j11)
        out.append({"invertido": False, "esticado": s1 / s2, "area": det})
    return out


def _ruins(medidas) -> dict[str, list[int]]:
    r = {"D01": [], "D02": [], "D03": [], "D05": []}
    for k, m in enumerate(medidas):
        if m is None:
            continue
        if m["invertido"]:
            r["D01" if m["espessura"] >= ESPESSURA else "D05"].append(k)
        else:
            if m["esticado"] > ESTICADO:
                r["D02"].append(k)
            if not 1 / AREA <= m["area"] <= AREA:
                r["D03"].append(k)
    return r


# ------------------------------------------------------------------ varredura do modelo

def _malha(no: dict):
    m = no.get("mesh") or {}
    vs = m.get("verts") or []
    return [[vs[k], vs[k + 1]] for k in range(0, len(vs) - 1, 2)], list(m.get("indices") or [])


def _amostras_eixo(pontos: list[float]) -> list[tuple[float, bool]]:
    """(posição normalizada, é chave)."""
    out = []
    for a, b in zip(pontos, pontos[1:]):
        out.append((a, True))
        out += [(a + (b - a) * k / SUB, False) for k in range(1, SUB)]
    out.append((pontos[-1], True))
    return out


def _poses_um(prm: dict):
    ap = prm["axis_points"]
    xs = _amostras_eixo(ap[0])
    ys = _amostras_eixo(ap[1]) if prm.get("is_vec2") else [(0.0, True)]
    for (x, cx), (y, cy) in itertools.product(xs, ys):
        yield (x, y), cx and cy


def _cantos(prm: dict):
    d = padrao(prm)
    xs = sorted({0.0, d[0], 1.0})
    ys = sorted({0.0, d[1], 1.0}) if prm.get("is_vec2") else [0.0]
    return [(x, y) for x in xs for y in ys]


def deformacoes(puppet: dict) -> dict:
    """{uuid do nó: [(parâmetro, ligação)]} só das ligações deform com grade válida."""
    out: dict = {}
    for prm in puppet.get("param") or []:
        for b in prm.get("bindings") or []:
            if b.get("param_name") == "deform":
                out.setdefault(b["node"], []).append((prm, b))
    return out


def _pose(rest, ligs, posicoes):
    pos = [p[:] for p in rest]
    for (prm, b), (x, y) in zip(ligs, posicoes):
        off = interpolar(prm, b, x, y)
        for i, o in enumerate(off):
            pos[i][0] += o[0]
            pos[i][1] += o[1]
    return pos


def _nome(prm):
    return str(prm.get("name", "?")).replace("\0", "")


def _valor(prm, x, y):
    mn, mx = prm["min"], prm["max"]
    v = round(mn[0] + x * (mx[0] - mn[0]), 4)
    return [v, round(mn[1] + y * (mx[1] - mn[1]), 4)] if prm.get("is_vec2") else v


def _chave_no(no: dict, ligs) -> str:
    """tudo o que muda o resultado de um nó: a malha e, de cada ligação, o parâmetro (sem as outras
    ligações dele) e a própria ligação."""
    prms = [{k: v for k, v in prm.items() if k != "bindings"} for prm, _ in ligs]
    return json.dumps([no.get("mesh"), prms, [b for _, b in ligs]], sort_keys=True, default=str)


def varrer(puppet: dict, so=None, cache: dict | None = None, foco=None) -> list[dict]:
    """so: só o nó com esse uuid. cache: dict reaproveitado entre chamadas; um nó só é medido de novo
    se a malha, o parâmetro ou a ligação mudaram (a H05 mede o modelo de novo para cada sugestão: na
    Aka, 76 malhas, cada medida inteira levava 18 s).
    foco: nomes de parâmetros; só as poses que mexem num deles (para quem já sabe que o resto do nó
    está limpo e só mudou esses parâmetros, como a busca da H05)."""
    probs: list[dict] = []
    nos = {n["uuid"]: n for n, _ in h3._nos(puppet["nodes"])}
    for uuid, ligs in deformacoes(puppet).items():
        if so is not None and uuid != so:
            continue
        no = nos.get(uuid)
        if no is None:
            continue
        if cache is None or foco is not None:
            probs += _varrer_no(no, ligs, foco)
            continue
        ch = _chave_no(no, ligs)
        if ch not in cache:
            cache[ch] = _varrer_no(no, ligs)
        probs += copy.deepcopy(cache[ch])
    if so is None:
        probs += _escalas(puppet, nos)
        probs += simetria(puppet, nos)
    return probs


def _varrer_no(no: dict, ligs, foco=None) -> list[dict]:
    probs: list[dict] = []
    MSG = {"D01": "triângulos invertidos", "D02": f"triângulos esticados mais de {ESTICADO:g}×",
           "D03": f"área muda mais de {AREA:g}×",
           "D05": f"triângulos que afinam até virar do avesso (dobra de menos de {ESPESSURA:g} px)"}
    if True:
        rest, idx = _malha(no)
        if not idx:
            return probs
        padroes = [padrao(prm) for prm, _ in ligs]
        pre = preparar(rest, idx)
        no_foco = [foco is None or _nome(prm) in foco for prm, _ in ligs]
        pior: dict = {}  # código -> registro

        def registrar(cod, tris, onde, chave, combinacao):
            r = pior.get(cod)
            if r is None:
                r = pior[cod] = {"codigo": cod, "gravidade": AVISO,
                                 "no": no.get("name"), "triangulos": set(), "poses": 0, "pior": None,
                                 "na_chave": False, "entre": False}
            r["triangulos"] |= set(tris)
            r["poses"] += 1
            if not combinacao:
                r["na_chave" if chave else "entre"] = True
            if r["pior"] is None or len(tris) > r["pior"][0]:
                r["pior"] = (len(tris), onde)

        for k, (prm, b) in enumerate(ligs):
            if not no_foco[k]:
                continue
            for (x, y), chave in _poses_um(prm):
                posicoes = list(padroes)
                posicoes[k] = (x, y)
                ruins = _ruins(medir_tris(rest, idx, _pose(rest, ligs, posicoes), pre))
                for cod, tris in ruins.items():
                    if tris:
                        registrar(cod, tris, {_nome(prm): _valor(prm, x, y)}, chave, False)
        for k1, k2 in itertools.combinations(range(len(ligs)), 2):
            if not (no_foco[k1] or no_foco[k2]):
                continue
            for c1 in _cantos(ligs[k1][0]):
                for c2 in _cantos(ligs[k2][0]):
                    posicoes = list(padroes)
                    posicoes[k1], posicoes[k2] = c1, c2
                    ruins = _ruins(medir_tris(rest, idx, _pose(rest, ligs, posicoes), pre))
                    for cod, tris in ruins.items():
                        if tris:
                            onde = {_nome(ligs[k1][0]): _valor(ligs[k1][0], *c1),
                                    _nome(ligs[k2][0]): _valor(ligs[k2][0], *c2)}
                            registrar(cod, tris, onde, False, True)
        for cod in sorted(pior):
            r = pior[cod]
            quando = "já nas chaves" if r["na_chave"] else \
                "só entre chaves" if r["entre"] else "só na soma de parâmetros"
            # dobra que já está numa chave a pessoa vê ao editar: pode ser de propósito (cotovelo,
            # cabelo passando por cima). Erro é a que só aparece entre chaves ou na soma: ninguém viu.
            grav = ERRO if cod == "D01" and not r["na_chave"] else r["gravidade"]
            extra = "; já aparece numa chave: confira se é de propósito" if cod == "D01" and r["na_chave"] else ""
            probs.append({"codigo": cod, "gravidade": grav, "onde": r["no"],
                          "msg": f"{len(r['triangulos'])} {MSG[cod]} ({quando}); pior em {r['pior'][1]}{extra}",
                          "triangulos": sorted(r["triangulos"]), "entre_chaves": r["entre"] and not r["na_chave"],
                          "combinacao": not (r["entre"] or r["na_chave"]), "pior": r["pior"][1]})
    return probs


def _escalas(puppet, nos) -> list[dict]:
    out = []
    for prm in puppet.get("param") or []:
        for b in prm.get("bindings") or []:
            if b.get("param_name") not in ("transform.s.x", "transform.s.y") or b["node"] not in nos:
                continue
            base = (nos[b["node"]].get("transform") or {}).get("scale") or [1, 1]
            eixo = 0 if b["param_name"].endswith("x") else 1
            for (x, y), _ in _poses_um(prm):
                # o SDK multiplica: offsetTransform.scale.x *= valor
                s = base[eixo] * interpolar(prm, b, x, y)
                if s <= 1e-6:
                    out.append({"codigo": "D04", "gravidade": AVISO, "onde": nos[b["node"]].get("name"),
                                "msg": f"escala {b['param_name'][-1]} chega a {s:.3g} com {_nome(prm)} = "
                                       f"{_valor(prm, x, y)}: a peça inteira {'some' if abs(s) <= 1e-6 else 'espelha'}"})
                    break
    return out


# ------------------------------------------------------------------ simetria

def _desloc(rest, pos):
    """o deslocamento do vértice que mais anda (a pálpebra, o canto da boca)."""
    return max(((p[0] - q[0], p[1] - q[1]) for p, q in zip(pos, rest)), key=lambda d: math.hypot(*d))


def _esticado_p95(medidas):
    vals = [m["esticado"] for m in medidas if m and not m["invertido"]]
    return p5.quantile(vals, 0.95) if vals else None


def _eixo_x(prm, catalogo_map) -> bool:
    ids = catalogo_map.get(prm["uuid"]) or []
    if any(i.endswith("_x") for i in ids):
        return True
    return False


def simetria(puppet: dict, nos: dict) -> list[dict]:
    partes = [n for n in nos.values() if n.get("type") in ("Part", "AnimatedPart", "MeshGroup")]
    camadas = []
    for n in partes:
        rest, _ = _malha(n)
        if not rest:
            continue
        xs = [p[0] for p in rest]
        camadas.append({"nome": n.get("name", ""), "centro_x": (n.get("transform") or {}).get("trans", [0])[0],
                        "largura": max(xs) - min(xs)})
    pares = d2.parear(camadas)["pares"]
    if not pares:
        return []
    por_nome = {n.get("name"): n for n in partes}
    params = []
    for p in puppet.get("param") or []:
        eixos = 2 if p.get("is_vec2") else 1
        params.append({"uuid": p["uuid"], "nome": _nome(p),
                       "faixas": [[p["min"][e], p["max"][e]] for e in range(eixos)]})
    mapa, _, _ = h1.resolver(params, None)
    nome_uuid = {x["nome"]: x["uuid"] for x in params}
    cat: dict = {}
    for ident, alvo in (mapa or {}).items():
        u = nome_uuid.get(alvo["parametro"]) if isinstance(alvo, dict) else None
        if u is not None:
            cat.setdefault(u, []).append(ident)
    defs = deformacoes(puppet)
    out = []
    for par in pares:
        ne, nd = por_nome[par["esq"]], por_nome[par["dir"]]
        le = {id(prm): (prm, b) for prm, b in defs.get(ne["uuid"], [])}
        ld = {id(prm): (prm, b) for prm, b in defs.get(nd["uuid"], [])}
        for chave in le.keys() & ld.keys():
            prm, be = le[chave]
            _, bd = ld[chave]
            if _eixo_x(prm, cat):
                continue
            re_, ie = _malha(ne)
            rd, id_ = _malha(nd)
            pior = None
            for (x, y), _ in _poses_um(prm):
                pe = _pose(re_, [(prm, be)], [(x, y)])
                pd = _pose(rd, [(prm, bd)], [(x, y)])
                dxe, dye = _desloc(re_, pe)
                dxd, dyd = _desloc(rd, pd)
                dif = math.hypot(dxe + dxd, dye - dyd)  # espelhado: dx troca de sinal
                mag = max(math.hypot(dxe, dye), math.hypot(dxd, dyd))
                se, sd = _esticado_p95(medir_tris(re_, ie, pe)), _esticado_p95(medir_tris(rd, id_, pd))
                dif_s = abs(se - sd) / max(min(se, sd) - 1, 1e-9) if se and sd and max(se, sd) > 1.05 else 0.0
                ruim = (dif > max(SIMETRIA_PX, SIMETRIA_REL * mag)) or dif_s > SIMETRIA_REL * 2.5
                if ruim and (pior is None or dif > pior[0]):
                    pior = (dif, _valor(prm, x, y), (dxe, dye), (dxd, dyd), se, sd)
            if pior:
                out.append({"codigo": "S01", "gravidade": AVISO, "onde": f"{par['esq']} × {par['dir']}",
                            "msg": f"{_nome(prm)} = {pior[1]}: esquerda anda ({pior[2][0]:.1f}, {pior[2][1]:.1f}) px e "
                                   f"direita ({pior[3][0]:.1f}, {pior[3][1]:.1f}) px; espelhado difere {pior[0]:.1f} px"})
    return out


def varrer_arquivo(dados: bytes) -> list[dict]:
    estrutura = h3.validar_arquivo(dados)
    if any(p["gravidade"] == ERRO for p in estrutura):
        return [{"codigo": "H03", "gravidade": ERRO, "onde": "arquivo",
                 "msg": "estrutura inválida; rode a H03 antes", "h03": estrutura}]
    puppet, _ = h3.ler_puppet(dados)
    return varrer(puppet)


# ------------------------------------------------------------------ casos de conferência

def _quad():
    """malha 2×2 quadrados (9 vértices, 8 triângulos), 0..20 px."""
    v, idx = [], []
    for y in range(3):
        for x in range(3):
            v += [x * 10.0, y * 10.0]
    for y in range(2):
        for x in range(2):
            a = y * 3 + x
            idx += [a, a + 1, a + 4, a, a + 4, a + 3]
    return {"verts": v, "uvs": [c / 20 for c in v], "indices": idx, "origin": [10, 10]}


def _parte(uuid, nome, x=0.0):
    p = q1.node(uuid, nome, x, 0)
    p.update(type="Part", mesh=_quad(), textures=[0, h3.NO_TEXTURE, h3.NO_TEXTURE], opacity=1, mask_threshold=0.5)
    return p


def _param(uuid, nome, pontos, chaves, node, modo="Linear", minmax=(0, 1)):
    """chaves: lista de deslocamentos por vértice (9 pares) por ponto do eixo."""
    return {"uuid": uuid, "name": nome, "is_vec2": False, "min": [minmax[0], 0], "max": [minmax[1], 1],
            "defaults": [minmax[0] if minmax[0] == 0 else 0, 0], "axis_points": [pontos, [0]],
            "bindings": [{"node": node, "param_name": "deform", "values": [[c] for c in chaves],
                          "isSet": [[True] for _ in chaves], "interpolate_mode": modo}]}


def _zero():
    return [[0.0, 0.0] for _ in range(9)]


def _move(vert, dx, dy):
    z = _zero()
    z[vert] = [dx, dy]
    return z


def _modelo(partes, params):
    raiz = q1.node(1, "raiz", 0, 0)
    raiz["children"] = partes
    return {"nodes": raiz, "param": params, "animations": {}}


def _escalar(modelo: dict, k: float) -> dict:
    """malhas e deslocamentos k vezes maiores (a mesma pose, em mais pixels)."""
    for n, _ in h3._nos(modelo["nodes"]):
        m = n.get("mesh")
        if isinstance(m, dict):
            m["verts"] = [v * k for v in m["verts"]]
    for prm in modelo["param"]:
        for b in prm["bindings"]:
            if b["param_name"] == "deform":
                b["values"] = [[[[o[0] * k, o[1] * k] for o in off] for off in linha] for linha in b["values"]]
    return modelo


def casos() -> dict:
    c = {}
    # limpo: vértice central sobe 4 px; nada a acusar
    c["limpo"] = (_modelo([_parte(10, "rosto")], [_param(100, "Sobe", [0, 1], [_zero(), _move(4, 0, -4)], 10)]), [])
    # inversão nas chaves: centro passa por cima do canto
    c["invertido_na_chave"] = (_modelo([_parte(10, "rosto")],
                                       [_param(100, "Dobra", [0, 1], [_zero(), _move(4, 14, 14)], 10)]), ["D01"])
    # cúbico passa do ponto: chaves 0, 8, 8, 0 px boas; entre a 2ª e a 3ª chave o Catmull-Rom sobe
    # além de 8 só se houver curva; usamos chaves 0, 9, 0 com 3 pontos: entre chaves vai a 9+ e inverte
    chaves = [_zero(), _move(4, 9.5, 9.5), _move(4, 9.5, 9.5), _zero()]
    # (peça 10× maior: no quadrado de 20 px a dobra do cúbico tem menos de 2 px e seria D05)
    c["cubico_entre_chaves"] = (_escalar(_modelo([_parte(10, "rosto")],
                                                 [_param(100, "Curva", [0, 0.3, 0.7, 1], chaves, 10, "Cubic")]), 10),
                                ["D01"])
    # soma: cada parâmetro sozinho leva o centro 7 px para a direita (bom); juntos 14 px inverte
    c["soma_inverte"] = (_modelo([_parte(10, "rosto")],
                                 [_param(100, "A", [0, 1], [_zero(), _move(4, 7, 7)], 10),
                                  _param(101, "B", [0, 1], [_zero(), _move(4, 7, 7)], 10)]), ["D01"])
    # esticado: borda direita puxada 50 px
    est = _zero()
    for k in (2, 5, 8):
        est[k] = [80.0, 0.0]
    for k in (1, 4, 7):
        est[k] = [40.0, 0.0]
    c["esticado"] = (_modelo([_parte(10, "rosto")], [_param(100, "Estica", [0, 1], [_zero(), est], 10)]),
                     ["D02"])
    # encolhe por igual a 30%: forma igual, área 9%
    enc = [[-0.7 * x, -0.7 * y] for x, y in _malha(_parte(0, "x"))[0]]
    c["encolhe"] = (_modelo([_parte(10, "rosto")], [_param(100, "Encolhe", [0, 1], [_zero(), enc], 10)]),
                    ["D03"])
    # escala zerando
    pe = _modelo([_parte(10, "rosto")], [{"uuid": 100, "name": "Some", "is_vec2": False, "min": [0, 0],
                                         "max": [1, 1], "defaults": [0, 0], "axis_points": [[0, 1], [0]],
                                         "bindings": [{"node": 10, "param_name": "transform.s.x",
                                                       "values": [[1], [-0.5]], "isSet": [[True], [True]],
                                                       "interpolate_mode": "Linear"}]}])
    c["escala_zera"] = (pe, ["D04"])
    # simetria: olhos esq/dir com Piscar; direita fecha 6 px, esquerda só 2 px
    olhos = [_parte(10, "olho esq", 60.0), _parte(11, "olho dir", -60.0)]
    pisca = _param(100, "Piscar", [0, 1], [_zero(), _move(1, 0, 6)], 11)
    pisca["bindings"].append({"node": 10, "param_name": "deform", "values": [[_zero()], [_move(1, 0, 2)]],
                              "isSet": [[True], [True]], "interpolate_mode": "Linear"})
    c["assimetrico"] = (_modelo(olhos, [pisca]), ["S01"])
    # simétrico: os dois fecham 6 px
    olhos2 = [_parte(10, "olho esq", 60.0), _parte(11, "olho dir", -60.0)]
    pisca2 = _param(100, "Piscar", [0, 1], [_zero(), _move(1, 0, 6)], 11)
    pisca2["bindings"].append({"node": 10, "param_name": "deform", "values": [[_zero()], [_move(1, 0, 6)]],
                               "isSet": [[True], [True]], "interpolate_mode": "Linear"})
    c["simetrico"] = (_modelo(olhos2, [pisca2]), [])
    return c


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    for nome, (mod, esperado) in casos().items():
        if [p for p in h3.validar(mod, [{"slot": 0, "encoding": "TGA", "bytes": 1, "width": 8, "height": 8}])
                if p["gravidade"] == ERRO]:
            erros.append(f"{nome}: o caso não passa na H03")
        cods = sorted({p["codigo"] for p in varrer(mod)})
        # perto de inverter o triângulo também estica e encolhe: D02/D03 junto da D01 é esperado
        # e as bordas da dobra, mais finas, saem como D05
        extra = {"D02", "D03", "D05"} if "D01" in esperado else set()
        if not set(esperado) <= set(cods) or set(cods) - set(esperado) - extra:
            erros.append(f"{nome}: esperava {sorted(esperado)}, achou {cods}")
    r = {p["codigo"]: p for p in varrer(casos()["cubico_entre_chaves"][0])}
    if "D01" in r and (not r["D01"]["entre_chaves"] or r["D01"]["gravidade"] != ERRO):
        erros.append("cúbico: a inversão deveria ser só entre chaves, e erro")
    r = {p["codigo"]: p for p in varrer(casos()["invertido_na_chave"][0])}
    if "D01" in r and r["D01"]["gravidade"] != AVISO:
        erros.append("dobra já na chave (a pessoa vê ao editar) deveria ser aviso")
    # peça que afina até virar linha (piscar): D05, nunca D01
    fecha = _zero()
    for k in (3, 4, 5):          # a pálpebra passa meio pixel do ponto: a peça vira uma linha do avesso
        fecha[k] = [0.0, -10.25]
    for k in (6, 7, 8):
        fecha[k] = [0.0, -20.5]
    r = {p["codigo"] for p in varrer(_modelo([_parte(10, "olho")], [_param(100, "Piscar", [0, 1], [_zero(), fecha], 10)]))}
    if "D01" in r or "D05" not in r:
        erros.append(f"piscar que fecha a peça deveria dar só D05, deu {sorted(r)}")
    r = {p["codigo"]: p for p in varrer(casos()["soma_inverte"][0])}
    if "D01" in r and (not r["D01"]["combinacao"] or r["D01"]["gravidade"] != ERRO):
        erros.append("soma: a inversão deveria ser só na combinação, e erro")
    # interpolação: Linear e Nearest batem com a conta à mão; Cubic passa pelas chaves
    prm = _param(1, "t", [0, 0.5, 1], [_zero(), _move(0, 10, 0), _zero()], 0, "Linear")
    if abs(interpolar(prm, prm["bindings"][0], 0.25)[0][0] - 5) > 1e-9:
        erros.append("linear entre chaves errado")
    prm["bindings"][0]["interpolate_mode"] = "Nearest"
    if interpolar(prm, prm["bindings"][0], 0.3)[0][0] != 10:
        erros.append("nearest errado")
    prm["bindings"][0]["interpolate_mode"] = "Cubic"
    if abs(interpolar(prm, prm["bindings"][0], 0.5)[0][0] - 10) > 1e-9:
        erros.append("cúbico não passa pela chave")
    # modelos da Q01 (sem deformação) não acusam nada
    for ident in ("simples", "medio"):
        m, tex = q1.make_model(ident, 15, 0.35)
        p = varrer_arquivo(q1.pack_model(m, tex))
        if p:
            erros.append(f"Q01 {ident} acusou {p[:2]}")
    return erros


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args:
        falhou = False
        for a in args:
            probs = varrer_arquivo(Path(a).read_bytes())
            print(json.dumps({"arquivo": a, **h3.resumo(probs), "problemas": probs}, ensure_ascii=True))  # o console do Windows não é UTF-8
            falhou |= any(x["gravidade"] == ERRO for x in probs)
        return 1 if falhou else 0
    erros = conferir()
    print(json.dumps({"h04": "ok" if not erros else "falhou", "casos": len(casos()), "erros": erros},
                     ensure_ascii=True))  # o console do Windows não é UTF-8
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
