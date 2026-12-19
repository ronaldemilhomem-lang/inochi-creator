#!/usr/bin/env python3
"""C02 (rascunho): escolher como remapear a UV quando a imagem de uma parte muda de tamanho.

Só a UV é mexida; os vértices ficam onde estão, então deformações e chaves continuam válidas.
Três candidatos, em coordenadas normalizadas (u' = u * s + o, por eixo):

- esticar: a UV fica igual (mesmo desenho em outra resolução);
- pixel_centro: mantém a escala de pixel, centrado (o que a mesclagem PSD/KRA faz hoje);
- alinhar_caixa: leva a caixa do alfa da imagem velha para a caixa do alfa da nova.

Cada candidato perde pelo pior de dois números: 1 - IoU entre o alfa velho e o alfa novo visto pela
UV remapeada, e a distorção (o desenho esticar mais num eixo que no outro). Vence a menor perda;
alinhar caixas sozinho faria qualquer retângulo "servir", por isso a distorção conta. A classe usa
os limites da C01 (docs/c01/troca-texturas.json). Depois avisa UVs fora de 0..1 ou em área
transparente e escala diferente nos dois eixos (o desenho distorce).

Uso:
  python tools/c02_uv.py check
  python tools/c02_uv.py remapear velha.png nova.png [--uvs uvs.json]   (uvs.json = [[u, v], ...])
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/c02/remapear-uv.json"
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer  # noqa: E402
import c01_texturas  # noqa: E402

Alfa = list[list[int]]
Transf = tuple[float, float, float, float]  # sx, ox, sy, oy
ORDEM = ("esticar", "pixel_centro", "alinhar_caixa")  # empate: o mais simples


def caixa(m: list[list[bool]]) -> tuple[float, float, float, float] | None:
    """Caixa do alfa normalizada (u0, v0, u1, v1)."""
    h, w = len(m), len(m[0])
    xs = [x for linha in m for x, a in enumerate(linha) if a]
    ys = [y for y, linha in enumerate(m) if any(linha)]
    if not xs:
        return None
    return min(xs) / w, min(ys) / h, (max(xs) + 1) / w, (max(ys) + 1) / h


def candidatos(mv, mn) -> dict[str, Transf]:
    hv, wv, hn, wn = len(mv), len(mv[0]), len(mn), len(mn[0])
    sx, sy = wv / wn, hv / hn
    c = {"esticar": (1.0, 0.0, 1.0, 0.0), "pixel_centro": (sx, 0.5 - 0.5 * sx, sy, 0.5 - 0.5 * sy)}
    bv, bn = caixa(mv), caixa(mn)
    if bv and bn:
        ax = (bn[2] - bn[0]) / (bv[2] - bv[0])
        ay = (bn[3] - bn[1]) / (bv[3] - bv[1])
        c["alinhar_caixa"] = (ax, bn[0] - bv[0] * ax, ay, bn[1] - bv[1] * ay)
    return c


def iou(mv, mn, t: Transf) -> float:
    hv, wv, hn, wn = len(mv), len(mv[0]), len(mn), len(mn[0])
    sx, ox, sy, oy = t
    uniao = inter = 0
    for y in range(hv):
        v = ((y + 0.5) / hv) * sy + oy
        yn = int(v * hn) if 0 <= v < 1 else -1
        for x in range(wv):
            u = ((x + 0.5) / wv) * sx + ox
            xn = int(u * wn) if 0 <= u < 1 else -1
            b = yn >= 0 and xn >= 0 and mn[yn][xn]
            a = mv[y][x]
            uniao += a or b
            inter += a and b
    return inter / uniao if uniao else 1.0


def distorcao(mv, mn, t: Transf) -> float:
    """Quanto o desenho estica num eixo em relação ao outro, em pixels (0 = sem distorção)."""
    kx = len(mn[0]) * t[0] / len(mv[0])
    ky = len(mn) * t[2] / len(mv)
    return abs(kx / ky - 1)


def remapear(velha: Alfa, nova: Alfa, uvs: list[list[float]] | None = None, r: dict | None = None) -> dict:
    r = r or c01_texturas.regras()
    mv = c01_texturas.mascara(velha, r["limiar_alfa"])
    mn = c01_texturas.mascara(nova, r["limiar_alfa"])
    cands = candidatos(mv, mn)
    notas = {k: round(iou(mv, mn, t), 4) for k, t in cands.items()}
    dist = {k: round(distorcao(mv, mn, t), 4) for k, t in cands.items()}
    perdas = {k: max(1 - notas[k], dist[k]) for k in cands}
    melhor = min(perdas.values())
    # quase empate (amostragem em pixels): fica o mais simples
    metodo = next(k for k in ORDEM if k in cands and perdas[k] <= melhor + 0.01)
    sx, ox, sy, oy = cands[metodo]
    perda = perdas[metodo]
    classe = ("compativel" if perda <= r["compativel_ate"] else
              "risco" if perda <= r["risco_ate"] else "incompativel")
    avisos = []
    if dist[metodo] > r["compativel_ate"]:
        avisos.append("escala diferente em x e y: o desenho distorce na malha")
    saida = None
    if uvs:
        novas = [[u * sx + ox, v * sy + oy] for u, v in uvs]
        fora = sum(not (0 <= u <= 1 and 0 <= v <= 1) for u, v in novas)
        hn, wn = len(mn), len(mn[0])
        transp = sum(0 <= u <= 1 and 0 <= v <= 1 and not mn[min(int(v * hn), hn - 1)][min(int(u * wn), wn - 1)]
                     for u, v in novas)
        if fora:
            avisos.append(f"{fora} UV(s) fora da imagem")
        if transp / len(novas) > r["compativel_ate"]:
            avisos.append(f"{transp} UV(s) em área transparente: considerar refazer a malha (C03-C05)")
        saida = [[round(u, 6), round(v, 6)] for u, v in novas]
    return {
        "metodo": metodo,
        "transformacao": {"sx": round(sx, 6), "ox": round(ox, 6), "sy": round(sy, 6), "oy": round(oy, 6)},
        "iou": notas,
        "distorcao": dist,
        "classe": classe,
        "avisos": avisos,
        "uvs": saida,
        "vertices": "inalterados (deformações e chaves continuam)",
    }


def conferir(doc: dict) -> list[str]:
    erros = b05_desfazer.conferir(doc)
    if not str(doc.get("modelo_atual", "")).strip():
        erros.append("sem modelo_atual")
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    c = sub.add_parser("remapear")
    c.add_argument("velha"); c.add_argument("nova"); c.add_argument("--uvs")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        doc = json.loads(DOC.read_text(encoding="utf-8"))
        erros = conferir(doc)
        alta = sum(g["prioridade"] == "alta" for g in doc["lacunas"])
        print(json.dumps({"etapa": "C02", "lacunas": len(doc["lacunas"]), "alta": alta, "erros": erros}, ensure_ascii=False))
        return 1 if erros else 0
    uvs = json.loads(Path(a.uvs).read_text(encoding="utf-8")) if a.uvs else None
    print(json.dumps(remapear(c01_texturas.ler_alfa(a.velha), c01_texturas.ler_alfa(a.nova), uvs),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
