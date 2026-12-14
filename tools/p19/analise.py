"""P19: resumo das sessões ao vivo e comparação com as metas M01, M02 e M03
(docs/qualidade/metas.json). Só biblioteca padrão, para rodar no pacote do dono e nos testes.

Percentis pelo nearest-rank, como manda o método das metas. A primeira parte de cada série (o
aquecimento) já fica fora: o rastreamento descarta sozinho e o amostrador só começa depois.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import math
import statistics

# metas como estão em docs/qualidade/metas.json (provisórias; a P19 calibra no perfil mínimo)
META_FPS_RASTREIO = 30
META_LATENCIA_P95_MS = 100
META_CPU_MINIMO_PCT = 50
META_MEMORIA_MODELO_PESADO_MB = 1.5 * 1024
META_CRESCIMENTO_MB_H = 50
# a webcam entrega "30 FPS" com folga de relógio: 29,5 já é 30 sustentado
TOLERANCIA_FPS = 0.5
# série mais curta que isso não diz nada sobre crescimento por hora
MIN_MINUTOS_CRESCIMENTO = 9


def pct(v: list[float], p: float):
    if not v:
        return None
    s = sorted(v)
    return round(s[max(0, math.ceil(p * len(s)) - 1)], 2)


def p50p95(v: list[float]) -> dict:
    return {"p50": pct(v, 0.5), "p95": pct(v, 0.95), "max": round(max(v), 2) if v else None, "n": len(v)}


def inclinacao(pontos: list[tuple[float, float]]) -> float | None:
    """Mínimos quadrados: unidades de y por unidade de x."""
    if len(pontos) < 3:
        return None
    mx = statistics.fmean(p[0] for p in pontos)
    my = statistics.fmean(p[1] for p in pontos)
    den = sum((p[0] - mx) ** 2 for p in pontos)
    if den == 0:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in pontos) / den


def processo(amostras: list[dict], rotulo: str) -> dict | None:
    linhas = [(a["t"], a[rotulo]) for a in amostras if a.get(rotulo)]
    if not linhas:
        return None
    out = {"cpu_pct_do_pc": p50p95([x["cpu"] for _, x in linhas]),
           "memoria_ws_mb_max": max(x["ws_mb"] for _, x in linhas),
           "memoria_privada_mb_max": max(x["privada_mb"] for _, x in linhas)}
    gpu = [x["gpu3d"] for _, x in linhas if "gpu3d" in x]
    if gpu:
        out["gpu3d_pct"] = p50p95(gpu)
        out["gpu_memoria_mb_max"] = max(x.get("gpu_dedicada_mb", 0) + x.get("gpu_compartilhada_mb", 0) for _, x in linhas)
    k = inclinacao([(t / 3600, x["privada_mb"]) for t, x in linhas])
    minutos = (linhas[-1][0] - linhas[0][0]) / 60
    out["minutos"] = round(minutos, 1)
    out["crescimento_privada_mb_h"] = round(k, 1) if k is not None else None
    return out


def editor(passos: list[dict]) -> dict:
    fim = next((p for p in passos if p.get("acao") == "spout_fim"), {})
    fases = {f["nome"]: f for f in fim.get("fases", [])}
    vivo = fases.get("ao_vivo", {})
    mover = next((p for p in passos if p.get("acao") == "mover" and "quadros_movidos" in p), {})
    return {"fps": round(vivo["fps"], 1) if vivo.get("fps") else None, "ms_quadro": vivo.get("intervalo_ms"),
            "quadros": vivo.get("quadros"), "ms_desenho_saida": fim.get("ms_desenho"), "ms_envio": fim.get("ms_envio"),
            "falhas_envio": fim.get("falhas"), "parametros_movidos": next(
                (p.get("parametros") for p in passos if p.get("acao") == "mover" and p.get("ok")), None),
            "quadros_movidos": mover.get("quadros_movidos"),
            "passos_com_falha": [p.get("acao") for p in passos if not p.get("ok")]}


def sessao(amostras: dict, passos: list[dict], rastreio: dict) -> dict:
    a = amostras.get("amostras", [])
    out: dict = {"amostras": len(a), "cpu_pc_pct": p50p95([x["cpu_pc"] for x in a]),
                 "gpu_contadores": amostras.get("gpu_contadores"), "gpu_contadores_erro": amostras.get("gpu_contadores_erro")}
    g = [x["gpu3d_pc"] for x in a if "gpu3d_pc" in x]
    if g:
        out["gpu3d_pc_pct"] = p50p95(g)
    out["processos"] = {r: processo(a, r) for r in amostras.get("rotulos", [])}
    out["editor"] = editor(passos)
    out["rastreio"] = {k: rastreio.get(k) for k in ("fps", "ms_captura_ate_resultado", "ms_entre_quadros", "ms_por_modelo",
                                                    "achou_pct", "fonte", "resolucao", "cpu_processo_pct_do_pc", "memoria_mb", "erro")
                     if k in rastreio}
    lat = (rastreio.get("ms_captura_ate_resultado") or {}).get("p95")
    quadro = (out["editor"].get("ms_quadro") or {}).get("p95")
    # estimativa: o resultado espera até um quadro do editor para aparecer na saída
    out["latencia_estimada_p95_ms"] = round(lat + quadro, 1) if lat is not None and quadro is not None else None
    return out


def metas(sessoes: list[dict], modelo_pesado: bool) -> dict:
    """Cada meta: aprovada, reprovada ou inconclusiva (sem dados), no pior caso das sessões."""
    def pior(f, maior=True):
        v = [x for x in (f(s) for s in sessoes) if x is not None]
        return (max(v) if maior else min(v)) if v else None

    def nota(valor, ok):
        return {"valor": valor, "resultado": "inconclusiva" if valor is None else ("aprovada" if ok(valor) else "reprovada")}

    fps = pior(lambda s: s["rastreio"].get("fps"), maior=False)
    lat = pior(lambda s: s.get("latencia_estimada_p95_ms"))
    cpu = pior(lambda s: s["cpu_pc_pct"]["p95"])
    mem = pior(lambda s: (s["processos"].get("editor") or {}).get("memoria_ws_mb_max"))
    cres_s = [s for s in sessoes if (s["processos"].get("editor") or {}).get("minutos", 0) >= MIN_MINUTOS_CRESCIMENTO]
    cres = pior(lambda s: s["processos"]["editor"].get("crescimento_privada_mb_h")) if cres_s else None
    out = {
        "M01_fps_rastreio": nota(fps, lambda v: v >= META_FPS_RASTREIO - TOLERANCIA_FPS),
        "M01_latencia_p95_ms": nota(lat, lambda v: v < META_LATENCIA_P95_MS),
        "M02_cpu_p95_minimo": nota(cpu, lambda v: v <= META_CPU_MINIMO_PCT),
        "M03_memoria_editor_mb": nota(mem if modelo_pesado else None, lambda v: v <= META_MEMORIA_MODELO_PESADO_MB),
        "M03_crescimento_mb_h": nota(cres, lambda v: v <= META_CRESCIMENTO_MB_H),
    }
    return out


def combinar(sessoes: list[dict]) -> dict:
    """Mediana e pior caso entre as repetições (método das metas: 3 execuções)."""
    def serie(f):
        v = [x for x in (f(s) for s in sessoes) if x is not None]
        return {"mediana": round(statistics.median(v), 2), "pior": round(max(v), 2), "melhor": round(min(v), 2)} if v else None

    return {
        "rastreio_fps": serie(lambda s: s["rastreio"].get("fps")),
        "rastreio_ms_p95": serie(lambda s: (s["rastreio"].get("ms_captura_ate_resultado") or {}).get("p95")),
        "editor_fps": serie(lambda s: s["editor"].get("fps")),
        "editor_ms_quadro_p95": serie(lambda s: (s["editor"].get("ms_quadro") or {}).get("p95")),
        "latencia_estimada_p95_ms": serie(lambda s: s.get("latencia_estimada_p95_ms")),
        "cpu_pc_p50": serie(lambda s: s["cpu_pc_pct"]["p50"]),
        "cpu_pc_p95": serie(lambda s: s["cpu_pc_pct"]["p95"]),
        "gpu3d_pc_p95": serie(lambda s: (s.get("gpu3d_pc_pct") or {}).get("p95")),
        "editor_memoria_mb_max": serie(lambda s: (s["processos"].get("editor") or {}).get("memoria_ws_mb_max")),
        "rastreio_memoria_mb_max": serie(lambda s: (s["processos"].get("rastreio") or {}).get("memoria_ws_mb_max")),
    }
