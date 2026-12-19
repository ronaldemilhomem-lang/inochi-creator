#!/usr/bin/env python3
"""E01 (rascunho): guarda estática do isolamento da referência 3D no contexto OpenGL do editor.

A P10 decidiu desenhar a referência 3D no **mesmo** contexto OpenGL do editor, com FBO próprio,
guardando e devolvendo todo estado global que mexe (no windows-fork: cena do Inochi2D igual
antes e depois, 58 estados conferidos). Isso só continua verdade se cada mudança nova no código
do render também guardar e devolver. O CI da P10 confere em execução; esta guarda confere no
fonte, em segundos e sem GPU, e falha quando alguém acrescenta uma chamada que muda estado sem:

1. ler o valor antes (`glGet*`/`glIsEnabled*` da mesma chave, antes da primeira mudança);
2. escrever de novo depois (a chave aparece em pelo menos duas chamadas de mudança na função:
   a mudança e a devolução; `definir(GL_X, v)` conta como devolução).

Chamada `gl*` que não está classificada também falha: a guarda não pode ser enganada por uma
função nova do OpenGL. Estados que moram em objeto próprio (uniforms do programa, atributos do
VAO, parâmetros da textura) não são globais e ficam isentos.

Uso: python tools/e01_estado.py [arquivo.d ...]   (sem argumento: tools/p10/ivt_render3d.d)
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402

PADRAO = ROOT / "tools/p10/ivt_render3d.d"
LACUNAS = ROOT / "docs/e01/integracao.json"

ALVO_FB = {"GL_FRAMEBUFFER": ["DRAW_FRAMEBUFFER_BINDING", "READ_FRAMEBUFFER_BINDING"],
           "GL_DRAW_FRAMEBUFFER": ["DRAW_FRAMEBUFFER_BINDING"],
           "GL_READ_FRAMEBUFFER": ["READ_FRAMEBUFFER_BINDING"]}
ALVO_BUF = {"GL_ARRAY_BUFFER": "ARRAY_BUFFER_BINDING", "GL_PIXEL_PACK_BUFFER": "PIXEL_PACK_BUFFER_BINDING",
            "GL_PIXEL_UNPACK_BUFFER": "PIXEL_UNPACK_BUFFER_BINDING", "GL_UNIFORM_BUFFER": "UNIFORM_BUFFER_BINDING",
            "GL_ELEMENT_ARRAY_BUFFER": None}  # o elemento é do VAO ligado
ALVO_TEX = {"GL_TEXTURE_2D": "TEXTURE_BINDING_2D", "GL_TEXTURE_2D_MULTISAMPLE": "TEXTURE_BINDING_2D_MULTISAMPLE"}
# função -> chave fixa
FIXAS = {"glUseProgram": "CURRENT_PROGRAM", "glViewport": "VIEWPORT", "glDepthFunc": "DEPTH_FUNC",
         "glDepthMask": "DEPTH_WRITEMASK", "glColorMask": "COLOR_WRITEMASK", "glCullFace": "CULL_FACE_MODE",
         "glFrontFace": "FRONT_FACE", "glPolygonMode": "POLYGON_MODE", "glClearColor": "COLOR_CLEAR_VALUE",
         "glClearDepth": "DEPTH_CLEAR_VALUE", "glClearStencil": "STENCIL_CLEAR_VALUE",
         "glBindVertexArray": "VERTEX_ARRAY_BINDING", "glBindRenderbuffer": "RENDERBUFFER_BINDING",
         "glActiveTexture": "ACTIVE_TEXTURE", "glScissor": "SCISSOR_BOX", "glLineWidth": "LINE_WIDTH",
         "glBlendFunc": "BLEND_FUNC", "glBlendFuncSeparate": "BLEND_FUNC", "glBlendEquation": "BLEND_EQUATION",
         "glDepthRange": "DEPTH_RANGE", "glPolygonOffset": "POLYGON_OFFSET", "glDrawBuffers": "DRAW_BUFFER",
         "glDrawBuffer": "DRAW_BUFFER", "glReadBuffer": "READ_BUFFER", "glStencilFunc": "STENCIL_FUNC",
         "glStencilOp": "STENCIL_OP", "glStencilMask": "STENCIL_WRITEMASK", "glBlendColor": "BLEND_COLOR"}
# leitura da chave GL_X que vale como guarda de uma chave composta
APELIDO_LEITURA = {"BLEND_SRC_RGB": "BLEND_FUNC", "BLEND_DST_RGB": "BLEND_FUNC", "BLEND_SRC_ALPHA": "BLEND_FUNC",
                   "BLEND_DST_ALPHA": "BLEND_FUNC", "BLEND_EQUATION_RGB": "BLEND_EQUATION",
                   "BLEND_EQUATION_ALPHA": "BLEND_EQUATION", "DRAW_BUFFER0": "DRAW_BUFFER",
                   "POLYGON_OFFSET_FACTOR": "POLYGON_OFFSET", "POLYGON_OFFSET_UNITS": "POLYGON_OFFSET",
                   "STENCIL_FAIL": "STENCIL_OP", "STENCIL_REF": "STENCIL_FUNC"}
# estado que mora em objeto próprio, criação, leitura, desenho e consultas: não é estado global
ISENTAS = re.compile(r"^gl(Uniform\w*|VertexAttrib\w*|EnableVertexAttribArray|DisableVertexAttribArray|"
                     r"TexParameter\w*|TexImage\w*|TexSubImage\w*|GenerateMipmap|BufferData|BufferSubData|"
                     r"Framebuffer(Texture\w*|Renderbuffer)|RenderbufferStorage\w*|CheckFramebufferStatus|"
                     r"Gen\w+|Create\w+|Delete\w+|Is(Texture|Framebuffer|Renderbuffer|Buffer|VertexArray|Program|"
                     r"Shader)|ShaderSource|CompileShader|AttachShader|DetachShader|LinkProgram|"
                     r"Get(Shader|Program)\w*|GetUniformLocation|GetAttribLocation|Draw(Elements|Arrays)\w*|"
                     r"Clear|ReadPixels|Flush|Finish|GetError|GetString)$")
CHAMADA = re.compile(r"\b(gl[A-Z]\w*|definir)\s*\(([^;]*?)\)\s*;?")
FUNCAO = re.compile(r"^[ \t]*(?:(?:private|public|static|override|final|package)\s+)*"
                    r"[\w\[\]!().*]+\s+(\w+)\s*\([^;{}]*\)\s*\{", re.M)


def funcoes(fonte: str) -> list[tuple[str, int, str]]:
    """(nome, linha, corpo) das funções de nível mais alto encontradas (métodos incluídos)."""
    out, fim_ultimo = [], -1
    for m in FUNCAO.finditer(fonte):
        if m.start() < fim_ultimo:
            continue
        i, prof = m.end(), 1
        while i < len(fonte) and prof:
            prof += {"{": 1, "}": -1}.get(fonte[i], 0)
            i += 1
        out.append((m.group(1), fonte.count("\n", 0, m.start()) + 1, fonte[m.end():i - 1]))
        fim_ultimo = i
    return out


def _primeiro(args: str) -> str:
    return args.split(",")[0].strip()


def classificar(nome: str, args: str) -> tuple[str, list[str]]:
    """('le'|'muda'|'isenta'|'?', chaves)."""
    a0 = _primeiro(args)
    if nome in ("glGetIntegerv", "glGetFloatv", "glGetBooleanv", "glGetDoublev", "glGetIntegeri_v"):
        k = a0.removeprefix("GL_")
        return "le", [APELIDO_LEITURA.get(k, k)]
    if nome == "glIsEnabled":
        return "le", ["cap:" + a0]
    if nome == "glIsEnabledi":
        return "le", ["capi:" + a0]
    if nome in ("glEnable", "glDisable", "definir"):
        # no OpenGL 3.2 só o GL_BLEND tem índices; ligar ou desligar sem índice muda todos eles
        return "muda", ["cap:" + a0, *(["capi:" + a0] if a0 == "GL_BLEND" else [])]
    if nome in ("glEnablei", "glDisablei"):
        return "muda", ["capi:" + a0]
    if nome == "glBindFramebuffer":
        return ("muda", ALVO_FB[a0]) if a0 in ALVO_FB else ("?", [])
    if nome == "glBindBuffer":
        if a0 not in ALVO_BUF:
            return "?", []
        return ("isenta", []) if ALVO_BUF[a0] is None else ("muda", [ALVO_BUF[a0]])
    if nome == "glBindTexture":
        return ("muda", [ALVO_TEX[a0]]) if a0 in ALVO_TEX else ("?", [])
    if nome == "glPixelStorei":
        return "muda", [a0.removeprefix("GL_")]
    if nome in FIXAS:
        return "muda", [FIXAS[nome]]
    if ISENTAS.match(nome):
        return "isenta", []
    return "?", []


def auditar(fonte: str, ignorar=("definir",)) -> dict:
    relatorio = {"funcoes": {}, "erros": []}
    for nome, linha, corpo in funcoes(fonte):
        if nome in ignorar:
            continue
        lidas: dict[str, int] = {}
        mudancas: dict[str, list[int]] = {}
        for k, m in enumerate(CHAMADA.finditer(corpo)):
            tipo, chaves = classificar(m.group(1), m.group(2))
            if tipo == "?":
                relatorio["erros"].append(f"{nome} (linha {linha}): {m.group(1)}({_primeiro(m.group(2))}) "
                                          "não classificada; diga se muda estado global")
            for c in chaves:
                if tipo == "le":
                    lidas.setdefault(c, k)
                elif tipo == "muda":
                    mudancas.setdefault(c, []).append(k)
        faltas = []
        for c, pos in sorted(mudancas.items()):
            if c not in lidas or lidas[c] > pos[0]:
                faltas.append(f"{c}: muda sem ler antes")
            elif len(pos) < 2:
                faltas.append(f"{c}: muda e não devolve")
        if mudancas:
            relatorio["funcoes"][nome] = {"linha": linha, "estados": sorted(mudancas), "faltas": faltas}
        relatorio["erros"] += [f"{nome} (linha {linha}): {f}" for f in faltas]
    return relatorio


def conferir(arquivos=None) -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    for arq in arquivos or [PADRAO]:
        r = auditar(Path(arq).read_text(encoding="utf-8"))
        if not r["funcoes"]:
            erros.append(f"{Path(arq).name}: nenhuma função que muda estado (o analisador quebrou?)")
        erros += [f"{Path(arq).name}: {e}" for e in r["erros"]]
    return erros


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    arquivos = [Path(a) for a in args] or [PADRAO]
    for arq in arquivos:
        r = auditar(arq.read_text(encoding="utf-8"))
        print(json.dumps({"arquivo": arq.name, "funcoes": {n: len(f["estados"]) for n, f in r["funcoes"].items()},
                          "erros": r["erros"]}, ensure_ascii=False))
    erros = conferir(arquivos)
    print(json.dumps({"e01": "ok" if not erros else "falhou", "erros": erros}, ensure_ascii=False))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
