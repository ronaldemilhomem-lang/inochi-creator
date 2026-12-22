"""P15: como cada caminho até o OBS compõe o avatar sobre a cena, comparado com o resultado certo.

O Inochi2D desenha com alfa pré-multiplicado (cor já multiplicada pelo alfa). O resultado certo
sobre um fundo é  saida = cor + fundo * (1 - alfa).  Cada caminho abaixo foi re-derivado do
código aberto de quem compõe (nenhum código copiado):

- spout_premultiplicado: plug-in Spout2 do OBS (Off-World-Live/obs-spout2-plugin) no modo
  "Premultiplied Alpha": mistura ONE, INVSRCALPHA, o certo para o Inochi2D;
- spout_convertido: modo "Converted Premultiplied Alpha (legacy)": divide a cor pelo alfa em
  ponto flutuante e mistura como alfa comum (dá o mesmo, a menos de arredondamento);
- spout_padrao: modo "Default": trata a cor como alfa comum, então a cor sai multiplicada pelo
  alfa duas vezes (bordas e partes translúcidas escurecem);
- spout_opaco: modo "Opaque", o padrão do plug-in: ignora o alfa (fundo preto);
- chroma_<cor>: plano B sem Spout2. O editor desenha sobre uma cor sólida e o filtro "Chroma Key"
  do OBS 30 (chroma_key_filter_v2.effect, valores padrão: semelhança 400, suavidade 80,
  derramamento 100) recorta. O filtro mede a distância de croma (Cb, Cr) até a cor-chave, com a
  mesma média de 5 amostras bilineares em volta do pixel, e tira saturação do que sobra perto
  da chave;
- janela_sem_alfa: captura de janela comum: a janela do editor com o fundo dela (cinza), sem
  transparência nenhuma.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import numpy as np

CB = np.array([-0.100644, -0.338572, 0.439216]), 0.501961
CR = np.array([0.439216, -0.398942, -0.040274]), 0.501961
CHAVES = {"verde": (0, 255, 0), "azul": (0, 0, 255), "magenta": (255, 0, 255)}
OBS_SEMELHANCA, OBS_SUAVIDADE, OBS_DERRAMAMENTO = 0.400, 0.080, 0.100
FUNDO_EDITOR = (0.45, 0.45, 0.45)  # cinza qualquer: a captura de janela não tem alfa
VISIVEL = 8 / 255  # erro a partir do qual a diferença aparece na tela


def _bilinear(img: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """Amostra img (H, W, C) deslocada de (dx, dy) pixels, bilinear, presa na borda."""
    h, w = img.shape[:2]
    ys = np.clip(np.arange(h) + dy, 0, h - 1)
    xs = np.clip(np.arange(w) + dx, 0, w - 1)
    y0 = np.floor(ys).astype(int); x0 = np.floor(xs).astype(int)
    y1 = np.minimum(y0 + 1, h - 1); x1 = np.minimum(x0 + 1, w - 1)
    fy = (ys - y0)[:, None, None]; fx = (xs - x0)[None, :, None]
    a = img[y0][:, x0]; b = img[y0][:, x1]; c = img[y1][:, x0]; d = img[y1][:, x1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _dist_croma(rgb: np.ndarray, chave: np.ndarray) -> np.ndarray:
    cb = rgb @ CB[0] + CB[1]
    cr = rgb @ CR[0] + CR[1]
    kcb = chave @ CB[0] + CB[1]
    kcr = chave @ CR[0] + CR[1]
    return np.hypot(cb - kcb, cr - kcr)


def chroma_key_obs(rgb: np.ndarray, chave: tuple[int, int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Filtro Chroma Key do OBS sobre uma imagem opaca (H, W, 3) em 0..1. Devolve (rgb, alfa)."""
    k = np.array(chave, dtype=np.float64) / 255
    # 4 amostras bilineares a meio pixel em volta, com peso 2, mais o centro: média de 9
    d = 2 * (_dist_croma(_bilinear(rgb, -1, -0.5), k) + _dist_croma(_bilinear(rgb, 1, 0.5), k)
             + _dist_croma(_bilinear(rgb, -0.5, 1), k) + _dist_croma(_bilinear(rgb, 0.5, -1), k))
    d = (d + _dist_croma(rgb, k)) / 9
    base = d - OBS_SEMELHANCA
    alfa = np.clip(base / OBS_SUAVIDADE, 0, 1) ** 1.5
    derr = np.clip(base / OBS_DERRAMAMENTO, 0, 1) ** 1.5
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722])
    cor = luma[..., None] + (rgb - luma[..., None]) * derr[..., None]
    return cor, alfa


