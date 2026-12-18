#!/usr/bin/env python3
"""G04 (rascunho): biblioteca de movimentos — clipes, busca e mapeamento de parâmetros.

Decisões da auditoria que este rascunho cumpre:
- **AN02**: movimento reutilizável = `anim/<nome>.ivtmov.json`; faixas pelo nome padrão do
  parâmetro (o id semântico), valores normalizados, nenhuma referência a nós do modelo. Todo
  arquivo passa no `validar`.
- **AN08**: aplicar noutro personagem lista e ignora os parâmetros que faltarem, sem erro.
- **AN03**: camadas com peso, modos substituir/somar, transição inicial de 0,25 s, respeitando as
  chaves de propósito descontínuas (trecho constante troca no meio da transição, não esmaece).
- **R05**: os parâmetros do modelo ligam aos ids por nome (convenções do Inochi2D, do Live2D, em
  português e japonês); conflito não liga nada (regra da E06).

O catálogo de ids vem da H01 (`docs/h01/catalogo.json`): os papéis da D01 com os dois olhos
separados. O conferidor reprova se a D01 tiver um id que o catálogo não conhece. Os nomes do
catálogo (pt, en, ja e Live2D) ligam por nome exato antes dos padrões.

As faixas usam a curva da G03 (tempo em tiques da P07).

Uso: python tools/g04_movimentos.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from fractions import Fraction
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import g01_linha_tempo as g1  # noqa: E402
import g03_curvas as g3  # noqa: E402

LACUNAS = ROOT / "docs/g04/lacunas.json"
DIC_D01 = ROOT / "docs/d01/dicionario.json"
FORMATO = "inochivtuber.movimento"
TRANSICAO_S = Fraction(1, 4)

# Catálogo de ids: dono = H01 (docs/h01/catalogo.json). id: (tipo, neutro normalizado);
# bipolar = -1..1 (0 no meio), unipolar = 0..1
CATALOGO_H01 = ROOT / "docs/h01/catalogo.json"
_CAT = json.loads(CATALOGO_H01.read_text(encoding="utf-8"))
CATALOGO = {p["id"]: (p["tipo"], float(p["neutro"])) for p in _CAT["parametros"]}
SINONIMOS_D01 = {"olho.abrir": ("olho_esq.abrir", "olho_dir.abrir")}

# nome do parâmetro (já limpo: minúsculas, sem acento, separadores viram espaço) -> (id, eixo do
# parâmetro). Do mais específico para o mais geral.
PADROES = [
    (r"(?<!body )(?<!body)\bangle ?x\b|\bhead ?yaw\b|\bcabeca (giro|x)\b|\bangulo x\b", ("cabeca.angulo_x", 0)),
    (r"(?<!body )(?<!body)\bangle ?y\b|\bhead ?pitch\b|\bcabeca (aceno|y)\b|\bangulo y\b", ("cabeca.angulo_y", 0)),
    (r"(?<!body )(?<!body)\bangle ?z\b|\bhead ?roll\b|\bcabeca (inclin\w*|z)\b|\bangulo z\b", ("cabeca.angulo_z", 0)),
    (r"\bparam ?body ?angle ?x\b|\bbody ?(yaw|x)\b|\bcorpo (giro|x)\b", ("corpo.angulo_x", 0)),
    (r"\bparam ?body ?angle ?y\b|\bbody ?(pitch|y)\b|\bcorpo (aceno|y)\b", ("corpo.angulo_y", 0)),
    (r"\bparam ?body ?angle ?z\b|\bbody ?(roll|z)\b|\bcorpo (inclin\w*|z)\b", ("corpo.angulo_z", 0)),
    (r"\bparam ?eye ?ball ?x\b|\beye ?(ball|gaze) ?x\b|\bolhar x\b", ("olhos.olhar_x", 0)),
    (r"\bparam ?eye ?ball ?y\b|\beye ?(ball|gaze) ?y\b|\bolhar y\b", ("olhos.olhar_y", 0)),
    (r"\bparam ?eye ?l ?open\b|\b(left ?eye|eye ?l) ?(open|blink)\b|\bolho (esq\w*|e) (abrir|piscar)\b|\b左目\b", ("olho_esq.abrir", 0)),
    (r"\bparam ?eye ?r ?open\b|\b(right ?eye|eye ?r) ?(open|blink)\b|\bolho (dir\w*|d) (abrir|piscar)\b|\b右目\b", ("olho_dir.abrir", 0)),
    (r"\bparam ?eye ?[lr]? ?smile\b|\beye ?smile\b|\bolho sorriso\b", ("olho.sorriso", 0)),
    (r"\bparam ?brow ?[lr]? ?y\b|\bbrow ?(height|y)\b|\bsobrancelha (altura|y)\b", ("sobrancelha.altura", 0)),
    (r"\bparam ?brow ?[lr]? ?form\b|\bbrow ?(form|shape)\b|\bsobrancelha forma\b", ("sobrancelha.forma", 0)),
    (r"\bparam ?mouth ?open ?y\b|\bmouth ?open\b|\bboca abrir\b|\b口 ?開\b", ("boca.abrir", 0)),
    (r"\bparam ?mouth ?form\b|\bmouth ?(form|shape)\b|\bboca forma\b", ("boca.forma", 0)),
    (r"\bparam ?cheek\b|\bblush\b|\brubor\b", ("bochecha.rubor", 0)),
    (r"\bparam ?breath\b|\bbreath\w*\b|\brespira\w*\b", ("respiracao", 0)),
    (r"\bparam ?hair ?front\b|\bhair ?sway\b|\bcabelo balanco\b", ("fisica.cabelo", 0)),
]
# 2D: "Head:: Yaw-Pitch" (Inochi2D), "cabeca giro aceno", "eyes x y"
PADROES_2D = [
    (r"\bhead\b.*\byaw\b.*\bpitch\b|\bcabeca giro aceno\b", ("cabeca.angulo_x", "cabeca.angulo_y")),
    (r"\bbody\b.*\byaw\b.*\bpitch\b|\bcorpo giro aceno\b", ("corpo.angulo_x", "corpo.angulo_y")),
    (r"\beyes?\b.*\bx\b.*\by\b|\bolhar\b.*\bx\b.*\by\b", ("olhos.olhar_x", "olhos.olhar_y")),
    (r"^mouth\b|\bboca forma abrir\b", ("boca.forma", "boca.abrir")),  # "Add Mouth Shape" do editor
]
CAMPOS_PROIBIDOS = {"uuid", "node", "nodes", "no", "nos", "param", "parametro_uuid", "lane", "lanes"}


def limpo(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.replace("\0", "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[\s_\-.:/]+", " ", s).strip()


def _nomes_exatos() -> dict:
    """Nomes do catálogo (pt, en, ja, Live2D) e dos pares 2D, já limpos -> (ids por eixo)."""
    out = {}
    for p in _CAT["parametros"]:
        for n in list(p["nomes"].values()) + list(p["convencoes"].values()):
            out[limpo(_camel(n))] = (p["id"],)
    for par in _CAT["pares_2d"]:
        for n in par["nomes"].values():
            out[limpo(_camel(n))] = tuple(par["ids"])
    return out


def _camel(s: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", s)


NOMES_EXATOS = _nomes_exatos()


# ---------------------------------------------------------------- mapeamento (R05, AN08)

def mapear(parametros: list[dict], fixo: dict | None = None) -> tuple[dict, list[str]]:
    """parametros: [{"nome", "faixas": [[min, max], ...], "padrao": [..] opcional}].
    `fixo`: {id: (nome, eixo)} escolhido pela pessoa, vence o nome. Devolve
    {id: {"parametro", "eixo", "min", "max", "padrao", "inverter"}} e avisos."""
    cands: dict[str, list] = {}
    avisos = []
    for p in parametros:
        n = limpo(_camel(p["nome"]))
        achou = False
        exato = NOMES_EXATOS.get(n)
        if exato and len(exato) == len(p["faixas"]):
            for eixo, i in enumerate(exato):
                cands.setdefault(i, []).append((p, eixo))
            continue
        if len(p["faixas"]) == 2:
            for padrao, ids in PADROES_2D:
                if re.search(padrao, n):
                    for eixo, i in enumerate(ids):
                        cands.setdefault(i, []).append((p, eixo))
                    achou = True
                    break
        if not achou:
            for padrao, (i, eixo) in PADROES:
                if re.search(padrao, n):
                    if eixo >= len(p["faixas"]):
                        avisos.append(f"{p['nome']}: parece {i}, mas não tem o eixo {eixo}")
                    else:
                        cands.setdefault(i, []).append((p, eixo))
                    break
    mapa = {}
    for i in CATALOGO:
        if fixo and i in fixo:
            nome, eixo = fixo[i]
            p = next((x for x in parametros if x["nome"] == nome), None)
            if p is None or eixo >= len(p["faixas"]):
                avisos.append(f"{i}: escolha {nome}/{eixo} não existe no modelo")
                continue
            c = [(p, eixo)]
        else:
            c = cands.get(i, [])
        if len(c) > 1:
            avisos.append(f"{i}: {len(c)} candidatos ({', '.join(x[0]['nome'] for x in c)}); nenhum ligado, escolha um")
            continue
        if c:
            p, eixo = c[0]
            lo, hi = p["faixas"][eixo]
            tipo, neutro = CATALOGO[i]
            pad = p.get("padrao", [None] * len(p["faixas"]))[eixo]
            if pad is None:
                pad = (lo + hi) / 2 if tipo == "bipolar" else (lo if neutro == 0 else hi)
            mapa[i] = {"parametro": p["nome"], "eixo": eixo, "min": float(lo), "max": float(hi),
                       "padrao": float(pad), "inverter": bool(p.get("inverter", False))}
    return mapa, avisos


def desnormalizar(i: str, v: float, lig: dict) -> float:
    """Valor normalizado do catálogo -> valor do parâmetro do modelo."""
    tipo, _ = CATALOGO[i]
    lo, hi, pad = lig["min"], lig["max"], lig["padrao"]
    if lig["inverter"]:
        v = -v if tipo == "bipolar" else 1 - v
    if tipo == "unipolar":
        return lo + v * (hi - lo)
    return pad + v * ((hi - pad) if v >= 0 else (pad - lo))


def normalizar(i: str, x: float, lig: dict) -> float:
    tipo, _ = CATALOGO[i]
    lo, hi, pad = lig["min"], lig["max"], lig["padrao"]
    if tipo == "unipolar":
        v = (x - lo) / (hi - lo)
    else:
        v = (x - pad) / (hi - pad) if x >= pad else (x - pad) / (pad - lo)
    if lig["inverter"]:
        v = -v if tipo == "bipolar" else 1 - v
    return v


# ---------------------------------------------------------------- formato (AN02)

def faixa_valida(i: str) -> tuple[float, float]:
    return (-1.0, 1.0) if CATALOGO[i][0] == "bipolar" else (0.0, 1.0)


def novo(nome: str, fps: Fraction, quadros: int, faixas: dict[str, g3.Curva], etiquetas=(), descricao="",
         modo="substituir", peso=1.0) -> dict:
    tq = g1.tiques_por_quadro(fps)
    return {"formato": FORMATO, "versao": 1, "nome": nome, "descricao": descricao, "etiquetas": list(etiquetas),
            "fps": str(fps), "duracao": quadros * tq, "camada": {"modo": modo, "peso": peso},
            "faixas": [{"id": i, "chaves": [[k.tique, k.valor, k.interp, k.modo, [k.entrada.dt, k.entrada.dv],
                                             [k.saida.dt, k.saida.dv]] for k in c.chaves]}
                       for i, c in sorted(faixas.items())]}


def validar(doc: dict) -> list[str]:
    e = []
    if doc.get("formato") != FORMATO or doc.get("versao") != 1:
        return ["não é um movimento v1"]
    for campo in ("nome", "fps", "duracao", "faixas", "camada"):
        if campo not in doc:
            e.append(f"sem {campo}")
    if e:
        return e
    proib = CAMPOS_PROIBIDOS & set(doc)
    if proib:
        e.append(f"referência a nós/parâmetros do modelo: {sorted(proib)}")
    if not str(doc["nome"]).strip():
        e.append("nome vazio")
    try:
        fps = Fraction(doc["fps"])
        g1.tiques_por_quadro(fps)
    except (ValueError, ZeroDivisionError):
        e.append(f"fps inválido: {doc['fps']}")
        return e
    if not isinstance(doc["duracao"], int) or doc["duracao"] <= 0:
        e.append("duração precisa ser tiques > 0")
    cam = doc["camada"]
    if cam.get("modo") not in ("substituir", "somar") or not 0 <= cam.get("peso", -1) <= 1:
        e.append("camada: modo substituir/somar e peso 0..1")
    vistos = set()
    for f in doc["faixas"]:
        i = f.get("id")
        if i not in CATALOGO:
            e.append(f"id desconhecido: {i} (o catálogo é da H01)")
            continue
        if i in vistos:
            e.append(f"{i}: faixa repetida")
        vistos.add(i)
        if CAMPOS_PROIBIDOS & set(f):
            e.append(f"{i}: referência ao modelo na faixa")
        lo, hi = faixa_valida(i)
        ts = [k[0] for k in f["chaves"]]
        if not ts or ts != sorted(set(ts)) or ts[0] < 0 or ts[-1] > doc["duracao"]:
            e.append(f"{i}: chaves vazias, fora de ordem, repetidas ou fora da duração")
        for k in f["chaves"]:
            if not lo <= k[1] <= hi:
                e.append(f"{i}: valor {k[1]} fora de [{lo}, {hi}]")
                break
            if k[2] not in g3.INTERP or k[3] not in g3.MODOS:
                e.append(f"{i}: interpolação ou modo inválido")
                break
    return e


def curvas(doc: dict) -> dict[str, g3.Curva]:
    out = {}
    for f in doc["faixas"]:
        ks = [g3.Chave(t, v, it, md, g3.Alca(*en), g3.Alca(*sa)) for t, v, it, md, en, sa in f["chaves"]]
        c = g3.Curva.__new__(g3.Curva)
        c.chaves, c.a_esquerda = ks, False  # alças guardadas valem como estão
        out[f["id"]] = c
    return out


def arquivo(nome: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", limpo(nome)).strip("-")
    if not s:
        raise ValueError(f"nome sem letras ou números: {nome!r}")
    return f"anim/{s}.ivtmov.json"


# ---------------------------------------------------------------- aplicar (AN08)

def aplicar(doc: dict, mapa: dict) -> tuple[dict, list[str]]:
    """Curvas no espaço do modelo: {(parametro, eixo): Curva} e os ids que faltam (ignorados)."""
    out, faltam = {}, []
    for i, c in curvas(doc).items():
        lig = mapa.get(i)
        if not lig:
            faltam.append(i)
            continue
        ks = []
        for k in c.chaves:
            # alças: a inclinação no espaço do modelo escala pela metade da faixa de cada lado
            v = desnormalizar(i, k.valor, lig)
            esc = (desnormalizar(i, min(1.0, k.valor + 1e-6), lig) - desnormalizar(i, max(faixa_valida(i)[0], k.valor - 1e-6), lig)) / \
                  (min(1.0, k.valor + 1e-6) - max(faixa_valida(i)[0], k.valor - 1e-6))
            ks.append(g3.Chave(k.tique, v, k.interp, k.modo, g3.Alca(k.entrada.dt, k.entrada.dv * esc),
                               g3.Alca(k.saida.dt, k.saida.dv * esc)))
        cc = g3.Curva.__new__(g3.Curva)
        cc.chaves, cc.a_esquerda = ks, False
        out[(lig["parametro"], lig["eixo"])] = cc
    return out, sorted(faltam)


def extrair(nome: str, fps: Fraction, quadros: int, trilhas: dict, mapa: dict, **kw) -> tuple[dict, list[str]]:
    """Da animação do modelo para o movimento: trilhas {(parametro, eixo): Curva}. Trilha sem id no
    mapa não entra (listada)."""
    inverso = {(l["parametro"], l["eixo"]): i for i, l in mapa.items()}
    faixas, fora = {}, []
    for (p, e), c in trilhas.items():
        i = inverso.get((p, e))
        if not i:
            fora.append(f"{p}[{e}]")
            continue
        lo, hi = faixa_valida(i)
        ks = [g3.Chave(k.tique, min(hi, max(lo, normalizar(i, k.valor, mapa[i]))), k.interp, "limitado") for k in c.chaves]
        faixas[i] = g3.Curva(ks)
    return novo(nome, fps, quadros, faixas, **kw), fora


# ---------------------------------------------------------------- camadas (AN03)

def peso_transicao(t_desde_inicio: float, duracao_s: float = float(TRANSICAO_S)) -> float:
    """Rampa suave (smoothstep) de 0 a 1 em 0,25 s."""
    u = min(1.0, max(0.0, t_desde_inicio / duracao_s))
    return u * u * (3 - 2 * u)


def constante_em(c: g3.Curva, t: float) -> bool:
    k = [x for x in c.chaves if x.tique <= t]
    return bool(k) and (k[-1].interp == "constante" or k[-1] is c.chaves[-1] and len(c.chaves) == 1)


def misturar(i: str, base: float, camadas: list[tuple[dict, float, float, bool]]) -> float:
    """base e resultado normalizados. camadas: [(camada, valor, peso_da_transição, constante)] de
    baixo para cima. Trecho constante não esmaece: troca quando a transição passa da metade."""
    v = base
    neutro = CATALOGO[i][1]
    lo, hi = faixa_valida(i)
    for cam, x, wt, const in camadas:
        w = cam["peso"] * ((1.0 if wt >= 0.5 else 0.0) if const else wt)
        if cam["modo"] == "substituir":
            v = v + (x - v) * w
        else:
            v = v + (x - neutro) * w
    return min(hi, max(lo, v))


# ---------------------------------------------------------------- busca

def buscar(biblioteca: list[dict], texto: str = "", etiquetas=(), mapa: dict | None = None,
           cobertura_min: float = 0.0) -> list[tuple[str, float, float]]:
    """[(nome, pontuação, cobertura)]: cobertura = fração das faixas que o modelo consegue tocar."""
    termos = limpo(texto).split()
    out = []
    for doc in biblioteca:
        nome, desc = limpo(doc["nome"]), limpo(doc.get("descricao", ""))
        tags = {limpo(t) for t in doc.get("etiquetas", [])}
        if any(limpo(t) not in tags for t in etiquetas):
            continue
        pont = 0.0
        for t in termos:
            if re.search(rf"\b{re.escape(t)}", nome):
                pont += 3
            elif any(x.startswith(t) for x in tags):
                pont += 2
            elif re.search(rf"\b{re.escape(t)}", desc):
                pont += 1
            else:
                pont = -1
                break
        if pont < 0:
            continue
        ids = [f["id"] for f in doc["faixas"]]
        cob = 1.0 if mapa is None else sum(i in mapa for i in ids) / len(ids)
        if cob >= cobertura_min:
            out.append((doc["nome"], pont, cob))
    return sorted(out, key=lambda x: (-x[1], -x[2], x[0]))


# ---------------------------------------------------------------- conferência

MODELO_A = [  # convenção Live2D
    {"nome": "ParamAngleX", "faixas": [[-30, 30]]}, {"nome": "ParamAngleY", "faixas": [[-30, 30]]},
    {"nome": "ParamAngleZ", "faixas": [[-30, 30]]}, {"nome": "ParamEyeLOpen", "faixas": [[0, 1]]},
    {"nome": "ParamEyeROpen", "faixas": [[0, 1]]}, {"nome": "ParamMouthOpenY", "faixas": [[0, 1]]},
    {"nome": "ParamBreath", "faixas": [[0, 1]]}, {"nome": "ParamBodyAngleX", "faixas": [[-10, 10]]},
    {"nome": "ParamBrowLY", "faixas": [[-1, 1]]},
]
MODELO_B = [  # Inochi2D e português, faixas e padrões diferentes, sem corpo nem sobrancelha
    {"nome": "Head:: Yaw-Pitch", "faixas": [[-1, 1], [-1, 1]]}, {"nome": "Cabeça inclinação", "faixas": [[-45, 45]], "padrao": [5]},
    {"nome": "Olho esq abrir", "faixas": [[0, 100]]}, {"nome": "Olho dir abrir", "faixas": [[0, 100]]},
    {"nome": "Boca abrir", "faixas": [[0, 1]], "inverter": True}, {"nome": "Respiração", "faixas": [[0, 2]]},
]


def _piscar_e_acenar(fps=Fraction(30)):
    tq = g1.tiques_por_quadro(fps)
    return {
        "cabeca.angulo_x": g3.Curva([g3.Chave(0, 0.0), g3.Chave(15 * tq, 0.6), g3.Chave(45 * tq, -0.6), g3.Chave(60 * tq, 0.0)]),
        "cabeca.angulo_z": g3.Curva([g3.Chave(0, 0.0, "linear"), g3.Chave(30 * tq, 0.3, "linear"), g3.Chave(60 * tq, 0.0)]),
        "olho_esq.abrir": g3.Curva([g3.Chave(0, 1.0, "constante"), g3.Chave(20 * tq, 0.0, "constante"),
                                    g3.Chave(23 * tq, 1.0, "constante")]),
        "olho_dir.abrir": g3.Curva([g3.Chave(0, 1.0, "constante"), g3.Chave(20 * tq, 0.0, "constante"),
                                    g3.Chave(23 * tq, 1.0, "constante")]),
        "corpo.angulo_x": g3.Curva([g3.Chave(0, 0.0), g3.Chave(30 * tq, 0.5), g3.Chave(60 * tq, 0.0)]),
        "boca.abrir": g3.Curva([g3.Chave(0, 0.0), g3.Chave(30 * tq, 0.8), g3.Chave(60 * tq, 0.0)]),
    }


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    d01 = json.loads(DIC_D01.read_text(encoding="utf-8"))
    for ids in d01["parametros"].values():
        for i in ids:
            for x in SINONIMOS_D01.get(i, (i,)):
                if x not in CATALOGO:
                    erros.append(f"id da D01 fora do catálogo: {x}")

    fps = Fraction(30)
    tq = g1.tiques_por_quadro(fps)
    mov = novo("Piscar e acenar", fps, 60, _piscar_e_acenar(), etiquetas=["cumprimento", "cabeça"],
               descricao="aceno de cabeça com uma piscada")
    erros += [f"exemplo: {x}" for x in validar(mov)]
    if json.loads(json.dumps(mov)) != mov:
        erros.append("movimento não faz ida e volta pelo JSON")

    # validação reprova o que deve
    ruins = [dict(mov, uuid="x"), dict(mov, versao=2), dict(mov, fps="997"),
             dict(mov, faixas=mov["faixas"] + [{"id": "asa.bater", "chaves": [[0, 0, "linear", "livre", [0, 0], [0, 0]]]}]),
             dict(mov, faixas=[{"id": "boca.abrir", "chaves": [[0, 1.5, "linear", "livre", [0, 0], [0, 0]]]}]),
             dict(mov, faixas=[{"id": "boca.abrir", "chaves": [[10, 0.5, "linear", "livre", [0, 0], [0, 0]],
                                                              [5, 0.5, "linear", "livre", [0, 0], [0, 0]]]}]),
             dict(mov, camada={"modo": "multiplicar", "peso": 1})]
    for k, r in enumerate(ruins):
        if not validar(r):
            erros.append(f"validar deveria reprovar o caso ruim {k}")

    # mapeamento
    ma, av_a = mapear(MODELO_A)
    mb, av_b = mapear(MODELO_B)
    esperado_a = {"cabeca.angulo_x", "cabeca.angulo_y", "cabeca.angulo_z", "olho_esq.abrir", "olho_dir.abrir",
                  "boca.abrir", "respiracao", "corpo.angulo_x", "sobrancelha.altura"}
    esperado_b = {"cabeca.angulo_x", "cabeca.angulo_y", "cabeca.angulo_z", "olho_esq.abrir", "olho_dir.abrir",
                  "boca.abrir", "respiracao"}
    if set(ma) != esperado_a:
        erros.append(f"modelo A ligou {sorted(set(ma) ^ esperado_a)} errado")
    if set(mb) != esperado_b:
        erros.append(f"modelo B ligou {sorted(set(mb) ^ esperado_b)} errado")
    if mb.get("cabeca.angulo_y", {}).get("eixo") != 1:
        erros.append("Head:: Yaw-Pitch: o aceno é o eixo 1")
    conf, av = mapear(MODELO_A + [{"nome": "Angle X", "faixas": [[-30, 30]]}])
    if "cabeca.angulo_x" in conf or not any("candidatos" in a for a in av):
        erros.append("dois candidatos deveriam não ligar nada e avisar")
    conf, _ = mapear(MODELO_A + [{"nome": "Angle X", "faixas": [[-30, 30]]}], fixo={"cabeca.angulo_x": ("Angle X", 0)})
    if conf.get("cabeca.angulo_x", {}).get("parametro") != "Angle X":
        erros.append("escolha fixa deveria vencer o nome")

    # normalizar/desnormalizar ida e volta
    for mapa in (ma, mb):
        for i, lig in mapa.items():
            lo, hi = faixa_valida(i)
            for v in (lo, (lo + hi) / 2, hi, lo + 0.3 * (hi - lo)):
                if abs(normalizar(i, desnormalizar(i, v, lig), lig) - v) > 1e-12:
                    erros.append(f"{i}: ida e volta da normalização falhou em {v}")
                    break

    # AN08: movimento do modelo A roda no B; o que falta é listado e ignorado
    tr_a, faltam_a = aplicar(mov, ma)
    ext, fora = extrair("de volta", fps, 60, tr_a, ma)
    if faltam_a or fora or validar(ext):
        erros.append(f"A: faltou {faltam_a}, fora {fora}, inválido {validar(ext)}")
    tr_b, faltam_b = aplicar(ext, mb)
    if faltam_b != ["corpo.angulo_x"]:
        erros.append(f"B deveria só listar corpo.angulo_x como faltando, listou {faltam_b}")
    pior = 0.0
    for i in esperado_b & {f["id"] for f in mov["faixas"]}:
        lig = mb[i]
        cb = tr_b[(lig["parametro"], lig["eixo"])]
        co = curvas(mov)[i]
        for q in range(0, 61):
            pior = max(pior, abs(normalizar(i, g3.avaliar(cb, q * tq), lig) - g3.avaliar(co, q * tq)))
    if pior > 0.02:
        erros.append(f"A → B: valor normalizado difere em {pior:.4f}")
    if g3.avaliar(tr_b[("Boca abrir", 0)], 30 * tq) > 0.25:
        erros.append("boca invertida no B deveria fechar quando o movimento abre")

    # AN03: transição de 0,25 s sem saltos; trecho constante troca no meio
    base = {"cabeca.angulo_x": 0.2}
    cam = mov["camada"]
    cs = curvas(mov)
    passo = 1 / 240
    ultimo, maior = None, 0.0
    for n in range(int(0.5 / passo)):
        t = n * passo
        wt = peso_transicao(t)
        v = misturar("cabeca.angulo_x", base["cabeca.angulo_x"],
                     [(cam, g3.avaliar(cs["cabeca.angulo_x"], t * g1.TIQUES), wt, False)])
        if ultimo is not None:
            maior = max(maior, abs(v - ultimo))
        ultimo = v
    if maior > 0.02:
        erros.append(f"transição com salto de {maior:.4f} por passo de 1/240 s")
    olho = [misturar("olho_esq.abrir", 1.0, [(cam, 0.0, peso_transicao(t), True)]) for t in (0.05, 0.12, 0.13, 0.2)]
    if olho != [1.0, 1.0, 0.0, 0.0]:
        erros.append(f"trecho constante deveria trocar no meio da transição, deu {olho}")
    soma = misturar("cabeca.angulo_x", 0.5, [({"modo": "somar", "peso": 0.5}, 0.4, 1.0, False)])
    if abs(soma - 0.7) > 1e-12:
        erros.append("somar com peso 0,5 deveria dar 0,5 + 0,2")
    if misturar("cabeca.angulo_x", 0.9, [({"modo": "somar", "peso": 1.0}, 0.9, 1.0, False)]) != 1.0:
        erros.append("somar deveria prender na faixa")

    # busca
    outro = novo("Respirar calmo", fps, 90, {"respiracao": g3.Curva([g3.Chave(0, 0.0), g3.Chave(45 * tq, 1.0), g3.Chave(90 * tq, 0.0)])},
                 etiquetas=["parado"], descricao="respiração lenta")
    lado = novo("Olhar de lado", fps, 30, {"olhos.olhar_x": g3.Curva([g3.Chave(0, 0.0), g3.Chave(30 * tq, 1.0)])},
                etiquetas=["olhos"])
    bib = [mov, outro, lado]
    if [x[0] for x in buscar(bib, "acen")] != ["Piscar e acenar"]:
        erros.append("busca por prefixo do nome")
    if [x[0] for x in buscar(bib, "respiracao")] != ["Respirar calmo"]:
        erros.append("busca sem acento na descrição")
    if [x[0] for x in buscar(bib, "", etiquetas=["Cabeça"])] != ["Piscar e acenar"]:
        erros.append("filtro por etiqueta")
    r = buscar(bib, "", mapa=mb, cobertura_min=0.5)
    if [(x[0], round(x[2], 3)) for x in r] != [("Respirar calmo", 1.0), ("Piscar e acenar", 0.833)]:
        erros.append(f"cobertura no modelo B: {r}")
    if arquivo("Piscar e Acenar!") != "anim/piscar-e-acenar.ivtmov.json":
        erros.append(f"arquivo: {arquivo('Piscar e Acenar!')}")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"g04": "ok" if not erros else "falhou", "catalogo": len(CATALOGO), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
