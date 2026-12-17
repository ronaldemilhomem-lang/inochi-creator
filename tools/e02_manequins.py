#!/usr/bin/env python3
"""E02 (rascunho): manequins anatômicos próprios (adulto feminino, adulto masculino e chibi), com
medidas ajustáveis, gerados aqui em glTF binário (.glb), sem ativo de terceiros.

- Cada manequim é feito de elipsoides (uma esfera unitária reaproveitada por nós com translação,
  rotação e escala, como a cabeça da P10) e de **marcos** anatômicos: nós sem malha chamados
  `marco:<nome>`, que as guias da E04 e a sobreposição da E05 vão ler.
- As medidas ficam em unidades de "cabeças" (o jeito de desenhista medir), mais a altura total
  em metros. Cada controle tem faixa; valor fora da faixa ou medidas incoerentes (tronco curto
  demais) dão erro, nunca correção calada.
- Cada controle declara o que pode mexer. Os testes mudam um controle de cada vez e conferem
  que o resto do corpo fica exatamente no lugar (L03: sem distorção não intencional).
- O .glb sai com os mesmos bytes a cada execução. O SHA-256 dos três fica registrado em
  `docs/e02/manequins.json` (L02: licença e hashes) e o CI confere.

Eixos como na P10: Y para cima, o personagem olha para +Z, o lado esquerdo dele é +X. Os pés
ficam em y = 0.

Uso: python tools/e02_manequins.py                    (confere hashes, faixas e os .glb)
     python tools/e02_manequins.py --gerar PASTA      (grava os três .glb)
     python tools/e02_manequins.py --registrar        (atualiza os hashes depois de mudar o gerador)
     python tools/e02_manequins.py --previa ARQ.png   (desenho de frente dos três, precisa do Pillow)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
REGISTRO = ROOT / "docs/e02/manequins.json"
VERSAO_MEDIDAS = 1

# controle: (mínimo, máximo, o que pode mexer quando só ele muda)
CONTROLES = {
    "altura_m": (0.3, 2.5, "tudo (escala uniforme)"),
    "altura_cabecas": (2.0, 9.0, "tudo acima dos quadris e a escala"),
    "pernas": (0.6, 4.6, "tronco, quadril e joelhos (cabeça, ombros e pés ficam)"),
    "ombros": (0.8, 3.0, "ombros e braços"),
    "cintura": (0.5, 2.0, "cintura"),
    "quadril": (0.7, 2.4, "quadril e pernas"),
    "bracos": (0.5, 3.6, "braços"),
    "largura_cabeca": (0.6, 1.3, "cabeça e marcos do rosto"),
    "olhos_altura": (0.25, 0.6, "olhos"),
    "olhos_tamanho": (0.5, 2.5, "olhos"),
}
# o que cada controle pode mexer, em nomes de partes e marcos (o resto tem de ficar igual)
MEXE = {
    "pernas": {"partes": {"peito", "cintura", "quadril", "coxa_e", "canela_e", "coxa_d", "canela_d"},
               "marcos": {"umbigo", "quadril_e", "quadril_d", "joelho_e", "joelho_d"}},
    "ombros": {"partes": {"peito", "braco_e", "antebraco_e", "mao_e", "braco_d", "antebraco_d", "mao_d"},
               "marcos": {"ombro_e", "ombro_d", "cotovelo_e", "cotovelo_d", "pulso_e", "pulso_d"}},
    "cintura": {"partes": {"cintura"}, "marcos": set()},
    "quadril": {"partes": {"quadril", "coxa_e", "canela_e", "pe_e", "coxa_d", "canela_d", "pe_d"},
                "marcos": {"quadril_e", "quadril_d", "joelho_e", "joelho_d", "tornozelo_e", "tornozelo_d"}},
    "bracos": {"partes": {"braco_e", "antebraco_e", "mao_e", "braco_d", "antebraco_d", "mao_d"},
               "marcos": {"cotovelo_e", "cotovelo_d", "pulso_e", "pulso_d"}},
    "largura_cabeca": {"partes": {"cabeca", "olho_e", "olho_d"},
                       "marcos": {"olho_e", "olho_d", "orelha_e", "orelha_d", "nariz", "boca"}},
    "olhos_altura": {"partes": {"olho_e", "olho_d"}, "marcos": {"olho_e", "olho_d"}},
    "olhos_tamanho": {"partes": {"olho_e", "olho_d"}, "marcos": set()},
}

PREDEFINICOES = {
    "adulto-feminino": {"altura_m": 1.65, "altura_cabecas": 7.0, "pernas": 3.6, "ombros": 1.6, "cintura": 1.0,
                        "quadril": 1.5, "bracos": 2.6, "largura_cabeca": 0.78, "olhos_altura": 0.45,
                        "olhos_tamanho": 1.0},
    "adulto-masculino": {"altura_m": 1.78, "altura_cabecas": 7.5, "pernas": 3.8, "ombros": 2.0, "cintura": 1.25,
                         "quadril": 1.4, "bracos": 2.8, "largura_cabeca": 0.8, "olhos_altura": 0.45,
                         "olhos_tamanho": 0.9},
    "chibi": {"altura_m": 0.9, "altura_cabecas": 2.5, "pernas": 0.8, "ombros": 1.1, "cintura": 0.9,
              "quadril": 1.0, "bracos": 0.8, "largura_cabeca": 1.1, "olhos_altura": 0.38, "olhos_tamanho": 2.0},
}
TRONCO_MIN = 0.4  # em cabeças
ABERTURA_BRACO = math.radians(20)  # pose A


class MedidasInvalidas(ValueError):
    pass


def validar(medidas: dict) -> dict:
    """Confere chaves, faixas e coerência. Devolve as medidas completas ou levanta erro."""
    erros = []
    desconhecidas = sorted(set(medidas) - set(CONTROLES) - {"versao"})
    if desconhecidas:
        erros.append(f"controle desconhecido: {', '.join(desconhecidas)}")
    if medidas.get("versao", VERSAO_MEDIDAS) != VERSAO_MEDIDAS:
        erros.append(f"versão das medidas {medidas.get('versao')} (esperado {VERSAO_MEDIDAS})")
    for k, (lo, hi, _) in CONTROLES.items():
        v = medidas.get(k)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            erros.append(f"{k}: falta ou não é número")
        elif not lo <= v <= hi:
            erros.append(f"{k}: {v} fora da faixa [{lo}, {hi}]")
    if not erros:
        t = tronco(medidas)
        if t < TRONCO_MIN:
            erros.append(f"medidas incoerentes: sobram {t:.2f} cabeça(s) para o tronco (mínimo {TRONCO_MIN})")
    if erros:
        raise MedidasInvalidas("; ".join(erros))
    return {k: float(medidas[k]) for k in CONTROLES}


def pescoco(m: dict) -> float:
    return 0.3 if m["altura_cabecas"] >= 5 else 0.1


def tronco(m: dict) -> float:
    return m["altura_cabecas"] - 1.0 - pescoco(m) - m["pernas"]


def salvar(m: dict) -> str:
    return json.dumps({"versao": VERSAO_MEDIDAS, **validar(m)}, sort_keys=True, indent=1) + "\n"


def carregar(texto: str) -> dict:
    return validar(json.loads(texto))


# ---------------------------------------------------------------- geometria

def corpo(medidas: dict) -> tuple[dict, dict]:
    """Partes {nome: (centro, raios, ângulo em z)} e marcos {nome: ponto}, em metros."""
    m = validar(medidas)
    H = m["altura_m"] / m["altura_cabecas"]
    topo = m["altura_m"]
    queixo = topo - H
    base_pescoco = queixo - pescoco(m) * H
    quadril_y = m["pernas"] * H
    t = tronco(m) * H
    cx = 0.5 * H * m["largura_cabeca"]
    partes, marcos = {}, {}
    partes["cabeca"] = ((0.0, queixo + H / 2, 0.0), (cx, H / 2, 0.55 * H), 0.0)
    olho_y = queixo + m["olhos_altura"] * H
    r_olho = 0.06 * H * m["olhos_tamanho"]
    for lado, s in (("e", 1), ("d", -1)):
        x = s * 0.42 * cx
        z = na_cabeca(x, olho_y, cx, H, queixo)
        partes[f"olho_{lado}"] = ((x, olho_y, z), (r_olho, r_olho * 1.2, r_olho * 0.4), 0.0)
        marcos[f"olho_{lado}"] = (x, olho_y, z)
        marcos[f"orelha_{lado}"] = (s * cx, queixo + 0.5 * H, 0.0)
    marcos["topo"] = (0.0, topo, 0.0)
    # rosto na superfície da cabeça (as guias da E04 passam por eles)
    for nome, fy in (("queixo", 0.05), ("boca", 0.15), ("nariz", 0.3)):
        y = queixo + fy * H
        marcos[nome] = (0.0, y, na_cabeca(0.0, y, cx, H, queixo))
    partes["pescoco"] = ((0.0, (queixo + base_pescoco) / 2 + 0.05 * H, 0.0),
                         (0.18 * H, max(pescoco(m) * H, 0.1 * H) / 2 + 0.1 * H, 0.18 * H), 0.0)
    # tronco: peito do pescoço até 55% do tronco, cintura no meio, quadril embaixo
    ombro_y = base_pescoco - 0.15 * H
    partes["peito"] = ((0.0, base_pescoco - 0.3 * t, 0.0), (m["ombros"] * H / 2 * 0.72, 0.3 * t, 0.26 * H), 0.0)
    partes["cintura"] = ((0.0, quadril_y + 0.35 * t, 0.0), (m["cintura"] * H / 2, 0.22 * t, 0.22 * H), 0.0)
    partes["quadril"] = ((0.0, quadril_y, 0.0), (m["quadril"] * H / 2, 0.35 * H, 0.27 * H), 0.0)
    marcos["umbigo"] = (0.0, quadril_y + 0.3 * t, 0.24 * H)
    for lado, s in (("e", 1), ("d", -1)):
        # braço em pose A: desce do ombro abrindo ABERTURA_BRACO para fora
        ombro = (s * m["ombros"] * H / 2, ombro_y, 0.0)
        dx, dy = s * math.sin(ABERTURA_BRACO), -math.cos(ABERTURA_BRACO)
        ang = math.atan2(dy, dx)
        L = m["bracos"] * H
        cot = (ombro[0] + dx * 0.47 * L, ombro[1] + dy * 0.47 * L, 0.0)
        pul = (ombro[0] + dx * L, ombro[1] + dy * L, 0.0)
        r = 0.12 * H
        partes[f"braco_{lado}"] = (_meio(ombro, cot), (0.47 * L / 2, r, r), ang)
        partes[f"antebraco_{lado}"] = (_meio(cot, pul), (0.53 * L / 2, r * 0.85, r * 0.85), ang)
        partes[f"mao_{lado}"] = ((pul[0] + dx * 0.1 * H, pul[1] + dy * 0.1 * H, 0.0), (0.1 * H, 0.08 * H, 0.05 * H), ang)
        marcos[f"ombro_{lado}"], marcos[f"cotovelo_{lado}"], marcos[f"pulso_{lado}"] = ombro, cot, pul
        # perna reta do quadril ao chão
        q = (s * m["quadril"] * H / 4, quadril_y, 0.0)
        tor = (q[0], 0.06 * H, 0.0)
        joe = (q[0], (q[1] + tor[1]) / 2, 0.0)
        rp = m["quadril"] * H / 8
        partes[f"coxa_{lado}"] = (_meio(q, joe), ((q[1] - joe[1]) / 2, rp, rp), -math.pi / 2)
        partes[f"canela_{lado}"] = (_meio(joe, tor), ((joe[1] - tor[1]) / 2, rp * 0.75, rp * 0.75), -math.pi / 2)
        partes[f"pe_{lado}"] = ((q[0], 0.04 * H, 0.1 * H), (rp * 0.7, 0.04 * H, 0.2 * H), 0.0)
        marcos[f"quadril_{lado}"], marcos[f"joelho_{lado}"], marcos[f"tornozelo_{lado}"] = q, joe, tor
    return partes, marcos


def na_cabeca(x: float, y: float, cx: float, H: float, queixo: float) -> float:
    """z da frente da cabeça (elipsoide de semi-eixos cx, H/2 e 0.55 H) no ponto (x, y)."""
    return 0.55 * H * math.sqrt(max(0.0, 1 - (x / cx) ** 2 - ((y - queixo - H / 2) / (H / 2)) ** 2))


def _meio(a, b):
    return tuple((x + y) / 2 for x, y in zip(a, b))


# ---------------------------------------------------------------- glTF binário

def _esfera(fatias=16, aneis=10):
    pos, idx = [], []
    for i in range(aneis + 1):
        te = math.pi * i / aneis
        for j in range(fatias + 1):
            fi = 2 * math.pi * j / fatias
            pos.append((math.sin(te) * math.cos(fi), math.cos(te), math.sin(te) * math.sin(fi)))
    for i in range(aneis):
        for j in range(fatias):
            a = i * (fatias + 1) + j
            b = a + fatias + 1
            idx += [a, a + 1, b, a + 1, b + 1, b]
    return pos, idx


def _r(x: float) -> float:
    # arredonda para os bytes não dependerem do último bit das contas
    return round(x, 6)


def glb(nome: str, medidas: dict) -> bytes:
    m = validar(medidas)
    partes, marcos = corpo(m)
    pos, idx = _esfera()
    vbin = b"".join(struct.pack("<3f", *p) for p in pos)
    ibin = b"".join(struct.pack("<H", i) for i in idx)
    pad = b"\0" * ((4 - len(vbin) % 4) % 4)
    bin_ = vbin + pad + ibin
    bin_ += b"\0" * ((4 - len(bin_) % 4) % 4)
    nodes = []
    for p in sorted(partes):
        c, r, ang = partes[p]
        nodes.append({"name": p, "mesh": 1 if p.startswith("olho") else 0,
                      "translation": [_r(v) for v in c], "scale": [_r(v) for v in r],
                      "rotation": [0.0, 0.0, _r(math.sin(ang / 2)), _r(math.cos(ang / 2))]})
    for k in sorted(marcos):
        nodes.append({"name": "marco:" + k, "translation": [_r(v) for v in marcos[k]]})
    nodes.append({"name": nome, "children": list(range(len(nodes)))})
    doc = {
        "asset": {"version": "2.0", "generator": "InochiVTuber E02 (tools/e02_manequins.py)",
                  "copyright": "InochiVTuber, BSD-2-Clause; gerado, sem ativo de terceiros"},
        "scene": 0, "scenes": [{"nodes": [len(nodes) - 1]}], "nodes": nodes,
        "meshes": [{"name": "esfera-pele", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]},
                   {"name": "esfera-olho", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 1}]}],
        "materials": [{"name": "pele", "pbrMetallicRoughness": {"baseColorFactor": [0.8, 0.68, 0.6, 1.0],
                                                                "metallicFactor": 0.0, "roughnessFactor": 0.9}},
                      {"name": "olho", "pbrMetallicRoughness": {"baseColorFactor": [0.15, 0.2, 0.35, 1.0],
                                                                "metallicFactor": 0.0, "roughnessFactor": 0.5}}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": [-1.0, -1.0, -1.0], "max": [1.0, 1.0, 1.0]},
            {"bufferView": 1, "componentType": 5123, "count": len(idx), "type": "SCALAR"}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(vbin), "target": 34962},
                        {"buffer": 0, "byteOffset": len(vbin) + len(pad), "byteLength": len(ibin), "target": 34963}],
        "buffers": [{"byteLength": len(bin_)}],
        "extras": {"ivt": {"manequim": nome, "medidas": {"versao": VERSAO_MEDIDAS, **m}}},
    }
    js = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(bin_)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js
            + struct.pack("<I4s", len(bin_), b"BIN\0") + bin_)


def ler_glb(dados: bytes) -> dict:
    """Leitura conferida: cabeçalho, pedaços, acessores dentro das views, índices válidos,
    nós e cena consistentes. Levanta ValueError no primeiro problema."""
    if len(dados) < 20:
        raise ValueError("curto demais")
    magia, versao, total = struct.unpack_from("<4sII", dados, 0)
    if magia != b"glTF" or versao != 2 or total != len(dados):
        raise ValueError("cabeçalho inválido")
    n_js, tipo = struct.unpack_from("<I4s", dados, 12)
    if tipo != b"JSON" or 20 + n_js > len(dados):
        raise ValueError("pedaço JSON inválido")
    doc = json.loads(dados[20:20 + n_js].decode("utf-8"))
    off = 20 + n_js
    n_bin, tipo = struct.unpack_from("<I4s", dados, off)
    if tipo != b"BIN\0" or off + 8 + n_bin != len(dados) or doc["buffers"][0]["byteLength"] != n_bin:
        raise ValueError("pedaço BIN inválido")
    bin_ = dados[off + 8:]
    tam = {5126: 4, 5123: 2, 5125: 4}
    comps = {"SCALAR": 1, "VEC3": 3}
    for k, a in enumerate(doc["accessors"]):
        v = doc["bufferViews"][a["bufferView"]]
        if v["byteOffset"] + v["byteLength"] > n_bin:
            raise ValueError(f"view {a['bufferView']} passa do BIN")
        if a["count"] * tam[a["componentType"]] * comps[a["type"]] > v["byteLength"]:
            raise ValueError(f"acessor {k} passa da view")
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            n = doc["accessors"][p["attributes"]["POSITION"]]["count"]
            a = doc["accessors"][p["indices"]]
            v = doc["bufferViews"][a["bufferView"]]
            ids = struct.unpack_from(f"<{a['count']}H", bin_, v["byteOffset"])
            if max(ids) >= n or a["count"] % 3:
                raise ValueError("índice fora dos vértices ou não múltiplo de 3")
    vistos = set()
    for nd in doc["nodes"]:
        if "mesh" in nd and not 0 <= nd["mesh"] < len(doc["meshes"]):
            raise ValueError(f"nó {nd['name']} com malha inexistente")
        for c in nd.get("children", []):
            if c in vistos or not 0 <= c < len(doc["nodes"]):
                raise ValueError("filho repetido ou inexistente")
            vistos.add(c)
    return doc


def marcos_do_glb(doc: dict) -> dict:
    return {n["name"][6:]: tuple(n["translation"]) for n in doc["nodes"] if n["name"].startswith("marco:")}


# ---------------------------------------------------------------- registro e conferência

def hashes() -> dict:
    return {n: hashlib.sha256(glb(n, m)).hexdigest() for n, m in PREDEFINICOES.items()}


def conferir() -> list[str]:
    erros = []
    reg = json.loads(REGISTRO.read_text(encoding="utf-8"))
    atuais = hashes()
    for n, h in atuais.items():
        item = reg["manequins"].get(n)
        if item is None:
            erros.append(f"{n}: não registrado")
            continue
        if item["sha256"] != h:
            erros.append(f"{n}: SHA-256 mudou ({h[:12]}…); rode --registrar se a mudança foi de propósito")
        if item.get("licenca") != "BSD-2-Clause" or not item.get("fonte"):
            erros.append(f"{n}: sem licença ou fonte editável registrada")
        if item.get("medidas") != {"versao": VERSAO_MEDIDAS, **validar(PREDEFINICOES[n])}:
            erros.append(f"{n}: medidas registradas diferentes do gerador")
        doc = ler_glb(glb(n, PREDEFINICOES[n]))
        faltam = set(reg["marcos_obrigatorios"]) - set(marcos_do_glb(doc))
        if faltam:
            erros.append(f"{n}: faltam marcos {sorted(faltam)}")
    return erros


def registrar() -> None:
    reg = json.loads(REGISTRO.read_text(encoding="utf-8"))
    for n, h in hashes().items():
        item = reg["manequins"].setdefault(n, {})
        item.update({"sha256": h, "licenca": "BSD-2-Clause", "fonte": "tools/e02_manequins.py",
                     "medidas": {"versao": VERSAO_MEDIDAS, **validar(PREDEFINICOES[n])},
                     "bytes": len(glb(n, PREDEFINICOES[n]))})
    REGISTRO.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def previa(destino: Path) -> None:
    """Desenho de frente, só para olhar (projeção ortográfica das elipses e marcos em vermelho)."""
    from PIL import Image, ImageDraw
    W, A, S = 1500, 1000, 520
    img = Image.new("RGB", (W, A), (245, 245, 245))
    d = ImageDraw.Draw(img)
    base = A - 80
    for i, (n, md) in enumerate(PREDEFINICOES.items()):
        cx = 250 + i * 500
        partes, marcos = corpo(md)
        for nome in sorted(partes, key=lambda x: (x.startswith("olho"), x)):
            (x, y, _), (rx, ry, _), a = partes[nome]
            pts = []
            for k in range(48):
                t = 2 * math.pi * k / 48
                px, py = rx * math.cos(t), ry * math.sin(t)
                # câmera de frente (em +Z): +X, o lado esquerdo do personagem, fica à direita da tela
                pts.append((cx + (x + px * math.cos(a) - py * math.sin(a)) * S,
                            base - (y + px * math.sin(a) + py * math.cos(a)) * S))
            d.polygon(pts, fill=(40, 50, 90) if nome.startswith("olho") else (205, 175, 155), outline=(120, 90, 80))
        for x, y, _ in marcos.values():
            d.ellipse((cx + x * S - 4, base - y * S - 4, cx + x * S + 4, base - y * S + 4), fill=(220, 30, 30))
        d.text((cx - 70, base + 20), f"{n} ({md['altura_m']} m, {md['altura_cabecas']} cabecas)", fill=(0, 0, 0))
    d.line((0, base, W, base), fill=(150, 150, 150))
    img.save(destino)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--gerar"]:
        pasta = Path(args[1])
        pasta.mkdir(parents=True, exist_ok=True)
        for n, m in PREDEFINICOES.items():
            (pasta / f"{n}.glb").write_bytes(glb(n, m))
        return 0
    if args[:1] == ["--previa"]:
        previa(Path(args[1]))
        return 0
    if args[:1] == ["--registrar"]:
        registrar()
        return 0
    erros = conferir()
    print(json.dumps({"e02": "ok" if not erros else "falhou", "erros": erros, "sha256": hashes()}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
