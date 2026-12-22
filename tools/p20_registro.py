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
  licença que exige avaliação (LGPL, GPL) precisa da avaliação escrita;
- fonte que é texto (workflow, BASE.lock): cada versão, commit e SHA-256 do registro tem de aparecer
  nela; SHA-256 de um arquivo deste repositório é recalculado;
- G0 só pode estar aprovado com todas as predecessoras concluídas, sem candidatas
  ou pendências anteriores ao G0, e com quem aprovou e data ISO.
- Pendência posterior precisa apontar para uma etapa que depende de P20; o
  inventário mínimo, os commits DUB e o SBOM da P01 não podem perder linhas.
- O aceite da P15 é em modo CPU; não inventar aprovação da textura GPU.

Saída 0 com o registro consistente. "pronto_para_g0" diz se dá para pedir a aprovação.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys

import p20_mediapipe
import p20_psd
import p20_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
REGISTRO = ROOT / "docs/p20/registro.json"
DECISOES = ("adotar", "algoritmo_adaptado", "candidata", "plano_b", "alternativa", "rejeitada", "so_teste")
FONTE_TEXTO = (".yml", ".yaml", ".lock", ".sh")
NO_PRODUTO = ("adotar", "algoritmo_adaptado")
ESTADOS = ("concluida", "aguardando_teste_do_dono", "aguardando_codex")
CODEX = ("P16", "P17", "P18")
# Identidades já inventariadas por P01–P19. Uma rejeição ou troca mantém
# a linha histórica; não pode simplesmente desaparecer do registro.
IDS_MINIMOS = frozenset((
    "base-dub-diretas", "cdt", "clipper2", "earcut", "libigl", "eigen",
    "nijilive-path", "opentoonz-plastic", "godot-ik", "box2d", "pbd",
    "cgltf", "fastgltf", "raylib", "mediapipe", "mediapipe-face",
    "openseeface", "mediapipe-pose-maos", "makehuman-base", "spout2",
    "rhubarb", "espeak-ng", "psd-d-patch-p17", "ag-psd", "photoshopapi", "ffmpeg",
))
MODO_PENDENCIA = ("antes_g0", "depois_g0")
SHA1 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
# Nomes livres usados nos arquivos da base -> SPDX.
APELIDOS = {"bsd 2-clause": "BSD-2-Clause", "bsd-2-clause": "BSD-2-Clause",
            "boost": "BSL-1.0"}


def normalizar_licenca(licenca: str) -> str:
    return APELIDOS.get(licenca.lower(), licenca)


def depende_de(etapas: dict, etapa: str, alvo: str) -> bool:
    """Só vale deferir pendência para uma etapa que depende do gate."""
    visitar, vistos = [etapa], set()
    while visitar:
        atual = visitar.pop()
        if atual in vistos:
            continue
        vistos.add(atual)
        filhos = [x for x in etapas.get(atual, {}).get("depende_de", "").split(";") if x]
        if alvo in filhos:
            return True
        visitar.extend(filhos)
    return False


def conferir_base_dub(raiz: Path, diretas: list[dict], aprovadas: set[str]) -> list[str]:
    erros = []
    lock = json.loads((raiz / "BASE.lock").read_text(encoding="utf-8"))
    pacotes = lock["dub_dependencies"]
    indice = {p["name"]: p for p in pacotes}
    if len(indice) != len(pacotes):
        erros.append("base-dub-diretas: pacote repetido no BASE.lock")
    nomes = [d["pacote"] for d in diretas]
    minimo = {"psd-d", "inmath", "kra-d", "tinyfiledialogs", "facetrack-d",
              "bindbc-sdl", "dcv:core", "i18n-d", "i2d-imgui", "inochi2d",
              "mir-linux-kernel", "dportals"}
    if not minimo.issubset(nomes) or len(nomes) != len(set(nomes)):
        erros.append("base-dub-diretas: inventário direto incompleto ou duplicado")
    for linha in diretas:
        nome = linha["pacote"]
        spdx = normalizar_licenca(linha["licenca_declarada"])
        if spdx not in aprovadas:
            erros.append(f"base-dub-diretas: {nome} com licença {spdx!r} fora da política")
        fixado = indice.get(nome.split(":")[0])
        if not fixado:
            erros.append(f"base-dub-diretas: {nome} ausente no BASE.lock")
            continue
        if not SHA1.fullmatch(linha["commit"]) or linha["commit"] != fixado["commit"]:
            erros.append(f"base-dub-diretas: {nome} commit diferente do BASE.lock")
        if linha["versao_fixada_A04"] != fixado["version"]:
            erros.append(f"base-dub-diretas: {nome} versão diferente do BASE.lock")
        if spdx != normalizar_licenca(fixado["license_declared"]):
            erros.append(f"base-dub-diretas: {nome} licença diferente do BASE.lock")
    return erros


