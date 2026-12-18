#!/usr/bin/env python3
"""H03–H06 nos modelos reais (Aka e Midori, exemplos oficiais do Inochi2D na revisão fixada da A06).

Achado de 18/12: a H06 parava na Aka ("textura invalida/truncada") porque H04–H06 liam o arquivo com o
leitor do corpus sintético da Q01 (64 KB por textura); e a H03 dava 1 erro e 60 avisos que eram
falsos alarmes (zSort é alvo válido; UV um pouco fora é normal; dobra no cabelo desenha normal).

Confere, para cada arquivo: a H03 roda sem A01 e sem erro; a H04 e a H05 rodam; o assistente da H06
termina (pronto ou incompleto, nunca falhou). Mostra os códigos e o alcance das UVs.

Uso: python tools/h_modelos_reais.py Aka.inx Midori.inx
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import h03_estrutura as h3  # noqa: E402
import h04_distorcao as h4  # noqa: E402
import h05_sugestoes as h5  # noqa: E402
import h06_assistente as h6  # noqa: E402


def conferir(caminho: Path) -> dict:
    dados = caminho.read_bytes()
    puppet, texturas = h3.ler_puppet(dados)
    est = h3.validar_arquivo(dados)
    uvs = [x for n, _ in h3._nos(puppet["nodes"]) for x in ((n.get("mesh") or {}).get("uvs") or [])
           if isinstance(x, (int, float))]
    d = h4.varrer_arquivo(dados)
    s = h5.sugerir(puppet, texturas)
    a = h6.Assistente(puppet, texturas).rodar()
    r = {"arquivo": caminho.name, "bytes": len(dados), "texturas": len(texturas),
         "maior_textura_bytes": max((t.get("bytes", 0) for t in texturas), default=0),
         "h03": dict(Counter(f"{p['codigo']} {p['gravidade']}" for p in est)),
         "uv": [round(min(uvs), 3), round(max(uvs), 3)] if uvs else None,
         "h04": dict(Counter(p["codigo"] for p in d)), "h05_sugestoes": len(s["sugestoes"]),
         "h06": a["estado"], "h06_parou": a.get("parou")}
    r["erros"] = []
    if any(p["codigo"] == "A01" for p in est):
        r["erros"].append("H03 não abriu o arquivo")
    if any(p["gravidade"] == h3.ERRO for p in est):
        r["erros"].append(f"H03 com erro num modelo que abre normal: {[p for p in est if p['gravidade'] == h3.ERRO][:3]}")
    if a["estado"] not in ("pronto", "incompleto"):
        r["erros"].append(f"H06 terminou em {a['estado']}: {a.get('parou')}")
    return r


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    rels = [conferir(Path(a)) for a in args]
    print(json.dumps(rels, ensure_ascii=True, indent=1))
    return 1 if any(r["erros"] for r in rels) else 0


if __name__ == "__main__":
    raise SystemExit(main())
