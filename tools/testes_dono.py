#!/usr/bin/env python3
"""Junta num programa só tudo o que o dono testa no notebook: o editor, a P19 e a Q13.

    python tools/testes_dono.py montar --editor PASTA --p19 PASTA --q13 PASTA --commit SHA --saida PASTA

As três pastas são as que os passos A06, P19 e Q13 do CI já montaram e validaram; aqui elas só
mudam de lugar. O pacote ganha a janela que conduz tudo (testes_app.py, aberta pelo ABRIR-TESTES.cmd),
a conferência automática, a tradução pt-BR do editor e o roteiro (docs/testes-dono/). Reprova se alguma pasta vier de outro commit ou com executável diferente do
que foi validado.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
ROTEIRO = ROOT / "docs" / "testes-dono" / "roteiro.md"
IDIOMA = "pt-BR"
MIOLO = "arquivos"
PASTAS = {"editor": "1-editor", "p19": "2-desempenho", "q13": "3-24-horas"}
REGISTROS = {"p19": "pacote-medicao.json", "q13": "pacote-q13.json"}
OBRIGATORIOS = {"editor": ["inochi-creator.exe", "MANIFESTO.json"],
                "p19": ["medir.py", "fontes-p19.json", "programa/inochi-creator-automacao.exe"],
                "q13": ["estressar.py", "programa/inochi-creator-automacao.exe", "programa/inochi-creator-automacao.pdb"]}
# a conferência roda a B05 e a Q10 do CI; estes são os módulos que elas usam
CONFERENCIA = ["testes_conferencia.py", "b05_editor.py", "b05_desfazer.py", "q01_fixtures.py", "q10_recuperacao.py",
               "a06_open_models.py", "a06_medicao_dono.py", "a06_roundtrip.py",
               "check_q01.py", "hardware_profile.py", "inx_inspect.py"]
ABRIR = "ABRIR-TESTES.cmd"
# Só ASCII: o cmd lê o arquivo na página de código da máquina. Sem argumento abre só a janela;
# com argumento (CI) espera o fim e devolve o código de saída.
ABRIR_CMD = """@echo off
setlocal
cd /d "%~dp0"
if not exist "arquivos\\testes.pyw" goto extrair
set PY=py -3
set PYW=pyw -3
py -3 -V >nul 2>&1
if not errorlevel 1 goto abrir
set PY=python
set PYW=pythonw
python -V >nul 2>&1
if errorlevel 1 goto sem_python
:abrir
if not "%~1"=="" goto esperar
start "" %PYW% "%~dp0arquivos\\testes.pyw"
exit /b 0
:esperar
%PY% "%~dp0arquivos\\testes.pyw" %*
exit /b %ERRORLEVEL%
:extrair
echo Extraia o zip inteiro para uma pasta, como C:\\testes, e abra de novo.
pause
exit /b 1
:sem_python
echo O Python 3 nao foi encontrado neste computador.
echo Instale pelo site python.org e abra de novo.
pause
exit /b 1
"""


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ler_po(texto: str) -> dict[str, str]:
    """Traduções prontas de um .po sem contexto nem plural, como os do editor. Pula as fuzzy."""
    out: dict[str, str] = {}
    campos: dict[str, str] = {}
    atual, fuzzy = None, False

    def fechar() -> None:
        # o cabeçalho (msgid vazio) diz a codificação: vale mesmo marcado fuzzy, como no msgfmt
        if campos.get("msgstr") and (not fuzzy or not campos["msgid"]):
            out[campos["msgid"]] = campos["msgstr"]

    for linha in texto.splitlines() + [""]:
        linha = linha.strip()
        if linha.startswith("#~"):
            continue
        if not linha or linha.startswith("#"):
            if atual == "msgstr":
                fechar()
                campos, atual, fuzzy = {}, None, False
            if linha.startswith("#,") and "fuzzy" in linha:
                fuzzy = True
            continue
        if linha.startswith(("msgctxt", "msgid_plural", "msgstr[")):
            raise ValueError(f"campo de .po sem suporte: {linha[:40]}")
        if linha.startswith(("msgid ", "msgstr ")):
            campo, linha = linha.split(" ", 1)
            if campo == "msgid" and atual == "msgstr":
                fechar()
                campos, fuzzy = {}, False
            atual, campos[campo] = campo, ""
        campos[atual] += ast.literal_eval(linha)
    return out


def montar_mo(textos: dict[str, str]) -> bytes:
    """Arquivo .mo do gettext (formato 0, sem tabela de hash)."""
    itens = sorted((k.encode("utf-8"), v.encode("utf-8")) for k, v in textos.items())
    n = len(itens)
    inicio = 28 + 16 * n
    dados, tabelas = b"", ([], [])
    for lado in (0, 1):
        for item in itens:
            tabelas[lado].append(struct.pack("<II", len(item[lado]), inicio + len(dados)))
            dados += item[lado] + b"\0"
    return struct.pack("<7I", 0x950412DE, 0, n, 28, 28 + 8 * n, 0, inicio) + b"".join(tabelas[0] + tabelas[1]) + dados


def conferir(origem: dict[str, Path], commit: str) -> list[str]:
    erros = []
    for k, pasta in origem.items():
        erros += [f"{k}: falta {a}" for a in OBRIGATORIOS[k] if not (pasta / a).is_file()]
    if erros:
        return erros
    manifesto = json.loads((origem["editor"] / "MANIFESTO.json").read_text(encoding="utf-8"))
    if manifesto.get("commit") != commit:
        erros.append(f"editor: commit {manifesto.get('commit')}")
    for nome, info in manifesto["arquivos"].items():
        p = origem["editor"] / nome
        if not p.is_file() or sha256(p) != info["sha256"]:
            erros.append(f"editor: {nome} diferente do manifesto")
    for k, nome in REGISTROS.items():
        reg = json.loads((origem[k] / nome).read_text(encoding="utf-8-sig"))
        if reg.get("commit") != commit:
            erros.append(f"{k}: commit {reg.get('commit')}")
        for exe, h in reg["executaveis_sha256"].items():
            if sha256(origem[k] / "programa" / exe) != h:
                erros.append(f"{k}: {exe} diferente do registro")
    return erros


def montar(origem: dict[str, Path], commit: str, saida: Path) -> dict:
    erros = conferir(origem, commit)
    if erros:
        return {"aprovado": False, "erros": erros}
    if saida.exists():
        shutil.rmtree(saida)
    miolo = saida / MIOLO
    miolo.mkdir(parents=True)
    for k, pasta in origem.items():
        shutil.copytree(pasta, miolo / PASTAS[k])
    textos = ler_po((ROOT / "tl" / f"{IDIOMA}.po").read_text(encoding="utf-8"))
    (miolo / PASTAS["editor"] / "i18n").mkdir()
    (miolo / PASTAS["editor"] / "i18n" / f"{IDIOMA}.mo").write_bytes(montar_mo(textos))
    (miolo / "conferencia").mkdir()
    for nome in CONFERENCIA:
        shutil.copyfile(ROOT / "tools" / nome, miolo / "conferencia" / nome)
    shutil.copyfile(ROOT / "tools" / "testes_app.py", miolo / "testes.pyw")
    shutil.copyfile(ROTEIRO.with_name("itens.json"), miolo / "itens.json")
    (miolo / "pacote.json").write_text(json.dumps({"commit": commit}) + "\n", encoding="utf-8")
    (saida / ABRIR).write_bytes(ABRIR_CMD.replace("\n", "\r\n").encode("ascii"))
    # com BOM e CRLF o Bloco de Notas abre certo em qualquer Windows
    roteiro = ROTEIRO.read_text(encoding="utf-8").replace("\n", "\r\n")
    (saida / "LEIA-PRIMEIRO.txt").write_bytes(b"\xef\xbb\xbf" + roteiro.encode("utf-8"))
    arquivos = [p for p in saida.rglob("*") if p.is_file()]
    return {"aprovado": True, "erros": [], "commit": commit, "arquivos": len(arquivos),
            "bytes": sum(p.stat().st_size for p in arquivos), "traducoes": len(textos),
            "caminho_mais_longo": max(len(p.relative_to(saida).as_posix()) for p in arquivos)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("acao", choices=["montar"])
    for k in PASTAS:
        ap.add_argument(f"--{k}", type=Path, required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--saida", type=Path, required=True)
    a = ap.parse_args(argv)
    r = montar({k: getattr(a, k) for k in PASTAS}, a.commit, a.saida)
    print(json.dumps(r, indent=1))
    return 0 if r["aprovado"] else 1


if __name__ == "__main__":
    sys.exit(main())
