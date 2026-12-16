"""P18, correção proposta pelo Claude: exportação MP4/GIF que se pode cancelar sem estragar nada.

Mesma linha de comando do FFmpeg do piloto do Codex (tools/p18/pilot.py, commit 89fb69bd), com
quatro regras a mais. Foram achadas no teste de cancelamento (tools/p18_cancelar.py):

1. **Cancelar mata o FFmpeg e espera ele sair**, antes de apagar o temporário (no Windows, um
   arquivo aberto não se apaga).
2. **Conta os quadros mandados.** Se o laço parou antes do último (o aplicativo parou de mandar e
   fechou a entrada), o FFmpeg fecha um arquivo curto e válido. Esse arquivo é jogado fora e a
   função avisa.
3. **Confere o pedido de cancelamento depois que o FFmpeg termina**, logo antes de trocar o
   destino. Cancelar no último instante ainda vale, e o arquivo antigo fica.
4. **Confere os quadros do arquivo pronto** pelo relatório `-progress` do próprio FFmpeg, antes de
   trocar o destino.

O destino só é trocado (os.replace, atômico na mesma pasta) quando tudo bate.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time


class Cancelado(Exception):
    """A pessoa cancelou; o destino ficou como estava."""


class ExportacaoIncompleta(RuntimeError):
    """O FFmpeg terminou, mas o arquivo não tem todos os quadros; o destino ficou como estava."""


def opcoes(ffmpeg, clip, destino: Path, audio=None, palette=None, progresso: Path | None = None) -> list[str]:
    """A linha de comando do piloto (tools/p18/pilot.py: encode), mais o relatório de progresso."""
    modo = destino.suffix
    achatar = modo == ".mp4"
    pix = "rgb24" if achatar else "rgba"
    o = [str(ffmpeg), "-v", "error", "-nostdin", "-y", "-filter_threads", "2", "-filter_complex_threads", "2",
         "-f", "rawvideo", "-pixel_format", pix, "-video_size", f"{clip.width}x{clip.height}",
         "-framerate", str(clip.fps), "-i", "pipe:0"]
    if achatar:
        o += ["-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart"]
    elif modo == ".png":
        o += ["-vf", "palettegen=reserve_transparent=1", "-frames:v", "1", "-update", "1"]
    elif modo == ".gif":
        o += ["-i", str(palette), "-lavfi", "[0:v][1:v]paletteuse=dither=none:alpha_threshold=128",
              "-gifflags", "0", "-loop", "0"]
    else:
        raise ValueError(f"Formato incompatível: {modo}")
    o += ["-threads", "2"]
    if progresso is not None:
        o += ["-progress", str(progresso)]
    return o + [str(destino)]


def quadros_do_progresso(p: Path) -> int | None:
    """Último 'frame=' do relatório -progress do FFmpeg (o que ele de fato gravou)."""
    try:
        linhas = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    valores = [x.split("=", 1)[1] for x in linhas if x.startswith("frame=")]
    try:
        return int(valores[-1]) if valores else None
    except ValueError:
        return None


def _parar(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:  # pragma: no cover - não aconteceu nos testes
        proc.kill()
        proc.wait()


def exportar(ffmpeg, clip, destino: Path, quadro, audio=None, palette=None,
             cancelar: threading.Event | None = None) -> dict:
    """Exporta `clip.frames` quadros, pedindo cada um a `quadro(clip, i, achatar)` (que devolve um
    objeto com .tobytes()). Levanta Cancelado ou ExportacaoIncompleta sem tocar no destino."""
    destino = Path(destino)
    cancelar = cancelar or threading.Event()
    achatar = destino.suffix == ".mp4"
    tamanho = clip.width * clip.height * (3 if achatar else 4)
    esperado = 1 if destino.suffix == ".png" else clip.frames
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=destino.parent, prefix=".exportando-") as tmp:
        parcial = Path(tmp) / destino.name
        progresso = Path(tmp) / "progresso.txt"
        cmd = opcoes(ffmpeg, clip, parcial, audio, palette, progresso)
        with (Path(tmp) / "stderr.txt").open("w+b") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
            mandados = 0
            try:
                for i in range(clip.frames):
                    if cancelar.is_set():
                        raise Cancelado("cancelado durante o envio dos quadros")
                    dados = quadro(clip, i, achatar).tobytes()
                    if len(dados) != tamanho:
                        break   # o aplicativo parou de mandar: não conta como quadro
                    proc.stdin.write(dados)
                    mandados += 1
                proc.stdin.close()
                while True:
                    try:
                        rc = proc.wait(timeout=0.05)
                        break
                    except subprocess.TimeoutExpired:
                        if cancelar.is_set():
                            raise Cancelado("cancelado enquanto o FFmpeg fechava o arquivo") from None
            except BaseException as exc:
                _parar(proc)
                if isinstance(exc, BrokenPipeError):
                    log.seek(0)
                    raise RuntimeError("O FFmpeg fechou a entrada antes do último quadro: "
                                       + log.read().decode("utf-8", "replace")) from exc
                raise
            finally:
                _parar(proc)
            if cancelar.is_set():
                raise Cancelado("cancelado logo depois de o FFmpeg terminar")
            if rc != 0 or not parcial.is_file() or not parcial.stat().st_size:
                log.seek(0)
                raise RuntimeError(f"FFmpeg ({destino.suffix}), código {rc}: " + log.read().decode("utf-8", "replace"))
        if destino.suffix != ".png" and mandados != clip.frames:
            raise ExportacaoIncompleta(f"só {mandados} de {clip.frames} quadros foram mandados")
        gravados = quadros_do_progresso(progresso)
        if gravados is not None and gravados != esperado:
            raise ExportacaoIncompleta(f"o FFmpeg gravou {gravados} de {esperado} quadros")
        os.replace(parcial, destino)
    return {"segundos": round(time.perf_counter() - t0, 3), "quadros": mandados, "quadros_gravados": gravados}
