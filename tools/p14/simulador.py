#!/usr/bin/env python3
"""P14: celular simulado que fala os dois protocolos do MeowFace, só com a biblioteca padrão.

- Protocolo do VTube Studio (o do MeowFace e do app VTube Studio): o PC manda para a porta UDP
  21412 do celular um JSON {"messageType": "iOSTrackingDataRequest", "time": s, "sentBy": nome,
  "ports": [portas]}; o celular manda, por `time` segundos, um JSON por quadro para o IP que pediu,
  em cada porta da lista. Formato do pacote como em DenchiSoft/VTubeStudioBlendshapeUDPReceiverTest
  (MIT): Timestamp, Hotkey, FaceFound, Rotation, Position, EyeLeft, EyeRight e BlendShapes
  [{"k", "v"}]. Os nomes seguem os do ARKit com a inicial minúscula, como o MeowFace manda (o
  facetrack-d procura "eyeLookOutLeft").
- Protocolo do iFacialMocap: o PC manda "iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719" para
  a porta 49983 do celular; o celular manda, um por quadro, para a porta 49983 de quem pediu:
  "nome-inteiro|...|=head#rx,ry,rz,px,py,pz|rightEye#x,y,z|leftEye#x,y,z|" (formato lido pelo
  VMagicMirror, MIT).

O número do quadro vai em dois valores (cheekPuff = (n % 100) / 100, tongueOut = (n // 100 % 100)
/ 100) para o receptor dizer qual quadro chegou. Cada envio é anotado (quadro, tempo de parede
em ms) num arquivo, para medir atraso e perda.

    python simulador.py --ip 127.0.0.2 --roteiro roteiro.json --log envios.jsonl

O roteiro é uma lista de trechos {"ate_s": t, "modo": ...} com os modos: "normal", "mudo" (não
manda nada, como tela bloqueada), "esquece" (perde o pedido: só volta com pedido novo), e
ataques que saem de --ip-atacante: "falso" (pacotes válidos com jawOpen = 1), "enxurrada" (lixo
em alta taxa), "ruins" (pacotes ruins específicos, também pelo IP do celular), e "parcial" (o
celular manda pacotes bem formados com só alguns parâmetros).

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import socket
import threading
import time

ARKIT = ["EyeBlinkLeft", "EyeLookDownLeft", "EyeLookInLeft", "EyeLookOutLeft", "EyeLookUpLeft", "EyeSquintLeft",
         "EyeWideLeft", "EyeBlinkRight", "EyeLookDownRight", "EyeLookInRight", "EyeLookOutRight", "EyeLookUpRight",
         "EyeSquintRight", "EyeWideRight", "JawForward", "JawRight", "JawLeft", "JawOpen", "MouthClose", "MouthFunnel",
         "MouthPucker", "MouthLeft", "MouthRight", "MouthSmileLeft", "MouthSmileRight", "MouthFrownLeft",
         "MouthFrownRight", "MouthDimpleLeft", "MouthDimpleRight", "MouthStretchLeft", "MouthStretchRight",
         "MouthRollLower", "MouthRollUpper", "MouthShrugLower", "MouthShrugUpper", "MouthPressLeft", "MouthPressRight",
         "MouthLowerDownLeft", "MouthLowerDownRight", "MouthUpperUpLeft", "MouthUpperUpRight", "BrowDownLeft",
         "BrowDownRight", "BrowInnerUp", "BrowOuterUpLeft", "BrowOuterUpRight", "CheekPuff", "CheekSquintLeft",
         "CheekSquintRight", "NoseSneerLeft", "NoseSneerRight", "TongueOut"]
# Perfil do MeowFace medido no Android do dono (P14, 14/12/2026): 41 dos 52 do ARKit, mais 8 dele,
# um campo VNyanPos a mais no VTS, Position sempre zero e uns 31–35 quadros por segundo.
MEOWFACE_FALTAM = {"CheekSquintLeft", "CheekSquintRight", "JawForward", "MouthClose", "MouthDimpleLeft", "MouthDimpleRight",
                   "MouthPressLeft", "MouthPressRight", "MouthShrugLower", "MouthStretchLeft", "MouthStretchRight"}
MEOWFACE_EXTRAS = ["BrowInnerUpLeft", "BrowInnerUpRight", "HeadDown", "HeadLeft", "HeadRight", "HeadRollLeft", "HeadRollRight",
                   "HeadUp"]
PERFIL = "arkit"
PORTA_VTS = 21412
PORTA_IFM = 49983
HANDSHAKE_IFM = b"iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719"


def nome_vts(n: str) -> str:
    return n[0].lower() + n[1:]


def nome_ifm(n: str) -> str:
    """EyeBlinkLeft -> eyeBlink_L (como o iFacialMocap)."""
    b = n[0].lower() + n[1:]
    for lado, s in (("Left", "_L"), ("Right", "_R")):
        if b.endswith(lado) and b not in ("mouthLeft", "mouthRight", "jawLeft", "jawRight"):
            return b[: -len(lado)] + s
    return b


def nomes() -> list[str]:
    if PERFIL == "meowface":
        return [k for k in ARKIT if k not in MEOWFACE_FALTAM] + MEOWFACE_EXTRAS
    return list(ARKIT)


def valores(n: int) -> dict[str, float]:
    """Valores do quadro n: um rosto que mexe a boca e pisca, com o número do quadro embutido."""
    t = n / 60.0
    v = {k: 0.0 for k in nomes()}
    v["JawOpen"] = round(0.5 + 0.4 * math.sin(2 * math.pi * 0.7 * t), 2)
    v["EyeBlinkLeft"] = v["EyeBlinkRight"] = 1.0 if (n % 180) < 8 else 0.0
    v["MouthSmileLeft"] = v["MouthSmileRight"] = round(0.3 + 0.2 * math.sin(2 * math.pi * 0.2 * t), 2)
    v["CheekPuff"] = (n % 100) / 100
    v["TongueOut"] = (n // 100 % 100) / 100
    return v


def cabeca(n: int) -> tuple[list[float], list[float]]:
    t = n / 60.0
    rot = [round(10 * math.sin(2 * math.pi * 0.3 * t), 3), round(20 * math.sin(2 * math.pi * 0.2 * t), 3), 0.0]
    pos = [0.0, 0.0, 0.3]
    return rot, pos


def pacote_vts(n: int, jaw: float | None = None) -> bytes:
    v = valores(n)
    if jaw is not None:
        v["JawOpen"] = jaw
    rot, pos = cabeca(n)
    d = {"Timestamp": int(time.time() * 1000), "Hotkey": -1, "FaceFound": True,
         "Rotation": {"x": rot[0], "y": rot[1], "z": rot[2]}, "Position": {"x": pos[0], "y": pos[1], "z": pos[2]},
         "EyeLeft": {"x": 0.0, "y": 0.0, "z": 0.0}, "EyeRight": {"x": 0.0, "y": 0.0, "z": 0.0},
         "BlendShapes": [{"k": nome_vts(k), "v": x} for k, x in v.items()]}
    if PERFIL == "meowface":
        d["Position"] = {"x": 0.0, "y": 0.0, "z": 0.0}
        d["VNyanPos"] = {"x": 0.0, "y": 0.0, "z": 0.0}
    return json.dumps(d, separators=(",", ":")).encode()


def pacote_ifm(n: int, jaw: float | None = None) -> bytes:
    v = valores(n)
    if jaw is not None:
        v["JawOpen"] = jaw
    rot, pos = cabeca(n)
    partes = [f"{nome_ifm(k)}-{int(round(x * 100))}" for k, x in v.items()]
    s = "|".join(partes) + "|=head#" + ",".join(f"{x:.3f}" for x in rot + pos) + "|rightEye#0.0,0.0,0.0|leftEye#0.0,0.0,0.0|"
    return s.encode()


def pacote_parcial(proto: str, n: int) -> bytes:
    """JSON ou texto bem formado, mas com só alguns parâmetros (como outra versão do app mandaria)."""
    v = valores(n)
    if proto == "vts":
        d = {"Timestamp": int(time.time() * 1000), "FaceFound": True,
             "BlendShapes": [{"k": nome_vts(k), "v": v[k]} for k in ("JawOpen", "EyeLookOutLeft", "CheekPuff", "TongueOut")]}
        return json.dumps(d, separators=(",", ":")).encode()
    return ("|".join(f"{nome_ifm(k)}-{int(round(v[k] * 100))}" for k in ("JawOpen", "CheekPuff", "TongueOut"))
            + "|=head#0,0,0,0,0,0|").encode()


def ruins(proto: str, rng: random.Random) -> list[bytes]:
    """Pacotes que já derrubaram ou travaram receptores: campos a mais, faltando, NaN, enormes,
    aninhamento fundo, espaços no fim, só separadores."""
    if proto == "vts":
        return [
            b'{"BlendShapes":[{"k":"jawOpen","v":0.5}],"FaceFound":true}',            # faltam campos e chaves
            b'{"BlendShapes":"x","FaceFound":1}',
            b'{"Rotation":{"x":NaN,"y":1e999,"z":0},"BlendShapes":[]}',
            b"[" * 5000 + b"]" * 5000,                                                  # aninhamento fundo
            b'{"BlendShapes":[' + b",".join([b'{"k":"a","v":1}'] * 4000) + b"]}",     # 4.000 entradas
            b"\xff\xfe\x00garbage",
            b"",
            b'{"BlendShapes":[{"k":"' + b"A" * 60000 + b'","v":1}]}',
        ]
    return [
        b"=head#1,2,3,4,5,6,7,8,9|",                                                   # valores a mais
        b"jawOpen-50|=head#1,2,3|",                                                    # valores a menos
        b"jawOpen-50|   ",                                                             # espaços no fim
        b"|||||||||",
        b"jawOpen-abc|eyeBlink_L-|-5|=head#a,b,c,d,e,f|",
        b"leftEye#1,2,3,4,5,6,7|",
        b"x" * 60000,
        b"",
        bytes(rng.getrandbits(8) for _ in range(300)),
    ]


class Celular:
    def __init__(self, ip: str, roteiro: list[dict], log_path: str, fps: float = 60.0, ip_atacante: str | None = None,
                 porta_vts: int = PORTA_VTS, porta_ifm: int = PORTA_IFM, alvo_atacante: tuple[str, int] | None = None):
        self.ip, self.roteiro, self.fps = ip, roteiro, fps
        self.ip_atacante = ip_atacante
        self.alvo_atacante = alvo_atacante
        self.vts = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.vts.bind((ip, porta_vts))
        self.vts.setblocking(False)
        self.ifm = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.ifm.bind((ip, porta_ifm))
        self.ifm.setblocking(False)
        self.pedido_vts: tuple[str, list[int], float] | None = None   # (ip, portas, até quando)
        self.pedido_ifm: tuple[str, int] | None = None
        self.log = open(log_path, "w", encoding="utf-8")
        self.rng = random.Random(14)
        self.pedidos = {"vts": 0, "ifm": 0}

    def modo(self, t: float) -> str:
        for r in self.roteiro:
            if t < r["ate_s"]:
                return r["modo"]
        return "fim"

    def escutar(self, agora: float, aceita: bool) -> None:
        for _ in range(20):
            try:
                d, a = self.vts.recvfrom(65535)
            except (socket.timeout, BlockingIOError):
                break
            except OSError:
                break
            try:
                r = json.loads(d)
                if r.get("messageType") == "iOSTrackingDataRequest" and aceita:
                    portas = [int(p) for p in r.get("ports", [])][:32]
                    dur = max(0.5, min(10.0, float(r.get("time", 1.0))))
                    self.pedido_vts = (a[0], portas, agora + dur)
                    self.pedidos["vts"] += 1
            except (ValueError, TypeError, AttributeError):
                pass
        for _ in range(20):
            try:
                d, a = self.ifm.recvfrom(65535)
            except (socket.timeout, BlockingIOError):
                break
            except OSError:
                break
            if d.startswith(b"iFacialMocap_") and aceita:
                self.pedido_ifm = (a[0], PORTA_IFM)
                self.pedidos["ifm"] += 1

    def rodar(self) -> None:
        t0 = time.perf_counter()
        self.log.write(json.dumps({"inicio_ms": int(time.time() * 1000)}) + "\n")
        n = 0
        prox = t0
        out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        out.bind((self.ip, 0))
        atk = None
        if self.ip_atacante:
            atk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            atk.bind((self.ip_atacante, 0))
        enviados_ruins = set()
        while True:
            agora = time.perf_counter()
            t = agora - t0
            m = self.modo(t)
            if m == "fim":
                break
            if m == "esquece":
                self.pedido_vts = None
                self.pedido_ifm = None
            self.escutar(agora, aceita=m not in ("mudo", "esquece"))
            if agora >= prox:
                prox += 1.0 / self.fps
                n += 1
                manda = m not in ("mudo", "esquece")
                ms = int(time.time() * 1000)
                if manda and self.pedido_vts and agora <= self.pedido_vts[2]:
                    p = pacote_parcial("vts", n) if m == "parcial" else pacote_vts(n)
                    for porta in self.pedido_vts[1]:
                        out.sendto(p, (self.pedido_vts[0], porta))
                    self.log.write(json.dumps({"p": "vts", "n": n, "ms": ms}) + "\n")
                if manda and self.pedido_ifm:
                    out.sendto(pacote_parcial("ifm", n) if m == "parcial" else pacote_ifm(n), self.pedido_ifm)
                    self.log.write(json.dumps({"p": "ifm", "n": n, "ms": ms}) + "\n")
                # ataques
                alvos = []
                if self.pedido_vts:
                    alvos += [("vts", (self.pedido_vts[0], p)) for p in self.pedido_vts[1]]
                if self.pedido_ifm:
                    alvos.append(("ifm", self.pedido_ifm))
                if self.alvo_atacante:
                    alvos = [(pr, (self.alvo_atacante[0], self.alvo_atacante[1] if pr == "vts" else PORTA_IFM))
                             for pr in ("vts", "ifm")] if not alvos else alvos
                if m == "falso" and atk:
                    for pr, a in alvos:
                        atk.sendto(pacote_vts(n, jaw=1.0) if pr == "vts" else pacote_ifm(n, jaw=1.0), a)
                if m == "enxurrada" and atk:
                    for _ in range(80):   # ~4.800 pacotes/s por destino a 60 qps
                        for pr, a in alvos:
                            tam = self.rng.choice((10, 200, 1400))
                            try:
                                atk.sendto(bytes(self.rng.getrandbits(8) for _ in range(tam)), a)
                            except OSError:
                                pass
                if m == "ruins" and (n // 30) not in enviados_ruins:
                    enviados_ruins.add(n // 30)
                    for pr, a in alvos:
                        for r in ruins(pr, self.rng):
                            try:
                                out.sendto(r, a)
                            except OSError:
                                pass
            else:
                time.sleep(min(0.001, max(0.0, prox - time.perf_counter())))
        self.log.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="celular simulado (VTS e iFacialMocap)")
    ap.add_argument("--ip", default="127.0.0.2")
    ap.add_argument("--ip-atacante")
    ap.add_argument("--roteiro", required=True, help="arquivo JSON com a lista de trechos")
    ap.add_argument("--log", required=True)
    ap.add_argument("--fps", type=float, default=60.0)
    ap.add_argument("--pronto", help="arquivo criado quando as portas estão abertas")
    ap.add_argument("--perfil", choices=("arkit", "meowface"), default="arkit")
    a = ap.parse_args()
    global PERFIL
    PERFIL = a.perfil
    roteiro = json.loads(open(a.roteiro, encoding="utf-8").read())
    c = Celular(a.ip, roteiro, a.log, a.fps, a.ip_atacante)
    if a.pronto:
        open(a.pronto, "w").close()
    c.rodar()
    print(json.dumps({"pedidos": c.pedidos}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
