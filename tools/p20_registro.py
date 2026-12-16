#!/usr/bin/env python3
"""P20: confere o registro de dependências escolhidas (docs/p20/registro.json). Stdlib only.

Regras:
- cada etapa P01-P20 que vem antes da P20 aparece em `etapas`, com o estado que bate com o plano
  (docs/dependencias.csv): concluída -> "concluida"; P15/P19 em andamento -> "aguardando_teste_do_dono";
  etapa do Codex ainda aberta -> "aguardando_codex";
- cada dependência aponta para o arquivo de origem da etapa, e o commit, a versão, a licença e os
  SHA-256 do registro são os mesmos de lá (o registro não pode divergir da evidência);
- o que vai para o produto (adotar, algoritmo_adaptado) tem licença aprovada pela política da P01
  (docs/licencas/inventario.json), obrigações, plano B e a etapa em que entra, que tem de existir;
- licença "só de teste" não entra no produto; licença bloqueada ou desconhecida reprova;
- as dependências DUB da base (dependencias-diretas.csv) também passam pela política;
- "candidata" é a escolha provisória de uma etapa ainda aberta (P16-P18, do Codex): já tem versão,
  licença, plano B e etapa de entrada conferidos, mas só vira "adotar" quando a etapa fechar; uma
  candidata em etapa concluída reprova, e o G0 não fica pronto enquanto houver candidata;
  licença que exige avaliação (LGPL, GPL) precisa da avaliação escrita e, para entrar no produto,
  da aprovação do dono para aquele item (`aprovacao_dono` com data e a ADR que a registra);
- fonte que é texto (workflow, BASE.lock): cada versão, commit e SHA-256 do registro tem de aparecer
  nela; SHA-256 de um arquivo deste repositório é recalculado;
- G0 só pode estar aprovado com todas as etapas concluídas e com quem aprovou e quando.

Saída 0 com o registro consistente. "pronto_para_g0" diz se dá para pedir a aprovação.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
REGISTRO = ROOT / "docs/p20/registro.json"
DECISOES = ("adotar", "algoritmo_adaptado", "candidata", "plano_b", "alternativa", "rejeitada", "so_teste")
FONTE_TEXTO = (".yml", ".yaml", ".lock", ".sh")
NO_PRODUTO = ("adotar", "algoritmo_adaptado")
ESTADOS = ("concluida", "aguardando_teste_do_dono", "aguardando_codex")
CODEX = ("P16", "P17", "P18")
SHA1 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
# Nomes livres usados nos arquivos da base -> SPDX.
APELIDOS = {"BSD 2-clause": "BSD-2-Clause", "Boost": "BSL-1.0", "Zlib": "Zlib", "MIT": "MIT", "BSL-1.0": "BSL-1.0"}


def plano(raiz: Path) -> dict[str, dict]:
    with (raiz / "docs/dependencias.csv").open(encoding="utf-8") as f:
        return {linha["etapa"]: linha for linha in csv.DictReader(f)}


def politica(raiz: Path) -> dict:
    return json.loads((raiz / "docs/licencas/inventario.json").read_text(encoding="utf-8"))["politica"]


def resolver(raiz: Path, ref: str):
    """'arquivo#a.b[id=x].c' -> valor. Arquivo .py: '#NOME' lê a constante NOME = "..."."""
    arquivo, _, caminho = ref.partition("#")
    p = raiz / arquivo
    if not p.is_file():
        raise KeyError(f"arquivo de origem não existe: {arquivo}")
    if p.suffix == ".py":
        m = re.search(rf'^{re.escape(caminho)}\s*=\s*"([^"]*)"', p.read_text(encoding="utf-8"), re.M)
        if not m:
            raise KeyError(f"{ref}: constante não encontrada")
        return m.group(1)
    if p.suffix in FONTE_TEXTO:
        return {"texto": p.read_text(encoding="utf-8")}
    if p.suffix == ".csv":
        with p.open(encoding="utf-8") as f:
            return list(csv.DictReader(f))
    valor = json.loads(p.read_text(encoding="utf-8"))
    for parte in [x for x in caminho.split(".") if x]:
        m = re.fullmatch(r"([^\[]+)(?:\[id=([^\]]+)\])?", parte)
        valor = valor[m.group(1)]
        if m.group(2):
            achados = [x for x in valor if x.get("id") == m.group(2)]
            if len(achados) != 1:
                raise KeyError(f"{ref}: id {m.group(2)} não encontrado")
            valor = achados[0]
    return valor


def licenca_da_fonte(fonte: dict) -> str | None:
    if "licencas" in fonte and fonte["licencas"]:
        return fonte["licencas"][0].get("spdx")
    lic = fonte.get("licenca")
    if isinstance(lic, dict):
        return lic.get("spdx")
    return lic


def conferir_aprovacao(raiz: Path, d: dict) -> list[str]:
    """Aprovação do dono de uma licença que exige avaliação: data, quem e a ADR que cita o item."""
    a = d.get("aprovacao_dono")
    if not a:
        return []
    nome = d.get("id", "?")
    erros = [f"{nome}: aprovacao_dono sem {c}" for c in ("data", "por", "registro") if not str(a.get(c, "")).strip()]
    reg = raiz / str(a.get("registro", ""))
    if a.get("registro") and (not reg.is_file() or nome not in reg.read_text(encoding="utf-8")):
        erros.append(f"{nome}: a aprovação não está registrada em {a.get('registro')}")
    return erros


def conferir_dependencia(raiz: Path, d: dict, pol: dict, etapas_plano: dict) -> list[str]:
    nome = d.get("id", "?")
    erros = []
    if d.get("decisao") not in DECISOES:
        erros.append(f"{nome}: decisão {d.get('decisao')!r} inválida")
    if d.get("etapa") not in etapas_plano:
        erros.append(f"{nome}: etapa {d.get('etapa')!r} não existe no plano")
    try:
        fonte = resolver(raiz, d["fonte"])
    except (KeyError, TypeError, IndexError) as e:
        return erros + [f"{nome}: fonte {d.get('fonte')!r}: {e}"]
    aprovadas = set(pol["aprovadas"])
    if isinstance(fonte, list):  # dependencias-diretas.csv
        for linha in fonte:
            spdx = APELIDOS.get(linha["licenca_declarada"], linha["licenca_declarada"])
            if spdx not in aprovadas:
                erros.append(f"{nome}: {linha['pacote']} com licença {linha['licenca_declarada']!r} fora da política")
            if not SHA1.match(linha["commit"]):
                erros.append(f"{nome}: {linha['pacote']} sem commit fixado")
        fonte = None
    elif isinstance(fonte, str):  # constante de um .py
        if d.get("commit") != fonte:
            erros.append(f"{nome}: commit {d.get('commit')} diferente da fonte ({fonte})")
        fonte = None
    if isinstance(fonte, dict) and set(fonte) == {"texto"}:
        texto = fonte["texto"]
        valores = [d[c] for c in ("commit", "versao") if c in d] + [
            sha for arq, sha in (d.get("sha256") or {}).items() if not (raiz / arq).is_file()]
        for v in valores:
            if v not in texto:
                erros.append(f"{nome}: {v!r} não aparece na fonte {d['fonte']}")
        fonte = None
    for arq, sha in (d.get("sha256") or {}).items():
        if (raiz / arq).is_file() and hashlib.sha256((raiz / arq).read_bytes()).hexdigest() != sha:
            erros.append(f"{nome}: SHA-256 de {arq} diferente do arquivo")
    if fonte is not None:
        for campo in ("commit", "versao"):
            if campo in fonte and campo in d and fonte[campo] != d[campo]:
                erros.append(f"{nome}: {campo} {d[campo]!r} diferente da fonte ({fonte[campo]!r})")
        if "commit" in fonte and "commit" not in d:
            erros.append(f"{nome}: a fonte tem commit e o registro não")
        lic = licenca_da_fonte(fonte)
        if lic and d.get("spdx") and not str(lic).lower().replace(" ", "-").startswith(d["spdx"].lower()):
            erros.append(f"{nome}: licença {d['spdx']} diferente da fonte ({lic})")
        for arquivo, sha in (d.get("sha256") or {}).items():
            baixar = fonte.get("baixar", {})
            if baixar.get(arquivo, {}).get("sha256") != sha:
                erros.append(f"{nome}: SHA-256 de {arquivo} diferente da fonte")
    if "sha256_de" in d:
        try:
            for arquivo, info in resolver(raiz, d["sha256_de"]).items():
                if not SHA256.match(info.get("sha256", "")):
                    erros.append(f"{nome}: {arquivo} sem SHA-256")
        except (KeyError, TypeError) as e:
            erros.append(f"{nome}: sha256_de: {e}")
    if "commit" in d and not SHA1.match(d["commit"]):
        erros.append(f"{nome}: commit não é SHA-1 completo")
    for sha in (d.get("sha256") or {}).values():
        if not SHA256.match(sha):
            erros.append(f"{nome}: SHA-256 inválido")
    if d.get("decisao") == "candidata":
        spdx = str(d.get("spdx", ""))
        familia = next((f for f in pol.get("exigem_avaliacao", []) if spdx.startswith(f)), None)
        if spdx not in aprovadas and not familia:
            erros.append(f"{nome}: licença {spdx!r} fora da política")
        if familia and not str(d.get("avaliacao", "")).strip():
            erros.append(f"{nome}: {familia} exige avaliação escrita")
        erros += conferir_aprovacao(raiz, d)
        if not (d.get("commit") or d.get("versao") or d.get("sha256")):
            erros.append(f"{nome}: sem versão fixada")
        for campo in ("obrigacoes", "plano_b", "distribuicao"):
            if not str(d.get(campo, "")).strip():
                erros.append(f"{nome}: sem {campo}")
        if d.get("entra_em") not in etapas_plano:
            erros.append(f"{nome}: entra_em {d.get('entra_em')!r} não é etapa do plano")
    if d.get("decisao") in NO_PRODUTO + ("plano_b",) and d.get("id") != "base-dub-diretas":
        spdx = d.get("spdx")
        familia = next((f for f in pol.get("exigem_avaliacao", []) if str(spdx).startswith(f)), None)
        if familia and d.get("aprovacao_dono") and str(d.get("avaliacao", "")).strip():
            erros += conferir_aprovacao(raiz, d)
        elif spdx not in aprovadas:
            bloqueio = "só de teste" if spdx in pol.get("teste_apenas", []) else "fora da política"
            erros.append(f"{nome}: licença {spdx!r} {bloqueio}")
        if not (d.get("commit") or d.get("versao") or d.get("sha256") or d.get("sha256_de")):
            erros.append(f"{nome}: sem versão fixada")
    if d.get("decisao") in NO_PRODUTO:
        for campo in ("obrigacoes", "plano_b", "distribuicao"):
            if not str(d.get(campo, "")).strip():
                erros.append(f"{nome}: sem {campo}")
        if d.get("id") != "base-dub-diretas" and d.get("entra_em") not in etapas_plano:
            erros.append(f"{nome}: entra_em {d.get('entra_em')!r} não é etapa do plano")
    if d.get("decisao") in ("rejeitada", "so_teste", "alternativa", "plano_b") and not d.get("motivo"):
        erros.append(f"{nome}: sem motivo")
    return erros


def conferir(raiz: Path = ROOT, registro: dict | None = None) -> dict:
    reg = registro if registro is not None else json.loads((raiz / "docs/p20/registro.json").read_text(encoding="utf-8"))
    etapas_plano = plano(raiz)
    pol = politica(raiz)
    erros = []
    previas = [e for e in etapas_plano["P20"]["depende_de"].split(";") if e.startswith("P")]
    for e in previas:
        info = reg.get("etapas", {}).get(e)
        if info is None:
            erros.append(f"etapa {e} fora do registro")
            continue
        status = etapas_plano[e]["status"]
        if info.get("estado") not in ESTADOS:
            erros.append(f"{e}: estado {info.get('estado')!r} inválido")
        elif status == "concluido" and info["estado"] != "concluida":
            erros.append(f"{e}: concluída no plano, {info['estado']} no registro")
        elif status != "concluido" and info["estado"] == "concluida":
            erros.append(f"{e}: {status} no plano, concluída no registro")
        elif status != "concluido" and e in CODEX and info["estado"] != "aguardando_codex":
            erros.append(f"{e}: etapa do Codex aberta tem de estar aguardando_codex")
        if not str(info.get("resumo", "")).strip():
            erros.append(f"{e}: sem resumo")
    ids = [d.get("id") for d in reg.get("dependencias", [])]
    if len(ids) != len(set(ids)):
        erros.append("ids repetidos em dependencias")
    for d in reg.get("dependencias", []):
        erros += conferir_dependencia(raiz, d, pol, etapas_plano)
        if d.get("decisao") == "candidata" and reg.get("etapas", {}).get(d.get("etapa"), {}).get("estado") == "concluida":
            erros.append(f"{d.get('id')}: candidata em etapa concluída (vira adotar, alternativa ou rejeitada)")
        if d.get("etapa") in reg.get("etapas", {}) and d.get("etapa") not in previas:
            erros.append(f"{d.get('id')}: etapa {d.get('etapa')} não é predecessora da P20")
    abertas = sorted(e for e in previas if reg.get("etapas", {}).get(e, {}).get("estado") != "concluida")
    g0 = reg.get("gate_g0", {})
    if g0.get("estado") == "aprovado":
        if abertas:
            erros.append(f"G0 aprovado com etapas abertas: {abertas}")
        if not (g0.get("aprovado_por") and g0.get("data")):
            erros.append("G0 aprovado sem quem e quando")
    no_produto = [d["id"] for d in reg.get("dependencias", []) if d.get("decisao") in NO_PRODUTO]
    pendencias = {d["id"]: d["pendencia"] for d in reg.get("dependencias", []) if d.get("pendencia")}
    candidatas = [d["id"] for d in reg.get("dependencias", []) if d.get("decisao") == "candidata"]
    if g0.get("estado") == "aprovado" and candidatas:
        erros.append(f"G0 aprovado com candidatas: {candidatas}")
    return {"erros": erros, "etapas_abertas": abertas, "no_produto": no_produto, "candidatas": candidatas,
            "pendencias": pendencias, "pronto_para_g0": not erros and not abertas and not candidatas,
            "g0": g0.get("estado")}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--output", type=Path)
    a = p.parse_args(argv)
    r = conferir()
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto + "\n", encoding="utf-8")
    print(texto)
    return 1 if r["erros"] else 0


if __name__ == "__main__":
    sys.exit(main())
