#!/usr/bin/env python3
"""I01 (rascunho): adaptar o facetrack-d — provedor substituível e protocolo documentado.

Hoje o editor fala direto com três adaptadores do facetrack-d (VMC, VTube Studio, OpenSeeFace),
escolhidos num `switch` fechado, e liga cada parâmetro ao **nome cru** que o app manda. Trocar de
app quebra as ligações (o VTube Studio manda `EyeBlinkLeft`, o iFacialMocap `eyeBlink_L`), a
rotação da cabeça entra em radianos presa em 0..1 (só um lado funciona) e NaN passa direto.

A I01 põe uma camada no meio:

1. **Protocolo interno documentado** (`docs/i01/protocolo.json` e `.md`): uma amostra tem tempo,
   estado (ok, perdido, parado) e canais com nome **canônico** — as 52 formas do ARKit em
   camelCase (0..1) e a cabeça em graus na convenção da E03 (giro, aceno, inclinação). Canal que
   o app não manda fica **ausente**, nunca vira 0.
2. **Nomes**: `canonico()` reconhece o nome de cada app (PascalCase do VTube Studio/MeowFace,
   `_L/_R` do iFacialMocap, camelCase do MediaPipe, `ft*` do facetrack-d) e diz quando não sabe.
3. **Provedor substituível**: interface `Provedor` (iniciar, parar, ler, nome, opções) com
   registro por nome. O `Gerente` troca de provedor com a sessão rodando: quem consome continua
   vendo os mesmos canais, e o estado diz "perdido" até o novo mandar algo.
4. **Limpeza**: valor não finito é jogado fora (contado), valor fora da faixa é preso (contado),
   dois nomes do mesmo canal no mesmo pacote: vale o primeiro (contado).
5. **Catálogo**: `para_catalogo()` leva os canais aos ids da H01 (fonte e escala que o catálogo
   já declara), com espelho (padrão ligado, como uma selfie).

Uso: python tools/i01_provedor.py      (confere o protocolo, os nomes e a troca de provedor)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import collections
import json
import math
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402
import h01_catalogo as h1  # noqa: E402

PROTOCOLO = ROOT / "docs/i01/protocolo.json"
LACUNAS = ROOT / "docs/i01/lacunas.json"
PERDIDO_S = 0.5  # P14: 500 ms sem amostra válida = perdido


def protocolo() -> dict:
    return json.loads(PROTOCOLO.read_text(encoding="utf-8"))


_PROTO = protocolo()
FORMAS = list(_PROTO["formas_arkit"])
CABECA = {c["nome"]: c for c in _PROTO["cabeca"]}
FAIXAS = {**{f: (0.0, 1.0) for f in FORMAS}, **{n: tuple(c["faixa"]) for n, c in CABECA.items()}}
_POR_CHAVE = {f.lower(): f for f in FORMAS}
_FT = _PROTO["aliases"]["facetrack_ft"]
_EXTRAS = set(_PROTO["aliases"]["extras_conhecidos"])


# ------------------------------------------------------------------ nomes

def canonico(nome: str) -> tuple[str | None, str]:
    """(canal canônico ou None, como reconheceu)."""
    if nome in _FT:
        alvo = _FT[nome]
        return (alvo, "facetrack ft*") if alvo else (None, "facetrack ft* sem equivalente")
    if nome in _EXTRAS:
        return None, "extra conhecido (fora do ARKit)"
    n = nome.strip()
    chave = n.lower()
    if chave in _POR_CHAVE:
        return _POR_CHAVE[chave], "ARKit (maiúsculas ignoradas)"
    for suf, lado in (("_l", "left"), ("_r", "right")):
        if chave.endswith(suf) and chave[:-2] + lado in _POR_CHAVE:
            return _POR_CHAVE[chave[:-2] + lado], "iFacialMocap (_L/_R)"
    return None, "desconhecido"


# ------------------------------------------------------------------ amostra

def nova_amostra(t: float, estado: str = "ok") -> dict:
    return {"versao": _PROTO["versao"], "t": t, "estado": estado, "canais": {}, "extras": {},
            "descartes": {"nao_finito": 0, "fora_da_faixa": 0, "repetido": 0, "desconhecido": 0}}


def normalizar(t: float, formas: dict[str, float], cabeca: dict[str, float] | None = None) -> dict:
    """formas com nomes de qualquer app; cabeca já em graus canônicos ({giro, aceno, inclinacao})."""
    a = nova_amostra(t)
    d = a["descartes"]
    for nome, v in formas.items():
        c, como = canonico(nome)
        if c is None:
            if como.startswith("extra"):
                if isinstance(v, (int, float)) and math.isfinite(v):
                    a["extras"][nome] = float(v)
            else:
                d["desconhecido"] += 1
            continue
        _por(a, c, v)
    for nome, v in (cabeca or {}).items():
        _por(a, f"cabeca.{nome}", v)
    return a


def _por(a, canal, v):
    d = a["descartes"]
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        d["nao_finito"] += 1
        return
    if canal in a["canais"]:
        d["repetido"] += 1
        return
    lo, hi = FAIXAS[canal]
    if not lo <= v <= hi:
        d["fora_da_faixa"] += 1
        v = min(max(v, lo), hi)
    a["canais"][canal] = float(v)


def validar_amostra(a: dict) -> list[str]:
    erros = []
    if a.get("versao") != _PROTO["versao"]:
        erros.append("versão")
    if a.get("estado") not in _PROTO["estados"]:
        erros.append(f"estado {a.get('estado')}")
    for c, v in (a.get("canais") or {}).items():
        if c not in FAIXAS:
            erros.append(f"canal {c} fora do protocolo")
        elif not (math.isfinite(v) and FAIXAS[c][0] <= v <= FAIXAS[c][1]):
            erros.append(f"{c} = {v} fora da faixa")
    return erros


# ------------------------------------------------------------------ cabeça: cada app na convenção da E03

def euler_de_quat(w, x, y, z) -> tuple[float, float, float]:
    """quaternion (convenção do Inochi2D, depois da troca de eixos do facetrack-d) -> (yaw, pitch,
    roll) em GRAUS, as mesmas fórmulas do inmath (que devolve radianos)."""
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    s = max(-1.0, min(1.0, 2 * (w * y - z * x)))
    pitch = math.asin(s)
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    return math.degrees(yaw), math.degrees(pitch), math.degrees(roll)


def cabeca_de(provedor: str, valores) -> dict[str, float]:
    """Converte a cabeça de cada app com a tabela do protocolo (índice e sinal por eixo)."""
    regra = _PROTO["provedores"][provedor]["cabeca"]
    if regra["formato"] == "quat_wxyz":
        valores = euler_de_quat(*valores)
    out = {}
    for eixo, (i, sinal) in regra["eixos"].items():
        out[eixo] = sinal * float(valores[i])
    return out


# ------------------------------------------------------------------ leitores (formato de cada app)

def de_vts(pacote: dict, t: float) -> dict:
    """JSON do VTube Studio/MeowFace (protocolo lido na P14)."""
    formas = {b["k"]: b["v"] for b in pacote.get("BlendShapes", []) if isinstance(b, dict) and "k" in b}
    r = pacote.get("Rotation") or {}
    cab = cabeca_de("vtubestudio", [r.get("x", math.nan), r.get("y", math.nan), r.get("z", math.nan)]) \
        if pacote.get("FaceFound", True) else {}
    a = normalizar(t, formas, cab)
    if not pacote.get("FaceFound", True):
        a["estado"] = "perdido"
    return a


def de_ifm(texto: str, t: float) -> dict:
    """linha do iFacialMocap: 'nome-valor|...|=head#rx,ry,rz,px,py,pz|...' (valores 0..100)."""
    formas, cab = {}, {}
    partes = texto.split("=", 1)
    for item in partes[0].split("|"):
        if "-" in item:
            k, _, v = item.rpartition("-")
            try:
                formas[k] = float(v) / 100.0
            except ValueError:
                formas[k] = math.nan
    if len(partes) > 1:
        for item in partes[1].split("|"):
            if item.startswith("head#"):
                try:
                    nums = [float(x) for x in item[5:].split(",")]
                    cab = cabeca_de("ifacialmocap", nums)
                except (ValueError, IndexError):
                    cab = {"giro": math.nan}
    return normalizar(t, formas, cab)


def de_facetrack(formas: dict[str, float], ossos: dict[str, tuple], t: float) -> dict:
    """o que um Adaptor do facetrack-d expõe: getBlendshapes e getBones (Head = quat w,x,y,z)."""
    cab = cabeca_de("facetrack", ossos["Head"]) if "Head" in ossos else {}
    return normalizar(t, formas, cab)


def de_mediapipe(categorias: list[dict], yaw_pitch_roll: tuple, t: float) -> dict:
    """Face Landmarker (P11): blendshapes [{categoryName, score}] e a pose já em graus."""
    formas = {c["categoryName"]: c["score"] for c in categorias if c.get("categoryName") != "_neutral"}
    return normalizar(t, formas, cabeca_de("mediapipe", yaw_pitch_roll))


# ------------------------------------------------------------------ provedores substituíveis

class Provedor:
    """Interface: o editor só conhece isto. Um provedor nunca levanta exceção em ler()."""
    nome = "base"
    opcoes: tuple[str, ...] = ()

    def iniciar(self, opcoes: dict) -> None:
        self.ligado = True

    def parar(self) -> None:
        self.ligado = False

    def ler(self, agora: float) -> dict | None:
        """a amostra mais nova desde a última leitura, ou None."""
        raise NotImplementedError


_REGISTRO: dict[str, tuple] = {}


def registrar(nome: str, fabrica, descricao: str) -> None:
    _REGISTRO[nome] = (fabrica, descricao)


def disponiveis() -> dict[str, str]:
    return {n: d for n, (_, d) in sorted(_REGISTRO.items())}


def criar(nome: str) -> Provedor:
    if nome not in _REGISTRO:
        raise KeyError(f"provedor '{nome}' não registrado")
    return _REGISTRO[nome][0]()


class Gravado(Provedor):
    """reproduz amostras já normalizadas (teste e 'tocar gravação')."""
    nome = "gravado"
    opcoes = ("amostras",)

    def iniciar(self, opcoes):
        super().iniciar(opcoes)
        self.fila = sorted(opcoes.get("amostras", []), key=lambda a: a["t"])

    def ler(self, agora):
        ultima = None
        while self.fila and self.fila[0]["t"] <= agora:
            ultima = self.fila.pop(0)
        return ultima


class Quebrado(Provedor):
    """provedor com defeito: levanta exceção ao ler (o Gerente tem de aguentar)."""
    nome = "quebrado"

    def ler(self, agora):
        raise RuntimeError("defeito simulado")


class Declarado(Provedor):
    """app do protocolo cuja leitura nativa é em D (P11/P14); neste rascunho só existe o lugar."""

    def ler(self, agora):
        return None


registrar("gravado", Gravado, "toca amostras gravadas no protocolo interno")
registrar("quebrado", Quebrado, "só para teste: falha ao ler")
for _n, _p in _PROTO["provedores"].items():
    registrar(_n, type(f"Provedor_{_n}", (Declarado,), {"nome": _n}), f"{_p['app']} — {_p['caminho']}")


class Gerente:
    """Dono do provedor ativo. Quem consome chama quadro(agora) uma vez por quadro.

    Q09: trocar() vem da interface e quadro() da linha da saída, ao mesmo tempo: uma trava só
    (troca não acontece no meio de uma leitura). Eventos guardam só os últimos EVENTOS_MAX: um app
    que falha em todo quadro geraria milhões de linhas numa live de 24 h (Q13)."""
    EVENTOS_MAX = 200

    def __init__(self):
        self.provedor: Provedor | None = None
        self.ultima: dict | None = None
        self.ultima_t = -math.inf
        self.falhas = 0
        self.eventos: collections.deque[str] = collections.deque(maxlen=self.EVENTOS_MAX)
        self._trava = threading.RLock()

    def trocar(self, nome: str, opcoes: dict | None = None) -> None:
        with self._trava:
            if self.provedor is not None:
                try:
                    self.provedor.parar()
                except Exception as e:  # noqa: BLE001
                    self.eventos.append(f"parar {self.provedor.nome} falhou: {e}")
            p = criar(nome)
            p.iniciar(opcoes or {})
            self.provedor = p
            self.eventos.append(f"trocou para {nome}")
            # a última amostra fica, mas vira "perdido" até o novo mandar algo
            self.ultima_t = -math.inf

    def quadro(self, agora: float) -> dict:
        with self._trava:
            return self._quadro(agora)

    def _quadro(self, agora: float) -> dict:
        if self.provedor is None:
            return nova_amostra(agora, "parado")
        try:
            a = self.provedor.ler(agora)
        except Exception as e:  # noqa: BLE001 - um app ruim não derruba o editor
            self.falhas += 1
            self.eventos.append(f"{self.provedor.nome}: {type(e).__name__}: {e}")
            a = None
        if a is not None and not validar_amostra(a) and a["estado"] == "ok":
            self.ultima, self.ultima_t = a, a["t"]
        if self.ultima is not None and agora - self.ultima_t <= PERDIDO_S:
            return self.ultima
        out = nova_amostra(agora, "perdido")
        if self.ultima is not None:
            out["canais"] = dict(self.ultima["canais"])  # quem consome decide se segura ou volta ao neutro
        return out


# ------------------------------------------------------------------ para os ids do catálogo (H01)

def para_catalogo(a: dict, espelhar: bool = True, escalas: dict | None = None) -> dict[str, float]:
    """canais -> valores dos ids da H01 em -1..1 (bipolar) ou 0..1 (unipolar). Id sem fonte no
    pacote fica de fora (não vira neutro). escalas: graus que chegam ao fim do parâmetro por eixo
    da cabeça (a calibração da I02); sem elas, as do catálogo."""
    c = a["canais"]
    cat = {p["id"]: p for p in h1.carregar()["parametros"]}
    lado = {"esq": "Right", "dir": "Left"} if espelhar else {"esq": "Left", "dir": "Right"}
    s = -1.0 if espelhar else 1.0
    out = {}

    def media(*nomes):
        v = [c[n] for n in nomes if n in c]
        return sum(v) / len(v) if len(v) == len(nomes) else None

    def preso(v, lo=-1.0, hi=1.0):
        return None if v is None else min(max(v, lo), hi)

    esc = {i: (cat[i].get("rastreamento") or {}).get("escala_graus") for i in cat}
    if escalas:
        esc.update({"cabeca.angulo_x": escalas["giro"], "cabeca.angulo_y": escalas["aceno"],
                    "cabeca.angulo_z": escalas["inclinacao"]})
    if "cabeca.giro" in c:
        out["cabeca.angulo_x"] = preso(s * c["cabeca.giro"] / esc["cabeca.angulo_x"])
    if "cabeca.aceno" in c:
        out["cabeca.angulo_y"] = preso(c["cabeca.aceno"] / esc["cabeca.angulo_y"])
    if "cabeca.inclinacao" in c:
        out["cabeca.angulo_z"] = preso(s * c["cabeca.inclinacao"] / esc["cabeca.angulo_z"])
    for olho in ("esq", "dir"):
        b = c.get(f"eyeBlink{lado[olho]}")
        if b is not None:
            out[f"olho_{olho}.abrir"] = 1.0 - b
    fora = media("eyeLookOutLeft", "eyeLookOutRight")
    dentro = media("eyeLookInLeft", "eyeLookInRight")
    if fora is not None and dentro is not None:
        # olhar para a esquerda da pessoa: olho esquerdo para fora e direito para dentro
        x = (c["eyeLookOutLeft"] - c["eyeLookInLeft"] + c["eyeLookInRight"] - c["eyeLookOutRight"]) / 2
        out["olhos.olhar_x"] = preso(s * x)
    cima, baixo = media("eyeLookUpLeft", "eyeLookUpRight"), media("eyeLookDownLeft", "eyeLookDownRight")
    if cima is not None and baixo is not None:
        out["olhos.olhar_y"] = preso(cima - baixo)
    sq = media("cheekSquintLeft", "cheekSquintRight")
    if sq is not None:
        out["olho.sorriso"] = preso(sq, 0, 1)
    cima_s, baixo_s = c.get("browInnerUp"), media("browDownLeft", "browDownRight")
    if cima_s is not None and baixo_s is not None:
        out["sobrancelha.altura"] = preso(cima_s - baixo_s)
    if "jawOpen" in c:
        out["boca.abrir"] = preso(c["jawOpen"], 0, 1)
    sor, tri = media("mouthSmileLeft", "mouthSmileRight"), media("mouthFrownLeft", "mouthFrownRight")
    if sor is not None and tri is not None:
        out["boca.forma"] = preso(sor - tri)
    return {k: v for k, v in out.items() if v is not None}


# ------------------------------------------------------------------ conferência

def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    p = _PROTO
    if len(FORMAS) != 52 or len(set(FORMAS)) != 52:
        erros.append(f"protocolo: {len(FORMAS)} formas do ARKit, esperava 52 sem repetir")
    # 1. os nomes que cada app manda caem no mesmo canal
    import p14.simulador as sim  # noqa: E402  (nomes do VTube Studio/MeowFace e do iFacialMocap)
    for n in sim.ARKIT:
        alvos = {canonico(n)[0], canonico(sim.nome_vts(n))[0], canonico(sim.nome_ifm(n))[0]}
        if len(alvos) != 1 or None in alvos:
            erros.append(f"{n}: nomes dos apps caem em {alvos}")
    for n in sim.MEOWFACE_EXTRAS:
        if canonico(n)[1] != "extra conhecido (fora do ARKit)":
            erros.append(f"extra do MeowFace {n} não reconhecido")
    for n in _FT:
        c, _ = canonico(n)
        if c is not None and c not in FORMAS:
            erros.append(f"{n} aponta para {c}, fora do protocolo")
    if canonico("qualquerCoisa")[0] is not None:
        erros.append("nome desconhecido virou canal")
    # 2. o mesmo rosto pelos quatro caminhos dá a mesma amostra (cabeça girada 20° para a
    #    esquerda da pessoa, acenando 10° para baixo, inclinada 5°; olho esquerdo fechado)
    rosto = {"EyeBlinkLeft": 0.9, "JawOpen": 0.4, "MouthSmileLeft": 0.3, "MouthSmileRight": 0.3,
             "MouthFrownLeft": 0.0, "MouthFrownRight": 0.0}
    alvo = {"giro": 20.0, "aceno": -10.0, "inclinacao": 5.0}
    vts = {"FaceFound": True, "Rotation": _inverso("vtubestudio", alvo),
           "BlendShapes": [{"k": k, "v": v} for k, v in rosto.items()]}
    ifm = "|".join(f"{sim.nome_ifm(k)}-{round(v * 100)}" for k, v in rosto.items()) + \
        "|=head#" + ",".join(str(x) for x in _inverso("ifacialmocap", alvo, lista=True)) + ",0,0,0|"
    mp = [{"categoryName": sim.nome_vts(k), "score": v} for k, v in rosto.items()]
    ft = de_facetrack(rosto, {"Head": _quat(_inverso("facetrack", alvo, lista=True))}, 0.0)
    amostras = {"vtubestudio": de_vts(vts, 0.0), "ifacialmocap": de_ifm(ifm, 0.0),
                "mediapipe": de_mediapipe(mp, tuple(_inverso("mediapipe", alvo, lista=True)), 0.0),
                "facetrack": ft}
    ref = amostras["vtubestudio"]["canais"]
    for nome, a in amostras.items():
        if validar_amostra(a):
            erros.append(f"{nome}: amostra inválida {validar_amostra(a)}")
        for k, v in ref.items():
            if k not in a["canais"] or abs(a["canais"][k] - v) > 1e-6:
                erros.append(f"{nome}: {k} = {a['canais'].get(k)}, esperava {v}")
        cat = para_catalogo(a)
        if not (cat.get("olho_dir.abrir", 1) < 0.2 and cat.get("olho_esq.abrir", 0) == 1.0 or
                "olho_esq.abrir" not in cat):
            erros.append(f"{nome}: espelho do olho errado: {cat}")
    # 3. lixo: NaN fora, faixa presa, repetido contado, ausente continua ausente
    a = normalizar(0.0, {"jawOpen": math.nan, "eyeBlink_L": 1.4, "EyeBlinkLeft": 0.2, "zzz": 1},
                   {"giro": math.inf})
    if a["canais"] != {"eyeBlinkLeft": 1.0} or a["descartes"] != \
            {"nao_finito": 2, "fora_da_faixa": 1, "repetido": 1, "desconhecido": 1}:
        erros.append(f"limpeza: {a['canais']} {a['descartes']}")
    # 4. troca de provedor com a sessão rodando, e provedor com defeito
    g = Gerente()
    if g.quadro(0.0)["estado"] != "parado":
        erros.append("sem provedor deveria ser 'parado'")
    seq1 = [dict(amostras["vtubestudio"], t=t / 30) for t in range(30)]
    g.trocar("gravado", {"amostras": seq1})
    if g.quadro(0.5)["estado"] != "ok":
        erros.append("gravado: deveria estar ok")
    g.trocar("quebrado")
    q = g.quadro(0.6)
    if q["estado"] != "perdido" or q["canais"] != ref or g.falhas != 1:
        erros.append(f"provedor quebrado: estado {q['estado']}, falhas {g.falhas}")
    seq2 = [dict(amostras["ifacialmocap"], t=1.0 + t / 30) for t in range(30)]
    g.trocar("gravado", {"amostras": seq2})
    q = g.quadro(1.2)
    if q["estado"] != "ok" or set(q["canais"]) != set(ref):
        erros.append("depois de trocar de app, os mesmos canais deveriam continuar")
    if g.quadro(3.0)["estado"] != "perdido":
        erros.append("sem amostra por 0,5 s deveria ser 'perdido'")
    # 5. o protocolo declara todo app da P11/P14 e todos os ids rastreados da H01
    for app in ("vtubestudio", "ifacialmocap", "mediapipe", "facetrack"):
        if app not in p["provedores"]:
            erros.append(f"provedor {app} não documentado")
    rastreados = {x["id"] for x in h1.carregar()["parametros"]
                  if x.get("rastreamento") and "gerado" not in x["rastreamento"]["fonte"]}
    completo = normalizar(0.0, {f: 0.5 for f in FORMAS}, {"giro": 0.0, "aceno": 0.0, "inclinacao": 0.0})
    sem_fonte = rastreados - set(para_catalogo(completo))
    if sem_fonte:
        erros.append(f"ids rastreados da H01 sem conversão: {sorted(sem_fonte)}")
    return erros


def _inverso(provedor, alvo, lista=False):
    """valores brutos do app que dão o alvo canônico (para montar o exemplo)."""
    regra = _PROTO["provedores"][provedor]["cabeca"]
    n = 3
    bruto = [0.0] * n
    for eixo, (i, sinal) in regra["eixos"].items():
        bruto[i] = alvo[eixo] * sinal
    if lista:
        return bruto
    return {"x": bruto[0], "y": bruto[1], "z": bruto[2]}


def _quat(ypr):
    """(yaw, pitch, roll) em graus -> quaternion (w, x, y, z) que euler_de_quat devolve igual."""
    y, p, r = (math.radians(v) / 2 for v in ypr)
    cy, sy, cp, sp, cr, sr = math.cos(y), math.sin(y), math.cos(p), math.sin(p), math.cos(r), math.sin(r)
    w = cr * cp * cy + sr * sp * sy
    x = sr * cp * cy - cr * sp * sy
    yy = cr * sp * cy + sr * cp * sy
    z = cr * cp * sy - sr * sp * cy
    return (w, x, yy, z)


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"i01": "ok" if not erros else "falhou", "formas": len(FORMAS),
                      "provedores": sorted(_PROTO["provedores"]), "erros": erros}, ensure_ascii=True))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
