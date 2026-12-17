#!/usr/bin/env python3
"""B05 (rascunho): confere que cada lacuna de desfazer em docs/b05/lacunas.json ainda existe no código.

Cada lacuna cita um trecho exato do arquivo. Se o trecho some (o código mudou ou a lacuna foi
corrigida), o check reprova até a lista ser revista: assim a lista não fica velha em silêncio. Também
confere que o limite do histórico ainda é por número de ações.

Uso: python tools/b05_desfazer.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
LACUNAS = ROOT / "docs/b05/lacunas.json"


def conferir(doc: dict, raiz: Path = ROOT) -> list[str]:
    erros, ids = [], set()
    for g in doc.get("lacunas", []):
        if g.get("id") in ids:
            erros.append(f"{g.get('id')}: id repetido")
        ids.add(g.get("id"))
        for campo in ("arquivo", "trecho", "operacao", "prioridade", "proposta"):
            if not str(g.get(campo, "")).strip():
                erros.append(f"{g.get('id')}: sem {campo}")
        p = raiz / str(g.get("arquivo", ""))
        if not p.is_file() or g.get("trecho", "\0") not in p.read_text(encoding="utf-8"):
            erros.append(f"{g.get('id')}: trecho não está mais em {g.get('arquivo')} (corrigida ou código mudou: revise)")
        if g.get("prioridade") not in ("alta", "média", "baixa"):
            erros.append(f"{g.get('id')}: prioridade inválida")
    lim = doc.get("limite_atual", {})
    p = raiz / str(lim.get("onde", ""))
    if not p.is_file() or lim.get("trecho", "\0") not in p.read_text(encoding="utf-8"):
        erros.append("limite_atual: o limite do histórico mudou; revise o achado")
    return erros


def main() -> int:
    doc = json.loads(LACUNAS.read_text(encoding="utf-8"))
    erros = conferir(doc)
    alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
    print(json.dumps({"lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
