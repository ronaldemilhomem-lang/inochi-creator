"""P19: amostra o PC uma vez por segundo enquanto o editor e o rastreamento rodam.

    python amostrador.py --pids editor=1234,rastreio=5678 --segundos S --saida amostras.json

Por segundo: CPU do PC inteiro e de cada processo (% do PC, como o Gerenciador de Tarefas
mostra), memória de cada processo (working set e privada) e, no Windows, uso do motor 3D da GPU
(o mesmo contador do Gerenciador de Tarefas, "GPU Engine", tipo 3D), do PC e de cada processo,
e memória de GPU de cada processo. Os contadores do Windows são pedidos pelo nome em inglês
(PdhAddEnglishCounterW), que funciona com o Windows em português.

Precisa do psutil. Não grava nome de processo além dos rótulos dados, nem do PC ou do usuário.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path


class Pdh:
    """Contadores com curinga pelo PDH (só Windows), em ctypes."""

    PDH_FMT_DOUBLE = 0x00000200
    PDH_MORE_DATA = 0x800007D2

    def __init__(self, caminhos: dict[str, str]):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt = ctypes, wintypes
        self.pdh = ctypes.WinDLL("pdh")
        self.q = wintypes.HANDLE()
        st = self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.q))
        if st:
            raise OSError(f"PdhOpenQueryW 0x{st & 0xffffffff:08x}")
        self.c: dict[str, object] = {}
        self.erros: dict[str, str] = {}
        for nome, caminho in caminhos.items():
            h = wintypes.HANDLE()
            st = self.pdh.PdhAddEnglishCounterW(self.q, ctypes.c_wchar_p(caminho), None, ctypes.byref(h))
            if st:
                self.erros[nome] = f"0x{st & 0xffffffff:08x}"
            else:
                self.c[nome] = h
        self.pdh.PdhCollectQueryData(self.q)

        class Valor(ctypes.Structure):
            _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]

        class Item(ctypes.Structure):
            _fields_ = [("szName", ctypes.c_wchar_p), ("FmtValue", Valor)]
        self.Item = Item

    def ler(self) -> dict[str, dict[str, float]]:
        ct = self.ct
        self.pdh.PdhCollectQueryData(self.q)
        out = {}
        for nome, h in self.c.items():
            tam, n = self.wt.DWORD(0), self.wt.DWORD(0)
            st = self.pdh.PdhGetFormattedCounterArrayW(h, self.PDH_FMT_DOUBLE, ct.byref(tam), ct.byref(n), None)
            if (st & 0xffffffff) != self.PDH_MORE_DATA or not tam.value:
                out[nome] = {}
                continue
            buf = (ct.c_byte * tam.value)()
            st = self.pdh.PdhGetFormattedCounterArrayW(h, self.PDH_FMT_DOUBLE, ct.byref(tam), ct.byref(n), buf)
            if st:
                out[nome] = {}
                continue
            itens = ct.cast(buf, ct.POINTER(self.Item))
            out[nome] = {itens[i].szName: itens[i].FmtValue.doubleValue for i in range(n.value)
                         if itens[i].FmtValue.CStatus in (0, 1)}
        return out

    def fechar(self):
        self.pdh.PdhCloseQuery(self.q)


def gpu_por_pid(inst: dict[str, float], pids: dict, filtro: str = "") -> dict:
    """Soma por rótulo (instâncias "pid_1234_..."; cada rótulo tem um pid ou um conjunto de pids);
    o total do PC é a soma do motor (cap em 100), como o Gerenciador de Tarefas mostra."""
    conj = {r: ({p} if isinstance(p, int) else set(p)) for r, p in pids.items()}
    out = {r: 0.0 for r in conj}
    total = 0.0
    motores = {}
    por_rotulo = {r: {} for r in conj}
    for nome, v in inst.items():
        if filtro and filtro not in nome:
            continue
        total += v
        motor = nome.split("_", 2)[-1]  # remove pid_<n>_, retain adapter and engine ID
        motores[motor] = motores.get(motor, 0.0) + v
        partes = nome.split("_")
        pid = int(partes[1]) if len(partes) > 1 and partes[0] == "pid" and partes[1].isdigit() else None
        for r, ps in conj.items():
            if pid in ps:
                out[r] += v
                por_rotulo[r][motor] = por_rotulo[r].get(motor, 0.0) + v
    if filtro and not motores:
        return dict.fromkeys([*conj, "_pc"])
    if filtro:  # busiest physical 3D engine, not the sum of different engines
        out = {r: min(100.0, max(v.values(), default=0.0)) for r, v in por_rotulo.items()}
        total = max(motores.values(), default=0.0)
    out["_pc"] = min(100.0, total)
    return out


def amostrar(pids: dict[str, int], segundos: float, intervalo: float = 1.0, *, checkpoint=None) -> dict:
    import psutil
    procs = {}
    for r, pid in pids.items():
        try:
            procs[r] = psutil.Process(pid)
        except psutil.Error:
            pass
    # cada rótulo soma o processo e os filhos: no Windows o python.exe de um venv só lança o
    # Python de verdade como filho. Os objetos ficam guardados para o cpu_percent ter referência.
    vistos: dict[int, object] = {}

    def arvore(p) -> list:
        try:
            ps = [p] + p.children(recursive=True)
        except psutil.Error:
            return []
        out = []
        for x in ps:
            if x.pid not in vistos:
                vistos[x.pid] = x
                try:
                    x.cpu_percent(None)
                except psutil.Error:
                    continue
            out.append(vistos[x.pid])
        return out
    for p in procs.values():
        arvore(p)
    psutil.cpu_percent(None)
    ncpu = psutil.cpu_count() or 1
    pdh, erro_pdh = None, None
    if platform.system() == "Windows":
        try:
            pdh = Pdh({"gpu3d": r"\GPU Engine(*)\Utilization Percentage",
                       "gpu_dedicada": r"\GPU Process Memory(*)\Dedicated Usage",
                       "gpu_compartilhada": r"\GPU Process Memory(*)\Shared Usage"})
            if pdh.erros:
                erro_pdh = pdh.erros
        except OSError as exc:
            erro_pdh = str(exc)
    amostras = []
    rel = {"schema_version": 1, "etapa": "P19", "nucleos_logicos": ncpu, "intervalo_s": intervalo,
            "rotulos": sorted(pids), "gpu_contadores_erro": erro_pdh,
            "gpu_contadores": platform.system() == "Windows" and pdh is not None, "amostras": amostras}
    rel["parcial"] = True
    t0 = time.monotonic()
    proximo = t0 + intervalo
    while time.monotonic() - t0 < segundos:
        espera = proximo - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        if "obs" in pids and ("obs" not in procs or not procs["obs"].is_running()):
            rel["obs_interrompido"] = True
            rel["erro"] = "OBS encerrado ou reiniciado durante a coleta"
            break
        proximo += intervalo
        a: dict = {"t": round(time.monotonic() - t0, 2), "cpu_pc": psutil.cpu_percent(None),
                   "mem_pc_usada_mb": round(psutil.virtual_memory().used / 2 ** 20)}
        vivos = 0
        pids_arvore: dict[str, set[int]] = {}
        for r, p in procs.items():
            cpu = ws = priv = 0.0
            ok = False
            for x in arvore(p):
                try:
                    uso_cpu = x.cpu_percent(None)
                    with x.oneshot():
                        mi = x.memory_full_info() if platform.system() != "Windows" else x.memory_info()
                        cpu += uso_cpu
                        ws += mi.rss
                        priv += getattr(mi, "private", getattr(mi, "uss", 0))
                    pids_arvore.setdefault(r, set()).add(x.pid)
                    ok = True
                except psutil.Error:
                    continue
            if ok:
                a[r] = {"cpu": round(cpu / ncpu, 1), "ws_mb": round(ws / 2 ** 20, 1), "privada_mb": round(priv / 2 ** 20, 1),
                        "processos": len(pids_arvore[r])}
                vivos += 1
            else:
                a[r] = None
        if pdh is not None:
            v = pdh.ler()
            # todas as instâncias e o filtro aqui: o curinga parcial nem sempre vale no PDH
            g = gpu_por_pid(v.get("gpu3d", {}), pids_arvore, "engtype_3D")
            # Empty array means missing counter, not measured zero.
            motor_valido = g["_pc"] is not None
            total_gpu = g.pop("_pc")
            a["gpu3d_pc"] = round(total_gpu, 1) if motor_valido else None
            for r in pids:
                if a.get(r):
                    a[r]["gpu3d"] = round(g.get(r, 0.0), 1) if motor_valido else None
                    for k in ("gpu_dedicada", "gpu_compartilhada"):
                        a[r][k + "_mb"] = round(gpu_por_pid(v.get(k, {}), pids_arvore).get(r, 0.0) / 2 ** 20, 1)
        amostras.append(a)
        if checkpoint and (len(amostras) == 1 or len(amostras) % 10 == 0):
            checkpoint(rel)
        if procs and not vivos:
            break
    if pdh is not None:
        pdh.fechar()
    return dict(rel, parcial="erro" in rel)


def publicar(saida: Path, rel: dict):
    tmp = saida.with_suffix(saida.suffix + ".tmp")
    try:
        tmp.write_text(json.dumps(rel, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        tmp.replace(saida)
    finally:
        tmp.unlink(missing_ok=True)



def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pids", default="", help="rotulo=pid,rotulo=pid")
    ap.add_argument("--segundos", type=float, required=True)
    ap.add_argument("--saida", required=True)
    a = ap.parse_args(argv)
    pids = {k: int(v) for k, v in (x.split("=") for x in a.pids.split(",") if x)}
    saida = Path(a.saida)
    ultimo = {}

    def salvar_parcial(dados):
        ultimo.update(dados)
        publicar(saida, dados)

    try:
        rel = amostrar(pids, a.segundos, checkpoint=salvar_parcial)
    except Exception as exc:  # noqa: BLE001 - vira relatório
        rel = {**ultimo, "schema_version": 1, "etapa": "P19", "parcial": True, "erro": f"{exc.__class__.__name__}: {exc}"[:500]}
    publicar(saida, rel)
    return 0 if "erro" not in rel else 1


if __name__ == "__main__":
    raise SystemExit(main())