def conferir_sbom_base(lock: dict, sbom: dict) -> tuple[list[str], dict]:
    """Rastreabilidade da base P01; não é o SBOM do futuro produto."""
    erros = []
    itens = sbom.get("packages", [])
    ids = [p.get("SPDXID") for p in itens]
    if sbom.get("spdxVersion") != "SPDX-2.3" or len(ids) != len(set(ids)):
        erros.append("SBOM P01: versão inválida ou SPDXID repetido")
    indice = {p.get("SPDXID"): p for p in itens}
    pacotes = lock["dub_dependencies"]
    nomes = {p["name"] for p in pacotes}
    if len(nomes) != len(pacotes):
        erros.append("SBOM P01: dependências repetidas no lock")
    extras = {i for i in indice if isinstance(i, str) and i.startswith("SPDXRef-dub-")} - {
        "SPDXRef-dub-" + nome for nome in nomes}
    if extras:
        erros.append(f"SBOM P01: pacotes DUB fora do lock {sorted(extras)}")
    conferidos = 0
    for dep in pacotes:
        nome = dep["name"]
        p = indice.get("SPDXRef-dub-" + nome)
        if not p:
            erros.append(f"SBOM P01: {nome} ausente")
        elif (p.get("name") != nome or p.get("versionInfo") != dep["version"]
              or p.get("downloadLocation") != f"git+{dep['repository']}@{dep['commit']}"):
            erros.append(f"SBOM P01: {nome} versão, origem ou commit divergente")
        else:
            conferidos += 1
    return erros, {"pacotes_spdx_base": len(itens), "dub_fixadas": len(pacotes),
                   "dub_conferidas": conferidos, "escopo": "base P01; não é SBOM final do produto"}


def conferir_inventario(lock: dict, sbom: dict, inventario: dict) -> tuple[list[str], dict]:
    """Cruza a base P01 com o inventário e as saídas de referência da A05."""
    erros = []
    indice = {p["SPDXID"]: p for p in sbom["packages"]}
    arquivos = lock["reproducibility"]["windows"]["reference_outputs_sha256"]
    componentes = inventario["componentes"]
    esperados = set()
    bloqueados, decisoes = [], []
    licencas = hashes = 0
    if not arquivos or not componentes:
        erros.append("P01: inventário ou referências Windows vazios")
    for nome, digest in arquivos.items():
        ref = "SPDXRef-File-" + nome
        esperados.add(ref)
        item = indice.get(ref, {})
        valores = [c["checksumValue"] for c in item.get("checksums", []) if c["algorithm"] == "SHA256"]
        if item.get("name") != nome or not SHA256.fullmatch(digest) or valores != [digest]:
            erros.append(f"P01: referência Windows ou SHA-256 divergente em {nome}")
        else:
            hashes += 1
    for c in componentes:
        nome = c["id"]
        ref = "SPDXRef-" + nome.replace(":", "-")
        if ref in esperados:
            erros.append(f"P01: identificador repetido no inventário {nome}")
        esperados.add(ref)
        item = indice.get(ref, {})
        if not c["licenca_concluida"] or item.get("licenseConcluded") != c["licenca_concluida"]:
            erros.append(f"P01: licença concluída divergente ou pacote ausente em {nome}")
        else:
            licencas += 1
        if c["status"] == "bloqueado" or c["distribuido"] == "bloqueado":
            bloqueados.append(nome)
        if c["status"] == "requer_decisao":
            decisoes.append(nome)
        campos = item.get("comment", "").split("; ", 2)
        if campos[:2] != [f"status={c['status']}", f"distribuido={c['distribuido']}"]:
            erros.append(f"P01: status ou distribuição divergente em {nome}")
    if set(indice) - esperados:
        erros.append(f"P01: pacotes sem inventário ou referência {sorted(set(indice) - esperados)}")
    return erros, {"licencas_conferidas": licencas, "hashes_windows_conferidos": hashes,
                   "bloqueados_na_base": sorted(bloqueados), "decisoes_na_base": sorted(decisoes)}


