#!/usr/bin/env python3
"""I06 (rascunho): OBS e desempenho — saída Spout2, linhas de rastreamento, modo leve,
falhas isoladas e os engasgos do editor.

O que vem antes:
- **P15** (aceita pelo dono): Spout2 com o SDK oficial, **modo CPU como transporte padrão**, OBS em
  "Premultiplied Alpha", espera pela GPU (`FlushWait`) contra quadros cortados, primeiro quadro
  depois de trocar o tamanho é lixo, nome repetido é aceito sem erro, o laço não para quando a
  janela está minimizada, e o editor engasga (buracos de 100 a 430 ms) depois dos 15 min.
- **P12/I04/I05**: rosto 7,6 + corpo 11,8 + mãos 16,4 ms = 36 ms por quadro, mais que 33 ms.

Quatro partes, cada uma conferida aqui:
1. `Saida`: as regras da saída Spout2 que a P15 pediu, como máquina de estados (nome único,
   tamanho trocado sem quadro de lixo, modo registrado, aviso do OBS, laço limitado).
2. `simular_linhas` / `escolher_plano`: rosto, corpo e mãos em linhas; o plano mais leve que cabe
   no orçamento, com o modo leve como última saída.
3. `Supervisor`: cada rastreador numa linha própria; exceção ou travamento num rastreador não para
   a saída nem os outros (reinicia com espera crescente e desiste com aviso).
4. `engasgos`: lê os buracos do teste do dono e o resultado de `tools/i06/gc_pausa.d` (pausa do
   coletor de lixo do D por tamanho de heap).

Uso: python tools/i06_saida.py            (confere tudo)
     python tools/i06_saida.py gc         (compila e roda tools/i06/gc_pausa.d com o ldc2 do PATH)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402

LACUNAS = ROOT / "docs/i06/lacunas.json"
DONO_P15 = ROOT / "docs/evidencias/etapas/dados/p15/dono-2026-12-15-resultado-obs.json"
GC_PROBE = ROOT / "tools/i06/gc_pausa.d"
TEMPO_P12 = {"rosto": 7.6, "corpo": 11.8, "maos": 16.4}     # ms p50, runner Windows
LEVE = {"corpo": 0.5, "maos": 0.5}                         # modo leve: corpo e mãos a meia taxa
AVISO_OBS = ("No OBS, adicione 'Spout2 Capture' e escolha 'InochiVTuber'. Em 'Composite mode', use "
             "'Premultiplied Alpha'. O padrão 'Opaque' deixa o fundo preto.")


# ------------------------------------------------------------------ 1. saída Spout2

class Saida:
    """liga/desliga, nome, tamanho e modo da saída Spout2 (decisões da P15)."""

    def __init__(self, remetentes_existentes=lambda: []):
        self.remetentes = remetentes_existentes   # nomes que o Spout já conhece (SDK: GetSenderList)
        self.ligada = False
        self.nome = "InochiVTuber"
        self.tamanho = (1280, 720)
        self.modo = "cpu"                        # P15, decisão do dono: CPU é o padrão
        self.espera_gpu = True                   # FlushWait nos dois lados (0 quadros cortados)
        self.eventos: list[str] = []

    def ligar(self, nome: str | None = None, modo: str | None = None) -> dict:
        nome = (nome or self.nome).strip() or "InochiVTuber"
        if nome in self.remetentes():
            livre = next(f"{nome} {k}" for k in range(2, 100) if f"{nome} {k}" not in self.remetentes())
            return {"ok": False, "motivo": f"já existe uma saída chamada '{nome}' (o OBS continuaria na "
                                           f"antiga)", "sugestao": livre}
        self.nome, self.modo = nome, (modo or self.modo)
        if self.modo not in ("cpu", "textura"):
            return {"ok": False, "motivo": f"modo desconhecido: {self.modo}"}
        self.ligada = True
        self.eventos.append(f"ligou {self.nome} {self.tamanho[0]}x{self.tamanho[1]} modo={self.modo}")
        return {"ok": True, "aviso_obs": AVISO_OBS, "modo": self.modo, "espera_gpu": self.espera_gpu}

    def desligar(self):
        if self.ligada:
            self.eventos.append("desligou")
        self.ligada = False

    def trocar_tamanho(self, largura: int, altura: int) -> list[str]:
        """o 1º quadro depois da troca chega com lixo (P15): manda um quadro transparente, para,
        troca e volta; desligada, só troca."""
        if not (16 <= largura <= 7680 and 16 <= altura <= 4320):
            raise ValueError(f"tamanho fora da faixa: {largura}x{altura}")
        passos = []
        if self.ligada:
            passos = ["quadro transparente", "parar envio", f"trocar para {largura}x{altura}", "voltar envio",
                      "descartar 1º quadro"]
        else:
            passos = [f"trocar para {largura}x{altura}"]
        self.tamanho = (largura, altura)
        self.eventos.extend(passos)
        return passos

    def registro(self, modo_usado_pelo_sdk: bool | None) -> dict:
        """o que vai para o log: o modo que o SDK usou de fato (P15: ficou em CPU com interop disponível)."""
        usado = None if modo_usado_pelo_sdk is None else ("cpu" if modo_usado_pelo_sdk else "textura")
        return {"pedido": self.modo, "usado": usado, "difere": usado is not None and usado != self.modo,
                "espera_gpu": self.espera_gpu, "nome": self.nome, "tamanho": list(self.tamanho)}


def intervalo_laco(minimizada: bool, saida_ligada: bool, fps_saida: float = 30.0, fps_tela: float = 60.0) -> float:
    """segundos por volta do laço. Minimizada sem saída: 10 qps; com saída: o qps da saída (P15:
    minimizada, o laço ia a 47 qps à toa)."""
    if minimizada:
        return 1.0 / (fps_saida if saida_ligada else 10.0)
    return 1.0 / max(fps_tela, fps_saida if saida_ligada else 0.0)


# ------------------------------------------------------------------ 2. linhas e modo leve

def simular_linhas(plano: dict[str, dict], qps: float = 30.0, segundos: float = 10.0,
                   tempos: dict | None = None) -> dict:
    """plano = {rastreador: {"linha": n, "taxa": 1 | 0.5}}. A câmera entrega a cada 1/qps; cada linha
    processa seus rastreadores um depois do outro e, se estiver ocupada, pula para o quadro mais novo.
    Devolve, por rastreador: qps entregue e latência (câmera -> resultado) p50/p95, em ms."""
    t_ = dict(TEMPO_P12, **(tempos or {}))
    jan = 1000.0 / qps
    linhas: dict[int, list[str]] = {}
    for r, cfg in plano.items():
        linhas.setdefault(cfg["linha"], []).append(r)
    res = {r: {"lat": [], "n": 0} for r in plano}
    n_quadros = int(segundos * qps)
    for _, rs in linhas.items():
        livre = 0.0
        for q in range(n_quadros):
            chega = q * jan
            fila = [r for r in rs if plano[r]["taxa"] >= 1
                    or q % round(1 / plano[r]["taxa"]) == plano[r].get("fase", 0)]
            if not fila or livre > chega + 1e-9:
                continue   # linha ocupada: este quadro é pulado (o próximo é mais novo)
            t = chega
            for r in fila:
                t += t_[r]
                res[r]["lat"].append(t - chega)
                res[r]["n"] += 1
            livre = t
    out = {}
    for r, v in res.items():
        lat = sorted(v["lat"]) or [math.inf]
        out[r] = {"qps": round(v["n"] / segundos, 1), "lat_p50": round(lat[len(lat) // 2], 1),
                  "lat_p95": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))], 1)}
    return out


PLANOS = [
    ("uma linha", {"rosto": {"linha": 0, "taxa": 1}, "corpo": {"linha": 0, "taxa": 1}, "maos": {"linha": 0, "taxa": 1}}),
    ("mãos em linha própria", {"rosto": {"linha": 0, "taxa": 1}, "corpo": {"linha": 0, "taxa": 1},
                               "maos": {"linha": 1, "taxa": 1}}),
    ("três linhas", {"rosto": {"linha": 0, "taxa": 1}, "corpo": {"linha": 1, "taxa": 1}, "maos": {"linha": 2, "taxa": 1}}),
    # modo leve: corpo nos quadros pares e mãos nos ímpares, com o rosto em todos
    ("modo leve", {"rosto": {"linha": 0, "taxa": 1}, "corpo": {"linha": 0, "taxa": LEVE["corpo"], "fase": 0},
                   "maos": {"linha": 0, "taxa": LEVE["maos"], "fase": 1}}),
]


def escolher_plano(nucleos_livres: int, qps: float = 30.0, tempos: dict | None = None,
                   ligados=("rosto", "corpo", "maos")) -> dict:
    """o primeiro plano que cabe: cada rastreador ligado entrega o qps pedido (o modo leve aceita
    metade no corpo e nas mãos) com latência p95 abaixo de 2 quadros, e sem usar mais linhas do que
    núcleos livres. Se nada cabe, o modo leve com aviso."""
    jan = 1000.0 / qps
    for nome, plano in PLANOS:
        plano = {r: c for r, c in plano.items() if r in ligados}
        if len({c["linha"] for c in plano.values()}) > nucleos_livres:
            continue
        r = simular_linhas(plano, qps, 10.0, tempos)
        cabe = all(r[k]["qps"] >= qps * plano[k]["taxa"] * 0.95 and r[k]["lat_p95"] <= 2 * jan for k in plano)
        if cabe:
            return {"plano": nome, "linhas": plano, "medida": r, "aviso": None}
    plano = {r: c for r, c in dict(PLANOS[-1][1]).items() if r in ligados}
    return {"plano": "modo leve", "linhas": plano, "medida": simular_linhas(plano, qps, 10.0, tempos),
            "aviso": "o computador não dá conta de tudo a esse qps: desligue as mãos ou baixe para 24 qps"}


# ------------------------------------------------------------------ 3. falhas isoladas

class Supervisor:
    """cada rastreador numa linha (thread) própria. A saída lê o último valor de cada um e nunca
    espera. Exceção: reinicia depois de 0,1 s, 0,2 s, 0,4 s…; mais de `MAX_FALHAS` em 60 s: desiste e
    avisa. Travado (sem batimento por `TRAVOU_S`): marca perdido e abre outra linha."""
    MAX_FALHAS = 3
    TRAVOU_S = 0.5

    def __init__(self, rastreadores: dict[str, callable], relogio=time.monotonic):
        self.fabricas = rastreadores
        self.relogio = relogio
        self.valores: dict[str, object] = {}
        self.estado = {k: "parado" for k in rastreadores}
        self.falhas: dict[str, list[float]] = {k: [] for k in rastreadores}
        self.batimento: dict[str, float] = {}
        self.geracao = {k: 0 for k in rastreadores}
        self.avisos: dict[str, str] = {}
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._linhas: list[tuple[str, threading.Thread]] = []

    def _rodar(self, nome: str, geracao: int):
        passo = self.fabricas[nome]()
        while not self._parar.is_set() and self.geracao[nome] == geracao:
            try:
                v = passo()
            except Exception as e:  # noqa: BLE001 — isolar é o objetivo
                agora = self.relogio()
                with self._trava:
                    if self.geracao[nome] != geracao:
                        return
                    f = [t for t in self.falhas[nome] if agora - t < 60] + [agora]
                    self.falhas[nome] = f
                    if len(f) > self.MAX_FALHAS:
                        self.estado[nome] = "desligado"
                        self.avisos[nome] = f"{nome} falhou {len(f)} vezes em 1 min ({type(e).__name__}); desligado"
                        return
                    self.estado[nome] = "reiniciando"
                espera = 0.1 * 2 ** (len(f) - 1)
                if self._parar.wait(espera):
                    return
                passo = self.fabricas[nome]()
                continue
            with self._trava:
                if self.geracao[nome] != geracao:
                    return
                self.valores[nome] = v
                self.batimento[nome] = self.relogio()
                self.estado[nome] = "ok"

    def iniciar(self):
        for k in self.fabricas:
            self._abrir(k)

    def _abrir(self, nome):
        with self._trava:
            self.geracao[nome] += 1
            self.batimento[nome] = self.relogio()
            g = self.geracao[nome]
        t = threading.Thread(target=self._rodar, args=(nome, g), daemon=True, name=f"rastreio-{nome}-{g}")
        self._linhas.append((nome, t))
        t.start()

    def vigiar(self):
        """chamado pela saída a cada quadro; não bloqueia."""
        agora = self.relogio()
        for k in self.fabricas:
            with self._trava:
                travou = self.estado[k] in ("ok", "parado") and agora - self.batimento.get(k, agora) > self.TRAVOU_S
            if travou:
                with self._trava:
                    self.estado[k] = "travado"
                    self.avisos[k] = f"{k} parou de responder; abrindo de novo"
                self._abrir(k)   # a linha velha fica para trás (daemon) e é ignorada pela geração

    def parar(self, timeout: float = 1.0) -> list[str]:
        """Q09: pede para parar e espera as linhas, no máximo `timeout` no total. Devolve as que
        ficaram presas (um rastreador travado dentro de passo()); o editor fecha mesmo assim (daemon)
        e avisa qual não respondeu."""
        self._parar.set()
        fim = time.monotonic() + timeout
        presas = []
        for nome, t in self._linhas:
            t.join(max(0.0, fim - time.monotonic()))
            if t.is_alive():
                presas.append(t.name)
        self._linhas = [(n, t) for n, t in self._linhas if t.is_alive()]
        return presas


# ------------------------------------------------------------------ 4. engasgos

def engasgos(dono: dict) -> dict:
    """buracos acima de 100 ms do receptor no teste do dono (P15), por janela de 5 min."""
    b = dono["sessao"]["receptor"]["buracos_acima_de_100ms"]
    janelas: dict[int, int] = {}
    for x in b:
        janelas[int(x["t"] // 300)] = janelas.get(int(x["t"] // 300), 0) + 1
    ate = max(x["t"] for x in b)
    antes15 = sum(1 for x in b if x["t"] < 900)
    depois15 = sum(1 for x in b if x["t"] >= 900)
    return {"guardados": len(b), "cortado_em_s": round(ate, 1),
            "por_5min": {f"{k * 5}-{k * 5 + 5} min": v for k, v in sorted(janelas.items())},
            "por_min_antes_15": round(antes15 / (900 / 60), 2),
            "por_min_depois_15": round(depois15 / ((ate - 900) / 60), 2),
            "maior_ms": max(x["ms"] for x in b),
            "desenho_max_ms": dono["sessao"]["ms_desenho"]["max"]}


def rodar_gc(quadros: int = 2000) -> list[dict] | None:
    """compila e roda tools/i06/gc_pausa.d; None se não há ldc2."""
    ldc = shutil.which("ldc2")
    if not ldc:
        return None
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d) / ("gc_pausa.exe" if sys.platform == "win32" else "gc_pausa")
        subprocess.run([ldc, "-O2", f"-of={exe}", f"-od={d}", str(GC_PROBE)], check=True, cwd=d)
        out = subprocess.run([str(exe), str(quadros)], check=True, capture_output=True, text=True).stdout
    return [json.loads(x) for x in out.splitlines() if x.strip()]


def conferir_gc(linhas: list[dict]) -> list[str]:
    erros = []
    p = {x["heap_mb"]: x for x in linhas if x["forma"] == "ponteiros"}
    s = {x["heap_mb"]: x for x in linhas if x["forma"] == "sem_ponteiros"}
    if not (p[32]["coleta_ms"] < p[128]["coleta_ms"] < p[384]["coleta_ms"]):
        erros.append(f"gc: a pausa não cresce com o heap de ponteiros: {[p[k]['coleta_ms'] for k in sorted(p)]}")
    if max(x["coleta_ms"] for x in s.values()) > 0.2 * p[384]["coleta_ms"]:
        erros.append("gc: heap sem ponteiros deveria custar bem menos")
    return erros


# ------------------------------------------------------------------ conferência

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    # 1. saída
    existentes = ["InochiVTuber"]
    s = Saida(lambda: existentes)
    r = s.ligar()
    if r["ok"] or r.get("sugestao") != "InochiVTuber 2":
        erros.append(f"nome repetido: {r}")
    r = s.ligar("InochiVTuber 2")
    if not r["ok"] or r["modo"] != "cpu" or "Premultiplied" not in r["aviso_obs"] or not r["espera_gpu"]:
        erros.append(f"ligar: {r}")
    passos = s.trocar_tamanho(1920, 1080)
    if passos[0] != "quadro transparente" or "descartar 1º quadro" not in passos:
        erros.append(f"troca de tamanho ligada: {passos}")
    s.desligar()
    if s.trocar_tamanho(1280, 720) != ["trocar para 1280x720"]:
        erros.append("troca de tamanho desligada")
    if not s.registro(True)["difere"] is False or not Saida().registro(False)["difere"]:
        erros.append("registro do modo usado pelo SDK")
    if abs(intervalo_laco(True, True, 30) - 1 / 30) > 1e-9 or abs(intervalo_laco(True, False) - 0.1) > 1e-9:
        erros.append("laço minimizado sem limite")
    # 2. linhas
    um = simular_linhas(PLANOS[0][1])
    if um["maos"]["qps"] >= 29:
        erros.append(f"uma linha deveria perder quadros (36 ms > 33 ms): {um}")
    p = escolher_plano(2)
    if p["plano"] != "mãos em linha própria" or p["medida"]["maos"]["qps"] < 28.5:
        erros.append(f"2 núcleos: {p['plano']} {p['medida']}")
    p = escolher_plano(1)
    if p["plano"] != "modo leve" or p["aviso"]:
        erros.append(f"1 núcleo: {p['plano']} {p['medida']} {p['aviso']}")
    p = escolher_plano(1, ligados=("rosto", "corpo"))
    if p["plano"] != "uma linha":
        erros.append(f"sem mãos, 1 núcleo: {p['plano']}")
    p = escolher_plano(1, tempos={"rosto": 20, "corpo": 30, "maos": 40})
    if not p["aviso"]:
        erros.append("máquina lenta sem aviso")
    # 3. falhas isoladas (linhas de verdade, ~1,5 s)
    erros += conferir_supervisor()
    # 4. engasgos do teste do dono
    e = engasgos(json.loads(DONO_P15.read_text(encoding="utf-8")))
    if not e["por_min_depois_15"] > 3 * e["por_min_antes_15"]:
        erros.append(f"engasgos: {e}")
    return erros


def conferir_supervisor() -> list[str]:
    erros = []
    cont = {"quebra": 0}

    def rosto():
        return lambda: (time.sleep(0.005), "rosto")[1]

    def quebra():
        def passo():
            cont["quebra"] += 1
            time.sleep(0.005)
            if cont["quebra"] in (10, 20):     # duas falhas soltas: reinicia e segue
                raise RuntimeError("câmera sumiu")
            return cont["quebra"]
        return passo

    travou = {"vez": 0}

    def trava():
        travou["vez"] += 1
        primeira = travou["vez"] == 1

        def passo():
            time.sleep(0.005)
            if primeira and time.monotonic() - t0 > 0.3:
                time.sleep(3600)   # trava para sempre
            return "maos"
        return passo

    def sempre_quebra():
        def passo():
            raise ValueError("modelo corrompido")
        return passo

    t0 = time.monotonic()
    sup = Supervisor({"rosto": rosto, "corpo": quebra, "maos": trava, "extra": sempre_quebra})
    sup.iniciar()
    pior = 0.0
    ultimo = time.monotonic()
    while time.monotonic() - t0 < 1.6:
        sup.vigiar()
        _ = dict(sup.valores)          # a saída só lê
        time.sleep(1 / 60)
        agora = time.monotonic()
        pior = max(pior, agora - ultimo)
        ultimo = agora
    sup.parar()
    if pior > 0.1:
        erros.append(f"supervisor: a saída parou {pior * 1000:.0f} ms")
    if sup.estado["rosto"] != "ok":
        erros.append(f"supervisor: rosto {sup.estado['rosto']}")
    if sup.estado["extra"] != "desligado" or "desligado" not in sup.avisos.get("extra", ""):
        erros.append(f"supervisor: quem sempre quebra devia ser desligado: {sup.estado['extra']}")
    if sup.estado["corpo"] not in ("ok", "reiniciando") or cont["quebra"] < 20:
        erros.append(f"supervisor: corpo não voltou ({sup.estado['corpo']}, {cont['quebra']} passos)")
    if travou["vez"] < 2 or sup.estado["maos"] != "ok":
        erros.append(f"supervisor: mãos travadas não foram reabertas ({travou['vez']}, {sup.estado['maos']})")
    return erros


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["gc"]:
        linhas = rodar_gc()
        if linhas is None:
            print(json.dumps({"i06_gc": "sem ldc2 no PATH"}))
            return 1
        erros = conferir_gc(linhas)
        print(json.dumps({"i06_gc": "ok" if not erros else "falhou", "erros": erros, "medidas": linhas},
                         ensure_ascii=True))
        return 1 if erros else 0
    erros = conferir()
    print(json.dumps({"i06": "ok" if not erros else "falhou", "erros": erros,
                      "planos": {n: simular_linhas(p) for n, p in PLANOS},
                      "engasgos_dono": engasgos(json.loads(DONO_P15.read_text(encoding="utf-8")))},
                     ensure_ascii=True))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
