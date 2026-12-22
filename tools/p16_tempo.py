#!/usr/bin/env python3
"""P16, parte do Claude: atraso e acerto das trilhas de boca contra os fonemas verdadeiros.

O piloto do Codex (branch codex/p16-sincronizacao-labial, commit b9288f73, só leitura) gera duas
trilhas por clipe: Rhubarb 1.14.0 fonético e energia/formantes. Ele mede só o início acústico,
porque não sabia onde cada fonema começa. Aqui a voz sintética diz isso: o eSpeak NG, chamado
pela biblioteca (libespeak-ng), avisa o instante de cada fonema que ele mesmo gera
(espeakEVENT_PHONEME). Com isso dá para medir, nas 20 frases do piloto e nas duas vozes:

- **atraso** da trilha: o deslocamento que melhor alinha "boca aberta" da trilha com as vogais
  verdadeiras (correlação, de -250 a +250 ms; positivo = a boca vem depois do som);
- **primeira abertura e último fechamento**: início da primeira vogal e fim da fala contra a
  primeira forma aberta e o fim da última forma não-repouso da trilha;
- **fechamentos bilabiais** (p, b, m): se a trilha fecha a boca (A ou X) em cada um e com que
  erro de tempo;
- **pausas** de 100 ms ou mais dentro da frase: se a trilha volta ao repouso (X).

Limite: o "verdadeiro" é o do sintetizador, não de uma boca filmada. Isso mede o algoritmo sem
ruído de anotação; o atraso contra articulação real continua com o protocolo do Codex (vídeo da
boca e três avaliadores).

    python tools/p16_tempo.py --piloto <checkout do piloto> --rhubarb <rhubarb[.exe]>
        [--espeak-lib <libespeak-ng.so|.dll>] [--espeak-data <pasta>] --work <pasta> --output r.json
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p16_bilabial  # noqa: E402

PILOTO_COMMIT = "b9288f73973db02067b0969e982f37f2f026b591"
VOZES = ("pt-br+m3", "pt-br+f3")   # as do piloto
# vozes que não foram usadas para escolher os limiares de tools/p16_bilabial.py (conferência)
VOZES_CONFERENCIA = ("pt-br+m1", "pt-br+m7", "pt-br+f1", "pt-br+f4", "pt")
PAUSA_PONTAS_S = 0.15                # o piloto põe 150 ms de silêncio em cada ponta
PASSO_S = 0.01
LAG_MAX_S = 0.25
PAUSA_MIN_S = 0.10
FOLGA_BILABIAL_S = 0.04
OCLUSAO_PADRAO_S = 0.05
CORRECAO_RHUBARB_S = 0.03

# abertura de cada forma do Rhubarb (A-H, X); a mesma régua serve para as duas trilhas
ABERTURA = {"A": 0.0, "B": 0.2, "C": 0.7, "D": 1.0, "E": 0.7, "F": 0.5, "G": 0.2, "H": 0.5, "X": 0.0}
FECHADAS = frozenset("AX")
ABERTA_MIN = 0.5

# metas provisórias desta medição (a meta do plano é a dos avaliadores: 80% coerente)
META_ATRASO_ABS_MS = 45        # ~1 quadro a 24 FPS: acima disso a boca "descola" do som
META_BILABIAL_PCT = 80
META_VOGAL_FECHADA_PCT = 5     # boca fechada no meio de vogal: no máximo 5% do tempo das vogais
META_PAUSAS_PCT = 80


# ---------------------------------------------------------------- eSpeak NG pela biblioteca

class _Evento(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("unique_identifier", ctypes.c_uint), ("text_position", ctypes.c_int),
                ("length", ctypes.c_int), ("audio_position", ctypes.c_int), ("sample", ctypes.c_int),
                ("user_data", ctypes.c_void_p), ("id", ctypes.c_char * 8)]


_CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.POINTER(_Evento))
EVENTO_FIM_LISTA, EVENTO_FONEMA = 0, 7
SAIDA_SINCRONA, INICIAR_COM_FONEMAS, CARACTERES_UTF8 = 2, 0x0001, 1


class Espeak:
    def __init__(self, lib: str | None, dados: str | None):
        nome = lib or ctypes.util.find_library("espeak-ng") or "libespeak-ng.so.1"
        if platform.system() == "Windows" and lib:
            os.add_dll_directory(str(Path(lib).resolve().parent))
        self.lib = ctypes.CDLL(nome)
        self.lib.espeak_Initialize.restype = ctypes.c_int
        self.lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        self.taxa = self.lib.espeak_Initialize(SAIDA_SINCRONA, 0, dados.encode() if dados else None, INICIAR_COM_FONEMAS)
        if self.taxa <= 0:
            raise RuntimeError("espeak_Initialize falhou")
        self.lib.espeak_Info.restype = ctypes.c_char_p
        self.lib.espeak_Info.argtypes = [ctypes.c_void_p]
        self.versao = self.lib.espeak_Info(None).decode()
        self._audio: list[np.ndarray] = []
        self._fonemas: list[tuple[int, str]] = []
        self._cb = _CALLBACK(self._receber)   # guardado: o C chama depois
        self.lib.espeak_SetSynthCallback(self._cb)
        self.lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
        self.lib.espeak_Synth.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int, ctypes.c_uint,
                                          ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]

    def _receber(self, wav, n, eventos) -> int:
        if wav and n > 0:
            self._audio.append(np.ctypeslib.as_array(wav, shape=(n,)).copy())
        i = 0
        while eventos[i].type != EVENTO_FIM_LISTA:
            e = eventos[i]
            if e.type == EVENTO_FONEMA:
                self._fonemas.append((e.sample, e.id.split(b"\0")[0].decode("latin-1")))
            i += 1
        return 0

    def falar(self, texto: str, voz: str) -> tuple[np.ndarray, list[tuple[float, str]]]:
        """Áudio int16 na taxa do eSpeak e [(início em s, fonema)], o último sendo o silêncio final."""
        if self.lib.espeak_SetVoiceByName(voz.encode()) != 0:
            raise RuntimeError(f"voz {voz} não existe")
        self._audio, self._fonemas = [], []
        t = texto.encode("utf-8") + b"\0"
        buf = ctypes.create_string_buffer(t)
        if self.lib.espeak_Synth(buf, len(t), 0, 0, 0, CARACTERES_UTF8, None, None) != 0:
            raise RuntimeError("espeak_Synth falhou")
        self.lib.espeak_Synchronize()
        audio = np.concatenate(self._audio) if self._audio else np.zeros(0, np.int16)
        return audio, [(s / self.taxa, f) for s, f in self._fonemas]


# ---------------------------------------------------------------- áudio

def reamostrar(x: np.ndarray, de: int, para: int) -> np.ndarray:
    """Passa-baixa (sinc com janela, corte 0,45 da taxa nova) e interpolação linear. Só numpy, e
    sem atraso: o filtro é simétrico e aplicado com 'same'."""
    x = x.astype(np.float64)
    if para < de:
        corte = 0.45 * para / de
        n = np.arange(-64, 65)
        h = 2 * corte * np.sinc(2 * corte * n) * np.hamming(len(n))
        x = np.convolve(x, h / h.sum(), mode="same")
    t = np.arange(int(round(len(x) * para / de))) * de / para
    return np.interp(t, np.arange(len(x)), x)


def gravar_wav(caminho: Path, amostras: np.ndarray, taxa: int) -> None:
    pcm = np.clip(np.round(amostras), -32768, 32767).astype("<i2")
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- verdade e métricas

def classe(f: str) -> str:
    # o eSpeak NG 1.52 marca a sílaba tônica no nome do fonema ('a, ,e); o 1.51 não
    f = f.lstrip("'ˈ,ˌ")
    if f.startswith("_") or not f:
        return "silencio"
    if f in ("p", "b", "m"):
        return "bilabial"
    if f in ("f", "v"):
        return "labiodental"
    if f[0] in "aeiouAEIOU&@3":
        return "vogal"
    if f[0] in "wj":
        return "semivogal"
    return "consoante"


def segmentos(fonemas: list[tuple[float, str]], fim: float, deslocamento: float) -> list[dict]:
    """[(início, fonema)] -> intervalos contíguos com classe, já com a pausa das pontas somada."""
    out = []
    for i, (t, f) in enumerate(fonemas):
        t2 = fonemas[i + 1][0] if i + 1 < len(fonemas) else fim
        if t2 > t:
            out.append({"ini": t + deslocamento, "fim": t2 + deslocamento, "fonema": f, "classe": classe(f)})
    return out


def ajustar_oclusivas(segs: list[dict], audio: np.ndarray, taxa: int, deslocamento: float) -> list[dict]:
    """O evento de fonema do eSpeak para p/b marca a soltura (o estouro), e o silêncio da oclusão
    (lábios fechados) fica no fim do fonema anterior. Aqui a oclusão vira parte do p/b: volta do
    evento enquanto o áudio está abaixo de 10% do RMS p95 do clipe (no máximo 150 ms), e o p/b
    passa a ter "fechado_ate" = instante da soltura. No b sonoro o evento marca o começo da oclusão
    (conferido no áudio: grave e fraco depois do evento), e o b fechado é o próprio intervalo. Para m, a boca fica fechada no fonema todo."""
    passo = max(1, int(taxa * 0.005))
    x = audio.astype(np.float64)
    rms = np.array([np.sqrt(np.mean(x[i:i + passo] ** 2)) for i in range(0, max(1, len(x) - passo), passo)])
    limiar = 0.10 * float(np.percentile(rms, 95)) if len(rms) else 0.0
    out = [dict(s) for s in segs]
    for i, s in enumerate(out):
        if s["classe"] != "bilabial":
            continue
        if s["fonema"] == "m":
            s["fechado_ini"], s["fechado_ate"] = s["ini"], s["fim"]
            continue
        ev = s["ini"] - deslocamento
        k = int(ev * taxa) // passo
        j = k
        while j > 0 and k - j < 30 and rms[min(j - 1, len(rms) - 1)] < limiar:
            j -= 1
        ini = j * passo / taxa + deslocamento
        if s["fonema"] == "b" and ev + deslocamento - ini < 0.02:
            # b sonoro: no eSpeak o evento do b marca o começo da oclusão (a "barra de voz", grave e
            # fraca), e não a soltura, como no p. Os lábios ficam fechados no intervalo do próprio b.
            s["fechado_ini"], s["fechado_ate"] = s["ini"], s["fim"]
            continue
        # p sem silêncio claro: usa 50 ms, a duração típica da oclusão
        ini = min(ini, ev + deslocamento - OCLUSAO_PADRAO_S)
        if i > 0 and ini < s["ini"]:
            ini = max(ini, out[i - 1]["ini"] + 0.01)
            out[i - 1]["fim"] = ini
            s["ini"] = ini
        s["fechado_ini"], s["fechado_ate"] = ini, ev + deslocamento
    return out


def amostrar(segs, duracao: float, valor) -> np.ndarray:
    n = int(math.ceil(duracao / PASSO_S))
    v = np.zeros(n)
    for s in segs:
        a, b = int(round(s["ini"] / PASSO_S)), int(round(s["fim"] / PASSO_S))
        v[max(0, a):min(n, b)] = valor(s)
    return v


def abertura_verdade(s) -> float:
    return {"vogal": 1.0, "semivogal": 0.5}.get(s["classe"], 0.0)


def trilha_em_segs(trilha: dict) -> list[dict]:
    return [{"ini": c["start"], "fim": c["end"], "forma": c["value"]} for c in trilha["mouthCues"]]


def melhor_atraso(verdade: np.ndarray, trilha: np.ndarray) -> tuple[float | None, float | None, float | None]:
    """(atraso em ms, correlação no atraso, correlação em 0). Atraso positivo: a trilha vem depois."""
    m = int(round(LAG_MAX_S / PASSO_S))
    n = min(len(verdade), len(trilha))
    a, b = verdade[:n], trilha[:n]

    def corr(k: int) -> float | None:
        x, y = (a[:n - k], b[k:]) if k >= 0 else (a[-k:], b[:n + k])
        if len(x) < 10 or x.std() == 0 or y.std() == 0:
            return None
        return float(np.corrcoef(x, y)[0, 1])

    rs = {k: corr(k) for k in range(-m, m + 1)}
    validos = {k: r for k, r in rs.items() if r is not None}
    if not validos:
        return None, None, None
    k = max(validos, key=lambda j: (validos[j], -abs(j)))
    return round(k * PASSO_S * 1000, 1), round(validos[k], 3), (round(rs[0], 3) if rs.get(0) is not None else None)


def medir(verdade: list[dict], trilha: dict) -> dict:
    duracao = trilha["duration"]
    cues = trilha_em_segs(trilha)
    v = amostrar(verdade, duracao, abertura_verdade)
    t = amostrar(cues, duracao, lambda c: ABERTURA[c["forma"]])
    atraso, r, r0 = melhor_atraso(v, t)
    fala = [s for s in verdade if s["classe"] != "silencio"]
    vogais = [s for s in verdade if s["classe"] == "vogal"]
    abertas = [c for c in cues if ABERTURA[c["forma"]] >= ABERTA_MIN]
    nao_repouso = [c for c in cues if c["forma"] != "X"]
    primeira = (abertas[0]["ini"] - vogais[0]["ini"]) * 1000 if abertas and vogais else None
    ultimo = (nao_repouso[-1]["fim"] - fala[-1]["fim"]) * 1000 if nao_repouso and fala else None
    # p, b, m: a boca tem de fechar (A ou X) em algum momento do intervalo, com folga de 40 ms
    bil = []
    for s in (x for x in verdade if x["classe"] == "bilabial"):
        a, b = s.get("fechado_ini", s["ini"]), s.get("fechado_ate", s["fim"])
        perto = [c for c in cues if c["forma"] in FECHADAS
                 and c["fim"] > a - FOLGA_BILABIAL_S and c["ini"] < b + FOLGA_BILABIAL_S]
        erro = min((c["ini"] - a for c in perto), key=abs) * 1000 if perto else None
        bil.append({"fonema": s["fonema"], "fechou": bool(perto), "erro_ms": None if erro is None else round(erro, 1)})
    por_fonema = {f: f"{sum(b['fechou'] for b in bil if b['fonema'] == f)}/{sum(b['fonema'] == f for b in bil)}"
                  for f in sorted({b["fonema"] for b in bil})}
    # o outro lado: boca fechada onde devia estar aberta (vogal) e em n/nh, que soam como m
    def tempo_fechado(classe_ou_fonemas) -> float | None:
        alvo = [x for x in verdade if (x["classe"] == classe_ou_fonemas if isinstance(classe_ou_fonemas, str)
                                       else x["fonema"].lstrip("',") in classe_ou_fonemas)]
        tot = sum(x["fim"] - x["ini"] for x in alvo)
        if tot <= 0:
            return None
        f = sum(max(0.0, min(c["fim"], x["fim"]) - max(c["ini"], x["ini"])) for x in alvo for c in cues
                if c["forma"] in FECHADAS)
        return 100 * f / tot
    vogal_fechada = tempo_fechado("vogal")
    n_fechado = tempo_fechado(("n", "J", "n^"))
    # pausas internas (não as pontas): a trilha tem de voltar ao repouso
    internas = [s for s in verdade if s["classe"] == "silencio" and s["fim"] - s["ini"] >= PAUSA_MIN_S
                and fala and fala[0]["ini"] < s["ini"] < fala[-1]["fim"]]
    pausas = [any(c["forma"] == "X" and min(c["fim"], s["fim"]) - max(c["ini"], s["ini"]) >= 0.5 * (s["fim"] - s["ini"])
                  for c in cues) for s in internas]
    return {"atraso_ms": atraso, "correlacao": r, "correlacao_sem_deslocar": r0,
            "primeira_abertura_ms": None if primeira is None else round(primeira, 1),
            "ultimo_fechamento_ms": None if ultimo is None else round(ultimo, 1),
            "bilabiais": len(bil), "bilabiais_fechadas": sum(b["fechou"] for b in bil), "bilabiais_por_fonema": por_fonema,
            "bilabial_erro_ms": [b["erro_ms"] for b in bil if b["erro_ms"] is not None],
            "pausas_internas": len(pausas), "pausas_detectadas": sum(pausas), "intervalos": len(cues),
            "vogal_fechada_pct": None if vogal_fechada is None else round(vogal_fechada, 2),
            "n_fechado_pct": None if n_fechado is None else round(n_fechado, 1)}


def pct(v: list[float], p: float):
    if not v:
        return None
    s = sorted(v)
    return round(s[max(0, math.ceil(p * len(s)) - 1)], 1)


def resumir(linhas: list[dict]) -> dict:
    """Agrega por método: nearest-rank, como nas metas do projeto."""
    out = {}
    for metodo in sorted({k for l in linhas for k in l["metodos"]}):
        ms = [l["metodos"][metodo] for l in linhas if metodo in l["metodos"]]
        atr = [m["atraso_ms"] for m in ms if m["atraso_ms"] is not None]
        bil_n = sum(m["bilabiais"] for m in ms)
        bil_ok = sum(m["bilabiais_fechadas"] for m in ms)
        erros = [abs(e) for m in ms for e in m["bilabial_erro_ms"]]
        por_f: dict[str, list[int]] = {}
        for m in ms:
            for f, v in m["bilabiais_por_fonema"].items():
                ok, n = (int(x) for x in v.split("/"))
                por_f.setdefault(f, [0, 0])
                por_f[f][0] += ok
                por_f[f][1] += n
        pa_n = sum(m["pausas_internas"] for m in ms)
        pa_ok = sum(m["pausas_detectadas"] for m in ms)
        prim = [m["primeira_abertura_ms"] for m in ms if m["primeira_abertura_ms"] is not None]
        ult = [m["ultimo_fechamento_ms"] for m in ms if m["ultimo_fechamento_ms"] is not None]
        corr = [m["correlacao"] for m in ms if m["correlacao"] is not None]
        mediana_atr = statistics.median(atr) if atr else None
        vf = [m["vogal_fechada_pct"] for m in ms if m.get("vogal_fechada_pct") is not None]
        nf = [m["n_fechado_pct"] for m in ms if m.get("n_fechado_pct") is not None]
        r = {
            "clipes": len(ms),
            "atraso_ms": {"mediana": mediana_atr, "p05": pct(atr, 0.05), "p95": pct(atr, 0.95),
                          "abs_p95": pct([abs(a) for a in atr], 0.95)},
            "correlacao_mediana": round(statistics.median(corr), 3) if corr else None,
            "primeira_abertura_ms": {"p50": pct(prim, 0.5), "p95_abs": pct([abs(x) for x in prim], 0.95)},
            "ultimo_fechamento_ms": {"p50": pct(ult, 0.5), "p95_abs": pct([abs(x) for x in ult], 0.95)},
            "bilabiais": f"{bil_ok}/{bil_n}", "bilabiais_por_fonema": {f: f"{v[0]}/{v[1]}" for f, v in sorted(por_f.items())},
            "bilabiais_pct": round(100 * bil_ok / bil_n, 1) if bil_n else None,
            "bilabial_erro_abs_ms": {"p50": pct(erros, 0.5), "p95": pct(erros, 0.95)},
            "pausas": f"{pa_ok}/{pa_n}", "pausas_pct": round(100 * pa_ok / pa_n, 1) if pa_n else None,
            "vogal_fechada_pct_mediana": round(statistics.median(vf), 2) if vf else None,
            "vogal_fechada_pct_p95": pct(vf, 0.95),
            "n_fechado_pct_mediana": round(statistics.median(nf), 1) if nf else None,
        }
        r["avaliacao"] = {
            "atraso": "inconclusiva" if mediana_atr is None else
                      ("aprovada" if abs(mediana_atr) <= META_ATRASO_ABS_MS else "reprovada"),
            "bilabiais": "inconclusiva" if r["bilabiais_pct"] is None else
                         ("aprovada" if r["bilabiais_pct"] >= META_BILABIAL_PCT else "reprovada"),
            "vogais_abertas": "inconclusiva" if r["vogal_fechada_pct_mediana"] is None else
                              ("aprovada" if r["vogal_fechada_pct_mediana"] <= META_VOGAL_FECHADA_PCT else "reprovada"),
            "pausas": "inconclusiva" if r["pausas_pct"] is None else
                      ("aprovada" if r["pausas_pct"] >= META_PAUSAS_PCT else "reprovada"),
        }
        r["todas_aprovadas"] = all(v == "aprovada" for v in r["avaliacao"].values())
        out[metodo] = r
    return out


def deslocar(lip, trilha: dict, segundos: float) -> dict:
    """Correção manual de fronteira, do jeito que a pessoa faria no JSON: move todas as fronteiras
    internas pelo mesmo tanto (positivo = mais tarde), mantém 0 e a duração, junta intervalos que
    sumirem, e passa pela validação do piloto (lipsync.make_track)."""
    dur = trilha["duration"]
    cues = []
    for c in trilha["mouthCues"]:
        ini = 0.0 if c["start"] == 0 else min(max(c["start"] + segundos, 0.0), dur)
        fim = dur if abs(c["end"] - dur) < 1e-9 else min(max(c["end"] + segundos, 0.0), dur)
        if fim - ini <= 1e-9:
            continue
        if cues and cues[-1]["value"] == c["value"]:
            cues[-1]["end"] = fim
        else:
            cues.append({"start": cues[-1]["end"] if cues else 0.0, "end": fim, "value": c["value"]})
    return lip.make_track(trilha["method"] + "+manual", dur, cues)


# ---------------------------------------------------------------- execução

def rhubarb(lip, rh: Path, wav: Path, dur: float, achados: list[dict], ident: str) -> dict:
    """Trilha do Rhubarb pelo piloto. Se a saída não for JSON válido, guarda o começo da saída
    crua e tenta mais uma vez: o achado fica registrado, e o clipe só falha se falhar de novo."""
    try:
        return lip.rhubarb_track(rh, wav, dur)
    except json.JSONDecodeError as exc:
        cru = subprocess.run([str(rh), "-r", "phonetic", "-f", "json", str(wav.resolve())], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=120)
        achado = {"id": ident, "erro": f"JSONDecodeError: {exc}"[:200], "stdout_inicio": cru.stdout[:300],
                  "stderr_fim": cru.stderr[-300:], "rc": cru.returncode}
        try:
            json.loads(cru.stdout)
            achado["segunda_vez"] = "JSON válido"
        except ValueError:
            achado["segunda_vez"] = "JSON inválido de novo"
        achados.append(achado)
        return lip.rhubarb_track(rh, wav, dur)


def carregar_piloto(piloto: Path):
    caminho = piloto / "tools" / "p16" / "lipsync.py"
    spec = importlib.util.spec_from_file_location("lipsync_piloto", caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_head(pasta: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(pasta), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def rodar(a) -> dict:
    piloto = a.piloto.resolve()
    lip = carregar_piloto(piloto)
    rate = lip.RATE
    frases = (piloto / "docs" / "p16" / "frases.txt").read_text(encoding="utf-8").splitlines()
    frases = [f for f in frases if f.strip()][: a.frases or None]
    esp = Espeak(a.espeak_lib, a.espeak_data)
    rh = a.rhubarb.resolve()
    rh_versao = subprocess.run([str(rh), "--version"], capture_output=True, text=True).stdout.strip()
    a.work.mkdir(parents=True, exist_ok=True)
    linhas, falhas, achados = [], [], []
    conferencia = []
    for voz in VOZES_CONFERENCIA if a.conferencia else ():
        for i, frase in enumerate(frases, 1):
            try:
                bruto, fonemas = esp.falar(frase, voz)
                pausa = np.zeros(int(round(PAUSA_PONTAS_S * rate)))
                audio = np.concatenate([pausa, reamostrar(bruto, esp.taxa, rate), pausa])
                wav = a.work / f"conf-{voz.replace('+', '-')}-{i:02}.wav"
                gravar_wav(wav, audio, rate)
                amostras = lip.read_audio(wav)
                verdade = ajustar_oclusivas(segmentos(fonemas, len(bruto) / esp.taxa, PAUSA_PONTAS_S), bruto, esp.taxa,
                                            PAUSA_PONTAS_S)
                trilha = lip.acoustic_track(amostras)
                conferencia.append({"id": f"{voz}-{i:02}", "voz": voz, "metodos": {
                    "energia-formantes": medir(verdade, trilha),
                    "energia-formantes+bilabial": medir(verdade, p16_bilabial.fechar_bilabiais(amostras, trilha,
                                                                                               lip.make_track))}})
            except Exception as exc:  # noqa: BLE001
                falhas.append({"id": f"conf-{voz}-{i:02}", "erro": f"{exc.__class__.__name__}: {exc}"[:300]})
    for voz in VOZES:
        for i, frase in enumerate(frases, 1):
            ident = f"{voz.split('+')[-1]}-{i:02}"
            try:
                bruto, fonemas = esp.falar(frase, voz)
                fim_fala = len(bruto) / esp.taxa
                pausa = np.zeros(int(round(PAUSA_PONTAS_S * rate)))
                audio = np.concatenate([pausa, reamostrar(bruto, esp.taxa, rate), pausa])
                wav = a.work / f"{ident}.wav"
                gravar_wav(wav, audio, rate)
                amostras = lip.read_audio(wav)
                verdade = ajustar_oclusivas(segmentos(fonemas, fim_fala, PAUSA_PONTAS_S), bruto, esp.taxa,
                                            PAUSA_PONTAS_S)
                metodos = {}
                t0 = time.perf_counter()
                metodos["energia-formantes"] = medir(verdade, lip.acoustic_track(amostras))
                t1 = time.perf_counter()
                metodos["rhubarb-phonetic"] = medir(verdade, rhubarb(lip, rh, wav, len(amostras) / rate, achados, ident))
                t2 = time.perf_counter()
                # correção manual de fronteira: a pessoa atrasa a trilha do Rhubarb em 30 ms (a
                # antecipação mediana medida) e confere de novo; a trilha editada passa na validação
                rh_trilha = rhubarb(lip, rh, wav, len(amostras) / rate, achados, ident)
                metodos["rhubarb-phonetic+30ms"] = medir(verdade, deslocar(lip, rh_trilha, CORRECAO_RHUBARB_S))
                # correção proposta: fechar m e b na trilha de energia (tools/p16_bilabial.py)
                metodos["energia-formantes+bilabial"] = medir(
                    verdade, p16_bilabial.fechar_bilabiais(amostras, lip.acoustic_track(amostras), lip.make_track))
                metodos["energia-formantes"]["ms"] = round((t1 - t0) * 1000, 1)
                metodos["rhubarb-phonetic"]["ms"] = round((t2 - t1) * 1000, 1)
                linhas.append({"id": ident, "voz": voz, "frase": frase,
                               "wav_sha256": hashlib.sha256(wav.read_bytes()).hexdigest(),
                               "fonemas": len(verdade), "metodos": metodos})
            except Exception as exc:  # noqa: BLE001 - registra e segue: um clipe ruim não esconde os outros
                falhas.append({"id": ident, "erro": f"{exc.__class__.__name__}: {exc}"[:300]})
    return {
        "schema_version": 1, "etapa": "P16", "parte": "tempo contra fonemas verdadeiros",
        "sistema": f"{platform.system()} {platform.release()}", "python": platform.python_version(),
        "numpy": np.__version__, "espeak_ng": esp.versao, "espeak_taxa": esp.taxa, "rhubarb": rh_versao,
        "piloto_commit": git_head(piloto), "piloto_commit_esperado": PILOTO_COMMIT,
        "metas": {"atraso_abs_ms": META_ATRASO_ABS_MS, "bilabiais_pct": META_BILABIAL_PCT,
                  "vogal_fechada_pct": META_VOGAL_FECHADA_PCT, "pausas_pct": META_PAUSAS_PCT},
        "resumo": resumir(linhas), "vozes_conferencia": list(VOZES_CONFERENCIA) if a.conferencia else [],
        "resumo_vozes_conferencia": resumir(conferencia) if conferencia else None, "falhas": falhas, "achados_rhubarb_json": achados, "clipes": linhas,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--piloto", type=Path, required=True, help=f"checkout do piloto do Codex ({PILOTO_COMMIT[:8]})")
    ap.add_argument("--rhubarb", type=Path, required=True)
    ap.add_argument("--espeak-lib")
    ap.add_argument("--espeak-data")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--frases", type=int, default=0, help="só as N primeiras (teste)")
    ap.add_argument("--sem-conferencia", dest="conferencia", action="store_false",
                    help="pula as 5 vozes que não entraram na escolha dos limiares")
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    rel = rodar(a)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"resumo": rel["resumo"], "resumo_vozes_conferencia": rel["resumo_vozes_conferencia"], "falhas": rel["falhas"], "achados_rhubarb_json": rel["achados_rhubarb_json"]},
                     ensure_ascii=False, indent=1))
    if rel["piloto_commit"] not in (None, PILOTO_COMMIT):
        print(f"piloto em {rel['piloto_commit']}, esperado {PILOTO_COMMIT}", file=sys.stderr)
        return 1
    return 1 if rel["falhas"] or not rel["clipes"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
