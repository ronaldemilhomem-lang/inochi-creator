#!/usr/bin/env python3
"""Q14 (rascunho): o editor funciona sem internet e não baixa nada por conta própria.

Critério do plano: "VM sem internet, modelos locais, sem downloads implícitos".

1. **Fonte** (todo CI, `conferir`), por cima da lista revisada da J05:
   - todo `incOpenLink` só roda depois de um clique da pessoa (botão, item de menu ou o atalho dele, link de texto,
     item clicado ou o callback de link do markdown), olhando as linhas logo acima da chamada;
   - todo endereço `http(s)://` no código fica num desses lugares: constante `INC_*` usada só por
     link, argumento de `incOpenLink` ou texto para a pessoa ler; nunca vai para rede ou processo;
   - a rede do editor (J05) é só o rastreio, nos arquivos do modo de teste e do painel de rastreio,
     que a pessoa liga.
2. **Programa de verdade** (`observar`, CI Windows): abre o editor vazio e com um modelo, uma vez
   com a internet livre e outra com a saída bloqueada no firewall. Enquanto ele roda, lê o
   `netstat -ano` a cada 0,25 s e guarda toda conexão TCP e porta UDP do processo. Reprova se houver
   conexão para fora do próprio computador, porta UDP aberta, ou se não abrir sem rede. Os nomes
   novos no cache de DNS do Windows entram no relatório (o cache é do sistema todo: só informa).

    python tools/q14_offline.py                       # conferir a fonte
    python tools/q14_offline.py observar --out-dir OUT --modelo Aka.inx --output rel.json
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import j05_seguranca as j5  # noqa: E402

GATILHOS = re.compile(r"\bigButton\s*\(|\bigMenuItem\s*\(|\bincTextLinkWithIcon\s*\(|\bigIsItemClicked\s*\(|"
                      r"\blinkCallback\s*=|\bincMenuEntry!|\bincMenuShortcut!")
JANELA = 3                       # linhas acima da chamada onde o clique tem de estar
URL = re.compile(r"https?://")
REDE_SO_EM = {"source/creator/viewport/test/package.d", "source/creator/panels/tracking.d"}


# ------------------------------------------------------------------ fonte

def conferir_fonte(raiz: Path = ROOT) -> tuple[dict, list[str]]:
    erros: list[str] = []
    links = urls = 0
    for arq in sorted((raiz / "source").rglob("*.d")):
        rel = arq.relative_to(raiz).as_posix()
        linhas = list(j5._linhas_codigo(arq.read_text(encoding="utf-8", errors="replace")))
        for k, (n, codigo, linha) in enumerate(linhas):
            if re.search(r"(?<!void )\bincOpenLink\s*\(", codigo):
                links += 1
                antes = " ".join(c for _, c, _ in linhas[max(0, k - JANELA):k + 1])
                if not GATILHOS.search(antes):
                    erros.append(f"{rel}:{n}: incOpenLink sem clique da pessoa logo acima: {linha.strip()[:120]}")
            if URL.search(codigo):
                urls += 1
                texto = "_(" in codigo or "__(" in codigo
                constante = re.search(r"\benum\s+INC_[A-Z_]+\s*=", codigo)
                link = re.search(r"\bincOpenLink\s*\(", codigo)
                if not (texto or constante or link):
                    erros.append(f"{rel}:{n}: endereço de internet fora de link ou texto: {linha.strip()[:120]}")
    # as constantes INC_* com endereço só podem ser usadas por incOpenLink
    cfg = (raiz / "source/creator/config.d").read_text(encoding="utf-8")
    consts = [nome for nome, valor in re.findall(r'enum\s+(INC_[A-Z_]+)\s*=\s*"([^"]*)"', cfg) if URL.match(valor)]
    for arq in sorted((raiz / "source").rglob("*.d")):
        rel = arq.relative_to(raiz).as_posix()
        for n, codigo, linha in j5._linhas_codigo(arq.read_text(encoding="utf-8", errors="replace")):
            for c in consts:
                if re.search(rf"\b{c}\b", codigo) and not re.search(rf"\benum\s+{c}\b|incOpenLink\s*\(\s*{c}\b|"
                                                                    rf"\.length\s*>\s*0|\bstatic\s+if\b", codigo):
                    erros.append(f"{rel}:{n}: {c} (endereço) usado fora de link: {linha.strip()[:120]}")
    achados, e5 = j5.varrer_fonte(raiz)
    erros += [f"J05: {e}" for e in e5]
    rede = [a for a in achados if a["regra"] == "rede"]
    for a in rede:
        if a["onde"].rsplit(":", 1)[0] not in REDE_SO_EM:
            erros.append(f"{a['onde']}: rede fora do rastreio: {a['linha']}")
    return {"links_com_clique": links, "enderecos": urls, "constantes_de_link": len(consts),
            "rede_so_no_rastreio": len(rede)}, erros


# ------------------------------------------------------------------ programa de verdade (Windows)

def _netstat(pid: int) -> list[tuple[str, str, str]]:
    r = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace")
    out = []
    for linha in r.stdout.splitlines():
        p = linha.split()
        if len(p) >= 4 and p[0] in ("TCP", "UDP") and p[-1] == str(pid):
            out.append((p[0], p[1], p[2] if p[0] == "TCP" else "*:*"))
    return out


def _local(endereco: str) -> bool:
    host = endereco.rsplit(":", 1)[0].strip("[]")
    return host in ("127.0.0.1", "::1", "0.0.0.0", "::", "*") or host.startswith("127.")


def _dns() -> set[str]:
    r = subprocess.run(["ipconfig", "/displaydns"], capture_output=True, text=True, errors="replace")
    return {l.split(":", 1)[1].strip().lower() for l in r.stdout.splitlines()
            if l.strip().lower().startswith(("record name", "nome do registro"))}


def rodar(app: Path, modelo: Path | None, work: Path, rede: bool, timeout=90.0, settle=12.0) -> dict:
    import a06_open_models as opener
    import j06_instalador as j6
    work.mkdir(parents=True)
    (work / "config").mkdir()
    (work / "config/settings.json").write_text(json.dumps(opener.SETTINGS), encoding="utf-8")
    args = [str(app / "inochi-creator.exe")]
    want = opener.APP_NAMES
    if modelo:
        copia = work / modelo.name
        shutil.copy2(modelo, copia)
        args.append(str(copia))
        want = opener.expected_titles(copia)
    env = dict(os.environ, INOCHI_CONFIG_PATH=str(work / "config"), GALLIUM_DRIVER="llvmpipe")
    regras = [] if rede else j6.bloquear_rede("q14", [app / "inochi-creator.exe"])
    subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
    dns0 = _dns()
    vistos: set = set()
    r = {"rede": "livre" if rede else "bloqueada", "modelo": modelo.name if modelo else None, "estado": "timeout"}
    t0 = time.perf_counter()
    proc = subprocess.Popen(args, cwd=app, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        fim = None
        while time.perf_counter() - t0 < timeout:
            if proc.poll() is not None:
                r["estado"] = f"saiu_codigo_{proc.returncode}"
                break
            vistos |= set(_netstat(proc.pid))
            if fim is None and any(w in t for w in want for t in opener._window_titles(proc.pid)):
                r["abriu_s"] = round(time.perf_counter() - t0, 2)
                fim = time.perf_counter() + settle
            if fim is not None and time.perf_counter() >= fim:
                r["estado"] = "abriu"
                break
            time.sleep(0.25)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(30)
        j6.liberar_rede(regras)
    r["conexoes"] = sorted({f"{p} {a} -> {b}" for p, a, b in vistos})
    r["para_fora"] = sorted({f"{p} {b}" for p, a, b in vistos if p == "TCP" and not _local(b)})
    r["udp"] = sorted({a for p, a, _ in vistos if p == "UDP"})
    r["dns_novos"] = sorted(_dns() - dns0)[:40]
    return r


CONTROLE = r"""
import socket, time
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
cli = socket.create_connection(srv.getsockname())
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); udp.bind(("127.0.0.1", 0))
try:
    socket.getaddrinfo("q14-controle.github.com", 443)
