#!/usr/bin/env python3
"""D04 (rascunho): hierarquia de ossos no formato estendido `rig.ivt.json` (versão 1).

A P06 decidiu: ossos avaliados no runtime estendido (FK, IK e skinning a cada quadro), com o
formato guardando por osso o ID, o pai, a origem no quadro do pai, o ângulo de repouso (pose
neutra), o comprimento e o limite; por malha, até 4 pares (osso, peso). Round-trip sem perda (C05).
O editor e o Inochi2D 0.8 não têm ossos: tudo aqui é novo.

Este arquivo é a referência do formato:
- `validar`: IDs, pais, ciclos (com o caminho), números, limites em (-π, π] sobre o desvio da pose
  neutra (convenção da P06), pesos (≤ 4, não negativos, soma 1 ± 0,001, osso existente, nenhum
  vértice sem influência: R08);
- `ordem`: ordem topológica estável (pai antes do filho), a que o runtime usa como índice;
- `canonico`: JSON canônico; ler e escrever de novo dá os mesmos bytes;
- `fk`: quadros no mundo (mesma conta do `tools/p06/ivt_ossos.d`);
- `reparentar` e `remover`: mudam a hierarquia **sem mexer na pose neutra no mundo**; remover
  passa os pesos do osso para o pai e devolve o que mudou (nada some calado).

Uso: python tools/d04_esqueleto.py [rig.ivt.json ...]   (padrão: docs/d04/exemplo.rig.ivt.json)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
EXEMPLO = ROOT / "docs/d04/exemplo.rig.ivt.json"
MAX_INFLUENCIAS = 4
TOL_SOMA = 1e-3


def embrulhar(a: float) -> float:
    t = a - 2 * math.pi * math.floor((a + math.pi) / (2 * math.pi))
    return t + 2 * math.pi if t <= -math.pi else t


def _finito(*xs) -> bool:
    return all(isinstance(x, (int, float)) and math.isfinite(x) for x in xs)


def validar(rig: dict) -> dict:
    erros, avisos = [], []
    if rig.get("formato") != "rig.ivt" or rig.get("versao") != 1:
        erros.append("formato/versão: esperado rig.ivt versão 1")
    ossos = rig.get("ossos", [])
    por_id = {}
    for o in ossos:
        i = o.get("id")
        if not isinstance(i, str) or not i:
            erros.append(f"osso sem id: {o.get('nome')}")
            continue
        if i in por_id:
            erros.append(f"id repetido: {i}")
        por_id[i] = o
        if not _finito(*o.get("origem", [None, None]), o.get("angulo_repouso"), o.get("comprimento")):
            erros.append(f"{i}: origem, ângulo ou comprimento não é número finito")
        elif o["comprimento"] < 0:
            erros.append(f"{i}: comprimento negativo")
        lim = o.get("limite")
        if lim is not None:
            if not (isinstance(lim, list) and len(lim) == 2 and _finito(*lim)):
                erros.append(f"{i}: limite precisa ser [mínimo, máximo]")
            elif not (-math.pi < lim[0] <= lim[1] <= math.pi):
                erros.append(f"{i}: limite fora de (-π, π] ou mínimo > máximo")
    for i, o in por_id.items():
        p = o.get("pai")
        if p is not None and p not in por_id:
            erros.append(f"{i}: pai {p} não existe")
    # ciclos: seguir os pais; se voltar a um já visto no mesmo caminho, é ciclo
    vistos_ciclos: set[frozenset] = set()
    for i in sorted(por_id):
        caminho, atual = [], i
        while atual is not None and atual in por_id:
            if atual in caminho:
                ciclo = caminho[caminho.index(atual):]
                if frozenset(ciclo) not in vistos_ciclos:
                    vistos_ciclos.add(frozenset(ciclo))
                    erros.append("ciclo: " + " -> ".join(ciclo + [atual]))
                break
            caminho.append(atual)
            atual = por_id[atual].get("pai")
    if ossos and not any(o.get("pai") is None for o in ossos):
        erros.append("nenhuma raiz (osso sem pai)")
    # articulação: filho que não nasce na ponta do pai é permitido (ramificação), mas avisado
    for i, o in por_id.items():
        p = o.get("pai")
        if p in por_id and _finito(*o.get("origem", [0, 0])):
            ponta = [por_id[p]["comprimento"], 0.0]
            d = math.dist(o["origem"], ponta)
            if d > 1e-6:
                avisos.append(f"{i}: nasce a {d:.1f} px da ponta de {p}")
    for parte, pw in rig.get("pesos", {}).items():
        inf = pw.get("influencias", [])
        if len(inf) != pw.get("vertices"):
            erros.append(f"pesos {parte}: {len(inf)} linhas para {pw.get('vertices')} vértices")
        for v, linha in enumerate(inf):
            if not linha:
                erros.append(f"pesos {parte}: vértice {v} sem influência")
                continue
            if len(linha) > MAX_INFLUENCIAS:
                erros.append(f"pesos {parte}: vértice {v} com {len(linha)} influências (máx. {MAX_INFLUENCIAS})")
            if any(b not in por_id for b, _ in linha):
                erros.append(f"pesos {parte}: vértice {v} usa osso que não existe")
            if any(w < 0 for _, w in linha):
                erros.append(f"pesos {parte}: vértice {v} com peso negativo")
            if abs(sum(w for _, w in linha) - 1) > TOL_SOMA:
                erros.append(f"pesos {parte}: vértice {v} soma {sum(w for _, w in linha):.4f}")
    return {"valido": not erros, "erros": erros, "avisos": avisos, "ossos": len(ossos)}


def ordem(rig: dict) -> list[str]:
    """Pai antes do filho; irmãos por id (estável). Supõe rig sem ciclo."""
    filhos: dict[str | None, list[str]] = {}
    for o in rig["ossos"]:
        filhos.setdefault(o.get("pai"), []).append(o["id"])
    out, pilha = [], sorted(filhos.get(None, []), reverse=True)
    while pilha:
        i = pilha.pop()
        out.append(i)
        pilha.extend(sorted(filhos.get(i, []), reverse=True))
    return out


def canonico(rig: dict) -> str:
    r = copy.deepcopy(rig)
    pos = {i: k for k, i in enumerate(ordem(r))}
    r["ossos"] = sorted(r["ossos"], key=lambda o: pos[o["id"]])
    for pw in r.get("pesos", {}).values():
        pw["influencias"] = [sorted(l, key=lambda bw: bw[0]) for l in pw["influencias"]]
    return json.dumps(r, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def fk(rig: dict, desvios: dict[str, float] | None = None) -> dict[str, tuple[list[float], float]]:
    desvios = desvios or {}
    por_id = {o["id"]: o for o in rig["ossos"]}
    q: dict[str, tuple[list[float], float]] = {}
    for i in ordem(rig):
        o = por_id[i]
        ang_local = o["angulo_repouso"] + desvios.get(i, 0.0)
        if o.get("pai") is None:
            q[i] = (list(o["origem"]), ang_local)
        else:
            (px, py), pa = q[o["pai"]]
            ox, oy = o["origem"]
            q[i] = ([px + ox * math.cos(pa) - oy * math.sin(pa), py + ox * math.sin(pa) + oy * math.cos(pa)],
                    pa + ang_local)
    return q


def _local(mundo_pos, mundo_ang, pai_q):
    if pai_q is None:
        return list(mundo_pos), mundo_ang
    (px, py), pa = pai_q
    dx, dy = mundo_pos[0] - px, mundo_pos[1] - py
    return [dx * math.cos(-pa) - dy * math.sin(-pa), dx * math.sin(-pa) + dy * math.cos(-pa)], embrulhar(mundo_ang - pa)


def reparentar(rig: dict, osso: str, novo_pai: str | None) -> dict:
    """Troca o pai mantendo a pose neutra no mundo. Recusa ciclo."""
    por_id = {o["id"]: o for o in rig["ossos"]}
    p = novo_pai
    while p is not None:
        if p == osso:
            raise ValueError(f"ciclo: {novo_pai} já descende de {osso}")
        p = por_id[p].get("pai")
    q = fk(rig)
    r = copy.deepcopy(rig)
    o = next(x for x in r["ossos"] if x["id"] == osso)
    o["origem"], o["angulo_repouso"] = _local(q[osso][0], q[osso][1], q[novo_pai] if novo_pai else None)
    o["pai"] = novo_pai
    return r


def remover(rig: dict, osso: str) -> tuple[dict, dict]:
    """Tira o osso: os filhos passam para o avô (pose no mundo igual) e os pesos vão para o avô
    (ou ficam sem dono, o que vira erro de validação, nunca peso zerado calado)."""
    por_id = {o["id"]: o for o in rig["ossos"]}
    avo = por_id[osso].get("pai")
    r = rig
    filhos = [o["id"] for o in rig["ossos"] if o.get("pai") == osso]
    for f in filhos:
        r = reparentar(r, f, avo)
    r = copy.deepcopy(r)
    r["ossos"] = [o for o in r["ossos"] if o["id"] != osso]
    movidos = 0
    for pw in r.get("pesos", {}).values():
        novas = []
        for linha in pw["influencias"]:
            soma: dict[str, float] = {}
            for b, w in linha:
                alvo = avo if b == osso else b
                if b == osso:
                    movidos += 1
                if alvo is not None:
                    soma[alvo] = soma.get(alvo, 0.0) + w
            novas.append([[b, w] for b, w in soma.items()])
        pw["influencias"] = novas
    return r, {"filhos_reparentados": filhos, "pesos_movidos_para": avo, "influencias_movidas": movidos}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    falhou = False
    for caminho in [Path(a) for a in args] or [EXEMPLO]:
        rig = json.loads(caminho.read_text(encoding="utf-8"))
        v = validar(rig)
        rt = v["valido"] and canonico(json.loads(canonico(rig))) == canonico(rig)
        print(json.dumps({"arquivo": caminho.name, **v, "round_trip": rt}, ensure_ascii=False))
        falhou |= not v["valido"] or not rt
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
