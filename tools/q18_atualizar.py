#!/usr/bin/env python3
"""Q18 (rascunho): atualizar e voltar de versão sem perder configurações nem projetos.

Critério da etapa: "Preservar configurações e projetos; desinstalar sem perda".

Como a J06 instala (Inno, sem administrador, em %LOCALAPPDATA%\\Programs\\InochiVTuber) e o editor
guarda a configuração fora da pasta do programa (%APPDATA%\\.inochi-creator), o risco não é o
instalador apagar a configuração: é sobrar arquivo de outra versão na pasta do programa (uma DLL
velha carregada pela versão nova, ou o contrário ao voltar). Por isso o instalador da J06 grava
ARQUIVOS.txt com o que pôs, e o próximo instalador apaga exatamente essa lista antes de copiar.

Subcomandos:
  versoes --staging S --saida D   do staging da J06, monta duas versões que diferem como versões de
                                  verdade (a antiga tem um arquivo que a nova tirou; a nova tem um
                                  que a antiga não tem) e compila o Inno de cada uma (Windows)
  testar  --saida D --modelo Aka.inx --output r.json
                                  na conta comum da Q17 ("Júlia Teste"): instala a antiga, abre o
                                  projeto, atualiza para a nova, abre, volta para a antiga, abre e
                                  desinstala. Em cada passo confere a pasta contra o manifesto da
                                  versão, a configuração dela (com uma chave que o editor não conhece)
                                  e o projeto (pelo SHA-256)
  (sem subcomando) regras: monta as duas versões de um staging de exemplo e confere listas e scripts
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import j06_instalador as j6  # noqa: E402

ANTIGA, NOVA = "0.9.0-q18-antiga", "0.9.1-q18-nova"
SO_NA_ANTIGA = "leia-me-da-versao-antiga.txt"     # tirado na nova
SO_NA_NOVA = "novidades-da-versao-nova.txt"       # novo na nova
MARCA = {"q18_marca": "nao apagar"}               # chave que o editor não conhece: tem de sobreviver
NAO_SAO_DO_PACOTE = {"unins000.exe", "unins000.dat", "anotacoes do usuario.txt"}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def versao(staging: Path, destino: Path, nome: str) -> dict:
    """Cópia do staging com os arquivos que mudam de uma versão para outra, lista e manifesto refeitos."""
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(staging, destino)
    (destino / j6.LISTA).unlink(missing_ok=True)
    if nome == ANTIGA:
        (destino / SO_NA_ANTIGA).write_text("versão antiga\n", encoding="utf-8")
    else:
        (destino / SO_NA_NOVA).write_text("versão nova\n", encoding="utf-8")
    m = json.loads((staging / "MANIFESTO.json").read_text(encoding="utf-8"))
    m["versao"] = nome
    m["arquivos"] = j6.listar(destino)
    (destino / "MANIFESTO.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return m


def versoes(staging: Path, saida: Path, compilar: bool = True) -> dict:
    rel = {}
    for nome, pasta in ((ANTIGA, "antiga"), (NOVA, "nova")):
        st = saida / pasta / "staging"
        m = versao(staging, st, nome)
        rel[pasta] = {"versao": nome, "arquivos": len(m["arquivos"])}
        if compilar:
            c = j6.compilar(st, saida / pasta, nome, tipos=("inno",))["inno"]
            rel[pasta].update(estado=c["estado"], instalador=c.get("instalador"), mib=c.get("mib"),
                              saida_compilador=c.get("saida"))
        else:
            j6.escrever_scripts(st, saida / pasta, nome)
    return rel


def lista_instalada(destino: Path) -> list[str]:
    p = destino / j6.LISTA
    if not p.is_file():
        return []
    return [l.strip().replace("\\", "/") for l in p.read_text(encoding="utf-8-sig").splitlines() if l.strip()]


def sobras(destino: Path, manifesto: dict) -> list[str]:
    """Arquivos na pasta que a versão instalada não pôs (fora o desinstalador e o arquivo do usuário)."""
    esperados = set(manifesto["arquivos"]) | {"MANIFESTO.json"}
    return sorted(a for a in (p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file())
                  if a not in esperados and a not in NAO_SAO_DO_PACOTE)


def conferir_passo(destino: Path, manifesto: dict, settings: Path, projeto: Path, projeto_sha: str,
                   usuario: Path) -> dict:
    r: dict = {"erros": [f"pasta: {e}" for e in j6.conferir_instalado(destino, manifesto)]}
    instalado = json.loads((destino / "MANIFESTO.json").read_text(encoding="utf-8")) \
        if (destino / "MANIFESTO.json").is_file() else {}
    r["versao_na_pasta"] = instalado.get("versao")
    if r["versao_na_pasta"] != manifesto["versao"]:
        r["erros"].append(f"versão na pasta {r['versao_na_pasta']}, esperada {manifesto['versao']}")
    r["sobras"] = sobras(destino, manifesto)
    if r["sobras"]:
        r["erros"].append(f"sobrou arquivo de outra versão: {r['sobras'][:5]}")
    r["erros"] += _preservados(settings, projeto, projeto_sha, usuario)
    return r


def _preservados(settings: Path, projeto: Path, projeto_sha: str, usuario: Path | None) -> list[str]:
    erros = []
    try:
        cfg = json.loads(settings.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        cfg = {}
        erros.append(f"configuração ilegível ou apagada: {e.__class__.__name__}")
    if cfg and any(cfg.get(k) != v for k, v in MARCA.items()):
        erros.append("a configuração perdeu a chave que o editor não conhece")
    if cfg and cfg.get("hasDoneQuickSetup") is not True:
        erros.append("a configuração voltou ao padrão (primeira configuração de novo)")
    if not projeto.is_file() or sha256(projeto) != projeto_sha:
        erros.append("o projeto sumiu ou mudou")
    if usuario is not None and not usuario.is_file():
        erros.append("o arquivo do usuário na pasta do programa sumiu")
    return erros


def testar(saida: Path, modelo: Path) -> dict:
    import a06_open_models as opener
    import q17_windows_limpo as q17
    mans = {p: json.loads((saida / p / "staging/MANIFESTO.json").read_text(encoding="utf-8")) for p in ("antiga", "nova")}
    inst = {p: saida / p / f"{j6.NOME}-instalar-inno.exe" for p in ("antiga", "nova")}
    rel: dict = {"usuario": q17.USUARIO, "passos": []}
    erros: list[str] = []
    c = q17.criar_conta()
    rel.update(conta_criada=c["conta_criada"], administradora=c["administradora"])
    if "erro" in c:
        return {**rel, "erros": [c["erro"]], "resultado": "reprovado"}
    try:
        projetos = q17.PASTA_MODELO / "Projetos Ação"
        projetos.mkdir(parents=True, exist_ok=True)
        projeto = projetos / "meu projeto.inx"
        shutil.copy2(modelo, projeto)
        projeto_sha = sha256(projeto)
        destino = settings = usuario = None
        for n, (qual, abrir) in enumerate((("antiga", True), ("nova", True), ("antiga", True)), 1):
            nome = {1: "instalar a antiga", 2: "atualizar para a nova", 3: "voltar para a antiga"}[n]
            p: dict = {"passo": nome}
            p["instalar_s"], p["instalar_codigo"], e = q17.instalar_como_ela(inst[qual])
            p["erros"] = e
            if destino is None:
                perfil = q17._perfil()
                destino = perfil / "AppData/Local/Programs" / j6.NOME if perfil else None
                if not destino or not destino.is_dir():
                    raise RuntimeError(f"o instalador não criou a pasta padrão ({destino})")
                rel["pasta"] = str(destino)
                # a configuração padrão dela (sem INOCHI_CONFIG_PATH), como a de quem já usou o editor
                settings = perfil / "AppData/Roaming/.inochi-creator/settings.json"
                settings.parent.mkdir(parents=True, exist_ok=True)
                settings.write_text(json.dumps({**opener.SETTINGS, **MARCA}), encoding="utf-8")
                usuario = destino / "anotacoes do usuario.txt"
                usuario.write_text("não apagar", encoding="utf-8")
                rel["configuracao"] = str(settings)
            p["lista_instalada"] = len(lista_instalada(destino))
            cp = conferir_passo(destino, mans[qual], settings, projeto, projeto_sha, usuario)
            p["erros"] += cp.pop("erros")
            p.update(cp)
            if abrir:
                a = q17.abrir_como_ela(destino, saida / qual / "staging", projeto, None,
                                       q17.PASTA_MODELO / f"editor-saida-{n}.txt", fechar_com_calma=True)
                p["abriu_s"] = a["abriu_s"]
                p["fechou_pela_janela"] = a.get("fechou_pela_janela")
                p["titulos"] = a["titulos"]
                if a["abriu_s"] is None:
                    p["erros"].append(f"o projeto não abriu depois de {nome}")
                # o editor gravou a configuração ao fechar: a chave desconhecida e o projeto continuam
                p["erros"] += [f"depois de abrir: {e}" for e in _preservados(settings, projeto, projeto_sha, usuario)]
            rel["passos"].append(p)
            erros += [f"{nome}: {e}" for e in p["erros"]]
        t = q17.desinstalar_como_ela(destino)
        sobrou = sorted(x.relative_to(destino).as_posix() for x in destino.rglob("*")) if destino.exists() else []
        fim = {"passo": "desinstalar", "desinstalar_s": t, "sobrou": sobrou,
               "erros": _preservados(settings, projeto, projeto_sha, None)}
        if sobrou != ["anotacoes do usuario.txt"]:
            fim["erros"].append(f"depois de desinstalar sobrou {sobrou[:5]} (só o arquivo do usuário podia ficar)")
        rel["passos"].append(fim)
        erros += [f"desinstalar: {e}" for e in fim["erros"]]
    except (RuntimeError, OSError) as e:
        erros.append(str(e))
    finally:
        q17.apagar_conta()
        shutil.rmtree(q17.PASTA_MODELO, ignore_errors=True)
    if rel.get("administradora"):
        erros.append("a conta de teste ficou com administrador: o teste não vale")
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


# ------------------------------------------------------------------ regras (todo CI)

def conferir() -> list[str]:
    erros = []
    with tempfile.TemporaryDirectory() as d:
        st = Path(d) / "stage"
        (st / "licencas").mkdir(parents=True)
        for rel in ("inochi-creator.exe", "SDL2.dll", "licencas/LICENSE.txt", "Ação com acento.dll"):
            (st / rel).write_bytes(rel.encode())
        (st / "MANIFESTO.json").write_text(json.dumps({"nome": j6.NOME, "versao": "x", "arquivos": j6.listar(st)}),
                                           encoding="utf-8")
        versoes(st, Path(d) / "v", compilar=False)
        la = lista_instalada(Path(d) / "v/antiga/staging")
        ln = lista_instalada(Path(d) / "v/nova/staging")
        if SO_NA_ANTIGA not in la or SO_NA_ANTIGA in ln or SO_NA_NOVA not in ln or SO_NA_NOVA in la:
            erros.append("as listas das versões não têm o arquivo que mudou")
        for nome in (j6.LISTA, "MANIFESTO.json", "Ação com acento.dll", "licencas/LICENSE.txt"):
            if nome not in la:
                erros.append(f"{nome} fora da lista (não seria apagado ao trocar de versão)")
        raw = (Path(d) / "v/antiga/staging" / j6.LISTA).read_bytes()
        if not raw.startswith(b"\xef\xbb\xbf") or b"\\" not in raw:
            erros.append("ARQUIVOS.txt precisa de BOM UTF-8 e barra do Windows (o Inno lê assim)")
        m = json.loads((Path(d) / "v/nova/staging/MANIFESTO.json").read_text(encoding="utf-8"))
        if m["versao"] != NOVA or SO_NA_NOVA not in m["arquivos"] or "MANIFESTO.json" in m["arquivos"]:
            erros.append("manifesto da nova errado")
        iss = (Path(d) / "v/nova" / f"{j6.NOME}.iss").read_text(encoding="utf-8-sig")
        if "ssInstall" not in iss or "DeleteFile(Base + Lista[I])" not in iss or "Pos('..', Lista[I]) = 0" not in iss:
            erros.append("o script do Inno não apaga a lista da versão instalada (ou aceita '..')")
        if "DelTree" in iss or "filesandordirs" in iss:
            erros.append("o script do Inno apaga em bloco (levaria arquivo do usuário)")
    return erros


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    v = sub.add_parser("versoes")
    v.add_argument("--staging", type=Path, required=True)
    v.add_argument("--saida", type=Path, required=True)
    v.add_argument("--output", type=Path)
    t = sub.add_parser("testar")
    t.add_argument("--saida", type=Path, required=True)
    t.add_argument("--modelo", type=Path, required=True)
    t.add_argument("--output", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "versoes":
        rel = versoes(a.staging, a.saida)
        erros = [f"{k}: {x['estado']}" for k, x in rel.items() if x.get("estado") != "ok"]
    elif a.cmd == "testar":
        rel = testar(a.saida, a.modelo.resolve())
        erros = rel["erros"]
    else:
        erros = conferir()
        rel = {"q18": "ok" if not erros else "falhou", "erros": erros}
    texto = json.dumps(rel, ensure_ascii=True, indent=1)
    if getattr(a, "output", None):
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(texto + "\n", encoding="utf-8")
    print(texto)
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
