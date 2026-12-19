#!/usr/bin/env python3
"""J02 (rascunho): exportar GIF — paleta, repetição, transparência e limites.

Vem da J01 (fila, temporário na mesma pasta, conferir antes de trocar o destino) e do perfil LGPL
do FFmpeg aprovado na P20 (`palettegen`, `paletteuse`, encoder `gif`, muxer `gif`).

O que esta etapa decide e confere:
1. **Paleta da animação inteira, em duas passadas.** 1ª passada: `palettegen` com
   `stats_mode=full` sobre todos os quadros; 2ª: `paletteuse`. A memória fica constante (o editor
   desenha os quadros de novo; a F06 garante que saem iguais). O piloto da P18 tira a paleta **só do
   1º quadro**, e o editor atual nem usa paleta (cai no `bgr8` fixo, 3-3-2 bits).
2. **Repetição:** sempre / N vezes / uma vez só, gravada no bloco NETSCAPE2.0 e conferida lendo o
   arquivo.
3. **Transparência:** o GIF só tem pixel 100% transparente ou opaco. Pixel com alfa abaixo de
   `limiar` some; acima, é **misturado com uma cor de fundo** (`fosco`) e fica opaco. Sem isso, a borda
   macia do cabelo vira franja da cor que estava atrás no desenho.
4. **Limites:** o atraso do GIF é em centésimos de segundo, e os navegadores tratam atraso menor que
   2 cs como 10 cs (o GIF a 60 qps toca 6x mais devagar). Acima de 50 qps, o pedido desce para 50 com
   aviso. 256 cores por paleta. Estimativa de tamanho com aviso acima de 25 MB.

Uso:
  python tools/j02_gif.py                                     regras (sem FFmpeg)
  python tools/j02_gif.py --ffmpeg F --ffprobe P --work D --output R   exporta e confere de verdade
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
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import j01_mp4 as j1  # noqa: E402
from p18_exportar import Cancelado, ExportacaoIncompleta, _parar, quadros_do_progresso  # noqa: E402

LACUNAS = ROOT / "docs/j02/lacunas.json"
MAX_QPS = Fraction(50)        # 2 cs por quadro: o menor atraso que os navegadores respeitam
MAX_LADO = 4096
AVISO_BYTES = 25 * 2**20
BYTES_POR_PIXEL_EST = 0.5     # por pixel por quadro, conservador (medido abaixo: 0,03 a 0,2)
DITHER = ("none", "bayer", "sierra2_4a")


@dataclass
class PedidoGif:
    destino: Path
    largura: int
    altura: int
    fps: Fraction
    quadros: int
    repetir: int = 0                  # 0 = sempre; N = toca N+1 vezes; -1 = uma vez só
    limiar: int = 128                 # alfa abaixo disso some
    fosco: tuple = (255, 255, 255)    # cor de fundo para a borda semitransparente
    dither: str = "sierra2_4a"
    avisos: list = field(default_factory=list)

    @property
    def duracao(self) -> Fraction:
        return self.quadros / self.fps


def validar(destino, largura, altura, fps, quadros, repetir=0, limiar=128, fosco=(255, 255, 255),
            dither="sierra2_4a") -> PedidoGif:
    avisos = []
    fps = j1.FPS_COMUNS[fps] if isinstance(fps, str) and fps in j1.FPS_COMUNS else Fraction(fps)
    if fps <= 0:
        raise j1.Recusado("qps tem de ser positivo")
    if fps > MAX_QPS:
        avisos.append(f"GIF acima de 50 qps toca devagar nos navegadores (atraso < 2 cs vira 10 cs): "
                      f"{float(fps):g} qps virou 50")
        quadros = math.ceil(quadros * MAX_QPS / fps)
        fps = MAX_QPS
    if quadros < 1:
        raise j1.Recusado("a animação não tem quadros")
    if not (1 <= largura <= MAX_LADO and 1 <= altura <= MAX_LADO):
        raise j1.Recusado(f"tamanho fora de 1..{MAX_LADO}: {largura}x{altura}")
    if repetir < -1:
        raise j1.Recusado("repetir: -1 (uma vez), 0 (sempre) ou o número de repetições")
    if not 1 <= limiar <= 255:
        raise j1.Recusado("limiar de transparência fora de 1..255")
    if dither not in DITHER:
        raise j1.Recusado(f"dither desconhecido: {dither}")
    destino = Path(destino)
    if destino.suffix.lower() != ".gif":
        raise j1.Recusado("o destino tem de terminar em .gif")
    p = PedidoGif(destino, largura, altura, fps, quadros, repetir, limiar, tuple(fosco), dither, avisos)
    if estimar(p)["disco_bytes"] > AVISO_BYTES:
        p.avisos.append(f"o GIF deve passar de {AVISO_BYTES // 2**20} MB: diminua o tamanho, o qps ou a duração, "
                        "ou exporte MP4")
    return p


def estimar(p: PedidoGif) -> dict:
    px = p.largura * p.altura * p.quadros
    return {"disco_bytes": int(px * BYTES_POR_PIXEL_EST) + 1024, "memoria_bytes": p.largura * p.altura * 4 * 2 + 64 * 2**20,
            "passadas": 2}


def conferir_espaco(p, uso=shutil.disk_usage) -> None:
    precisa = estimar(p)["disco_bytes"] * j1.FOLGA_DISCO + j1.FOLGA_FIXA
    livre = uso(p.destino.parent).free
    if livre < precisa:
        raise j1.SemEspaco(f"faltam {math.ceil((precisa - livre) / 2**20)} MB em {p.destino.parent}")


def atrasos_cs(quadros: int, fps: Fraction) -> list[int]:
    """o atraso de cada quadro em centésimos, sem acumular erro: o quadro i termina em
    round(100·(i+1)/fps) cs (o mesmo que o muxer gif do FFmpeg faz com o pts)."""
    fim = [round(Fraction(100 * (i + 1)) / fps) for i in range(quadros)]
    return [b - a for a, b in zip([0] + fim[:-1], fim)]


def fosco(rgba: bytes, cor=(255, 255, 255), limiar=128) -> bytes:
    """alfa < limiar: some (0,0,0,0). Senão: mistura com `cor` e fica opaco. Em Python puro; no
    editor é o shader da saída que faz isso."""
    out = bytearray(rgba)
    cr, cg, cb = cor
    for k in range(0, len(out), 4):
        a = out[k + 3]
        if a < limiar:
            out[k:k + 4] = b"\0\0\0\0"
        elif a < 255:
            out[k] = (out[k] * a + cr * (255 - a) + 127) // 255
            out[k + 1] = (out[k + 1] * a + cg * (255 - a) + 127) // 255
            out[k + 2] = (out[k + 2] * a + cb * (255 - a) + 127) // 255
            out[k + 3] = 255
    return bytes(out)


# ------------------------------------------------------------------ ler o GIF

def ler_gif(dados: bytes) -> dict:
    """lê os blocos: tamanho, repetição (NETSCAPE2.0), atrasos e transparência de cada quadro."""
    if dados[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("não é GIF")
    L, A, flags = int.from_bytes(dados[6:8], "little"), int.from_bytes(dados[8:10], "little"), dados[10]
    k = 13 + (3 * 2 ** ((flags & 7) + 1) if flags & 0x80 else 0)
    rep, atrasos, transp, quadros = None, [], [], 0
    gce = None

    def pular_sub(k):
        while dados[k]:
            k += dados[k] + 1
        return k + 1
    while k < len(dados):
        b = dados[k]
        if b == 0x3B:
            break
        if b == 0x21:
            rot = dados[k + 1]
            if rot == 0xFF and dados[k + 3:k + 14] == b"NETSCAPE2.0":
                rep = int.from_bytes(dados[k + 16:k + 18], "little")
            if rot == 0xF9:
                gce = (int.from_bytes(dados[k + 4:k + 6], "little"), bool(dados[k + 3] & 1))
            k = pular_sub(k + 2)
        elif b == 0x2C:
            fl = dados[k + 9]
            k += 10 + (3 * 2 ** ((fl & 7) + 1) if fl & 0x80 else 0)
            k = pular_sub(k + 1)
            quadros += 1
            atrasos.append(gce[0] if gce else 0)
            transp.append(gce[1] if gce else False)
            gce = None
        else:
            raise ValueError(f"bloco desconhecido 0x{b:02x} em {k}")
    return {"largura": L, "altura": A, "repeticao": rep, "quadros": quadros, "atrasos_cs": atrasos,
            "transparente": transp}


# ------------------------------------------------------------------ exportar (duas passadas)

def _cano(cmd, quadros: int, quadro, tam: int, cancelar, prog=None, peso=(0.0, 1.0), log_path=None):
    with open(log_path, "w+b") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
        try:
            for i in range(quadros):
                if cancelar.is_set():
                    raise Cancelado("cancelado durante o envio dos quadros")
                d = quadro(i)
                if len(d) != tam:
                    raise ValueError(f"quadro {i} com {len(d)} bytes, esperado {tam}")
                proc.stdin.write(d)
                if prog and (i % 30 == 0 or i == quadros - 1):
                    prog(peso[0] + peso[1] * (i + 1) / quadros)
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
            raise j1._falha(log.read().decode("utf-8", "replace"), exc) from exc
        except BaseException:
            _parar(proc)
            raise
        finally:
            _parar(proc)
        if rc != 0:
            log.seek(0)
            raise j1._falha(log.read().decode("utf-8", "replace"), None, rc)


def exportar(ffmpeg, p: PedidoGif, quadro, cancelar=None, ao_progredir=None, extra=None,
             paleta_do_primeiro=False) -> dict:
    """quadro(i) -> bytes RGBA. Duas passadas; o destino só muda no fim, com os quadros conferidos.
    paleta_do_primeiro=True reproduz o piloto da P18 (para comparar)."""
    cancelar = cancelar or threading.Event()
    tam = p.largura * p.altura * 4
    fq = lambda i: fosco(quadro(i), p.fosco, p.limiar)  # noqa: E731
    fps = f"{p.fps.numerator}/{p.fps.denominator}"
    ent = ["-f", "rawvideo", "-pixel_format", "rgba", "-video_size", f"{p.largura}x{p.altura}", "-framerate", fps,
           "-i", "pipe:0"]
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(dir=p.destino.parent, prefix=".exportando-") as tmp:
        tmp = Path(tmp)
        paleta = tmp / "paleta.png"
        n1 = 1 if paleta_do_primeiro else p.quadros
        _cano([str(ffmpeg), "-v", "error", "-nostdin", "-y", *ent,
               "-vf", "palettegen=reserve_transparent=1:stats_mode=full", "-frames:v", "1", "-update", "1", str(paleta)],
              n1, fq, tam, cancelar, ao_progredir, (0.0, 0.3), tmp / "log1.txt")
        parcial = tmp / p.destino.name
        progresso = tmp / "progresso.txt"
        dither = "none" if p.dither == "none" else p.dither
        cmd = [str(ffmpeg), "-v", "error", "-nostdin", "-y", *ent, "-i", str(paleta),
               "-lavfi", f"[0:v][1:v]paletteuse=dither={dither}:alpha_threshold={p.limiar}",
               "-loop", str(p.repetir), "-progress", str(progresso), *(extra or []), "-f", "gif", str(parcial)]
        _cano(cmd, p.quadros, fq, tam, cancelar, ao_progredir, (0.3, 0.7), tmp / "log2.txt")
        if cancelar.is_set():
            raise Cancelado("cancelado logo depois de o FFmpeg terminar")
        gravados = quadros_do_progresso(progresso)
        if gravados is not None and gravados != p.quadros:
            raise ExportacaoIncompleta(f"o FFmpeg gravou {gravados} de {p.quadros} quadros")
        info = ler_gif(parcial.read_bytes())
        if info["quadros"] != p.quadros:
            raise ExportacaoIncompleta(f"o GIF tem {info['quadros']} de {p.quadros} quadros")
        os.replace(parcial, p.destino)
    return {"segundos": round(time.perf_counter() - t0, 3), "bytes": p.destino.stat().st_size, "gif": info}


def fila(ffmpeg) -> j1.Fila:
    return j1.Fila(lambda pd, q, c, pr, ex: exportar(ffmpeg, pd, q, c, pr, ex), conferir_espaco)


# ------------------------------------------------------------------ cena de teste

def cena(L: int, A: int, quadros: int):
    """fundo transparente; um disco de borda macia (alfa em degradê, como cabelo) que anda e muda de
    cor: azul na 1ª metade, vermelho na 2ª (a paleta do 1º quadro não tem vermelho)."""
    cache = {}

    def quadro(i):
        k = i % 24
        meio = i >= quadros // 2
        chave = (k, meio)
        if chave in cache:
            return cache[chave]
        cx, cy, r = L * (0.25 + 0.5 * k / 24), A / 2, min(L, A) * 0.3
        cor = (220, 40, 40) if meio else (40, 80, 220)
        b = bytearray(L * A * 4)
        for y in range(A):
            for x in range(L):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                a = 255 if d < r - 4 else (0 if d > r + 4 else int(255 * (r + 4 - d) / 8))
                if a:
                    g = int(255 * (y / A))   # degradê vertical dentro do disco
                    o = 4 * (y * L + x)
                    b[o:o + 4] = bytes((cor[0], min(255, cor[1] + g // 3), cor[2], a))
        cache[chave] = bytes(b)
        return cache[chave]
    return quadro


def decodificar(ffmpeg, arq: Path, L: int, A: int) -> list[bytes]:
    r = subprocess.run([str(ffmpeg), "-v", "error", "-i", str(arq), "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                       capture_output=True)
    if r.returncode:
        raise RuntimeError(f"decodificar {arq.name}: código {r.returncode}: {r.stderr.decode('utf-8', 'replace')[-600:]}")
    out = r.stdout
    n = L * A * 4
    return [out[i:i + n] for i in range(0, len(out), n)]


def comparar(origem: list[bytes], lidos: list[bytes], cor=(255, 255, 255), limiar=128) -> dict:
    """erro médio de cor nos pixels opacos (contra a origem já com fosco) e pixels com a
    transparência errada."""
    soma = n = transp_errada = 0
    for o, d in zip(origem, lidos):
        f = fosco(o, cor, limiar)
        for k in range(0, len(f), 16):          # 1 pixel em 4, basta
            if f[k + 3] == 0:
                transp_errada += d[k + 3] != 0
            else:
                transp_errada += d[k + 3] != 255
                soma += abs(f[k] - d[k]) + abs(f[k + 1] - d[k + 1]) + abs(f[k + 2] - d[k + 2])
                n += 3
    return {"erro_medio": round(soma / max(n, 1), 2), "transparencia_errada": transp_errada}


# ------------------------------------------------------------------ conferência

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    d = Path(tempfile.gettempdir()) / "j02.gif"
    p = validar(d, 320, 240, "60", 120)
    if p.fps != 50 or p.quadros != 100 or not p.avisos:
        erros.append(f"60 qps: {p.fps} {p.quadros} {p.avisos}")
    for args in ((d, 5000, 10, "30", 10), (d.with_suffix(".mp4"), 10, 10, "30", 10), (d, 10, 10, "30", 0),
                 (d, 10, 10, "30", 10, -2)):
        try:
            validar(*args)
            erros.append(f"devia recusar: {args}")
        except j1.Recusado:
            pass
    if not validar(d, 1920, 1080, "30", 300).avisos:
        erros.append("GIF enorme sem aviso")
    for fps in (Fraction(24), Fraction(30000, 1001), Fraction(30), Fraction(50), Fraction(15)):
        at = atrasos_cs(300, fps)
        if abs(sum(at) - 100 * 300 / fps) > 0.5 or min(at) < 2:
            erros.append(f"atrasos {fps}: soma {sum(at)}, menor {min(at)}")
    f = fosco(bytes([200, 0, 0, 255, 200, 0, 0, 127, 200, 0, 0, 128, 0, 0, 200, 0]), (255, 255, 255), 128)
    if f != bytes([200, 0, 0, 255, 0, 0, 0, 0, 227, 127, 127, 255, 0, 0, 0, 0]):
        erros.append(f"fosco: {list(f)}")
    return erros


def conferir_ffmpeg(ffmpeg, ffprobe, work: Path, leitor=None) -> dict:
    """leitor: um FFmpeg completo usado só para ler. O perfil LGPL do piloto grava GIF mas não lê
    (falta o parser `gif`; o decodificador recusa os pacotes: "Invalid data found")."""
    work.mkdir(parents=True, exist_ok=True)
    rel = {"ffmpeg": subprocess.run([str(ffmpeg), "-version"], capture_output=True, text=True).stdout.splitlines()[0],
           "casos": {}, "erros": []}
    erros = rel["erros"]
    L, A, n = 160, 120, 96
    q = cena(L, A, n)
    origem = [q(i) for i in range(n)]
    # 1. nossa exportação x piloto (paleta do 1º quadro) x editor atual (sem paleta, bgr8)
    p = validar(work / "j02.gif", L, A, "24", n, repetir=0)
    r = exportar(ffmpeg, p, q)
    g = r["gif"]
    if g["repeticao"] != 0 or g["quadros"] != n or not all(g["transparente"]):
        erros.append(f"gif: {g}")
    try:
        decodificar(ffmpeg, p.destino, L, A)
        rel["perfil_le_gif"] = True
    except RuntimeError as e:
        rel["perfil_le_gif"] = str(e)[:200]
    if leitor:
        rel["qualidade"] = _qualidade(ffmpeg, leitor, work, q, origem, p, r, L, A, n, erros)
    else:
        rel["qualidade"] = "sem leitor de referência neste sistema"
    _resto(ffmpeg, work, q, n, L, A, rel, erros)
    return rel


def _qualidade(ffmpeg, leitor, work, q, origem, p, r, L, A, n, erros) -> dict:
    nosso = comparar(origem, decodificar(leitor, p.destino, L, A))
    pp = validar(work / "piloto.gif", L, A, "24", n)
    exportar(ffmpeg, pp, q, paleta_do_primeiro=True)
    piloto = comparar(origem, decodificar(leitor, pp.destino, L, A))
    ed = work / "editor.gif"
    # o editor usa o FFmpeg do PATH (completo): aqui, o leitor faz esse papel, com a linha do editor
    subprocess.run([str(leitor), "-v", "error", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgba",
                    "-s", f"{L}x{A}", "-r", "24", "-i", "-", "-vframes", str(n), "-an", "-pix_fmt", "yuva420p", str(ed)],
                   input=b"".join(origem), check=True, capture_output=True)
    editor = comparar(origem, decodificar(leitor, ed, L, A))
    # só a 2ª metade (vermelha) mostra a diferença da paleta do 1º quadro
    meio = n // 2
    nosso2 = comparar(origem[meio:], decodificar(leitor, p.destino, L, A)[meio:])
    piloto2 = comparar(origem[meio:], decodificar(leitor, pp.destino, L, A)[meio:])
    qual = {"nosso": nosso, "piloto_paleta_do_1o": piloto, "editor_bgr8": editor,
                        "nosso_2a_metade": nosso2, "piloto_2a_metade": piloto2,
                        "bytes": r["bytes"], "segundos": r["segundos"]}
    if nosso["transparencia_errada"] or nosso["erro_medio"] > 8:
        erros.append(f"nosso GIF: {nosso}")
    if not piloto2["erro_medio"] > 2 * nosso2["erro_medio"]:
        erros.append(f"a paleta do 1º quadro devia errar mais na 2ª metade: {piloto2} x {nosso2}")
    if not editor["transparencia_errada"] > 0:
        erros.append(f"o jeito do editor devia perder a transparência: {editor}")
    return qual


def _resto(ffmpeg, work, q, n, L, A, rel, erros) -> None:
    # 2. repetição: uma vez só (sem bloco NETSCAPE) e 3 repetições
    for rep, esperado in ((-1, None), (3, 3)):
        pr = validar(work / f"rep{rep}.gif", 32, 24, "24", 4, repetir=rep)
        gi = exportar(ffmpeg, pr, cena(32, 24, 4))["gif"]
        rel["casos"][f"repetir_{rep}"] = gi["repeticao"]
        if gi["repeticao"] != esperado:
            erros.append(f"repetir {rep}: bloco {gi['repeticao']}")
    # 3. atrasos: 29,97 e 30 qps somam a duração; 60 qps vira 50 e nenhum atraso < 2 cs
    for fps in ("29.97", "30", "60"):
        pr = validar(work / f"q{fps}.gif", 32, 24, fps, 60)
        gi = exportar(ffmpeg, pr, cena(32, 24, 60))["gif"]
        soma = sum(gi["atrasos_cs"])
        rel["casos"][f"qps_{fps}"] = {"qps_final": str(pr.fps), "quadros": gi["quadros"], "soma_cs": soma,
                                      "esperado_cs": round(float(100 * pr.duracao), 2), "menor_cs": min(gi["atrasos_cs"]),
                                      "atrasos_iguais_ao_calculo": gi["atrasos_cs"] == atrasos_cs(pr.quadros, pr.fps)}
        if abs(soma - float(100 * pr.duracao)) > 1 or min(gi["atrasos_cs"]) < 2:
            erros.append(f"atrasos {fps}: {rel['casos'][f'qps_{fps}']}")
    # 4. fila: cancelar no meio deixa o arquivo antigo; o próximo sai
    antigo = b"GIF antigo"
    (work / "cancelado.gif").write_bytes(antigo)
    fl = fila(ffmpeg)
    lento = lambda i: (time.sleep(0.01), q(i % n))[1]  # noqa: E731
    a = fl.pedir(validar(work / "cancelado.gif", L, A, "24", 400), lento)
    b = fl.pedir(validar(work / "depois.gif", 32, 24, "24", 4), cena(32, 24, 4))
    while a["progresso"] < 0.1 and a["estado"] in ("esperando", "exportando"):
        time.sleep(0.02)
    fl.cancelar(a)
    fl.esperar(300)
    fl.fechar()
    rel["fila"] = [a["estado"], b["estado"]]
    if rel["fila"] != ["cancelado", "pronto"] or (work / "cancelado.gif").read_bytes() != antigo:
        erros.append(f"fila: {rel['fila']}")
    if any(x.name.startswith(".exportando-") for x in work.iterdir()):
        erros.append("sobrou temporário")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg")
    ap.add_argument("--ffprobe")
    ap.add_argument("--leitor", help="FFmpeg completo usado só para ler")
    ap.add_argument("--work", type=Path)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    erros = conferir()
    rel: dict = {"j02": None, "erros_regras": erros}
    if a.ffmpeg:
        r = conferir_ffmpeg(a.ffmpeg, a.ffprobe, a.work or Path(tempfile.mkdtemp()), a.leitor)
        rel.update(r)
        erros = erros + r["erros"]
    rel["j02"] = "ok" if not erros else "falhou"
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto, encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
