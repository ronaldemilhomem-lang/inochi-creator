#!/usr/bin/env python3
"""F04 (rascunho): visualizar forças — vetores, pivôs e resposta.

Hoje o editor desenha, do nó de física selecionado, só a linha da âncora até o bob
(`SimplePhysics.drawDebug`, magenta). Este rascunho define o que a camada de depuração mostra e
confere que o desenho conta a verdade:

- `forcas`: as acelerações no bob num instante (gravidade, vento com rajada, tração da corda,
  amortecimento) e a resultante. A soma das partes é a aceleração de verdade do bob
  (tangencial L·θ'' mais centrípeta L·ω²): o teste confere a identidade;
- `setas`: cada vetor vira uma seta em pixels, com comprimento proporcional (L/2 para 1 g), teto de
  1,5 L com marca de "cortada", e seta curta demais escondida (nada de seta enganando);
- `pivo`: a âncora, a direção de repouso (para onde a corda aponta parada, com vento e gravidade) e
  o ângulo atual em relação a ela;
- `resposta`: a curva do ângulo depois de um degrau da âncora, com o pico (quanto passou do ponto)
  e o instante em que assenta (2%), para o gráfico do inspetor.

As contas usam o modelo da F03 (o pêndulo do Inochi2D com aceleração vetorial, passo fixo).

Uso: python tools/f04_forcas.py [--previa ARQ.png]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import f02_predefinicoes as f2  # noqa: E402
import f03_vento as f3  # noqa: E402
import b05_desfazer as b5  # noqa: E402

LACUNAS = ROOT / "docs/f04/lacunas.json"

G = f3.G
CORES = {"gravidade": (60, 110, 230), "vento": (40, 170, 120), "tracao": (150, 150, 150),
         "amortecimento": (230, 140, 30), "resultante": (220, 40, 40)}
MIN_PX = 2.0


def forcas(p: f3.Pendulo) -> dict:
    """Acelerações (px/s²) no bob, no estado atual do pêndulo."""
    th, w, L = p.th, p.w, p.L
    ax, ay = p.amb.aceleracao(p.t)
    gx, gy = p.amb.g()
    vx, vy = ax - gx, ay - gy
    t_ = (-math.cos(th), -math.sin(th))          # direção do movimento com θ crescendo
    r_ = (-math.sin(th), math.cos(th))           # da âncora para o bob
    g_mod = G * p.amb.gravidade
    crit = 2 * math.sqrt(abs(g_mod) / L) if g_mod else 2 * math.sqrt(math.hypot(ax, ay) / L)
    amort = -w * p.zeta * crit * L               # aceleração tangencial do amortecimento
    # a corda segura o radial do aplicado e ainda dá a centrípeta
    radial_aplicado = ax * r_[0] + ay * r_[1]
    tracao = -(radial_aplicado + L * w * w)
    out = {"gravidade": (gx, gy), "vento": (vx, vy),
           "tracao": (tracao * r_[0], tracao * r_[1]),
           "amortecimento": (amort * t_[0], amort * t_[1])}
    out["resultante"] = tuple(sum(v[i] for v in out.values()) for i in range(2))
    return out


def aceleracao_real(p: f3.Pendulo) -> tuple[float, float]:
    """L·θ''·t − L·ω²·r: o que o bob acelera de fato."""
    th, w, L = p.th, p.w, p.L
    dd = p._dd(th, w, p.t)
    t_ = (-math.cos(th), -math.sin(th))
    r_ = (-math.sin(th), math.cos(th))
    return (L * dd * t_[0] - L * w * w * r_[0], L * dd * t_[1] - L * w * w * r_[1])


def setas(origem, vetores: dict, L: float) -> list[dict]:
    """Setas em px: L/2 por g, teto 1,5 L ('cortada'), menores que 2 px escondidas."""
    out = []
    for nome, (x, y) in vetores.items():
        mod = math.hypot(x, y)
        px = mod / G * L / 2
        cortada = px > 1.5 * L
        px = min(px, 1.5 * L)
        if px < MIN_PX:
            continue
        ux, uy = x / mod, y / mod
        fim = (origem[0] + ux * px, origem[1] + uy * px)
        ponta = [(fim[0] - 8 * ux + 4 * uy, fim[1] - 8 * uy - 4 * ux), fim,
                 (fim[0] - 8 * ux - 4 * uy, fim[1] - 8 * uy + 4 * ux)]
        out.append({"nome": nome, "de": origem, "ate": fim, "ponta": ponta, "cor": CORES[nome],
                    "g": mod / G, "cortada": cortada})
    return out


def pivo(p: f3.Pendulo, t: float | None = None) -> dict:
    ax, ay = p.amb.aceleracao(p.t if t is None else t)
    repouso = math.degrees(math.atan2(-ax, ay))
    return {"ancora": p.ancora, "repouso_graus": repouso,
            "repouso_ponta": (p.ancora[0] - math.sin(math.radians(repouso)) * p.L,
                              p.ancora[1] + math.cos(math.radians(repouso)) * p.L),
            "desvio_graus": math.degrees(p.th) - repouso}


def resposta(cfg: dict, amb: f3.Ambiente | None = None, degrau_px: float = 20.0, segundos: float = 8.0,
             fps: int = 60) -> dict:
    """Ângulo (graus) depois de um degrau da âncora em t = 0,1 s, com pico e assentamento."""
    amb = amb or f3.Ambiente()
    q = [(i / fps, degrau_px if i / fps >= 0.1 else 0.0, 0.0) for i in range(int(segundos * fps) + 1)]
    p = f3.Pendulo(cfg["length"], cfg["angle_damping"], amb)
    saida = f3.passo_fixo(p, q)
    xs = [b[0] for b in saida]
    passa = max(0.0, (max(xs) - degrau_px) / degrau_px * 100)
    fora = [i for i, x in enumerate(xs) if abs(x - degrau_px) > 0.02 * degrau_px and q[i][0] >= 0.1]
    assenta = (q[fora[-1]][0] + 1 / fps - 0.1) if fora else 0.0
    ang = [f3.angulo(b, (x, y)) for b, (_, x, y) in zip(saida, q)]
    return {"t": [x[0] for x in q], "angulo": ang, "passa_pct": passa, "assenta_s": assenta}


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    amb = f3.Ambiente(direcao_graus=10, vento=(0.15, 0.0), rajada=0.3, semente=4)
    p = f3.Pendulo(180, 0.4, amb)
    # anda o estado com a âncora balançando e confere a identidade em vários instantes
    for _ in range(600):
        p.ancora = (60 * math.sin(2 * math.pi * 0.5 * p.t), 0.0)
        p.tick(f3.PASSO)
        f = forcas(p)
        real = aceleracao_real(p)
        if math.dist(f["resultante"], real) > 1e-6 * G:
            erros.append(f"resultante {f['resultante']} != aceleração real {real}")
            break
    # setas: direção certa, teto e escondidas
    s = setas((0, 0), {"gravidade": (0, G), "vento": (0, 0.001), "resultante": (10 * G, 0)}, 100)
    nomes = {x["nome"]: x for x in s}
    if "vento" in nomes:
        erros.append("seta de 0,001 px deveria sumir")
    if abs(nomes["gravidade"]["ate"][1] - 50) > 1e-9 or not nomes["resultante"]["cortada"]:
        erros.append("escala ou teto das setas errados")
    # resposta: bate com a previsão da F02 em todas as predefinições de pêndulo
    for cat in f2.PREDEFINICOES:
        cfg = f2.no(cat, 400)
        if cfg["model_type"] != "pendulum":
            continue
        r = resposta(cfg)
        lin = f2.resposta(cfg)
        if abs(r["passa_pct"] - lin["passa_pct"]) > 2.5:
            erros.append(f"{cat}: passa {r['passa_pct']:.1f}% contra {lin['passa_pct']:.1f}% da conta")
    return erros


def previa(destino: Path) -> None:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1100, 520), (250, 250, 250))
    d = ImageDraw.Draw(img)
    amb = f3.Ambiente(direcao_graus=0, vento=(0.25, 0.0), rajada=0.2, semente=4)
    p = f3.Pendulo(220, 0.35, amb, ancora=(0.0, 0.0))
    p.bob = (-math.sin(0.5) * 220, math.cos(0.5) * 220)
    for _ in range(40):
        p.tick(f3.PASSO)
    off = (260, 120)

    def T(pt):
        return (pt[0] + off[0], pt[1] + off[1])
    pv = pivo(p)
    d.line([T(p.ancora), T(pv["repouso_ponta"])], fill=(180, 180, 180), width=1)
    d.line([T(p.ancora), T(p.bob)], fill=(200, 60, 200), width=3)
    ax, ay = T(p.ancora)
    d.ellipse((ax - 6, ay - 6, ax + 6, ay + 6), outline=(0, 0, 0), width=2)
    for s in setas(p.bob, forcas(p), p.L):
        d.line([T(s["de"]), T(s["ate"])], fill=s["cor"], width=3)
        d.polygon([T(x) for x in s["ponta"]], fill=s["cor"])
    for i, (nome, cor) in enumerate(CORES.items()):
        d.rectangle((20, 400 + i * 20, 34, 412 + i * 20), fill=cor)
        d.text((40, 400 + i * 20), nome, fill=(0, 0, 0))
    d.text((20, 20), f"desvio do repouso: {pv['desvio_graus']:.1f} graus", fill=(0, 0, 0))
    # gráfico de resposta
    cfg = f2.no("cabelo_longo", 400)
    r = resposta(cfg)
    x0, y0, w, h = 560, 60, 500, 380
    d.rectangle((x0, y0, x0 + w, y0 + h), outline=(120, 120, 120))
    amax = max(abs(a) for a in r["angulo"]) or 1
    pts = [(x0 + t / r["t"][-1] * w, y0 + h / 2 - a / amax * (h / 2 - 10)) for t, a in zip(r["t"], r["angulo"])]
    d.line(pts, fill=(220, 40, 40), width=2)
    d.line([(x0, y0 + h / 2), (x0 + w, y0 + h / 2)], fill=(180, 180, 180))
    xa = x0 + (r["assenta_s"] + 0.1) / r["t"][-1] * w
    d.line([(xa, y0), (xa, y0 + h)], fill=(40, 170, 120))
    d.text((x0, y0 - 40), f"resposta (cabelo longo): passa {r['passa_pct']:.0f}%, assenta em {r['assenta_s']:.1f} s",
           fill=(0, 0, 0))
    img.save(destino)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--previa"]:
        previa(Path(args[1]))
        return 0
    erros = conferir()
    print(json.dumps({"f04": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
