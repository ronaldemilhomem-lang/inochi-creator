#!/usr/bin/env python3
"""E06 (rascunho): sincronizar a referência 3D com os parâmetros do modelo.

Decidido na auditoria (L05): o 3D só gera **valores de parâmetro**. A deformação 2D continua
sendo a interpolação nativa do Inochi2D.
- ângulo X = giro ÷ 30°, ângulo Y = aceno ÷ 20°, ângulo Z = inclinação ÷ 30°;
- tudo limitado a −1…1, com escalas configuráveis;
- aceite: girar o manequim a 30° leva o parâmetro X exatamente a 1,0.

O rascunho acrescenta:
- `ligar`: acha no modelo os parâmetros de ângulo pelo nome (inclusive o 2D "Yaw-Pitch" do
  Inochi2D). Nome desconhecido fica de fora e é listado; dois candidatos para o mesmo eixo é
  conflito e **não** liga nenhum (a pessoa escolhe);
- `para_modelo`: estado da E03 -> valores dos parâmetros na faixa de cada um, com aviso de
  saturação (ângulo além da escala);
- `do_modelo`: o caminho de volta (o parâmetro mexe na referência), preso nos limites da E03;
- `de_rastreamento`: a cabeça no mundo (rastreador) vira ângulo da cabeça relativo ao corpo, que
  é o que o parâmetro do modelo mede;
- ida e volta estável: aplicar duas vezes dá o mesmo resultado (sem vaivém entre 3D e 2D).

Sinal: por padrão, X > 0 (nariz para a direita da tela, E03) leva o parâmetro para o máximo. Se
um modelo usar o sentido contrário, a ligação tem `inverter`. Conferir o sentido nos modelos reais
(Aka, Midori) fica para quando a E06 abrir.

Uso: python tools/e06_sincronizar.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import e03_controles as e3  # noqa: E402

ESCALA_PADRAO = {"x": 30.0, "y": 20.0, "z": 30.0}  # L05
ESCALA_FAIXA = (5.0, 90.0)

# padrões de nome -> (grupo, eixo); "yaw-pitch" é um parâmetro 2D (eixo 0 = X, eixo 1 = Y)
_CORPO = re.compile(r"body|corpo|torso|体")
_PADROES = [
    (re.compile(r"yaw[\s_-]*pitch"), ("x", "y")),
    (re.compile(r"\byaw\b|angle[\s_]*x\b|angulo[\s_.]*x\b|anglex|角度\s*x"), ("x",)),
    (re.compile(r"\bpitch\b|angle[\s_]*y\b|angulo[\s_.]*y\b|angley|角度\s*y"), ("y",)),
    (re.compile(r"\broll\b|angle[\s_]*z\b|angulo[\s_.]*z\b|anglez|角度\s*z"), ("z",)),
]


def validar_escala(escala: dict) -> dict:
    out = {}
    for e in e3.EIXOS:
        v = escala.get(e, ESCALA_PADRAO[e])
        if not (isinstance(v, (int, float)) and math.isfinite(v) and ESCALA_FAIXA[0] <= v <= ESCALA_FAIXA[1]):
            raise ValueError(f"escala {e}: {v} fora de {ESCALA_FAIXA}")
        out[e] = float(v)
    return out


def normalizar(angulo: float, escala: float) -> tuple[float, bool]:
    v = angulo / escala
    return max(-1.0, min(1.0, v)), abs(v) > 1.0


def ligar(parametros: list[dict]) -> tuple[dict, list[str]]:
    """parametros: [{"nome", "faixas": [[min, max], ...]}] (1 faixa = 1D, 2 = 2D).
    Devolve {(grupo, eixo): {"parametro", "componente", "min", "max", "inverter"}} e avisos."""
    candidatos: dict[tuple, list] = {}
    avisos = []
    for p in parametros:
        nome = p["nome"].lower()
        grupo = "corpo" if _CORPO.search(nome) else "cabeca"
        for padrao, eixos in _PADROES:
            if padrao.search(nome):
                if len(eixos) > len(p["faixas"]):
                    avisos.append(f"{p['nome']}: parece {'/'.join(eixos)} mas tem {len(p['faixas'])} eixo(s)")
                    break
                for k, e in enumerate(eixos):
                    lo, hi = p["faixas"][k]
                    candidatos.setdefault((grupo, e), []).append(
                        {"parametro": p["nome"], "componente": k, "min": float(lo), "max": float(hi), "inverter": False})
                break
    ligacoes = {}
    for chave in [(g, e) for g in e3.GRUPOS for e in e3.EIXOS]:
        c = candidatos.get(chave, [])
        if len(c) == 1:
            ligacoes[chave] = c[0]
        elif len(c) > 1:
            avisos.append(f"{chave[0]}.{chave[1]}: {len(c)} candidatos ({', '.join(x['parametro'] for x in c)}); "
                          "nenhum ligado, escolha um")
        elif chave[0] == "cabeca":
            avisos.append(f"cabeca.{chave[1]}: o modelo não tem parâmetro para este eixo")
    return ligacoes, avisos


def _no_parametro(v: float, lig: dict) -> float:
    if lig["inverter"]:
        v = -v
    return lig["min"] + (v + 1) / 2 * (lig["max"] - lig["min"])


def _do_parametro(x: float, lig: dict) -> float:
    span = lig["max"] - lig["min"]
    v = 2 * (x - lig["min"]) / span - 1 if span else 0.0
    v = max(-1.0, min(1.0, v))
    return -v if lig["inverter"] else v


def para_modelo(est: dict, ligacoes: dict, escala: dict | None = None) -> tuple[dict, list[str]]:
    """Estado da E03 -> {parametro: [valor por componente]} e avisos de saturação."""
    esc = validar_escala(escala or {})
    valores: dict[str, list] = {}
    avisos = []
    for (g, e), lig in sorted(ligacoes.items()):
        v, sat = normalizar(est["valores"][g][e], esc[e])
        if sat:
            avisos.append(f"{g}.{e}: {est['valores'][g][e]:g}° passa de {esc[e]:g}°; parâmetro no extremo")
        comp = valores.setdefault(lig["parametro"], [None, None])
        comp[lig["componente"]] = _no_parametro(v, lig)
    return {k: [x for x in v if x is not None] for k, v in valores.items()}, avisos


def do_modelo(est: dict, ligacoes: dict, valores: dict, escala: dict | None = None) -> list[str]:
    """Valores dos parâmetros -> ângulos da referência (presos nos limites da E03, com aviso)."""
    esc = validar_escala(escala or {})
    avisos = []
    for (g, e), lig in sorted(ligacoes.items()):
        vs = valores.get(lig["parametro"])
        if vs is None or lig["componente"] >= len(vs):
            continue
        avisos += e3.definir(est, g, e, _do_parametro(vs[lig["componente"]], lig) * esc[e])
    return avisos


def de_rastreamento(est: dict, cabeca_mundo, corpo_mundo) -> list[str]:
    """Matrizes do rastreador -> ângulos da E03 (corpo no mundo; cabeça relativa ao corpo)."""
    avisos = []
    rel = e3.mul(tuple(zip(*corpo_mundo)), cabeca_mundo)  # Rc^T · Rh_mundo
    for g, m in (("corpo", corpo_mundo), ("cabeca", rel)):
        for e, v in zip(e3.EIXOS, e3.angulos(m)):
            avisos += e3.definir(est, g, e, v)
    return avisos


# ---------------------------------------------------------------- conferência

MODELO_EXEMPLO = [
    {"nome": "Head:: Yaw-Pitch", "faixas": [[-1, 1], [-1, 1]]},
    {"nome": "Head:: Roll", "faixas": [[-1, 1]]},
    {"nome": "Body:: Yaw", "faixas": [[-10, 10]]},
    {"nome": "Eye:: Left:: Blink", "faixas": [[0, 1]]},
]


def conferir() -> list[str]:
    erros = []
    lig, _ = ligar(MODELO_EXEMPLO)
    est = e3.novo()
    e3.definir(est, "cabeca", "x", 30)
    vals, _ = para_modelo(est, lig)
    if vals["Head:: Yaw-Pitch"][0] != 1.0:
        erros.append(f"aceite L05: 30° de giro deu {vals['Head:: Yaw-Pitch'][0]!r}, esperado 1.0")
    for e, ang in (("y", 20), ("z", 30)):
        est = e3.novo()
        e3.definir(est, "cabeca", e, ang)
        vals, _ = para_modelo(est, lig)
        v = vals["Head:: Yaw-Pitch"][1] if e == "y" else vals["Head:: Roll"][0]
        if v != 1.0:
            erros.append(f"{e}: {ang}° deu {v!r}, esperado 1.0")
    # ida e volta estável
    est = e3.novo()
    for g, e, v in (("cabeca", "x", 12.5), ("cabeca", "y", -7.0), ("cabeca", "z", 4.0), ("corpo", "x", 6.0)):
        e3.definir(est, g, e, v)
    v1, _ = para_modelo(est, lig)
    est2 = e3.novo()
    do_modelo(est2, lig, v1)
    v2, _ = para_modelo(est2, lig)
    if any(abs(a - b) > 1e-12 for k in v1 for a, b in zip(v1[k], v2[k])):
        erros.append("ida e volta 3D -> parâmetro -> 3D mudou os valores")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"e06": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
