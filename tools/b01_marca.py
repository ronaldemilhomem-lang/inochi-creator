#!/usr/bin/env python3
"""B01 (rascunho): gera a identidade própria do InochiVTuber no lugar dos ativos de marca do Inochi2D.

Os ativos do Inochi2D (logo, ícone, mascote Ada, banner) estão bloqueados para distribuição
(ADR-004, item 5). Este script desenha substitutos originais, só com formas geométricas e a fonte
Noto Sans que já vem em res/ (OFL-1.1), e grava em res/marca/ com os mesmos tamanhos dos originais,
para a troca no editor ser só de caminho. Saída determinística: `verificar` regera numa pasta
temporária e compara os SHA-256 com o manifesto.

Uso: python tools/b01_marca.py gerar | verificar
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SAIDA = ROOT / "res/marca"
FONTE = ROOT / "res/NotoSans-Regular.ttf"
NOME = "InochiVTuber"
# Paleta (rascunho, aprovação do dono na U01)
FUNDO = (30, 34, 48)        # #1E2230
VERDE = (25, 179, 166)      # #19B3A6
CORAL = (255, 111, 97)      # #FF6F61
CLARO = (244, 241, 234)     # #F4F1EA
AMARELO = (255, 196, 61)    # #FFC43D
SS = 4                      # supersampling para bordas suaves

# Mesmos tamanhos dos arquivos bloqueados que cada um substitui.
ARQUIVOS = {
    "icon.png": ((1024, 1024), "res/icon.png"),
    "logo.png": ((128, 128), "res/logo.png"),
    "logo_256.png": ((256, 256), "res/logo_256.png"),
    "banner.png": ((2048, 800), "res/ui/banner.png"),
    "banner-logo.png": ((976, 184), "res/ui/banner-logo.png"),
    "ui-info.png": ((1024, 1024), "res/ui/ui-info.png"),
    "ui-warning.png": ((1024, 1024), "res/ui/ui-warning.png"),
    "ui-error.png": ((1024, 1024), "res/ui/ui-error.png"),
    "ui-mascote.png": ((1024, 1024), "res/ui/ui-ada.png"),
}


def _tela(w: int, h: int, cor=(0, 0, 0, 0)) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (w * SS, h * SS), cor)
    return im, ImageDraw.Draw(im)


def _reduz(im: Image.Image, w: int, h: int) -> Image.Image:
    return im.resize((w, h), Image.LANCZOS)


def _rosto(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float) -> None:
    """Rosto feito de malha: um hexágono em triângulos (a malha do rig), olhos e boca."""
    pts = [(cx + r * math.cos(math.radians(90 + 60 * k)), cy + r * math.sin(math.radians(90 + 60 * k))) for k in range(6)]
    cores = [VERDE, (21, 150, 140), VERDE, (34, 200, 186), VERDE, (21, 150, 140)]
    for k in range(6):
        d.polygon([(cx, cy), pts[k], pts[(k + 1) % 6]], fill=cores[k])
    lw = max(1, int(r * 0.035))
    for k in range(6):
        d.line([(cx, cy), pts[k]], fill=FUNDO, width=lw)
        d.line([pts[k], pts[(k + 1) % 6]], fill=FUNDO, width=lw)
    for k in range(6):
        x, y = pts[k]
        d.ellipse([x - lw * 2, y - lw * 2, x + lw * 2, y + lw * 2], fill=CLARO)
    ro = r * 0.13
    for sx in (-1, 1):
        ex, ey = cx + sx * r * 0.36, cy - r * 0.12
        d.ellipse([ex - ro, ey - ro * 1.3, ex + ro, ey + ro * 1.3], fill=CLARO)
        d.ellipse([ex - ro * 0.5, ey - ro * 0.5, ex + ro * 0.5, ey + ro * 0.8], fill=FUNDO)
    d.chord([cx - r * 0.22, cy + r * 0.12, cx + r * 0.22, cy + r * 0.48], 0, 180, fill=CORAL)


def icone(w: int, h: int) -> Image.Image:
    im, d = _tela(w, h)
    W, H = w * SS, h * SS
    m = W * 0.04
    d.rounded_rectangle([m, m, W - m, H - m], radius=W * 0.22, fill=FUNDO)
    _rosto(d, W / 2, H / 2 + H * 0.02, W * 0.36)
    # ponto "ao vivo"
    rr = W * 0.07
    d.ellipse([W - m - rr * 3, m + rr, W - m - rr, m + rr * 3], fill=CORAL)
    return _reduz(im, w, h)


def _texto(d, xy, texto, tamanho, cor, anchor="lm"):
    d.text(xy, texto, font=ImageFont.truetype(str(FONTE), int(tamanho)), fill=cor, anchor=anchor)


def logo_texto(w: int, h: int) -> Image.Image:
    im, d = _tela(w, h)
    W, H = w * SS, h * SS
    ic = icone(h, h).resize((H, H), Image.LANCZOS)
    im.alpha_composite(ic, (0, 0))
    f = ImageFont.truetype(str(FONTE), int(H * 0.52))
    x = H * 1.12
    d.text((x, H / 2), "Inochi", font=f, fill=CLARO, anchor="lm")
    x += d.textlength("Inochi", font=f)
    d.text((x, H / 2), "VTuber", font=f, fill=VERDE, anchor="lm")
    return _reduz(im, w, h)


def banner(w: int, h: int) -> Image.Image:
    im, d = _tela(w, h, FUNDO + (255,))
    W, H = w * SS, h * SS
    # malha de fundo: triângulos em grade, mais claros à direita
    passo = H / 5
    for i in range(-1, int(W / passo) + 2):
        for j in range(-1, 6):
            x0, y0 = i * passo + (j % 2) * passo / 2, j * passo
            t = max(0.0, min(1.0, x0 / W))
            a = int(10 + 50 * t)
            cor = tuple(int(FUNDO[c] + (VERDE[c] - FUNDO[c]) * a / 255) for c in range(3))
            d.polygon([(x0, y0), (x0 + passo, y0), (x0 + passo / 2, y0 + passo)], outline=cor, width=SS * 2)
    _rosto(d, W * 0.78, H * 0.5, H * 0.34)
    d.ellipse([W * 0.78 + H * 0.3, H * 0.14, W * 0.78 + H * 0.36, H * 0.20], fill=CORAL)
    return _reduz(im, w, h)


def dialogo(w: int, h: int, tipo: str) -> Image.Image:
    im, d = _tela(w, h)
    W, H = w * SS, h * SS
    m = W * 0.08
    if tipo == "warning":
        d.polygon([(W / 2, m), (W - m, H - m * 1.4), (m, H - m * 1.4)], fill=AMARELO)
        _texto(d, (W / 2, H * 0.6), "!", H * 0.5, FUNDO, "mm")
    else:
        d.ellipse([m, m, W - m, H - m], fill=VERDE if tipo == "info" else CORAL)
        if tipo == "info":
            _texto(d, (W / 2, H * 0.52), "i", H * 0.6, CLARO, "mm")
        else:
            lw = int(W * 0.09)
            a, b = W * 0.33, W * 0.67
            d.line([(a, a), (b, b)], fill=CLARO, width=lw)
            d.line([(a, b), (b, a)], fill=CLARO, width=lw)
    return _reduz(im, w, h)


def mascote(w: int, h: int) -> Image.Image:
    """No lugar da Ada (mascote do Inochi2D): só o rosto de malha, sem personagem."""
    im, d = _tela(w, h)
    _rosto(d, w * SS / 2, h * SS / 2, w * SS * 0.42)
    return _reduz(im, w, h)


def gerar(saida: Path) -> dict:
    saida.mkdir(parents=True, exist_ok=True)
    feito = {}
    for nome, ((w, h), _) in ARQUIVOS.items():
        if nome in ("icon.png", "logo.png", "logo_256.png"):
            im = icone(w, h)
        elif nome == "banner.png":
            im = banner(w, h)
        elif nome == "banner-logo.png":
            im = logo_texto(w, h)
        elif nome == "ui-mascote.png":
            im = mascote(w, h)
        else:
            im = dialogo(w, h, nome[3:-4])
        im.save(saida / nome, optimize=False)
        feito[nome] = im
    feito["icon.png"].save(saida / "inochivtuber.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(saida.iterdir()) if p.suffix in (".png", ".ico")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("acao", choices=("gerar", "verificar"))
    a = ap.parse_args(argv)
    manifesto = ROOT / "docs/b01/manifesto-marca.json"
    if a.acao == "gerar":
        hashes = gerar(SAIDA)
        antigo = json.loads(manifesto.read_text(encoding="utf-8")) if manifesto.is_file() else {}
        doc = {"etapa": "B01", "estado": antigo.get("estado", "rascunho aguardando aprovação do dono (U01)"),
               "aprovacao_dono": antigo.get("aprovacao_dono"),
               "cores_da_interface": antigo.get("cores_da_interface"), "nome": NOME,
               "paleta": {"fundo": "#1E2230", "verde": "#19B3A6", "coral": "#FF6F61", "claro": "#F4F1EA",
                          "amarelo": "#FFC43D"},
               "fonte": "res/NotoSans-Regular.ttf (OFL-1.1)", "pillow": Image.__version__,
               "substitui": {k: v[1] for k, v in ARQUIVOS.items()} | {"inochivtuber.ico": "build-aux/windows/inochi-creator.ico"},
               "sha256": hashes}
        manifesto.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(hashes, indent=1))
        return 0
    doc = json.loads(manifesto.read_text(encoding="utf-8"))
    erros = []
    with tempfile.TemporaryDirectory() as td:
        novo = gerar(Path(td))
    for nome, sha in doc["sha256"].items():
        no_repo = SAIDA / nome
        if not no_repo.is_file() or hashlib.sha256(no_repo.read_bytes()).hexdigest() != sha:
            erros.append(f"{nome}: arquivo do repositório não bate com o manifesto")
        if novo.get(nome) != sha:
            erros.append(f"{nome}: o script não gera mais o mesmo arquivo (Pillow {Image.__version__})")
    for nome, ((w, h), orig) in ARQUIVOS.items():
        if Image.open(SAIDA / nome).size != Image.open(ROOT / orig).size:
            erros.append(f"{nome}: tamanho diferente de {orig}")
    print(json.dumps({"erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
