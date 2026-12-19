#!/usr/bin/env python3
"""P17 (parte do Claude): o leitor de PSD que o editor usa hoje (psd-d, BASE.lock) contra os PSDs
do piloto do Codex e contra um PSD com grupos, mistura e máscara.

O piloto do Codex (branch codex/p17-piloto-psd, commit 1fce819f) compara ag-psd, PhotoshopAPI,
PSD SDK e GIMP, mas não o psd-d, que é o que o importador do editor chama. Pela regra A07 da
auditoria, trocar a ferramenta original exige mostrar o limite dela; é o que este teste mede, sem
mexer no piloto (só o executa, a partir de uma cópia).

Passos:
1. compila tools/p17_psdd/psdd_ler.d com o psd-d fixado, como o editor (-release -O);
2. roda o tools/p17/benchmark.py do piloto (ag-psd e PhotoshopAPI gravam 3 documentos cada);
3. lê cada PSD com o psd-d duas vezes, em processos separados: só a estrutura (--so-verificar)
   e completo (extrai os pixels, como o editor); uma queda do processo é registrada, não escondida;
4. compara as camadas lidas com a referência do piloto (o mesmo `diff` dele);
5. grava com o ag-psd um PSD com grupos, grupo oculto, grupo com mistura, modos de mistura e uma
   máscara (tools/p17_psdd/grupos.cjs) e compara a montagem do editor com o esperado.

O resultado é travado em CARACTERIZACAO: cada comportamento medido (exato, queda, perda) tem de
se repetir. Uma mudança, para melhor ou pior, reprova e precisa ser revista aqui.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import pinned_deps  # noqa: E402

PILOTO_PREFIXO = "1fce819f"
WINDOWS = os.name == "nt"
EXE = "psdd_ler.exe" if WINDOWS else "psdd_ler"

# Comportamento medido do psd-d 0.6.3 (Linux local e CI). Chave: arquivo; valor: o que se espera.
#   exato: lido igual à referência; queda_zip: o processo morre ao extrair (compressão ZIP, que o
#   psd-d não conhece); estrutura sempre lida sem extrair.
CARACTERIZACAO = {
    "camadas-ag-psd.psd": "exato", "limites-ag-psd.psd": "exato", "nome-longo-ag-psd.psd": "exato",
    "camadas-photoshopapi.psd": "queda_zip", "limites-photoshopapi.psd": "queda_zip",
    "nome-longo-photoshopapi.psd": "queda_zip",
}
# Montagem do PSD de grupos: o que difere do PSD de verdade (achados travados).
ACHADOS_GRUPOS = {
    "queda_com_mascara": True,          # a camada com máscara derruba a extração (5 canais)
    "oculto_por_grupo_aparece": ["/Cabeça/Boca/lábio"],
    "mistura_perdida": {"/brilho": "Hue"},
}
# Com a correção proposta (patches/psd-d/): ZIP e máscara passam a ser lidos; grupo oculto e Hue são
# do importador do editor, não do psd-d, e seguem iguais.
PATCH = ROOT / "patches/psd-d/0001-zip-mascara-alfa.patch"
#   igual_ao_ag_psd: o arquivo do PhotoshopAPI traz a camada base deslocada (-1, -1) — o escritor
#   grava assim, e o ag-psd e o próprio PhotoshopAPI leem a mesma coisa; o psd-d tem de achar as
#   mesmas diferenças que o leitor ag-psd do piloto, nem mais nem menos.
CARACTERIZACAO_CORRIGIDO = {**{k: "exato" for k in CARACTERIZACAO},
                            "camadas-photoshopapi.psd": "igual_ao_ag_psd", "limites-photoshopapi.psd": "igual_ao_ag_psd"}
ACHADOS_GRUPOS_CORRIGIDO = {**ACHADOS_GRUPOS, "queda_com_mascara": False}


def run(cmd: list, timeout: float = 120, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, **kw)


def compilar(psd_d: Path, saida: Path, patch: Path | None = None) -> dict:
    lock = pinned_deps.load_lock(ROOT / "BASE.lock")
    dep = next(d for d in lock["dub_dependencies"] if d["name"] == "psd-d")
    commit = pinned_deps.git(psd_d, "rev-parse", "HEAD")
    if not pinned_deps.checkout_matches(psd_d, dep):
        raise SystemExit(f"psd-d em {psd_d} ({commit}) não é o do BASE.lock")
    extra = {}
    if patch:
        # cópia própria: o checkout do BASE.lock (e o build oficial) não mudam
        copia = saida.parent / "psd-d-corrigido"
        shutil.copytree(psd_d / "source", copia / "source")
        r = run(["git", "apply", "--whitespace=nowarn", patch], cwd=copia)
        if r.returncode:
            raise SystemExit("patch do psd-d não aplicou:\n" + r.stderr)
        extra = {"patch": patch.relative_to(ROOT).as_posix(),
                 "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest()}
        psd_d = copia
    cmd = ["ldc2", "-i", "-release", "-O", f"-I{psd_d / 'source'}", str(ROOT / "tools/p17_psdd/psdd_ler.d"),
           f"-of={saida}"]
    r = run(cmd, timeout=600)
    if r.returncode:
        raise SystemExit("compilação do psdd_ler falhou:\n" + r.stdout + r.stderr)
    return {"psd_d_commit": commit, "comando": cmd, **extra}


def ler(exe: Path, psd: Path, saida: Path, so_estrutura: bool) -> dict:
    cmd = [exe, "read", psd, saida] + (["--so-verificar"] if so_estrutura else [])
    r = run(cmd, timeout=60)
    res = {"codigo_saida": r.returncode, "stderr": r.stderr[-400:]}
    if r.returncode == 0 and saida.is_file():
        res["documento"] = json.loads(saida.read_text(encoding="utf-8"))
    return res


def piloto(dir_piloto: Path, saida: Path) -> dict:
    """Roda o benchmark do Codex a partir de uma cópia; devolve o módulo (para o diff) e o log."""
    copia = saida / "piloto-codex"
    shutil.copytree(dir_piloto / "tools/p17", copia / "tools/p17")
    r = run([sys.executable, copia / "tools/p17/benchmark.py", saida / "psds"], timeout=600)
    spec = importlib.util.spec_from_file_location("p17_benchmark", copia / "tools/p17/benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    leituras = {}
    for linha in r.stdout.splitlines():
        if linha.startswith("{'fixture'"):
            d = ast.literal_eval(linha)
            leituras[(d["fixture"], d["writer"], d["reader"])] = d["differences"]
    return {"modulo": mod, "codigo_saida": r.returncode, "log": (r.stdout + r.stderr)[-2000:], "leituras": leituras}


# Pixels que o grupos.cjs grava em cada camada (6x5, semente por nome; mesma fórmula do pixels() de lá).
SEMENTES_GRUPOS = {"fundo": 1, "sombra": 20, "olho": 30, "lábio": 40, "luz": 50, "brilho": 60}


def pixels_grupos(w: int, h: int, semente: int) -> str:
    return bytes(b for i in range(w * h)
                 for b in ((semente + i * 7) % 256, (semente * 3 + i) % 256, (semente + 91) % 256, 255)).hex()


def conferir_pixels_grupos(doc: dict) -> list[str]:
    """Camadas do PSD de grupos cujos pixels extraídos não batem com os gravados (inclui a com máscara)."""
    lidas = {c["name"]: c for c in doc.get("layers", [])}
    erradas = [n for n in SEMENTES_GRUPOS if n not in lidas]
    for n, c in lidas.items():
        if n in SEMENTES_GRUPOS and c.get("rgba") != pixels_grupos(c["width"], c["height"], SEMENTES_GRUPOS[n]):
            erradas.append(n)
    return sorted(erradas)


def comparar_grupos(doc: dict, esperado: list[dict]) -> dict:
    arv = {a["caminho"]: a for a in doc["arvore"]}
    res = {"faltando": [e["caminho"] for e in esperado if e["caminho"] not in arv],
           "a_mais": sorted(set(arv) - {e["caminho"] for e in esperado}),
           "grupo_errado": [e["caminho"] for e in esperado if e["caminho"] in arv and arv[e["caminho"]]["grupo"] != e["grupo"]],
           "mistura_lida_errada": [e["caminho"] for e in esperado if e["caminho"] in arv
                                   and arv[e["caminho"]]["mistura_psd"].lower() != e["mistura_psd"].lower()],
           "oculto_por_grupo_aparece": [c for c, a in arv.items() if a["visivel_no_editor"] and not a["visivel_no_psd"]
                                        and not a["grupo"]],
           "mistura_perdida": {c: a["mistura_psd"] for c, a in arv.items()
                               if a["mistura_psd"] not in ("Normal", "PassThrough") and a["mistura_no_editor"] == "Normal"},
           "composites": [c for c, a in arv.items() if a["vira_composite"]],
           "mascaras": [c for c, a in arv.items() if a["mascaras"]]}
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--psd-d", type=Path, required=True, help="checkout do psd-d do BASE.lock")
    ap.add_argument("--piloto", type=Path, required=True, help="checkout do piloto do Codex (1fce819f)")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--corrigido", action="store_true",
                    help="aplica patches/psd-d/ numa cópia do psd-d e confere que ZIP e máscara passam a ler")
    a = ap.parse_args(argv)
    caract = CARACTERIZACAO_CORRIGIDO if a.corrigido else CARACTERIZACAO
    achados_grupos = ACHADOS_GRUPOS_CORRIGIDO if a.corrigido else ACHADOS_GRUPOS
    if a.work.exists():
        ap.error("use uma pasta de trabalho nova")
    a.work.mkdir(parents=True)
    commit_piloto = pinned_deps.git(a.piloto, "rev-parse", "HEAD")
    rel = {"etapa": "P17", "parte": "psd-d (leitor do editor)", "piloto_codex_commit": commit_piloto,
           "versao_psd_d": "corrigido" if a.corrigido else "BASE.lock", "problemas": []}
    if not commit_piloto.startswith(PILOTO_PREFIXO):
        rel["problemas"].append(f"piloto em {commit_piloto}, esperado {PILOTO_PREFIXO}")
    exe = a.work / EXE
    rel["build"] = compilar(a.psd_d, exe, PATCH if a.corrigido else None)
    p = piloto(a.piloto, a.work)
    rel["piloto_codigo_saida"] = p["codigo_saida"]
    rel["piloto_log"] = p["log"]
    psds = a.work / "psds"
    rel["arquivos"] = {}
    for nome, esperado in sorted(caract.items()):
        psd = psds / nome
        linha = {"esperado": esperado}
        if not psd.is_file():
            linha["resultado"] = "sem_arquivo"
            rel["problemas"].append(f"{nome}: o piloto não gravou")
            rel["arquivos"][nome] = linha
            continue
        linha["sha256"] = hashlib.sha256(psd.read_bytes()).hexdigest()
        est = ler(exe, psd, a.work / (psd.stem + "-estrutura.json"), True)
        comp = ler(exe, psd, a.work / (psd.stem + "-psd-d.json"), False)
        doc_est = est.get("documento") or {}
        linha["estrutura_lida"] = est["codigo_saida"] == 0
        linha["compressoes"] = sorted({c for e in doc_est.get("editor", []) for c in e["compressoes"]})
        linha["extracao_codigo_saida"] = comp["codigo_saida"]
        if comp["codigo_saida"] == 0:
            fixture = psd.stem.replace("-ag-psd", "").replace("-photoshopapi", "")
            ref = json.loads((psds / f"{fixture}.json").read_text(encoding="utf-8"))
            linha["diferencas"] = p["modulo"].diff(ref, comp["documento"])
            linha["resultado"] = "exato" if not linha["diferencas"] else "diferente"
            escritor = "photoshopapi" if "photoshopapi" in psd.stem else "ag-psd"
            ag = p["leituras"].get((fixture, escritor, "ag-psd"))
            linha["diferencas_leitor_ag_psd"] = ag
            if linha["resultado"] == "diferente" and ag is not None and sorted(ag) == sorted(linha["diferencas"]):
                linha["resultado"] = "igual_ao_ag_psd"
        else:
            linha["resultado"] = "queda_zip" if linha["compressoes"] and max(linha["compressoes"]) > 1 else "queda"
        if linha["resultado"] != esperado:
            rel["problemas"].append(f"{nome}: {linha['resultado']}, caracterizado como {esperado}")
        rel["arquivos"][nome] = linha
        print(json.dumps({"arquivo": nome, **{k: linha.get(k) for k in ("resultado", "compressoes", "extracao_codigo_saida")}},
                         ensure_ascii=False), flush=True)
    # PSD com grupos, mistura e máscara
    gpsd, gesp = a.work / "grupos.psd", a.work / "grupos-esperado.json"
    r = run(["node", ROOT / "tools/p17_psdd/grupos.cjs", gpsd, gesp])
    if r.returncode:
        rel["problemas"].append("grupos.cjs falhou: " + r.stderr[-400:])
    else:
        est = ler(exe, gpsd, a.work / "grupos-estrutura.json", True)
        comp = ler(exe, gpsd, a.work / "grupos-psd-d.json", False)
        g = comparar_grupos(est["documento"], json.loads(gesp.read_text(encoding="utf-8"))) if est.get("documento") else {}
        g["extracao_codigo_saida"] = comp["codigo_saida"]
        controle = ler(exe, a.work / "grupos-sem-mascara.psd", a.work / "grupos-sem-mascara-psd-d.json", False)
        g["controle_sem_mascara_codigo_saida"] = controle["codigo_saida"]
        g["queda_com_mascara"] = comp["codigo_saida"] != 0 and bool(g.get("mascaras")) and controle["codigo_saida"] == 0
        if comp.get("documento"):
            g["pixels_errados"] = conferir_pixels_grupos(comp["documento"])
            if g["pixels_errados"]:
                rel["problemas"].append(f"grupos: pixels diferentes do gravado em {g['pixels_errados']}")
        rel["grupos"] = g
        for k in ("faltando", "a_mais", "grupo_errado", "mistura_lida_errada"):
            if g.get(k):
                rel["problemas"].append(f"grupos: {k} {g[k]}")
        for k, v in achados_grupos.items():
            if g.get(k) != v:
                rel["problemas"].append(f"grupos: {k} = {g.get(k)!r}, caracterizado como {v!r}")
        print(json.dumps({"grupos": {k: g.get(k) for k in ("queda_com_mascara", "pixels_errados", "oculto_por_grupo_aparece",
                                                           "mistura_perdida", "composites", "extracao_codigo_saida")}},
                         ensure_ascii=False), flush=True)
    rel["achados"] = [
        "psd-d não lê camada com compressão ZIP (2 e 3): assert(0) no build de release vira instrução ilegal e o "
        "editor fecha sem mensagem (o catch (Exception) do importador não pega). O PhotoshopAPI grava ZIP por padrão.",
        "camada com máscara de camada (5 canais) derruba a extração (índice fora do vetor; no release, acesso "
        "fora da memória). Máscara é comum em arte real.",
        "grupo oculto não esconde as camadas dentro dele no editor: a peça recebe só a visibilidade da própria camada.",
        "modo de mistura fora da tabela do importador (ex.: Hue) vira Normal sem aviso.",
    ]
    if a.corrigido:
        rel["achados"][:2] = [
            "com o patch, ZIP (2 e 3) é lido: pixels iguais à referência; nos dois arquivos do PhotoshopAPI a camada "
            "base sai em (-1, -1) porque o escritor grava assim (o ag-psd e o próprio PhotoshopAPI leem igual).",
            "com o patch, a camada com máscara é extraída sem cair e com os pixels certos (a máscara é ignorada, "
            "como o importador já fazia). O patch também faz camada sem canal de transparência sair opaca (antes saía "
            "com alfa 0); isso não tem PSD de teste próprio.",
        ]
    rel["aprovado"] = not rel["problemas"]
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(rel, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"aprovado": rel["aprovado"], "problemas": rel["problemas"]}, ensure_ascii=False))
    return 0 if rel["aprovado"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
