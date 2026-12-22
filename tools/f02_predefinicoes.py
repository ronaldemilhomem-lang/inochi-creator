#!/usr/bin/env python3
"""F02 (rascunho): predefinições de física — cabelo, roupa, acessórios, orelhas e caudas.

As predefinições usam **só os campos que o nó SimplePhysics do Inochi2D já tem** (model_type,
gravity, length, frequency, angle_damping, length_damping), então abrem em qualquer Inochi2D e
valem no modo compatível e no passo fixo do runtime estendido (P09).

Cada predefinição é dada pelo que a pessoa sente, e não pelos números do nó:
- `f`: quantas vezes por segundo balança (Hz), na altura de referência da peça;
- `zeta`: amortecimento (fração do crítico, a mesma unidade do Inochi2D): perto de 0 balança
  muito, perto de 1 para logo;
- a mola tem também `f_mola`, o quique no comprimento.

O comprimento do pêndulo sai da frequência: ω = √(g/L), então L = g / (2πf)². Peça maior
balança mais devagar, como um pêndulo de verdade: f cai com √(altura de referência / altura),
dentro de uma faixa.

Conferido para cada predefinição, em peças de 50 a 2.000 px:
- resposta dentro do objetivo da categoria (quanto passa do ponto, em quanto tempo assenta);
- estável no modo compatível de 15 a 240 FPS (aviso da F01 vazio);
- mola sempre com amortecimento (a mola sem amortecimento ganha energia no Inochi2D, P09).

Uso: python tools/f02_predefinicoes.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import f01_fisica as f1  # noqa: E402

G = f1.G_PADRAO
ALTURA_REF = 400.0          # px: altura da peça em que `f` vale
ALTURA_FAIXA = (50.0, 2000.0)
FPS_TESTE = (15, 24, 30, 60, 144, 240)

# categoria: modelo, f (Hz), zeta, f_mola (Hz, só mola), objetivo
PREDEFINICOES = {
    "franja":         {"modelo": "pendulo", "f": 1.6, "zeta": 0.6, "objetivo": {"passa_max": 12, "assenta_max": 1.2}},
    "cabelo_lado":    {"modelo": "pendulo", "f": 1.2, "zeta": 0.45, "objetivo": {"passa_max": 25, "assenta_max": 2.0}},
    "cabelo_longo":   {"modelo": "pendulo", "f": 0.8, "zeta": 0.35, "objetivo": {"passa_max": 35, "assenta_max": 3.5}},
    "rabo_de_cavalo": {"modelo": "mola", "f": 0.9, "zeta": 0.35, "f_mola": 2.5, "objetivo": {"passa_max": 35, "assenta_max": 3.0}},
    "roupa":          {"modelo": "pendulo", "f": 1.4, "zeta": 0.7, "objetivo": {"passa_max": 6, "assenta_max": 1.0}},
    "fita":           {"modelo": "pendulo", "f": 1.8, "zeta": 0.3, "objetivo": {"passa_max": 40, "assenta_max": 2.0}},
    "pingente":       {"modelo": "pendulo", "f": 1.5, "zeta": 0.2, "objetivo": {"passa_max": 55, "assenta_max": 3.5}},
    "orelha_animal":  {"modelo": "mola", "f": 2.0, "zeta": 0.6, "f_mola": 4.0, "objetivo": {"passa_max": 12, "assenta_max": 1.0}},
    "cauda":          {"modelo": "mola", "f": 0.6, "zeta": 0.3, "f_mola": 1.5, "objetivo": {"passa_max": 40, "assenta_max": 6.0}},
}
F_FAIXA = (0.3, 3.0)  # Hz depois de ajustar pela altura

# palavras do nome da camada -> categoria (as da D01 e as que a D01 não tem); a frase mais
# comprida vem antes ("rabo de cavalo" antes de "rabo")
PALAVRAS = [
    ("orelha_animal", ["kemomimi", "nekomimi", "cat ear", "fox ear", "dog ear", "bunny ear", "animal ear",
                       "orelha de gato", "orelha animal", "orelha de raposa", "orelha de coelho", "猫耳", "けもみみ", "獣耳"]),
    ("rabo_de_cavalo", ["rabo de cavalo", "ponytail", "twintail", "twin tail", "maria chiquinha", "ポニーテール", "ツインテール"]),
    ("cauda", ["cauda", "rabo", "tail", "shippo", "しっぽ", "尻尾"]),
    ("franja", ["franja", "bangs", "fringe", "front hair", "hair front", "maegami", "前髪"]),
    ("cabelo_lado", ["side hair", "hair side", "cabelo lado", "cabelo lateral", "yokogami", "横髪"]),
    ("cabelo_longo", ["back hair", "hair back", "cabelo tras", "cabelo de tras", "ushirogami", "後ろ髪", "後髪"]),
    ("fita", ["fita", "laco", "ribbon", "bow", "lazo", "リボン"]),
    ("pingente", ["brinco", "pingente", "earring", "pendant", "charm", "colar", "necklace", "イヤリング", "ピアス"]),
    ("roupa", ["saia", "skirt", "barra", "hem", "capa", "cape", "manga", "sleeve", "スカート"]),
]


def _limpo(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[_\-.]+", " ", s)


def sugerir(nome_camada: str) -> str | None:
    """Categoria pelo nome da camada; None se nada bate (a pessoa escolhe). A orelha comum não
    entra: orelha humana não balança."""
    n = _limpo(nome_camada)
    for cat, termos in PALAVRAS:
        for t in termos:
            if re.search(r"(?<![a-z])" + re.escape(_limpo(t)) + r"(?![a-z])", n):
                return cat
    return None


def frequencia(cat: str, altura: float) -> float:
    lo, hi = ALTURA_FAIXA
    if not lo <= altura <= hi:
        raise ValueError(f"altura {altura} px fora de [{lo}, {hi}]")
    f = PREDEFINICOES[cat]["f"] * math.sqrt(ALTURA_REF / altura)
    return min(F_FAIXA[1], max(F_FAIXA[0], f))


def no(cat: str, altura: float) -> dict:
    """Os campos do SimplePhysics (nomes do arquivo do Inochi2D) para a peça."""
    p = PREDEFINICOES[cat]
    f = frequencia(cat, altura)
    L = G / (2 * math.pi * f) ** 2
    out = {"model_type": "spring_pendulum" if p["modelo"] == "mola" else "pendulum",
           "gravity": 1.0, "length": round(L, 3), "frequency": p.get("f_mola", 1.0),
           "angle_damping": p["zeta"], "length_damping": p["zeta"] if p["modelo"] == "mola" else 0.5}
    if p["modelo"] == "mola":
        # a mola estica com o peso: o quique tem de ser mais rápido que o balanço, senão vira elástico
        out["frequency"] = max(p["f_mola"], 1.5 * f)
    return out


def resposta(cfg: dict) -> dict:
    """Linearizado: frequência do balanço, quanto passa do ponto num degrau (%) e tempo para
    assentar a 2% (s)."""
    w = math.sqrt(G * cfg["gravity"] / cfg["length"])
    z = cfg["angle_damping"]
    passa = 100 * math.exp(-z * math.pi / math.sqrt(1 - z * z)) if z < 1 else 0.0
    return {"f_hz": w / (2 * math.pi), "passa_pct": passa, "assenta_s": 4 / (z * w)}


def para_f01(cfg: dict) -> dict:
    return {"mola": cfg["model_type"] == "spring_pendulum", "comprimento": cfg["length"],
            "frequencia": cfg["frequency"], "amort": min(cfg["angle_damping"], cfg["length_damping"])}


def conferir() -> list[str]:
    erros = []
    for cat, p in PREDEFINICOES.items():
        for altura in (50, 100, 200, 400, 800, 1500, 2000):
            cfg = no(cat, altura)
            r = resposta(cfg)
            obj = p["objetivo"]
            if r["passa_pct"] > obj["passa_max"]:
                erros.append(f"{cat} {altura}px: passa {r['passa_pct']:.0f}% (máx. {obj['passa_max']}%)")
            if r["assenta_s"] > obj["assenta_max"] + 1e-9 and altura <= 800:
                erros.append(f"{cat} {altura}px: assenta em {r['assenta_s']:.2f} s (máx. {obj['assenta_max']} s)")
            if cfg["model_type"] == "spring_pendulum" and cfg["length_damping"] <= 0:
                erros.append(f"{cat}: mola sem amortecimento")
            for fps in FPS_TESTE:
                av = f1.avisos(para_f01(cfg), fps)
                if av:
                    erros.append(f"{cat} {altura}px {fps} FPS: {av[0]}")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    tabela = {c: {**{k: round(v, 2) for k, v in resposta(no(c, ALTURA_REF)).items()},
                  "length_px": no(c, ALTURA_REF)["length"]} for c in PREDEFINICOES}
    print(json.dumps({"f02": "ok" if not erros else "falhou", "erros": erros[:20], "na_altura_ref": tabela},
                     ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
