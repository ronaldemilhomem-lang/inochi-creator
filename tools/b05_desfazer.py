#!/usr/bin/env python3
"""B05/B06 (rascunho): confere que cada lacuna listada (docs/b05/ e docs/b06/lacunas.json) ainda existe no código.

Cada lacuna cita um trecho exato do arquivo. Se o trecho some (o código mudou ou a lacuna foi
corrigida), o check reprova até a lista ser revista: assim a lista não fica velha em silêncio. Também
confere que o limite do histórico (número de ações e memória das texturas) não mudou sem revisão.

Uso: python tools/b05_desfazer.py [lacunas.json ...]   (sem argumento: B05 e B06)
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
    lim = doc.get("limite_atual")
    if lim is None:
        return erros
    p = raiz / str(lim.get("onde", ""))
    if not p.is_file() or lim.get("trecho", "\0") not in p.read_text(encoding="utf-8"):
        erros.append("limite_atual: o limite do histórico mudou; revise o achado")
    return erros


def main(argv: list[str] | None = None) -> int:
    arquivos = [Path(a) for a in (sys.argv[1:] if argv is None else argv)] or [LACUNAS, ROOT / "docs/b06/lacunas.json"]
    falhou = False
    for arq in arquivos:
        doc = json.loads(arq.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"arquivo": arq.name if arq.is_absolute() else str(arq), "etapa": doc.get("etapa"),
                          "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        falhou |= bool(erros)
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
