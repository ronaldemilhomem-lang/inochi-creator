#!/usr/bin/env python3
"""E03 (rascunho): controles X/Y/Z da referência 3D — convenção, limites e reset.

Convenção (a mesma da P10 e do rastreamento da P11, agora num lugar só):
- ângulos em graus, como nos programas de VTuber;
- **X vira** a cabeça: com X > 0 o nariz vai para a direita da tela;
- **Y acena**: com Y > 0 o nariz sobe;
- **Z inclina**: com Z > 0 o topo da cabeça vai para a direita da tela;
- R = Rz(-Z) · Rx(-Y) · Ry(X), vetores coluna; eixos do glTF (Y para cima, o personagem olha
  para +Z, o lado esquerdo dele é +X).

Dois grupos: `cabeca` (relativa ao corpo, pivô no pescoço) e `corpo` (pivô no quadril). A cabeça
no mundo é R_corpo · R_cabeca. O que fica aqui:
- `matriz` e `angulos` (ida e volta, com o caso de Y = ±90°, em que X e Z se confundem);
- limites editáveis dentro de um teto fixo; valor fora do limite é preso e **avisado**;
- reset de um eixo, de um grupo ou de tudo;
- passo do teclado (1°, 5° com Shift) e posição normalizada do controle (o limite vira o fim
  do slider); o valor dos parâmetros do modelo é da E06 (L05: 30°/20°/30°), não daqui;
- salvar e carregar com versão.

Uso: python tools/e03_controles.py     (confere a convenção contra a P10 e a P11)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p10"))

VERSAO = 1
EIXOS = ("x", "y", "z")
GRUPOS = ("cabeca", "corpo")
# teto fixo (o usuário não passa disso) e limite padrão (editável dentro do teto)
TETO = {"cabeca": {"x": 90.0, "y": 60.0, "z": 45.0}, "corpo": {"x": 45.0, "y": 30.0, "z": 30.0}}
PADRAO = {"cabeca": {"x": [-60.0, 60.0], "y": [-30.0, 30.0], "z": [-30.0, 30.0]},
          "corpo": {"x": [-30.0, 30.0], "y": [-15.0, 15.0], "z": [-15.0, 15.0]}}
PASSO = {"normal": 1.0, "shift": 5.0}
PARAMETRO = {(g, e): f"{g}.angulo_{e}" for g in GRUPOS for e in EIXOS}


# ---------------------------------------------------------------- matrizes

def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def aplicar(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def matriz(x: float, y: float, z: float):
    """Graus -> matriz de rotação, R = Rz(-z) · Rx(-y) · Ry(x)."""
    return mul(_rz(-math.radians(z)), mul(_rx(-math.radians(y)), _ry(math.radians(x))))


def angulos(m, eps: float = 1e-9) -> tuple[float, float, float]:
    """Matriz -> (x, y, z) em graus, com y em [-90, 90]. Em y = ±90 o X e o Z giram em torno do
    mesmo eixo; fica z = 0 e o giro todo vai para x (decisão documentada)."""
    sb = max(-1.0, min(1.0, m[2][1]))
    b = math.asin(sb)
    if math.sqrt(m[2][0] ** 2 + m[2][2] ** 2) > eps:
        a = math.atan2(-m[2][0], m[2][2])
        c = math.atan2(-m[0][1], m[1][1])
    else:
        c = 0.0
        a = math.atan2(m[0][2], m[0][0])
    return (math.degrees(a), -math.degrees(b), -math.degrees(c))


# ---------------------------------------------------------------- estado dos controles

def novo() -> dict:
    return {"versao": VERSAO, "limites": copy.deepcopy(PADRAO),
            "valores": {g: {e: 0.0 for e in EIXOS} for g in GRUPOS}}


def definir_limite(est: dict, grupo: str, eixo: str, lo: float, hi: float) -> list[str]:
    """Muda o limite dentro do teto. Valor atual fora do novo limite é preso, com aviso."""
    t = TETO[grupo][eixo]
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo > hi:
        raise ValueError(f"{grupo}.{eixo}: limite inválido [{lo}, {hi}]")
    if lo < -t or hi > t:
        raise ValueError(f"{grupo}.{eixo}: limite [{lo}, {hi}] passa do teto ±{t:g}°")
    est["limites"][grupo][eixo] = [float(lo), float(hi)]
    return definir(est, grupo, eixo, est["valores"][grupo][eixo])


def definir(est: dict, grupo: str, eixo: str, valor: float) -> list[str]:
    """Põe um valor; fora do limite é preso no limite e devolve aviso (a interface mostra)."""
    if not math.isfinite(valor):
        raise ValueError(f"{grupo}.{eixo}: valor não é número")
    lo, hi = est["limites"][grupo][eixo]
    v = min(hi, max(lo, float(valor)))
    est["valores"][grupo][eixo] = v
    return [] if v == valor else [f"{grupo}.{eixo}: {valor:g}° preso em {v:g}° (limite [{lo:g}, {hi:g}])"]


def passo(est: dict, grupo: str, eixo: str, direcao: int, shift: bool = False) -> list[str]:
    p = PASSO["shift" if shift else "normal"]
    return definir(est, grupo, eixo, est["valores"][grupo][eixo] + (1 if direcao > 0 else -1) * p)


def reset(est: dict, grupo: str | None = None, eixo: str | None = None) -> None:
    """Volta para a pose neutra (0°). Sem argumento: tudo. Limites não mudam no reset."""
    for g in ([grupo] if grupo else GRUPOS):
        for e in ([eixo] if eixo else EIXOS):
            est["valores"][g][e] = 0.0


def reset_limites(est: dict) -> None:
    est["limites"] = copy.deepcopy(PADRAO)
    for g in GRUPOS:
        for e in EIXOS:
            definir(est, g, e, est["valores"][g][e])


def cabeca_no_mundo(est: dict):
    c, h = est["valores"]["corpo"], est["valores"]["cabeca"]
    return mul(matriz(c["x"], c["y"], c["z"]), matriz(h["x"], h["y"], h["z"]))


def para_parametro(est: dict, grupo: str, eixo: str, faixa_param=(-1.0, 1.0)) -> float:
    """Ângulo -> posição normalizada do controle (o limite vira o extremo). Para o valor do
    parâmetro do modelo use a E06 (tools/e06_sincronizar.py), que segue a L05."""
    lo, hi = est["limites"][grupo][eixo]
    v = est["valores"][grupo][eixo]
    pl, ph = faixa_param
    if v >= 0:
        return (pl + ph) / 2 + (ph - (pl + ph) / 2) * (v / hi if hi > 0 else 0.0)
    return (pl + ph) / 2 - ((pl + ph) / 2 - pl) * (v / lo if lo < 0 else 0.0)


def de_parametro(est: dict, grupo: str, eixo: str, valor: float, faixa_param=(-1.0, 1.0)) -> list[str]:
    pl, ph = faixa_param
    meio = (pl + ph) / 2
    lo, hi = est["limites"][grupo][eixo]
    ang = (valor - meio) / (ph - meio) * hi if valor >= meio else (meio - valor) / (meio - pl) * lo
    return definir(est, grupo, eixo, ang)


def salvar(est: dict) -> str:
    return json.dumps(est, sort_keys=True, indent=1) + "\n"


def carregar(texto: str) -> tuple[dict, list[str]]:
    dado = json.loads(texto)
    if dado.get("versao") != VERSAO:
        raise ValueError(f"versão {dado.get('versao')} (esperado {VERSAO})")
    est, avisos = novo(), []
    for g in GRUPOS:
        for e in EIXOS:
            lo, hi = dado["limites"][g][e]
            definir_limite(est, g, e, lo, hi)
            avisos += definir(est, g, e, dado["valores"][g][e])
    return est, avisos


# ---------------------------------------------------------------- conferência

def conferir() -> list[str]:
    """A convenção daqui bate com as duas que já existem (P10 e P11), feitas sem olhar esta."""
    import cabeca as p10  # tools/p10/cabeca.py
    import p11_rastreamento as p11
    erros = []
    poses = [(x, y, z) for x in (-60, -25, 0, 40, 90) for y in (-30, 0, 15, 60) for z in (-25, 0, 10, 45)]
    for x, y, z in poses:
        r = matriz(x, y, z)
        for nome, outra in (("P10", p10._rot(x, y, z)), ("P11", p11.rot(x, y, z))):
            d = max(abs(r[i][j] - outra[i][j]) for i in range(3) for j in range(3))
            if d > 1e-12:
                erros.append(f"{nome} difere em ({x}, {y}, {z}): {d:.3g}")
                break
        if max(abs(a - b) for a, b in zip(angulos(r), (x, y, z))) > 1e-7:
            erros.append(f"ida e volta falhou em ({x}, {y}, {z}): {angulos(r)}")
    # sentidos da convenção: câmera em +Z olhando para -Z, então +X do mundo é a direita da tela
    nariz = aplicar(matriz(20, 0, 0), (0, 0, 1))
    if not nariz[0] > 0:
        erros.append("X > 0 não leva o nariz para a direita da tela")
    if not aplicar(matriz(0, 20, 0), (0, 0, 1))[1] > 0:
        erros.append("Y > 0 não sobe o nariz")
    if not aplicar(matriz(0, 0, 20), (0, 1, 0))[0] > 0:
        erros.append("Z > 0 não leva o topo para a direita da tela")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"e03": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
