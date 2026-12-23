#!/usr/bin/env python3
"""B03/B04: confere os layouts dos quatro espaços de trabalho (docs/ui/layouts.json) e desenha a prévia.

Regras:
- os quatro espaços da U04: Modelagem, Rig, Animação, Ao vivo;
- todo painel registrado no editor (super("Id", ...) em source/creator/panels) aparece uma vez em
  cada espaço, ou encaixado ou na lista de ocultos; nenhum painel inventado;
- árvore válida: divisões esquerda/direita/cima/baixo com fração entre 0,05 e 0,95;
- U04 nos espaços de edição: Nodes à esquerda da Viewport; Inspector e Parameters (quando
  visíveis) à direita; Timeline só na Animação, e embaixo da Viewport;
- "Restaurar layout" é determinístico: o retângulo de cada painel é função só do JSON e do tamanho
  da janela (`retangulos`), que é o que a implementação vai seguir e o teste da automação comparar.

- o editor (INC_WORKSPACES em source/creator/core/workspace.d) tem os mesmos espaços e árvores.

Uso: python tools/b03_layouts.py check | previa <saida.png>
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
LAYOUTS = ROOT / "docs/ui/layouts.json"
ESPACOS = ["modelagem", "rig", "animacao", "ao_vivo"]
EDITOR = "source/creator/core/workspace.d"
LADOS = {"Left": "esquerda", "Right": "direita", "Down": "baixo"}
EDICAO = ["modelagem", "rig", "animacao"]


def paineis_do_editor(raiz: Path = ROOT) -> set[str]:
    ids = set()
    for f in (raiz / "source/creator/panels").glob("*.d"):
        ids |= set(re.findall(r'super\("([^"]+)",\s*_\(', f.read_text(encoding="utf-8")))
    return ids


def arvores_do_editor(raiz: Path = ROOT) -> dict[str, dict]:
    """INC_WORKSPACES no formato do JSON; split(...) e tabs(...) também são expressões válidas em Python."""
    texto = (raiz / EDITOR).read_text(encoding="utf-8")
    tabela = texto.split("INC_WORKSPACES = [", 1)[1].split("\n];", 1)[0]

    def ler(no: ast.expr) -> dict:
        if no.func.id == "tabs":
            return {"paineis": [a.value for a in no.args]}
        lado, fracao, a, resto = no.args
        return {"divide": LADOS[lado.id], "fracao": fracao.value, "a": ler(a), "resto": ler(resto)}

    out = {}
    for item in tabela.split("immutable(WorkspaceInfo)")[1:]:
        nome, _, arvore = ast.parse(item.strip().rstrip(","), mode="eval").body.elts
        out[nome.value] = ler(arvore)
    return out


def retangulos(arv: dict, x=0.0, y=0.0, w=1.0, h=1.0, out=None) -> dict[str, tuple]:
    out = {} if out is None else out
    if "paineis" in arv:
        for p in arv["paineis"]:
            out[p] = (x, y, w, h)
        return out
    f, d = arv["fracao"], arv["divide"]
    if d == "esquerda":
        retangulos(arv["a"], x, y, w * f, h, out); retangulos(arv["resto"], x + w * f, y, w * (1 - f), h, out)
    elif d == "direita":
        retangulos(arv["a"], x + w * (1 - f), y, w * f, h, out); retangulos(arv["resto"], x, y, w * (1 - f), h, out)
    elif d == "cima":
        retangulos(arv["a"], x, y, w, h * f, out); retangulos(arv["resto"], x, y + h * f, w, h * (1 - f), out)
    else:
        retangulos(arv["a"], x, y + h * (1 - f), w, h * f, out); retangulos(arv["resto"], x, y, w, h * (1 - f), out)
    return out


def _arvore_ok(arv: dict, onde: str) -> list[str]:
    if "paineis" in arv:
        return [] if arv["paineis"] else [f"{onde}: folha vazia"]
    erros = []
    if arv.get("divide") not in ("esquerda", "direita", "cima", "baixo"):
        erros.append(f"{onde}: divisão {arv.get('divide')!r}")
    if not 0.05 <= float(arv.get("fracao", 0)) <= 0.95:
        erros.append(f"{onde}: fração {arv.get('fracao')} fora de 0,05–0,95")
    return erros + _arvore_ok(arv["a"], onde) + _arvore_ok(arv["resto"], onde)


def _encaixados(arv: dict) -> list[str]:
    return list(arv["paineis"]) if "paineis" in arv else _encaixados(arv["a"]) + _encaixados(arv["resto"])


def conferir(doc: dict, raiz: Path = ROOT) -> list[str]:
    erros = []
    registrados = paineis_do_editor(raiz)
    if sorted(doc.get("espacos", {})) != sorted(ESPACOS):
        return [f"espaços têm de ser {ESPACOS}"]
    editor = arvores_do_editor(raiz)
    if list(editor) != ESPACOS:
        erros.append(f"{EDITOR} tem os espaços {list(editor)}")
    for nome in ESPACOS:
        e = doc["espacos"][nome]
        if editor.get(nome) != e["arvore"]:
            erros.append(f"{nome}: a árvore do editor é diferente da do mapa")
        erros += _arvore_ok(e["arvore"], nome)
        lista = _encaixados(e["arvore"]) + list(e.get("ocultos", []))
        repetidos = sorted({p for p in lista if lista.count(p) > 1})
        if repetidos:
            erros.append(f"{nome}: painel repetido {repetidos}")
        if set(lista) - registrados:
            erros.append(f"{nome}: painel que não existe no editor {sorted(set(lista) - registrados)}")
        if registrados - set(lista):
            erros.append(f"{nome}: painel sem lugar (nem oculto) {sorted(registrados - set(lista))}")
        r = retangulos(e["arvore"])
        if "Viewport" not in r:
            erros.append(f"{nome}: sem a visão do modelo")
            continue
        vx, vy, vw, vh = r["Viewport"]
        if nome in EDICAO:
            if "Nodes" not in r or r["Nodes"][0] + r["Nodes"][2] > vx + 1e-9:
                erros.append(f"{nome}: árvore de nós tem de ficar à esquerda da visão (U04)")
            for p in ("Inspector", "Parameters"):
                if p in r and r[p][0] < vx + vw - 1e-9:
                    erros.append(f"{nome}: {p} tem de ficar à direita da visão (U04)")
        if "Timeline" in r:
            if nome != "animacao":
                erros.append(f"{nome}: linha do tempo só no espaço Animação (U04)")
            elif r["Timeline"][1] < vy + vh - 1e-9:
                erros.append("animacao: linha do tempo tem de ficar embaixo da visão (U04)")
        elif nome == "animacao":
            erros.append("animacao: sem linha do tempo")
    return erros


def previa(doc: dict, saida: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont
    W, H, pad = 640, 360, 24
    fonte = ImageFont.truetype(str(ROOT / "res/NotoSans-Regular.ttf"), 13)
    titulo = ImageFont.truetype(str(ROOT / "res/NotoSans-Regular.ttf"), 18)
    cores = {"Viewport": (60, 66, 84), "Nodes": (25, 179, 166), "Inspector": (255, 111, 97),
             "Parameters": (255, 196, 61), "Timeline": (140, 120, 220)}
    im = Image.new("RGB", (2 * W + 3 * pad, 2 * (H + 30) + 3 * pad), (240, 238, 232))
    d = ImageDraw.Draw(im)
    for i, nome in enumerate(ESPACOS):
        e = doc["espacos"][nome]
        ox, oy = pad + (i % 2) * (W + pad), pad + (i // 2) * (H + 30 + pad)
        d.text((ox, oy), e["nome"], font=titulo, fill=(30, 34, 48))
        oy += 28
        grupos: dict[tuple, list] = {}
        for p, rr in retangulos(e["arvore"]).items():
            grupos.setdefault(rr, []).append(p)
        for (x, y, w, h), ps in grupos.items():
            box = [ox + x * W + 2, oy + y * H + 2, ox + (x + w) * W - 2, oy + (y + h) * H - 2]
            d.rectangle(box, fill=cores.get(ps[0], (170, 176, 190)), outline=(30, 34, 48), width=2)
            d.multiline_text((box[0] + 6, box[1] + 4), "\n".join(ps), font=fonte, fill=(20, 20, 20) if ps[0] != "Viewport" else (240, 240, 240))
    im.save(saida)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("acao", choices=("check", "previa"))
    ap.add_argument("saida", nargs="?", type=Path)
    a = ap.parse_args(argv)
    doc = json.loads(LAYOUTS.read_text(encoding="utf-8"))
    erros = conferir(doc)
    if a.acao == "previa" and not erros:
        previa(doc, a.saida)
    print(json.dumps({"espacos": len(doc["espacos"]), "paineis_no_editor": len(paineis_do_editor()), "erros": erros},
                     ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
