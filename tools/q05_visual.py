#!/usr/bin/env python3
"""Q05: testes visuais com capturas de referência e tolerância documentada.

Cada cena é um modelo numa pose (neutra, os 2 primeiros parâmetros no mínimo e no máximo, e os
dois no máximo juntos), desenhada pelo editor do fork no build de automação (`capturar` =
`inDumpViewport`, só a cena do Inochi2D, com alfa, sem a interface) com o Mesa, janela 960x720,
as mesmas configurações e o arranjo de painéis do upstream (docs/q04/visual.json). As referências ficam em docs/q05/referencias/<cena>.png, listadas em
docs/q05/referencias.json com o SHA-256 dos pixels.

Subcomandos:

`rodar`      (Windows/CI) Desenha todas as cenas duas vezes, em dois processos. Mede o ruído do
             próprio build (rodada 1 x rodada 2) e compara a rodada 1 com a referência pela
             tolerância da cena (docs/q05/tolerancias.json). Reprova cena fora da tolerância,
             cena sem referência e referência sem cena. Grava as imagens da rodada 1 e, nas
             reprovadas, o mapa da diferença.
`registrar`  Copia as imagens de uma rodada aprovada pela revisão humana para docs/q05/referencias/
             e atualiza o manifesto, com a origem (rodada do CI).
`conferir`   (qualquer sistema) Confere o manifesto contra as imagens e as regras das tolerâncias.

Tolerância: a padrão é a M13 (>= 99% dos pixels com diferença <= 4/255 em cada canal, SSIM >= 0,98).
Uma cena pode ter máscara (retângulos ignorados), tolerância mais frouxa ou o modo "geometrico"
(sobreposição do alfa e deslocamento do centro, para diferenças intencionais de desenho), mas só
com motivo, origem e data registrados: mudar tolerância não pode servir para esconder defeito.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

DOC = ROOT / "docs/q05"
TOLERANCIAS = DOC / "tolerancias.json"
REFERENCIAS = DOC / "referencias.json"
PASTA_REF = DOC / "referencias"
LARGURA, ALTURA = 960, 720
PARAMETROS_POR_MODELO = 2
ESPERA_ABRIR = 60
ESPERA_POSE = 30
M13 = {"limite_por_canal": 4, "fracao_pixels": 0.99, "ssim": 0.98}
CAMPOS_REGISTRO = ("motivo", "origem", "data")
MODOS = ("pixels", "geometrico")


def sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


# ----------------------------------------------------------------------------------------- PNG

def png_escrever(caminho: Path, rgba: bytes, largura: int, altura: int) -> None:
    """PNG RGBA de 8 bits, sem entrelaçamento, filtro 0 em toda linha (só stdlib)."""
    if len(rgba) != largura * altura * 4:
        raise ValueError("tamanho de RGBA não bate com largura x altura")
    linha = largura * 4
    cru = b"".join(b"\x00" + rgba[y * linha:(y + 1) * linha] for y in range(altura))

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 6, 0, 0, 0)
    caminho.write_bytes(b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", ihdr) + bloco(b"IDAT", zlib.compress(cru, 9))
                        + bloco(b"IEND", b""))


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def png_ler(caminho: Path) -> tuple[int, int, bytes]:
    """Lê PNG RGBA de 8 bits sem entrelaçamento (qualquer filtro). Devolve (largura, altura, rgba)."""
    dados = caminho.read_bytes()
    if dados[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{caminho.name}: não é PNG")
    pos, idat, ihdr = 8, [], None
    while pos < len(dados):
        n, tipo = struct.unpack(">I4s", dados[pos:pos + 8])
        corpo = dados[pos + 8:pos + 8 + n]
        if tipo == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", corpo)
        elif tipo == b"IDAT":
            idat.append(corpo)
        elif tipo == b"IEND":
            break
        pos += 12 + n
    if ihdr is None:
        raise ValueError(f"{caminho.name}: sem IHDR")
    largura, altura, bits, cor, _, _, entrelacado = ihdr
    if (bits, cor, entrelacado) != (8, 6, 0):
        raise ValueError(f"{caminho.name}: só RGBA de 8 bits sem entrelaçamento")
    cru = zlib.decompress(b"".join(idat))
    linha = largura * 4
    saida = bytearray(linha * altura)
    anterior = bytearray(linha)
    for y in range(altura):
        filtro = cru[y * (linha + 1)]
        atual = bytearray(cru[y * (linha + 1) + 1:(y + 1) * (linha + 1)])
        if filtro == 1:
            for i in range(4, linha):
                atual[i] = (atual[i] + atual[i - 4]) & 0xFF
        elif filtro == 2:
            for i in range(linha):
                atual[i] = (atual[i] + anterior[i]) & 0xFF
        elif filtro == 3:
            for i in range(linha):
                atual[i] = (atual[i] + (((atual[i - 4] if i >= 4 else 0) + anterior[i]) >> 1)) & 0xFF
        elif filtro == 4:
            for i in range(linha):
                atual[i] = (atual[i] + _paeth(atual[i - 4] if i >= 4 else 0, anterior[i],
                                              anterior[i - 4] if i >= 4 else 0)) & 0xFF
        elif filtro != 0:
            raise ValueError(f"{caminho.name}: filtro PNG {filtro} inválido")
        saida[y * linha:(y + 1) * linha] = atual
        anterior = atual
    return largura, altura, bytes(saida)


# ------------------------------------------------------------------------------------ comparação

def aplicar_mascaras(ref: bytes, atual: bytes, largura: int, altura: int, retangulos: list) -> bytes:
    """Copia os pixels da referência para a captura dentro dos retângulos [x, y, l, a]."""
    if not retangulos:
        return atual
    saida = bytearray(atual)
    for x, y, l, a in retangulos:
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(largura, int(x) + int(l)), min(altura, int(y) + int(a))
        for yy in range(y0, y1):
            i, j = (yy * largura + x0) * 4, (yy * largura + x1) * 4
            saida[i:j] = ref[i:j]
    return bytes(saida)


def _numpy():
    try:
        import numpy
        return numpy
    except ImportError:
        return None


def pixels_e_ssim(a: bytes, b: bytes, largura: int, altura: int, limite: int, bloco: int = 8) -> tuple[float, float]:
    """Fração de pixels com diferença <= limite em todos os canais e SSIM médio da luminância em
    blocos bloco x bloco sem sobreposição (a mesma conta de a06_roundtrip.compare_rgba)."""
    np = _numpy()
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    if np is not None:
        x = np.frombuffer(a, dtype=np.uint8).reshape(altura, largura, 4).astype(np.int16)
        y = np.frombuffer(b, dtype=np.uint8).reshape(altura, largura, 4).astype(np.int16)
        fracao = float((np.abs(x - y) <= limite).all(axis=2).mean())
        pesos = np.array([0.299, 0.587, 0.114])
        hb, lb = altura // bloco, largura // bloco
        if hb == 0 or lb == 0:
            return fracao, 1.0
        ya = (x[:hb * bloco, :lb * bloco, :3] @ pesos).reshape(hb, bloco, lb, bloco).transpose(0, 2, 1, 3).reshape(hb, lb, -1)
        yb = (y[:hb * bloco, :lb * bloco, :3] @ pesos).reshape(hb, bloco, lb, bloco).transpose(0, 2, 1, 3).reshape(hb, lb, -1)
        mx, my = ya.mean(axis=2), yb.mean(axis=2)
        vx, vy = ya.var(axis=2, ddof=1), yb.var(axis=2, ddof=1)
        cov = ((ya - mx[..., None]) * (yb - my[..., None])).sum(axis=2) / (bloco * bloco - 1)
        s = ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2))
        return fracao, float(s.mean())
    dentro = sum(1 for p in range(0, len(a), 4) if all(abs(a[p + c] - b[p + c]) <= limite for c in range(4)))
    ya = [0.299 * a[i] + 0.587 * a[i + 1] + 0.114 * a[i + 2] for i in range(0, len(a), 4)]
    yb = [0.299 * b[i] + 0.587 * b[i + 1] + 0.114 * b[i + 2] for i in range(0, len(b), 4)]
    valores = []
    for by in range(0, altura - bloco + 1, bloco):
        for bx in range(0, largura - bloco + 1, bloco):
            xs = [ya[(by + j) * largura + bx + i] for j in range(bloco) for i in range(bloco)]
            ys = [yb[(by + j) * largura + bx + i] for j in range(bloco) for i in range(bloco)]
            n = len(xs)
            mx, my = sum(xs) / n, sum(ys) / n
            vx = sum((v - mx) ** 2 for v in xs) / (n - 1)
            vy = sum((v - my) ** 2 for v in ys) / (n - 1)
            cov = sum((p - mx) * (q - my) for p, q in zip(xs, ys)) / (n - 1)
            valores.append(((2 * mx * my + c1) * (2 * cov + c2)) / ((mx * mx + my * my + c1) * (vx + vy + c2)))
    return dentro / (largura * altura), (sum(valores) / len(valores) if valores else 1.0)


def geometria(a: bytes, b: bytes, largura: int, altura: int) -> dict:
    """Silhueta pelo alfa (> 0): sobreposição (IoU), caixa e deslocamento do centro em pixels."""
    def silhueta(d: bytes) -> tuple[set, tuple | None, tuple | None]:
        pontos = {p // 4 for p in range(3, len(d), 4) if d[p] > 0}
        if not pontos:
            return pontos, None, None
        xs = [i % largura for i in pontos]
        ys = [i // largura for i in pontos]
        return pontos, (min(xs), min(ys), max(xs), max(ys)), (sum(xs) / len(xs), sum(ys) / len(ys))

    np = _numpy()
    if np is not None:
        def silhueta_np(d: bytes):
            m = np.frombuffer(d, dtype=np.uint8).reshape(altura, largura, 4)[:, :, 3] > 0
            if not m.any():
                return m, None, None
            ys, xs = np.nonzero(m)
            return m, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), (float(xs.mean()), float(ys.mean()))
        ma, ca, ka = silhueta_np(a)
        mb, cb, kb = silhueta_np(b)
        uniao = int((ma | mb).sum())
        iou = float((ma & mb).sum()) / uniao if uniao else 1.0
    else:
        ma, ca, ka = silhueta(a)
        mb, cb, kb = silhueta(b)
        uniao = len(ma | mb)
        iou = len(ma & mb) / uniao if uniao else 1.0
    desloc = None if ka is None or kb is None else round(((ka[0] - kb[0]) ** 2 + (ka[1] - kb[1]) ** 2) ** 0.5, 3)
    return {"iou_alfa": round(iou, 6), "caixa_ref": ca, "caixa_atual": cb, "deslocamento_centro_px": desloc}


def tolerancia_da_cena(cena: str, tol: dict) -> dict:
    t = dict(M13, modo="pixels", mascaras=[])
    t.update({k: v for k, v in tol.get("padrao", {}).items() if k in M13})
    t.update(tol.get("cenas", {}).get(cena, {}))
    return t


def validar_tolerancias(tol: dict) -> list[str]:
    """Regras: a padrão é a M13; cada exceção diz o motivo, a origem e a data; nada mais frouxo
    que o piso; o modo geométrico tem os seus limites."""
    problemas = []
    padrao = tol.get("padrao", {})
    for k, v in M13.items():
        if padrao.get(k) != v:
            problemas.append(f"padrao.{k} = {padrao.get(k)!r}, tem de ser a M13 ({v})")
    piso = tol.get("piso", {})
    for cena, t in tol.get("cenas", {}).items():
        faltam = [c for c in CAMPOS_REGISTRO if not str(t.get(c, "")).strip()]
        if faltam:
            problemas.append(f"{cena}: exceção sem {', '.join(faltam)}")
        desconhecidas = set(t) - set(M13) - set(CAMPOS_REGISTRO) - {"modo", "mascaras", "iou_alfa", "deslocamento_centro_px"}
        if desconhecidas:
            problemas.append(f"{cena}: chaves desconhecidas {sorted(desconhecidas)}")
        if t.get("modo", "pixels") not in MODOS:
            problemas.append(f"{cena}: modo {t.get('modo')!r} inválido")
        if t.get("modo") == "geometrico" and ("iou_alfa" not in t or "deslocamento_centro_px" not in t):
            problemas.append(f"{cena}: modo geométrico sem iou_alfa e deslocamento_centro_px")
        if "limite_por_canal" in t and t["limite_por_canal"] > piso.get("limite_por_canal", 16):
            problemas.append(f"{cena}: limite_por_canal acima do piso")
        if "fracao_pixels" in t and t["fracao_pixels"] < piso.get("fracao_pixels", 0.95):
            problemas.append(f"{cena}: fracao_pixels abaixo do piso")
        if "ssim" in t and t["ssim"] < piso.get("ssim", 0.95):
            problemas.append(f"{cena}: ssim abaixo do piso")
        if "iou_alfa" in t and t["iou_alfa"] < piso.get("iou_alfa", 0.95):
            problemas.append(f"{cena}: iou_alfa abaixo do piso")
        area = sum(int(r[2]) * int(r[3]) for r in t.get("mascaras", []))
        if area > piso.get("fracao_mascarada", 0.05) * LARGURA * ALTURA:
            problemas.append(f"{cena}: máscara cobre mais que o piso permite")
    return problemas


def avaliar(ref: bytes, atual: bytes, largura: int, altura: int, t: dict) -> dict:
    atual_m = aplicar_mascaras(ref, atual, largura, altura, t.get("mascaras", []))
    fracao, ssim = pixels_e_ssim(ref, atual_m, largura, altura, int(t["limite_por_canal"]))
    geo = geometria(ref, atual_m, largura, altura)
    visivel = any(atual[p] > 0 for p in range(3, len(atual), 4))
    r = {"modo": t.get("modo", "pixels"), "identico": ref == atual, "pixels_dentro": round(fracao, 6),
         "ssim_blocos_8": round(ssim, 6), "visivel": visivel, **geo}
    if r["modo"] == "geometrico":
        r["aprovado"] = (visivel and geo["iou_alfa"] >= t["iou_alfa"] and geo["deslocamento_centro_px"] is not None
                         and geo["deslocamento_centro_px"] <= t["deslocamento_centro_px"])
    else:
        r["aprovado"] = visivel and fracao >= t["fracao_pixels"] and ssim >= t["ssim"]
    return r


def mapa_diferenca(ref: bytes, atual: bytes, limite: int) -> bytes:
    """Cinza escuro onde bate; vermelho onde passa do limite."""
    saida = bytearray(len(ref))
    for p in range(0, len(ref), 4):
        if all(abs(ref[p + c] - atual[p + c]) <= limite for c in range(4)):
            v = (ref[p] + ref[p + 1] + ref[p + 2]) // 12
            saida[p:p + 4] = bytes((v, v, v, 255))
        else:
            saida[p:p + 4] = b"\xff\x00\x00\xff"
    return bytes(saida)


# ------------------------------------------------------------------------------- manifesto

def carregar(caminho: Path, padrao: dict) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.is_file() else padrao


def conferir(manifesto: dict, pasta: Path, tol: dict) -> list[str]:
    problemas = validar_tolerancias(tol)
    cenas = manifesto.get("cenas", {})
    for cena, info in cenas.items():
        png = pasta / f"{cena}.png"
        if not png.is_file():
            problemas.append(f"{cena}: referência sem imagem")
            continue
        l, a, rgba = png_ler(png)
        if (l, a) != (info.get("largura"), info.get("altura")):
            problemas.append(f"{cena}: tamanho {l}x{a} diferente do manifesto")
        if sha256(rgba) != info.get("sha256_rgba"):
            problemas.append(f"{cena}: pixels diferentes do manifesto (imagem trocada sem registrar)")
        if not info.get("origem"):
            problemas.append(f"{cena}: sem origem")
    for png in sorted(pasta.glob("*.png")) if pasta.is_dir() else []:
        if png.stem not in cenas:
            problemas.append(f"{png.name}: imagem fora do manifesto")
    for cena in tol.get("cenas", {}):
        if cena not in cenas:
            problemas.append(f"{cena}: tolerância para cena que não existe")
    return problemas


# ------------------------------------------------------------------------------------- cenas

def cenas_do_modelo(modelo: Path) -> list[dict]:
    import a06_roundtrip as rt
    poses = rt.poses(rt.puppet_json(modelo).get("param") or [], PARAMETROS_POR_MODELO)
    return [{"cena": f"{modelo.stem}--{i:02d}", "modelo": modelo.name, "pose": p["pose"], "valores": p["valores"]}
            for i, p in enumerate(poses)]


def passos(modelo: Path, cenas: list[dict], pasta: Path) -> list[dict]:
    lista = [{"acao": "abrir", "arquivo": str(modelo)}, {"acao": "esperar", "quadros": ESPERA_ABRIR}]
    for c in cenas:
        lista += [{"acao": "parametro", "nome": n, "valor": v} for n, v in c["valores"].items()]
        lista += [{"acao": "esperar", "quadros": ESPERA_POSE},
                  {"acao": "capturar", "arquivo": str(pasta / f"{c['cena']}.rgba")}]
        lista += [{"acao": "parametro", "nome": n, "valor": "neutro"} for n in c["valores"]]
    return lista


def configuracoes() -> dict:
    import a06_open_models as opener
    import q04_regressao as q04
    return dict(opener.SETTINGS, WinW=LARGURA, WinH=ALTURA, WinMax=False, **q04.arranjo()[0])


def rodar(a: argparse.Namespace) -> dict:
    import a06_open_models as opener
    import a06_roundtrip as rt
    import q04_regressao as q04
    tol = carregar(TOLERANCIAS, {})
    manifesto = carregar(REFERENCIAS, {"cenas": {}})
    work = Path(tempfile.mkdtemp(prefix="ivt-q05-"))
    app_info = opener.prepare_app(a.out_dir, work, a.mesa, a.exe)
    app = work / "app"
    imagens = a.imagens
    imagens.mkdir(parents=True, exist_ok=True)
    rel = {"etapa": "Q05", "janela": [LARGURA, ALTURA], "espera_quadros": {"abrir": ESPERA_ABRIR, "pose": ESPERA_POSE},
           "app": app_info, "cenas": {}, "problemas": [], "tolerancias": validar_tolerancias(tol)}
    rel["problemas"] += [f"tolerancias: {p}" for p in rel["tolerancias"]]
    feitas = set()
    for modelo in a.modelo:
        cenas = cenas_do_modelo(modelo)
        rodadas = []
        for n in (1, 2):
            pasta = work / f"{modelo.stem}-r{n}"
            pasta.mkdir()
            run = rt.run_script(app, a.exe, work / f"proc-{modelo.stem}-r{n}", passos(modelo.resolve(), cenas, pasta),
                                a.timeout, False, settings=configuracoes(), layout=q04.arranjo()[1])
            ruins = [s.get("nome") for s in run["passos"] if s["acao"] == "parametro" and not s.get("ok")]
            if run["timeout"] or run["exit_code"] != 0 or not run["concluido"] or run["crashdumps"] or ruins:
                rel["problemas"].append(f"{modelo.name} rodada {n}: saída {run['exit_code']}, timeout {run['timeout']}, "
                                        f"concluído {run['concluido']}, quedas {run['crashdumps']}, parâmetros ruins {ruins}")
            caps = {s["arquivo"]: s for s in run["passos"] if s["acao"] == "capturar" and s.get("ok")}
            rodadas.append((pasta, caps))
        for c in cenas:
            cena = c["cena"]
            feitas.add(cena)
            linha = dict(c)
            arquivos = [p / f"{cena}.rgba" for p, _ in rodadas]
            info = rodadas[0][1].get(str(arquivos[0]))
            if not info or not all(f.is_file() for f in arquivos):
                linha["aprovado"] = False
                linha["motivo"] = "captura faltando"
                rel["cenas"][cena] = linha
                continue
            l, h = info["largura"], info["altura"]
            r1, r2 = arquivos[0].read_bytes(), arquivos[1].read_bytes()
            linha.update(largura=l, altura=h, sha256_rgba=sha256(r1))
            png_escrever(imagens / f"{cena}.png", r1, l, h)
            f, s = pixels_e_ssim(r1, r2, l, h, M13["limite_por_canal"])
            linha["ruido_proprio"] = {"identico": r1 == r2, "pixels_dentro": round(f, 6), "ssim_blocos_8": round(s, 6)}
            ref_info = manifesto["cenas"].get(cena)
            if ref_info is None:
                linha["aprovado"] = False
                linha["motivo"] = "sem referência registrada"
            else:
                rl, rh, ref = png_ler(PASTA_REF / f"{cena}.png")
                if (rl, rh) != (l, h):
                    linha.update(aprovado=False, motivo=f"tamanho {l}x{h}, referência {rl}x{rh}")
                else:
                    t = tolerancia_da_cena(cena, tol)
                    linha["tolerancia"] = {k: t[k] for k in ("modo", "limite_por_canal", "fracao_pixels", "ssim")}
                    linha["contra_referencia"] = avaliar(ref, r1, l, h, t)
                    linha["aprovado"] = linha["contra_referencia"]["aprovado"]
                    if not linha["contra_referencia"]["identico"]:
                        png_escrever(imagens / f"{cena}-diferenca.png", mapa_diferenca(ref, r1, int(t["limite_por_canal"])), l, h)
            rel["cenas"][cena] = linha
            print(json.dumps({"cena": cena, "pose": c["pose"], "aprovado": linha["aprovado"],
                              "motivo": linha.get("motivo"), "ruido_identico": linha["ruido_proprio"]["identico"],
                              **{k: linha.get("contra_referencia", {}).get(k) for k in ("identico", "pixels_dentro", "ssim_blocos_8")}},
                             ensure_ascii=False), flush=True)
    sobrando = sorted(set(manifesto["cenas"]) - feitas)
    if sobrando:
        rel["problemas"].append(f"referências sem cena nesta rodada: {sobrando}")
    rel["resumo"] = {"cenas": len(rel["cenas"]), "aprovadas": sum(1 for c in rel["cenas"].values() if c["aprovado"]),
                     "sem_referencia": sum(1 for c in rel["cenas"].values() if c.get("motivo") == "sem referência registrada"),
                     "ruido_identico": sum(1 for c in rel["cenas"].values() if c.get("ruido_proprio", {}).get("identico"))}
    # A M13 deixa passar até 1% dos pixels: uma parte pequena que mudou de lugar pode caber nisso
    # (assimetrico-400 com Teste_X no máximo dá 99,09% contra a pose neutra). Como o build repete a
    # imagem bit a bit no Mesa, toda cena aprovada mas não idêntica vira aviso para revisão humana.
    rel["avisos"] = sorted(c for c, v in rel["cenas"].items()
                           if v["aprovado"] and not v.get("contra_referencia", {}).get("identico", True))
    rel["resumo"]["aprovadas_mas_diferentes"] = len(rel["avisos"])
    for c in rel["avisos"]:
        print(f"::warning title=Q05 {c}::aprovada pela M13, mas diferente da referência; revisar o mapa da diferença", flush=True)
    rel["aprovado"] = bool(rel["cenas"]) and not rel["problemas"] and all(c["aprovado"] for c in rel["cenas"].values())
    if a.keep:
        shutil.copytree(work, a.keep, dirs_exist_ok=True, ignore=shutil.ignore_patterns("app", "*.rgba"))
    return rel


def registrar(a: argparse.Namespace) -> dict:
    """Copia as imagens revisadas de um relatório de `rodar` para as referências."""
    rel = json.loads(a.relatorio.read_text(encoding="utf-8"))
    manifesto = carregar(REFERENCIAS, {"cenas": {}})
    manifesto.setdefault("condicoes", {
        "janela": rel["janela"], "espera_quadros": rel["espera_quadros"],
        "gl": rel["app"].get("gl_backend"), "mesa_sha256": rel["app"].get("mesa_sha256"),
        "configuracoes": configuracoes(), "captura": "build de automação, ação capturar (inDumpViewport)"})
    PASTA_REF.mkdir(parents=True, exist_ok=True)
    trocadas = []
    for cena, c in rel["cenas"].items():
        if a.cena and cena not in a.cena:
            continue
        png = a.imagens / f"{cena}.png"
        l, h, rgba = png_ler(png)
        if sha256(rgba) != c["sha256_rgba"]:
            raise SystemExit(f"{cena}: imagem não bate com o relatório")
        if not c.get("ruido_proprio", {}).get("identico"):
            raise SystemExit(f"{cena}: o próprio build não repetiu a imagem; não serve de referência")
        anterior = manifesto["cenas"].get(cena, {}).get("sha256_rgba")
        if anterior and anterior != c["sha256_rgba"] and not a.motivo:
            raise SystemExit(f"{cena}: trocar referência exige --motivo")
        shutil.copy2(png, PASTA_REF / f"{cena}.png")
        entrada = {"modelo": c["modelo"], "pose": c["pose"], "valores": c["valores"], "largura": l, "altura": h,
                   "sha256_rgba": c["sha256_rgba"], "origem": a.origem}
        if anterior and anterior != c["sha256_rgba"]:
            entrada["troca"] = {"anterior": anterior, "motivo": a.motivo}
            trocadas.append(cena)
        manifesto["cenas"][cena] = entrada
    manifesto["cenas"] = dict(sorted(manifesto["cenas"].items()))
    REFERENCIAS.write_text(json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"registradas": len(manifesto["cenas"]), "trocadas": trocadas}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="comando", required=True)
    r = sub.add_parser("rodar")
    r.add_argument("--out-dir", type=Path, required=True)
    r.add_argument("--exe", default="inochi-creator-automacao.exe" if os.name == "nt" else "inochi-creator-automacao")
    r.add_argument("--modelo", type=Path, action="append", required=True)
    r.add_argument("--mesa", action="store_true")
    r.add_argument("--timeout", type=float, default=300)
    r.add_argument("--imagens", type=Path, required=True)
    r.add_argument("--keep", type=Path)
    r.add_argument("--output", type=Path, required=True)
    g = sub.add_parser("registrar")
    g.add_argument("--relatorio", type=Path, required=True)
    g.add_argument("--imagens", type=Path, required=True)
    g.add_argument("--origem", required=True)
    g.add_argument("--motivo")
    g.add_argument("--cena", action="append")
    sub.add_parser("conferir")
    a = p.parse_args(argv)
    if a.comando == "rodar":
        rel = rodar(a)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"aprovado": rel["aprovado"], "resumo": rel["resumo"], "problemas": rel["problemas"]}, ensure_ascii=False))
        return 0 if rel["aprovado"] else 1
    if a.comando == "registrar":
        print(json.dumps(registrar(a), ensure_ascii=False))
        return 0
    problemas = conferir(carregar(REFERENCIAS, {"cenas": {}}), PASTA_REF, carregar(TOLERANCIAS, {}))
    print(json.dumps({"cenas": len(carregar(REFERENCIAS, {"cenas": {}})["cenas"]), "problemas": problemas}, ensure_ascii=False))
    return 1 if problemas else 0


if __name__ == "__main__":
    raise SystemExit(main())