def conferir_cpu_spout(raiz: Path, d: dict, etapas: dict) -> list[str]:
    """Confronta o registro de aceitação CPU com a evidência já aprovada na P15."""
    if etapas["P15"]["status"] != "concluido":
        return []
    v = d.get("validacao_cpu")
    if not isinstance(v, dict):
        return ["spout2: P15 concluída sem registro da validação CPU"]
    try:
        rel = json.loads((raiz / v["arquivo"]).read_text(encoding="utf-8"))
        s = rel["sessao"]
        valores = {"modo_cpu": s["spout"]["modo_cpu"], "minutos": s["minutos"],
                   "quadros": s["quadros"], "falhas_envio": s["falhas_envio"]}
        if (v.get("modo_cpu") is not True or valores["modo_cpu"] is not True
                or any(v.get(campo) != valor for campo, valor in valores.items())
                or valores["falhas_envio"] != 0 or s["editor_rc"] != 0
                or s["spout"]["versao_sdk"] != d.get("versao")
                or not (raiz / v["aceite"]).is_file()):
            return ["spout2: validação CPU incompatível com a evidência P15"]
    except (OSError, KeyError, TypeError, ValueError):
        return ["spout2: evidência de validação CPU ausente ou inválida"]
    return []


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


PILOTOS_CI = {"rhubarb", "espeak-ng", "ffmpeg", "ag-psd", "photoshopapi"}


