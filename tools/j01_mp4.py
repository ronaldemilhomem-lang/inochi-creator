#!/usr/bin/env python3
"""J01 (rascunho): exportar MP4 — offline, com fila, duração, FPS, resolução, áudio e codec aprovado,
sem limite arbitrário.

O que vem antes:
- **P18 / P20 / ADR-004:** FFmpeg 7.1.5 no perfil LGPL do piloto (encoders `mpeg4` e `aac`, sem
  GPL nem nonfree), aprovado pelo dono em 16/12. **H.264 só depois da E02** (licença e patentes).
- **P18 (parte do Claude):** cancelar sem estragar o destino (`tools/p18_exportar.py`): grava num
  temporário na mesma pasta, confere os quadros e só então troca o destino.
- **G05 / AN06:** o áudio é o relógio mestre; o quadro i leva as amostras
  [⌊i·sr/fps⌋, ⌊(i+1)·sr/fps⌋); claquete no começo e aos 10 min a menos de 1 quadro a 60 qps.
- **E03:** 4K e 24/30/60 qps; sem limite de 10 min; estimar disco, RAM e tempo; quadros em fluxo,
  fila e cancelamento; falta de espaço recuperável.

Partes:
1. `Pedido` + `validar`: o que se pode pedir. Tamanho ímpar é ajustado (o yuv420p exige par) com
   aviso, em vez de travar o botão como o editor faz. H.264 é recusado com o motivo.
2. `estimar`: disco (conservador), memória (constante: um quadro e o cano) e tempo.
3. `exportar`: o FFmpeg do perfil aprovado por um cano, com progresso, cancelamento e conferência.
4. `Fila`: uma exportação de cada vez numa linha própria; cancelar uma não para as outras; falta
   de espaço vira estado "sem_espaco" e o arquivo antigo fica.

Uso:
  python tools/j01_mp4.py                     confere as regras (sem FFmpeg)
  python tools/j01_mp4.py --ffmpeg F --ffprobe P [--leitor L] --work D --output R
      exporta de verdade: 24/29,97/60 qps, 4K, sem áudio, fila com cancelamento e disco cheio, e
      (com --leitor, um FFmpeg completo usado só para ler) a claquete aos 10 min
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
from p18_exportar import Cancelado, ExportacaoIncompleta, _parar, quadros_do_progresso  # noqa: E402

LACUNAS = ROOT / "docs/j01/lacunas.json"
CODECS = {"mpeg4": {"aprovado": True, "args": ["-c:v", "mpeg4", "-q:v", "3"]},
          "h264": {"aprovado": False, "motivo": "H.264 só depois da E02 (licença e patentes do codec); "
                                                 "o perfil aprovado na P20 não tem encoder H.264"}}
FPS_COMUNS = {"24": Fraction(24), "25": Fraction(25), "29.97": Fraction(30000, 1001), "30": Fraction(30),
              "50": Fraction(50), "60": Fraction(60)}
MAX_LADO = 8192          # limite do mpeg4 (parte 2) e do ffmpeg para o codec; não é limite de duração
BPP_ESTIMATIVA = 0.35    # bits por pixel por quadro no mpeg4 q3, conservador (medido abaixo: <= 0,2)
AUDIO_KBPS = 96
FOLGA_DISCO = 1.5        # exige 1,5x a estimativa + 200 MB livres
FOLGA_FIXA = 200 * 1024 * 1024


class Recusado(ValueError):
    pass


class SemEspaco(RuntimeError):
    pass


@dataclass
class Pedido:
    destino: Path
    largura: int
    altura: int
    fps: Fraction
    quadros: int
    codec: str = "mpeg4"
    audio: Path | None = None           # WAV do relógio mestre (G05), já com a duração exata
    avisos: list = field(default_factory=list)

    @property
    def duracao(self) -> Fraction:
        return self.quadros / self.fps


def validar(destino, largura: int, altura: int, fps, quadros: int, codec: str = "mpeg4", audio=None) -> Pedido:
    """devolve o pedido ajustado ou levanta Recusado com o motivo."""
    avisos = []
    if isinstance(fps, str):
        if fps not in FPS_COMUNS:
            raise Recusado(f"qps desconhecido: {fps}")
        fps = FPS_COMUNS[fps]
    fps = Fraction(fps)
    if not (Fraction(1) <= fps <= Fraction(240)):
        raise Recusado(f"qps fora de 1..240: {float(fps)}")
    if codec not in CODECS:
        raise Recusado(f"codec desconhecido: {codec}")
    if not CODECS[codec]["aprovado"]:
        raise Recusado(CODECS[codec]["motivo"])
    if quadros < 1:
        raise Recusado("a animação não tem quadros")
    if largura < 16 or altura < 16 or largura > MAX_LADO or altura > MAX_LADO:
        raise Recusado(f"tamanho fora de 16..{MAX_LADO}: {largura}x{altura}")
    if largura % 2 or altura % 2:
        nl, na = largura + largura % 2, altura + altura % 2
        avisos.append(f"o MP4 (yuv420p) precisa de tamanho par: {largura}x{altura} vira {nl}x{na}; "
                      "a câmera desenha 1 px a mais")
        largura, altura = nl, na
    destino = Path(destino)
    if destino.suffix.lower() != ".mp4":
        raise Recusado("o destino tem de terminar em .mp4")
    return Pedido(destino, largura, altura, fps, quadros, codec, Path(audio) if audio else None, avisos)


def estimar(p: Pedido, ms_por_quadro: float = 4.0) -> dict:
    """disco (conservador), memória e tempo. A memória não cresce com a duração: um quadro no
    programa e o cano do sistema."""
    seg = float(p.duracao)
    video = p.largura * p.altura * float(p.fps) * seg * BPP_ESTIMATIVA / 8
    audio = AUDIO_KBPS * 1000 / 8 * seg if p.audio else 0
    quadro = p.largura * p.altura * 3
    return {"segundos_de_video": round(seg, 3), "disco_bytes": int(video + audio),
            "memoria_bytes": quadro * 2 + 64 * 1024 * 1024,   # quadro atual + o que está no cano + FFmpeg
            "tempo_s": round(p.quadros * ms_por_quadro / 1000, 1)}


def conferir_espaco(p: Pedido, uso=shutil.disk_usage) -> None:
    precisa = estimar(p)["disco_bytes"] * FOLGA_DISCO + FOLGA_FIXA
    livre = uso(p.destino.parent).free
    if livre < precisa:
        raise SemEspaco(f"faltam {math.ceil((precisa - livre) / 2**20)} MB em {p.destino.parent} "
                        f"(precisa de uns {math.ceil(precisa / 2**20)} MB, tem {livre // 2**20} MB)")


# ------------------------------------------------------------------ áudio pelo relógio mestre

def amostras_do_quadro(i: int, sr: int, fps: Fraction) -> tuple[int, int]:
    """G05: o quadro i leva [⌊i·sr/fps⌋, ⌊(i+1)·sr/fps⌋)."""
    return (i * sr * fps.denominator) // fps.numerator, ((i + 1) * sr * fps.denominator) // fps.numerator


def gravar_wav(caminho: Path, quadros: int, fps: Fraction, sr: int = 48000, bipes_s=()) -> int:
    """trilha de silêncio com bipes de 1 kHz (50 ms) que começam exatamente na amostra do quadro
    do bipe. Devolve o número de amostras (= amostras_do_quadro(quadros-1)[1])."""
    total = amostras_do_quadro(quadros - 1, sr, fps)[1]
    inicios = [amostras_do_quadro(int(round(b * fps)), sr, fps)[0] for b in bipes_s]
    dur = int(0.05 * sr)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        bloco = 48000
        for a in range(0, total, bloco):
            n = min(bloco, total - a)
            buf = bytearray(2 * n)
            for ini in inicios:
                for k in range(max(ini, a), min(ini + dur, a + n)):
                    v = int(20000 * math.sin(2 * math.pi * 1000 * (k - ini) / sr))
                    struct.pack_into("<h", buf, 2 * (k - a), v)
            w.writeframes(bytes(buf))
    return total


# ------------------------------------------------------------------ exportar

def linha_de_comando(ffmpeg, p: Pedido, parcial: Path, progresso: Path) -> list[str]:
    o = [str(ffmpeg), "-v", "error", "-nostdin", "-y",
         "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{p.largura}x{p.altura}",
         "-framerate", f"{p.fps.numerator}/{p.fps.denominator}", "-i", "pipe:0"]
    if p.audio:
        o += ["-i", str(p.audio), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k"]
    else:
        o += ["-map", "0:v:0"]
    o += CODECS[p.codec]["args"] + ["-pix_fmt", "yuv420p", "-movflags", "+faststart", "-threads", "2",
                                    "-progress", str(progresso), "-stats_period", "0.2"]
    return o + [str(parcial)]


def exportar(ffmpeg, p: Pedido, quadro, cancelar: threading.Event | None = None, ao_progredir=None,
             extra: list[str] | None = None) -> dict:
    """quadro(i) -> bytes rgb24 do tamanho certo. Só troca o destino quando os quadros batem."""
    cancelar = cancelar or threading.Event()
    tam = p.largura * p.altura * 3
    t0 = time.perf_counter()
    pico_ffmpeg = 0
    with tempfile.TemporaryDirectory(dir=p.destino.parent, prefix=".exportando-") as tmp:
        parcial = Path(tmp) / p.destino.name
        progresso = Path(tmp) / "progresso.txt"
        cmd = linha_de_comando(ffmpeg, p, parcial, progresso)
        if extra:
            cmd = cmd[:-1] + extra + cmd[-1:]
        with (Path(tmp) / "stderr.txt").open("w+b") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
            mandados = 0
            try:
                for i in range(p.quadros):
                    if cancelar.is_set():
                        raise Cancelado("cancelado durante o envio dos quadros")
                    dados = quadro(i)
                    if len(dados) != tam:
                        raise ValueError(f"quadro {i} com {len(dados)} bytes, esperado {tam}")
                    proc.stdin.write(dados)
                    mandados += 1
                    if ao_progredir and (i % 30 == 0 or i == p.quadros - 1):
                        ao_progredir(mandados / p.quadros)
                    if i % 300 == 0:
                        pico_ffmpeg = max(pico_ffmpeg, _rss_kb(proc.pid))
                proc.stdin.close()
                while True:
                    try:
                        rc = proc.wait(timeout=0.05)
                        break
                    except subprocess.TimeoutExpired:
                        if cancelar.is_set():
                            raise Cancelado("cancelado enquanto o FFmpeg fechava o arquivo") from None
            except (BrokenPipeError, OSError) as exc:
                _parar(proc)
                log.seek(0)
                texto = log.read().decode("utf-8", "replace")
                raise _falha(texto, exc) from exc
            except BaseException:
                _parar(proc)
                raise
            finally:
                _parar(proc)
            if cancelar.is_set():
                raise Cancelado("cancelado logo depois de o FFmpeg terminar")
            log.seek(0)
            texto = log.read().decode("utf-8", "replace")
            if rc != 0 or not parcial.is_file() or not parcial.stat().st_size:
                raise _falha(texto, None, rc)
        gravados = quadros_do_progresso(progresso)
        if gravados is not None and gravados != p.quadros:
            raise ExportacaoIncompleta(f"o FFmpeg gravou {gravados} de {p.quadros} quadros (disco cheio ou limite?)")
        os.replace(parcial, p.destino)
    return {"segundos": round(time.perf_counter() - t0, 3), "quadros": mandados, "quadros_gravados": gravados,
            "bytes": p.destino.stat().st_size, "pico_ffmpeg_kb": pico_ffmpeg or None}


def _falha(texto: str, exc, rc=None) -> Exception:
    baixo = texto.lower()
    if "no space" in baixo or "disk full" in baixo or (exc is not None and getattr(exc, "errno", None) == 28):
        return SemEspaco("o disco encheu durante a exportação; o arquivo antigo ficou como estava")
    if exc is not None:
        return RuntimeError("o FFmpeg parou antes do último quadro" + (f": {texto.strip()[:400]}" if texto.strip() else ""))
    return RuntimeError(f"FFmpeg falhou (código {rc}): {texto.strip()[:400]}")


def _rss_kb(pid: int) -> int:
    try:
        for linha in Path(f"/proc/{pid}/status").read_text().splitlines():
            if linha.startswith("VmRSS:"):
                return int(linha.split()[1])
    except OSError:
        pass
    return 0


def _vmhwm_kb() -> int | None:
    try:
        for linha in Path("/proc/self/status").read_text().splitlines():
            if linha.startswith("VmHWM:"):
                return int(linha.split()[1])
    except OSError:
        return None
    return None


# ------------------------------------------------------------------ fila

class Fila:
    """uma exportação de cada vez, numa linha própria. Estados: esperando, exportando, pronto,
    cancelado, sem_espaco, falhou."""

    def __init__(self, exportador, conferir=None):
        self.exportador = exportador         # (pedido, quadro, cancelar, ao_progredir, extra) -> dict
        self.conferir = conferir or conferir_espaco   # (pedido, uso) -> None ou SemEspaco
        self.itens: list[dict] = []
        self._trava = threading.Lock()
        self._tem = threading.Condition(self._trava)
        self._fim = False
        self._linha = threading.Thread(target=self._rodar, daemon=True)
        self._linha.start()

    def pedir(self, pedido: Pedido, quadro, uso=shutil.disk_usage, extra=None) -> dict:
        item = {"pedido": pedido, "quadro": quadro, "estado": "esperando", "progresso": 0.0, "cancelar": threading.Event(),
                "historico": [], "extra": extra}
        try:
            self.conferir(pedido, uso)
        except SemEspaco as e:
            item.update(estado="sem_espaco", motivo=str(e))
        with self._tem:
            self.itens.append(item)
            self._tem.notify()
        return item

    def cancelar(self, item: dict):
        item["cancelar"].set()
        with self._trava:
            if item["estado"] == "esperando":
                item["estado"] = "cancelado"

    def _rodar(self):
        while True:
            with self._tem:
                while not self._fim and not any(i["estado"] == "esperando" for i in self.itens):
                    self._tem.wait()
                if self._fim:
                    return
                item = next(i for i in self.itens if i["estado"] == "esperando")
                item["estado"] = "exportando"

            def prog(f, item=item):
                item["progresso"] = f
                item["historico"].append(f)
            try:
                r = self.exportador(item["pedido"], item["quadro"], item["cancelar"], prog, item["extra"])
                fim = {"estado": "pronto", "resultado": r}
            except Cancelado as e:
                fim = {"estado": "cancelado", "motivo": str(e)}
            except (SemEspaco, ExportacaoIncompleta) as e:
                fim = {"estado": "sem_espaco" if isinstance(e, SemEspaco) or "disco" in str(e) else "falhou", "motivo": str(e)}
            except Exception as e:  # noqa: BLE001 — uma falha não para a fila
                fim = {"estado": "falhou", "motivo": f"{type(e).__name__}: {e}"}
            with self._trava:   # Q09: quem lê o estado (esperar, a interface) vê a troca inteira
                item.update(fim)

    def esperar(self, timeout: float = 600) -> None:
        fim = time.monotonic() + timeout
        while time.monotonic() < fim:
            with self._trava:
                if all(i["estado"] not in ("esperando", "exportando") for i in self.itens):
                    return
            time.sleep(0.05)
        raise TimeoutError("a fila não terminou")

    def fechar(self, timeout: float = 10.0) -> bool:
        """Q09: fechar o editor com exportação na fila. O que espera vira cancelado, o que está
        exportando recebe o cancelamento (o FFmpeg é parado e o arquivo parcial apagado) e a linha
        termina antes de voltar. Devolve False se a linha não terminou no prazo."""
        with self._tem:
            self._fim = True
            for i in self.itens:
                if i["estado"] == "esperando":
                    i.update(estado="cancelado", motivo="a fila foi fechada")
                i["cancelar"].set()
            self._tem.notify()
        self._linha.join(timeout)
        return not self._linha.is_alive()


# ------------------------------------------------------------------ conferência sem FFmpeg

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    d = Path(tempfile.gettempdir()) / "j01.mp4"
    p = validar(d, 641, 361, "29.97", 100)
    if (p.largura, p.altura) != (642, 362) or not p.avisos:
        erros.append(f"tamanho ímpar: {p}")
    for args, trecho in (((d, 1920, 1080, "30", 10, "h264"), "E02"), ((d, 1920, 1080, "31", 10), "qps"),
                         ((d, 9000, 1080, "30", 10), "tamanho"), ((d.with_suffix(".mov"), 64, 64, "30", 10), ".mp4"),
                         ((d, 64, 64, "30", 0), "quadros")):
        try:
            validar(*args)
            erros.append(f"devia recusar: {args}")
        except Recusado as e:
            if trecho not in str(e):
                erros.append(f"motivo errado para {args}: {e}")
    # sem limite arbitrário: 3 h em 4K a 60 qps é aceito; só a estimativa cresce
    longo = validar(d, 3840, 2160, "60", 3 * 3600 * 60, audio=d.with_suffix(".wav"))
    e = estimar(longo)
    curto = estimar(validar(d, 3840, 2160, "60", 60))
    if e["memoria_bytes"] != curto["memoria_bytes"] or e["disco_bytes"] < 100 * curto["disco_bytes"]:
        erros.append(f"estimativa: {e} x {curto}")
    try:
        conferir_espaco(longo, uso=lambda _: shutil._ntuple_diskusage(10**12, 10**12 - 10**9, 10**9))
        erros.append("devia faltar espaço")
    except SemEspaco as ex:
        if "MB" not in str(ex):
            erros.append(f"mensagem de espaço: {ex}")
    # relógio mestre: as fatias somam a duração exata, sem buraco
    for fps in FPS_COMUNS.values():
        for sr in (44100, 48000):
            n = int(fps * 600)
            fim = amostras_do_quadro(n - 1, sr, fps)[1]
            if any(amostras_do_quadro(i, sr, fps)[1] != amostras_do_quadro(i + 1, sr, fps)[0] for i in range(0, n - 1, 997)):
                erros.append(f"buraco nas amostras {fps} {sr}")
            if abs(fim - float(n / fps) * sr) >= 1:
                erros.append(f"duração do áudio {fps} {sr}: {fim}")
    # fila com um exportador falso: cancelar um não para os outros; falha vira estado
    def falso(pedido, quadro, cancelar, prog, extra):
        for k in range(10):
            if cancelar.is_set():
                raise Cancelado("x")
            time.sleep(0.01)
            prog((k + 1) / 10)
        if extra == "quebra":
            raise RuntimeError("FFmpeg sumiu")
        if extra == "cheio":
            raise SemEspaco("disco")
        return {"ok": True}
    f = Fila(falso)
    a = f.pedir(validar(d, 64, 64, "30", 10), None)
    b = f.pedir(validar(d, 64, 64, "30", 10), None)
    c = f.pedir(validar(d, 64, 64, "30", 10), None, extra="quebra")
    c2 = f.pedir(validar(d, 64, 64, "30", 10), None, extra="cheio")
    z = f.pedir(validar(d, 64, 64, "30", 10), None)
    f.cancelar(b)
    f.esperar(10)
    f.fechar()
    estados = [i["estado"] for i in (a, b, c, c2, z)]
    if estados != ["pronto", "cancelado", "falhou", "sem_espaco", "pronto"]:
        erros.append(f"fila: {estados}")
    if a["historico"] != sorted(a["historico"]) or a["progresso"] != 1.0:
        erros.append(f"progresso: {a['historico']}")
    return erros


# ------------------------------------------------------------------ com o FFmpeg de verdade

def _sonda(ffprobe, arq: Path) -> dict:
    out = subprocess.run([str(ffprobe), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(arq)],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def _gerador(L: int, A: int, flashes: set[int]):
    """quadros cinza com uma barra andando; quadro de clarão todo branco. Sem alocar por quadro."""
    base = []
    linha = bytes([40, 40, 40]) * L
    passos = 30 if L * A <= 1280 * 720 else 3     # 4K: poucas variações, para não gastar memória
    for k in range(passos):
        x0 = (k * L) // passos
        barra = bytearray(linha)
        barra[3 * x0:3 * min(L, x0 + max(2, L // 10))] = bytes([200, 120, 40]) * (min(L, x0 + max(2, L // 10)) - x0)
        base.append(bytes(barra) * A)
    branco = bytes([255]) * (3 * L * A)
    return lambda i: branco if i in flashes else base[i % passos]


def conferir_ffmpeg(ffmpeg, ffprobe, work: Path, leitor=None, minutos_longo: float = 10.0) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    rel = {"ffmpeg": subprocess.run([str(ffmpeg), "-version"], capture_output=True, text=True).stdout.splitlines()[0],
           "casos": {}, "erros": []}
    erros = rel["erros"]

    def caso(nome, L, A, fps, quadros, com_audio=True):
        dest = work / f"{nome}.mp4"
        wav = None
        if com_audio:
            wav = work / f"{nome}.wav"
            gravar_wav(wav, quadros, FPS_COMUNS[fps])
        p = validar(dest, L, A, fps, quadros, audio=wav)
        r = exportar(ffmpeg, p, _gerador(p.largura, p.altura, set()))
        s = _sonda(ffprobe, dest)
        v = next(x for x in s["streams"] if x["codec_type"] == "video")
        a = [x for x in s["streams"] if x["codec_type"] == "audio"]
        dur = float(s["format"]["duration"])
        esperado = float(p.duracao)
        info = {"tamanho": f"{v['width']}x{v['height']}", "codec": v["codec_name"], "qps": v["r_frame_rate"],
                "quadros": int(v.get("nb_frames", -1)), "duracao_s": round(dur, 4), "esperado_s": round(esperado, 4),
                "audio": [f"{x['codec_name']} {x['sample_rate']} Hz" for x in a], "bytes": r["bytes"],
                "bpp": round(r["bytes"] * 8 / (p.largura * p.altura * quadros), 4), "segundos": r["segundos"],
                "estimativa_bytes": estimar(p)["disco_bytes"], "avisos": p.avisos}
        rel["casos"][nome] = info
        fr = Fraction(v["r_frame_rate"])
        if (v["width"], v["height"]) != (p.largura, p.altura) or v["codec_name"] != "mpeg4" or fr != p.fps:
            erros.append(f"{nome}: {info}")
        if info["quadros"] not in (-1, quadros):
            erros.append(f"{nome}: {info['quadros']} quadros, esperado {quadros}")
        if abs(dur - esperado) > 1.5 / float(p.fps) + 0.03:
            erros.append(f"{nome}: duração {dur} x {esperado}")
        if com_audio and (not a or a[0]["codec_name"] != "aac"):
            erros.append(f"{nome}: sem áudio aac: {info['audio']}")
        if not com_audio and a:
            erros.append(f"{nome}: devia sair sem áudio")
        if r["bytes"] > info["estimativa_bytes"] * FOLGA_DISCO + 64 * 1024:
            erros.append(f"{nome}: arquivo maior que a estimativa: {r['bytes']} > {info['estimativa_bytes']}")
        return dest

    caso("qps24", 640, 360, "24", 72)
    caso("qps2997", 640, 360, "29.97", 90)
    caso("qps60", 640, 360, "60", 180)
    caso("impar", 641, 361, "30", 30)
    caso("sem_audio", 640, 360, "30", 30, com_audio=False)
    caso("4k", 3840, 2160, "30", 30)

    # fila de verdade: um pronto, um cancelado no meio, um em que o FFmpeg para no meio (-fs limita o
    # arquivo, como um disco que enche), e o último ainda sai; o arquivo antigo de quem falhou fica
    antigo = b"arquivo antigo"
    for n in ("f_cancelado", "f_parou"):
        (work / f"{n}.mp4").write_bytes(antigo)

    def exp(pedido, quadro, cancelar, prog, extra):
        return exportar(ffmpeg, pedido, quadro, cancelar, prog, extra)
    f = Fila(exp)
    ger = _gerador(640, 360, set())
    lento = lambda i: (time.sleep(0.002), ger(i))[1]  # noqa: E731
    itens = {n: f.pedir(validar(work / f"{n}.mp4", 640, 360, "30", q), lento if n == "f_cancelado" else ger,
                        extra=x)
             for n, q, x in (("f_pronto", 60, None), ("f_cancelado", 900, None), ("f_parou", 900, ["-fs", "100000"]),
                             ("f_depois", 60, None))}
    while itens["f_cancelado"]["progresso"] < 0.2 and itens["f_cancelado"]["estado"] in ("esperando", "exportando"):
        time.sleep(0.02)
    f.cancelar(itens["f_cancelado"])
    f.esperar(600)
    f.fechar()
    estados = {n: i["estado"] for n, i in itens.items()}
    rel["fila"] = {n: {"estado": i["estado"], "motivo": i.get("motivo")} for n, i in itens.items()}
    if "parou" not in (itens["f_parou"].get("motivo") or ""):
        erros.append(f"motivo de quem parou: {itens['f_parou'].get('motivo')}")
    if estados != {"f_pronto": "pronto", "f_cancelado": "cancelado", "f_parou": "falhou", "f_depois": "pronto"}:
        erros.append(f"fila: {rel['fila']}")
    for n in ("f_cancelado", "f_parou"):
        if (work / f"{n}.mp4").read_bytes() != antigo:
            erros.append(f"{n}: o arquivo antigo mudou")
    sobras = [x.name for x in work.iterdir() if x.name.startswith(".exportando-")]
    if sobras:
        erros.append(f"temporários sobrando: {sobras}")

    # longo + claquete: 60 qps, bipe e clarão em 1 s e perto do fim; o leitor de referência mede
    fps = FPS_COMUNS["60"]
    n = int(minutos_longo * 60 * 60)
    marcas = [1.0, (n - 60) / 60]
    flashes = {int(round(m * 60)) for m in marcas}
    wav = work / "longo.wav"
    gravar_wav(wav, n, fps, bipes_s=marcas)
    p = validar(work / "longo.mp4", 160, 96, "60", n, audio=wav)
    hwm0 = _vmhwm_kb()
    r = exportar(ffmpeg, p, _gerador(160, 96, flashes))
    hwm1 = _vmhwm_kb()
    rel["longo"] = {"minutos": minutos_longo, "quadros": n, "segundos": r["segundos"], "bytes": r["bytes"],
                    "memoria_python_kb": [hwm0, hwm1], "pico_ffmpeg_kb": r["pico_ffmpeg_kb"]}
    if hwm0 and hwm1 and hwm1 - hwm0 > 64 * 1024:
        erros.append(f"longo: a memória cresceu {(hwm1 - hwm0) // 1024} MB")
    s = _sonda(ffprobe, p.destino)
    if abs(float(s["format"]["duration"]) - float(p.duracao)) > 0.05:
        erros.append(f"longo: duração {s['format']['duration']} x {float(p.duracao)}")
    if leitor:
        rel["claquete"] = claquete(leitor, p.destino, fps, marcas)
        for m in rel["claquete"]["marcas"]:
            if m["diferenca_ms"] is None or abs(m["diferenca_ms"]) > 1000 / 60:
                erros.append(f"claquete: {m}")
    else:
        rel["claquete"] = "sem leitor de referência neste sistema"
    return rel


def claquete(leitor, arq: Path, fps: Fraction, marcas: list[float]) -> dict:
    """decodifica com um leitor de referência e acha o clarão (quadro) e o bipe (amostra)."""
    with tempfile.TemporaryDirectory() as d:
        v = Path(d) / "v.gray"
        a = Path(d) / "a.raw"
        subprocess.run([str(leitor), "-v", "error", "-i", str(arq), "-map", "0:v:0", "-vf", "scale=16:8",
                        "-pix_fmt", "gray", "-f", "rawvideo", str(v)], check=True)
        subprocess.run([str(leitor), "-v", "error", "-i", str(arq), "-map", "0:a:0", "-ac", "1", "-ar", "48000",
                        "-f", "s16le", "-c:a", "pcm_s16le", str(a)], check=True)
        vb = v.read_bytes()
        ab = a.read_bytes()
    nq = len(vb) // 128
    brilho = [sum(vb[i * 128:(i + 1) * 128]) / 128 for i in range(nq)]
    quadros_claros = [i for i, b in enumerate(brilho) if b > 200]
    amostras = struct.unpack(f"<{len(ab) // 2}h", ab)
    out = []
    for m in marcas:
        alvo_q = int(round(m * float(fps)))
        q = min(quadros_claros, key=lambda i: abs(i - alvo_q)) if quadros_claros else None
        ini = int(max(0, (m - 0.5)) * 48000)
        fim = min(len(amostras), int((m + 0.5) * 48000))
        bipe = next((k for k in range(ini, fim) if abs(amostras[k]) > 4000), None)
        t_q = None if q is None else q / float(fps)
        t_b = None if bipe is None else bipe / 48000
        out.append({"marca_s": round(m, 4), "clarao_s": t_q, "bipe_s": t_b,
                    "diferenca_ms": None if t_q is None or t_b is None else round((t_b - t_q) * 1000, 2)})
    return {"quadros_lidos": nq, "marcas": out}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg")
    ap.add_argument("--ffprobe")
    ap.add_argument("--leitor", help="FFmpeg completo usado só para ler (claquete)")
    ap.add_argument("--work", type=Path)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--minutos", type=float, default=10.0)
    a = ap.parse_args(argv)
    erros = conferir()
    rel: dict = {"j01": None, "erros_regras": erros}
    if a.ffmpeg:
        r = conferir_ffmpeg(a.ffmpeg, a.ffprobe, a.work or Path(tempfile.mkdtemp()), a.leitor, a.minutos)
        rel.update(r)
        erros = erros + r["erros"]
    rel["j01"] = "ok" if not erros else "falhou"
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto, encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
