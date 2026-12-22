#!/usr/bin/env python3
"""E04 (rascunho): guias anatômicas sobre o manequim da E02, giradas pelos controles da E03.

Guias do rosto (curvas na superfície da cabeça, só a parte virada para a câmera aparece):
- `centro`: linha do meio do rosto (do topo ao queixo, passando por nariz e boca);
- `olhos`, `nariz`, `boca`: linhas horizontais na altura de cada marco;
- `grade`: paralelos e meridianos da cabeça, com densidade escolhida.

Guias do corpo (no plano do corpo, sempre à mostra, como uma régua):
- `centro_corpo`: do topo ao chão, entre os pés;
- `regua_cabecas`: uma linha a cada altura de cabeça, a partir do topo (o jeito de desenhista);
- `ombros`, `quadril`: linhas entre os marcos dos dois lados.

Projeção ortográfica com a câmera de frente (em +Z, olhando para -Z), como na P10: o lado
esquerdo do personagem fica à direita da tela; pixel com y para baixo. O enquadramento é o rosto
(a cabeça ocupa 80% da altura) ou o corpo inteiro (90%).

Toda guia passa pelos marcos de que vem: o teste gira a cabeça e o corpo e confere que cada marco
visível projetado cai sobre a sua guia (menos de 0,5 px numa imagem de 512 px).

Uso: python tools/e04_guias.py [--previa ARQ.png]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import e02_manequins as e2  # noqa: E402
import e03_controles as e3  # noqa: E402

AMOSTRAS = 96
CORES = {"centro": (230, 60, 60), "olhos": (40, 120, 230), "nariz": (40, 170, 90), "boca": (220, 140, 30),
         "grade": (150, 150, 150), "centro_corpo": (230, 60, 60), "regua_cabecas": (120, 120, 200),
         "ombros": (40, 170, 170), "quadril": (170, 80, 170)}
GRADE_MIN, GRADE_MAX = 2, 12


class Cena:
    """Manequim + pose (estado da E03) + enquadramento -> projeção em pixels."""

    def __init__(self, medidas: dict, estado: dict | None = None, largura: int = 512, altura: int = 512,
                 enquadramento: str = "rosto"):
        self.m = e2.validar(medidas)
        self.partes, self.marcos = e2.corpo(self.m)
        self.est = estado or e3.novo()
        self.H = self.m["altura_m"] / self.m["altura_cabecas"]
        (cx, cy, cz), (rx, ry, rz), _ = self.partes["cabeca"]
        self.centro_cab, self.raios = (cx, cy, cz), (rx, ry, rz)
        self.queixo = cy - ry
        self.pescoco = (0.0, self.partes["pescoco"][0][1], 0.0)
        qe, qd = self.marcos["quadril_e"], self.marcos["quadril_d"]
        self.quadril = ((qe[0] + qd[0]) / 2, qe[1], 0.0)
        v = self.est["valores"]
        self.Rc = e3.matriz(v["corpo"]["x"], v["corpo"]["y"], v["corpo"]["z"])
        self.Rh = e3.matriz(v["cabeca"]["x"], v["cabeca"]["y"], v["cabeca"]["z"])
        self.largura, self.altura = largura, altura
        if enquadramento == "rosto":
            alvo_y, alto = cy, 2 * ry / 0.8
        elif enquadramento == "corpo":
            alvo_y, alto = self.m["altura_m"] / 2, self.m["altura_m"] / 0.9
        else:
            raise ValueError(f"enquadramento desconhecido: {enquadramento}")
        self.escala = altura / alto  # px por metro
        self.alvo_y = alvo_y

    # --- mundo
    def no_mundo_corpo(self, p):
        q = [p[i] - self.quadril[i] for i in range(3)]
        r = e3.aplicar(self.Rc, q)
        return tuple(r[i] + self.quadril[i] for i in range(3))

    def no_mundo_cabeca(self, p):
        q = [p[i] - self.pescoco[i] for i in range(3)]
        r = e3.aplicar(self.Rh, q)
        return self.no_mundo_corpo(tuple(r[i] + self.pescoco[i] for i in range(3)))

    def pixel(self, w):
        return (self.largura / 2 + w[0] * self.escala, self.altura / 2 - (w[1] - self.alvo_y) * self.escala)

    def visivel_cabeca(self, p) -> bool:
        """Ponto da superfície da cabeça virado para a câmera (normal girada com z > 0)."""
        n = [(p[i] - self.centro_cab[i]) / self.raios[i] ** 2 for i in range(3)]
        return e3.aplicar(mul_r(self.Rc, self.Rh), n)[2] > 0

    # --- superfície da cabeça
    def ponto_cabeca(self, u: float, v: float):
        """u = longitude (0 = frente), v = latitude (+π/2 = topo)."""
        (cx, cy, cz), (rx, ry, rz) = self.centro_cab, self.raios
        return (cx + rx * math.cos(v) * math.sin(u), cy + ry * math.sin(v), cz + rz * math.cos(v) * math.cos(u))

    def paralelo(self, y: float):
        v = math.asin(max(-1.0, min(1.0, (y - self.centro_cab[1]) / self.raios[1])))
        return [self.ponto_cabeca(-math.pi + 2 * math.pi * k / AMOSTRAS, v) for k in range(AMOSTRAS + 1)]

    def meridiano(self, u: float):
        return [self.ponto_cabeca(u, -math.pi / 2 + math.pi * k / AMOSTRAS) for k in range(AMOSTRAS + 1)]


def mul_r(a, b):
    return e3.mul(a, b)


def _trechos(cena: Cena, pts, cabeca: bool):
    """Pontos 3D -> trechos 2D só com a parte visível (a curva se parte onde some)."""
    def px(p):
        return cena.pixel(cena.no_mundo_cabeca(p) if cabeca else cena.no_mundo_corpo(p))

    def borda(a, b):
        # a visível, b escondido: acha a silhueta entre os dois (a curva não para antes dela)
        for _ in range(30):
            m = tuple((a[i] + b[i]) / 2 for i in range(3))
            a, b = (m, b) if cena.visivel_cabeca(m) else (a, m)
        return a

    out, atual, ant = [], [], None
    for p in pts:
        vis = not cabeca or cena.visivel_cabeca(p)
        if ant is not None and cabeca and vis != ant[1]:
            b = borda(ant[0], p) if ant[1] else borda(p, ant[0])
            if vis:
                atual = [px(b)]
            else:
                atual.append(px(b))
        if not vis:
            if len(atual) > 1:
                out.append(atual)
            atual = []
        else:
            atual.append(px(p))
        ant = (p, vis)
    if len(atual) > 1:
        out.append(atual)
    return out


def guias(cena: Cena, grade: int = 6, quais: set[str] | None = None) -> dict:
    if not GRADE_MIN <= grade <= GRADE_MAX:
        raise ValueError(f"grade {grade} fora de [{GRADE_MIN}, {GRADE_MAX}]")
    g = {}
    mk = cena.marcos
    g["centro"] = _trechos(cena, cena.meridiano(0.0), True)
    for nome, marco in (("olhos", "olho_e"), ("nariz", "nariz"), ("boca", "boca")):
        g[nome] = _trechos(cena, cena.paralelo(mk[marco][1]), True)
    grade_t = []
    for k in range(1, grade):
        v = -math.pi / 2 + math.pi * k / grade
        grade_t += _trechos(cena, cena.paralelo(cena.centro_cab[1] + cena.raios[1] * math.sin(v)), True)
    for k in range(grade * 2):
        grade_t += _trechos(cena, cena.meridiano(2 * math.pi * k / (grade * 2)), True)
    g["grade"] = grade_t
    topo = cena.m["altura_m"]
    g["centro_corpo"] = _trechos(cena, [(0.0, topo, 0.0), (0.0, 0.0, 0.0)], False)
    meia = max(cena.m["ombros"], cena.m["quadril"]) * cena.H * 0.75
    n = int(math.floor(cena.m["altura_cabecas"] + 1e-9))
    g["regua_cabecas"] = [t for k in range(n + 1)
                          for t in _trechos(cena, [(-meia, topo - k * cena.H, 0.0), (meia, topo - k * cena.H, 0.0)], False)]
    g["ombros"] = _trechos(cena, [mk["ombro_d"], mk["ombro_e"]], False)
    g["quadril"] = _trechos(cena, [mk["quadril_d"], mk["quadril_e"]], False)
    if quais is not None:
        g = {k: v for k, v in g.items() if k in quais}
    return g


def marco_na_tela(cena: Cena, nome: str):
    """(pixel, visível) do marco; marcos do rosto giram com a cabeça."""
    p = cena.marcos[nome]
    rosto = nome in ("olho_e", "olho_d", "nariz", "boca", "queixo", "topo", "orelha_e", "orelha_d")
    if rosto:
        return cena.pixel(cena.no_mundo_cabeca(p)), cena.visivel_cabeca(p)
    return cena.pixel(cena.no_mundo_corpo(p)), True


def distancia_a_trechos(pt, trechos) -> float:
    melhor = math.inf
    for t in trechos:
        for a, b in zip(t, t[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            l2 = dx * dx + dy * dy
            s = 0.0 if l2 == 0 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / l2))
            melhor = min(melhor, math.dist(pt, (a[0] + s * dx, a[1] + s * dy)))
    return melhor


# guia -> marcos por onde ela tem de passar
PASSA_POR = {"centro": ["nariz", "boca", "topo"], "olhos": ["olho_e", "olho_d"], "nariz": ["nariz"],
             "boca": ["boca"], "ombros": ["ombro_e", "ombro_d"], "quadril": ["quadril_e", "quadril_d"]}


def conferir(tolerancia: float = 0.5) -> list[str]:
    erros = []
    poses = [(0, 0, 0), (30, 0, 0), (-45, 15, 0), (20, -20, 15), (60, 30, -25), (0, 0, 25)]
    corpos = [(0, 0, 0), (15, -10, 10)]
    for nome, md in e2.PREDEFINICOES.items():
        for cab in poses:
            for crp in corpos:
                est = e3.novo()
                for e, v in zip(e3.EIXOS, cab):
                    e3.definir(est, "cabeca", e, v)
                for e, v in zip(e3.EIXOS, crp):
                    e3.definir(est, "corpo", e, v)
                cena = Cena(md, est, enquadramento="rosto")
                g = guias(cena)
                for guia, marcos in PASSA_POR.items():
                    for mk in marcos:
                        px, vis = marco_na_tela(cena, mk)
                        if not vis:
                            continue
                        d = distancia_a_trechos(px, g[guia])
                        if d > tolerancia:
                            erros.append(f"{nome} cabeça {cab} corpo {crp}: {mk} a {d:.2f} px da guia {guia}")
    return erros


def previa(destino: Path) -> None:
    from PIL import Image, ImageDraw
    poses = [("neutro", (0, 0, 0), "rosto"), ("vira 35°", (35, 0, 0), "rosto"),
             ("acena e inclina", (-20, 20, 15), "rosto"), ("corpo", (0, 0, 0), "corpo")]
    img = Image.new("RGB", (512 * len(poses), 540), (250, 250, 250))
    d = ImageDraw.Draw(img)
    for i, (titulo, cab, enq) in enumerate(poses):
        est = e3.novo()
        for e, v in zip(e3.EIXOS, cab):
            e3.definir(est, "cabeca", e, v)
        cena = Cena(e2.PREDEFINICOES["adulto-feminino"], est, enquadramento=enq)
        for nome, trechos in guias(cena).items():
            if enq == "rosto" and nome in ("centro_corpo", "regua_cabecas", "ombros", "quadril"):
                continue
            if enq == "corpo" and nome == "grade":
                continue
            for t in trechos:
                d.line([(x + 512 * i, y) for x, y in t], fill=CORES[nome], width=1 if nome == "grade" else 3)
        for mk in cena.marcos:
            (x, y), vis = marco_na_tela(cena, mk)
            if vis:
                d.ellipse((x + 512 * i - 4, y - 4, x + 512 * i + 4, y + 4), fill=(0, 0, 0))
        d.text((512 * i + 10, 518), titulo, fill=(0, 0, 0))
    img.save(destino)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--previa"]:
        previa(Path(args[1]))
        return 0
    erros = conferir()
    print(json.dumps({"e04": "ok" if not erros else "falhou", "erros": erros[:20], "total": len(erros)},
                     ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
