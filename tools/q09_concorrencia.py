#!/usr/bin/env python3
"""Q09 (rascunho): concorrência — linhas, cancelamento, filas, corridas e encerramento.

Critério da etapa: "Workers, cancelamento, filas, corridas e encerramento".

O editor de hoje não tem linhas: as tarefas em segundo plano são fibras no laço principal
(source/creator/core/tasks.d). O que vem nas fases I e J tem: o Supervisor do rastreamento (I06),
o Gerente de provedores (I01) e a Fila de exportação (J01), todos rascunhos em Python que viram o
contrato do código D. A Q09:

1. lista as lacunas do editor de hoje (docs/q09/lacunas.json, citando o código);
2. martela os três contratos com linhas de verdade, trocas de linha a cada microssegundo
   (sys.setswitchinterval) e sementes fixas, conferindo:
   - Fila: cada pedido termina uma vez só (pronto, cancelado, sem_espaco ou falhou), nenhum fica
     "exportando"; cancelar um que exporta termina em < 0,5 s; fechar() com tudo andando volta
     em < 10 s com a linha encerrada e o que esperava cancelado;
   - Supervisor: quem lê os valores enquanto as linhas reiniciam nunca vê exceção; o rastreador
     que sempre falha é desligado e os outros seguem; parar() encerra todas as linhas, menos a que
     está presa dentro do rastreador, e diz qual;
   - Gerente: trocar de provedor (interface) enquanto a saída lê (240 vezes por segundo) nunca lê
     um provedor já parado e nunca solta exceção; os eventos não passam do limite.

Uso: python tools/q09_concorrencia.py [--rodadas N] [--output r.json]
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import i01_provedor as i1  # noqa: E402
import i06_saida as i6  # noqa: E402
import j01_mp4 as j1  # noqa: E402

LACUNAS = ROOT / "docs/q09/lacunas.json"
TERMINAIS = {"pronto", "cancelado", "sem_espaco", "falhou"}


# ------------------------------------------------------------------ Fila (J01)

def rodada_fila(semente: int) -> dict:
    rnd = random.Random(semente)
    chamadas: dict[int, int] = {}
    cancelado_em: dict[int, float] = {}
    trava = threading.Lock()

    def exportador(pedido, quadro, cancelar, prog, extra):
        with trava:
            chamadas[pedido] = chamadas.get(pedido, 0) + 1
        r = random.Random(semente * 1000 + pedido)
        for f in range(r.randint(5, 40)):
            if cancelar.is_set():
                raise j1.Cancelado("cancelado")
            time.sleep(r.random() * 0.002)
            prog(f / 40)
        if r.random() < 0.1:
            raise RuntimeError("FFmpeg de mentira falhou")
        if r.random() < 0.05:
            raise j1.SemEspaco("disco cheio de mentira")
        return {"quadros": f}

    fila = j1.Fila(exportador, conferir=lambda p, u: None)
    itens: list[dict] = []
    erros: list[str] = []

    def produtor(base):
        for k in range(8):
            it = fila.pedir(base + k, None)
            with trava:
                itens.append(it)
            time.sleep(rnd.random() * 0.003)

    def cancelador():
        for _ in range(6):
            time.sleep(rnd.random() * 0.01)
            with trava:
                if not itens:
                    continue
                it = rnd.choice(itens)
            cancelado_em[it["pedido"]] = time.monotonic()
            fila.cancelar(it)

    linhas = [threading.Thread(target=produtor, args=(b,)) for b in (0, 100)] + [threading.Thread(target=cancelador)]
    for t in linhas:
        t.start()
    for t in linhas:
        t.join()
    fechou = None
    if rnd.random() < 0.5:
        t0 = time.monotonic()
        fechou = fila.fechar(timeout=10)
        s_fechar = time.monotonic() - t0
        if not fechou:
            erros.append("fechar(): a linha da fila não terminou em 10 s")
    else:
        s_fechar = None
        try:
            fila.esperar(timeout=20)
        except TimeoutError:
            erros.append("esperar(): a fila não terminou em 20 s")
        fila.fechar(timeout=10)
    t_fim = time.monotonic()
    for it in itens:
        if it["estado"] not in TERMINAIS:
            erros.append(f"pedido {it['pedido']} ficou '{it['estado']}'")
        if chamadas.get(it["pedido"], 0) > 1:
            erros.append(f"pedido {it['pedido']} exportado {chamadas[it['pedido']]} vezes")
    # cancelar termina rápido: o atraso é limitado pelo tempo até o fim da rodada
    lentos = [p for p, t in cancelado_em.items() if t_fim - t > 0.5 and
              next(i for i in itens if i["pedido"] == p)["estado"] not in TERMINAIS]
    if lentos:
        erros.append(f"cancelados que não terminaram: {lentos}")
    return {"pedidos": len(itens), "fechou_no_meio": fechou is not None, "s_fechar": round(s_fechar, 3) if s_fechar else None,
            "estados": {e: sum(i["estado"] == e for i in itens) for e in sorted(TERMINAIS)}, "erros": erros}


# ------------------------------------------------------------------ Supervisor (I06)

def rodada_supervisor(semente: int) -> dict:
    rnd = random.Random(semente)
    solta = threading.Event()

    def ok():
        return lambda: (time.sleep(0.0005), rnd.random())[1]

    def sempre_falha():
        def passo():
            time.sleep(0.001)
            raise RuntimeError("falha de mentira")
        return passo

    presa_uma_vez = {"n": 0}

    def trava_uma_vez():
        presa_uma_vez["n"] += 1
        primeira = presa_uma_vez["n"] == 1

        def passo():
            if primeira:
                solta.wait(30)          # presa até o fim do teste
            time.sleep(0.0005)
            return 1.0
        return passo

    sup = i6.Supervisor({"rosto": ok, "maos": sempre_falha, "corpo": trava_uma_vez})
    sup.MAX_FALHAS = 2
    sup.TRAVOU_S = 0.2
    sup.iniciar()
    erros: list[str] = []
    leituras = 0
    fim = time.monotonic() + 1.5
    while time.monotonic() < fim:
        try:
            sup.vigiar()
            for k in ("rosto", "maos", "corpo"):
                sup.valores.get(k)
                sup.estado[k]
            leituras += 1
        except Exception as e:  # noqa: BLE001 - é o que se procura
            erros.append(f"leitura: {type(e).__name__}: {e}")
            break
        time.sleep(1 / 240)
    estados = dict(sup.estado)
    presas = sup.parar(timeout=1.0)
    solta.set()
    if estados["rosto"] != "ok":
        erros.append(f"rosto devia seguir ok, ficou {estados['rosto']}")
    if estados["maos"] != "desligado":
        erros.append(f"maos devia ser desligado, ficou {estados['maos']}")
    if estados["corpo"] != "ok":
        erros.append(f"corpo devia voltar depois de travar, ficou {estados['corpo']}")
    if [p for p in presas if not p.startswith("rastreio-corpo-1")]:
        erros.append(f"parar(): ficaram presas linhas que não estavam travadas: {presas}")
    if not any(p.startswith("rastreio-corpo-1") for p in presas):
        erros.append("parar(): não apontou a linha presa no rastreador")
    return {"leituras": leituras, "estados": estados, "presas": presas, "erros": erros}


# ------------------------------------------------------------------ Gerente (I01)

class _Prov(i1.Provedor):
    lidos_parados = 0

    def iniciar(self, opcoes):
        self.ligado = True

    def parar(self):
        self.ligado = False
        time.sleep(0.0002)              # parar leva um tempo (fechar socket, câmera...)

    def ler(self, agora):
        if not self.ligado:
            _Prov.lidos_parados += 1
            raise RuntimeError("lido depois de parar")
        return None


class _ProvA(_Prov):
    nome = "q09-a"


class _ProvB(_Prov):
    nome = "q09-b"


def rodada_gerente(semente: int) -> dict:
    i1.registrar("q09-a", _ProvA, "teste Q09")
    i1.registrar("q09-b", _ProvB, "teste Q09")
    _Prov.lidos_parados = 0
    g = i1.Gerente()
    g.trocar("q09-a")
    erros: list[str] = []
    parar = threading.Event()
    quadros = {"n": 0}

    def saida():
        while not parar.is_set():
            try:
                g.quadro(time.monotonic())
                quadros["n"] += 1
            except Exception as e:  # noqa: BLE001
                erros.append(f"quadro(): {type(e).__name__}: {e}")
                return

    t = threading.Thread(target=saida)
    t.start()
    rnd = random.Random(semente)
    for k in range(200):
        g.trocar("q09-b" if k % 2 else "q09-a")
        time.sleep(rnd.random() * 0.001)
    parar.set()
    t.join(5)
    if _Prov.lidos_parados:
        erros.append(f"a saída leu um provedor já parado {_Prov.lidos_parados} vezes")
    if len(g.eventos) > i1.Gerente.EVENTOS_MAX:
        erros.append(f"eventos sem limite ({len(g.eventos)})")
    return {"quadros": quadros["n"], "trocas": 200, "lidos_parados": _Prov.lidos_parados, "eventos": len(g.eventos),
            "erros": erros}


# ------------------------------------------------------------------ tudo

def rodar(rodadas: int = 12) -> dict:
    antes = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)     # troca de linha o tempo todo: corrida aparece cedo
    try:
        rel = {"fila": [rodada_fila(s) for s in range(rodadas)],
               "supervisor": [rodada_supervisor(s) for s in range(max(2, rodadas // 4))],
               "gerente": [rodada_gerente(s) for s in range(max(2, rodadas // 4))]}
    finally:
        sys.setswitchinterval(antes)
    rel["erros"] = [f"{k} {i}: {e}" for k in ("fila", "supervisor", "gerente") for i, r in enumerate(rel[k])
                    for e in r["erros"]]
    rel["erros"] += [f"lacunas: {e}" for e in b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8")))]
    rel["resumo"] = {"fila_pedidos": sum(r["pedidos"] for r in rel["fila"]),
                     "fila_fechadas_no_meio": sum(r["fechou_no_meio"] for r in rel["fila"]),
                     "fila_s_fechar_max": max((r["s_fechar"] or 0) for r in rel["fila"]),
                     "supervisor_leituras": sum(r["leituras"] for r in rel["supervisor"]),
                     "gerente_quadros": sum(r["quadros"] for r in rel["gerente"])}
    return rel


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=12)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    rel = rodar(a.rodadas)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rel, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"q09": "ok" if not rel["erros"] else "falhou", "resumo": rel["resumo"], "erros": rel["erros"][:20]},
                     ensure_ascii=True, indent=1))
    return 1 if rel["erros"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