def compor(prem: np.ndarray, fundo: np.ndarray) -> dict[str, np.ndarray]:
    """prem: (H, W, 4) uint8 pré-multiplicado; fundo: (H, W, 3) em 0..1. Saída de cada caminho."""
    p = prem[..., :3].astype(np.float64) / 255
    a = prem[..., 3:4].astype(np.float64) / 255
    out = {"certo": p + fundo * (1 - a)}
    out["spout_premultiplicado"] = p + fundo * (1 - a)
    reta = np.where(a > 0, p / np.where(a > 0, a, 1), 0)
    out["spout_convertido"] = reta * a + fundo * (1 - a)
    out["spout_padrao"] = p * a + fundo * (1 - a)
    out["spout_opaco"] = p
    out["janela_sem_alfa"] = p + np.array(FUNDO_EDITOR) * (1 - a)
    for nome, chave in CHAVES.items():
        k = np.array(chave, dtype=np.float64) / 255
        tela = np.round((p + k * (1 - a)) * 255) / 255  # o que o editor mostra: 8 bits por canal
        cor, ka = chroma_key_obs(tela, chave)
        out[f"chroma_{nome}"] = cor * ka[..., None] + fundo * (1 - ka[..., None])
    return out


def fundo_teste(h: int, w: int) -> np.ndarray:
    """Cena de jogo genérica: gradiente com xadrez, cores fortes, sem ser cinza."""
    y, x = np.mgrid[0:h, 0:w]
    xadrez = ((x // 24 + y // 24) % 2).astype(np.float64)
    return np.stack([0.15 + 0.7 * x / max(w - 1, 1), 0.25 + 0.5 * xadrez, 0.85 - 0.6 * y / max(h - 1, 1)], axis=-1)


def medir(prem: np.ndarray, fundo: np.ndarray | None = None) -> dict:
    h, w = prem.shape[:2]
    if fundo is None:
        fundo = fundo_teste(h, w)
    a = prem[..., 3]
    regioes = {"interior": a == 255, "borda_translucido": (a > 0) & (a < 255), "fora": a == 0}
    saidas = compor(prem, fundo)
    certo = saidas.pop("certo")
    res: dict = {"pixels": {k: int(v.sum()) for k, v in regioes.items()}, "caminhos": {}}
    for nome, s in saidas.items():
        err = np.abs(s - certo).max(axis=-1)
        linha = {}
        for reg, m in regioes.items():
            if m.any():
                e = err[m]
                linha[reg] = {"medio": round(float(e.mean()) * 255, 3), "p99": round(float(np.percentile(e, 99)) * 255, 2),
                              "visivel_pct": round(float((e > VISIVEL).mean()) * 100, 3)}
        linha["visivel_pct_total"] = round(float((err > VISIVEL).mean()) * 100, 3)
        res["caminhos"][nome] = linha
    return res


def avatar_sintetico(h: int = 360, w: int = 320) -> np.ndarray:
    """Avatar de teste pré-multiplicado e determinístico, com o que costuma dar problema: contorno
    antisserrilhado, fios de cabelo finos e translúcidos, parte semitransparente (óculos), roupa
    verde (some no chroma verde) e detalhe magenta."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    cor = np.zeros((h, w, 3)); alfa = np.zeros((h, w))

    def pinta(cobre: np.ndarray, rgb: tuple[float, float, float], opac: float = 1.0):
        nonlocal cor, alfa
        c = np.clip(cobre, 0, 1)[..., None] * opac
        cor = np.array(rgb) * c + cor * (1 - c)  # cor reta por cima
        alfa[:] = c[..., 0] + alfa * (1 - c[..., 0])

    cx, cy = w / 2, h * 0.38
    pinta(1 - np.clip((np.hypot(x - cx, y - cy) - 90) + 0.5, 0, 1), (0.98, 0.85, 0.75))           # rosto
    pinta(1 - np.clip((np.abs(x - cx) - 80) + 0.5, 0, 1) * 1.0 - (y < h * 0.62), (0.10, 0.62, 0.25))  # roupa verde
    for i in range(14):                                                                              # cabelo
        ang = -1.2 + i * 0.18
        px, py = cx + 95 * np.sin(ang), cy - 95 * np.cos(ang) * 0.6
        dist = np.abs((x - px) * np.cos(ang) + (y - py) * np.sin(ang))
        ao_longo = (x - px) * -np.sin(ang) + (y - py) * np.cos(ang)
        fio = np.clip(1.2 - dist, 0, 1) * ((ao_longo > -10) & (ao_longo < 110))
        pinta(fio, (0.35, 0.22, 0.55), 0.7)
    pinta((np.abs(y - cy + 5) < 14) & (np.abs(np.abs(x - cx) - 38) < 26), (0.6, 0.8, 1.0), 0.35)     # óculos
    pinta(1 - np.clip((np.hypot(x - cx - 50, y - cy - 40) - 10) + 0.5, 0, 1), (0.95, 0.2, 0.75))   # magenta
    prem = np.dstack([cor * alfa[..., None], alfa])
    return np.round(prem * 255).astype(np.uint8)
