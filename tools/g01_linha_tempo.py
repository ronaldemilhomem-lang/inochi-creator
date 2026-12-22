#!/usr/bin/env python3
"""G01 (rascunho): linha do tempo — trilhas, zoom, marcadores e navegação.

A P07 decidiu estender o painel Timeline original com o modelo do protótipo
(`tools/p07/ivt_sequenciador.d`): tempo em tiques inteiros de 1/705.600.000 s, FPS como razão,
seleção, caixa, mover com colisão e desenho só do visível. O que a G01 acrescenta, e este
rascunho define e confere:

- **Trilhas** (`Trilhas`): agrupadas pelo parâmetro (X e Y de um parâmetro 2D ficam juntos),
  grupo recolhível, trilha oculta, travada (não aceita edição) e solo (só as trilhas em solo
  tocam). `linhas_visiveis` devolve só as linhas que cabem na tela, em qualquer quantidade.
- **Zoom e rolagem** (`Vista`): por entalhe (×1,25, ancorado no cursor), nunca multiplicado pelo
  tempo entre quadros; limites de 64 px por quadro a "animação inteira em ¼ da largura";
  enquadrar tudo, enquadrar a seleção e seguir o cursor de reprodução por página.
- **Marcadores** (`Marcadores`): nome e cor num tique, presos ao quadro; e a faixa de repetição
  (entrada/saída), que vai para o `leadIn`/`leadOut` do formato original. Marcadores com nome não
  existem no `.inp`/`.inx`: saem como perda declarada (`plano_original`).
- **Navegação**: quadro ±1 e ±10, início/fim, chave anterior/próxima (nas trilhas visíveis),
  marcador anterior/próximo e "ir para" um tempo digitado (quadro, segundos ou timecode SMPTE,
  com drop-frame em 29,97 e 59,94). Atalhos só valem com a linha do tempo em foco e não brigam
  com os atalhos globais da B02.

Uso: python tools/g01_linha_tempo.py
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402

LACUNAS = ROOT / "docs/g01/lacunas.json"
MENUS = ROOT / "docs/ui/menus.json"
TIQUES = 705_600_000  # por segundo (P07)
TAXAS = [Fraction(12), Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30),
         Fraction(48), Fraction(50), Fraction(60000, 1001), Fraction(60), Fraction(120)]
ZOOM_ENTALHE = 1.25
PX_QUADRO_MAX = 64.0
GRADE_MIN_PX = 8.0


# ---------------------------------------------------------------- tempo

def tiques_por_quadro(fps: Fraction) -> int:
    t = Fraction(TIQUES) / fps
    if t.denominator != 1:
        raise ValueError(f"{fps} FPS não divide o tique")
    return int(t)


def quadro_para_tique(q: int, fps: Fraction) -> int:
    return q * tiques_por_quadro(fps)


def tique_para_quadro(t: int, fps: Fraction) -> int:
    """Quadro que contém o tique (piso)."""
    return t // tiques_por_quadro(fps)


def prender(t: float, fps: Fraction) -> int:
    """Tique preso ao quadro mais perto."""
    tq = tiques_por_quadro(fps)
    return int(round(t / tq)) * tq


def _drop(fps: Fraction) -> int:
    """Quadros pulados por minuto no drop-frame (0 se a taxa não usa)."""
    if fps.denominator == 1001 and fps.numerator in (30000, 60000):
        return 2 * fps.numerator // 30000
    return 0


def timecode(q: int, fps: Fraction) -> str:
    """Timecode SMPTE de um quadro. Drop-frame (com ';') em 29,97 e 59,94."""
    base = math.ceil(fps)
    d = _drop(fps)
    if d:
        por_10min = base * 600 - d * 9
        por_min = base * 60 - d
        dez, r = divmod(q, por_10min)
        q2 = q + d * 9 * dez + (d * ((r - d) // por_min) if r >= d else 0)
        sep = ";"
    else:
        q2, sep = q, ":"
    ff = q2 % base
    s = q2 // base
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}{sep}{ff:02d}"


def ler_tempo(texto: str, fps: Fraction) -> int:
    """Quadro a partir de "90", "q90", "1,5s", "1.5 s" ou "HH:MM:SS:FF" / "HH:MM:SS;FF".
    Erro claro para o que não for nenhum desses."""
    s = texto.strip().lower().replace(",", ".")
    if re.fullmatch(r"q?\s*\d+", s):
        return int(s.lstrip("q").strip())
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*s", s)
    if m:
        return int(round(Fraction(m.group(1)) * fps))
    m = re.fullmatch(r"(\d+):(\d{2}):(\d{2})([:;])(\d{2,3})", s)
    if m:
        hh, mm, ss, sep, ff = int(m[1]), int(m[2]), int(m[3]), m[4], int(m[5])
        base = math.ceil(fps)
        if mm > 59 or ss > 59 or ff >= base:
            raise ValueError(f"timecode fora da faixa: {texto}")
        d = _drop(fps)
        if sep == ";" and not d:
            raise ValueError(f"';' é drop-frame, só vale em 29,97/59,94: {texto}")
        minutos = hh * 60 + mm
        q = (minutos * 60 + ss) * base + ff
        if d:
            if ss == 0 and ff < d and mm % 10:
                raise ValueError(f"quadro {ff} não existe no minuto {mm} em drop-frame: {texto}")
            q -= d * (minutos - minutos // 10)
        return q
    raise ValueError(f"não entendi o tempo '{texto}' (use quadro, segundos como 1,5s, ou 00:00:01:12)")


# ---------------------------------------------------------------- trilhas

@dataclass
class Trilha:
    id: str
    parametro: str
    eixo: int = 0
    oculta: bool = False
    travada: bool = False
    solo: bool = False
    chaves: list = field(default_factory=list)  # tiques, ordenados


class Trilhas:
    def __init__(self, trilhas: list[Trilha]):
        self.trilhas = trilhas
        self.recolhidos: set[str] = set()

    def grupos(self) -> list[tuple[str, list[Trilha]]]:
        """Grupos por parâmetro, na ordem da primeira trilha de cada um (a ordem do arquivo)."""
        out: dict[str, list[Trilha]] = {}
        for t in self.trilhas:
            out.setdefault(t.parametro, []).append(t)
        return [(p, sorted(ts, key=lambda t: t.eixo)) for p, ts in out.items()]

    def linhas(self) -> list[tuple[str, object]]:
        """("grupo", nome) e ("trilha", Trilha), sem as ocultas e sem as de grupo recolhido.
        Grupo de uma trilha só não ganha cabeçalho."""
        out = []
        for p, ts in self.grupos():
            vis = [t for t in ts if not t.oculta]
            if not vis:
                continue
            if len(ts) > 1:
                out.append(("grupo", p))
                if p in self.recolhidos:
                    continue
            out += [("trilha", t) for t in vis]
        return out

    def linhas_visiveis(self, rolagem_px: float, altura_px: float, altura_linha: float = 22.0):
        """Só as linhas que aparecem: [(índice, y_px, linha)]."""
        ls = self.linhas()
        i0 = max(0, int(rolagem_px // altura_linha))
        i1 = min(len(ls), int(math.ceil((rolagem_px + altura_px) / altura_linha)))
        return [(i, i * altura_linha - rolagem_px, ls[i]) for i in range(i0, i1)]

    def tocam(self) -> list[Trilha]:
        """Trilhas que entram na reprodução: as em solo, se houver; senão, todas. Oculta toca
        (ocultar é só da tela)."""
        solo = [t for t in self.trilhas if t.solo]
        return solo or list(self.trilhas)

    @staticmethod
    def pode_editar(t: Trilha) -> bool:
        return not t.travada


# ---------------------------------------------------------------- vista (zoom e rolagem)

class Vista:
    def __init__(self, largura_px: float, duracao_tiques: int, fps: Fraction):
        self.largura = largura_px
        self.duracao = duracao_tiques
        self.fps = fps
        self.inicio = 0.0
        self.tpp = 1.0  # tiques por pixel
        self.enquadrar(0, duracao_tiques)

    def limites(self) -> tuple[float, float]:
        tpp_min = tiques_por_quadro(self.fps) / PX_QUADRO_MAX
        tpp_max = max(tpp_min, 4 * self.duracao / self.largura)
        return tpp_min, tpp_max

    def px(self, t: float) -> float:
        return (t - self.inicio) / self.tpp

    def tique(self, px: float) -> float:
        return self.inicio + px * self.tpp

    def zoom(self, entalhes: float, cursor_px: float):
        """Positivo aproxima. O tique sob o cursor fica parado."""
        sob = self.tique(cursor_px)
        lo, hi = self.limites()
        self.tpp = min(hi, max(lo, self.tpp * ZOOM_ENTALHE ** -entalhes))
        self.inicio = sob - cursor_px * self.tpp
        self._prender_inicio()

    def rolar(self, entalhes: float):
        """Um entalhe anda 10% da largura."""
        self.inicio += entalhes * 0.1 * self.largura * self.tpp
        self._prender_inicio()

    def _prender_inicio(self):
        fim_max = self.duracao - 0.5 * self.largura * self.tpp  # metade da tela pode passar do fim
        self.inicio = min(max(self.inicio, -0.5 * self.largura * self.tpp), max(0.0, fim_max))

    def enquadrar(self, t0: int, t1: int, margem: float = 0.05):
        lo, hi = self.limites()
        vao = max(t1 - t0, tiques_por_quadro(self.fps))
        self.tpp = min(hi, max(lo, vao / (self.largura * (1 - 2 * margem))))
        self.inicio = (t0 + t1) / 2 - self.largura * self.tpp / 2

    def seguir(self, t: int):
        """Cursor de reprodução fora da tela: vira a página para ele ficar a 10% da esquerda."""
        if not 0 <= self.px(t) < self.largura:
            self.inicio = t - 0.1 * self.largura * self.tpp
            self._prender_inicio()

    def grade(self) -> tuple[int, list[int]]:
        """Passo em quadros (1, 2, 5, 10… ou múltiplos de 1 s) com ≥ 8 px entre linhas, e os
        quadros das linhas visíveis."""
        tq = tiques_por_quadro(self.fps)
        base = math.ceil(self.fps)
        candidatos = [1, 2, 5, 10] + [base * m for m in (1, 2, 5, 10, 30, 60, 300, 600, 1800, 3600)]
        passo = next((c for c in candidatos if c * tq / self.tpp >= GRADE_MIN_PX), candidatos[-1])
        q0 = max(0, math.ceil(self.tique(0) / tq / passo) * passo)
        q1 = math.floor(self.tique(self.largura) / tq)
        return passo, list(range(q0, q1 + 1, passo))


# ---------------------------------------------------------------- marcadores e faixa

@dataclass
class Marcador:
    id: int
    tique: int
    nome: str
    cor: str = "#e0b030"


class Marcadores:
    def __init__(self, fps: Fraction, duracao_tiques: int):
        self.fps, self.duracao = fps, duracao_tiques
        self.lista: list[Marcador] = []
        self.entrada: int | None = None
        self.saida: int | None = None
        self._prox = 1

    def adicionar(self, t: float, nome: str = "", cor: str = "#e0b030", preso: bool = True) -> Marcador:
        tq = prender(t, self.fps) if preso else int(round(t))
        if not 0 <= tq <= self.duracao:
            raise ValueError("marcador fora da animação")
        m = Marcador(self._prox, tq, nome.strip() or f"M{self._prox}", cor)
        self._prox += 1
        self.lista.append(m)
        self.lista.sort(key=lambda x: (x.tique, x.id))
        return m

    def remover(self, mid: int):
        self.lista = [m for m in self.lista if m.id != mid]

    def mover(self, mid: int, t: float, preso: bool = True):
        for m in self.lista:
            if m.id == mid:
                m.tique = min(self.duracao, max(0, prender(t, self.fps) if preso else int(round(t))))
        self.lista.sort(key=lambda x: (x.tique, x.id))

    def faixa(self, entrada: int, saida: int):
        if not 0 <= entrada < saida <= self.duracao:
            raise ValueError("faixa de repetição precisa de 0 ≤ entrada < saída ≤ fim")
        self.entrada, self.saida = prender(entrada, self.fps), prender(saida, self.fps)

    def para_json(self) -> dict:
        return {"versao": 1, "marcadores": [m.__dict__ for m in self.lista],
                "faixa": None if self.entrada is None else [self.entrada, self.saida]}

    @classmethod
    def de_json(cls, d: dict, fps: Fraction, duracao: int) -> "Marcadores":
        if d.get("versao") != 1:
            raise ValueError("versão de marcadores desconhecida")
        out = cls(fps, duracao)
        for m in d["marcadores"]:
            out.lista.append(Marcador(**m))
        out._prox = max([m.id for m in out.lista], default=0) + 1
        if d.get("faixa"):
            out.entrada, out.saida = d["faixa"]
        return out

    def plano_original(self, length: int) -> dict:
        """O que vai para a `Animation` do Inochi2D: a faixa vira leadIn/leadOut quando o player
        do SDK a entende (`hasLeadIn`: leadIn > 0 e leadIn+1 < length; idem leadOut); o resto é
        perda declarada."""
        perdas, lead_in, lead_out = [], -1, length
        if self.lista:
            perdas.append(f"{len(self.lista)} marcador(es) com nome: o formato original não tem marcadores")
        if self.entrada is not None:
            e, s = tique_para_quadro(self.entrada, self.fps), tique_para_quadro(self.saida, self.fps)
            if e > 0:
                if e + 1 < length:
                    lead_in = e
                else:
                    perdas.append(f"entrada no quadro {e}: o player do Inochi2D ignora; repete do 0")
            if s < length:
                if s > 0 and s + 1 < length:
                    lead_out = s
                else:
                    perdas.append(f"saída no quadro {s}: o player do Inochi2D só entende até {length - 2}; repete até o fim")
        return {"leadIn": lead_in, "leadOut": lead_out, "perdas": perdas, "exato": not perdas}


# ---------------------------------------------------------------- navegação

def chave_vizinha(trilhas: Trilhas, t: int, sentido: int) -> int | None:
    """Tique da chave anterior (-1) ou próxima (+1) em qualquer trilha visível."""
    melhor = None
    for kind, tr in trilhas.linhas():
        if kind != "trilha":
            continue
        for k in tr.chaves:
            if (k - t) * sentido > 0 and (melhor is None or abs(k - t) < abs(melhor - t)):
                melhor = k
    return melhor


def marcador_vizinho(ms: Marcadores, t: int, sentido: int) -> int | None:
    cands = [m.tique for m in ms.lista if (m.tique - t) * sentido > 0]
    if ms.entrada is not None:
        cands += [x for x in (ms.entrada, ms.saida) if (x - t) * sentido > 0]
    if not cands:
        return None
    return min(cands) if sentido > 0 else max(cands)


def navegar(acao: str, t: int, fps: Fraction, duracao: int, trilhas: Trilhas, ms: Marcadores) -> int:
    """Novo tique do cursor; sem destino, fica onde está."""
    tq = tiques_por_quadro(fps)
    base = prender(t, fps)
    alvo = {"quadro-": base - tq, "quadro+": base + tq, "10-": base - 10 * tq, "10+": base + 10 * tq,
            "inicio": 0, "fim": prender(duracao, fps) if duracao % tq == 0 else duracao // tq * tq}.get(acao)
    if acao in ("chave-", "chave+"):
        alvo = chave_vizinha(trilhas, t, -1 if acao.endswith("-") else 1)
    elif acao in ("marcador-", "marcador+"):
        alvo = marcador_vizinho(ms, t, -1 if acao.endswith("-") else 1)
    if alvo is None:
        return t
    return min(max(0, alvo), duracao)


# atalhos com a linha do tempo em foco (os de quadro ±1, tocar e chave são os globais da B02)
ATALHOS = {
    "Shift+Seta esquerda": "10-", "Shift+Seta direita": "10+",
    "Home": "inicio", "End": "fim",
    "Ctrl+Seta esquerda": "chave-", "Ctrl+Seta direita": "chave+",
    "Alt+Seta esquerda": "marcador-", "Alt+Seta direita": "marcador+",
    "M": "marcar", "Shift+M": "desmarcar", "I": "entrada", "O": "saida",
    "Ctrl+G": "ir_para", "Shift+F": "enquadrar_selecao",
    "Ctrl+=": "aproximar", "Ctrl+-": "afastar",
}
# o F global (ver.enquadrar) faz o mesmo papel aqui: enquadra a animação inteira
REUSO_GLOBAL = {"F": "ver.enquadrar", "Seta esquerda": "animacao.quadro_anterior",
                "Seta direita": "animacao.proximo_quadro", "Espaço": "animacao.tocar"}


def _norm(a: str) -> str:
    a = a.replace("LeftArrow", "Seta esquerda").replace("RightArrow", "Seta direita").replace("Space", "Espaço")
    return "+".join(sorted(p.strip().lower() for p in a.split("+")))


def conflitos_b02() -> list[str]:
    doc = json.loads(MENUS.read_text(encoding="utf-8"))
    globais = {_norm(i["atalho"]): i["id"] for i in doc["itens"] if i.get("atalho") and i["atalho"] != "—"}
    out = [f"{a} ({acao}) briga com {globais[_norm(a)]} da B02" for a, acao in ATALHOS.items() if _norm(a) in globais]
    for a, iid in REUSO_GLOBAL.items():
        if globais.get(_norm(a)) != iid:
            out.append(f"{a} deveria ser {iid} na B02")
    return out


# ---------------------------------------------------------------- conferência

def _exemplo(n_param: int = 40, fps: Fraction = Fraction(60)):
    tq = tiques_por_quadro(fps)
    trs = []
    for p in range(n_param):
        for eixo in ((0, 1) if p % 3 == 0 else (0,)):
            trs.append(Trilha(f"p{p}.{eixo}", f"Param{p}", eixo, chaves=[(p * 7 + k * 30 + eixo) * tq for k in range(20)]))
    return Trilhas(trs)


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    erros += conflitos_b02()

    # tempo: todas as taxas dividem o tique; timecode ida e volta em 2 h, com drop-frame
    for fps in TAXAS:
        tiques_por_quadro(fps)
        for q in list(range(0, 4000, 7)) + list(range(17970, 18020)) + [int(fps * 7200) - 1]:
            tc = timecode(q, fps)
            if ler_tempo(tc, fps) != q:
                erros.append(f"{fps} FPS: quadro {q} → {tc} → {ler_tempo(tc, fps)}")
                break
    if timecode(1800, Fraction(30000, 1001)) != "00:01:00;02":
        erros.append(f"drop-frame: quadro 1800 a 29,97 deveria ser 00:01:00;02, deu {timecode(1800, Fraction(30000, 1001))}")
    if timecode(17982, Fraction(30000, 1001)) != "00:10:00;00":
        erros.append("drop-frame: 10 minutos a 29,97 deveriam ser 17.982 quadros")
    for ruim in ("00:01:00;00", "abc", "00:00:00:60", "00:00:01;05"):
        try:
            ler_tempo(ruim, Fraction(30000, 1001) if ";" in ruim else Fraction(60))
            if ruim != "00:00:01;05":
                erros.append(f"'{ruim}' deveria dar erro")
        except ValueError:
            if ruim == "00:00:01;05":
                erros.append("00:00:01;05 é válido em drop-frame")

    # zoom: entalhes independentes do quadro, ancorado, dentro dos limites, ida e volta
    fps = Fraction(60)
    v = Vista(1200, quadro_para_tique(36000, fps), fps)
    v.zoom(0, 600)
    tpp0, ini0 = v.tpp, v.inicio
    for _ in range(3):
        v.zoom(1, 300)
    if abs(v.tpp - tpp0 * ZOOM_ENTALHE ** -3) > 1e-9 * tpp0:
        erros.append("3 entalhes deveriam dar exatamente 1,25⁻³")
    sob = v.tique(300)
    v.zoom(2, 300)
    if abs(v.tique(300) - sob) > 1e-6 * v.tpp and v.inicio > -0.5 * v.largura * v.tpp:
        erros.append("zoom não ficou ancorado no cursor")
    for _ in range(200):
        v.zoom(1, 0)
    if abs(tiques_por_quadro(fps) / v.tpp - PX_QUADRO_MAX) > 1e-6:
        erros.append("zoom máximo deveria ser 64 px por quadro")
    for _ in range(200):
        v.zoom(-1, 0)
    if v.duracao / v.tpp < 0.25 * v.largura - 1e-6:
        erros.append("zoom mínimo deveria deixar a animação em ≥ ¼ da largura")
    # grade: ≥ 8 px em todo zoom, e no máximo largura/8 linhas
    v = Vista(1200, quadro_para_tique(36000, fps), fps)
    for _ in range(60):
        passo, linhas = v.grade()
        if passo * tiques_por_quadro(fps) / v.tpp < GRADE_MIN_PX - 1e-9 or len(linhas) > v.largura / GRADE_MIN_PX + 2:
            erros.append(f"grade densa demais ({passo} quadros, {len(linhas)} linhas)")
            break
        v.zoom(1, 600)
    # seguir: o cursor sempre fica na tela
    v = Vista(1200, quadro_para_tique(36000, fps), fps)
    for _ in range(12):
        v.zoom(1, 0)
    for q in range(0, 36000, 97):
        v.seguir(quadro_para_tique(q, fps))
        if not 0 <= v.px(quadro_para_tique(q, fps)) < v.largura:
            erros.append(f"cursor no quadro {q} saiu da tela")
            break

    # trilhas: grupos, recolher, ocultar, solo, travar e só o visível
    tr = _exemplo()
    n = len(tr.linhas())
    if n != 26 + 14 * 3:  # 26 parâmetros de 1 trilha + 14 grupos (cabeçalho + X + Y)
        erros.append(f"linhas: {n}")
    tr.recolhidos.add("Param0")
    if len(tr.linhas()) != n - 2:
        erros.append("recolher Param0 deveria tirar 2 linhas")
    tr.trilhas[3].oculta = True
    vis = tr.linhas_visiveis(220.0, 300.0)
    if len(vis) > 300 / 22 + 2 or vis[0][0] != 10:
        erros.append("linhas visíveis erradas")
    tr.trilhas[5].solo = True
    if tr.tocam() != [tr.trilhas[5]]:
        erros.append("solo deveria tocar só a trilha em solo")
    tr.trilhas[5].travada = True
    if Trilhas.pode_editar(tr.trilhas[5]):
        erros.append("trilha travada aceitou edição")
    grande = _exemplo(3000)
    if len(grande.linhas_visiveis(50_000.0, 600.0)) > 600 / 22 + 2:
        erros.append("4.000 trilhas: desenhou mais que a tela")

    # marcadores, faixa e plano para o formato original
    dur = quadro_para_tique(600, fps)
    ms = Marcadores(fps, dur)
    a = ms.adicionar(quadro_para_tique(100, fps) + 1000, "pulo")
    ms.adicionar(quadro_para_tique(40, fps), "")
    if a.tique != quadro_para_tique(100, fps) or [m.tique for m in ms.lista] != sorted(m.tique for m in ms.lista):
        erros.append("marcador não preso ao quadro ou fora de ordem")
    copia = Marcadores.de_json(json.loads(json.dumps(ms.para_json())), fps, dur)
    if copia.para_json() != ms.para_json():
        erros.append("marcadores: ida e volta pelo JSON mudou")
    ms.faixa(quadro_para_tique(30, fps), quadro_para_tique(500, fps))
    p = ms.plano_original(600)
    if (p["leadIn"], p["leadOut"]) != (30, 500) or len(p["perdas"]) != 1:
        erros.append(f"plano original: {p}")
    ms.lista.clear()
    ms.faixa(quadro_para_tique(30, fps), quadro_para_tique(599, fps))
    p = ms.plano_original(600)
    if p["exato"]:
        erros.append("saída no penúltimo quadro deveria ser perda (o player do SDK não entende)")
    ms.faixa(0, dur)
    if ms.plano_original(600) != {"leadIn": -1, "leadOut": 600, "perdas": [], "exato": True}:
        erros.append("faixa inteira deveria sair igual à animação nova do editor")

    # navegação
    tr = _exemplo(4)
    ms = Marcadores(fps, dur)
    ms.adicionar(quadro_para_tique(250, fps), "b")
    tq = tiques_por_quadro(fps)
    casos = [("quadro+", 0, tq), ("quadro-", 0, 0), ("10+", 5 * tq, 15 * tq), ("fim", 0, dur), ("inicio", dur, 0),
             ("chave+", 0, tq), ("chave+", 8 * tq, 14 * tq), ("chave-", 14 * tq, 7 * tq), ("chave+", dur, dur),
             ("marcador+", 0, 250 * tq), ("marcador-", 0, 0), ("quadro+", dur, dur)]
    for acao, t0, esperado in casos:
        r = navegar(acao, t0, fps, dur, tr, ms)
        if r != esperado:
            erros.append(f"navegar {acao} de {t0 // tq}: deu quadro {r / tq:g}, esperado {esperado // tq}")
    tr.trilhas[1].oculta = True  # Param0.Y (chave 1)
    if navegar("chave+", 0, fps, dur, tr, ms) == tq:
        erros.append("chave de trilha oculta não deveria contar na navegação")
    return erros


def main(argv: list[str] | None = None) -> int:
    erros = conferir()
    print(json.dumps({"g01": "ok" if not erros else "falhou", "atalhos": len(ATALHOS),
                      "taxas": [str(f) for f in TAXAS], "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
