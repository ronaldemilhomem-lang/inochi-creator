#!/usr/bin/env python3
"""B02: confere o mapa de menus e atalhos (docs/ui/menus.json) e gera docs/ui/menus.md.

Regras (critério da U02: 100% dos itens documentados, nenhum item sem ação):
- os 10 menus do plano, nessa ordem, e só eles;
- cada item tem id único, nome, atalho ("—" quando não tem), quando fica ativo, ação e origem;
- nenhum atalho repetido entre itens;
- origem "existente": o id está na tabela do editor (menuitems.d) com o mesmo rótulo e o mesmo atalho,
  e o menu (mainmenu.d) desenha o item; todo item da tabela está no mapa;
  "atalho_existente": o atalho existe no arquivo citado; "novo": etapa do plano que o entrega;
- todo igMenuItem/igBeginMenu do menu principal do editor está mapeado ou em "removidos" com motivo.

Uso: python tools/b02_menus.py check | gerar
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MENUS = ROOT / "docs/ui/menus.json"
MD = ROOT / "docs/ui/menus.md"
MAINMENU = "source/creator/widgets/mainmenu.d"
TABELA = "source/creator/widgets/menuitems.d"
# nome da tecla no mapa -> nome na tabela do editor
NOMES = {"Espaço": "Space", "Seta esquerda": "Left", "Seta direita": "Right"}
ORDEM = ["Arquivo", "Editar", "Ver", "Modelo", "Rig", "Física", "Animação", "Rastreamento", "Exportar", "Ajuda"]
TECLAS = {"Space": "ImGuiKey.Space", "LeftArrow": "ImGuiKey.LeftArrow", "RightArrow": "ImGuiKey.RightArrow",
          "N": "ImGuiKey.N", "R": "ImGuiKey.R", "Escape": "ImGuiKey.Escape"}


def rotulos_do_editor(raiz: Path) -> set[str]:
    texto = (raiz / MAINMENU).read_text(encoding="utf-8")
    return set(re.findall(r'ig(?:MenuItem|BeginMenu)\(__\("([^"]+)"\)', texto))


def tabela_do_editor(raiz: Path) -> dict[str, tuple[str, str]]:
    """id -> (rótulo, atalho) de INC_MENU_ITEMS."""
    texto = (raiz / TABELA).read_text(encoding="utf-8")
    return {i: (rotulo, atalho) for i, rotulo, atalho in
            re.findall(r'MenuItem\("([^"]+)", N_\("([^"]+)"\)(?:, "([^"]*)")?', texto)}


def conferir(doc: dict, raiz: Path = ROOT) -> list[str]:
    erros = []
    if doc.get("menus") != ORDEM:
        erros.append(f"menus têm de ser {ORDEM}")
    with (raiz / "docs/dependencias.csv").open(encoding="utf-8") as f:
        etapas = {linha["etapa"] for linha in csv.DictReader(f)}
    fonte_menu = (raiz / MAINMENU).read_text(encoding="utf-8")
    tabela = tabela_do_editor(raiz)
    ids, atalhos = set(), {}
    for it in doc.get("itens", []):
        nome = it.get("id", "?")
        if nome in ids:
            erros.append(f"{nome}: id repetido")
        ids.add(nome)
        if it.get("menu") not in ORDEM:
            erros.append(f"{nome}: menu {it.get('menu')!r} fora da lista")
        for campo in ("nome", "atalho", "ativo_quando", "acao"):
            if not str(it.get(campo, "")).strip():
                erros.append(f"{nome}: sem {campo}")
        at = it.get("atalho", "—")
        if at != "—":
            if at in atalhos:
                erros.append(f"{nome}: atalho {at} já é de {atalhos[at]}")
            atalhos[at] = nome
        o = it.get("origem") or {}
        if o.get("tipo") == "existente":
            rotulo, tecla = tabela.get(nome, (None, None))
            if o.get("rotulo") != rotulo:
                erros.append(f"{nome}: rótulo {o.get('rotulo')!r} não existe em {TABELA}")
            elif ("" if at == "—" else NOMES.get(at, at)) != tecla:
                erros.append(f"{nome}: atalho {at} no mapa e {tecla or '—'} no editor")
            if not re.search(rf'inc(?:MenuEntry|BeginSubmenu)!"{re.escape(nome)}"', fonte_menu):
                erros.append(f"{nome}: {MAINMENU} não desenha o item")
        elif o.get("tipo") == "atalho_existente":
            texto = (raiz / o.get("fonte", "")).read_text(encoding="utf-8") if (raiz / o.get("fonte", "")).is_file() else ""
            marca = TECLAS.get(o.get("atalho"), f'"{o.get("atalho")}"')
            if marca not in texto:
                erros.append(f"{nome}: atalho {o.get('atalho')} não aparece em {o.get('fonte')}")
        elif o.get("tipo") == "novo":
            if o.get("etapa") not in etapas:
                erros.append(f"{nome}: etapa {o.get('etapa')!r} não existe no plano")
        else:
            erros.append(f"{nome}: origem sem tipo válido")
    for menu in ORDEM:
        if not any(it.get("menu") == menu for it in doc.get("itens", [])):
            erros.append(f"menu {menu} sem itens")
    esquecidos = sorted(set(tabela) - ids)
    if esquecidos:
        erros.append(f"itens do editor fora do mapa: {esquecidos}")
    removidos = {r["rotulo"] for r in doc.get("removidos", []) if str(r.get("motivo", "")).strip()}
    faltam = sorted(rotulos_do_editor(raiz) - removidos)
    if faltam:
        erros.append(f"itens do menu do editor sem destino: {faltam}")
    return erros


def markdown(doc: dict) -> str:
    linhas = ["# Menus e atalhos do InochiVTuber (B02)", "",
              "Gerado de `docs/ui/menus.json` por `tools/b02_menus.py gerar`; não edite à mão.",
              "Origem: **editor** = item que está no menu do editor; **etapa** = item que ainda não aparece, entregue",
              "pela etapa indicada.", ""]
    for menu in ORDEM:
        linhas += [f"## {menu}", "", "| Item | Atalho | Ativo quando | Ação | Origem |", "|---|---|---|---|---|"]
        for it in doc["itens"]:
            if it["menu"] != menu:
                continue
            o = it["origem"]
            orig = {"existente": f"editor: {o.get('rotulo')}", "atalho_existente": f"atalho: {o.get('atalho')}",
                    "novo": f"etapa {o.get('etapa')}"}[o["tipo"]]
            linhas.append(f"| {it['nome']} | {it['atalho']} | {it['ativo_quando']} | {it['acao']} | {orig} |")
        linhas.append("")
    linhas += ["## Itens do editor original que saem", "", "| Rótulo | Motivo |", "|---|---|"]
    linhas += [f"| {r['rotulo']} | {r['motivo']} |" for r in doc.get("removidos", [])]
    return "\n".join(linhas) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("acao", choices=("check", "gerar"))
    a = ap.parse_args(argv)
    doc = json.loads(MENUS.read_text(encoding="utf-8"))
    erros = conferir(doc)
    if a.acao == "gerar" and not erros:
        MD.write_text(markdown(doc), encoding="utf-8")
    elif a.acao == "check" and MD.read_text(encoding="utf-8") != markdown(doc):
        erros.append("docs/ui/menus.md desatualizado: rode tools/b02_menus.py gerar")
    n = len(doc.get("itens", []))
    print(json.dumps({"itens": n, "novos": sum(i["origem"]["tipo"] == "novo" for i in doc["itens"]),
                      "atalhos": sum(i["atalho"] != "—" for i in doc["itens"]), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
