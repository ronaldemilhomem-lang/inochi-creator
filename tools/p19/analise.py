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


def numero(x, minimo=None, maximo=None):
    return (isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
            and (minimo is None or x >= minimo) and (maximo is None or x <= maximo))


def erro_transporte_cpu(editor):
    """Confere os contadores finais do Spout2 e o modo observado no editor."""
    spout = editor.get("spout")
    if not isinstance(spout, dict) or spout.get("modo_cpu") is not True:
        return "Spout2 sem confirmação do modo CPU"
    enviados = spout.get("enviados")
    falhas = (editor.get("falhas_envio"), spout.get("falhas"))
    if (type(enviados) is not int or enviados <= 0
            or any(type(n) is not int or n != 0 for n in falhas)):
        return "editor/Spout2"
    return None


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
    gpu = [x["gpu3d"] for _, x in linhas if x.get("gpu3d") is not None]
    if gpu:
        out["gpu3d_pct"] = p50p95(gpu)
        out["gpu_memoria_mb_max"] = max(x.get("gpu_dedicada_mb", 0) + x.get("gpu_compartilhada_mb", 0) for _, x in linhas)
    k = inclinacao([(t / 3600, x["privada_mb"]) for t, x in linhas])
    minutos = (linhas[-1][0] - linhas[0][0]) / 60
    out["minutos"] = round(minutos, 1)
    # Uma amostra por segundo. Contar segundos distintos evita aceitar duplicatas.
    out["segundos_com_amostra"] = len({int(t) for t, _ in linhas})
    out["duracao_s"] = linhas[-1][0] - linhas[0][0]
    out["amostras"] = len(linhas)
    # A série permite distinguir picos, patamar de cache e tendência persistente.
    out["memoria_privada_serie_mb"] = [[round(t, 1), x["privada_mb"]]
                                       for i, (t, x) in enumerate(linhas)
                                       if i % 10 == 0 or i == len(linhas) - 1]
    out["memoria_privada_variacao_mb"] = round(linhas[-1][1]["privada_mb"] - linhas[0][1]["privada_mb"], 1)
    out["crescimento_privada_mb_h"] = round(k, 1) if k is not None else None
    return out


def editor(passos: list[dict], editor_rc=None) -> dict:
    fim = next((p for p in passos if p.get("acao") == "spout_fim"), {})
    fases = {f.get("nome"): f for f in fim.get("fases") or [] if isinstance(f, dict)}
    vivo = fases.get("ao_vivo") or {}
    mover = next((p for p in passos if p.get("acao") == "mover" and "quadros_movidos" in p), {})
    out = {"fps": round(vivo["fps"], 1) if vivo.get("fps") else None, "ms_quadro": vivo.get("intervalo_ms"),
           "quadros": vivo.get("quadros"), "ms_desenho_saida": fim.get("ms_desenho"), "ms_envio": fim.get("ms_envio"),
           "falhas_envio": fim.get("falhas"), "parametros_movidos": next(
               (p.get("parametros") for p in passos if p.get("acao") == "mover" and p.get("ok")), None),
           "quadros_movidos": mover.get("quadros_movidos"),
           "spout": fim.get("spout"),
           "passos_com_falha": [p.get("acao") for p in passos if not p.get("ok")]}
    if out["fps"] is None:
        if not passos:
            out["motivo"] = "o editor não gravou o relatório (fechou antes ou não abriu)"
        elif not fim:
            out["motivo"] = "o editor não chegou ao fim do roteiro (sem spout_fim)"
        else:
            out["motivo"] = "o editor terminou sem a fase ao_vivo medida"
        if editor_rc not in (None, 0):
            out["motivo"] += f"; código de saída {editor_rc}"
    return out


def sessao(amostras: dict, passos: list[dict], rastreio: dict, editor_rc=None) -> dict:
    amostras = amostras or {}
    rastreio = rastreio or {}
    a = [x for x in amostras.get("amostras") or [] if isinstance(x, dict)]
    out: dict = {"amostras": len(a), "cpu_pc_pct": p50p95([x["cpu_pc"] for x in a if x.get("cpu_pc") is not None]),
                 "gpu_contadores": amostras.get("gpu_contadores"), "gpu_contadores_erro": amostras.get("gpu_contadores_erro")}
    g = [x["gpu3d_pc"] for x in a if x.get("gpu3d_pc") is not None]
    if g:
        out["gpu3d_pc_pct"] = p50p95(g)
    out["processos"] = {r: processo(a, r) for r in amostras.get("rotulos") or []}
    out["editor"] = editor(passos or [], editor_rc)
    out["rastreio"] = {k: rastreio.get(k) for k in ("fps", "ms_captura_ate_resultado", "ms_entre_quadros", "ms_por_modelo",
                                                    "achou_pct", "fonte", "resolucao", "cpu_processo_pct_do_pc", "memoria_mb", "erro",
                                                    "parcial", "fase", "quadros", "segundos_medidos", "falhas_leitura")
                     if k in rastreio}
    # Checkpoints are diagnostic, never complete sustained measurements.
    if rastreio.get("parcial") or rastreio.get("erro") or rastreio.get("fps") == 0:
        out["rastreio"]["checkpoint"] = dict(out["rastreio"])
        out["rastreio"]["fps"] = None
        out["rastreio"]["ms_captura_ate_resultado"] = None
    lat = (out["rastreio"].get("ms_captura_ate_resultado") or {}).get("p95")
    quadro = (out["editor"].get("ms_quadro") or {}).get("p95")
    # estimativa: o resultado espera até um quadro do editor para aparecer na saída
    out["latencia_estimada_p95_ms"] = round(lat + quadro, 1) if lat is not None and quadro is not None else None
    out["latencia_tipo"] = "estimativa: soma de p95 independentes, sem ligação real câmera-avatar"
    out["faltou"] = faltas(out)
    return out


