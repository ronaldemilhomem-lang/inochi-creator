#!/usr/bin/env python3
"""F05 (rascunho): ajustar o solver — elasticidade, amortecimento e estabilidade.

A P09 decidiu: o modo compatível fica bit a bit igual ao Inochi2D; o runtime estendido usa os
mesmos modelos em passo fixo de 1/240 s, com a mola corrigida como opção. Este rascunho define
como o runtime estendido ajusta a mola e o amortecimento, e prova que o ajuste não perde
estabilidade. Nada aqui muda o arquivo antigo.

1. **Elasticidade.** No SDK, o comprimento de repouso da mola é `L - g/k`. Se a frequência da mola
   for menor que a do balanço (√(g/L)/2π), esse repouso fica **negativo** e a mola empurra o bob
   através da âncora; o inspetor deixa a frequência ir até 0,01 Hz. Aqui a elasticidade é dada
   pelo quanto a peça estica parada com o próprio peso (`estica`, fração de L), de 4% a 44%. A
   frequência da mola sai disso: `f_mola = f_balanço / √estica`, sempre ≥ 1,5 × o balanço.
2. **Amortecimento.** O amortecimento original da mola gira a velocidade com uma "rotação" que não
   é rotação (o sinal de um termo está trocado), e por isso em certas direções ele **empurra** em vez
   de frear: injeta energia. A versão corrigida (a da P09) separa velocidade radial e tangencial e
   nunca injeta. A pessoa escolhe o quanto a peça passa do ponto (%) e o ζ sai da fórmula do
   segundo grau; o mínimo na mola é ζ = 0,05 (sem atrito, RK4 deriva energia).
3. **Estabilidade.** O passo fixo de 1/240 s é dividido em `subpassos(cfg)` iguais (1 a 16), o
   menor número em que todo modo linearizado do nó tem |R(hλ)| ≤ 1 no RK4. Como depende só dos
   parâmetros, o resultado continua determinístico. Parâmetros que pediriam mais de 16 subpassos
   são presos na faixa com aviso, nunca corrigidos calados.
4. **Sugestão no modo compatível.** Para um nó que a F01 marca instável num FPS, `sugerir_compat`
   acha por bissecção o maior amortecimento (e, na mola, a maior frequência) que fica estável.
   Só sugere: o arquivo não muda sem a pessoa aceitar.

Uso: python tools/f05_solver.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import f01_fisica as f1  # noqa: E402
import f02_predefinicoes as f2  # noqa: E402

LACUNAS = ROOT / "docs/f05/lacunas.json"
REFERENCIA = ROOT / "docs/f05/referencia_original.json"
G = f1.G_PADRAO
PASSO = 1 / 240
SUBPASSOS_MAX = 16
ESTICA_FAIXA = (0.04, 0.44)
ZETA_FAIXA = (0.0, 2.0)
ZETA_MIN_MOLA = 0.05
F_MOLA_MAX = 100.0  # Hz
L_MIN = 1.0  # px


# ---------------------------------------------------------------- elasticidade e amortecimento

def f_balanco(L: float, g: float = G) -> float:
    return math.sqrt(g / L) / (2 * math.pi)


def repouso_sdk(L: float, f_mola: float, g: float = G) -> float:
    """O comprimento de repouso que o SDK usa: `L - g/k` (pode dar negativo)."""
    return L - g / (2 * math.pi * f_mola) ** 2


def f_mola_por_estica(L: float, estica: float, g: float = G) -> float:
    """Frequência da mola para a peça esticar `estica`·L parada (o resto é o repouso)."""
    lo, hi = ESTICA_FAIXA
    if not lo <= estica <= hi:
        raise ValueError(f"estica {estica} fora de [{lo}, {hi}]")
    return f_balanco(L, g) / math.sqrt(estica)


def estica_do_no(L: float, f_mola: float, g: float = G) -> float:
    return 1 - repouso_sdk(L, f_mola, g) / L


def zeta_por_passa(pct: float) -> float:
    """ζ para um degrau passar `pct`% do ponto (sistema de segundo grau). 0% = crítico."""
    if not 0 <= pct < 100:
        raise ValueError(f"passa {pct}% fora de [0, 100)")
    if pct == 0:
        return 1.0
    ln = math.log(pct / 100)
    return -ln / math.sqrt(math.pi ** 2 + ln * ln)


# ---------------------------------------------------------------- estabilidade

def amplificacao_passo(cfg: dict, h: float, g: float = G) -> float:
    """Maior |R(hλ)| do RK4 num passo `h`, nos modos linearizados (os mesmos da F01)."""
    zeta = cfg.get("amort", 0.5)
    modos = f1._modos(math.sqrt(g / cfg["comprimento"]), zeta)
    if cfg.get("mola"):
        modos += f1._modos(2 * math.pi * cfg["frequencia"], zeta)
    return max(abs(f1._R(h * l)) for l in modos)


def subpassos(cfg: dict, passo: float = PASSO, g: float = G) -> int | None:
    """Menor n (1..16) com o passo/n estável; None se nem 16 bastam."""
    for n in range(1, SUBPASSOS_MAX + 1):
        if amplificacao_passo(cfg, passo / n, g) <= 1 + 1e-12:
            return n
    return None


def ajustar(cfg: dict, g: float = G) -> tuple[dict, int, list[str]]:
    """Prende o nó na faixa do runtime estendido. Devolve (nó, subpassos, avisos)."""
    c, avisos = dict(cfg), []
    if c["comprimento"] < L_MIN:
        avisos.append(f"comprimento {c['comprimento']:g} px vira {L_MIN:g} px (abaixo disso o nó congela)")
        c["comprimento"] = L_MIN
    z = c.get("amort", 0.5)
    lo, hi = ZETA_FAIXA
    if c.get("mola"):
        lo = ZETA_MIN_MOLA
    if not lo <= z <= hi:
        c["amort"] = min(hi, max(lo, z))
        avisos.append(f"amortecimento {z:g} vira {c['amort']:g}")
    if c.get("mola"):
        fb = f_balanco(c["comprimento"], g)
        f_min = fb / math.sqrt(ESTICA_FAIXA[1])
        f_max = min(F_MOLA_MAX, fb / math.sqrt(ESTICA_FAIXA[0]))
        f = c["frequencia"]
        if f < f_min:
            c["frequencia"] = f_min
            avisos.append(f"frequência da mola {f:g} Hz vira {f_min:.3g} Hz: mais mole que isso o repouso "
                          f"fica {'negativo' if repouso_sdk(c['comprimento'], f, g) < 0 else 'quase zero'} e a peça despenca")
        elif f > f_max:
            c["frequencia"] = f_max
            avisos.append(f"frequência da mola {f:g} Hz vira {f_max:.3g} Hz (mais dura não se vê e só pesa)")
    n = subpassos(c, g=g)
    while n is None:  # só com parâmetros já na faixa e g fora do normal
        c["amort"] = c["amort"] * 0.8
        avisos.append(f"amortecimento reduzido para {c['amort']:.3g} para caber em {SUBPASSOS_MAX} subpassos")
        n = subpassos(c, g=g)
    return c, n, avisos


def sugerir_compat(cfg: dict, fps: float, g: float = G) -> dict | None:
    """Nó estável no modo compatível a `fps`, mexendo o mínimo: primeiro o amortecimento, depois a
    frequência da mola. None se já é estável ou se nada resolve (comprimento curto demais)."""
    if f1.amplificacao(cfg, fps, g) <= 1 + 1e-9 or cfg.get("comprimento", 100.0) <= 0:
        return None

    def estavel(c):
        return f1.amplificacao(c, fps, g) <= 1 + 1e-9

    c = dict(cfg)
    if estavel(dict(c, amort=0.0)) and not c.get("mola"):
        lo, hi = 0.0, c.get("amort", 0.5)
        for _ in range(50):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if estavel(dict(c, amort=m)) else (lo, m)
        return dict(c, amort=round(lo * 0.98, 4))
    if c.get("mola"):
        for z in sorted({c.get("amort", 0.5), 1.0, 0.7, 0.5, 0.3, 0.1}, reverse=True):
            if z > c.get("amort", 0.5):
                continue
            if estavel(dict(c, amort=z, frequencia=0.01)):
                lo, hi = 0.01, c["frequencia"]
                for _ in range(50):
                    m = (lo + hi) / 2
                    lo, hi = (m, hi) if estavel(dict(c, amort=z, frequencia=m)) else (lo, m)
                return dict(c, amort=z, frequencia=round(lo * 0.98, 4))
    return None


# ---------------------------------------------------------------- simulação (mola 2D do SDK)

def derivada(cfg: dict, s: list[float], ancora=(0.0, 0.0), corrigida=True, g: float = G) -> list[float]:
    """A mola do SimplePhysics (SpringPendulum.eval), em double. `corrigida=False` usa o
    amortecimento original, com o termo trocado."""
    bx, by, vx, vy = s
    k_raiz = cfg["frequencia"] * 2 * math.pi
    k = k_raiz ** 2
    L = cfg["comprimento"]
    repouso = L - g / k
    ox, oy = bx - ancora[0], by - ancora[1]
    dist = math.hypot(ox, oy)
    nx, ny = (ox / dist, oy / dist) if dist > 0 else (0.0, 0.0)
    ax = -nx * (dist - repouso) * k
    ay = g - ny * (dist - repouso) * k
    dx, dy = forca_amortecimento(cfg, s, corrigida, g, (nx, ny))
    return [vx, vy, ax + dx, ay + dy]


def forca_amortecimento(cfg: dict, s: list[float], corrigida=True, g: float = G, n=None) -> tuple[float, float]:
    """A parte da aceleração que o SDK chama de amortecimento. A original copia
    `ddBobDamping = (ddBobRot.x*n.y - dBobRot.y*n.x, ddBobRot.y*n.y + dBobRot.x*n.x)`: além do
    termo trocado na "rotação", a segunda metade usa a velocidade (dBobRot) no lugar da
    aceleração, então sobra uma força que gira a velocidade **mesmo com amortecimento 0**."""
    bx, by, vx, vy = s
    if n is None:
        dist = math.hypot(bx, by)
        n = (bx / dist, by / dist) if dist > 0 else (0.0, 0.0)
    nx, ny = n
    k_raiz = cfg["frequencia"] * 2 * math.pi
    crit_ang = 2 * math.sqrt(g / cfg["comprimento"])
    crit_comp = 2 * k_raiz
    za = zl = cfg.get("amort", 0.5)
    if not corrigida:
        rx, ry = vx * ny + vy * nx, vy * ny - vx * nx
        qx, qy = -rx * za * crit_ang, -ry * zl * crit_comp
        return qx * ny - ry * nx, qy * ny + rx * nx
    vr = vx * nx + vy * ny
    tx, ty = vx - nx * vr, vy - ny * vr
    return (-(tx * za * crit_ang + nx * vr * zl * crit_comp),
            -(ty * za * crit_ang + ny * vr * zl * crit_comp))


def amortecimento(cfg: dict, s: list[float], corrigida: bool, g: float = G) -> float:
    """Potência da força de amortecimento (px²/s³): > 0 quer dizer que ela injeta energia."""
    dx, dy = forca_amortecimento(cfg, s, corrigida, g)
    return dx * s[2] + dy * s[3]


def energia(cfg: dict, s: list[float], ancora=(0.0, 0.0), g: float = G) -> float:
    k = (2 * math.pi * cfg["frequencia"]) ** 2
    dist = math.hypot(s[0] - ancora[0], s[1] - ancora[1])
    return 0.5 * (s[2] ** 2 + s[3] ** 2) - g * s[1] + 0.5 * k * (dist - repouso_sdk(cfg["comprimento"], cfg["frequencia"], g)) ** 2


def rk4(cfg, s, h, ancora=(0.0, 0.0), corrigida=True, g=G):
    def soma(a, b, f):
        return [x + f * y for x, y in zip(a, b)]
    k1 = derivada(cfg, s, ancora, corrigida, g)
    k2 = derivada(cfg, soma(s, k1, h / 2), ancora, corrigida, g)
    k3 = derivada(cfg, soma(s, k2, h / 2), ancora, corrigida, g)
    k4 = derivada(cfg, soma(s, k3, h), ancora, corrigida, g)
    return [x + h / 6 * (a + 2 * b + 2 * c + d) for x, a, b, c, d in zip(s, k1, k2, k3, k4)]


def simular(cfg: dict, segundos: float, inicio: list[float], corrigida=True, n: int | None = None, g=G):
    """Runtime estendido: passo de 1/240 s em `n` subpassos. Devolve a lista de estados por passo."""
    n = n or subpassos(cfg, g=g) or SUBPASSOS_MAX
    s, out = list(inicio), []
    for _ in range(int(round(segundos / PASSO))):
        for _ in range(n):
            s = rk4(cfg, s, PASSO / n, corrigida=corrigida, g=g)
        out.append(s)
    return out


def trilha_sdk(cfg: dict, fps: float, quadros: int, ancora_final=(60.0, 0.0), corrigida=False):
    """A mola no laço de tempo do SDK (passos de 0,01 s e o resto, F01), em double: âncora em
    (0,0) no quadro 0 e em `ancora_final` dali em diante. Devolve o bob por quadro."""
    s, out = [0.0, cfg["comprimento"], 0.0, 0.0], [(0.0, cfg["comprimento"])]
    for _ in range(quadros):
        for h in f1.passos_sdk(1 / fps):
            s = rk4(cfg, s, h, ancora=ancora_final, corrigida=corrigida)
        out.append((s[0], s[1]))
    return out


def repouso_estavel(cfg: dict, g: float = G) -> list[float]:
    return [0.0, cfg["comprimento"], 0.0, 0.0]


# ---------------------------------------------------------------- conferência

def _estados(semente: int, quantos: int):
    r = random.Random(semente)
    for _ in range(quantos):
        a = r.uniform(0, 2 * math.pi)
        d = r.uniform(20, 300)
        yield [d * math.cos(a), d * math.sin(a), r.uniform(-2000, 2000), r.uniform(-2000, 2000)]


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    cfg = {"mola": True, "comprimento": 150.0, "frequencia": 3.0, "amort": 0.5}

    # 0) a transcrição da mola original bate com a réplica bit a bit da P09 (float32)
    ref = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    for caso in ref["casos"]:
        tr = trilha_sdk(caso["cfg"], 60, max(ref["quadros"]))
        for q, (x, y) in zip(ref["quadros"], caso["bob"]):
            if math.hypot(tr[q][0] - x, tr[q][1] - y) > 0.05:
                erros.append(f"mola original ≠ réplica P09 no quadro {q}: {tr[q]} vs {(x, y)}")

    # 1) amortecimento: o corrigido nunca injeta; o original injeta em parte dos estados
    injeta = 0
    for s in _estados(5, 400):
        if amortecimento(cfg, s, corrigida=True) > 1e-6:
            erros.append(f"amortecimento corrigido injeta energia em {s}")
            break
        injeta += amortecimento(cfg, s, corrigida=False) > 1e-6
    if injeta == 0:
        erros.append("o amortecimento original deveria injetar energia em algum estado (achado da F05)")

    # 2) solto de lado sem amortecimento: a corrigida conserva a energia (o RK4 só perde um
    #    pouco); a original ganha, porque a força que sobra tem potência n_x²·|v|² ≥ 0
    livre = dict(cfg, amort=0.0)
    inicio = [120.0, 90.0, 0.0, 0.0]
    e0 = energia(livre, inicio)
    for corrigida in (True, False):
        e = [energia(livre, s) for s in simular(livre, 2.0, inicio, corrigida=corrigida)]
        if corrigida and max(e) > e0 + 1e-6 * abs(e0):
            erros.append(f"mola corrigida sem amortecimento ganhou energia ({max(e) - e0:.3g})")
        if not corrigida and e[-1] <= e0:
            erros.append("mola original sem amortecimento deveria ganhar energia")
    for s in _estados(7, 200):
        p = amortecimento(livre, s, corrigida=False)
        if abs(p - (s[0] / math.hypot(s[0], s[1])) ** 2 * (s[2] ** 2 + s[3] ** 2)) > 1e-6 * max(1.0, p):
            erros.append("potência da força que sobra na original deveria ser n_x²·|v|²")
            break

    # 3) elasticidade: repouso negativo no SDK quando a mola é mais mole que o balanço
    L = 150.0
    fb = f_balanco(L)
    if repouso_sdk(L, 0.9 * fb) >= 0:
        erros.append("repouso deveria ficar negativo com f_mola < f_balanço")
    for e in (0.04, 0.1, 0.2, 0.44):
        f = f_mola_por_estica(L, e)
        if abs(estica_do_no(L, f) - e) > 1e-9 or f < 1.5 * fb - 1e-9:
            erros.append(f"estica {e}: ida e volta errada ou mola mole demais")

    # 4) amortecimento pela % que passa do ponto bate com a resposta da F02
    for pct in (2, 5, 12, 25, 40, 60):
        z = zeta_por_passa(pct)
        r = f2.resposta({"gravity": 1.0, "length": 150.0, "angle_damping": z})
        if abs(r["passa_pct"] - pct) > 1e-6:
            erros.append(f"passa {pct}%: ζ {z:.4f} dá {r['passa_pct']:.4f}%")

    # 5) estabilidade: toda predefinição da F02 e os extremos da faixa cabem em ≤16 subpassos e
    #    ficam finitos e com energia limitada por 4 s
    casos = []
    for cat in f2.PREDEFINICOES:
        for altura in (50, 400, 2000):
            casos.append(f2.para_f01(f2.no(cat, altura)))
    casos += [{"mola": True, "comprimento": L_MIN, "frequencia": F_MOLA_MAX, "amort": 2.0},
              {"mola": False, "comprimento": L_MIN, "frequencia": 1.0, "amort": 2.0},
              {"mola": True, "comprimento": 2000.0, "frequencia": 0.01, "amort": 0.0}]
    for c0 in casos:
        c, n, _ = ajustar(c0)
        if n is None or n > SUBPASSOS_MAX:
            erros.append(f"{c0}: não cabe em {SUBPASSOS_MAX} subpassos")
            continue
        if amplificacao_passo(c, PASSO / n) > 1 + 1e-12:
            erros.append(f"{c0}: subpasso instável")
        if c.get("mola"):
            s0 = [c["comprimento"] * 0.5, c["comprimento"] * 1.3, 0.0, 0.0]
            e0 = energia(c, s0)
            traj = simular(c, 4.0, s0, n=n)
            if not all(math.isfinite(x) for x in traj[-1]):
                erros.append(f"{c0}: não finito")
            elif max(energia(c, s) for s in traj) > e0 + 1e-6 * max(1.0, abs(e0)):
                erros.append(f"{c0}: energia passou da inicial")

    # 6) sugestão do modo compatível: todo instável da linha de base da F01 ganha sugestão
    #    estável, ou é declarado sem saída (comprimento curto demais para o FPS)
    base = json.loads(f1.BASELINE.read_text(encoding="utf-8"))
    sem_saida = 0
    for mola, comp, freq, amort, fps, desfecho in base["casos"]:
        cfg0 = {"mola": mola, "comprimento": comp, "frequencia": freq, "amort": amort}
        if f1.amplificacao(cfg0, fps) <= 1 + 1e-9:
            continue
        s = sugerir_compat(cfg0, fps)
        if s is None:
            sem_saida += 1
        elif f1.amplificacao(s, fps) > 1 + 1e-9:
            erros.append(f"sugestão instável: {cfg0} a {fps} FPS -> {s}")
    if sem_saida > 40:
        erros.append(f"{sem_saida} casos instáveis sem sugestão (máximo 40)")
    return erros


def resumo() -> dict:
    base = json.loads(f1.BASELINE.read_text(encoding="utf-8"))
    instaveis = sugeridos = 0
    for mola, comp, freq, amort, fps, _ in base["casos"]:
        c = {"mola": mola, "comprimento": comp, "frequencia": freq, "amort": amort}
        if f1.amplificacao(c, fps) > 1 + 1e-9:
            instaveis += 1
            sugeridos += sugerir_compat(c, fps) is not None
    cfg = {"mola": True, "comprimento": 150.0, "frequencia": 3.0, "amort": 0.5}
    injeta = sum(amortecimento(cfg, s, corrigida=False) > 1e-6 for s in _estados(5, 400))
    livre = dict(cfg, amort=0.0)
    ini = [120.0, 90.0, 0.0, 0.0]
    ganho = energia(livre, simular(livre, 2.0, ini, corrigida=False)[-1]) - energia(livre, ini)
    subs = {cat: ajustar(f2.para_f01(f2.no(cat, 400)))[1] for cat in f2.PREDEFINICOES}
    return {"instaveis_compat": instaveis, "com_sugestao": sugeridos,
            "amortecimento_original_injeta": f"{injeta}/400",
            "original_sem_amort_ganho_2s": round(ganho / abs(energia(livre, ini)), 3), "subpassos_predefinicoes_400px": subs}


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"f05": "ok" if not erros else "falhou", **resumo(), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
