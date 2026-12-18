#!/usr/bin/env python3
"""F06 (rascunho): validar a simulação — taxas de quadros variadas, pausas e casos extremos.

Junta as peças das etapas anteriores num laço de runtime estendido e prova que ele aguenta:

- relógio seguro da F01 (`relogio`): dt negativo vira 0 e engasgo vira no máximo 0,25 s, com aviso;
- passo fixo de 1/240 s com acumulador e âncora em linha reta dentro do quadro (P09/F03);
- pêndulo da F03 e mola corrigida da F05, dividida em subpassos quando é dura (F05).

`Runtime.quadro(dt, ancora)` é o que o editor e o exportador chamariam a cada quadro. A
conferência roda os cenários do critério da F06 e compara com o modo compatível do SDK, que
muda de resultado conforme o FPS.

Uso: python tools/f06_validar.py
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
import f01_fisica as f1  # noqa: E402
import f02_predefinicoes as f2  # noqa: E402
import f03_vento as f3  # noqa: E402
import f05_solver as f5  # noqa: E402

PASSO = f3.PASSO
PASSOS_MAX_QUADRO = int(round(f1.DT_MAX_SEGURO / PASSO))  # 60: teto de trabalho por quadro
FPS_TESTE = (5, 15, 24, 30, 60, 144, 240, 1000)
TOL_FPS_GRAUS = 1.5  # desvio máximo contra 240 FPS, nos instantes em comum (≥ 15 FPS)


class Mola:
    """Mola corrigida da F05 no formato do Pendulo da F03 (ancora, bob, tick, copia)."""

    def __init__(self, cfg: dict, ancora=(0.0, 0.0)):
        self.cfg, self.n, self.avisos = f5.ajustar(cfg)
        self.ancora = ancora
        self.s = [ancora[0], ancora[1] + self.cfg["comprimento"], 0.0, 0.0]

    @property
    def bob(self):
        return (self.s[0], self.s[1])

    def tick(self, h: float):
        for _ in range(self.n):
            self.s = f5.rk4(self.cfg, self.s, h / self.n, ancora=self.ancora, corrigida=True)

    def copia(self):
        c = Mola.__new__(Mola)
        c.cfg, c.n, c.avisos, c.ancora, c.s = self.cfg, self.n, self.avisos, self.ancora, list(self.s)
        return c


class Runtime:
    """O laço do runtime estendido para um nó."""

    def __init__(self, sistema):
        self.sis = sistema
        self.acc = 0.0
        self.ultima = sistema.ancora
        self.passos = 0  # contador de ticks (custo)

    def quadro(self, dt: float, ancora) -> tuple[tuple, list[str]]:
        avisos = []
        if not all(math.isfinite(v) for v in ancora):
            return self.sis.bob, ["âncora não é número; quadro ignorado"]
        dt, av = f1.relogio(dt)
        avisos += av
        x0, y0 = self.ultima
        x, y = ancora
        if dt == 0:
            # pausa: nada anda; a âncora nova vale a partir daqui (sem esticar no tempo)
            self.ultima = ancora
            self.sis.ancora = ancora
            return self._saida(ancora), avisos
        self.acc += dt
        n = 0
        while self.acc >= PASSO - 1e-12 and n < PASSOS_MAX_QUADRO:
            u = min(1.0, (dt - (self.acc - PASSO)) / dt)
            self.sis.ancora = (x0 + (x - x0) * u, y0 + (y - y0) * u)
            self.sis.tick(PASSO)
            self.acc -= PASSO
            n += 1
        self.acc = max(0.0, self.acc)
        self.passos += n
        self.ultima = ancora
        self.sis.ancora = ancora
        return self._saida(ancora), avisos

    def _saida(self, ancora):
        if self.acc > 1e-12:
            c = self.sis.copia()
            c.ancora = ancora
            c.tick(self.acc)
            return c.bob
        return self.sis.bob


def angulo(bob, ancora) -> float:
    return f3.angulo(bob, ancora)


def ancora_balanco(t: float) -> tuple:
    return (60 * math.sin(2 * math.pi * 0.5 * t), 0.0)


def rodar(sistema, tempos: list[float], ancora=ancora_balanco):
    """Roda o runtime nos instantes dados. Devolve [(t, bob, ancora)] e os avisos."""
    rt, out, avisos, t0 = Runtime(sistema), [], [], tempos[0]
    sistema.ancora = ancora(t0)
    rt.ultima = sistema.ancora
    if isinstance(sistema, Mola):
        sistema.s = [sistema.ancora[0], sistema.ancora[1] + sistema.cfg["comprimento"], 0.0, 0.0]
    else:
        sistema.bob = (sistema.ancora[0], sistema.ancora[1] + sistema.L)
    out.append((t0, sistema.bob, sistema.ancora))
    for a, b in zip(tempos, tempos[1:]):
        bob, av = rt.quadro(b - a, ancora(b))
        avisos += av
        out.append((b, bob, ancora(b)))
    return out, avisos, rt


def tempos_fps(fps: float, segundos: float) -> list[float]:
    return [i / fps for i in range(int(round(segundos * fps)) + 1)]


def tempos_irregulares(segundos: float, semente: int, media=1 / 60, var=0.5) -> list[float]:
    r, t, out = random.Random(semente), 0.0, [0.0]
    while t < segundos:
        t += media * r.uniform(1 - var, 1 + var)
        out.append(t)
    return out


def desvio_fps(fabrica, tempos: list[float], ref: dict) -> float:
    out, _, _ = rodar(fabrica(), tempos)
    pior = 0.0
    for t, bob, anc in out:
        k = round(t, 6)
        if k in ref:
            pior = max(pior, abs(angulo(bob, anc) - angulo(ref[k], anc)))
    return pior


def compat_sdk(cfg: dict, fps: float, segundos: float) -> dict:
    """O modo compatível: passos do SDK (0,01 s e o resto), âncora pulando no começo do quadro.
    Só a mola (transcrição conferida na F05)."""
    s = [0.0, cfg["comprimento"], 0.0, 0.0]
    out = {0.0: (s[0], s[1])}
    for i in range(1, int(round(segundos * fps)) + 1):
        t = i / fps
        a = ancora_balanco(t)
        for h in f1.passos_sdk(1 / fps):
            s = f5.rk4(cfg, s, h, ancora=a, corrigida=False)
        out[round(t, 6)] = (s[0], s[1])
    return out


def desvio_compat(cfg: dict, fps: float, ref: dict, segundos: float = 6) -> float:
    o = compat_sdk(cfg, fps, segundos)
    return max(abs(angulo(b, ancora_balanco(k)) - angulo(ref[k], ancora_balanco(k))) for k, b in o.items() if k in ref)


def conferir() -> list[str]:
    erros = []
    pend = lambda: f3.Pendulo(150.0, 0.35, f3.Ambiente())  # noqa: E731
    mola_cfg = f2.para_f01(f2.no("rabo_de_cavalo", 400))
    mola = lambda: Mola(mola_cfg)  # noqa: E731

    # 1) FPS variados: mesmo resultado nos instantes em comum (contra 240 FPS)
    for nome, fab in (("pendulo", pend), ("mola", mola)):
        ref = {round(t, 6): b for t, b, _ in rodar(fab(), tempos_fps(240, 6))[0]}
        for fps in FPS_TESTE:
            if fps < 15:
                continue
            d = desvio_fps(fab, tempos_fps(fps, 6), ref)
            if d > TOL_FPS_GRAUS:
                erros.append(f"{nome}: {fps} FPS difere de 240 FPS em {d:.2f}°")
        # irregular: cada quadro com ±50% de variação; compara pela trajetória interpolada não,
        # e sim pelo estado final depois de a âncora parar
        for semente in (1, 2, 3):
            ts = tempos_irregulares(6, semente)
            out, _, _ = rodar(fab(), ts, ancora=lambda t: ancora_balanco(min(t, 3.0)))
            fim_ref, _, _ = rodar(fab(), tempos_fps(240, ts[-1]), ancora=lambda t: ancora_balanco(min(t, 3.0)))
            d = abs(angulo(out[-1][1], out[-1][2]) - angulo(fim_ref[-1][1], fim_ref[-1][2]))
            if d > 0.5:
                erros.append(f"{nome}: quadros irregulares (semente {semente}) terminam {d:.2f}° longe")
        # 5 FPS: não precisa bater, mas não pode divergir
        out, _, _ = rodar(fab(), tempos_fps(5, 6))
        if not all(math.isfinite(v) for _, b, _ in out for v in b):
            erros.append(f"{nome}: 5 FPS ficou não finito")

    # 2) pausa: 100 quadros com dt = 0 no meio não mudam nada do que vem depois
    for nome, fab in (("pendulo", pend), ("mola", mola)):
        a, b = Runtime(fab()), Runtime(fab())
        sa, sb = [], []
        for i in range(1, 361):
            t = i / 60
            sa.append(a.quadro(1 / 60, ancora_balanco(t))[0])
            if i == 120:
                parado = b.quadro(1 / 60, ancora_balanco(t))[0]
                sb.append(parado)
                for _ in range(100):
                    if b.quadro(0.0, ancora_balanco(t))[0] != parado:
                        erros.append(f"{nome}: a pausa mexeu o nó")
                        break
                continue
            sb.append(b.quadro(1 / 60, ancora_balanco(t))[0])
        if sa != sb:
            erros.append(f"{nome}: depois da pausa o resultado mudou")

    # 3) janela minimizada (dt de 5 s), relógio que volta (exportação) e dt não numérico
    for nome, fab in (("pendulo", pend), ("mola", mola)):
        rt = Runtime(fab())
        for i in range(1, 61):
            rt.quadro(1 / 60, ancora_balanco(i / 60))
        antes = rt.passos
        bob, av = rt.quadro(5.0, ancora_balanco(6.0))
        if rt.passos - antes > PASSOS_MAX_QUADRO or not av or not all(map(math.isfinite, bob)):
            erros.append(f"{nome}: engasgo de 5 s sem teto, sem aviso ou não finito")
        bob0 = rt.sis.bob
        bob, av = rt.quadro(-0.5, ancora_balanco(6.0))
        if not av or rt.sis.bob != bob0:
            erros.append(f"{nome}: relógio voltando mexeu o nó ou não avisou")
        bob, av = rt.quadro(float("nan"), ancora_balanco(6.0))
        if not av or rt.sis.bob != bob0:
            erros.append(f"{nome}: dt não numérico mexeu o nó ou não avisou")
        bob, av = rt.quadro(1 / 60, (float("nan"), 0.0))
        if not av or rt.sis.bob != bob0:
            erros.append(f"{nome}: âncora não numérica mexeu o nó ou não avisou")

    # 4) quadros minúsculos (10 000 FPS por 1 s): o acumulador soma certo
    rt = Runtime(pend())
    for i in range(1, 10001):
        rt.quadro(1e-4, ancora_balanco(i * 1e-4))
    if abs(rt.passos - 240) > 1:
        erros.append(f"10 000 FPS por 1 s deu {rt.passos} passos (esperado 240)")

    # 5) casos extremos: âncora teletransporta 5000 px, extremos da F05; finito e volta ao repouso
    extremos = [("pendulo curto", lambda: f3.Pendulo(f5.L_MIN, 2.0, f3.Ambiente())),
                ("pendulo longo", lambda: f3.Pendulo(2000.0, 0.05, f3.Ambiente())),
                ("mola dura", lambda: Mola({"mola": True, "comprimento": 1.0, "frequencia": 100.0, "amort": 2.0})),
                ("mola mole", lambda: Mola({"mola": True, "comprimento": 2000.0, "frequencia": 0.01, "amort": 0.0})),
                ("gravidade 10x", lambda: f3.Pendulo(150.0, 0.5, f3.Ambiente(gravidade=10.0)))]
    for nome, fab in extremos:
        rt = Runtime(fab())
        L = rt.sis.cfg["comprimento"] if isinstance(rt.sis, Mola) else rt.sis.L
        bob = None
        for i in range(1, 60 * 60 + 1):
            anc = (5000.0, -3000.0) if i >= 2 else (0.0, 0.0)
            bob, _ = rt.quadro(1 / 60, anc)
            if not all(map(math.isfinite, bob)):
                erros.append(f"{nome}: ficou não finito no quadro {i}")
                break
        else:
            parado_x = 5000.0
            if abs(bob[0] - parado_x) > max(1.0, 0.01 * L):
                erros.append(f"{nome}: não voltou ao repouso em 60 s (x = {bob[0]:.1f})")

    # 6) determinismo: mesma entrada, mesmos bits
    ts = tempos_irregulares(4, 9)
    a = rodar(mola(), ts)[0]
    b = rodar(mola(), ts)[0]
    if a != b:
        erros.append("mesma entrada deu resultados diferentes")

    # 7) o modo compatível muda com o FPS (o motivo do runtime estendido); o estendido não
    ref = compat_sdk(mola_cfg, 240, 6)
    d_compat = max(desvio_compat(mola_cfg, fps, ref) for fps in (24, 30, 60))
    refx = {round(t, 6): bb for t, bb, _ in rodar(mola(), tempos_fps(240, 6))[0]}
    d_ext = max(desvio_fps(mola, tempos_fps(fps, 6), refx) for fps in (24, 30, 60))
    if d_ext >= d_compat:
        erros.append(f"o estendido ({d_ext:.2f}°) deveria variar menos com o FPS que o compatível ({d_compat:.2f}°)")
    return erros


def resumo() -> dict:
    pend = lambda: f3.Pendulo(150.0, 0.35, f3.Ambiente())  # noqa: E731
    mola_cfg = f2.para_f01(f2.no("rabo_de_cavalo", 400))
    mola = lambda: Mola(mola_cfg)  # noqa: E731
    out = {}
    for nome, fab in (("pendulo", pend), ("mola", mola)):
        ref = {round(t, 6): b for t, b, _ in rodar(fab(), tempos_fps(240, 6))[0]}
        out[f"desvio_graus_{nome}"] = {fps: round(desvio_fps(fab, tempos_fps(fps, 6), ref), 3) for fps in (15, 24, 30, 60, 144)}
    ref = compat_sdk(mola_cfg, 240, 6)
    out["desvio_graus_mola_compat"] = {fps: round(desvio_compat(mola_cfg, fps, ref), 3) for fps in (15, 24, 30, 60, 144)}
    return out


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"f06": "ok" if not erros else "falhou", **resumo(), "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