def conferir_piloto_ci(d: dict, texto: str) -> list[str]:
    """Compara os comandos fixados no fluxo da base, sem executar PowerShell."""
    nome, versao = d["id"], d.get("versao")
    if not isinstance(versao, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", versao):
        return [f"{nome}: versão inválida"]
    linhas = [l.strip() for l in texto.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if nome in ("ag-psd", "photoshopapi"):
        inicio, pacote = (("npm install ", "ag-psd@") if nome == "ag-psd"
                          else ("python -m pip install ", "PhotoshopAPI=="))
        if not any(l.startswith(inicio) and pacote + versao in l.partition("#")[0].split() for l in linhas):
            return [f"{nome}: pacote e versão não aparecem juntos na instalação"]
        return []
    if nome == "rhubarb":
        arquivos = {f"Rhubarb-Lip-Sync-{versao}-{so}.zip" for so in ("Linux", "Windows")}
    elif nome == "ffmpeg":
        arquivos = {f"ffmpeg-{versao}.tar.xz"}
    else:
        arquivos = {"espeak-ng.msi"}
    hashes = d.get("sha256")
    if not isinstance(hashes, dict) or set(hashes) != arquivos:
        return [f"{nome}: conjunto de arquivos SHA-256 divergente"]
    erros = []
    for arquivo in sorted(arquivos):
        sha = hashes[arquivo]
        if not isinstance(sha, str) or not SHA256.fullmatch(sha):
            erros.append(f"{nome}: SHA-256 inválido para {arquivo}")
            continue
        if nome == "rhubarb":
            url = f"https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v{versao}/{arquivo}"
            ok = [l for l in linhas if l.startswith("$rh = ") and url in l] == [
                "$rh = @{ url = '" + url + "'; sha = '" + sha + "' }"]
        else:
            if nome == "ffmpeg":
                local = "${{ runner.temp }}/ffmpeg.tar.xz"
                comando = f'& $curl --fail --location --retry 3 --output "{local}" https://ffmpeg.org/releases/{arquivo}'
                teste = f'if ((Get-FileHash "{local}").Hash -ne \'{sha}\')'
            else:
                local = "$t/espeak-ng.msi"
                url = f"https://github.com/espeak-ng/espeak-ng/releases/download/{versao}/{arquivo}"
                comando = f'Invoke-WebRequest \'{url}\' -OutFile "{local}"'
                teste = f'if ((Get-FileHash "{local}" -Algorithm SHA256).Hash.ToLower() -ne \'{sha}\')'
            seguinte = 2 if nome == "ffmpeg" else 1
            ok = any(l == comando and linhas[i + seguinte].startswith(teste + " { throw ")
                     for i, l in enumerate(linhas[:-seguinte]))
        if not ok:
            erros.append(f"{nome}: SHA-256 não aparece associado a {arquivo} na origem esperada")
    return erros


def conferir_exportador(raiz: Path, dep: dict) -> list[str]:
    pasta = raiz / "tools/p20_export"
    try:
        pacote = json.loads((pasta / "package.json").read_text(encoding="utf-8"))
        dados = (pasta / "package-lock.json").read_bytes().replace(b"\r\n", b"\n")
        itens = json.loads(dados)["packages"]
        fluxo = (raiz / ".github/workflows/p20-registro.yml").read_text(encoding="utf-8")
        versao = dep["versao"]
        avisos = json.loads((raiz / "docs/p20/avisos-psd.json").read_bytes())
        nomes = {"node-24.24.0.txt", "ag-psd-34.2.6.txt", "base64-js-1.5.1.txt",
                 "pako-2.1.0.txt", "pako-2.1.0-zlib.txt"}
        if (not SHA1.fullmatch(avisos["node_commit"])
                or "ref: " + avisos["node_commit"] not in fluxo
                or set(avisos["sha256"]) != nomes
                or not all(SHA256.fullmatch(h) for h in avisos["sha256"].values())):
            return ["ag-psd: revisão de avisos incompatível"]
        if (hashlib.sha256(dados).hexdigest() != dep.get("lock_piloto_sha256")
                or pacote.get("private") is not True
                or pacote["dependencies"] != {"ag-psd": versao}
                or itens[""]["dependencies"] != pacote["dependencies"]
                or itens["node_modules/ag-psd"]["version"] != versao):
            return ["ag-psd: manifesto ou lock divergente"]
        if (dep.get("distribuicao") != "processo_auxiliar_privado"
                or dep.get("runtime_piloto") != "node@24.24.0"
                or "node-version: '24.24.0'" not in fluxo
                or "npm ci --prefix tools/p20_export --ignore-scripts" not in fluxo):
            return ["ag-psd: runtime ou instalação do piloto divergente"]
    except (KeyError, OSError, TypeError, ValueError, AttributeError):
        return ["ag-psd: fontes do piloto ausentes ou inválidas"]
    return []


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
    if nome == "base-dub-diretas" and d["fonte"] != "docs/dependencias-diretas.csv":
        return erros + ["base-dub-diretas: inventário de origem incorreto"]
    if nome in PILOTOS_CI:
        if d["fonte"] != ".github/workflows/foundation.yml":
            return erros + [f"{nome}: workflow de origem incorreto"]
        falhas = conferir_piloto_ci(d, fonte["texto"])
        if falhas:
            return erros + falhas
    if isinstance(fonte, list):  # dependencias-diretas.csv
        if d.get("id") != "base-dub-diretas":
            erros.append(f"{nome}: fonte CSV inesperada")
        else:
            erros += conferir_base_dub(raiz, fonte, aprovadas)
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
        if not (d.get("commit") or d.get("versao") or d.get("sha256")):
            erros.append(f"{nome}: sem versão fixada")
        for campo in ("obrigacoes", "plano_b", "distribuicao"):
            if not str(d.get(campo, "")).strip():
                erros.append(f"{nome}: sem {campo}")
        if d.get("entra_em") not in etapas_plano:
            erros.append(f"{nome}: entra_em {d.get('entra_em')!r} não é etapa do plano")
    if d.get("decisao") in NO_PRODUTO + ("plano_b",) and d.get("id") != "base-dub-diretas":
        spdx = d.get("spdx")
        if spdx not in aprovadas:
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
    pendencia = d.get("pendencia")
    portao = d.get("portao_pendencia")
    resolucao = d.get("etapa_resolucao")
    if pendencia:
        if portao not in MODO_PENDENCIA:
            erros.append(f"{nome}: pendência sem classificação do portão")
        elif portao == "depois_g0":
            if (not resolucao or resolucao not in etapas_plano
                    or not depende_de(etapas_plano, resolucao, "P20")):
                erros.append(f"{nome}: pendência posterior deve apontar para etapa que depende da P20")
            if etapas_plano.get(resolucao, {}).get("status") == "concluido":
                erros.append(f"{nome}: pendência atribuída a etapa posterior já concluída")
        elif resolucao:
            erros.append(f"{nome}: pendência anterior ao G0 não usa etapa_resolucao")
    elif portao or resolucao:
        erros.append(f"{nome}: classificação sem pendência")
    if nome in ("mediapipe-face", "mediapipe-pose-maos") and d.get("decisao") == "adotar":
        erros += conferir_fichas(raiz, d)
    if nome == "mediapipe":
        try:
            manifesto = resolver(raiz, "docs/p20/mediapipe.json")
        except (OSError, ValueError, KeyError):
            manifesto = None
        erros += p20_mediapipe.validar(d, manifesto)
    if nome == "ag-psd":
        erros += conferir_exportador(raiz, d)
    if nome == "ffmpeg":
        if (d.get("distribuicao") != "executaveis_separados"
                or d.get("spdx") != "LGPL-2.1-or-later"
                or d.get("revisao_p18") != p20_ffmpeg.REVISION
                or d.get("receita_sha256") != p20_ffmpeg.RECIPE
                or d.get("sha256") != {p20_ffmpeg.SOURCE: p20_ffmpeg.SHA}):
            erros.append("ffmpeg: perfil divergente da compilação revisada")
    if nome == "psd-d-patch-p17":
        erros += p20_psd.conferir(raiz, d)
    if nome == "spout2":
        erros += conferir_cpu_spout(raiz, d, etapas_plano)
    return erros


def pose_equivalente(rel, p12, publicado):
    """Confere os dois pacotes e cada componente, sem confiar só no resumo."""
    if not isinstance(rel, dict) or rel.get("iguais") is not True:
        return False
    for chave, sha in (("1", p12), ("latest", publicado)):
        pacote = rel.get(chave)
        if not isinstance(pacote, dict) or pacote.get("sha256") != sha:
            return False
        membros = pacote.get("membros")
        if not isinstance(membros, dict) or set(membros) != {"pose_detector.tflite", "pose_landmarks_detector.tflite"}:
            return False
        if not all(isinstance(v, str) and SHA256.fullmatch(v) for v in membros.values()):
            return False
    return rel["1"]["membros"] == rel["latest"]["membros"]


def conferir_fichas(raiz: Path, d: dict) -> list[str]:
    """Mantém divergências de versão visíveis até a revisão da evidência."""
    nomes = {
        "mediapipe-face": {"face_landmarker.task": "FaceLandmarker"},
        "mediapipe-pose-maos": {"pose_lite.task": "PoseLandmarker-Lite",
                               "pose_full.task": "PoseLandmarker-Full",
                               "hand.task": "HandLandmarker-Full"},
    }
    ident = d["id"]
    fichas = d.get("fichas_modelos")
    if not isinstance(fichas, dict) or set(fichas) != set(nomes[ident]):
        return [f"{ident}: conjunto de fichas incompleto ou inesperado"]
    try:
        arquivos = resolver(raiz, d["fonte"])["baixar"]
    except (KeyError, TypeError, OSError, ValueError):
        return [f"{ident}: origem dos modelos indisponível"]
    erros = []
    for nome, slug in nomes[ident].items():
        ficha = fichas[nome]
        url = "https://huggingface.co/litert-community/MediaPipe-" + slug
        if (not isinstance(ficha, dict) or ficha.get("url") != url
                or ficha.get("spdx") != "Apache-2.0" or ficha.get("spdx") != d.get("spdx")
                or not isinstance(ficha.get("sha256_publicado"), str)
                or not SHA256.fullmatch(ficha["sha256_publicado"])):
            erros.append(f"{ident}: ficha inválida para {nome}")
            continue
        origem = arquivos.get(nome) if isinstance(arquivos, dict) else None
        if not isinstance(origem, dict) or not origem.get("sha256"):
            erros.append(f"{ident}: modelo ausente na origem para {nome}")
        elif nome == "pose_full.task":
            try:
                rel = resolver(raiz, "docs/p20/pose-full.json")
            except (KeyError, OSError, ValueError):
                rel = None
            if not pose_equivalente(rel, origem["sha256"], ficha["sha256_publicado"]):
                erros.append(f"{ident}: equivalência não comprovada para {nome}")
        elif origem["sha256"] != ficha["sha256_publicado"]:
            erros.append(f"{ident}: SHA-256 da ficha diverge para {nome}")
    return erros


def conferir_rastreio_p19(raiz: Path, dependencias: list[dict]) -> list[str]:
    """Compara o pacote de medição com a seleção dos pilotos P11 e P12."""
    try:
        pacote = resolver(raiz, "docs/p19/fontes.json")
        if pacote["stage"] != "P19" or pacote["schema_version"] != 1:
            return ["P19: manifesto de rastreamento incompatível"]
        versao = {d["id"]: d for d in dependencias}["mediapipe"]["versao"]
        p11 = resolver(raiz, "docs/p11/candidatos.json#fontes")
        corpo = resolver(raiz, "docs/p12/candidatos.json#fontes.mediapipe_modelos.baixar")
        origens = {"face_landmarker.task": p11["mediapipe_modelo"]["baixar"],
                   "pose_lite.task": corpo, "hand.task": corpo}
        erros = []
        for etapa, pacotes in (("P11", p11["mediapipe"]["pip"]), ("P19", pacote["pip"])):
            if not isinstance(pacotes, list) or not all(isinstance(x, str) for x in pacotes):
                return [f"{etapa}: lista pip inválida"]
            pins = [x for x in pacotes if re.match(r"^\s*mediapipe\b", x, re.I)]
            if pins != [f"mediapipe=={versao}"]:
                erros.append(f"{etapa}: versão do MediaPipe ausente, duplicada ou divergente da P20")
        modelos = pacote["modelos"]
        if not isinstance(modelos, dict) or set(modelos) != set(origens):
            return erros + ["P19: conjunto de modelos diferente de rosto, pose lite e mãos"]
        for nome, origem in origens.items():
            modelo = modelos[nome]
            esperado = origem[nome]
            if not isinstance(modelo, dict) or not isinstance(esperado, dict):
                erros.append(f"P19: entrada inválida para {nome}")
                continue
            url, sha = modelo.get("url"), modelo.get("sha256")
            if not isinstance(url, str) or not url or url != esperado.get("url"):
                erros.append(f"P19: URL divergente para {nome}")
            if not isinstance(sha, str) or not SHA256.fullmatch(sha) or sha != esperado.get("sha256"):
                erros.append(f"P19: SHA-256 divergente para {nome}")
        return erros
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"P19: fontes de rastreamento ausentes ou inválidas ({exc})"]


def conferir(raiz: Path = ROOT, registro: dict | None = None) -> dict:
    reg = registro if registro is not None else json.loads((raiz / "docs/p20/registro.json").read_text(encoding="utf-8"))
    etapas_plano = plano(raiz)
    pol = politica(raiz)
    erros = []
    try:
        sbom_path = raiz / "docs/licencas/sbom-windows-x64.spdx.json"
        sbom_bytes = sbom_path.read_bytes()
        lock = json.loads((raiz / "BASE.lock").read_text(encoding="utf-8"))
        sbom = json.loads(sbom_bytes)
        inventario = json.loads((raiz / "docs/licencas/inventario.json").read_text(encoding="utf-8"))
        falhas_sbom, resumo_sbom = conferir_sbom_base(lock, sbom)
        falhas_inv, resumo_inv = conferir_inventario(lock, sbom, inventario)
        erros += falhas_inv
        resumo_sbom.update(resumo_inv)
        erros += falhas_sbom
        resumo_sbom["sha256"] = hashlib.sha256(sbom_bytes).hexdigest()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        erros.append("SBOM P01: base, inventário ou lock ausente/inválido")
        resumo_sbom = None
    todas_previas = etapas_plano["P20"]["depende_de"].split(";")
    previas = [e for e in todas_previas if e.startswith("P")]
    if reg.get("schema_version") != 1 or reg.get("etapa") != "P20":
        erros.append("registro: esquema ou etapa incompatível")
    extras = set(reg.get("etapas", {})) - set(previas)
    if extras:
        erros.append(f"etapas fora das predecessoras P da P20: {sorted(extras)}")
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
    if any(not isinstance(i, str) or not i.strip() for i in ids):
        erros.append("dependência sem id válido")
        reg = {**reg, "dependencias": [d for d in reg["dependencias"]
                                      if isinstance(d.get("id"), str) and d["id"].strip()]}
        ids = [d["id"] for d in reg["dependencias"]]
    if len(ids) != len(set(ids)):
        erros.append("ids repetidos em dependencias")
    erros += conferir_rastreio_p19(raiz, reg.get("dependencias", []))
    ausentes = IDS_MINIMOS - set(ids)
    if ausentes:
        erros.append(f"dependências mínimas ausentes: {sorted(ausentes)}")
    for d in reg.get("dependencias", []):
        erros += conferir_dependencia(raiz, d, pol, etapas_plano)
        if d.get("decisao") == "candidata" and reg.get("etapas", {}).get(d.get("etapa"), {}).get("estado") == "concluida":
            erros.append(f"{d.get('id')}: candidata em etapa concluída (vira adotar, alternativa ou rejeitada)")
        if d.get("etapa") not in previas:
            erros.append(f"{d.get('id')}: etapa {d.get('etapa')} não é predecessora da P20")
    abertas = sorted(e for e in todas_previas if etapas_plano.get(e, {}).get("status") != "concluido"
                     or (e in previas and reg.get("etapas", {}).get(e, {}).get("estado") != "concluida"))
    g0 = reg.get("gate_g0", {})
    estado_g0 = g0.get("estado")
    if estado_g0 not in ("pendente", "aprovado"):
        erros.append("G0: estado inválido")
    no_produto = [d["id"] for d in reg.get("dependencias", []) if d.get("decisao") in NO_PRODUTO]
    pendencias = {d["id"]: d["pendencia"] for d in reg.get("dependencias", []) if d.get("pendencia")}
    bloqueios = {d["id"]: d["pendencia"] for d in reg.get("dependencias", [])
                 if d.get("pendencia") and d.get("portao_pendencia") != "depois_g0"}
    posteriores = {d["id"]: {"pendencia": d["pendencia"], "etapa": d.get("etapa_resolucao")}
                   for d in reg.get("dependencias", [])
                   if d.get("pendencia") and d.get("portao_pendencia") == "depois_g0"}
    candidatas = [d["id"] for d in reg.get("dependencias", []) if d.get("decisao") == "candidata"]
    if estado_g0 == "aprovado":
        if abertas:
            erros.append(f"G0 aprovado com etapas abertas: {abertas}")
        if not isinstance(g0.get("aprovado_por"), str) or not g0["aprovado_por"].strip():
            erros.append("G0 aprovado sem quem")
        try:
            if date.fromisoformat(g0.get("data", "")).isoformat() != g0["data"]:
                raise ValueError("data não canônica")
        except (KeyError, TypeError, ValueError):
            erros.append("G0 aprovado sem data ISO válida")
        if candidatas:
            erros.append(f"G0 aprovado com candidatas: {candidatas}")
        if bloqueios:
            erros.append(f"G0 aprovado com pendências anteriores ao gate: {sorted(bloqueios)}")
    elif g0.get("aprovado_por") or g0.get("data"):
        erros.append("G0 pendente com metadados de aprovação")
    return {"erros": erros, "etapas_abertas": abertas, "no_produto": no_produto, "candidatas": candidatas,
            "pendencias": pendencias, "bloqueios_g0": bloqueios, "pendencias_posteriores": posteriores,
            "sbom_base": resumo_sbom,
            "pronto_para_g0": not erros and not abertas and not candidatas and not bloqueios,
            "g0": estado_g0}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--output", type=Path)
    p.add_argument("--require-ready", action="store_true",
                   help="exige prontidão para G0; saída 2 se consistente mas bloqueado")
    a = p.parse_args(argv)
    r = conferir()
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto + "\n", encoding="utf-8")
    print(texto)
    if r["erros"]:
        return 1
    return 2 if a.require_ready and not r["pronto_para_g0"] else 0


if __name__ == "__main__":
    sys.exit(main())
