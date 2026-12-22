#!/usr/bin/env python3
"""Conferência automática do programa de testes do dono: baixa os modelos e roda a B05 e a Q10
(cópias) no computador da pessoa, com a placa de vídeo dela. No CI já passaram com o Mesa.

    python tools/testes_conferencia.py --programa PASTA --modelos PASTA --projetos PASTA --saida r.json

Também deixa prontos dois projetos de mesmo nome (Pasta A e Pasta B) para o teste do editor.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import a06_medicao_dono as a06  # noqa: E402
import b05_editor as b05  # noqa: E402
import q10_recuperacao as q10  # noqa: E402

PROJETOS = {"Aka.inx": "Pasta A", "Midori.inx": "Pasta B"}
NOME = "Boneco.inx"


def modelos(pasta: Path, dados: list[Path]) -> tuple[dict[str, Path], list[str]]:
    """Aka e Midori conferidos pelo SHA-256; o que já foi baixado antes não baixa de novo."""
    pasta.mkdir(parents=True, exist_ok=True)
    prontos = [p for p in (pasta / n for n in PROJETOS) if p.is_file() and p.stat().st_size == a06.MODELS[p.name][1]]
    achados, avisos = a06.fetch_models(pasta, dados + prontos)
    for p in achados:
        if p.parent != pasta:
            shutil.copyfile(p, pasta / p.name)
    return {p.name: pasta / p.name for p in achados}, avisos


def projetos(achados: dict[str, Path], destino: Path) -> list[str]:
    """Copia os modelos para a pessoa mexer. Projeto que já existe não é tocado."""
    feitos = []
    for nome, pasta in PROJETOS.items():
        alvo = destino / pasta / NOME
        if nome in achados and not alvo.exists():
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(achados[nome], alvo)
            feitos.append(str(alvo.relative_to(destino)))
    return feitos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--programa", type=Path, required=True)
    ap.add_argument("--modelos", type=Path, required=True)
    ap.add_argument("--projetos", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--modelo-oficial", type=Path, action="append", default=[], help="só no CI: Aka/Midori locais")
    ap.add_argument("--mesa", action="store_true", help="só no CI: OpenGL por software")
    a = ap.parse_args(argv)
    rel: dict = {"etapa": "conferencia", "inicio": time.strftime("%Y-%m-%d %H:%M"), "parcial": True, "partes": {}}

    def gravar() -> None:
        a.saida.parent.mkdir(parents=True, exist_ok=True)
        a.saida.write_text(json.dumps(rel, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def parte(nome: str, titulo: str, rodar) -> None:
        print(titulo, flush=True)
        try:
            r = rodar()
        except Exception as exc:  # noqa: BLE001 - uma parte ruim não pode levar a outra junto
            r = {"resultado": "erro", "erros": [f"{exc.__class__.__name__}: {exc}"[:600]]}
        rel["partes"][nome] = r
        print({"aprovado": "    passou", "nao_feito": "    não deu para fazer"}.get(r["resultado"], "    falhou"), flush=True)
        for e in r.get("erros", [])[:5]:
            print("     -", str(e)[:300], flush=True)
        gravar()

    gravar()
    print("1/3 Baixando os dois modelos de teste (só na primeira vez)...", flush=True)
    achados, rel["avisos"] = modelos(a.modelos, a.modelo_oficial)
    for x in rel["avisos"]:
        print("     -", x, flush=True)
    rel["projetos"] = projetos(achados, a.projetos)
    print(f"    {len(achados)} de {len(PROJETOS)} modelos prontos", flush=True)
    parte("desfazer", "2/3 Desfazer e refazer 25 mudanças. O editor abre e fecha sozinho...",
          lambda: b05.testar(a.programa, mesa=a.mesa))
    if len(achados) == len(PROJETOS):
        parte("copias", "3/3 Salvar, cópia automática e recuperação. O editor abre e fecha várias vezes...",
              lambda: q10.copias(a.programa, achados["Aka.inx"], achados["Midori.inx"], mesa=a.mesa))
    else:
        parte("copias", "3/3 Salvar, cópia automática e recuperação", lambda: {
            "resultado": "nao_feito", "erros": ["os modelos não baixaram; confira a internet e rode de novo"]})
    rel.update(parcial=False, fim=time.strftime("%Y-%m-%d %H:%M"))
    gravar()
    ruins = [k for k, r in rel["partes"].items() if r["resultado"] != "aprovado"]
    print("\nTudo passou." if not ruins else f"\nPrecisa de atenção: {', '.join(ruins)}.", flush=True)
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
