#!/usr/bin/env python3
"""Q13: estresse de 24 h do editor "como numa live". Vai no pacote do dono como estressar.py.

Dê dois cliques e deixe o PC ligado na tomada por 24 horas. Não precisa de webcam nem de
internet (só para baixar o Aka e a Midori, conferidos pelo SHA-256; sem internet usa os bonecos
de teste da pasta modelos/).

Um único editor fica aberto o tempo todo com o boneco mais pesado. A cada bloco (1 hora):
liga a saída Spout2 (como para o OBS), mexe todos os parâmetros sem parar, minimiza e restaura a
janela no meio, salva o projeto num arquivo novo, confere o projeto e fecha a saída. No fim
reabre o último arquivo salvo e compara com o original.

Fora do editor, a cada 5 s, mede (só com o Windows, sem instalar nada): memória privada e
working set, handles, objetos GDI e USER, CPU do editor e se a janela parou de responder
(IsHungAppWindow, o mesmo "Não está respondendo" do Windows). Um receptor Spout2 mede os quadros
que chegam, como o OBS. O PC não dorme enquanto roda (SetThreadExecutionState).

Grava resultado-q13.json a cada minuto (parcial) e no fim; amostras-q13.json tem a série
completa. Só números: sem nome do PC, usuário nem caminhos.

Critérios (provisórios até a calibração no PC do dono, como as metas):
- sem queda: o editor termina o roteiro, sai com código 0 e não deixa crash dump;
- sem travamento: nenhuma amostra com a janela "Não está respondendo";
- sem perda: todo salvamento dá certo e o projeto reaberto tem os mesmos nós, parâmetros e
  texturas do original;
- memória: crescimento da memória privada <= 50 MB/h (M03), depois do aquecimento;
- recursos: handles e objetos GDI/USER sem crescer sem parar (GDI/USER < 9000, o limite do
  Windows é 10000);
- desempenho: FPS do último bloco >= 90% do primeiro (sem degradar com o tempo).
Menos de 23,5 h medidas: o resultado é "inconclusiva", nunca "aprovada".

Se o editor cair, o próprio editor grava falha.txt (quem chamou, com nome de função pelo .pdb) e
falha.dmp (minidump sem a memória do processo); os dois vão para a pasta do teste como
falha-q13.txt e falha-q13.dmp, e o registro do Windows (evento 1000) entra no resultado.

Opções para o teste automático (não precisa usar): --horas, --bloco-s, --mesa, --sem-pausas,
--modelo-oficial, --amostra-s.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
VERSAO = 2
NOME_SPOUT = "InochiVTuber"
EXE = "inochi-creator-automacao.exe"
META_CRESCIMENTO_MB_H = 50.0       # M03 (docs/qualidade/metas.json)
LIMITE_GDI_USER = 9000             # o Windows recusa acima de 10000 por processo
QUEDA_FPS_MAX = 0.10               # último bloco >= 90% do primeiro
HORAS_MINIMAS = 23.5               # abaixo disso: inconclusiva
MIN_MINUTOS_CRESCIMENTO = 180      # o coletor de lixo do D sobe e desce ~200 MB: em menos de 3 h a inclinação é ruído
                                   # (notebook do dono, 21/12: 156 MB/h em 53 min, 97 MB/h só nos últimos 33 min)
CRESCIMENTO_RECURSOS_H = 500.0     # handles ou GDI/USER por hora: aviso


# ---------------------------------------------------------------- roteiro do editor

def roteiro(modelo: Path, dll: Path, salvos: Path, blocos: int, bloco_s: float) -> list[dict]:
    """Um editor aberto o tempo todo. Cada bloco reabre a saída Spout2 (o editor guarda o tempo de
    cada quadro enviado até o spout_fim; fechar a cada bloco evita que a própria medição cresça)."""
    passos: list[dict] = [{"acao": "abrir", "arquivo": str(Path(modelo).resolve())}, {"acao": "esperar", "quadros": 30},
                          {"acao": "estado"}]
    meio = max(1.0, bloco_s / 2 - 15)
    for b in range(1, blocos + 1):
        passos += [{"acao": "spout", "dll": str(dll), "nome": NOME_SPOUT, "largura": 1280, "altura": 720},
                   {"acao": "mover", "ligar": True, "hz": 0.5},
                   {"acao": "spout_fase", "nome": f"bloco{b}"},
                   {"acao": "esperar_s", "segundos": meio},
                   {"acao": "janela", "estado": "minimizar"}, {"acao": "esperar_s", "segundos": 15},
                   {"acao": "janela", "estado": "restaurar"},
                   {"acao": "esperar_s", "segundos": max(1.0, bloco_s - meio - 15)},
                   {"acao": "mover", "ligar": False},
                   {"acao": "salvar_como", "arquivo": str(salvos / f"salvo-{b:02d}.inx")},
                   {"acao": "estado"},
                   {"acao": "spout_fim"}]
    passos += [{"acao": "abrir", "arquivo": str(salvos / f"salvo-{blocos:02d}.inx")}, {"acao": "esperar", "quadros": 30},
               {"acao": "estado"}]
    return passos


# ---------------------------------------------------------------- análise (só biblioteca padrão)

def inclinacao(pontos: list[tuple[float, float]]) -> float | None:
    if len(pontos) < 3:
        return None
    mx = statistics.fmean(p[0] for p in pontos)
    my = statistics.fmean(p[1] for p in pontos)
    den = sum((p[0] - mx) ** 2 for p in pontos)
    if den == 0:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in pontos) / den


def sem_aquecimento(amostras: list[dict]) -> list[dict]:
    """Método das metas: descarta os primeiros 60 s ou 10% das amostras, o que for maior."""
    if not amostras:
        return []
    t0 = amostras[0]["t"]
    n10 = math.ceil(len(amostras) * 0.1)
    return [a for i, a in enumerate(amostras) if i >= n10 and a["t"] - t0 >= 60]


def serie(amostras: list[dict], campo: str) -> dict | None:
    pts = [(a["t"] / 3600, a[campo]) for a in amostras if a.get(campo) is not None]
    if not pts:
        return None
    k = inclinacao(pts)
    return {"inicio": pts[0][1], "fim": pts[-1][1], "max": max(p[1] for p in pts),
            "por_hora": round(k, 2) if k is not None else None}


def por_hora(amostras: list[dict]) -> list[dict]:
    """Resumo de cada hora (para colar no chat sem a série inteira)."""
    out: dict[int, list[dict]] = {}
    for a in amostras:
        out.setdefault(int(a["t"] // 3600), []).append(a)
    res = []
    for h, xs in sorted(out.items()):
        def mx(c):
            v = [x[c] for x in xs if x.get(c) is not None]
            return round(max(v), 1) if v else None
        res.append({"hora": h + 1, "amostras": len(xs), "privada_mb_max": mx("privada_mb"), "ws_mb_max": mx("ws_mb"),
                    "handles_max": mx("handles"), "gdi_max": mx("gdi"), "user_max": mx("user"),
                    "cpu_pct_p50": round(statistics.median([x["cpu"] for x in xs if x.get("cpu") is not None]), 1)
                    if any(x.get("cpu") is not None for x in xs) else None,
                    "sem_resposta": sum(1 for x in xs if x.get("sem_resposta"))})
    return res


def blocos(passos: list[dict]) -> list[dict]:
    """FPS e intervalos de cada bloco (spout_fim de cada bloco) e o resultado dos salvamentos."""
    out = []
    ultimo_salvar = None
    for p in passos:
        if p.get("acao") == "salvar_como":
            ultimo_salvar = p
        if p.get("acao") != "spout_fim":
            continue
        fase = next((f for f in p.get("fases") or [] if str(f.get("nome", "")).startswith("bloco")), {})
        out.append({"bloco": fase.get("nome"), "fps": round(fase["fps"], 1) if fase.get("fps") else None,
                    "intervalo_ms": fase.get("intervalo_ms"), "falhas_envio": p.get("falhas"),
                    "salvou": bool(ultimo_salvar and ultimo_salvar.get("ok")), "erros_gl": p.get("erros_gl")})
        ultimo_salvar = None
    return out


def comparar_estado(passos: list[dict]) -> dict:
    """Primeiro estado (o original aberto) contra o estado depois de reabrir o último salvo."""
    campos = ("nos", "parametros", "texturas")
    aberturas = [i for i, p in enumerate(passos) if p.get("acao") == "abrir"]
    original = next((p for p in passos if p.get("acao") == "estado" and p.get("ok")), None)
    if len(aberturas) < 2 or original is None:
        return {"ok": None, "motivo": "o editor não chegou a reabrir o último salvo"}
    i = aberturas[-1]
    reaberto = next((p for p in passos[i + 1:] if p.get("acao") == "estado" and p.get("ok")), None)
    if not passos[i].get("ok") or reaberto is None:
        return {"ok": False, "motivo": "o último salvo não reabriu"}
    dif = {c: [original.get(c), reaberto.get(c)] for c in campos if original.get(c) != reaberto.get(c)}
    return {"ok": not dif, "original": {c: original.get(c) for c in campos},
            "reaberto": {c: reaberto.get(c) for c in campos}, "diferencas": dif}


def analisar(amostras: list[dict], relatorio: dict, editor_rc, dumps_novos: int, receptor: dict | None,
             blocos_previstos: int) -> dict:
    passos = [p for p in (relatorio or {}).get("passos") or [] if isinstance(p, dict)]
    medidas = sem_aquecimento(amostras)
    horas = round((amostras[-1]["t"] - amostras[0]["t"]) / 3600, 3) if len(amostras) > 1 else 0.0
    minutos_validos = (medidas[-1]["t"] - medidas[0]["t"]) / 60 if len(medidas) > 1 else 0.0
    bl = blocos(passos)
    estado = comparar_estado(passos)
    sem_resp = [a for a in amostras if a.get("sem_resposta")]
    maior_seq = seq = 0
    for a in amostras:
        seq = seq + 1 if a.get("sem_resposta") else 0
        maior_seq = max(maior_seq, seq)
    out: dict = {"horas_medidas": horas, "amostras": len(amostras), "blocos": bl, "blocos_previstos": blocos_previstos,
                 "por_hora": por_hora(amostras), "estado": estado, "editor_rc": editor_rc,
                 "roteiro_concluido": bool((relatorio or {}).get("concluido")), "crash_dumps_novos": dumps_novos,
                 "passos_com_falha": [f"{p.get('indice')}:{p.get('acao')}" for p in passos if not p.get("ok")][:20],
                 "receptor": receptor}
    for c in ("privada_mb", "ws_mb", "handles", "gdi", "user"):
        out[c] = serie(medidas, c)
    out["sem_resposta"] = {"amostras": len(sem_resp), "maior_sequencia": maior_seq}

    crit: dict[str, dict] = {}
    if editor_rc is None:
        r = "inconclusiva"  # ainda rodando (parcial) ou não chegou a abrir
    else:
        r = "reprovada" if editor_rc != 0 or dumps_novos > 0 or not out["roteiro_concluido"] else "aprovada"
    crit["sem_queda"] = {"valor": {"rc": editor_rc, "concluiu": out["roteiro_concluido"], "dumps": dumps_novos},
                         "resultado": r}
    crit["sem_travamento"] = {"valor": len(sem_resp), "resultado": "reprovada" if sem_resp else
                              ("aprovada" if amostras else "inconclusiva")}
    salvos = [b["salvou"] for b in bl]
    if not salvos or estado["ok"] is None:
        r = "inconclusiva" if not any(s is False for s in salvos) else "reprovada"
    else:
        r = "aprovada" if all(salvos) and estado["ok"] and len(salvos) == blocos_previstos else "reprovada"
    crit["sem_perda"] = {"valor": {"salvos_ok": sum(salvos), "blocos": len(bl), "reaberto_igual": estado["ok"]}, "resultado": r}
    k = (out["privada_mb"] or {}).get("por_hora")
    if k is None or minutos_validos < MIN_MINUTOS_CRESCIMENTO:
        r = "inconclusiva"
    else:
        r = "aprovada" if k <= META_CRESCIMENTO_MB_H else "reprovada"
    crit["memoria_crescimento_mb_h"] = {"valor": k, "meta": META_CRESCIMENTO_MB_H, "resultado": r}
    picos = [(out[c] or {}).get("max") for c in ("gdi", "user")]
    if all(p is None for p in picos):
        r = "inconclusiva"
    else:
        r = "reprovada" if any(p is not None and p >= LIMITE_GDI_USER for p in picos) else "aprovada"
    avisos = [f"{c} cresce {(out[c] or {}).get('por_hora')} por hora" for c in ("handles", "gdi", "user")
              if minutos_validos >= MIN_MINUTOS_CRESCIMENTO and ((out[c] or {}).get("por_hora") or 0) > CRESCIMENTO_RECURSOS_H]
    crit["recursos_do_windows"] = {"valor": {"gdi_max": picos[0], "user_max": picos[1],
                                             "handles_max": (out["handles"] or {}).get("max")},
                                   "resultado": "reprovada" if avisos and r == "aprovada" and horas >= HORAS_MINIMAS else r,
                                   "avisos": avisos}
    fps = [b["fps"] for b in bl if b.get("fps")]
    if len(fps) < 2:
        r, v = "inconclusiva", None
    else:
        v = round(fps[-1] / fps[0], 3)
        r = "aprovada" if v >= 1 - QUEDA_FPS_MAX else "reprovada"
    crit["fps_ultimo_sobre_primeiro"] = {"valor": v, "fps_blocos": fps, "resultado": r}
    out["criterios"] = crit
    rs = [c["resultado"] for c in crit.values()]
    if "reprovada" in rs:
        geral = "reprovada"
    elif "inconclusiva" in rs or horas < HORAS_MINIMAS:
        geral = "inconclusiva"
    else:
        geral = "aprovada"
    out["resultado"] = geral
    if horas < HORAS_MINIMAS:
        out["motivo_inconclusiva"] = f"só {horas} h medidas (precisa de {HORAS_MINIMAS} h)"
    return out


# ---------------------------------------------------------------- medição no Windows (ctypes)

class Medidor:
    """Memória, handles, GDI/USER, CPU e "não está respondendo" de um processo, sem psutil."""

    def __init__(self, pid: int):
        import ctypes
        from ctypes import wintypes
        self.ct, self.wt, self.pid = ctypes, wintypes, pid
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.u32 = ctypes.WinDLL("user32", use_last_error=True)
        self.k32.OpenProcess.restype = wintypes.HANDLE
        # QUERY_INFORMATION (GetGuiResources pede) | VM_READ
        self.h = self.k32.OpenProcess(0x0400 | 0x0010, False, pid)
        self.cpu0 = None
        self.ncpu = os.cpu_count() or 1

        class Mem(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                        ("PrivateUsage", ctypes.c_size_t)]
        self.Mem = Mem
        self.WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def janelas(self) -> list:
        ct, wt = self.ct, self.wt
        achadas = []

        def cb(hwnd, _):
            pid = wt.DWORD()
            self.u32.GetWindowThreadProcessId(hwnd, ct.byref(pid))
            if pid.value == self.pid and self.u32.IsWindowVisible(hwnd):
                achadas.append(hwnd)
            return True
        self.u32.EnumWindows(self.WNDENUMPROC(cb), 0)
        return achadas

    def cpu(self) -> float | None:
        ct, wt = self.ct, self.wt
        c, e, k, u = (wt.FILETIME() for _ in range(4))
        if not self.k32.GetProcessTimes(self.h, ct.byref(c), ct.byref(e), ct.byref(k), ct.byref(u)):
            return None
        tot = sum((f.dwHighDateTime << 32 | f.dwLowDateTime) for f in (k, u)) / 1e7
        agora = time.monotonic()
        ant, self.cpu0 = self.cpu0, (agora, tot)
        if ant is None or agora <= ant[0]:
            return None
        return round(100 * (tot - ant[1]) / (agora - ant[0]) / self.ncpu, 1)

    def amostra(self) -> dict:
        ct, wt = self.ct, self.wt
        m = self.Mem()
        m.cb = ct.sizeof(m)
        a: dict = {}
        if self.h and self.k32.K32GetProcessMemoryInfo(self.h, ct.byref(m), m.cb):
            a["privada_mb"] = round(m.PrivateUsage / 2**20, 1)
            a["ws_mb"] = round(m.WorkingSetSize / 2**20, 1)
        n = wt.DWORD()
        if self.h and self.k32.GetProcessHandleCount(self.h, ct.byref(n)):
            a["handles"] = n.value
        if self.h:
            a["gdi"] = self.u32.GetGuiResources(self.h, 0)
            a["user"] = self.u32.GetGuiResources(self.h, 1)
        a["cpu"] = self.cpu()
        js = self.janelas()
        a["janelas"] = len(js)
        a["sem_resposta"] = any(self.u32.IsHungAppWindow(j) for j in js)
        return a

    def fechar(self):
        if self.h:
            self.k32.CloseHandle(self.h)


def acordado(ligar: bool) -> None:
    """Não deixa o PC dormir nem apagar a tela enquanto mede (a saída Spout2 precisa desenhar)."""
    if os.name != "nt":
        return
    import ctypes
    es_continuous, es_system, es_display = 0x80000000, 0x00000001, 0x00000002
    ctypes.windll.kernel32.SetThreadExecutionState(es_continuous | (es_system | es_display if ligar else 0))


# ---------------------------------------------------------------- execução

def erros_windows(exe: str = EXE, minutos: float = 30, maximo: int = 3) -> list[str]:
    """Eventos 1000 (Application Error) recentes do editor, como o Visualizador de Eventos mostra.
    Não precisa de administrador. Só o texto do evento (o caminho do usuário é cortado)."""
    if os.name != "nt":
        return []
    ms = int(minutos * 60_000)
    q = f"*[System[(EventID=1000) and TimeCreated[timediff(@SystemTime) <= {ms}]]]"
    try:
        p = subprocess.run(["wevtutil", "qe", "Application", f"/q:{q}", "/f:text", "/rd:true", f"/c:{maximo * 5}"],
                           capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    try:
        texto = p.stdout.decode("oem", errors="replace")   # wevtutil escreve na página de código do console
    except LookupError:
        texto = p.stdout.decode("utf-8", errors="replace")
    eventos = [e.strip() for e in texto.split("Event[") if exe.lower() in e.lower()]
    return [limpar_usuario(e)[:3000] for e in eventos[:maximo]]


def limpar_usuario(t: str) -> str:
    """Tira o nome do usuário dos caminhos (C:\\Users\\<nome>\\ -> C:\\Users\\*\\)."""
    import re
    return re.sub(r"(?i)(\\users\\)[^\\]+", r"\1*", t)


def nomear(texto: str, app: Path | None) -> str:
    """Põe o nome da função (pelo .pdb ao lado do .exe) nas linhas 'inochi-creator-automacao.exe+0x...'
    que o editor ainda não nomeou. Roda depois da queda, com o dbghelp do Windows, no próprio PC."""
    if os.name != "nt" or app is None or not (app / EXE).exists():
        return texto
    import ctypes
    from ctypes import wintypes
    import re
    try:
        dbg = ctypes.WinDLL("dbghelp")
    except OSError:
        return texto
    h = wintypes.HANDLE(0x51A7)   # qualquer valor único serve quando não se "invade" o processo
    dbg.SymSetOptions.argtypes = [wintypes.DWORD]
    dbg.SymInitializeW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
    dbg.SymLoadModuleExW.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                     ctypes.c_uint64, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dbg.SymLoadModuleExW.restype = ctypes.c_uint64
    dbg.SymFromAddrW.argtypes = [wintypes.HANDLE, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64), ctypes.c_void_p]
    dbg.SymCleanup.argtypes = [wintypes.HANDLE]
    dbg.SymSetOptions(0x2 | 0x10)
    if not dbg.SymInitializeW(h, str(app), False):
        return texto
    try:
        base = dbg.SymLoadModuleExW(h, None, str(app / EXE), None, 0x10000000, 0, None, 0)
        if not base:
            return texto
        si = (ctypes.c_ubyte * (88 + 2 * 512))()

        def troca(m: re.Match) -> str:
            ctypes.memset(si, 0, len(si))
            ctypes.c_uint32.from_buffer(si, 0).value = 88
            ctypes.c_uint32.from_buffer(si, 80).value = 511
            desloc = ctypes.c_uint64()
            if not dbg.SymFromAddrW(h, base + int(m.group(2), 16), ctypes.byref(desloc), si):
                return m.group(0)
            nome = ctypes.wstring_at(ctypes.addressof(si) + 84)
            return f"{m.group(0)}  {nome}+0x{desloc.value:x}"
        return re.sub(r"(?m)^(.*" + re.escape(EXE) + r"\+0x([0-9a-fA-F]+))(?!.*  \S)$", troca, texto)
    finally:
        dbg.SymCleanup(h)


def coletar_falha(w: Path, destino: Path, app: Path | None = None) -> dict | None:
    """falha.txt/falha.dmp gravados pelo editor (tools/q13/ivt_falha.d) na queda; as linhas do
    executável ganham o nome da função pelo .pdb (nomear)."""
    txt, dmp = w / "falha.txt", w / "falha.dmp"
    if not txt.exists() and not dmp.exists():
        return None
    out: dict = {}
    if txt.exists():
        out["texto"] = limpar_usuario(nomear(txt.read_text(encoding="utf-8", errors="replace"), app))[:12000]
        destino.with_name("falha-q13.txt").write_text(out["texto"], encoding="utf-8")
    if dmp.exists():
        out["dump_kib"] = round(dmp.stat().st_size / 1024)
        shutil.copyfile(dmp, destino.with_name("falha-q13.dmp"))
        out["dump"] = "falha-q13.dmp"
    return out


def ler_json(p: Path) -> dict:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gravar(rel: dict, saida: Path) -> str:
    texto = json.dumps(rel, ensure_ascii=False, indent=1)
    try:
        Path(saida).write_text(texto, encoding="utf-8")
    except OSError as exc:
        print(f"  (não consegui gravar {Path(saida).name}: {exc})", flush=True)
    return texto


def rodar(app: Path, modelo: Path, work: Path, blocos_n: int, bloco_s: float, amostra_s: float, env: dict,
          rel: dict, saida: Path, serie_saida: Path) -> dict:
    import a06_open_models as opener
    w = work / "estresse"
    salvos = w / "salvos"
    config = w / "config"
    for d in (salvos, config):
        d.mkdir(parents=True, exist_ok=True)
    (config / "settings.json").write_text(json.dumps(opener.SETTINGS), encoding="utf-8")
    rel_ed, rot = w / "automacao.json", w / "roteiro.json"
    rot.write_text(json.dumps({"saida": str(rel_ed), "passos": roteiro(modelo, HERE / "p15" / "ivt_spout.dll", salvos,
                                                                       blocos_n, bloco_s)}), encoding="utf-8")
    total_s = blocos_n * (bloco_s + 20) + 120
    receptor = subprocess.Popen([str(HERE / "p15" / "p15_receber.exe"), "--nome", NOME_SPOUT, "--livre",
                                 "--segundos", str(total_s), "--saida", str(w / "receptor.json")],
                                cwd=HERE / "p15", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    dumps0 = opener._dumps()
    log = open(w / "editor-saida.txt", "wb")
    t0 = time.monotonic()
    editor = subprocess.Popen([str(app / EXE)], cwd=app, env=dict(env, INOCHI_CONFIG_PATH=str(config), IVT_AUTOMACAO=str(rot),
                                                                 IVT_FALHA_DIR=str(w)),
                              stdout=log, stderr=subprocess.STDOUT)
    med = Medidor(editor.pid)
    amostras: list[dict] = []
    ultimo_parcial = 0.0
    limite = total_s + 600
    try:
        while editor.poll() is None and time.monotonic() - t0 < limite:
            a = med.amostra()
            a["t"] = round(time.monotonic() - t0, 1)
            amostras.append(a)
            if a["t"] - ultimo_parcial >= 60:
                ultimo_parcial = a["t"]
                rel["q13"] = analisar(amostras, ler_json(rel_ed), None, 0, None, blocos_n)
                gravar(rel, saida)
                n = len([p for p in ler_json(rel_ed).get("passos", []) if p.get("acao") == "spout_fim"])
                print(f"  {a['t'] / 3600:5.2f} h  bloco {min(n + 1, blocos_n)}/{blocos_n}  memória {a.get('privada_mb')} MB  "
                      f"handles {a.get('handles')}  GDI {a.get('gdi')}" + ("  NÃO RESPONDE" if a.get("sem_resposta") else ""),
                      flush=True)
            time.sleep(amostra_s)
    finally:
        med.fechar()
        if editor.poll() is None:
            editor.kill()
            rel["editor_morto_pelo_limite"] = True
        editor.wait()
        log.close()
        # o receptor só grava o relatório no fim do tempo dele: esperar o que falta (o editor
        # termina antes do total previsto) em vez de matá-lo sem relatório
        try:
            receptor.wait(timeout=max(30.0, t0 + total_s - time.monotonic()) + 60)
        except subprocess.TimeoutExpired:
            receptor.kill()
    dumps = len(opener._dumps() - dumps0)
    rx = ler_json(w / "receptor.json")
    rx = {k: rx.get(k) for k in ("quadros_novos", "fps_recebido", "maior_intervalo_ms", "buracos_acima_de_100ms")} if rx else None
    out = analisar(amostras, ler_json(rel_ed), editor.returncode, dumps, rx, blocos_n)
    if editor.returncode or out["resultado"] == "reprovada":
        texto = (w / "editor-saida.txt").read_text(encoding="utf-8", errors="replace")
        out["editor_saida_fim"] = texto[-1500:]
    if editor.returncode:
        out["falha"] = coletar_falha(w, saida, app)
        out["erros_windows"] = erros_windows()
    out["tamanhos_salvos_kib"] = [round(p.stat().st_size / 1024) for p in sorted(salvos.glob("*.inx"))]
    serie_saida.write_text(json.dumps({"amostra_s": amostra_s, "amostras": amostras}), encoding="utf-8")
    return out


def conferir_falha(rc, falha: dict | None, eventos: list[str]) -> list[str]:
    """O que a queda de propósito (cair_teste) tem de deixar: o mesmo código do notebook, o
    endereço 0, quem chamou dentro do executável com nome de função e o minidump."""
    erros = []
    if rc is None or (rc & 0xFFFFFFFF) != 0xC0000005:
        erros.append(f"código de saída {rc}, esperado 0xC0000005")
    texto = (falha or {}).get("texto", "")
    if "endereco=0x0000000000000000" not in texto:
        erros.append("falha.txt sem o endereço 0")
    if not any(EXE.lower() + "+0x" in l.lower() and "creator.automacao." in l for l in texto.splitlines()):
        erros.append("falha.txt sem quem chamou (função do automacao.d pelo .pdb)")
    if not (falha or {}).get("dump_kib"):
        erros.append("sem falha.dmp")
    return erros


def testar_falha(saida: Path, mesa: bool) -> int:
    import a06_open_models as opener
    with tempfile.TemporaryDirectory(prefix="ivt-q13f-") as td:
        work = Path(td)
        app = opener.prepare_app(HERE / "programa", work, mesa, EXE)
        w = work / "falha"
        (w / "config").mkdir(parents=True)
        (w / "config" / "settings.json").write_text(json.dumps(opener.SETTINGS), encoding="utf-8")
        rot = w / "roteiro.json"
        rot.write_text(json.dumps({"saida": str(w / "automacao.json"), "passos": [{"acao": "cair_teste"}]}),
                       encoding="utf-8")
        env = dict(os.environ, INOCHI_CONFIG_PATH=str(w / "config"), IVT_AUTOMACAO=str(rot), IVT_FALHA_DIR=str(w))
        if mesa:
            env["GALLIUM_DRIVER"] = "llvmpipe"
        try:
            p = subprocess.run([str(work / "app" / EXE)], cwd=work / "app", env=env, capture_output=True, timeout=180)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = None
        falha = coletar_falha(w, saida, work / "app")
        time.sleep(5)   # o Windows grava o evento 1000 depois que o processo some
        eventos = erros_windows(minutos=10)
        erros = conferir_falha(rc, falha, eventos)
        rel = {"etapa": "Q13", "teste": "registro de queda", "app": app, "rc": rc, "falha": falha,
               "erros_windows": eventos, "erros": erros, "resultado": "aprovada" if not erros else "reprovada"}
        print(gravar(rel, saida))
        return 0 if not erros else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Q13: estresse de 24 h do editor")
    ap.add_argument("--horas", type=float, default=24.0)
    ap.add_argument("--bloco-s", type=float, default=3600.0)
    ap.add_argument("--amostra-s", type=float, default=5.0)
    ap.add_argument("--sem-pausas", action="store_true")
    ap.add_argument("--mesa", action="store_true", help="só no CI: OpenGL por software")
    ap.add_argument("--modelo-oficial", type=Path, action="append", default=[], help="só no CI: Aka/Midori locais")
    ap.add_argument("--saida", default=str(HERE / "resultado-q13.json"))
    ap.add_argument("--testar-falha", action="store_true",
                    help="só no CI: derruba o editor de propósito e confere falha.txt/falha.dmp")
    a = ap.parse_args(argv)
    if os.name != "nt":
        print("Este teste roda no Windows.")
        return 2
    import a06_medicao_dono as a06
    import a06_open_models as opener
    if a.testar_falha:
        return testar_falha(Path(a.saida), a.mesa)
    blocos_n = max(1, round(a.horas * 3600 / a.bloco_s))
    pacote = ler_json(HERE / "pacote-q13.json")
    saida = Path(a.saida)
    rel: dict = {"versao": VERSAO, "etapa": "Q13", "commit": pacote.get("commit"),
                 "executaveis_sha256": pacote.get("executaveis_sha256"), "inicio": time.strftime("%Y-%m-%d %H:%M"),
                 "gl": "Mesa (CI)" if a.mesa else "GPU da máquina", "blocos": blocos_n, "bloco_s": a.bloco_s,
                 "parcial": True}
    print(f"InochiVTuber - estresse de {a.horas:g} horas (Q13).\n", flush=True)
    print("1/3 Lendo o hardware...", flush=True)
    rel["hardware"] = a06.hardware()
    gravar(rel, saida)
    if not a.sem_pausas:
        print("\n - Deixe o notebook NA TOMADA e não desligue o PC. Ele não vai dormir enquanto o teste roda.\n"
              " - Pode usar o PC para coisas leves, mas não feche o editor: ele fecha sozinho no fim.\n"
              " - Se quiser ver no OBS, abra a fonte Spout2 'InochiVTuber' (como na P15).", flush=True)
        input("Aperte Enter para começar... ")
    acordado(True)
    try:
        with tempfile.TemporaryDirectory(prefix="ivt-q13-") as td:
            work = Path(td)
            oficiais, rel["avisos"] = a06.fetch_models(work, a.modelo_oficial)
            nomes = {m.name: m for m in oficiais}
            modelo = nomes.get("Midori.inx") or nomes.get("Aka.inx") or HERE / "modelos" / "assimetrico-400.inx"
            copia = work / "modelo" / modelo.name
            copia.parent.mkdir()
            shutil.copy2(modelo, copia)
            rel["modelo"] = modelo.name
            rel["app"] = opener.prepare_app(HERE / "programa", work, a.mesa, EXE)
            env = dict(os.environ)
            if a.mesa:
                env["GALLIUM_DRIVER"] = "llvmpipe"
            print(f"2/3 Rodando {blocos_n} bloco(s) de {a.bloco_s / 60:g} min com {modelo.name}. Um resumo por minuto:",
                  flush=True)
            rel["q13"] = rodar(work / "app", copia, work, blocos_n, a.bloco_s, a.amostra_s, env, rel, saida,
                               saida.with_name("amostras-q13.json"))
    finally:
        acordado(False)
    rel["parcial"] = False
    rel["fim"] = time.strftime("%Y-%m-%d %H:%M")
    texto = gravar(rel, saida)
    q = rel["q13"]
    print("\n3/3 Resumo:")
    for k, v in q["criterios"].items():
        print(f"  {k}: {v.get('valor')} -> {v.get('resultado')}")
    print(f"  GERAL: {q['resultado']}" + (f" ({q['motivo_inconclusiva']})" if q.get("motivo_inconclusiva") else ""))
    copiado = False
    try:
        subprocess.run(["clip"], input=texto.encode("utf-16-le"), check=True, timeout=10)
        copiado = True
    except (OSError, subprocess.SubprocessError):
        pass
    print("\nPronto. Resultado em:", saida.name)
    print("Já está copiado: cole no chat (Ctrl+V)." if copiado else "Abra o arquivo e cole o conteúdo no chat.")
    if not a.sem_pausas:
        input("\nAperte Enter para fechar.")
    return 0


def principal() -> int:
    try:
        return main()
    except KeyboardInterrupt:
        print("\nInterrompido. O que já foi medido ficou em resultado-q13.json (parcial).")
        return 1
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("\nDeu erro. O que já foi medido ficou em resultado-q13.json (marcado como parcial).\n"
              "Cole no chat esse arquivo e as linhas de erro acima.")
        try:
            input("\nAperte Enter para fechar.")
        except EOFError:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(principal())
