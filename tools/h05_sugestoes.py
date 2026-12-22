#!/usr/bin/env python3
"""H05 (rascunho): sugerir correções — explicação, prévia, confiança e desfazer.

Para cada problema da H03 (estrutura) e da H04 (distorção), `sugerir` devolve zero ou mais
sugestões. Cada sugestão traz:

- **explicação** em palavras simples: o que está errado, o que a correção muda e o que se perde;
- **prévia**: a correção é aplicada numa cópia e o modelo é medido de novo (H03 + H04). Só é
  oferecida se o problema some **e** nenhum erro novo aparece; senão vai para `recusadas` com o
  motivo (mesmo portão da D03: corrigir nunca pode piorar);
- **confiança**: `alta` quando a correção é a única leitura possível (o SDK já ia descartar aquilo
  ao abrir, ou é só prender um número na faixa); `media` quando há escolha razoável, mas é uma
  escolha (qual chave fica, trocar Cubic por Linear, suavizar a deformação); `baixa` quando muda a
  intenção do rig (tirar uma ligação de laço, diminuir um movimento, copiar um lado para o outro);
- **desfazer**: `aplicar` devolve o modelo novo e uma ação com o valor de antes e de depois de cada
  lugar mudado; `desfazer` volta ao modelo de antes, igual byte a byte no JSON.

`corrigir_seguras` aplica só as de confiança alta, uma de cada vez e medindo de novo, como uma
ação só ("Corrigir o que é seguro").

Uso: python tools/h05_sugestoes.py [modelo.inx ...]   (lista as sugestões; não grava nada)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import d02_espelhar as d2  # noqa: E402
import d03_distorcoes as d3  # noqa: E402
import h03_estrutura as h3  # noqa: E402
import h04_distorcao as h4  # noqa: E402
import q01_fixtures as q1  # noqa: E402

LACUNAS = ROOT / "docs/h05/lacunas.json"
ALTA, MEDIA, BAIXA = "alta", "media", "baixa"


# ------------------------------------------------------------------ medir, aplicar, desfazer

_CACHE_H04: dict = {}


def medir(puppet: dict, texturas: list[dict]) -> list[dict]:
    probs = h3.validar(puppet, texturas)
    if not any(p["gravidade"] == h3.ERRO for p in probs):
        if len(_CACHE_H04) > 5000:
            _CACHE_H04.clear()
        probs += h4.varrer(puppet, cache=_CACHE_H04)
    return probs


def _chave(p: dict) -> tuple:
    return p["codigo"], p["onde"]


def _pegar(obj, caminho):
    for k in caminho:
        obj = obj[k]
    return obj


def _por(obj, caminho, valor):
    _pegar(obj, caminho[:-1])[caminho[-1]] = valor


def aplicar(puppet: dict, sug: dict) -> tuple[dict, dict]:
    novo = copy.deepcopy(puppet)
    feitas = []
    for m in sug["mudancas"]:
        antes = copy.deepcopy(_pegar(novo, m["caminho"]))
        _por(novo, m["caminho"], copy.deepcopy(m["depois"]))
        feitas.append({"caminho": m["caminho"], "antes": antes, "depois": copy.deepcopy(m["depois"])})
    return novo, {"nome": sug["titulo"], "mudancas": feitas}


def desfazer(puppet: dict, acao: dict) -> dict:
    velho = copy.deepcopy(puppet)
    for m in reversed(acao.get("mudancas", [])):
        _por(velho, m["caminho"], copy.deepcopy(m["antes"]))
    for sub in reversed(acao.get("acoes", [])):
        velho = desfazer(velho, sub)
    return velho


# ------------------------------------------------------------------ onde está cada coisa

def _caminhos_nos(puppet: dict) -> dict:
    out = {}
    pilha = [(puppet["nodes"], ["nodes"])]
    while pilha:
        n, c = pilha.pop()
        out[n.get("uuid")] = (n, c)
        for i, f in enumerate(n.get("children") or []):
            pilha.append((f, c + ["children", i]))
    return out


def _nome_no(n):
    return n.get("name", "?")


def _param_por_nome(puppet, nome):
    for i, p in enumerate(puppet.get("param") or []):
        if h4._nome(p) == nome:
            return i, p
    return None, None


def _sug(prob, titulo, explicacao, confianca, motivo, mudancas, extra=None):
    s = {"problema": {"codigo": prob["codigo"], "onde": prob["onde"]}, "titulo": titulo,
         "explicacao": explicacao, "confianca": confianca, "motivo_confianca": motivo, "mudancas": mudancas}
    s.update(extra or {})
    return s


# ------------------------------------------------------------------ geradores por código

def _r02(puppet, prob, nos):
    out = []
    for pi, prm in enumerate(puppet.get("param") or []):
        boas = [b for b in prm.get("bindings") or [] if b.get("node") in nos]
        if len(boas) != len(prm.get("bindings") or []) and prob["onde"].startswith(h4._nome(prm)):
            out.append(_sug(prob, f"Apagar a ligação órfã de {h4._nome(prm)}",
                            "A ligação aponta para uma peça que não existe mais. O Inochi2D já joga essa "
                            "ligação fora ao abrir; apagar agora só deixa isso visível e evita salvar lixo.",
                            ALTA, "o SDK já descarta ao abrir", [{"caminho": ["param", pi, "bindings"], "depois": boas}]))
    return out


def _r03(puppet, prob, nos):
    out = []
    for u, (n, c) in nos.items():
        if _nome_no(n) != prob["onde"] or not n.get("masks"):
            continue
        desenh = {uu for uu, (nn, _) in nos.items() if nn.get("type", "Node") in h3.DESENHAVEIS}
        boas = [m for m in n["masks"] if m.get("source") in desenh]
        if len(boas) != len(n["masks"]):
            out.append(_sug(prob, f"Tirar a máscara quebrada de {prob['onde']}",
                            "A máscara usa uma peça que não existe ou que não tem desenho (um grupo). O "
                            "Inochi2D ignora essa máscara; tirar deixa o recorte como ele já aparece na tela.",
                            ALTA, "o SDK já descarta ao abrir", [{"caminho": c + ["masks"], "depois": boas}]))
    return out


def _r04(puppet, prob, nos):
    params = {p["uuid"]: p for p in puppet.get("param") or []}
    out = []
    for nome_a, a in (puppet.get("animations") or {}).items():
        lanes = a.get("lanes") or []
        boas = [l for l in lanes if l.get("uuid") in params and
                not (l.get("target", 0) == 1 and not params[l["uuid"]].get("is_vec2"))]
        if len(boas) != len(lanes) and prob["onde"].startswith(f"animação {nome_a}"):
            out.append(_sug(prob, f"Apagar a trilha quebrada da animação {nome_a}",
                            "A trilha mexe num parâmetro que não existe (ou no eixo Y de um parâmetro de um eixo "
                            "só). Ela não faz nada ao tocar; apagar evita que o arquivo carregue isso.",
                            ALTA, "a trilha não tem efeito", [{"caminho": ["animations", nome_a, "lanes"], "depois": boas}]))
    return out


def _v03(puppet, prob, nos):
    pi, prm = _param_por_nome(puppet, prob["onde"])
    if prm is None or "padrão" not in prob["msg"]:
        return []
    eixos = 2 if prm.get("is_vec2") else 1
    novo = list(prm["defaults"])
    for e in range(eixos):
        novo[e] = min(max(novo[e], prm["min"][e]), prm["max"][e])
    return [_sug(prob, f"Prender o padrão de {prob['onde']} na faixa",
                 f"O valor de descanso está fora da faixa [{prm['min'][:eixos]}, {prm['max'][:eixos]}]. O "
                 "Inochi2D prende o valor na faixa ao animar; gravar o valor preso deixa o arquivo igual ao que se vê.",
                 ALTA, "é o valor que o SDK já usa", [{"caminho": ["param", pi, "defaults"], "depois": novo}])]


def _v06(puppet, prob, nos):
    out = []
    for u, (n, c) in nos.items():
        if _nome_no(n) != prob["onde"]:
            continue
        for campo in ("opacity", "mask_threshold"):
            v = n.get(campo)
            if isinstance(v, (int, float)) and not 0 <= v <= 1 and campo in prob["msg"]:
                out.append(_sug(prob, f"Prender {campo} de {prob['onde']} em 0..1",
                                f"{campo} = {v} não existe na tela: acima de 1 já desenha como 1. Prender não muda "
                                "o que se vê.", ALTA, "não muda a imagem",
                                [{"caminho": c + [campo], "depois": min(max(v, 0), 1)}]))
    return out


def _v02(puppet, prob, nos):
    pi, prm = _param_por_nome(puppet, prob["onde"])
    if prm is None:
        return []
    mud = []
    ap = copy.deepcopy(prm["axis_points"])
    bindings = copy.deepcopy(prm.get("bindings") or [])
    eixos = 2 if prm.get("is_vec2") else 1
    for e in range(eixos):
        pts = ap[e]
        manter = [0] + [i for i in range(1, len(pts)) if pts[i] > max(pts[:i])]
        if len(manter) == len(pts):
            continue
        ap[e] = [pts[i] for i in manter]
        for b in bindings:
            for campo in ("values", "isSet"):
                g = b[campo]
                b[campo] = [g[i] for i in manter] if e == 0 else [[linha[i] for i in manter] for linha in g]
    if ap[0][0] != 0 or ap[0][-1] != 1:
        return []
    mud.append({"caminho": ["param", pi, "axis_points"], "depois": ap})
    mud.append({"caminho": ["param", pi, "bindings"], "depois": bindings})
    return [_sug(prob, f"Tirar o ponto de eixo repetido de {prob['onde']}",
                 "Dois pontos do eixo estão no mesmo lugar (ou fora de ordem). Na hora de animar isso divide por "
                 "zero e a peça some. A correção fica com a primeira chave de cada lugar e apaga a repetida.",
                 MEDIA, "a chave apagada pode ter sido a que a pessoa queria", mud)]


def _c01(puppet, prob, nos):
    out = []
    for u, (n, c) in nos.items():
        if _nome_no(n) != prob["onde"] or n.get("type") != "SimplePhysics":
            continue
        params = puppet.get("param") or []
        pi = next((i for i, p in enumerate(params) if p["uuid"] == n.get("param")), None)
        if pi is None:
            continue
        cadeia = {uu for uu, (_, cc) in nos.items() if c[:len(cc)] == cc}
        boas = [b for b in params[pi]["bindings"]
                if not (b["node"] in cadeia and str(b["param_name"]).startswith("transform."))]
        out.append(_sug(prob, f"Tirar a ligação que faz laço com a física {prob['onde']}",
                        "A física escreve num parâmetro que move a própria peça que segura a física: a âncora "
                        "corre atrás da saída e o movimento treme ou cresce. A correção apaga só a ligação de "
                        "transformação que fecha o laço; o resto do parâmetro continua.",
                        BAIXA, "muda o rig: talvez a pessoa quisesse o movimento em outra peça",
                        [{"caminho": ["param", pi, "bindings"], "depois": boas}]))
    return out


def _ligacao(puppet, nome_param, uuid_no, alvo="deform"):
    pi, prm = _param_por_nome(puppet, nome_param)
    if prm is None:
        return None, None, None
    for bi, b in enumerate(prm.get("bindings") or []):
        if b["node"] == uuid_no and b["param_name"] == alvo:
            return pi, bi, prm
    return pi, None, prm


def _no_por_nome(nos, nome):
    for u, (n, c) in nos.items():
        if _nome_no(n) == nome:
            return u, n, c
    return None, None, None


def _d01(puppet, prob, nos):
    u, n, _ = _no_por_nome(nos, prob["onde"])
    if n is None:
        return []
    out = []
    pior = prob.get("pior") or {}
    if prob.get("combinacao") and len(pior) == 2:
        out += _reduzir_soma(puppet, prob, u, list(pior))
        return out
    nome = next(iter(pior), None)
    pi, bi, prm = _ligacao(puppet, nome, u)
    if bi is None:
        return []
    b = prm["bindings"][bi]
    if prob.get("entre_chaves") and b.get("interpolate_mode") == "Cubic":
        out.append(_sug(prob, f"Trocar {nome} de Cubic para Linear em {prob['onde']}",
                        "As chaves estão boas, mas o modo Cubic faz a curva passar do ponto entre elas e a malha "
                        "dobra. Em Linear o caminho fica reto entre as chaves: some a dobra, o movimento fica "
                        "um pouco menos macio.", MEDIA, "troca a suavidade do movimento",
                        [{"caminho": ["param", pi, "bindings", bi, "interpolate_mode"], "depois": "Linear"}]))
    out += _suavizar_chaves(puppet, prob, u, n, pi, bi, prm)
    return out


def _suavizar_chaves(puppet, prob, u, n, pi, bi, prm):
    """D03 em cada chave ruim da ligação; vale só se todas as chaves ruins forem aceitas."""
    rest, idx = h4._malha(n)
    vals = copy.deepcopy(prm["bindings"][bi]["values"])
    mexeu, recusou, mudou, tamanho, fracao = 0, None, 0.0, 0.0, 0.0
    for x, linha in enumerate(vals):
        for y, off in enumerate(linha):
            pos = [[r[0] + o[0], r[1] + o[1]] for r, o in zip(rest, off)]
            ruins = h4._ruins(h4.medir_tris(rest, idx, pos))
            if not (ruins["D01"] or ruins["D02"]):
                continue
            r = d3.corrigir(rest, idx, pos)
            if not r["aceito"] or r["ainda_invertidos"]:
                recusou = r["motivo"] if not r["aceito"] else "continua invertido"
                continue
            novo = [[p[0] - q[0], p[1] - q[1]] for p, q in zip(r["pos"], rest)]
            mudou = max(mudou, max(math.hypot(a[0] - b_[0], a[1] - b_[1]) for a, b_ in zip(novo, off)))
            tamanho = max(tamanho, max(math.hypot(*o) for o in off))
            fracao = max(fracao, sum(math.hypot(a[0] - b_[0], a[1] - b_[1]) > 1.0
                                     for a, b_ in zip(novo, off)) / len(off))
            vals[x][y] = novo
            mexeu += 1
    if not mexeu or recusou:
        return []
    # se a suavização mexe em boa parte da peça, já não é "arrumar ali": é mudar a intenção
    grande = fracao > 0.25
    return [_sug(prob, f"Suavizar as chaves de {h4._nome(prm)} em {prob['onde']}",
                 f"{mexeu} chave(s) deixam triângulos dobrados ou esticados demais. A correção (a mesma da D03) "
                 "solta só os vértices perto dos triângulos ruins e alisa o deslocamento deles; o resto da "
                 f"peça fica parado. Mudam mais de 1 px {fracao:.0%} dos vértices; o que mais muda anda "
                 f"{mudou:.1f} px (o movimento original vai até {tamanho:.1f} px).",
                 BAIXA if grande else MEDIA,
                 "mexe em boa parte da peça" if grande else "muda a forma da chave só perto do problema",
                 [{"caminho": ["param", pi, "bindings", bi, "values"], "depois": vals}],
                 {"maior_mudanca_px": round(mudou, 2), "fracao_mudada": round(fracao, 3)})]


def _reduzir_soma(puppet, prob, u, nomes):
    """Diminui junto os dois movimentos até a soma não dobrar (busca do maior fator que serve)."""
    ligs = []
    for nome in nomes:
        pi, bi, prm = _ligacao(puppet, nome, u)
        if bi is None:
            return []
        ligs.append((pi, bi))

    def com(f):
        # copia só o caminho até as duas ligações (o resto é lido, nunca mudado): copiar o modelo
        # inteiro a cada passo da busca levava ~2 min na Aka
        p = dict(puppet)
        p["param"] = list(puppet["param"])
        for pi, bi in ligs:
            prm = p["param"][pi] = dict(p["param"][pi])
            prm["bindings"] = list(prm["bindings"])
            b = prm["bindings"][bi] = dict(prm["bindings"][bi])
            b["values"] = [[[[o[0] * f, o[1] * f] for o in off] for off in linha] for linha in b["values"]]
        return p

    def ok(f, foco=set(nomes)):
        return not any(x["codigo"] == "D01" and x["onde"] == prob["onde"]
                       for x in h4.varrer(com(f), so=u, foco=foco))
    # com os dois zerados, o nó inteiro tem de estar limpo; daí em diante só mudam as poses que
    # envolvem esses dois parâmetros, e só elas são medidas de novo
    if not ok(0.0, None):
        return []
    lo, hi = 0.0, 1.0
    for _ in range(12):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
    f = round(lo * 0.95, 3)  # margem: não parar colado na dobra
    novo = com(f)
    mud = [{"caminho": ["param", pi, "bindings", bi, "values"], "depois": novo["param"][pi]["bindings"][bi]["values"]}
           for pi, bi in ligs]
    return [_sug(prob, f"Diminuir {nomes[0]} e {nomes[1]} juntos para {f:.0%}",
                 f"Cada um sozinho está bom, mas juntos empurram a mesma parte da malha além do ponto e ela "
                 f"dobra. Diminuir os dois para {f:.0%} do tamanho é o máximo que ainda não dobra.",
                 BAIXA, "o movimento fica menor; talvez a pessoa prefira corrigir à mão", mud, {"fator": f})]


def _d04(puppet, prob, nos):
    u, n, _ = _no_por_nome(nos, prob["onde"])
    out = []
    for pi, prm in enumerate(puppet.get("param") or []):
        for bi, b in enumerate(prm.get("bindings") or []):
            if b["node"] != u or b["param_name"] not in ("transform.s.x", "transform.s.y"):
                continue
            vals = b["values"]
            planos = [v for linha in vals for v in linha]
            if planos and all(v + 1 > 0 for v in planos) and any(v <= 0 for v in planos):
                novo = [[v + 1 for v in linha] for linha in vals]
                out.append(_sug(prob, f"Somar 1 na escala de {h4._nome(prm)} em {prob['onde']}",
                                "Os valores parecem gravados do jeito antigo, em que a escala era somada (0 = "
                                "tamanho normal). O Inochi2D de hoje multiplica (1 = normal), e por isso a peça "
                                "some ou espelha. Somar 1 faz o 'Fix Scale' do editor, mas só aqui e com prévia.",
                                MEDIA, "parece o jeito antigo, mas a pessoa pode ter querido mesmo zerar",
                                [{"caminho": ["param", pi, "bindings", bi, "values"], "depois": novo}]))
    return out


def _s01(puppet, prob, nos):
    esq, dir_ = [x.strip() for x in prob["onde"].split("×")]
    nome = prob["msg"].split(" = ")[0]
    ue, ne, _ = _no_por_nome(nos, esq)
    ud, nd, _ = _no_por_nome(nos, dir_)
    if ne is None or nd is None:
        return []
    pe, be, prm = _ligacao(puppet, nome, ue)
    _, bd, _ = _ligacao(puppet, nome, ud)
    if be is None or bd is None:
        return []
    out = []
    for de, para, b_de, b_para, n_de, n_para in ((esq, dir_, be, bd, ne, nd), (dir_, esq, bd, be, nd, ne)):
        rv, ri = h4._malha(n_de)
        dv, _ = h4._malha(n_para)
        vals = []
        for linha in prm["bindings"][b_de]["values"]:
            vals.append([d2.transferir(rv, ri, off, dv, "caixa")["offsets"] for off in linha])
        out.append(_sug(prob, f"Copiar {nome} de '{de}' para '{para}' (espelhado)",
                        f"Os dois lados se mexem diferente com {nome}. Esta opção usa '{de}' como modelo e copia "
                        f"o movimento espelhado para '{para}' (a mesma cópia por caixa da D02).",
                        BAIXA, "não dá para saber qual lado está certo: a pessoa escolhe",
                        [{"caminho": ["param", pe, "bindings", b_para, "values"], "depois": vals}]))
    return out


GERADORES = {"R02": _r02, "R03": _r03, "R04": _r04, "V03": _v03, "V06": _v06, "V02": _v02, "C01": _c01,
             "D01": _d01, "D02": _d01, "D04": _d04, "S01": _s01}
SEM_SUGESTAO = {
    "R01": "uuid repetido: precisa escolher qual peça fica com ele (renumerar muda ligações).",
    "R05": "a física aponta para um parâmetro que não existe: escolher outro é decisão de rig.",
    "R06": "máscara do próprio nó: não se sabe qual recorte a pessoa queria.",
    "V01": "número inválido: não há valor certo para adivinhar; voltar no histórico.",
    "V04": "grade de valores do tamanho errado: refazer as chaves pelo editor.",
    "V05": "deformação de outra malha: refazer a deformação depois de mexer na malha.",
    "V07": "alvo desconhecido: pode ser de uma versão mais nova do Inochi2D; mantido.",
    "V08": "malha inválida: use a correção da C06 no editor de malha.",
    "V09": "malha com dobra ou sobreposição: desenha normal; refazer só se a deformação rasgar.",
    "T01": "textura que falta: importar de novo a imagem da peça.", "T02": "parte sem textura: importar a imagem.",
    "T03": "textura sem uso: apagar no salvar (o editor já refaz os slots ao salvar).",
    "T04": "textura ilegível ou grande demais: exportar a imagem de novo.", "T05": "UV muito fora: conferir se a malha é desta imagem.",
    "D03": "área muda muito, mas sem dobrar: costuma ser intencional (piscar, abrir a boca).",
    "D05": "a peça afina até virar uma linha do avesso (menos de 2 px): costuma ser piscar ou fechar; não se vê.",
}


def sugerir(puppet: dict, texturas: list[dict] | None = None) -> dict:
    texturas = texturas or []
    antes = medir(puppet, texturas)
    chaves_antes = {_chave(p) for p in antes}
    erros_antes = {_chave(p) for p in antes if p["gravidade"] == h3.ERRO}
    nos = _caminhos_nos(puppet)
    oferecidas, recusadas, sem = [], [], []
    for prob in antes:
        ger = GERADORES.get(prob["codigo"])
        cands = ger(puppet, prob, nos) if ger else []
        if not cands:
            sem.append({"problema": {"codigo": prob["codigo"], "onde": prob["onde"]},
                        "motivo": SEM_SUGESTAO.get(prob["codigo"], "nenhuma correção automática segura")})
            continue
        for s in cands:
            igual = next((o for o in oferecidas if o["titulo"] == s["titulo"]), None)
            if igual is not None:  # a mesma correção resolve mais de um problema
                igual.setdefault("tambem", []).append(s["problema"])
                continue
            novo, _ = aplicar(puppet, s)
            depois = medir(novo, texturas)
            ch = {_chave(p) for p in depois}
            novos_erros = sorted({_chave(p) for p in depois if p["gravidade"] == h3.ERRO} - erros_antes)
            resolve = _chave(prob) not in ch
            s["previa"] = {"antes": h3.resumo(antes), "depois": h3.resumo(depois), "resolve": resolve,
                           "some": sorted(chaves_antes - ch), "aparece": sorted(ch - chaves_antes)}
            if resolve and not novos_erros:
                oferecidas.append(s)
            else:
                s["motivo_recusa"] = "não resolve" if not resolve else f"cria erro novo: {novos_erros}"
                recusadas.append(s)
    return {"problemas": antes, "sugestoes": oferecidas, "recusadas": recusadas, "sem_sugestao": sem}


def corrigir_seguras(puppet: dict, texturas: list[dict] | None = None, limite: int = 50) -> tuple[dict, dict]:
    """Aplica só as de confiança alta, medindo de novo depois de cada uma; uma ação só."""
    acoes = []
    for _ in range(limite):
        r = sugerir(puppet, texturas)
        alta = [s for s in r["sugestoes"] if s["confianca"] == ALTA]
        if not alta:
            break
        puppet, acao = aplicar(puppet, alta[0])
        acoes.append(acao)
    return puppet, {"nome": "Corrigir o que é seguro", "mudancas": [], "acoes": acoes}


# ------------------------------------------------------------------ conferência

def _sem_previa(s):
    return {k: v for k, v in s.items() if k not in ("mudancas", "previa")}


def casos() -> dict:
    """(modelo, texturas, títulos de sugestão esperados por código)."""
    out = {}
    tex = h3._texturas
    for nome, codigo, estraga in h3.mutacoes():
        m, t = h3._modelo()
        estraga(m, t)
        out[f"h03 {nome}"] = (m, t, codigo)
    for nome, (m, cod_esp) in h4.casos().items():
        out[f"h04 {nome}"] = (m, tex(1), cod_esp[0] if cod_esp else None)
    # malha maior (grade 7×7 da D03): o rosto inteiro sobe 6 px e um vértice passa por cima do
    # vizinho; suavizar arruma só ali e mantém o movimento
    v, idx = d3.grade(7, 7)
    parte = h4._parte(10, "rosto")
    parte["mesh"] = {"verts": [c for p in v for c in p], "uvs": [c / 60 for p in v for c in p],
                     "indices": idx, "origin": [30, 30]}
    chave = [[0.0, -6.0] for _ in v]
    chave[3 * 7 + 3] = [14.0, -3.0]
    prm = h4._param(100, "Sobe", [0, 1], [[[0.0, 0.0] for _ in v], chave], 10)
    out["dobra_local"] = (h4._modelo([parte], [prm]), tex(1), "D01")
    return out


ESPERADO = {  # caso -> confiança da sugestão principal (None = sem sugestão)
    "h03 ligação sem nó": ALTA, "h03 máscara sem fonte": ALTA, "h03 máscara de grupo": ALTA,
    "h03 animação sem parâmetro": ALTA, "h03 animação eixo Y em 1D": ALTA, "h03 laço de física": BAIXA,
    "h03 eixo repetido": MEDIA, "h03 opacidade": ALTA, "h03 uuid repetido": None, "h03 NaN": None,
    "h04 cubico_entre_chaves": MEDIA, "h04 invertido_na_chave": BAIXA, "dobra_local": MEDIA, "h04 soma_inverte": BAIXA,
    "h04 escala_zera": MEDIA, "h04 assimetrico": BAIXA, "h04 esticado": BAIXA, "h04 limpo": None,
}


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    cs = casos()
    for nome, conf in ESPERADO.items():
        m, t, cod = cs[nome]
        original = json.dumps(m, sort_keys=True)
        r = sugerir(m, t)
        if json.dumps(m, sort_keys=True) != original:
            erros.append(f"{nome}: sugerir mudou o modelo")
        alvo = [s for s in r["sugestoes"] if s["problema"]["codigo"] == cod]
        if conf is None:
            if alvo:
                erros.append(f"{nome}: não deveria sugerir nada para {cod}, sugeriu {alvo[0]['titulo']}")
            continue
        if not alvo:
            erros.append(f"{nome}: sem sugestão para {cod} (recusadas: "
                         f"{[(s['titulo'], s['motivo_recusa']) for s in r['recusadas']]})")
            continue
        if alvo[0]["confianca"] != conf:
            erros.append(f"{nome}: confiança {alvo[0]['confianca']}, esperava {conf}")
        for s in alvo:
            if not s["explicacao"] or not s["previa"]["resolve"]:
                erros.append(f"{nome}: sugestão sem explicação ou que não resolve")
            novo, acao = aplicar(m, s)
            if json.dumps(desfazer(novo, acao), sort_keys=True) != original:
                erros.append(f"{nome}: desfazer não volta ao original")
    # corrigir as seguras: arruma o que é alta, não toca no resto, e desfaz numa vez só
    m, t = h3._modelo()
    for _, cod, estraga in h3.mutacoes():
        if cod in ("R02", "R03", "V06"):
            estraga(m, t)
    original = json.dumps(m, sort_keys=True)
    novo, acao = corrigir_seguras(m, t)
    sobra = {p["codigo"] for p in medir(novo, t)}
    if sobra & {"R02", "R03"} or not sobra <= {"V06"}:
        erros.append(f"corrigir_seguras deixou {sorted(sobra)}")
    if json.dumps(desfazer(novo, acao), sort_keys=True) != original:
        erros.append("corrigir_seguras: desfazer não volta ao original")
    return erros


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args:
        for a in args:
            dados = Path(a).read_bytes()
            puppet, texturas = h3.ler_puppet(dados)
            r = sugerir(puppet, texturas)
            print(json.dumps({"arquivo": a, "problemas": len(r["problemas"]),
                              "sugestoes": [_sem_previa(s) for s in r["sugestoes"]],
                              "sem_sugestao": r["sem_sugestao"]}, ensure_ascii=True))
        return 0
    erros = conferir()
    print(json.dumps({"h05": "ok" if not erros else "falhou", "casos": len(ESPERADO), "erros": erros},
                     ensure_ascii=True))  # o console do Windows não é UTF-8
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
