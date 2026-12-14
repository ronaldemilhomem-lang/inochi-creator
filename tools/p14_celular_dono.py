#!/usr/bin/env python3
"""P14: teste de 15 minutos do celular com o PC (MeowFace no Android). Só biblioteca padrão.

Dê dois cliques. O script pede o IP que aparece no MeowFace, conversa com o app pelos dois
protocolos que ele fala e mede a conexão na sua rede:

1. Protocolo do VTube Studio, por uns 11 minutos. No meio ele pede duas coisas:
   - bloquear a tela do celular por 10 s e desbloquear;
   - desligar o Wi-Fi do celular por 10 s e ligar de novo.
   Perto do fim ele para de pedir dados por 20 s, para ver quanto tempo o app continua mandando.
2. Protocolo do iFacialMocap, por uns 4 minutos.

No fim, grava resultado-celular.json nesta pasta (e copia para a área de transferência).
Cole o conteúdo no chat.

O que ele guarda: tempos de chegada, tamanhos dos pacotes, nomes dos parâmetros do rosto e
só o mínimo e o máximo de cada um, falhas e quanto tempo levou para voltar. Não guarda IP, nome
do PC nem do usuário, nem os valores do rosto quadro a quadro. Não manda nada pela internet: só
conversa com o celular na sua rede.

Opções para teste automático (não precisa usar): --ip, --escala (encurta os tempos),
--sem-pausas (não espera Enter), --porta-celular-vts, --porta-celular-ifm, --saida.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import math
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PORTA_VTS = 21412
PORTA_IFM = 49983
HANDSHAKE_IFM = b"iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719"
VERSAO = 1

# roteiro em segundos (antes da --escala)
VTS_TOTAL = 660
EVENTOS_VTS = [(180, "tela", "Bloqueie a TELA do celular, espere uns 10 segundos e desbloqueie (volte ao MeowFace)."),
               (360, "wifi", "Desligue o WI-FI do celular, espere uns 10 segundos, ligue de novo e volte ao MeowFace.")]
PAUSA_PEDIDO = (560, 580)   # para de pedir dados neste intervalo
IFM_TOTAL = 240
ESPERA_PRIMEIRO = 90


def pct(v: list[float], p: float):
    v = sorted(x for x in v if x is not None and math.isfinite(x))
    if not v:
        return None
    k = (len(v) - 1) * p / 100
    a, b = int(math.floor(k)), int(math.ceil(k))
    return round(v[a] + (v[b] - v[a]) * (k - a), 3)


class Medida:
    """Tudo o que se guarda de uma fase, sem IP e sem valores quadro a quadro."""

    def __init__(self):
        self.chegadas: list[float] = []      # perf_counter de cada pacote válido do celular
        self.tamanhos: list[int] = []
        self.invalidos = 0
        self.de_outro_ip = 0
        self.portas_origem: set[int] = set()
        self.nomes: set[str] = set()
        self.faixa: dict[str, list[float]] = {}
        self.rosto = [0, 0]                  # [com rosto, total]
        self.atraso_rel: list[float] = []    # relógio do PC - relógio do celular (ms), só a variação importa
        self.exemplo_formato = ""

    def faixa_de(self, k: str, v: float) -> None:
        if not math.isfinite(v):
            return
        f = self.faixa.setdefault(k, [v, v])
        f[0] = min(f[0], v)
        f[1] = max(f[1], v)

    def resumo(self, t_ini: float, t_fim: float) -> dict:
        c = self.chegadas
        dt = [(b - a) * 1000 for a, b in zip(c, c[1:])]
        dur = max(1e-9, t_fim - t_ini)
        buracos = {f"> {lim} ms": sum(1 for x in dt if x > lim) for lim in (100, 250, 1000, 3000)}
        ar = self.atraso_rel
        base = min(ar) if ar else 0.0
        return {
            "segundos": round(dur, 1), "pacotes": len(c), "por_segundo": round(len(c) / dur, 2),
            "intervalo_ms": {"p50": pct(dt, 50), "p95": pct(dt, 95), "p99": pct(dt, 99), "max": round(max(dt), 1) if dt else None},
            "buracos": buracos, "tamanho_bytes": {"p50": pct(self.tamanhos, 50), "max": max(self.tamanhos) if self.tamanhos else None},
            "invalidos": self.invalidos, "de_outro_ip": self.de_outro_ip, "portas_de_origem_distintas": len(self.portas_origem),
            "rosto_achado": None if not self.rosto[1] else round(self.rosto[0] / self.rosto[1], 4),
            "variacao_atraso_ms": None if not ar else {"p50": pct([x - base for x in ar], 50), "p95": pct([x - base for x in ar], 95),
                                                        "p99": pct([x - base for x in ar], 99)},
            "parametros": sorted(self.nomes), "n_parametros": len(self.nomes),
            "faixas": {k: [round(a, 3), round(b, 3)] for k, (a, b) in sorted(self.faixa.items())},
            "formato": self.exemplo_formato,
        }


def ler_vts(d: bytes, m: Medida) -> bool:
    try:
        j = json.loads(d.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    if not isinstance(j, dict) or not isinstance(j.get("BlendShapes"), list):
        return False
    if not m.exemplo_formato:
        m.exemplo_formato = "campos: " + ", ".join(sorted(j.keys()))
    for e in j["BlendShapes"]:
        if isinstance(e, dict) and isinstance(e.get("k"), str) and isinstance(e.get("v"), (int, float)):
            m.nomes.add(e["k"][:48])
            m.faixa_de(e["k"][:48], float(e["v"]))
    for campo in ("Rotation", "Position", "EyeLeft", "EyeRight"):
        v = j.get(campo)
        if isinstance(v, dict):
            for eixo in ("x", "y", "z"):
                if isinstance(v.get(eixo), (int, float)):
                    m.faixa_de(f"{campo}.{eixo}", float(v[eixo]))
    m.rosto[1] += 1
    m.rosto[0] += bool(j.get("FaceFound"))
    ts = j.get("Timestamp")
    if isinstance(ts, (int, float)) and ts > 0:
        m.atraso_rel.append(time.time() * 1000 - ts)
    return True


def ler_ifm(d: bytes, m: Medida) -> bool:
    try:
        s = d.decode("ascii")
    except UnicodeDecodeError:
        return False
    if "=" not in s or "|" not in s:
        return False
    corpo, cab = s.split("=", 1)
    ok = 0
    for parte in corpo.split("|"):
        parte = parte.strip()
        for sep in ("-", "&"):
            if sep in parte:
                k, v = parte.split(sep, 1)
                try:
                    m.faixa_de(k[:48], float(v) / 100)
                    m.nomes.add(k[:48])
                    ok += 1
                except ValueError:
                    pass
                break
    for parte in cab.split("|"):
        if "#" in parte:
            k, v = parte.split("#", 1)
            try:
                xs = [float(x) for x in v.split(",")]
            except ValueError:
                continue
            for i, x in enumerate(xs[:6]):
                m.faixa_de(f"{k[:16]}[{i}]", x)
            m.nomes.add(f"{k[:16]}#{len(xs)}")
    if not m.exemplo_formato:
        m.exemplo_formato = f"{ok} parâmetros; separador " + ("'&'" if "&" in corpo else "'-'") + "; cabeça " + \
            ";".join(p.split("#")[0] + "#" + str(len(p.split("#")[1].split(","))) for p in cab.split("|") if "#" in p)
    m.rosto[1] += 1
    m.rosto[0] += ok > 0
    return ok > 0


def ip_local_para(ip: str) -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((ip, 9))
        return s.getsockname()[0]
    finally:
        s.close()


def abrir(local: str, porta: int, alternativas: int = 0) -> tuple[socket.socket, int]:
    for p in range(porta, porta + alternativas + 1):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind((local, p))
            s.settimeout(0.02)
            return s, p
        except OSError:
            s.close()
    raise OSError(f"porta {porta} ocupada")


def avisar(msg: str, sem_pausas: bool) -> None:
    print("\n" + "=" * 70 + "\n>>> " + msg + "\n" + "=" * 70, flush=True)
    if platform.system() == "Windows" and not sem_pausas:
        try:
            import winsound
            winsound.MessageBeep()
        except (ImportError, RuntimeError):
            pass


def fase_vts(ip: str, local: str, escala: float, sem_pausas: bool, porta_cel: int) -> dict:
    rx, porta = abrir(local, PORTA_VTS, 5)
    pedido = json.dumps({"messageType": "iOSTrackingDataRequest", "time": 5.0, "sentBy": "InochiVTuber-P14",
                         "ports": [porta]}).encode()
    m = Medida()
    t0 = time.perf_counter()
    primeiro = None
    ultimo_pedido = -10.0
    eventos = []
    pendentes = list(EVENTOS_VTS)
    pedidos = 0
    ultimo_print = t0
    while True:
        agora = time.perf_counter()
        t = agora - t0
        if primeiro is None and t > ESPERA_PRIMEIRO * escala:
            break
        tt = (agora - primeiro) if primeiro is not None else 0.0
        if primeiro is not None and tt > VTS_TOTAL * escala:
            break
        pausa = primeiro is not None and PAUSA_PEDIDO[0] * escala <= tt < PAUSA_PEDIDO[1] * escala
        if not pausa and agora - ultimo_pedido >= 1.0:
            try:
                rx.sendto(pedido, (ip, porta_cel))
                pedidos += 1
            except OSError:
                pass
            ultimo_pedido = agora
        if primeiro is not None and pendentes and tt >= pendentes[0][0] * escala:
            _, nome, msg = pendentes.pop(0)
            avisar(msg, sem_pausas)
            eventos.append({"evento": nome, "t": tt, "chegadas_antes": len(m.chegadas)})
        try:
            d, a = rx.recvfrom(65535)
        except (socket.timeout, BlockingIOError):
            d = None
        except OSError:
            d = None
        if d is not None:
            if a[0] != ip:
                m.de_outro_ip += 1
            elif ler_vts(d, m):
                if primeiro is None:
                    primeiro = time.perf_counter()
                    print("Recebendo dados do MeowFace (protocolo do VTube Studio). Deixe o celular apontado para o rosto.",
                          flush=True)
                m.chegadas.append(time.perf_counter())
                m.tamanhos.append(len(d))
                m.portas_origem.add(a[1])
            else:
                m.invalidos += 1
        if agora - ultimo_print > 30:
            ultimo_print = agora
            if primeiro is None:
                print(f"  esperando o celular... ({int(t)} s). Confira o IP e se o MeowFace está aberto.", flush=True)
            else:
                rec = sum(1 for c in m.chegadas if c > agora - 5) / 5
                print(f"  VTube Studio: {int(tt // 60)} min {int(tt % 60)} s de {VTS_TOTAL * escala / 60:.0f} min, "
                      f"{rec:.0f} pacotes/s", flush=True)
    rx.close()
    fim = time.perf_counter()
    out = {"conectou": primeiro is not None, "pedidos_enviados": pedidos, "porta_local_usada": porta}
    if primeiro is None:
        return out
    out.update(m.resumo(primeiro, fim))
    # volta depois de cada evento e o fim do envio depois de parar de pedir
    c = m.chegadas
    janela = 150 * escala   # tempo para a pessoa fazer o pedido e o app voltar
    for e in eventos:
        te = primeiro + e["t"]
        depois = [x for x in c if te < x <= te + janela]
        dt = [(b - a, a) for a, b in zip(depois, depois[1:])]
        maior = max(dt, default=(0.0, te))
        e["maior_buraco_s"] = round(maior[0], 2)
        e["volta_apos_s"] = round(maior[1] + maior[0] - te, 2) if maior[0] > 0.25 else None
        e["voltou"] = bool(depois) and depois[-1] > maior[1] + maior[0] - 1e-9
        e["t"] = round(e["t"], 1)
        del e["chegadas_antes"]
    out["eventos"] = eventos
    pa = primeiro + PAUSA_PEDIDO[0] * escala
    ultimo_antes = max((x for x in c if pa <= x < primeiro + PAUSA_PEDIDO[1] * escala), default=None)
    out["envio_apos_parar_de_pedir_s"] = None if ultimo_antes is None else round(ultimo_antes - pa, 2)
    return out


def fase_ifm(ip: str, local: str, escala: float, porta_cel: int) -> dict:
    rx, porta = abrir(local, PORTA_IFM)
    m = Medida()
    t0 = time.perf_counter()
    primeiro = None
    ultimo = -10.0
    handshakes = 0
    ultimo_print = t0
    while True:
        agora = time.perf_counter()
        if primeiro is None and agora - t0 > 60 * escala:
            break
        if primeiro is not None and agora - primeiro > IFM_TOTAL * escala:
            break
        sem_dados = not m.chegadas or agora - m.chegadas[-1] > 1.0
        if sem_dados and agora - ultimo >= 1.0:
            try:
                rx.sendto(HANDSHAKE_IFM, (ip, porta_cel))
                handshakes += 1
            except OSError:
                pass
            ultimo = agora
        try:
            d, a = rx.recvfrom(65535)
        except (socket.timeout, BlockingIOError, OSError):
            d = None
        if d is not None:
            if a[0] != ip:
                m.de_outro_ip += 1
            elif ler_ifm(d, m):
                if primeiro is None:
                    primeiro = time.perf_counter()
                    print("Recebendo dados do MeowFace (protocolo do iFacialMocap).", flush=True)
                m.chegadas.append(time.perf_counter())
                m.tamanhos.append(len(d))
                m.portas_origem.add(a[1])
            else:
                m.invalidos += 1
        if agora - ultimo_print > 30:
            ultimo_print = agora
            if primeiro is None:
                print("  esperando o celular no protocolo do iFacialMocap...", flush=True)
            else:
                rec = sum(1 for c in m.chegadas if c > agora - 5) / 5
                print(f"  iFacialMocap: {int(agora - primeiro)} s de {IFM_TOTAL * escala:.0f} s, {rec:.0f} pacotes/s", flush=True)
    rx.close()
    out = {"conectou": primeiro is not None, "handshakes_enviados": handshakes}
    if primeiro is not None:
        out.update(m.resumo(primeiro, time.perf_counter()))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P14: teste do celular com o PC")
    ap.add_argument("--ip")
    ap.add_argument("--escala", type=float, default=1.0)
    ap.add_argument("--sem-pausas", action="store_true")
    ap.add_argument("--porta-celular-vts", type=int, default=PORTA_VTS)
    ap.add_argument("--porta-celular-ifm", type=int, default=PORTA_IFM)
    ap.add_argument("--saida", default=str(HERE / "resultado-celular.json"))
    a = ap.parse_args(argv)
    print("InochiVTuber - teste do celular (P14)\n")
    print("Antes de começar:")
    print(" 1. Celular e notebook na MESMA rede Wi-Fi.")
    print(" 2. Abra o MeowFace no celular e deixe a câmera vendo o seu rosto.")
    print(" 3. Se o Windows perguntar sobre o firewall, clique em PERMITIR (rede privada).")
    print(" 4. Deixe o celular parado num apoio, apontado para o rosto, por uns 15 minutos.\n")
    ip = a.ip
    while not ip:
        ip = input("Digite o IP que aparece no topo do MeowFace (ex.: 192.168.0.15): ").strip()
        try:
            ipaddress.IPv4Address(ip)
        except ValueError:
            print("Esse IP não parece certo. Tente de novo.")
            ip = ""
    rel = {"versao": VERSAO, "etapa": "P14", "sistema": platform.system(), "versao_sistema": platform.release(),
           "python": platform.python_version(), "inicio": time.strftime("%Y-%m-%d %H:%M"), "escala": a.escala}
    try:
        local = ip_local_para(ip)
        rede = ipaddress.ip_network(local + "/24", strict=False)
        rel["mesma_sub_rede_24"] = ipaddress.ip_address(ip) in rede
        rel["ip_privado"] = ipaddress.ip_address(ip).is_private
    except OSError as e:
        print("Não achei caminho para esse IP pela rede:", e)
        rel["erro"] = "sem rota para o IP do celular"
        local = "0.0.0.0"
    print("\nFase 1 de 2: protocolo do VTube Studio (uns 11 minutos).", flush=True)
    try:
        rel["vts"] = fase_vts(ip, local, a.escala, a.sem_pausas, a.porta_celular_vts)
    except OSError as e:
        rel["vts"] = {"erro": str(e)}
    print("\nFase 2 de 2: protocolo do iFacialMocap (uns 4 minutos).", flush=True)
    print("Se o MeowFace tiver uma opção de protocolo/modo, deixe no padrão.", flush=True)
    try:
        rel["ifm"] = fase_ifm(ip, local, a.escala, a.porta_celular_ifm)
    except OSError as e:
        rel["ifm"] = {"erro": str(e)}
    rel["fim"] = time.strftime("%Y-%m-%d %H:%M")
    texto = json.dumps(rel, ensure_ascii=False, indent=1)
    Path(a.saida).write_text(texto, encoding="utf-8")
    copiado = False
    if platform.system() == "Windows":
        try:
            subprocess.run(["clip"], input=texto.encode("utf-16-le"), check=True, timeout=10)
            copiado = True
        except (OSError, subprocess.SubprocessError):
            pass
    print("\nPronto. Resultado em:", a.saida)
    print("Já está copiado: cole no chat (Ctrl+V)." if copiado else "Abra o arquivo e cole o conteúdo no chat.")
    if not a.sem_pausas:
        input("\nAperte Enter para fechar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
