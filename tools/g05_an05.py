#!/usr/bin/env python3
"""G05, incremento 2 (rascunho): AN05 — miniaudio x dr_libs para abrir, decodificar, buscar e tocar.

O mesmo programa C (tools/g05/an05.c) é compilado com cada biblioteca, em versões fixadas por
commit e SHA-256 (BIBLIOTECAS). Um sinal de teste conhecido (senos e cliques em quadros exatos) vira
WAV 16/24 bits, FLAC, MP3 e OGG pelo FFmpeg do sistema, e cada biblioteca é medida em:

- abrir e ler: quantos quadros saem, igual ao original (sem perda) ou alinhado e com SNR (com perda);
- buscar: 22 posições, a leitura depois da busca tem de ser igual à leitura corrida;
- atraso: onde o clique cai, contra o FFmpeg (que entende o cabeçalho gapless do LAME);
- cancelar: parar no meio devolve "cancelado" em até um bloco;
- arquivo estragado: cortado, lixo, vazio, extensão errada e inexistente dão erro, nunca queda;
- converter para 48 kHz (PCM interno candidato) e tocar no dispositivo nulo (só miniaudio).

    python tools/g05_an05.py medir --work DIR [--output rel.json]
    python tools/g05_an05.py          # só confere o resultado guardado (docs/g05/an05.json)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FONTE = RAIZ / "tools/g05/an05.c"
GUARDADO = RAIZ / "docs/g05/an05.json"

BIBLIOTECAS = {
    "miniaudio.h": ("https://raw.githubusercontent.com/mackron/miniaudio/877ea4a7c2601c7b0f2a44e83dfac42e6470fea6/miniaudio.h",
                    "6b376c7fbb1352ba1e0e432ab66069b335ea9405e45cb6c30b97ef0f3c9c3e0e"),   # tag 0.11.26
    "dr_wav.h": ("https://raw.githubusercontent.com/mackron/dr_libs/dfbebc36e7a17a0f9511798c1bd77d96f0e74413/dr_wav.h",
                 "b5e762adf507b1d7ed02bc479475b5520a80522f32fa8e25701c4279e50f5969"),
    "dr_flac.h": ("https://raw.githubusercontent.com/mackron/dr_libs/dfbebc36e7a17a0f9511798c1bd77d96f0e74413/dr_flac.h",
                  "bd569c910a7c465e481fd50af84e2871e81e2154e30ac510d98f953cc0d5a546"),
    "dr_mp3.h": ("https://raw.githubusercontent.com/mackron/dr_libs/dfbebc36e7a17a0f9511798c1bd77d96f0e74413/dr_mp3.h",
                 "bd539c0cafee96a73b6075607aa3caae375ca1eda7eeb8479b87b33b16212570"),
    "stb_vorbis.c": ("https://raw.githubusercontent.com/nothings/stb/21866938dc8288aec83f31bb02e655a0d3847cd7/stb_vorbis.c",
                     "97a8febc738e6a29fafc8d8bc557c7f17ad3db7ba6544485f59395cc6008b764"),
}

TAXA = 48000
SEGUNDOS = 20
CLIQUES = (12_345, 240_000, 777_777)          # quadros exatos dos cliques (nos dois canais)
FORMATOS = {                                  # nome: (arquivo, argumentos do ffmpeg, sem perda)
    "wav16": ("sinal16.wav", None, True),
    "wav24": ("sinal24.wav", ["-c:a", "pcm_s24le"], True),
    "flac": ("sinal.flac", ["-c:a", "flac"], True),
    "mp3": ("sinal.mp3", ["-c:a", "libmp3lame", "-b:a", "192k"], False),
    "ogg": ("sinal.ogg", ["-c:a", "libvorbis", "-q:a", "5"], False),
}
LIBS = ("ma", "dr")
TOL_SEM_PERDA = 1.0 / 32768 / 2 + 1e-7       # meio passo de 16 bits
SNR_MIN_COM_PERDA = 25.0                      # dB, depois de alinhar


# ------------------------------------------------------------------ preparo

def baixar(destino: Path) -> dict:
    destino.mkdir(parents=True, exist_ok=True)
    out = {}
    for nome, (url, sha) in BIBLIOTECAS.items():
        p = destino / nome
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            with urllib.request.urlopen(url, timeout=120) as r:
                p.write_bytes(r.read())
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != sha:
            raise SystemExit(f"{nome}: SHA-256 {h} diferente do fixado {sha}")
        out[nome] = {"url": url, "sha256": sha}
    return out


def compilar(libs: Path, work: Path) -> dict:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise SystemExit("sem compilador C (gcc/cc)")
    exe = ".exe" if os.name == "nt" else ""
    res = {}
    for lib in LIBS:
        saida = work / f"an05-{lib}{exe}"
        extra = ["-lm"] + ([] if os.name == "nt" else ["-lpthread", "-ldl"])
        t = time.perf_counter()
        r = subprocess.run([cc, "-O2", "-std=c11", "-D_DEFAULT_SOURCE", f"-DUSAR_{lib.upper()}", "-I", str(libs),
                            str(FONTE), "-o", str(saida), "-s", *extra], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"compilar {lib}:\n{r.stderr[-3000:]}")
        res[lib] = {"exe": str(saida), "compilar_s": round(time.perf_counter() - t, 1),
                    "kib": round(saida.stat().st_size / 1024)}
    return res


def sinal(taxa: int = TAXA, segundos: int = SEGUNDOS) -> list[tuple[int, int]]:
    """16 bits estéreo: 440 Hz com envelope à esquerda, 1 kHz à direita, cliques nos quadros CLIQUES."""
    n = taxa * segundos
    cliques = {round(c * taxa / TAXA) for c in CLIQUES}
    q = []
    for i in range(n):
        t = i / taxa
        env = 0.3 + 0.2 * math.sin(2 * math.pi * 0.25 * t)
        e = env * math.sin(2 * math.pi * 440 * t)
        d = 0.25 * math.sin(2 * math.pi * 1000 * t)
        if i in cliques:
            e = d = 0.95
        q.append((round(e * 32767), round(d * 32767)))
    return q


def gravar_wav(p: Path, quadros, taxa: int) -> None:
    import array
    a = array.array("h", [v for par in quadros for v in par])
    if sys.byteorder == "big":
        a.byteswap()
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(a.tobytes())


def fixtures(work: Path) -> dict:
    ff = shutil.which("ffmpeg")
    if not ff:
        raise SystemExit("sem ffmpeg no PATH para codificar FLAC/MP3/OGG")
    base = work / FORMATOS["wav16"][0]
    gravar_wav(base, sinal(), TAXA)
    gravar_wav(work / "sinal441.wav", sinal(44100), 44100)
    for nome, (arq, args, _) in FORMATOS.items():
        if args:
            subprocess.run([ff, "-v", "error", "-y", "-i", str(base), *args, str(work / arq)], check=True)
    # estragados
    mp3 = (work / FORMATOS["mp3"][0]).read_bytes()
    flac = (work / FORMATOS["flac"][0]).read_bytes()
    (work / "cortado.mp3").write_bytes(mp3[: len(mp3) // 2])
    (work / "cortado.flac").write_bytes(flac[: len(flac) // 2])
    (work / "cortado.wav").write_bytes(base.read_bytes()[: 44 + 1000])
    (work / "lixo.ogg").write_bytes(hashlib.sha256(b"x").digest() * 2048)
    (work / "vazio.wav").write_bytes(b"")
    (work / "texto.mp3").write_bytes("isto não é áudio\n".encode() * 100)
    return {"ffmpeg": subprocess.run([ff, "-hide_banner", "-version"], capture_output=True, text=True).stdout.splitlines()[0]}


# ------------------------------------------------------------------ medir

def _np():
    import numpy as np
    return np


def _rodar(exe: str, *args, timeout=300) -> tuple[int, dict]:
    r = subprocess.run([exe, *map(str, args)], capture_output=True, text=True, timeout=timeout)
    if r.returncode not in (0, 2, 3):
        return r.returncode, {"queda": True, "stderr": r.stderr[-300:]}
    try:
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return r.returncode, {"saida_invalida": r.stdout[-300:]}


def _pcm(p: Path, canais: int = 2):
    np = _np()
    return np.fromfile(p, dtype="<f4").reshape(-1, canais)


def _referencia_ffmpeg(arq: Path, work: Path):
    saida = work / (arq.name + ".ref.f32")
    subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-i", str(arq), "-f", "f32le", "-ac", "2",
                    "-ar", str(TAXA), str(saida)], check=True)
    return _pcm(saida)


def _clique(x) -> int:
    np = _np()
    """primeiro clique: o maior pico perto do quadro esperado (o seno nunca passa de 0,5)."""
    a = np.abs(x[:, 0])
    i0 = CLIQUES[0]
    janela = a[max(0, i0 - 5000): i0 + 5000]
    return int(np.argmax(janela)) + max(0, i0 - 5000) - i0


def _snr(x, ref) -> float:
    np = _np()
    n = min(len(x), len(ref))
    e = x[:n] - ref[:n]
    return round(10 * math.log10(float(np.sum(ref[:n] ** 2)) / max(float(np.sum(e ** 2)), 1e-20)), 1)


def medir(work: Path) -> dict:
    np = _np()
    work.mkdir(parents=True, exist_ok=True)
    rel: dict = {"bibliotecas": baixar(work / "libs")}
    rel["binarios"] = compilar(work / "libs", work)
    rel["fixtures"] = fixtures(work)
    with wave.open(str(work / FORMATOS["wav16"][0])) as w:
        orig = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768
    n = len(orig)
    rng = np.random.default_rng(5)
    posicoes = [0, n - 1000] + sorted(int(p) for p in rng.integers(1, n - 2000, 20))
    rel["formatos"] = {}
    for fmt, (arq, _, sem_perda) in FORMATOS.items():
        caminho = work / arq
        ref = _referencia_ffmpeg(caminho, work)
        f = rel["formatos"][fmt] = {"kib": round(caminho.stat().st_size / 1024), "ffmpeg_quadros": len(ref),
                                    "ffmpeg_atraso": _clique(ref)}
        for lib in LIBS:
            exe = rel["binarios"][lib]["exe"]
            saida = work / f"{fmt}-{lib}.f32"
            rc, info = _rodar(exe, "ler", caminho, saida)
            m = f[lib] = {"codigo": rc}
            if rc:
                m["erro"] = info
                continue
            x = _pcm(saida)
            m.update(quadros=len(x), declarados=info["quadros_declarados"],
                     ms_por_minuto=round(info["segundos"] * 1000 * 60 / SEGUNDOS, 1))
            if sem_perda:
                k = min(len(x), n)
                m["erro_max"] = float(np.max(np.abs(x[:k] - orig[:k])))
                m["igual_ao_original"] = len(x) == n and m["erro_max"] <= TOL_SEM_PERDA
            else:
                m["atraso"] = _clique(x)
                m["atraso_vs_ffmpeg"] = m["atraso"] - f["ffmpeg_atraso"]
                m["quadros_vs_ffmpeg"] = len(x) - len(ref)
                d = m["atraso"]
                alinhado = x[d:] if d >= 0 else np.vstack([np.zeros((-d, 2), np.float32), x])
                m["snr_db"] = _snr(alinhado, orig)
            # busca: ler depois de buscar == leitura corrida (mesma biblioteca)
            piores, falhas = 0.0, []
            for pos in posicoes:
                b = work / "busca.f32"
                rc2, _ = _rodar(exe, "buscar", caminho, b, pos, 1024)
                y = _pcm(b) if rc2 == 0 else None
                esperado = x[pos: pos + 1024]
                if y is None or len(y) != len(esperado):
                    falhas.append(pos)
                    continue
                d = float(np.max(np.abs(y - esperado))) if len(y) else 0.0
                piores = max(piores, d)
                if d > 1e-6:
                    falhas.append(pos)
            m["busca"] = {"posicoes": len(posicoes), "exatas": len(posicoes) - len(falhas),
                          "pior_diferenca": round(piores, 6), "falhas": falhas[:6]}
            # cancelar no meio
            rc3, c = _rodar(exe, "ler", caminho, work / "cancelar.f32", "--parar-em", TAXA)
            m["cancelar"] = {"codigo": rc3, "quadros": c.get("quadros_lidos"),
                             "ok": rc3 == 3 and TAXA <= (c.get("quadros_lidos") or 0) < TAXA + 4096}
    # estragados
    rel["estragados"] = {}
    for nome in ("cortado.mp3", "cortado.flac", "cortado.wav", "lixo.ogg", "vazio.wav", "texto.mp3", "nao-existe.wav"):
        e = rel["estragados"][nome] = {}
        for lib in LIBS:
            t = time.perf_counter()
            rc, info = _rodar(rel["binarios"][lib]["exe"], "ler", work / nome, work / "estragado.f32", timeout=60)
            e[lib] = {"codigo": rc, "quadros": info.get("quadros_lidos"), "declarados": info.get("quadros_declarados"),
                      "queda": bool(info.get("queda")), "s": round(time.perf_counter() - t, 2)}
            if rc == 0:   # abriu: o editor só percebe o corte se leu menos do que o arquivo declara
                e[lib]["corte_percebido"] = (info.get("quadros_lidos") or 0) < (info.get("quadros_declarados") or 0)
    # 44,1 kHz -> 48 kHz
    conv = rel["converter_441_para_48k"] = {}
    for lib in LIBS:
        rc, info = _rodar(rel["binarios"][lib]["exe"], "ler", work / "sinal441.wav", work / "conv.f32", "--taxa", TAXA)
        if rc:
            conv[lib] = {"codigo": rc, "erro": info.get("erro")}
            continue
        x = _pcm(work / "conv.f32")
        d = _clique(x)
        alinhado = x[d:] if d >= 0 else np.vstack([np.zeros((-d, 2), np.float32), x])
        conv[lib] = {"codigo": 0, "quadros": len(x), "esperado": n, "atraso": d, "snr_db": _snr(alinhado, orig)}
    # tocar no dispositivo nulo
    toque = rel["tocar"] = {}
    for lib in LIBS:
        rc, info = _rodar(rel["binarios"][lib]["exe"], "tocar", work / FORMATOS["flac"][0], work / "toque.f32", timeout=120)
        if rc:
            toque[lib] = {"codigo": rc, "erro": info.get("erro")}
            continue
        x = _pcm(work / "toque.f32")
        toque[lib] = {"codigo": 0, "quadros": len(x), "igual_a_leitura": len(x) == n and bool(np.array_equal(x, _pcm(work / "flac-ma.f32"))),
                      "segundos": info["segundos"], "pior_desvio_relogio_ms": round(info["pior_desvio_relogio_s"] * 1000, 1),
                      "callbacks": info["callbacks"]}
    rel["avaliacao"] = avaliar(rel)
    return rel


# ------------------------------------------------------------------ avaliar

def avaliar(rel: dict) -> dict:
    """o que cada biblioteca cumpre do aceite do AN05; erros = o que reprova a medição em si."""
    av: dict = {"erros": []}
    for lib in LIBS:
        a = av[lib] = {}
        for fmt, (_, _, sem_perda) in FORMATOS.items():
            m = rel["formatos"][fmt][lib]
            if m["codigo"]:
                a[fmt] = "não abre"
                continue
            ok = m["igual_ao_original"] if sem_perda else m["snr_db"] >= SNR_MIN_COM_PERDA
            busca = m["busca"]["exatas"] == m["busca"]["posicoes"]
            notas = []
            if not ok:
                notas.append("leitura diferente do original")
            if not busca:
                notas.append(f"busca exata em {m['busca']['exatas']}/{m['busca']['posicoes']}")
            if not sem_perda and m["atraso_vs_ffmpeg"]:
                notas.append(f"atraso {m['atraso_vs_ffmpeg']:+d} quadros contra o FFmpeg")
            if not m["cancelar"]["ok"]:
                notas.append("cancelar falhou")
            a[fmt] = "ok" if not notas else "; ".join(notas)
        quedas = [k for k, v in rel["estragados"].items() if v[lib]["queda"]]
        calados = [k for k, v in rel["estragados"].items() if v[lib]["codigo"] == 0 and not v[lib].get("corte_percebido")]
        a["estragados"] = ("nenhuma queda" if not quedas else f"caiu em {quedas}") + (
            f"; lê parte sem aviso em {calados}" if calados else "")
        c = rel["converter_441_para_48k"][lib]
        a["converter_48k"] = (f"ok (SNR {c['snr_db']} dB)" if c["codigo"] == 0 and abs(c["quadros"] - c["esperado"]) <= 2
                              else "não converte" if c["codigo"] else f"{c['quadros']} quadros, esperado {c['esperado']}")
        t = rel["tocar"][lib]
        a["tocar"] = ("ok" if t["codigo"] == 0 and t["igual_a_leitura"] else
                      "não toca (o editor usaria o SDL)" if t["codigo"] else "toque diferente da leitura")
        if quedas:
            av["erros"].append(f"{lib}: arquivo estragado derrubou o programa: {quedas}")
    for lib in LIBS:
        for fmt in ("wav16", "wav24", "flac"):
            if rel["formatos"][fmt][lib].get("igual_ao_original") is False:
                av["erros"].append(f"{lib} {fmt}: leitura sem perda diferente do original")
    return av


def conferir(rel: dict | None = None) -> list[str]:
    rel = rel or json.loads(GUARDADO.read_text(encoding="utf-8"))
    erros = list(avaliar(rel)["erros"])
    for nome, (url, sha) in BIBLIOTECAS.items():
        b = rel["bibliotecas"].get(nome)
        if not b or b["sha256"] != sha or b["url"] != url:
            erros.append(f"{nome}: resultado guardado é de outra versão; rode medir de novo")
    if set(rel["formatos"]) != set(FORMATOS):
        erros.append("formatos do resultado guardado diferem de FORMATOS")
    return erros


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    m = sub.add_parser("medir")
    m.add_argument("--work", type=Path, required=True)
    m.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "medir":
        rel = medir(a.work)
        txt = json.dumps(rel, ensure_ascii=True, indent=1)
        if a.output:
            a.output.parent.mkdir(parents=True, exist_ok=True)
            a.output.write_text(txt + "\n", encoding="utf-8")
        print(json.dumps(rel["avaliacao"], ensure_ascii=True, indent=1))
        return 1 if rel["avaliacao"]["erros"] else 0
    erros = conferir()
    for e in erros:
        print("ERRO:", e)
    print("AN05 ok" if not erros else f"{len(erros)} erro(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
