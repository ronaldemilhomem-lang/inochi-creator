#!/usr/bin/env python3
"""P18, parte do Claude: cancelamento da exportação MP4/GIF no piloto do Codex.

O piloto (branch codex/p18-validacao-windows-modelos, commit 89fb69bd, só leitura) grava num
arquivo temporário ao lado do destino e só troca o destino quando o FFmpeg termina bem. O
cancelamento ficou para a J01/J02. Aqui se mede o que acontece hoje quando a exportação para no
meio, chamando a função `encode` do piloto sem mudar nada nela:

- **cancelar** no meio: a pessoa aperta Cancelar enquanto os quadros vão para o FFmpeg (o
  aplicativo levanta uma exceção no laço de quadros; o piloto mata o FFmpeg);
- **parar de mandar**: o aplicativo só para de mandar quadros e fecha a entrada (o jeito
  "educado" de parar um processo por pipe);
- **cancelar no fim**: o FFmpeg é morto logo depois do último quadro, enquanto fecha o arquivo;
- cada um com o destino **ausente** e com um destino **que já existia** (exportação anterior).

Para cada caso: se a função avisa, em quanto tempo volta, se o FFmpeg ainda está vivo, se o
destino ficou como estava, se sobrou arquivo na pasta e, se o destino mudou, quantos quadros ele
tem.

    python tools/p18_cancelar.py --piloto <checkout do piloto> --ffmpeg <ffmpeg do perfil> \
        --ffprobe <ffprobe> --work <pasta> --output r.json
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time

PILOTO_COMMIT = "89fb69bdda475a08059e55b4f0e8f45e3dca9f3e"
REPETICOES_FIM = 5
CORTE = 0.4                 # fração dos quadros mandada antes de cancelar ou parar
ESPERA_FIM_S = 0.02         # "cancelar no fim": mata o FFmpeg este tempo depois do último quadro
CONTEUDO_ANTIGO = b"exportacao anterior que a pessoa quer manter\n" * 64


class Cancelado(Exception):
    """O que o aplicativo levantaria quando a pessoa aperta Cancelar."""


class _Vazio:
    def tobytes(self) -> bytes:
        return b""


def carregar_piloto(piloto: Path):
    spec = importlib.util.spec_from_file_location("p18_piloto", piloto / "tools" / "p18" / "pilot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def quadros(ffprobe: str, p: Path) -> int | None:
    if p.suffix == ".gif":
        # o ffprobe do perfil do piloto não conta os quadros do GIF; o piloto também usa o Pillow
        try:
            from PIL import Image
            with Image.open(p) as im:
                return int(im.n_frames)
        except (OSError, ImportError, ValueError):
            return None
    try:
        r = subprocess.run([ffprobe, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                            "stream=nb_read_frames", "-of", "json", str(p)], capture_output=True, text=True, timeout=120)
        return int(json.loads(r.stdout)["streams"][0]["nb_read_frames"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        return None


class Instrumento:
    """Troca, só durante um caso, o desenho de quadro e o Popen do módulo do piloto, para
    cancelar no ponto certo e guardar o processo do FFmpeg."""

    def __init__(self, lip, modo: str, total: int):
        self.lip, self.modo, self.total = lip, modo, total
        self.corte = max(1, int(total * CORTE))
        self.processos: list[subprocess.Popen] = []
        self.t_cancelou: float | None = None
        self.evento = threading.Event()   # o botão Cancelar, para a versão corrigida
        self._desenhar = lip.draw_frame
        self._popen = lip.subprocess.Popen

    def __enter__(self):
        inst = self

        class Popen(self._popen):  # type: ignore[misc, valid-type]
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                inst.processos.append(self)

        def desenhar(clip, index, flatten=False):
            if index == inst.corte and inst.modo == "cancelar":
                inst.t_cancelou = time.perf_counter()
                inst.evento.set()
                raise Cancelado("a pessoa apertou Cancelar")
            if index >= inst.corte and inst.modo == "parar_de_mandar":
                if inst.t_cancelou is None:
                    inst.t_cancelou = time.perf_counter()
                return _Vazio()
            if index == clip.frames - 1 and inst.modo == "cancelar_no_fim":
                # a pessoa aperta Cancelar junto com o último quadro: o botão vale na hora (evento);
                # o aplicativo leva ESPERA_FIM_S para matar o FFmpeg, que nesse meio tempo fecha o arquivo
                proc = inst.processos[-1]
                inst.t_cancelou = time.perf_counter()
                inst.evento.set()

                def matar():
                    time.sleep(ESPERA_FIM_S)
                    proc.kill()
                threading.Thread(target=matar, daemon=True).start()
            return inst._desenhar(clip, index, flatten)

        self.lip.draw_frame = desenhar
        self.lip.subprocess.Popen = Popen
        return self

    def __exit__(self, *exc):
        self.lip.draw_frame = self._desenhar
        self.lip.subprocess.Popen = self._popen
        return False


def caso(lip, ffmpeg: Path, ffprobe: str, pasta: Path, formato: str, modo: str, destino_antes: str,
         versao: str = "piloto") -> dict:
    pasta.mkdir(parents=True, exist_ok=True)
    if formato == "mp4":
        clip = lip.Clip(1280, 720, 30, 300)
        destino = pasta / "exportacao.mp4"
    else:
        clip = lip.Clip(640, 360, 30, 150)
        destino = pasta / "exportacao.gif"
    extras = pasta.parent / f"{pasta.name}-insumos"
    extras.mkdir(parents=True, exist_ok=True)
    audio = paleta = None
    if formato == "mp4":
        audio = extras / "audio.wav"
        lip.write_audio(audio, clip.duration)
    else:
        paleta = extras / "paleta.png"
        lip.encode(ffmpeg, None, clip, paleta)   # a paleta é feita antes; o cancelamento é no GIF
    if destino_antes == "existia":
        destino.write_bytes(CONTEUDO_ANTIGO)
    sha_antes = sha(destino)
    antes = sorted(p.name for p in pasta.iterdir())
    inst = Instrumento(lip, modo, clip.frames)
    erro = None
    t0 = time.perf_counter()
    with inst:
        try:
            if versao == "piloto":
                lip.encode(ffmpeg, None, clip, destino, audio, palette=paleta)
            else:
                import p18_exportar
                p18_exportar.exportar(ffmpeg, clip, destino, lambda c, i, f: lip.draw_frame(c, i, f), audio, paleta,
                                      cancelar=inst.evento)
        except BaseException as exc:  # noqa: BLE001 - o tipo da exceção é o resultado
            erro = f"{exc.__class__.__name__}: {str(exc)[:160]}"
    t1 = time.perf_counter()
    vivos = [p.pid for p in inst.processos if p.poll() is None]
    for p in inst.processos:
        if p.poll() is None:
            p.kill()
            p.wait()
    depois = sorted(p.name for p in pasta.iterdir())
    sha_depois = sha(destino)
    if sha_antes is None:
        estado = "ausente" if sha_depois is None else "criado"
    else:
        estado = "intacto" if sha_depois == sha_antes else ("apagado" if sha_depois is None else "substituido")
    out = {
        "versao": versao, "formato": formato, "modo": modo, "destino_antes": destino_antes,
        "quadros_pedidos": clip.frames, "quadros_mandados_antes_de_parar": inst.corte if modo != "cancelar_no_fim" else clip.frames,
        "avisou_erro": erro is not None, "erro": erro,
        "ms_do_cancelamento_ate_voltar": round((t1 - inst.t_cancelou) * 1000, 1) if inst.t_cancelou else None,
        "ms_total": round((t1 - t0) * 1000, 1),
        "ffmpeg_vivo_depois": bool(vivos), "processos_ffmpeg": len(inst.processos),
        "destino": estado, "sobras_na_pasta": [n for n in depois if n not in antes and n != destino.name],
    }
    if estado in ("criado", "substituido"):
        out["quadros_no_destino"] = quadros(ffprobe, destino)
    out["avaliacao"] = avaliar(out)
    return out


def avaliar(c: dict) -> dict:
    if c["modo"] == "sem_cancelar":
        problemas = []
        if c["avisou_erro"]:
            problemas.append("falhou sem cancelamento: " + str(c["erro"]))
        if c["destino"] not in ("criado", "substituido") or c.get("quadros_no_destino") != c["quadros_pedidos"]:
            problemas.append(f"destino {c['destino']} com {c.get('quadros_no_destino')} quadros")
        if c["sobras_na_pasta"] or c["ffmpeg_vivo_depois"]:
            problemas.append("sobras ou FFmpeg vivo")
        return {"ok": not problemas, "problemas": problemas}
    return _avaliar_cancelamento(c)


def _avaliar_cancelamento(c: dict) -> dict:
    """O que a J01/J02 vai exigir de um cancelamento: destino como estava, nada sobrando, FFmpeg
    morto, e a função dizendo que não exportou. 'parar_de_mandar' mostra o risco do caminho
    educado: o FFmpeg fecha um arquivo curto e válido, e o piloto o aceita."""
    problemas = []
    esperado = "intacto" if c["destino_antes"] == "existia" else "ausente"
    if c["destino"] != esperado:
        problemas.append(f"destino {c['destino']} (esperado {esperado})"
                         + (f", com {c.get('quadros_no_destino')} de {c['quadros_pedidos']} quadros"
                            if c.get("quadros_no_destino") is not None else ""))
    if c["sobras_na_pasta"]:
        problemas.append("sobrou arquivo na pasta: " + ", ".join(c["sobras_na_pasta"]))
    if c["ffmpeg_vivo_depois"]:
        problemas.append("FFmpeg continuou rodando")
    if not c["avisou_erro"]:
        problemas.append("a função voltou como se tivesse exportado")
    if c["ms_do_cancelamento_ate_voltar"] is not None and c["ms_do_cancelamento_ate_voltar"] > 1000:
        problemas.append("levou mais de 1 s para parar")
    return {"ok": not problemas, "problemas": problemas}


def git_head(pasta: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(pasta), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--piloto", type=Path, required=True, help=f"checkout do piloto do Codex ({PILOTO_COMMIT[:8]})")
    ap.add_argument("--ffmpeg", type=Path, required=True)
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    lip = carregar_piloto(a.piloto.resolve())
    ffmpeg = a.ffmpeg.resolve()
    linha_versao = subprocess.run([str(ffmpeg), "-version"], capture_output=True, text=True).stdout.splitlines()[:1]
    casos = []
    for versao in ("piloto", "corrigido"):
        for formato in ("mp4", "gif"):
            for modo in ("cancelar", "parar_de_mandar", "cancelar_no_fim", "sem_cancelar"):
                # cancelar no fim é uma corrida com o FFmpeg terminando: repete para ver a frequência
                reps = REPETICOES_FIM if modo == "cancelar_no_fim" else 1
                for destino_antes, rep in ((d, r) for d in ("ausente", "existia") for r in range(1, reps + 1)):
                    pasta = a.work / f"{versao}-{formato}-{modo}-{destino_antes}-{rep}"
                    try:
                        c = caso(lip, ffmpeg, a.ffprobe, pasta, formato, modo, destino_antes, versao)
                        c["repeticao"] = rep
                    except Exception as exc:  # noqa: BLE001 - erro do próprio caso vira linha do relatório
                        c = {"versao": versao, "formato": formato, "modo": modo, "destino_antes": destino_antes,
                             "erro_do_teste": f"{exc.__class__.__name__}: {exc}"[:300], "avaliacao": {"ok": False}}
                    casos.append(c)
                    print(f"{versao} {formato} {modo} {destino_antes}: {c.get('avaliacao')}", flush=True)
    rel = {"schema_version": 1, "etapa": "P18", "parte": "cancelamento",
           "sistema": f"{platform.system()} {platform.release()}", "python": platform.python_version(),
           "ffmpeg": linha_versao[0] if linha_versao else None, "piloto_commit": git_head(a.piloto.resolve()),
           "piloto_commit_esperado": PILOTO_COMMIT, "casos": casos,
           "resumo": {f"{c['versao']}/{c['formato']}/{c['modo']}/{c['destino_antes']}" + (f"#{c['repeticao']}" if c.get("repeticao", 1) > 1 or c["modo"] == "cancelar_no_fim" else ""): "ok" if c["avaliacao"].get("ok")
                      else "; ".join(c["avaliacao"].get("problemas") or [c.get("erro_do_teste", "?")]) for c in casos}}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rel["resumo"], ensure_ascii=False, indent=1))
    if rel["piloto_commit"] not in (None, PILOTO_COMMIT):
        print(f"piloto em {rel['piloto_commit']}, esperado {PILOTO_COMMIT}", file=sys.stderr)
        return 1
    # o piloto é medido como está (os problemas dele são o achado); a versão corrigida tem de passar
    # em tudo, e as duas têm de exportar bem quando ninguém cancela
    ruins = [k for k, v in rel["resumo"].items() if v != "ok" and (k.startswith("corrigido/") or "/sem_cancelar/" in k)]
    if ruins or any("erro_do_teste" in c for c in casos):
        print("falhou: " + ", ".join(ruins), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