except OSError:
    pass
time.sleep(4)
"""


def controle() -> dict:
    """prova de que a vigia enxerga: um processo que abre TCP e UDP locais e pergunta um nome ao DNS
    tem de aparecer. Sem isto, 'nenhuma conexão' poderia ser só a vigia cega."""
    subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
    dns0 = _dns()
    proc = subprocess.Popen([sys.executable, "-c", CONTROLE])
    vistos: set = set()
    t0 = time.perf_counter()
    while proc.poll() is None and time.perf_counter() - t0 < 30:
        vistos |= set(_netstat(proc.pid))
        time.sleep(0.25)
    proc.wait(30)
    novos = _dns() - dns0
    return {"tcp": any(p == "TCP" for p, _, _ in vistos), "udp": any(p == "UDP" for p, _, _ in vistos),
            "dns": "q14-controle.github.com" in novos, "dns_novos": len(novos)}


def observar(out_dir: Path, modelo: Path, work: Path) -> dict:
    import a06_open_models as opener
    info = opener.prepare_app(out_dir, work / "mesa", True)   # Mesa baixado antes de observar
    app = work / "mesa" / "app"
    rel: dict = {"gl": info["gl_backend"], "rodadas": []}
    for rede in (True, False):
        for m in (None, modelo):
            nome = f"{'livre' if rede else 'bloqueada'}-{m.stem if m else 'vazio'}"
            rel["rodadas"].append(rodar(app, m, work / nome, rede))
    rel["controle"] = c = controle()
    erros = [f"a vigia não viu o processo de controle: {c}"] if not (c["tcp"] and c["udp"]) else []
    for r in rel["rodadas"]:
        quem = f"{r['modelo'] or 'vazio'} com rede {r['rede']}"
        if r["estado"] != "abriu":
            erros.append(f"{quem}: {r['estado']}")
        if r["para_fora"]:
            erros.append(f"{quem}: conexão para fora {r['para_fora']}")
        if r["udp"]:
            erros.append(f"{quem}: porta UDP aberta sem o rastreio ligado {r['udp']}")
    rel["erros"] = erros
    rel["resultado"] = "aprovado" if not erros else "reprovado"
    return rel


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    o = sub.add_parser("observar")
    o.add_argument("--out-dir", type=Path, required=True)
    o.add_argument("--modelo", type=Path, required=True)
    o.add_argument("--output", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "observar":
        with tempfile.TemporaryDirectory(prefix="ivt-q14-") as tmp:
            rel = observar(a.out_dir, a.modelo.resolve(), Path(tmp))
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rel, ensure_ascii=True, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"resultado": rel["resultado"], "erros": rel["erros"]}, ensure_ascii=True, indent=1))
        return 0 if not rel["erros"] else 1
    resumo, erros = conferir_fonte()
    print(json.dumps({"q14": "ok" if not erros else "falhou", **resumo, "erros": erros}, ensure_ascii=True, indent=1))
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
