#!/usr/bin/env python3
"""H02 (rascunho): gerador de parâmetros — assistente com prévia e prevenção de duplicidade.

Entrada: as camadas do modelo (caminho, centro x, largura do documento) e os parâmetros que ele
já tem (com a seção EXT da H01, se houver). Saída, em dois passos:

1. `planejar` monta a **prévia**: cada camada passa pela D01 (papel, lado, confiança); os papéis
   pedem ids do catálogo da H01; para cada id, o plano diz **criar**, **ligar** (um parâmetro
   que já existe e ainda não tem id), **já existe** (já ligado) ou **pular** (nenhuma camada
   pede). Cada linha traz o motivo, as camadas que pediram e as sugestões de deformação inicial,
   todas marcadas "revisar" (R04: chaves iniciais sempre revisáveis). Camada de confiança baixa
   não cria nada sozinha: entra em "confirmar".
2. `aplicar(plano, escolhidos)` faz só as linhas escolhidas, numa **ação só** (desfazer volta tudo),
   e devolve os parâmetros novos e a seção EXT.

Prevenção de duplicidade:
- id já ligado (pela EXT ou pelo nome) nunca gera parâmetro novo;
- nome novo que já exista no modelo (com ou sem o NUL do editor) ganha sufixo " 2", " 3"… e aviso;
- par 2D (cabeça giro/aceno, olhar): se um dos dois já existe como 1D, o outro é criado em 1D,
  sem 2D repetindo eixo;
- rodar o assistente de novo depois de aplicar dá um plano sem nada a criar (idempotente).

Uso: python tools/h02_gerador.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import d01_associar as d01  # noqa: E402
import g04_movimentos as g4  # noqa: E402
import h01_catalogo as h1  # noqa: E402

LACUNAS = ROOT / "docs/h02/lacunas.json"

# sugestão de deformação inicial por id (o que o assistente propõe; a pessoa revisa)
SUGESTOES = {
    "cabeca.angulo_x": "deslocar no X as partes do rosto pelo giro; cabelo de trás no sentido oposto",
    "cabeca.angulo_y": "deslocar no Y as partes do rosto; achatar levemente o queixo no aceno",
    "cabeca.angulo_z": "girar a cabeça inteira em torno do pescoço",
    "corpo.angulo_x": "deslocar tronco e braços no X; pescoço acompanha pela metade",
    "corpo.angulo_y": "deslocar tronco no Y",
    "corpo.angulo_z": "girar o tronco em torno da cintura",
    "olhos.olhar_x": "deslocar íris no X dentro do branco do olho",
    "olhos.olhar_y": "deslocar íris no Y dentro do branco do olho",
    "olho_esq.abrir": "fechar: pálpebra desce e cílio acompanha; íris e branco somem por máscara",
    "olho_dir.abrir": "fechar: pálpebra desce e cílio acompanha; íris e branco somem por máscara",
    "olho.sorriso": "curvar a pálpebra de baixo para cima",
    "sobrancelha.altura": "deslocar as sobrancelhas no Y",
    "sobrancelha.forma": "girar as sobrancelhas (bravo/triste)",
    "boca.abrir": "abrir: lábio de baixo desce, dentes e língua aparecem",
    "boca.forma": "cantos da boca sobem (sorriso) ou descem",
    "bochecha.rubor": "opacidade do rubor de 0 a 1",
    "respiracao": "subir ombros e tronco 1–2% e alargar o peito",
    "fisica.cabelo": "nó de física (F02) nas mechas, não um parâmetro manual",
}
PARES = [tuple(p["ids"]) for p in h1.carregar()["pares_2d"] if p["ids"] != ["boca.forma", "boca.abrir"]]
NAO_GERA = {"fisica.cabelo"}  # vem da física (F), não do assistente


def _ids_pedidos(camadas: list[dict]) -> tuple[dict, list]:
    """{id: [camadas]} e a lista de camadas a confirmar."""
    pedidos: dict[str, list] = {}
    confirmar = []
    for c in camadas:
        a = d01.associar(c["caminho"], c.get("centro_x"), c.get("largura"))
        if a["confianca"] == "baixa":
            confirmar.append({"camada": c["caminho"], "motivos": a["motivos"], "papel": a["papel"]})
            continue
        for i in a["parametros"]:
            for x in g4.SINONIMOS_D01.get(i, (i,)):
                if x in ("olho_esq.abrir", "olho_dir.abrir") and a["lado"]:
                    if not x.startswith(f"olho_{a['lado']}"):
                        continue
                pedidos.setdefault(x, []).append(c["caminho"])
    return pedidos, confirmar


def planejar(camadas: list[dict], parametros: list[dict], ext: bytes | None = None,
             convencao: str = "pt", usar_2d: bool = True) -> dict:
    mapa, _, avisos = h1.resolver(parametros, ext)
    pedidos, confirmar = _ids_pedidos(camadas)
    ligados_pela_ext = {i for i in mapa}
    linhas = []
    feitos = set()
    # pares 2D primeiro
    for par in PARES if usar_2d else []:
        if all(i in pedidos for i in par) and not any(i in mapa for i in par):
            linhas.append({"acao": "criar", "ids": list(par), "motivo": "pedido pelas camadas (par 2D)",
                           "camadas": sorted({c for i in par for c in pedidos[i]}),
                           "sugestoes": {i: SUGESTOES[i] for i in par}, "revisar": True})
            feitos |= set(par)
    for i in g4.CATALOGO:
        if i in feitos:
            continue
        if i in mapa:
            lig = mapa[i]
            linhas.append({"acao": "ja_existe", "ids": [i], "parametro": lig["parametro"], "eixo": lig["eixo"],
                           "motivo": "já ligado ao catálogo"})
            continue
        if i not in pedidos or i in NAO_GERA:
            linhas.append({"acao": "pular", "ids": [i], "motivo": "nenhuma camada pede" if i not in pedidos
                           else "vem da física (F02), não do assistente"})
            continue
        linhas.append({"acao": "criar", "ids": [i], "motivo": "pedido pelas camadas", "camadas": sorted(pedidos[i]),
                       "sugestoes": {i: SUGESTOES[i]}, "revisar": True})
    # nomes: sem repetir os que existem (com ou sem NUL), nem entre os novos
    existentes = {p["nome"].replace("\0", "") for p in parametros}
    for k, ln in enumerate(linhas):
        if ln["acao"] != "criar":
            continue
        novo = h1.criar(tuple(ln["ids"]), convencao)
        nome, n = novo["nome"], 2
        while nome in existentes:
            nome = f"{novo['nome']} {n}"
            n += 1
        if nome != novo["nome"]:
            ln["aviso"] = f"já existe um parâmetro '{novo['nome']}' sem id do catálogo; o novo vira '{nome}' (ou ligue o existente)"
        novo["nome"] = nome
        existentes.add(nome)
        ln["parametro_novo"] = novo
        ln["id_linha"] = k
    return {"linhas": linhas, "confirmar": confirmar, "avisos": avisos,
            "resumo": {a: sum(1 for x in linhas if x["acao"] == a) for a in ("criar", "ja_existe", "pular")}}


def aplicar(plano: dict, parametros: list[dict], ext: bytes | None, escolhidos: set | None = None,
            historico: list | None = None) -> tuple[list, bytes]:
    """Aplica as linhas 'criar' escolhidas (todas, se None). Uma ação no histórico."""
    antes = (copy.deepcopy(parametros), ext)
    novos = list(copy.deepcopy(parametros))
    ligs, _ = h1.ler_ext(ext)
    ligs = dict(ligs)
    # quem já estava ligado pelo nome passa a ter o id gravado (não depende mais do nome)
    mapa, _, _ = h1.resolver(parametros, ext)
    for u, ids in h1.ligar(parametros, mapa).items():
        ligs.setdefault(u, ids)
    for ln in plano["linhas"]:
        if ln["acao"] != "criar" or (escolhidos is not None and ln["id_linha"] not in escolhidos):
            continue
        p = copy.deepcopy(ln["parametro_novo"])
        novos.append(p)
        ligs[p["uuid"]] = list(ln["ids"])
    depois = (novos, h1.gravar_ext(ligs))
    if historico is not None and depois[0] != antes[0]:
        historico.append({"nome": "gerar parâmetros", "antes": antes, "depois": depois})
    return depois


# ---------------------------------------------------------------- conferência

CAMADAS = [
    {"caminho": "Cabeca/rosto", "centro_x": 500, "largura": 1000},
    {"caminho": "Cabeca/nariz", "centro_x": 500, "largura": 1000},
    {"caminho": "Cabeca/olho esq/palpebra", "centro_x": 600, "largura": 1000},
    {"caminho": "Cabeca/olho dir/palpebra", "centro_x": 400, "largura": 1000},
    {"caminho": "Cabeca/iris_L", "centro_x": 600, "largura": 1000},
    {"caminho": "Cabeca/boca", "centro_x": 500, "largura": 1000},
    {"caminho": "Cabeca/sobrancelha esq", "centro_x": 600, "largura": 1000},
    {"caminho": "Corpo/tronco", "centro_x": 500, "largura": 1000},
    {"caminho": "Corpo/roupa", "centro_x": 500, "largura": 1000},
    {"caminho": "Cabelo/franja", "centro_x": 500, "largura": 1000},
    {"caminho": "xyz123", "centro_x": 500, "largura": 1000},
]


def conferir() -> list[str]:
    erros = []
    import b05_desfazer as b5
    erros += b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8")))

    # 1) modelo vazio: o plano cria o que as camadas pedem, sem duplicar, e confirma o que não sabe
    plano = planejar(CAMADAS, [])
    criar = [tuple(l["ids"]) for l in plano["linhas"] if l["acao"] == "criar"]
    ids_criados = [i for c in criar for i in c]
    if len(ids_criados) != len(set(ids_criados)):
        erros.append("plano cria o mesmo id duas vezes")
    for esperado in ("cabeca.angulo_x", "cabeca.angulo_z", "olho_esq.abrir", "olho_dir.abrir", "boca.abrir",
                     "corpo.angulo_x", "respiracao", "sobrancelha.altura"):
        if esperado not in ids_criados:
            erros.append(f"plano não cria {esperado}")
    if "fisica.cabelo" in ids_criados:
        erros.append("cabelo vem da física, não do assistente")
    if ("cabeca.angulo_x", "cabeca.angulo_y") not in criar:
        erros.append("cabeça giro/aceno deveria sair como par 2D")
    if not any(c["camada"] == "xyz123" for c in plano["confirmar"]):
        erros.append("camada sem papel deveria ir para confirmar")
    if any(l["acao"] == "criar" and not l.get("revisar") for l in plano["linhas"]):
        erros.append("toda sugestão deveria estar marcada para revisar (R04)")

    # 2) aplicar tudo: uma ação; tudo liga pela EXT; rodar de novo não cria nada
    hist = []
    params, ext = aplicar(plano, [], None, historico=hist)
    if len(hist) != 1:
        erros.append("aplicar deveria ser uma ação só")
    mapa, _, av = h1.resolver(params, ext)
    if not set(ids_criados) <= set(mapa) or av:
        erros.append(f"o que foi criado não ligou: {sorted(set(ids_criados) - set(mapa))} {av}")
    de_novo = planejar(CAMADAS, params, ext)
    if de_novo["resumo"]["criar"]:
        erros.append(f"rodar de novo deveria criar 0, criou {de_novo['resumo']['criar']}")
    if hist[0]["antes"][0] != []:
        erros.append("desfazer deveria voltar ao modelo vazio")

    # 3) modelo com parte pronta: o que existe (pelo nome) não duplica e ganha id na EXT;
    #    nome repetido sem id ganha sufixo; par 2D com um eixo pronto vira 1D
    existentes = [{"uuid": "a", "nome": "ParamAngleX", "faixas": [[-30, 30]]},
                  {"uuid": "b", "nome": "Boca abrir\0", "faixas": [[0, 1]]},
                  {"uuid": "c", "nome": "Respiração", "faixas": [[0, 1]]}]
    nulo = h1.gravar_ext({"c": [None]})  # a pessoa disse: "Respiração" aqui não é a do catálogo
    plano = planejar(CAMADAS, existentes, nulo)
    acoes = {tuple(l["ids"]): l for l in plano["linhas"]}
    if acoes.get(("cabeca.angulo_x",), {}).get("acao") != "ja_existe":
        erros.append("ParamAngleX já existe: não deveria criar outro")
    if ("cabeca.angulo_x", "cabeca.angulo_y") in acoes or acoes.get(("cabeca.angulo_y",), {}).get("acao") != "criar":
        erros.append("com o giro pronto em 1D, o aceno deveria sair em 1D")
    if acoes.get(("boca.abrir",), {}).get("acao") != "ja_existe":
        erros.append("'Boca abrir\\0' (com NUL) já é a boca")
    resp = acoes.get(("respiracao",), {})
    if resp.get("acao") != "criar" or resp["parametro_novo"]["nome"] != "Respiração 2" or "aviso" not in resp:
        erros.append(f"nome repetido deveria ganhar sufixo e aviso: {resp.get('parametro_novo', {}).get('nome')}")
    # escolher só uma linha
    so = next(l["id_linha"] for l in plano["linhas"] if l["acao"] == "criar" and l["ids"] == ["olho_esq.abrir"])
    params, ext = aplicar(plano, existentes, nulo, escolhidos={so})
    if len(params) != len(existentes) + 1:
        erros.append("escolher uma linha deveria criar só um parâmetro")
    ligs, _ = h1.ler_ext(ext)
    if ligs.get("a") != ["cabeca.angulo_x"] or ligs.get("b") != ["boca.abrir"] or ligs.get("c") != [None]:
        erros.append("o que já ligava pelo nome deveria ganhar o id na seção EXT")
    plano2 = planejar(CAMADAS, params, ext)
    if any(l["acao"] == "criar" and l["ids"] == ["olho_esq.abrir"] for l in plano2["linhas"]):
        erros.append("olho esquerdo criado não deveria aparecer de novo no plano")

    # 4) convenções: o plano na convenção Live2D usa os ids do Live2D e não faz 2D
    plano = planejar(CAMADAS, [], convencao="live2d", usar_2d=False)
    nomes = {l["parametro_novo"]["nome"] for l in plano["linhas"] if l["acao"] == "criar"}
    if "ParamAngleX" not in nomes or "ParamEyeLOpen" not in nomes:
        erros.append(f"convenção Live2D: {sorted(nomes)}")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    plano = planejar(CAMADAS, [])
    print(json.dumps({"h02": "ok" if not erros else "falhou", "exemplo": plano["resumo"],
                      "confirmar": len(plano["confirmar"]), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
