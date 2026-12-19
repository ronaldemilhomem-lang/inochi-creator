#!/usr/bin/env python3
"""D01 (rascunho): reconhecer o papel de cada camada (olho, boca, cabelo...) e sugerir parâmetros.

R03 da auditoria: identificar por nome e geometria, dicionário PT-BR/EN/JA, confirmação manual,
sem IA online; meta inicial de 90% em fixtures padronizadas, com amostra assimétrica e nomes fora
do padrão; tudo corrigível à mão.

Como decide:
1. **nome**: o caminho da camada (grupos do PSD/KRA, que o editor já guarda em `layerPath`) vira
   palavras; o dicionário (docs/d01/dicionario.json) procura o papel do mais específico para o mais
   geral (íris antes de olho), primeiro no nome da camada e depois nos grupos acima dela;
2. **lado**: pelo nome (L/R, esq/dir, left/right, 左/右, hidari/migi) ou, se o nome não diz, pela
   posição. Convenção: lado **do personagem**; a camada à esquerda de quem olha é o lado direito;
3. **confiança**: alta quando nome e posição concordam; média quando o papel veio de um grupo ou o
   lado veio só da posição; baixa sem papel ou com nome e posição em conflito. Média e baixa vão
   para a lista de confirmação: nada é ligado sem o usuário ver.

Uso:
  python tools/d01_associar.py check     (dicionário válido e acerto >= meta nas fixtures)
  python tools/d01_associar.py fixtures  (tabela de acertos)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
DIC = ROOT / "docs/d01/dicionario.json"
FIX = ROOT / "docs/d01/fixtures.json"


def carregar(caminho: Path = DIC) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def palavras(texto: str) -> list[str]:
    """minúsculas, sem acento, camelCase e números separados; CJK fica um caractere por palavra."""
    t = unicodedata.normalize("NFKC", texto)
    t = re.sub(r"([a-z])([A-Z])", r"\1 \2", t)
    t = re.sub(r"([A-Za-z])(\d)|(\d)([A-Za-z])", lambda m: " ".join(g for g in m.groups() if g), t)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()
    out = []
    for parte in re.split(r"[\s_\-./\\:|()\[\]]+", t):
        if not parte:
            continue
        buf = ""
        for c in parte:
            if "\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff":
                if buf:
                    out.append(buf); buf = ""
                out.append(c)
            else:
                buf += c
        if buf:
            out.append(buf)
    return out


def _bate(ws: list[str], termos: list[str]) -> bool:
    texto = " " + " ".join(ws) + " "
    junto = "".join(ws)
    for t in termos:
        if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", t):
            if t in junto:
                return True
        elif " " in t:
            if f" {t} " in texto:
                return True
        elif t in ws:
            return True
        elif len(t) >= 4 and re.search(r"[a-z]", t) and junto.startswith(t):
            return True  # "olhoe", "mouthopen": termo colado no começo
    return False


def papel_de(ws: list[str], dic: dict) -> str | None:
    for papel in dic["papeis"]:
        if _bate(ws, papel["termos"]):
            return papel["id"]
    return None


def lado_do_nome(ws: list[str], dic: dict) -> str | None:
    for lado in ("esq", "dir"):
        if any(t in ws for t in dic["lados"][lado]):
            return lado
    junto = "".join(ws)
    # sufixo colado: olhoE, eyeL, ...: só com o papel antes
    m = re.search(r"(?:olho|eye|sobrancelha|brow|orelha|ear|cilio|lash|palpebra|lid|braco|arm|mao|hand)(e|d|l|r)$", junto)
    if m:
        return {"e": "esq", "l": "esq", "d": "dir", "r": "dir"}[m.group(1)]
    return None


def palavras_sobrando(ws: list[str], papel: str | None, dic: dict) -> list[str]:
    """Palavras do nome que nem o papel, nem o lado, nem o enchimento explicam. Termo achado só
    pelo começo ("hairband" -> hair) ou palavra a mais ("目のハイライト") derrubam a confiança."""
    conhecidas = set(dic["enchimento"])
    for t in dic["lados"]["esq"] + dic["lados"]["dir"]:
        conhecidas.add(t)
    termos = next((p["termos"] for p in dic["papeis"] if p["id"] == papel), [])
    cjk = "".join(t for t in termos if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", t))
    for t in termos:
        conhecidas.update(t.split())
    junto = "".join(ws)
    sufixo = re.compile(r"^(?:%s)(?:e|d|l|r)$" % "|".join(re.escape(t) for t in termos if " " not in t) if termos else r"^$")
    return [w for w in ws if w not in conhecidas and not w.isdigit() and w not in cjk
            and not sufixo.match(w) and not (papel is None and junto == "")]


def associar(caminho: str, centro_x: float | None = None, largura: float | None = None,
             dic: dict | None = None) -> dict:
    dic = dic or carregar()
    partes = [p for p in re.split(r"[/\\]", caminho) if p.strip()]
    proprio = palavras(partes[-1]) if partes else []
    acima = [palavras(p) for p in reversed(partes[:-1])]
    papel, de_grupo = papel_de(proprio, dic), False
    if papel is None:
        for ws in acima:
            papel = papel_de(ws, dic)
            if papel:
                de_grupo = True
                break
    lado_nome = lado_do_nome(proprio, dic) or next((l for l in (lado_do_nome(w, dic) for w in acima) if l), None)
    lado_pos = None
    if centro_x is not None and largura:
        dx = (centro_x - largura / 2) / largura
        if abs(dx) > dic["tolerancia_centro"]:
            lado_pos = "dir" if dx < 0 else "esq"  # à esquerda de quem olha = direito do personagem
    par = papel in dic["papeis_em_par"]
    lado = lado_nome or (lado_pos if par else None)
    motivos = []
    if papel is None:
        motivos.append("papel desconhecido")
    if de_grupo:
        motivos.append("papel veio do grupo")
    if par and lado is None:
        motivos.append("lado desconhecido")
    if par and lado_nome is None and lado_pos:
        motivos.append("lado veio só da posição")
    sobra = palavras_sobrando(proprio, papel if not de_grupo else None, dic)
    if sobra:
        motivos.append("palavras não reconhecidas: " + " ".join(sobra))
    if lado_nome and lado_pos and lado_nome != lado_pos and par:
        motivos.append("nome e posição discordam")
    if papel is None or "nome e posição discordam" in motivos or (par and lado is None):
        conf = "baixa"
    elif motivos:
        conf = "media"
    else:
        conf = "alta"
    alvo = f"{papel}_{lado}" if par and lado else papel
    return {"papel": papel, "lado": lado if par else None, "confianca": conf, "motivos": motivos,
            "parametros": dic["parametros"].get(papel, []) if papel else [],
            "confirmar": conf != "alta", "alvo": alvo}


def avaliar(fix: list[dict] | None = None, dic: dict | None = None) -> dict:
    dic = dic or carregar()
    fix = fix if fix is not None else json.loads(FIX.read_text(encoding="utf-8"))["camadas"]
    linhas, certos, errados_sem_aviso = [], 0, []
    for f in fix:
        r = associar(f["caminho"], f.get("centro_x"), f.get("largura"), dic)
        esp = f["esperado"]
        ok = r["papel"] == esp.get("papel") and r["lado"] == esp.get("lado")
        certos += ok
        if not ok and not r["confirmar"]:
            errados_sem_aviso.append(f["caminho"])
        linhas.append({"caminho": f["caminho"], "grupo": f.get("grupo"), "ok": ok, **{k: r[k] for k in ("papel", "lado", "confianca")}})
    por_grupo: dict[str, list[int]] = {}
    for l in linhas:
        g = por_grupo.setdefault(l["grupo"] or "-", [0, 0])
        g[0] += l["ok"]; g[1] += 1
    return {"acerto": round(certos / len(fix), 4), "certos": certos, "total": len(fix),
            "por_grupo": {k: f"{a}/{b}" for k, (a, b) in sorted(por_grupo.items())},
            "errados_sem_aviso": errados_sem_aviso,
            "confirmar": sum(l["confianca"] != "alta" for l in linhas), "linhas": linhas}


def conferir(dic: dict | None = None, fix: list[dict] | None = None) -> list[str]:
    dic = dic or carregar()
    erros = []
    ids = [p["id"] for p in dic["papeis"]]
    if len(ids) != len(set(ids)):
        erros.append("papel repetido no dicionário")
    for p in dic["papeis_em_par"]:
        if p not in ids:
            erros.append(f"papeis_em_par: {p} não existe")
    for p in dic["parametros"]:
        if p not in ids:
            erros.append(f"parametros: {p} não existe")
    r = avaliar(fix, dic)
    if r["acerto"] < dic["meta_acerto"]:
        erros.append(f"acerto {r['acerto']} abaixo da meta {dic['meta_acerto']}")
    if r["errados_sem_aviso"]:
        erros.append(f"erro com confiança alta (sem pedir confirmação): {r['errados_sem_aviso']}")
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["check", "fixtures"])
    a = ap.parse_args(argv)
    r = avaliar()
    if a.cmd == "fixtures":
        for l in r["linhas"]:
            print(("ok  " if l["ok"] else "ERRO"), f"{l['confianca']:5}", l["caminho"], "->", l["papel"], l["lado"])
    erros = conferir() if a.cmd == "check" else []
    print(json.dumps({"etapa": "D01", "acerto": r["acerto"], "total": r["total"], "por_grupo": r["por_grupo"],
                      "confirmar": r["confirmar"], "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
