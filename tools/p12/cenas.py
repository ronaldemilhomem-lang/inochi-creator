"""P12: sequências de teste de corpo e mãos com pose conhecida.

Cada sequência é uma lista de quadros feitos a partir de chaves (quadro, parâmetros) com
interpolação suave. Os parâmetros viram rotações dos ossos (tools/p12/poses.py), o corpo vai
para o lugar na câmera, e cada quadro guarda os pontos verdadeiros projetados e os oclusores.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import math

import numpy as np

import poses as P
from corpo import Corpo, rot_corpo

FPS = 30
W, H, FOV = 640, 480, 43.0
F = (H / 2) / math.tan(math.radians(FOV / 2))
MEIO = (0.0, -0.42, -1.25)     # webcam na mesa: da cabeça ao quadril
LONGE = (0.0, 0.05, -3.4)      # corpo inteiro

PADRAO = {
    "L_elev": 8, "L_frente": 5, "L_cot": 12, "L_tor": 0, "L_pflex": 0,
    "R_elev": 8, "R_frente": 5, "R_cot": 12, "R_tor": 0, "R_pflex": 0,
    "guinada": 0, "inclina": 0, "flexao": 0, "giro": 0, "tronco_incl": 0,
    "cab_guinada": 0, "cab_incl": 0, "cab_aceno": 0,
    "tx": 0.0, "ty": 0.0, "tz": 0.0,
    "Lq": 0, "Lj": 0, "La": 0, "Rq": 0, "Rj": 0, "Ra": 0,
}
DEDOS = P.DEDOS


def curvas_do_gesto(nome: str) -> tuple[list[float], float]:
    g = P.GESTOS[nome]
    c = g.get("curva", 0.0)
    c = [c.get(d, 0.0) for d in DEDOS] if isinstance(c, dict) else [float(c)] * 5
    return c, float(g.get("abertura", 0.0))


def _suave(t: float) -> float:
    return t * t * (3 - 2 * t)


def trilha(n: int, chaves: list[tuple[int, dict]], base: dict | None = None) -> list[dict]:
    """Parâmetros de n quadros. Cada chave fixa valores a partir daquele quadro; entre chaves
    os números andam suavemente. Gestos ("L_gesto"/"R_gesto") viram 5 curvas + abertura."""
    base = dict(PADRAO, **(base or {}))
    for lado in "LR":
        g = base.pop(f"{lado}_gesto", "aberta")
        c, a = curvas_do_gesto(g)
        base.update({f"{lado}_c{k}": c[k] for k in range(5)})
        base[f"{lado}_ab"] = a
    estados = []
    atual = dict(base)
    for q, ch in sorted(chaves, key=lambda x: x[0]):
        ch = dict(ch)
        for lado in "LR":
            if f"{lado}_gesto" in ch:
                c, a = curvas_do_gesto(ch.pop(f"{lado}_gesto"))
                ch.update({f"{lado}_c{k}": c[k] for k in range(5)})
                ch[f"{lado}_ab"] = a
        atual = dict(atual, **ch)
        estados.append((q, dict(atual)))
    if not estados or estados[0][0] > 0:
        estados.insert(0, (0, dict(base) if not estados else dict(estados[0][1])))
    out = []
    for i in range(n):
        k = max(j for j in range(len(estados)) if estados[j][0] <= i)
        q0, a = estados[k]
        if k + 1 < len(estados):
            q1, b = estados[k + 1]
            t = _suave((i - q0) / (q1 - q0)) if q1 > q0 else 1.0
            out.append({key: a[key] + (b[key] - a[key]) * t for key in a})
        else:
            out.append(dict(a))
    return out


def montar(c: Corpo, p: dict, lugar=MEIO):
    rot: dict = {}
    P.braco(c, rot, "L", p["L_elev"], p["L_frente"], p["L_cot"], p["L_tor"], p["L_pflex"])
    P.braco(c, rot, "R", p["R_elev"], p["R_frente"], p["R_cot"], p["R_tor"], p["R_pflex"])
    for lado in "LR":
        P.mao(c, rot, lado, {d: p[f"{lado}_c{k}"] for k, d in enumerate(DEDOS)}, p[f"{lado}_ab"])
    P.cabeca(c, rot, p["cab_guinada"], p["cab_incl"], p["cab_aceno"])
    P.tronco(c, rot, p["giro"], p["tronco_incl"], 0)
    if any(p[k] for k in ("Lq", "Lj", "La")):
        P.perna(c, rot, "L", p["Lq"], p["La"], p["Lj"])
    if any(p[k] for k in ("Rq", "Rj", "Ra")):
        P.perna(c, rot, "R", p["Rq"], p["Ra"], p["Rj"])
    R = rot_corpo(p["guinada"], p["inclina"], p["flexao"])
    t = np.array(lugar) + np.array([p["tx"], p["ty"], p["tz"]])
    return rot, R, t


def projetar(X):
    X = np.asarray(X, dtype=float)
    z = -X[..., 2]
    return np.stack([W / 2 + F * X[..., 0] / z, H / 2 - F * X[..., 1] / z], axis=-1)


# --- oclusores (desenhados por cima do quadro, na imagem) ------------------------------------
def dentro(oclusores, xy) -> np.ndarray:
    xy = np.asarray(xy, dtype=float)
    r = np.zeros(xy.shape[:-1], dtype=bool)
    for o in oclusores:
        x0, y0, x1, y1 = o["ret"]
        r |= (xy[..., 0] >= x0) & (xy[..., 0] <= x1) & (xy[..., 1] >= y0) & (xy[..., 1] <= y1)
    return r


def desenhar(img: np.ndarray, oclusores) -> np.ndarray:
    if not oclusores:
        return img
    out = img.copy()
    for o in oclusores:
        x0, y0, x1, y1 = [int(round(v)) for v in o["ret"]]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1 + 1), min(H, y1 + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        cor = np.array(o["cor"], dtype=np.float32)
        # sombreado leve de cima para baixo e borda mais escura, para não ser um bloco chapado
        ys = np.linspace(1.08, 0.86, y1 - y0, dtype=np.float32)[:, None, None]
        bloco = np.clip(np.broadcast_to(cor[None, None, :] * ys, (y1 - y0, x1 - x0, 3)), 0, 255).copy()
        bloco[:, :2] *= 0.7
        bloco[:, -2:] *= 0.7
        out[y0:y1, x0:x1] = bloco.astype(np.uint8)
    return out


# --- sequências ------------------------------------------------------------------------------
def _seq(nome, tipo, params, lugar=MEIO, oclusores=None, espelho=False, degr="limpo", base=None, notas=""):
    return {"nome": nome, "tipo": tipo, "params": params, "lugar": lugar,
            "oclusores": oclusores or [[] for _ in (params or [])], "espelho": espelho, "degr": degr,
            "base": base, "notas": notas}


def sequencias() -> list[dict]:
    S = []
    # 1) neutro: calibração do corpo (parado, braços soltos, respiração)
    n = 90
    neutro = trilha(n, [(0, {}), (45, {"inclina": 1.0, "cab_aceno": 2}), (89, {"inclina": -0.5, "cab_aceno": 0})])
    S.append(_seq("neutro", "corpo", neutro, notas="calibração: parado de frente, braços soltos"))
    # 2) braços: poses dentro do quadro, inclusive cruzados na frente do corpo
    chaves = [(0, {}),
              (25, {"L_elev": 90, "L_frente": 0, "L_cot": 0, "R_elev": 90, "R_frente": 0, "R_cot": 0}),
              (50, {"L_elev": 140, "L_frente": 15, "L_cot": 20, "R_elev": 60, "R_frente": 10, "R_cot": 90}),
              (75, {"L_elev": 45, "L_frente": 70, "L_cot": 100, "R_elev": 45, "R_frente": 70, "R_cot": 100}),
              (100, {"L_elev": 35, "L_frente": 85, "L_cot": 125, "R_elev": 35, "R_frente": 85, "R_cot": 125, "L_tor": 30, "R_tor": 30}),
              (125, {"L_elev": 80, "L_frente": 40, "L_cot": 140, "R_elev": 15, "R_frente": 20, "R_cot": 30, "L_tor": 60, "R_tor": 0}),
              (150, {"L_elev": 20, "L_frente": 30, "L_cot": 60, "R_elev": 110, "R_frente": 30, "R_cot": 70, "R_tor": 60, "L_tor": 0}),
              (175, {"L_elev": 60, "L_frente": 90, "L_cot": 20, "R_elev": 60, "R_frente": 90, "R_cot": 20, "R_tor": 0}),
              (200, {"L_elev": 100, "L_frente": 10, "L_cot": 90, "R_elev": 100, "R_frente": 10, "R_cot": 90}),
              (225, {}), (239, {})]
    S.append(_seq("bracos", "corpo", trilha(240, chaves), notas="braços: para o lado, para cima, para a frente, cruzados"))
    # 3) tronco e cabeça
    chaves = [(0, {}), (25, {"inclina": 12}), (50, {"inclina": -12}), (75, {"inclina": 0, "guinada": 25, "cab_guinada": 10}),
              (100, {"guinada": -25, "cab_guinada": -10}), (120, {"guinada": 0, "cab_guinada": 30, "flexao": 8}),
              (140, {"cab_guinada": -30, "flexao": 0, "cab_aceno": 15}), (149, {"cab_guinada": 0, "cab_aceno": 0})]
    S.append(_seq("tronco", "corpo", trilha(150, chaves), notas="inclinação e giro do corpo, cabeça"))
    # 4) aceno com a mão (2 Hz)
    ps = []
    for i in range(90):
        a = math.sin(2 * math.pi * 2.0 * i / FPS)
        p = trilha(1, [], {"R_elev": 100, "R_frente": 25, "R_cot": 70 + 25 * a, "R_tor": 40, "R_gesto": "aberta"})[0]
        ps.append(p)
    S.append(_seq("aceno", "corpo", ps, notas="aceno de 2 Hz"))
    # 5) objeto passando na frente (barra vertical, como um microfone)
    pr = trilha(120, [(0, {"L_elev": 45, "L_frente": 60, "L_cot": 80, "R_elev": 45, "R_frente": 60, "R_cot": 80}),
                      (60, {"L_elev": 70, "L_frente": 30, "L_cot": 60, "R_elev": 70, "R_frente": 30, "R_cot": 60}), (119, {})])
    oc = []
    for i in range(120):
        x = -40 + (W + 80) * i / 119
        oc.append([{"ret": (x - 30, 120, x + 30, H), "cor": (70, 70, 76)}])
    S.append(_seq("objeto", "corpo", pr, oclusores=oc, notas="barra de 60 px cruzando a imagem"))
    # 6) mesa: as mãos descem atrás da mesa e voltam
    pm = trilha(120, [(0, {"L_elev": 30, "L_frente": 70, "L_cot": 90, "R_elev": 30, "R_frente": 70, "R_cot": 90}),
                      (30, {"L_elev": 15, "L_frente": 40, "L_cot": 30, "R_elev": 15, "R_frente": 40, "R_cot": 30}),
                      (60, {"L_elev": 10, "L_frente": 30, "L_cot": 10, "R_elev": 10, "R_frente": 30, "R_cot": 10}),
                      (90, {"L_elev": 40, "L_frente": 70, "L_cot": 110, "R_elev": 40, "R_frente": 70, "R_cot": 110}), (119, {})])
    mesa = [{"ret": (0, 330, W, H), "cor": (120, 86, 58)}]
    S.append(_seq("mesa", "corpo", pm, oclusores=[mesa] * 120, notas="mesa cobre o terço de baixo"))
    # 7) sai pela direita e volta
    pz = trilha(180, [(0, {}), (40, {"tx": 0.0}), (70, {"tx": 1.15}), (110, {"tx": 1.15}), (140, {"tx": 0.0}), (179, {})])
    S.append(_seq("saida", "corpo", pz, notas="sai da imagem e volta (perda total e recuperação)"))
    # 8) corpo inteiro, longe: agacha, passo, braços
    pl = trilha(120, [(0, {}), (25, {"Lq": 60, "Lj": 100, "Rq": 60, "Rj": 100, "ty": -0.28, "L_elev": 80, "L_frente": 80, "R_elev": 80, "R_frente": 80}),
                      (50, {"Lq": 0, "Lj": 0, "Rq": 0, "Rj": 0, "ty": 0, "L_elev": 8, "L_frente": 5, "R_elev": 8, "R_frente": 5}),
                      (75, {"Lq": 70, "Lj": 80, "La": 10, "R_elev": 150, "L_elev": 45}),
                      (100, {"Lq": 0, "Lj": 0, "La": 0, "Ra": 25, "R_elev": 8, "L_elev": 8}), (119, {"Ra": 0})])
    S.append(_seq("longe", "corpo", pl, lugar=LONGE, notas="corpo inteiro a 3,4 m"))

    # --- mãos ---
    # mão levantada na frente do peito com a palma para a câmera
    sobe_d = {"R_elev": 35, "R_frente": 75, "R_cot": 130, "R_tor": -90, "R_pflex": -10}
    sobe_e = {"L_elev": 35, "L_frente": 75, "L_cot": 130, "L_tor": -90, "L_pflex": -10}
    # 9) calibração das mãos: aberta e depois fechada, as duas levantadas
    pc = trilha(90, [(0, dict(sobe_d, **sobe_e, R_gesto="aberta", L_gesto="aberta")), (44, {}),
                     (52, {"R_gesto": "punho", "L_gesto": "punho"}), (89, {})])
    S.append(_seq("maos_neutro", "mao", pc, notas="calibração das mãos: aberta 1,5 s e fechada 1,2 s"))
    # 10) gestos da mão direita perto do peito, palma para a câmera, com giro do pulso
    gs = ["aberta", "punho", "aponta", "paz", "joinha", "meia", "garra", "aberta"]
    ch = [(0, dict(sobe_d, R_gesto="aberta"))]
    for k, g in enumerate(gs[1:], start=1):
        ch.append((k * 24 - 8, {"R_gesto": g}))
        ch.append((k * 24, {}))
    # giro do pulso: de lado e de costas, dobrando o pulso
    ch += [(200, {"R_tor": 0}), (215, {"R_tor": 85, "R_pflex": 25}), (230, {"R_pflex": -30}), (239, {"R_pflex": -10})]
    S.append(_seq("gestos", "mao", trilha(240, ch), notas="7 gestos com a palma para a câmera e giro do pulso (mão direita)"))
    # 11) duas mãos, gestos diferentes e cruzando uma na frente da outra
    ch = [(0, dict(sobe_d, **sobe_e, R_gesto="aberta", L_gesto="aberta")),
          (30, {"R_gesto": "paz", "L_gesto": "aponta"}), (60, {"R_gesto": "joinha", "L_gesto": "punho"}),
          (90, {"R_gesto": "aberta", "L_gesto": "aberta", "R_frente": 95, "L_frente": 95, "R_elev": 30, "L_elev": 30}),
          (120, {"R_frente": 110, "L_frente": 110}), (135, {}), (149, {"R_frente": 75, "L_frente": 75, "R_elev": 35, "L_elev": 35})]
    S.append(_seq("duas_maos", "mao", trilha(150, ch), notas="duas mãos; no fim uma cruza na frente da outra"))
    # 12) mão perto da câmera (braço esticado para a frente)
    ch = [(0, {"R_elev": 80, "R_frente": 88, "R_cot": 70, "R_tor": -90, "R_pflex": -15, "R_gesto": "aberta", "tz": 0.15}),
          (30, {"R_gesto": "punho"}), (45, {}), (60, {"R_gesto": "paz"}), (75, {}), (89, {"R_gesto": "aberta"})]
    S.append(_seq("mao_perto", "mao", trilha(90, ch), notas="mão grande na imagem"))
    # 13) dedos tampados e a mão saindo por cima e voltando
    ch = [(0, dict(sobe_d, R_gesto="aberta")), (40, {"R_gesto": "punho"}), (60, {"R_gesto": "aberta"}),
          (80, {}), (100, {"R_elev": 170, "R_frente": 10, "R_cot": 10, "R_tor": 0}), (125, {}),
          (150, dict(sobe_d)), (179, {})]
    po = trilha(180, ch)
    # o cartão cobre a metade de cima dos quatro dedos (posição tirada dos pontos verdadeiros)
    oc = [[{"cobre": ("R", [7, 8, 11, 12, 15, 16, 19, 20]), "margem": 10, "cor": (200, 200, 205)}] if i < 80 else [] for i in range(180)]
    S.append(_seq("mao_oclusao", "mao", po, oclusores=oc, notas="cartão cobre os dedos; depois a mão sai e volta"))
    # 14) espelhadas (como a imagem de prévia de webcam): lado das mãos
    S.append(_seq("gestos_espelho", "mao", None, espelho=True, base="gestos", notas="gestos com a imagem espelhada"))
    S.append(_seq("duas_maos_espelho", "mao", None, espelho=True, base="duas_maos", notas="duas mãos espelhadas"))
    # 15) pouca luz e JPEG
    S.append(_seq("gestos_escuro", "mao", None, degr="escuro", base="gestos", notas="gestos com pouca luz"))
    S.append(_seq("bracos_jpeg", "corpo", None, degr="jpeg", base="bracos", notas="braços em JPEG q40"))
    return S
