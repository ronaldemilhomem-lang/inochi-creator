#!/usr/bin/env python3
"""F01 (rascunho): auditoria da física original — linha de base e modelo de passo de tempo.

A P09 já comparou motores e decidiu (ADR da P09): arquivo antigo continua com a física do
Inochi2D sem mudança; o runtime estendido usa os mesmos modelos em passo fixo de 1/240 s. Este
rascunho fecha o que a F01 pede antes de mexer: **a linha de base** e **o modelo de tempo**.

1. `passos_sdk(dt)`: o laço de tempo do `SimplePhysics.updateDriver` (float32): passo do quadro
   limitado a 10 s **só por cima**, quebrado em passos de 0,01 s e o resto.
2. `amplificacao(cfg, fps)`: o modo compatível usa RK4 explícito. Linearizando o pêndulo
   (ω = √(g/L), amortecimento ζ·2ω) e a mola (ω = 2πf, mesmo ζ), a amplificação de um quadro é o
   produto de R(hλ) dos passos, com R(z) = 1 + z + z²/2 + z³/6 + z⁴/24. Acima de 1, o passo é
   instável. Na linha de base (336 casos da réplica da P09), essa conta acha **todos** os 120 casos
   que travam ou divergem, com 5 alarmes a mais e nenhum caso perdido. Serve de aviso no editor
   sem mudar o arquivo, como a P09 pediu.
3. `avisos(cfg, fps)`: o aviso de instabilidade e o de mola sem amortecimento (ganha energia, P09).
4. `relogio(dt)`: proposta de relógio seguro para o runtime estendido e o editor: dt negativo vira
   0 (o relógio voltou) e dt longo vira o máximo (engasgo), sempre com aviso.

Uso: python tools/f01_fisica.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import cmath
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402

BASELINE = ROOT / "docs/f01/baseline.json"
LACUNAS = ROOT / "docs/f01/auditoria.json"
G_PADRAO = 9.8 * 1000  # puppet.physics.gravity × pixelsPerMeter (padrão do Inochi2D)
DT_MAX_SEGURO = 0.25   # proposta: mais que isso é engasgo, e a física não tenta alcançar


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def passos_sdk(dt: float) -> list[float]:
    """Os passos que o SDK dá num quadro de `dt` segundos (mesma conta em float32):
    `h = min(dt, 10); while (h > 0.01) { tick(0.01); h -= 0.01; } tick(h);`
    Repare: dt negativo não é barrado e vira um passo para trás."""
    h = f32(min(dt, 10.0))
    out = []
    while h > f32(0.01):
        out.append(f32(0.01))
        h = f32(h - f32(0.01))
    out.append(h)
    return out


def _R(z: complex) -> complex:
    return 1 + z + z * z / 2 + z ** 3 / 6 + z ** 4 / 24


def _modos(w: float, zeta: float) -> list[complex]:
    s = cmath.sqrt(zeta * zeta - 1)
    return [w * (-zeta + s), w * (-zeta - s)]


def amplificacao(cfg: dict, fps: float, g: float = G_PADRAO) -> float:
    """Maior |∏ R(hλ)| de um quadro, nos modos linearizados do nó."""
    hs = passos_sdk(1.0 / fps)
    zeta = cfg.get("amort", 0.5)
    if cfg.get("comprimento", 100.0) <= 0:
        return math.inf  # g/L infinito: todo passo dá número não finito e é desfeito
    modos = []
    if cfg.get("mola"):
        modos += _modos(2 * math.pi * cfg["frequencia"], zeta)
        modos += _modos(math.sqrt(g / cfg.get("comprimento", 100.0)), zeta)
    else:
        modos += _modos(math.sqrt(g / cfg["comprimento"]), zeta)
    return max(abs(math.prod(_R(h * l) for h in hs)) for l in modos)


def avisos(cfg: dict, fps: float, g: float = G_PADRAO) -> list[str]:
    out = []
    if cfg.get("comprimento", 100.0) <= 0:
        out.append("comprimento 0: o nó congela (todo passo é desfeito) e a mola nem acompanha a âncora; "
                   "use pelo menos 1 px")
        return out
    a = amplificacao(cfg, fps, g)
    if a > 1 + 1e-9:
        out.append(f"instável no modo compatível a {fps:g} FPS (amplificação {a:.3g} por quadro): "
                   "o nó pode travar ou explodir; diminua o amortecimento ou a frequência, ou use o passo fixo")
    if cfg.get("mola") and cfg.get("amort", 0.5) == 0:
        out.append("mola sem amortecimento ganha energia no Inochi2D (P09); use amortecimento > 0 ou a mola corrigida")
    return out


def relogio(dt: float, maximo: float = DT_MAX_SEGURO) -> tuple[float, list[str]]:
    """Relógio seguro (proposta): nunca negativo, nunca maior que `maximo`."""
    if not math.isfinite(dt):
        return 0.0, ["passo de tempo não é número; quadro sem física"]
    if dt < 0:
        return 0.0, [f"relógio voltou {-dt:.3f} s; quadro sem física"]
    if dt > maximo:
        return maximo, [f"engasgo de {dt:.3f} s; física anda só {maximo:g} s"]
    return dt, []


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    tab = {}
    for mola, comp, freq, amort, fps, desfecho in base["casos"]:
        cfg = {"mola": mola, "comprimento": comp, "frequencia": freq, "amort": amort}
        pred = amplificacao(cfg, fps) > 1 + 1e-9
        real = desfecho in ("trava", "diverge")
        tab[(pred, real)] = tab.get((pred, real), 0) + 1
        if real and not pred:
            erros.append(f"instável sem aviso: {cfg} a {fps:g} FPS ({desfecho})")
        if mola and amort == 0 and not any("energia" in a for a in avisos(cfg, fps)):
            erros.append(f"mola sem amortecimento sem aviso: {cfg}")
    alarmes = tab.get((True, False), 0)
    if alarmes > 10:
        erros.append(f"{alarmes} alarmes falsos (máximo 10)")
    if passos_sdk(-2.0) != [f32(-2.0)]:
        erros.append("modelo de tempo: dt negativo deveria virar um passo para trás, como no SDK")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    acertos = sum(1 for m, c, f, a, fps, d in base["casos"]
                  if d in ("trava", "diverge") and amplificacao({"mola": m, "comprimento": c, "frequencia": f, "amort": a}, fps) > 1)
    print(json.dumps({"f01": "ok" if not erros else "falhou", "instaveis_avisados": acertos,
                      "instaveis": base["contagem"].get("trava", 0) + base["contagem"].get("diverge", 0),
                      "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
