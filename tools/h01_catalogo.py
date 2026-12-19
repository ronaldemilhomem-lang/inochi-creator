#!/usr/bin/env python3
"""H01 (rascunho): catálogo de parâmetros — ids semânticos e convenções compatíveis.

`docs/h01/catalogo.json` é o catálogo versionado (18 ids, os papéis da D01 com os olhos
separados): tipo (bipolar −1..1 ou unipolar 0..1), neutro, faixa para parâmetro novo, nomes em
pt/en/ja, o id do Live2D, a fonte de rastreamento sugerida (para o mapa da T06) e os pares 2D
(incluindo o "Add Mouth Shape" do editor). A G04 lê o catálogo daqui.

Onde o id fica no modelo, sem depender do nome:
- numa seção EXT do `.inp`/`.inx`, `org.inochivtuber.parametros` (`{uuid: [id do eixo X, id do
  eixo Y]}`). O SDK do Inochi2D carrega e regrava todo o `extData` (é assim que o editor
  original guarda o espelho e os dados do Inochi Session), então o id sobrevive a abrir e salvar
  no editor original e a renomear o parâmetro (o uuid não muda).
- Ordem para achar o id: a seção EXT pelo uuid; senão o nome (exato no catálogo, depois os
  padrões da G04); senão nenhum. Entrada só com null na EXT quer dizer "não é do catálogo": o
  nome desse parâmetro não liga. Entrada da EXT para parâmetro que sumiu é descartada com aviso;
  id que o catálogo não conhece (catálogo mais novo) é mantido no arquivo e avisado.

`criar(id)` monta um parâmetro novo nas convenções do editor (1D ou par 2D), que volta para o
mesmo id pelo nome em todas as convenções (pt, en, Live2D, Inochi2D).

Achado: o editor cria parâmetros com um NUL no fim do nome (`"Param #%d\\0".format(...)`), e o
nome é gravado assim. Comparar por nome tem de tirar o NUL.

Uso: python tools/h01_catalogo.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import uuid as uuidlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import g04_movimentos as g4  # noqa: E402

CATALOGO = ROOT / "docs/h01/catalogo.json"
LACUNAS = ROOT / "docs/h01/lacunas.json"
DIC_D01 = ROOT / "docs/d01/dicionario.json"
SECAO = "org.inochivtuber.parametros"
CONVENCOES = ("pt", "en", "live2d", "inochi2d")


def carregar() -> dict:
    return json.loads(CATALOGO.read_text(encoding="utf-8"))


def por_id(cat: dict) -> dict:
    return {p["id"]: p for p in cat["parametros"]}


def validar_catalogo(cat: dict) -> list[str]:
    e = []
    ids = [p["id"] for p in cat["parametros"]]
    if len(ids) != len(set(ids)):
        e.append("id repetido")
    nomes = {}
    for p in cat["parametros"]:
        if p["tipo"] not in ("bipolar", "unipolar"):
            e.append(f"{p['id']}: tipo {p['tipo']}")
        lo, hi = p["faixa_nova"]
        if not lo < hi:
            e.append(f"{p['id']}: faixa_nova vazia")
        faixa = (-1, 1) if p["tipo"] == "bipolar" else (0, 1)
        if not faixa[0] <= p["neutro"] <= faixa[1]:
            e.append(f"{p['id']}: neutro fora da faixa normalizada")
        for lingua in ("pt", "en", "ja"):
            if not p["nomes"].get(lingua):
                e.append(f"{p['id']}: sem nome em {lingua}")
        for n in list(p["nomes"].values()) + list(p["convencoes"].values()):
            k = g4.limpo(g4._camel(n))
            if k in nomes and nomes[k] != p["id"]:
                e.append(f"nome '{n}' serve a dois ids ({nomes[k]} e {p['id']})")
            nomes[k] = p["id"]
    conhecidos = set(ids)
    for par in cat["pares_2d"]:
        if len(par["ids"]) != 2 or not set(par["ids"]) <= conhecidos:
            e.append(f"par 2D inválido: {par['ids']}")
    return e


# ---------------------------------------------------------------- seção EXT

def gravar_ext(ligacoes: dict[str, list]) -> bytes:
    """{uuid: [id|None, id|None]} -> bytes da seção EXT."""
    # chaves sempre em texto: no arquivo real os uuids são inteiros e os parâmetros novos ainda têm
    # uuid em texto; misturados, o sort_keys quebrava (achado na Aka e na Midori)
    ligacoes = {str(k): v for k, v in ligacoes.items()}
    return json.dumps({"versao": 1, "catalogo": carregar()["catalogo_versao"], "ids": ligacoes},
                      ensure_ascii=False, sort_keys=True).encode("utf-8")


def ler_ext(dados: bytes | None) -> tuple[dict, list[str]]:
    if not dados:
        return {}, []
    try:
        d = json.loads(dados.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}, [f"seção {SECAO} ilegível; ids pelo nome"]
    if d.get("versao") != 1 or not isinstance(d.get("ids"), dict):
        return {}, [f"seção {SECAO} de versão desconhecida; ids pelo nome"]
    return d["ids"], []


def resolver(parametros: list[dict], ext: bytes | None = None) -> tuple[dict, dict, list[str]]:
    """parametros: [{"uuid", "nome", "faixas", ...}]. Devolve (mapa no formato da G04, a seção EXT
    limpa para regravar, avisos)."""
    ligs, avisos = ler_ext(ext)
    cat_ids = set(g4.CATALOGO)
    uuids = {p["uuid"]: p for p in parametros}
    limpa = {}
    fixo = {}
    for u, ids in ligs.items():
        if u not in uuids:
            avisos.append(f"o parâmetro {u} não existe mais: ligação descartada")
            continue
        limpa[u] = ids
        for eixo, i in enumerate(ids):
            if i is None:
                continue
            if i not in cat_ids:
                avisos.append(f"{uuids[u]['nome']}: id {i} é de um catálogo mais novo; mantido no arquivo, sem uso aqui")
                continue
            if eixo >= len(uuids[u]["faixas"]):
                avisos.append(f"{uuids[u]['nome']}: id {i} no eixo {eixo}, que não existe")
                continue
            if i in fixo:
                avisos.append(f"{i}: ligado a dois parâmetros na seção; nenhum vale")
                fixo[i] = None
                continue
            fixo[i] = (uuids[u]["nome"], eixo)
    # entrada só com null = a pessoa disse "este parâmetro não é do catálogo": o nome não liga
    sem_id = {u for u, ids in limpa.items() if all(i is None for i in ids)}
    candidatos = [p for p in parametros if p["uuid"] not in sem_id]
    mapa, av = g4.mapear(candidatos, fixo={i: v for i, v in fixo.items() if v})
    for i, v in fixo.items():
        if v is None:
            mapa.pop(i, None)
    return mapa, limpa, avisos + av


def ligar(parametros: list[dict], mapa: dict) -> dict:
    """Seção EXT a partir de um mapa (o que a pessoa confirmou)."""
    nomes = {p["nome"]: p for p in parametros}
    out: dict[str, list] = {}
    for i, lig in mapa.items():
        p = nomes[lig["parametro"]]
        ids = out.setdefault(p["uuid"], [None] * len(p["faixas"]))
        ids[lig["eixo"]] = i
    return out


# ---------------------------------------------------------------- criar

def criar(ids: tuple, convencao: str = "pt") -> dict:
    """Parâmetro novo para um id (1D) ou um par 2D do catálogo, no formato do Inochi2D."""
    cat = carregar()
    pi = por_id(cat)
    if len(ids) == 2:
        par = next((x for x in cat["pares_2d"] if tuple(x["ids"]) == tuple(ids)), None)
        if par is None:
            raise ValueError(f"{ids} não é um par 2D do catálogo")
        nome = par["nomes"].get(convencao) or par["nomes"]["pt"]
    else:
        p = pi[ids[0]]
        nome = p["convencoes"]["live2d"] if convencao == "live2d" else p["nomes"].get(convencao if convencao != "inochi2d" else "en")
    faixas = [pi[i]["faixa_nova"] for i in ids]
    padrao = []
    for i, (lo, hi) in zip(ids, faixas):
        tipo, neutro = g4.CATALOGO[i]
        padrao.append(lo + (hi - lo) * ((neutro + 1) / 2 if tipo == "bipolar" else neutro))
    return {"uuid": str(uuidlib.uuid4()), "nome": nome, "is_vec2": len(ids) == 2, "faixas": faixas, "padrao": padrao}


# ---------------------------------------------------------------- conferência

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    cat = carregar()
    erros += validar_catalogo(cat)
    if {p["id"]: (p["tipo"], float(p["neutro"])) for p in cat["parametros"]} != g4.CATALOGO:
        erros.append("a G04 não está usando este catálogo")
    d01 = json.loads(DIC_D01.read_text(encoding="utf-8"))
    for ids in d01["parametros"].values():
        for i in ids:
            for x in g4.SINONIMOS_D01.get(i, (i,)):
                if x not in g4.CATALOGO:
                    erros.append(f"id da D01 fora do catálogo: {x}")

    # todo nome do catálogo (pt, en, ja, Live2D) liga ao seu id, sozinho
    for p in cat["parametros"]:
        for n in list(p["nomes"].values()) + list(p["convencoes"].values()):
            m, av = g4.mapear([{"nome": n, "faixas": [p["faixa_nova"]]}])
            if list(m) != [p["id"]]:
                erros.append(f"nome '{n}' ligou {list(m)} (esperado {p['id']})")
            nul, _ = g4.mapear([{"nome": n + "\0", "faixas": [p["faixa_nova"]]}])
            if list(nul) != [p["id"]]:
                erros.append(f"nome com NUL no fim ('{n}\\0') não ligou")
    # criar em cada convenção volta ao mesmo id; um modelo inteiro criado liga tudo, sem aviso
    for conv in CONVENCOES:
        modelo = []
        feitos = set()
        for par in cat["pares_2d"]:
            if conv in ("inochi2d",) or par["nomes"].get(conv):
                modelo.append(criar(tuple(par["ids"]), conv))
                feitos |= set(par["ids"])
        for p in cat["parametros"]:
            if p["id"] not in feitos:
                modelo.append(criar((p["id"],), conv))
        m, av = g4.mapear(modelo)
        if set(m) != set(g4.CATALOGO) or av:
            erros.append(f"convenção {conv}: criado e religado faltou {sorted(set(g4.CATALOGO) - set(m))}, avisos {av}")
        for i, lig in m.items():
            if abs(g4.normalizar(i, lig["padrao"], lig) - g4.CATALOGO[i][1]) > 1e-12:
                erros.append(f"{conv}/{i}: o padrão do parâmetro criado não é o neutro do catálogo")
                break

    # seção EXT: id pelo uuid vence o nome; renomear não perde; apagado sai com aviso
    modelo = [criar(("cabeca.angulo_x",), "live2d"), criar(("boca.abrir",), "pt"),
              {"uuid": "u-sem-nome", "nome": "Param #3\0", "faixas": [[-1, 1]]}]
    ext = gravar_ext({"u-sem-nome": ["olhos.olhar_x"], modelo[0]["uuid"]: ["cabeca.angulo_x"],
                      "u-apagado": ["boca.forma"], modelo[1]["uuid"]: ["asa.bater"]})
    m, limpa, av = resolver(modelo, ext)
    if m.get("olhos.olhar_x", {}).get("parametro") != "Param #3\0":
        erros.append("id pela seção EXT deveria ligar 'Param #3' (nome sem sentido) ao olhar X")
    if "u-apagado" in limpa or not any("não existe mais" in a for a in av):
        erros.append("ligação de parâmetro apagado deveria sair com aviso")
    if modelo[1]["uuid"] not in limpa or not any("catálogo mais novo" in a for a in av):
        erros.append("id desconhecido deveria ficar no arquivo, com aviso")
    if "boca.abrir" not in m:
        erros.append("sem id válido na seção, o nome ainda liga")
    modelo[0]["nome"] = "Virar a cara"
    m2, _, _ = resolver(modelo, ext)
    if m2.get("cabeca.angulo_x", {}).get("parametro") != "Virar a cara":
        erros.append("renomear o parâmetro não deveria perder o id")
    if not any("ilegível" in a for a in resolver(modelo, b"lixo")[2]):
        erros.append("seção ilegível deveria avisar")
    volta = ligar(modelo, m2)
    if ler_ext(gravar_ext(volta))[0] != volta:
        erros.append("seção EXT não faz ida e volta")
    nulo = gravar_ext({modelo[1]["uuid"]: [None]})
    if "boca.abrir" in resolver(modelo, nulo)[0]:
        erros.append("entrada null na EXT deveria impedir a ligação pelo nome")
    dup = gravar_ext({modelo[0]["uuid"]: ["boca.abrir"], modelo[1]["uuid"]: ["boca.abrir"]})
    m3, _, av3 = resolver(modelo, dup)
    if "boca.abrir" in m3 and m3["boca.abrir"]["parametro"] == modelo[0]["nome"]:
        erros.append("mesmo id em dois parâmetros da seção não deveria escolher calado")
    if not any("dois parâmetros" in a for a in av3):
        erros.append("mesmo id em dois parâmetros deveria avisar")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    cat = carregar()
    print(json.dumps({"h01": "ok" if not erros else "falhou", "catalogo_versao": cat["catalogo_versao"],
                      "ids": len(cat["parametros"]), "pares_2d": len(cat["pares_2d"]), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
