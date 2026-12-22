#!/usr/bin/env python3
"""H03 (rascunho): validar estrutura — referências, ciclos, valores inválidos e texturas.

Valida o JSON do puppet (o mesmo do `.inp`/`.inx`, lido por `tools/inx_inspect.py`) e as texturas,
antes de abrir no editor e antes de salvar. Cada problema tem código, gravidade, onde e o porquê,
tirado do que o SDK do Inochi2D 0.8.7 faz com ele:

Referências (o SDK **descarta calado** ao carregar, e o próximo salvar perde o dado):
- R01 uuid repetido: `puppet.find` devolve o primeiro; ligações e máscaras vão para o nó errado.
- R02 ligação de parâmetro para nó que não existe (`Parameter.finalize` descarta).
- R03 máscara com fonte que não existe ou não é desenhável (`Part.finalize` descarta).
- R04 trilha de animação para parâmetro que não existe, ou eixo Y num parâmetro 1D.
- R05 física (SimplePhysics) que escreve num parâmetro que não existe: o nó não faz nada.
- R06 máscara que aponta para o próprio nó (não recorta nada).

Ciclos:
- C01 laço de realimentação: um nó de física escreve num parâmetro que move (transform) o
  próprio nó de física ou um ancestral dele; a âncora anda com a saída, um quadro atrás.

Valores:
- V01 número que não é finito (NaN, infinito) em qualquer campo.
- V02 pontos de eixo fora de ordem ou repetidos: `findOffset` divide por (p[i+1] − p[i]) → NaN.
- V03 min ≥ max, ou padrão fora da faixa.
- V04 grade de valores ou `isSet` com forma diferente dos pontos de eixo (índice fora).
- V05 deformação com número de vértices diferente da malha do nó.
- V06 opacidade ou limiar de máscara fora de 0..1; escala 0.
- V07 alvo de ligação desconhecido para o tipo do nó.
- V08 malha que quebra o desenho: índice fora da lista ou contagem de índices que não fecha
  triângulos (C06).
- V09 malha com dobra, sobreposição, aresta de 3 triângulos ou triângulo degenerado (C06). Aviso:
  o editor desenha normal (a Aka, modelo oficial, tem uma no cabelo), mas a deformação pode rasgar.

Texturas:
- T01 índice de textura fora da lista (o renderizador lê fora).
- T02 parte sem textura de cor (fica invisível).
- T03 textura que ninguém usa (peso à toa).
- T04 textura ilegível, de tamanho 0 ou codificação desconhecida; maior que 16384 px (aviso).
- T05 UV muito fora de 0..1 (mais de `UV_FOLGA`). Um pouco fora é normal: a malha automática passa da
  borda da imagem e o SDK desenha essa parte transparente (textura em ClampToBorder com borda 0).

Uso: python tools/h03_estrutura.py [arquivo.inx ...]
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
import c06_malha as c6  # noqa: E402
import inx_inspect as ii  # noqa: E402
import q01_fixtures as q1  # noqa: E402

LACUNAS = ROOT / "docs/h03/lacunas.json"
NO_TEXTURE = ii.NO_TEXTURE
DESENHAVEIS = {"Part", "AnimatedPart", "MeshGroup", "Composite"}
ALVOS = {"zSort", "transform.t.x", "transform.t.y", "transform.t.z", "transform.r.x", "transform.r.y", "transform.r.z",
         "transform.s.x", "transform.s.y"}
ALVOS_DESENHAVEL = {"deform", "opacity", "alphaThreshold", "tint.r", "tint.g", "tint.b", "screenTint.r", "screenTint.g",
                    "screenTint.b", "emissionStrength"}
TEX_MAX = 16384
UV_FOLGA = 0.25
MALHA_FATAL = {"contagem_indices", "indice_fora"}
ERRO, AVISO = "erro", "aviso"


def _no(p: dict, codigo: str, grav: str, onde: str, msg: str):
    p.append({"codigo": codigo, "gravidade": grav, "onde": onde, "msg": msg})


def _nos(raiz: dict):
    """(nó, caminho de ancestrais) em profundidade."""
    pilha = [(raiz, [])]
    while pilha:
        n, anc = pilha.pop()
        yield n, anc
        for f in reversed(n.get("children") or []):
            pilha.append((f, anc + [n]))


_CACHE_MALHA: dict = {}


def _validar_malha(pts, idx) -> dict:
    """c06.validar por conteúdo: a H05/H06 validam o modelo de novo a cada sugestão, e as malhas
    quase nunca mudam entre uma e outra (na Aka eram 47 × 76 malhas)."""
    ch = (tuple(pts), tuple(idx))
    r = _CACHE_MALHA.get(ch)
    if r is None:
        if len(_CACHE_MALHA) > 2000:
            _CACHE_MALHA.clear()
        r = _CACHE_MALHA[ch] = c6.validar(pts, idx)
    return r


def _nao_finitos(o, caminho="") -> list[str]:
    out = []
    if isinstance(o, float):
        if not math.isfinite(o):
            out.append(caminho)
    elif isinstance(o, dict):
        for k, v in o.items():
            if k != "children":
                out += _nao_finitos(v, f"{caminho}.{k}" if caminho else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out += _nao_finitos(v, f"{caminho}[{i}]")
    return out


def validar(puppet: dict, texturas: list[dict] | None = None) -> list[dict]:
    """texturas: [{"slot", "encoding", "bytes", "width", "height"}] (as de inx_inspect)."""
    p: list[dict] = []
    texturas = texturas or []
    raiz = puppet.get("nodes") or {}
    nos = list(_nos(raiz)) if raiz else []
    por_uuid: dict = {}
    for n, anc in nos:
        u = n.get("uuid")
        if u in por_uuid:
            _no(p, "R01", ERRO, n.get("name", "?"), f"uuid {u} repetido (também em '{por_uuid[u][0].get('name')}')")
        else:
            por_uuid[u] = (n, anc)
        for campo in _nao_finitos(n):
            _no(p, "V01", ERRO, n.get("name", "?"), f"{campo} não é número finito")
        tipo = n.get("type", "Node")
        t = n.get("transform") or {}
        if any(s == 0 for s in (t.get("scale") or [])):
            _no(p, "V06", AVISO, n.get("name", "?"), "escala 0: o nó some")
        for campo in ("opacity", "mask_threshold"):
            v = n.get(campo)
            if isinstance(v, (int, float)) and math.isfinite(v) and not 0 <= v <= 1:
                _no(p, "V06", AVISO, n.get("name", "?"), f"{campo} = {v} fora de 0..1")
        mesh = n.get("mesh")
        if isinstance(mesh, dict) and tipo in ("Part", "AnimatedPart", "MeshGroup"):
            vs = mesh.get("verts") or []
            pts = [(vs[k], vs[k + 1]) for k in range(0, len(vs) - 1, 2)]
            r = _validar_malha(pts, list(mesh.get("indices") or []))
            if not r["valida"]:
                fatais = sorted(set(r["erros"]) & MALHA_FATAL)
                if fatais:
                    _no(p, "V08", ERRO, n.get("name", "?"), f"malha que quebra o desenho: {fatais}")
                else:
                    _no(p, "V09", AVISO, n.get("name", "?"), f"malha com {sorted(r['erros'])}: desenha, mas a "
                                                             "deformação pode rasgar")
            uvs = mesh.get("uvs") or []
            # só a parte com textura usa a UV (num MeshGroup ela não é lida)
            if tipo in ("Part", "AnimatedPart") and any(
                    isinstance(x, (int, float)) and math.isfinite(x) and not -UV_FOLGA <= x <= 1 + UV_FOLGA for x in uvs):
                _no(p, "T05", AVISO, n.get("name", "?"), f"UV mais de {UV_FOLGA:.0%} fora de 0..1 (malha muito maior "
                                                         "que a imagem?)")
        if tipo in ("Part", "AnimatedPart"):
            slots = n.get("textures") or []
            if not slots or slots[0] == NO_TEXTURE:
                _no(p, "T02", AVISO, n.get("name", "?"), "parte sem textura de cor: fica invisível")
            for s in slots:
                if isinstance(s, int) and s != NO_TEXTURE and not 0 <= s < len(texturas):
                    _no(p, "T01", ERRO, n.get("name", "?"), f"textura {s} não existe (há {len(texturas)})")
    # máscaras
    for n, _ in nos:
        for m in n.get("masks") or []:
            src = m.get("source")
            alvo = por_uuid.get(src)
            if alvo is None:
                _no(p, "R03", ERRO, n.get("name", "?"), f"máscara com fonte {src} que não existe: o SDK descarta ao abrir")
            elif alvo[0].get("type", "Node") not in DESENHAVEIS:
                _no(p, "R03", ERRO, n.get("name", "?"), f"máscara com fonte '{alvo[0].get('name')}' que não é desenhável")
            elif src == n.get("uuid"):
                _no(p, "R06", AVISO, n.get("name", "?"), "máscara do próprio nó não recorta nada")
    # parâmetros
    params = puppet.get("param") or []
    por_param = {}
    for prm in params:
        nome = str(prm.get("name", "?")).replace("\0", "")
        if prm.get("uuid") in por_param:
            _no(p, "R01", ERRO, nome, f"uuid de parâmetro {prm.get('uuid')} repetido")
        por_param[prm.get("uuid")] = prm
        for campo in _nao_finitos({k: v for k, v in prm.items() if k != "bindings"}):
            _no(p, "V01", ERRO, nome, f"{campo} não é número finito")
        eixos = 2 if prm.get("is_vec2") else 1
        ap = prm.get("axis_points") or [[0, 1], [0]]
        mn, mx, df = prm.get("min") or [0, 0], prm.get("max") or [1, 1], prm.get("defaults") or [0, 0]
        for e in range(eixos):
            pts = ap[e] if e < len(ap) else []
            if len(pts) < 2 or any(b <= a for a, b in zip(pts, pts[1:])) or pts[0] != 0 or pts[-1] != 1:
                _no(p, "V02", ERRO, nome, f"pontos do eixo {e} {pts}: precisam ir de 0 a 1 em ordem, sem repetir")
            if not mn[e] < mx[e]:
                _no(p, "V03", ERRO, nome, f"eixo {e}: min {mn[e]} ≥ max {mx[e]}")
            elif not mn[e] <= df[e] <= mx[e]:
                _no(p, "V03", AVISO, nome, f"eixo {e}: padrão {df[e]} fora de [{mn[e]}, {mx[e]}]")
        forma = (len(ap[0]) if ap else 0, len(ap[1]) if eixos == 2 and len(ap) > 1 else 1)
        for b in prm.get("bindings") or []:
            alvo = por_uuid.get(b.get("node"))
            onde = f"{nome} → {b.get('param_name')}"
            if alvo is None:
                _no(p, "R02", ERRO, onde, f"ligação para o nó {b.get('node')}, que não existe: o SDK descarta ao abrir")
                continue
            tipo = alvo[0].get("type", "Node")
            pn = b.get("param_name")
            if pn not in ALVOS and not (tipo in DESENHAVEIS and pn in ALVOS_DESENHAVEL):
                _no(p, "V07", AVISO, onde, f"alvo '{pn}' desconhecido para nó {tipo}")
            vals, iss = b.get("values") or [], b.get("isSet") or []
            if len(vals) != forma[0] or any(len(c) != forma[1] for c in vals) or \
                    len(iss) != forma[0] or any(len(c) != forma[1] for c in iss):
                _no(p, "V04", ERRO, onde, f"grade de valores não é {forma[0]}×{forma[1]} como os pontos de eixo")
                continue
            for campo in _nao_finitos(vals):
                _no(p, "V01", ERRO, onde, f"valor {campo} não é número finito")
                break
            if pn == "deform":
                nv = len((alvo[0].get("mesh") or {}).get("verts") or []) // 2
                ruins = {len(c) for linha in vals for c in linha if isinstance(c, list) and c} - {nv}
                if ruins:
                    _no(p, "V05", ERRO, onde, f"deformação com {sorted(ruins)} vértices; a malha tem {nv}")
    # animações
    anims = puppet.get("animations") or {}
    for nome_a, a in anims.items():
        for k, lane in enumerate(a.get("lanes") or []):
            prm = por_param.get(lane.get("uuid"))
            onde = f"animação {nome_a}, trilha {k}"
            if prm is None:
                _no(p, "R04", ERRO, onde, f"parâmetro {lane.get('uuid')} não existe")
            elif lane.get("target", 0) == 1 and not prm.get("is_vec2"):
                _no(p, "R04", ERRO, onde, f"eixo Y no parâmetro 1D '{prm.get('name')}'")
    # física: referência e laço de realimentação
    for n, anc in nos:
        if n.get("type") != "SimplePhysics":
            continue
        prm = por_param.get(n.get("param"))
        if prm is None:
            _no(p, "R05", AVISO, n.get("name", "?"), f"física escreve no parâmetro {n.get('param')}, que não existe")
            continue
        cadeia = {x.get("uuid") for x in anc} | {n.get("uuid")}
        for b in prm.get("bindings") or []:
            if b.get("node") in cadeia and str(b.get("param_name", "")).startswith("transform."):
                movido = por_uuid[b["node"]][0].get("name")
                _no(p, "C01", ERRO, n.get("name", "?"),
                    f"laço: a física escreve em '{prm.get('name')}', que move '{movido}' ({b['param_name']}), "
                    "ancestral do próprio nó de física")
    # texturas
    usadas = {s for n, _ in nos for s in (n.get("textures") or []) if isinstance(s, int) and s != NO_TEXTURE}
    for t in texturas:
        s = t.get("slot")
        if t.get("encoding", "").startswith("desconhecida") or not t.get("bytes") or not t.get("width") or not t.get("height"):
            _no(p, "T04", ERRO, f"textura {s}", f"ilegível, vazia ou de codificação desconhecida ({t.get('encoding')})")
        elif max(t["width"], t["height"]) > TEX_MAX:
            _no(p, "T04", AVISO, f"textura {s}", f"{t['width']}×{t['height']} passa de {TEX_MAX} px; placas comuns não carregam")
        if s not in usadas:
            _no(p, "T03", AVISO, f"textura {s}", f"ninguém usa ({t.get('bytes', 0)} bytes à toa)")
    return p


def resumo(problemas: list[dict]) -> dict:
    out = {"erros": sum(x["gravidade"] == ERRO for x in problemas),
           "avisos": sum(x["gravidade"] == AVISO for x in problemas)}
    out["codigos"] = sorted({x["codigo"] for x in problemas})
    return out


def ler_puppet(dados: bytes) -> tuple[dict, list[dict]]:
    """o JSON do boneco e as texturas (de inx_inspect), sem os limites do corpus sintético da Q01
    (64 KB por textura), que derrubavam a H04–H06 nos modelos reais."""
    rel = ii.inspect(dados)
    leitor = ii.Reader(dados)
    leitor.take(8, "mágicos")
    return json.loads(leitor.take(leitor.u32("json"), "json").decode("utf-8")), rel["texture_slots"]


def validar_arquivo(dados: bytes) -> list[dict]:
    try:
        rel = ii.inspect(dados)
    except ii.InxError as e:
        return [{"codigo": "A01", "gravidade": ERRO, "onde": "arquivo", "msg": str(e)}]
    leitor = ii.Reader(dados)
    leitor.take(8, "mágicos")
    puppet = json.loads(leitor.take(leitor.u32("json"), "json").decode("utf-8"))
    return validar(puppet, rel["texture_slots"])


# ---------------------------------------------------------------- conferência

def _texturas(n: int) -> list[dict]:
    return [{"slot": i, "encoding": "TGA", "bytes": 100, "width": 64, "height": 64} for i in range(n)]


def _modelo():
    m, tex = q1.make_model("h03", 12, 0.4)
    return m, _texturas(len(tex))


def _partes(m):
    return [n for n, _ in _nos(m["nodes"]) if n.get("type") == "Part"]


def mutacoes():
    """(nome, código esperado, função que estraga uma cópia do modelo)."""
    def uuid_rep(m, t):
        _partes(m)[1]["uuid"] = _partes(m)[0]["uuid"]

    def lig_sem_no(m, t):
        m["param"][0]["bindings"][0]["node"] = 987654

    def mascara_sem_fonte(m, t):
        _partes(m)[2]["masks"] = [{"source": 555, "mode": "Mask"}]

    def mascara_grupo(m, t):
        _partes(m)[2]["masks"] = [{"source": 10, "mode": "Mask"}]  # grupo 'Corpo' (Node)

    def mascara_propria(m, t):
        pt = _partes(m)[2]
        pt["masks"] = [{"source": pt["uuid"], "mode": "Mask"}]

    def anim_sem_param(m, t):
        m["animations"] = {"a": {"lanes": [{"uuid": 4242, "target": 0, "keyframes": []}]}}

    def anim_eixo_y(m, t):
        m["animations"] = {"a": {"lanes": [{"uuid": m["param"][0]["uuid"], "target": 1, "keyframes": []}]}}

    def fisica_sem_param(m, t):
        m["nodes"]["children"][0]["children"].append({"uuid": 7001, "name": "fisica", "type": "SimplePhysics",
                                                      "param": 999, "children": []})

    def laco(m, t):
        grupo = m["nodes"]["children"][2]  # Cabelo
        grupo["children"].append({"uuid": 7002, "name": "fisica cabelo", "type": "SimplePhysics",
                                  "param": m["param"][0]["uuid"], "children": []})
        m["param"][0]["bindings"].append({"node": grupo["uuid"], "param_name": "transform.t.x",
                                          "values": [[0], [0], [0]], "isSet": [[True]] * 3, "interpolate_mode": "Linear"})

    def nan(m, t):
        _partes(m)[0]["transform"]["trans"][0] = float("nan")

    def eixo_repetido(m, t):
        m["param"][0]["axis_points"][0] = [0, 0, 1]

    def min_max(m, t):
        m["param"][1]["min"] = [1, -1]

    def grade(m, t):
        m["param"][0]["bindings"][0]["values"] = [[1], [2]]

    def deform(m, t):
        pt = _partes(m)[0]
        m["param"][0]["bindings"].append({"node": pt["uuid"], "param_name": "deform",
                                          "values": [[[[0, 0]] * 3]] * 3, "isSet": [[True]] * 3,
                                          "interpolate_mode": "Linear"})

    def opacidade(m, t):
        _partes(m)[0]["opacity"] = 1.7

    def alvo(m, t):
        m["param"][0]["bindings"][0]["param_name"] = "transform.q.z"

    def malha(m, t):
        _partes(m)[0]["mesh"]["indices"][0] = 99

    def tex_fora(m, t):
        _partes(m)[0]["textures"][0] = 50

    def sem_tex(m, t):
        _partes(m)[0]["textures"][0] = NO_TEXTURE

    def tex_orfa(m, t):
        t.append({"slot": len(t), "encoding": "TGA", "bytes": 100, "width": 8, "height": 8})

    def tex_ruim(m, t):
        t[0]["encoding"] = "desconhecida(9)"

    def tex_grande(m, t):
        t[0]["width"] = 20000

    def uv(m, t):
        _partes(m)[0]["mesh"]["uvs"][0] = 1.5

    def escala(m, t):
        _partes(m)[0]["transform"]["scale"] = [0, 1]

    return [("uuid repetido", "R01", uuid_rep), ("ligação sem nó", "R02", lig_sem_no),
            ("máscara sem fonte", "R03", mascara_sem_fonte), ("máscara de grupo", "R03", mascara_grupo),
            ("máscara própria", "R06", mascara_propria), ("animação sem parâmetro", "R04", anim_sem_param),
            ("animação eixo Y em 1D", "R04", anim_eixo_y), ("física sem parâmetro", "R05", fisica_sem_param),
            ("laço de física", "C01", laco), ("NaN", "V01", nan), ("eixo repetido", "V02", eixo_repetido),
            ("min ≥ max", "V03", min_max), ("grade errada", "V04", grade), ("deformação errada", "V05", deform),
            ("opacidade", "V06", opacidade), ("escala 0", "V06", escala), ("alvo desconhecido", "V07", alvo),
            ("malha", "V08", malha), ("textura fora", "T01", tex_fora), ("sem textura", "T02", sem_tex),
            ("textura órfã", "T03", tex_orfa), ("textura ilegível", "T04", tex_ruim),
            ("textura enorme", "T04", tex_grande), ("UV fora", "T05", uv)]


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    # modelos limpos da Q01 passam sem problema
    for ident in ("simples", "medio", "assimetrico_a"):
        m, tex = q1.make_model(ident, 15, 0.35)
        dados = q1.pack_model(m, tex)
        probs = validar_arquivo(dados)
        if probs:
            erros.append(f"modelo limpo da Q01 '{ident}' acusou {resumo(probs)}: {probs[:2]}")
    # cada estrago é achado, com o código certo, e só ele
    for nome, codigo, estraga in mutacoes():
        m, tex = _modelo()
        m, tex = copy.deepcopy(m), copy.deepcopy(tex)
        estraga(m, tex)
        probs = validar(m, tex)
        cods = {x["codigo"] for x in probs}
        if codigo not in cods:
            erros.append(f"{nome}: não achou {codigo} (achou {sorted(cods)})")
        extras = cods - {codigo} - ({"T03"} if codigo in ("T01", "T02") else set())
        if extras:
            erros.append(f"{nome}: acusou também {sorted(extras)}")
    # arquivo truncado vira A01, sem exceção
    m, tex = q1.make_model("trunc", 5, 0.4)
    dados = q1.pack_model(m, tex)
    if [x["codigo"] for x in validar_arquivo(dados[: len(dados) // 2])] != ["A01"]:
        erros.append("arquivo truncado deveria dar A01")
    return erros


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args:
        falhou = False
        for a in args:
            probs = validar_arquivo(Path(a).read_bytes())
            print(json.dumps({"arquivo": a, **resumo(probs), "problemas": probs}, ensure_ascii=True))  # o console do Windows não é UTF-8
            falhou |= any(x["gravidade"] == ERRO for x in probs)
        return 1 if falhou else 0
    erros = conferir()
    print(json.dumps({"h03": "ok" if not erros else "falhou", "mutacoes": len(mutacoes()), "erros": erros},
                     ensure_ascii=True))  # o console do Windows não é UTF-8
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