def faltas(s: dict) -> list[str]:
    """O que a sessão não mediu, em palavras: vira "inconclusiva" nas metas, nunca derruba o relatório."""
    out = []
    r = s.get("rastreio") or {}
    if not r.get("fps"):
        out.append("rastreamento sem FPS" + (f" ({r['erro']})" if r.get("erro") else ""))
    if (r.get("ms_captura_ate_resultado") or {}).get("p95") is None:
        out.append("rastreamento sem latência")
    e = s.get("editor") or {}
    if e.get("fps") is None:
        out.append("editor sem FPS" + (f" ({e['motivo']})" if e.get("motivo") else ""))
    if not s.get("amostras"):
        out.append("sem amostras de CPU e memória")
    elif not (s.get("processos") or {}).get("editor"):
        out.append("sem amostras do editor")
    return out


def _get(d, *chaves):
    """d[c1][c2]... sem quebrar em None ou chave ausente."""
    for c in chaves:
        if not isinstance(d, dict):
            return None
        d = d.get(c)
    return d


def metas(sessoes: list[dict], modelo_pesado: bool) -> dict:
    """Cada meta: aprovada, reprovada ou inconclusiva, no pior caso das sessões.

    Reprovada se alguma sessão com dado reprova. Aprovada só se todas as sessões têm o dado e
    passam. Faltou dado em alguma (e nenhuma reprovou): inconclusiva, com quantas sessões mediram.
    """
    sessoes = [s for s in sessoes if isinstance(s, dict)]

    def nota(f, ok, maior=True, sessoes_validas=None):
        base = sessoes if sessoes_validas is None else sessoes_validas
        v = []
        for s in base:
            try:
                x = f(s)
            except (KeyError, TypeError, AttributeError):
                x = None
            if numero(x):
                v.append(x)
        valor = (max(v) if maior else min(v)) if v else None
        out = {"valor": valor, "sessoes_com_dado": f"{len(v)}/{len(base)}"}
        if valor is None:
            out["resultado"] = "inconclusiva"
        elif not ok(valor):
            out["resultado"] = "reprovada"
        elif len(v) < len(base) or not base:
            out["resultado"] = "inconclusiva"
        else:
            out["resultado"] = "aprovada"
        return out

    def crescimento(s):
        e = _get(s, "processos", "editor") or {}
        duracao = e.get("duracao_s", (e.get("minutos") or 0) * 60)
        if duracao < MIN_MINUTOS_CRESCIMENTO * 60:
            return None
        # Relatórios antigos só registravam a duração e a inclinação.
        if "segundos_com_amostra" in e and e["segundos_com_amostra"] < duracao * 0.9:
            return None
        return e.get("crescimento_privada_mb_h")

    out = {
        "M01_fps_rastreio": nota(lambda s: _get(s, "rastreio", "fps"), lambda v: v >= META_FPS_RASTREIO - TOLERANCIA_FPS,
                                 maior=False),
        "M01_latencia_p95_ms": nota(lambda s: s.get("latencia_estimada_p95_ms"), lambda v: v < META_LATENCIA_P95_MS),
        "M02_cpu_p95_minimo": nota(lambda s: _get(s, "cpu_pc_pct", "p95"), lambda v: v <= META_CPU_MINIMO_PCT),
        "M03_memoria_editor_mb": nota(lambda s: _get(s, "processos", "editor", "memoria_ws_mb_max") if modelo_pesado else None,
                                      lambda v: v <= META_MEMORIA_MODELO_PESADO_MB),
        # crescimento por hora só nas séries longas; sem nenhuma, inconclusiva
        "M03_crescimento_mb_h": nota(crescimento,
                                     lambda v: v <= META_CRESCIMENTO_MB_H, sessoes_validas=sessoes),
    }
    return out


def combinar(sessoes: list[dict]) -> dict:
    """Mediana e pior caso entre as repetições (método das metas: 3 execuções). Sessão sem o dado fica de fora."""
    sessoes = [s for s in sessoes if isinstance(s, dict)]

    def serie(*chaves, maior_melhor=False):
        v = [x for x in (_get(s, *chaves) for s in sessoes) if numero(x)]
        return {"mediana": round(statistics.median(v), 2), "pior": round(min(v) if maior_melhor else max(v), 2), "melhor": round(max(v) if maior_melhor else min(v), 2),
                "sessoes": f"{len(v)}/{len(sessoes)}"} if v else None

    return {
        "rastreio_fps": serie("rastreio", "fps", maior_melhor=True),
        "rastreio_ms_p95": serie("rastreio", "ms_captura_ate_resultado", "p95"),
        "editor_fps": serie("editor", "fps", maior_melhor=True),
        "editor_ms_quadro_p95": serie("editor", "ms_quadro", "p95"),
        "latencia_estimada_p95_ms": serie("latencia_estimada_p95_ms"),
        "cpu_pc_p50": serie("cpu_pc_pct", "p50"),
        "cpu_pc_p95": serie("cpu_pc_pct", "p95"),
        "gpu3d_pc_p95": serie("gpu3d_pc_pct", "p95"),
        "editor_memoria_mb_max": serie("processos", "editor", "memoria_ws_mb_max"),
        "rastreio_memoria_mb_max": serie("processos", "rastreio", "memoria_ws_mb_max"),
    }
