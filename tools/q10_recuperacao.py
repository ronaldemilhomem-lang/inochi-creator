#!/usr/bin/env python3
"""Q10 (rascunho): recuperação — disco cheio, programa fechado à força e projeto original intacto.

Critério da etapa: "Disco cheio, processo morto e projeto original intacto".

O editor salva escrevendo `<projeto>.inx.swp` e trocando pelo projeto (rename). A Q10 confere isso
no programa de verdade e lista o que o código não cobre (docs/q10/lacunas.json: cópia automática
pelo nome, apagada antes de salvar, restaurar sem cópia, sem gravar no disco antes de trocar).

Subcomandos (Windows, editor de automação da A06 com o Mesa):
  matar  --out-dir OUT --modelo Midori.inx --output r.json
         salva o projeto por cima dele mesmo e mata o editor (TerminateProcess, como queda de
         energia do programa) em vários pontos da gravação: logo que o .swp aparece, com 25%, 50%,
         75% e 95% do tamanho, e logo depois da troca. Depois de cada morte o projeto tem de ser o
         original ou o novo inteiro, e abrir (leitor do .inx da A06)
  disco-cheio --out-dir OUT --modelo Aka.inx --output r.json
         num disco virtual de 64 MB quase cheio (diskpart, precisa de administrador): salvar tem de
         falhar sem estragar o original e sem derrubar o editor; depois de liberar espaço, salvar
         de novo tem de dar certo
  (sem subcomando) regras: lacunas citam o código atual; salvar continua por .swp + rename
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import b05_desfazer as b5  # noqa: E402

LACUNAS = ROOT / "docs/q10/lacunas.json"
EXE = "inochi-creator-automacao.exe"
PASTA = "Projeto Recuperação"
NOME = "meu projeto.inx"
PONTOS = (("swp_apareceu", 0.0), ("swp_25", 0.25), ("swp_50", 0.5), ("swp_75", 0.75), ("swp_95", 0.95),
          ("depois_da_troca", None))


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copiar(origem: Path, destino: Path) -> None:
    """Cópia gravável: os modelos do CI ficam só-leitura (tools/fixtures.py) e copy2 levaria isso
    junto; o editor não consegue trocar um arquivo só-leitura (e a Q10 mediria isso, não a queda)."""
    if destino.exists():
        os.chmod(destino, stat.S_IWRITE | stat.S_IREAD)
    shutil.copyfile(origem, destino)
    os.chmod(destino, stat.S_IWRITE | stat.S_IREAD)


def resumo(p: Path) -> dict | None:
    """Abre o .inx com o leitor da A06 (cabeçalho, JSON do puppet e texturas): None se não abre."""
    import inx_inspect
    try:
        rep = inx_inspect.inspect(p.read_bytes())
    except Exception:  # noqa: BLE001 - arquivo estragado é exatamente o que se procura
        return None
    return {k: rep[k] for k in ("nodes", "parameters", "textures")}


def classificar(projeto: Path, original: str, ref: dict | None) -> dict:
    """original / novo (inteiro: abre e tem os mesmos nós, parâmetros e texturas) / estragado / sumiu."""
    if not projeto.is_file():
        return {"estado": "sumiu"}
    if sha256(projeto) == original:
        return {"estado": "original"}
    r = resumo(projeto)
    if r is not None and r == ref:
        return {"estado": "novo"}
    return {"estado": "estragado", "resumo": r, "bytes": projeto.stat().st_size}


# ------------------------------------------------------------------ editor de automação

def _app(out_dir: Path, work: Path) -> Path:
    import a06_open_models as opener
    opener.prepare_app(out_dir, work, True, EXE)
    return work / "app"


def _rodar(app: Path, work: Path, passos: list[dict]) -> tuple[subprocess.Popen, Path]:
    import a06_open_models as opener
    cfg = work / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    # sem cópia automática: o teste mede o salvar da pessoa, não o do relógio
    (cfg / "settings.json").write_text(json.dumps({**opener.SETTINGS, "AutosaveEnabled": False}), encoding="utf-8")
    rel, rot = work / "automacao.json", work / "roteiro.json"
    rel.unlink(missing_ok=True)
    rot.write_text(json.dumps({"saida": str(rel), "passos": passos}), encoding="utf-8")
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(cfg), IVT_AUTOMACAO=str(rot), GALLIUM_DRIVER="llvmpipe")
    log = open(work / "editor-saida.txt", "wb")  # noqa: SIM115 - fica aberto com o processo
    p = subprocess.Popen([str(app / EXE)], cwd=app, env=env, stdout=log, stderr=subprocess.STDOUT)
    log.close()
    return p, rel


def _saida(work: Path) -> str:
    try:
        return (work / "editor-saida.txt").read_text(encoding="utf-8", errors="replace")[-800:]
    except OSError:
        return ""


def _passos(rel: Path) -> list[dict]:
    try:
        return json.loads(rel.read_text(encoding="utf-8")).get("passos", [])
    except (OSError, ValueError):
        return []


def _salvar(projeto: Path, depois: list[dict] | None = None) -> list[dict]:
    return [{"acao": "abrir", "arquivo": str(projeto)}, {"acao": "esperar", "quadros": 30},
            {"acao": "salvar_como", "arquivo": str(projeto)}] + (depois or [{"acao": "esperar", "quadros": 60}])


def matar(out_dir: Path, modelo: Path, limite=300.0) -> dict:
    rel: dict = {"rodadas": []}
    erros: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ivt-q10-") as td:
        work = Path(td)
        app = _app(out_dir, work / "mesa")
        base = work / PASTA
        base.mkdir()
        projeto = base / NOME
        swp = projeto.with_name(projeto.name + ".swp")
        original = sha256(modelo)
        # diagnóstico: onde salvar dá certo (pasta sem acento, pasta com acento, por cima do aberto)
        copiar(modelo, projeto)
        (work / "ascii").mkdir()
        alvos = {"pasta_sem_acento_novo": work / "ascii" / "novo.inx", "pasta_com_acento_novo": base / "outro nome.inx",
                 "por_cima_do_aberto": projeto}
        p, r = _rodar(app, work / "diag", [{"acao": "abrir", "arquivo": str(projeto)}, {"acao": "esperar", "quadros": 30}]
                      + [{"acao": "salvar_como", "arquivo": str(a)} for a in alvos.values()]
                      + [{"acao": "esperar", "quadros": 30}])
        try:
            p.wait(timeout=limite)
        except subprocess.TimeoutExpired:
            p.kill()
        sal = [x for x in _passos(r) if x.get("acao") == "salvar_como"]
        rel["diagnostico"] = {k: (sal[i].get("ok") if i < len(sal) else None) for i, k in enumerate(alvos)}
        rel["diagnostico"]["swp_sobrou"] = sorted(x.name for x in list(base.glob("*.swp")) + list((work / "ascii").glob("*.swp")))
        rel["diagnostico"]["editor_saida"] = _saida(work / "diag")
        (base / "outro nome.inx").unlink(missing_ok=True)
        # calibração: uma gravação inteira, sem matar (tamanho e tempo do .swp)
        copiar(modelo, projeto)
        swp.unlink(missing_ok=True)
        p, r = _rodar(app, work / "cal", _salvar(projeto))
        t0, visto, fim_swp, t_pedido = time.monotonic(), None, None, None
        while p.poll() is None and time.monotonic() - t0 < limite:
            if t_pedido is None and len(_passos(r)) >= 2:
                t_pedido = time.monotonic()   # abriu e esperou: o próximo passo é salvar
            if swp.exists() and visto is None:
                visto = time.monotonic()
            if visto and fim_swp is None and not swp.exists():
                fim_swp = time.monotonic()
            time.sleep(0.002)
        if p.poll() is None:
            p.kill()
        salvar = next((x for x in _passos(r) if x.get("acao") == "salvar_como"), {})
        tamanho = projeto.stat().st_size if projeto.is_file() else 0
        rel["calibracao"] = {"salvou": bool(salvar.get("ok")), "bytes": tamanho, "rc": p.returncode,
                             "s_gravando": round(fim_swp - visto, 3) if visto and fim_swp else None,
                             "s_ate_swp": round(visto - t_pedido, 3) if visto and t_pedido else None,
                             "igual_ao_original": projeto.is_file() and sha256(projeto) == original}
        ref = resumo(modelo)
        rel["calibracao"]["resumo"] = ref
        if not salvar.get("ok") or resumo(projeto) != ref:
            rel["calibracao"]["editor_saida"] = _saida(work / "cal")
            erros.append(f"calibração: salvar sem matar falhou ou mudou o projeto ({resumo(projeto)})")
            return {**rel, "erros": erros, "resultado": "reprovado"}
        # a gravação do .swp é uma escrita só (s_gravando ~ms): os pontos que valem são no tempo,
        # entre o pedido de salvar e o .swp aparecer (montando o arquivo na memória), e logo depois
        cal_t = rel["calibracao"].get("s_ate_swp")
        pontos = [(f"montando_{int(f * 100)}", ("tempo", f)) for f in (0.25, 0.5, 0.75, 0.95)] if cal_t else []
        pontos += [(n, ("swp", f)) for n, f in PONTOS]
        for nome, (modo, frac) in pontos:
            copiar(modelo, projeto)
            swp.unlink(missing_ok=True)
            p, r = _rodar(app, work / f"r-{nome}", _salvar(projeto, [{"acao": "esperar_s", "segundos": 30}]))
            t0, morto, swp_bytes, viu, t_pedido = time.monotonic(), None, None, False, None
            while p.poll() is None and time.monotonic() - t0 < limite:
                if modo == "tempo":
                    if t_pedido is None and len(_passos(r)) >= 2:
                        t_pedido = time.monotonic()
                    if t_pedido is not None and time.monotonic() - t_pedido >= frac * cal_t:
                        p.kill()
                        morto = nome
                        swp_bytes = swp.stat().st_size if swp.exists() else None
                        break
                    time.sleep(0.001)
                    continue
                if swp.exists():
                    viu = True
                    try:
                        n = swp.stat().st_size
                    except OSError:
                        n = 0
                    if frac is not None and n >= frac * tamanho:
                        p.kill()
                        morto, swp_bytes = nome, n
                        break
                elif viu and frac is None:
                    p.kill()
                    morto = nome
                    break
                time.sleep(0.001)
            if p.poll() is None and morto is None:
                p.kill()
            p.wait()
            time.sleep(0.5)
            c = classificar(projeto, original, ref)
            rodada = {"ponto": nome, "matou": morto is not None, "swp_bytes_ao_matar": swp_bytes,
                      "projeto": c["estado"], "swp_sobrou_bytes": swp.stat().st_size if swp.exists() else None}
            if c["estado"] in ("estragado", "sumiu"):
                erros.append(f"{nome}: projeto {c['estado']} {c.get('resumo')}")
            if morto is None:
                erros.append(f"{nome}: não deu para matar nesse ponto (o .swp não apareceu?)")
                rodada.update(s=round(time.monotonic() - t0, 1), passos_gravados=len(_passos(r)),
                              editor_saida=_saida(work / f"r-{nome}"))
            rel["rodadas"].append(rodada)
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


# ------------------------------------------------------------------ disco cheio (diskpart)

def _diskpart(linhas: list[str]) -> subprocess.CompletedProcess:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="ascii") as f:
        f.write("\n".join(linhas) + "\n")
    try:
        return subprocess.run(["diskpart", "/s", f.name], capture_output=True, text=True, errors="replace", timeout=300)
    finally:
        os.unlink(f.name)


def _letra_livre() -> str:
    for l in "RSTUVWXYZ":
        if not Path(f"{l}:\\").exists():
            return l
    raise RuntimeError("nenhuma letra de unidade livre")


def disco_cheio(out_dir: Path, modelo: Path, mb=64, livre_mb=6, limite=300.0) -> dict:
    rel: dict = {"disco_mb": mb}
    erros: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ivt-q10d-") as td:
        work = Path(td)
        vhd = work / "q10.vhdx"
        letra = _letra_livre()
        r = _diskpart([f'create vdisk file="{vhd}" maximum={mb} type=fixed', f'select vdisk file="{vhd}"', "attach vdisk",
                       "create partition primary", "format fs=ntfs quick label=Q10", f"assign letter={letra}"])
        raiz = Path(f"{letra}:\\")
        if r.returncode or not raiz.exists():
            return {**rel, "erros": [f"diskpart: {r.stdout[-400:]} {r.stderr[-200:]}"], "resultado": "reprovado"}
        try:
            app = _app(out_dir, work / "mesa")
            base = raiz / PASTA
            base.mkdir()
            projeto = base / NOME
            swp = projeto.with_name(projeto.name + ".swp")
            copiar(modelo, projeto)
            original = sha256(projeto)
            enchimento = raiz / "enchimento.bin"
            sobra = shutil.disk_usage(raiz).free - livre_mb * 2 ** 20
            subprocess.run(["fsutil", "file", "createnew", str(enchimento), str(max(0, sobra))], capture_output=True,
                           check=True)
            rel["livre_antes_mb"] = round(shutil.disk_usage(raiz).free / 2 ** 20, 1)
            rel["projeto_mb"] = round(projeto.stat().st_size / 2 ** 20, 1)
            p, rj = _rodar(app, work / "run", _salvar(projeto, [
                {"acao": "estado"}, {"acao": "esperar_s", "segundos": 15},
                {"acao": "salvar_como", "arquivo": str(projeto)}, {"acao": "estado"}, {"acao": "esperar", "quadros": 30}]))
            t0, liberou = time.monotonic(), False
            while p.poll() is None and time.monotonic() - t0 < limite:
                ps = _passos(rj)
                salvos = [x for x in ps if x.get("acao") == "salvar_como"]
                if salvos and not liberou:
                    # a pessoa vê o erro e libera espaço; o .swp que sobrou é medido antes
                    rel["primeiro_salvar_ok"] = bool(salvos[0].get("ok"))
                    rel["swp_sobrou_mb"] = round(swp.stat().st_size / 2 ** 20, 1) if swp.exists() else None
                    c = classificar(projeto, original, resumo(modelo))
                    rel["projeto_depois_de_falhar"] = c["estado"]
                    enchimento.unlink()
                    liberou = True
                time.sleep(0.05)
            if p.poll() is None:
                p.kill()
                erros.append("o editor não terminou o roteiro")
            p.wait()
            ps = _passos(rj)
            salvos = [x for x in ps if x.get("acao") == "salvar_como"]
            estados = [x for x in ps if x.get("acao") == "estado"]
            rel["editor_rc"] = p.returncode
            rel["editor_vivo_depois_de_falhar"] = bool(estados and estados[0].get("ok"))
            rel["segundo_salvar_ok"] = bool(len(salvos) > 1 and salvos[1].get("ok"))
            # o que a pessoa leu na janela de erro (a automação guarda a fila de diálogos a cada passo)
            rel["dialogos"] = sorted({d[:300] for x in salvos for d in (x.get("dialogos") or [])})
            ok = resumo(projeto) == resumo(modelo)
            rel["projeto_no_fim_abre"] = ok
            rel["swp_no_fim"] = swp.exists()
            if rel.get("primeiro_salvar_ok") is not False:
                erros.append("salvar com o disco cheio deu certo (o teste não encheu o disco)")
            if rel.get("projeto_depois_de_falhar") != "original":
                erros.append(f"o original mudou com o disco cheio: {rel.get('projeto_depois_de_falhar')}")
            if not rel["editor_vivo_depois_de_falhar"] or p.returncode != 0:
                erros.append(f"o editor não continuou depois do erro (rc {p.returncode})")
            preso = any("used by another process" in d or "sendo usado por outro processo" in d for d in rel["dialogos"])
            if not rel["segundo_salvar_ok"] and preso and ok and _lacuna("swp-preso-depois-de-disco-cheio"):
                # achado registrado em docs/q10/lacunas.json: o .swp fica aberto pelo próprio editor
                # (std.file.write não fecha o arquivo quando a gravação fica curta)
                rel["achado_conhecido"] = "swp-preso-depois-de-disco-cheio"
            elif not rel["segundo_salvar_ok"] or not ok:
                rel["editor_saida"] = _saida(work / "run")
                erros.append("depois de liberar espaço, salvar não deu certo")
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            erros.append(f"{e.__class__.__name__}: {e}"[:300])
        finally:
            _diskpart([f'select vdisk file="{vhd}"', "detach vdisk"])
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


# ------------------------------------------------------------------ regras (todo CI)

def _lacuna(id_: str) -> bool:
    return any(g["id"] == id_ for g in json.loads(LACUNAS.read_text(encoding="utf-8"))["lacunas"])


def conferir() -> list[str]:
    erros = list(b5.conferir(json.loads(LACUNAS.read_text(encoding="utf-8"))))
    pkg = (ROOT / "source/creator/package.d").read_text(encoding="utf-8")
    ini = pkg.index("bool incSaveProject(")
    corpo = pkg[ini:pkg.index("\n}\n", ini)]
    for need in ('string swapPath = finalPath ~ ".swp";', "inWriteINPPuppet(incActivePuppet(), swapPath);",
                 "rename(swapPath, finalPath);", "return false;"):
        if need not in corpo:
            erros.append(f"incSaveProject mudou: falta '{need}' (a Q10 supõe .swp + troca e falha sem exceção)")
    if "inWriteINPPuppet(incActivePuppet(), finalPath)" in corpo:
        erros.append("incSaveProject grava direto no projeto: morrer no meio estraga o original")
    return erros


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    for nome in ("matar", "disco-cheio"):
        s = sub.add_parser(nome)
        s.add_argument("--out-dir", type=Path, required=True)
        s.add_argument("--modelo", type=Path, required=True)
        s.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd:
        fn = matar if a.cmd == "matar" else disco_cheio
        rel = fn(a.out_dir.resolve(), a.modelo.resolve())
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rel, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"resultado": rel["resultado"], "erros": rel["erros"]}, ensure_ascii=True, indent=1))
        return 1 if rel["erros"] else 0
    erros = conferir()
    doc = json.loads(LACUNAS.read_text(encoding="utf-8"))
    print(json.dumps({"q10": "ok" if not erros else "falhou", "lacunas": len(doc["lacunas"]),
                      "alta": sum(g["prioridade"] == "alta" for g in doc["lacunas"]), "erros": erros},
                     ensure_ascii=True, indent=1))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
