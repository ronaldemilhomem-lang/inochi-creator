#!/usr/bin/env python3
"""P14: celular no PC — o receptor novo (tools/p14/ivt_celular.d) contra os adaptadores do
facetrack-d que o editor usa hoje, nos dois protocolos do MeowFace, com um celular simulado.

    python tools/p14_celular.py comparar --output relatorio.json
    python tools/p14_celular.py resumo --report relatorio.json --output resumo.json
    python tools/p14_celular.py campo --report resultado-celular.json   (resultado do teste do dono)

Cinco cenários independentes, os mesmos para todo receptor (tools/p14/simulador.py), cada um com
tráfego normal antes e depois do evento:
- reconexão: 2 s mudo (tela bloqueada) e 1 s "esquece" (app reiniciado: só volta com pedido novo);
- falso: outro IP manda pacotes válidos com jawOpen = 1 por 2 s;
- enxurrada: outro IP manda lixo a ~5.000 pacotes/s por 2 s;
- ruins: o IP do celular manda pacotes malformados no meio dos bons por 2 s;
- parcial: o celular manda pacotes bem formados com só alguns parâmetros por 2 s;
- meowface_real: 8 s no formato que o MeowFace mandou no teste do dono (49 parâmetros, campo
  VNyanPos, 31 quadros por segundo).

No Linux o celular fica numa rede separada (network namespace com veth), como um aparelho de
verdade: 10.77.0.2 é o celular e 10.77.0.3 o atacante. Sem namespace (Windows), o celular é
127.0.0.2 e o atacante 127.0.0.3, e só o receptor novo roda (o facetrack-d prende a porta 21412
em 0.0.0.0, a mesma do celular).

O facetrack-d e as dependências dele vêm de BASE.lock (o mesmo commit do editor) e compilam com
-O -release, como o build de release do editor.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
D_DIR = ROOT / "tools" / "p14"
SIM = D_DIR / "simulador.py"
FT_DEPS = ("facetrack-d", "inmath", "fghj", "mir-algorithm", "mir-core")
# Cenários independentes: um problema não esconde o seguinte. Cada um tem tráfego normal antes e
# depois do evento.
CENARIOS = {
    "reconexao": [{"ate_s": 3, "modo": "normal"}, {"ate_s": 5, "modo": "mudo"}, {"ate_s": 6, "modo": "esquece"},
                  {"ate_s": 10, "modo": "normal"}],
    "falso": [{"ate_s": 3, "modo": "normal"}, {"ate_s": 5, "modo": "falso"}, {"ate_s": 8, "modo": "normal"}],
    "enxurrada": [{"ate_s": 3, "modo": "normal"}, {"ate_s": 5, "modo": "enxurrada"}, {"ate_s": 10, "modo": "normal"}],
    "ruins": [{"ate_s": 3, "modo": "normal"}, {"ate_s": 5, "modo": "ruins"}, {"ate_s": 8, "modo": "normal"}],
    "parcial": [{"ate_s": 3, "modo": "normal"}, {"ate_s": 5, "modo": "parcial"}, {"ate_s": 8, "modo": "normal"}],
    # o formato real do MeowFace medido no Android do dono, sem evento: só confere que cada receptor lê
    "meowface_real": [{"ate_s": 4, "modo": "normal"}, {"ate_s": 8, "modo": "normal"}],
}
PERFIS = {"meowface_real": ["--perfil", "meowface", "--fps", "31"]}
NETNS = "ivt-p14-cel"


def exe(p: Path) -> Path:
    return p.with_suffix(".exe") if platform.system() == "Windows" else p


def ldc() -> str:
    x = shutil.which("ldc2")
    if not x:
        raise SystemExit("ldc2 não está no PATH")
    return x


def sudo() -> list[str]:
    return [] if not hasattr(os, "geteuid") or os.geteuid() == 0 else ["sudo", "-n"]


# --------------------------------------------------------------------------------------------
# preparação

def preparar_ft(work: Path) -> tuple[Path | None, dict]:
    deps = work / "deps"
    rep = work / "deps.json"
    cmd = [sys.executable, str(ROOT / "tools" / "pinned_deps.py"), "fetch", "--deps-dir", str(deps), "--selections",
           str(work / "sel.json"), "--report", str(rep)]
    for d in FT_DEPS:
        cmd += ["--only", d]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    info = {"ok": r.returncode == 0}
    lock = json.loads((ROOT / "BASE.lock").read_text(encoding="utf-8"))["dub_dependencies"]
    info["pacotes"] = {x["name"]: {"versao": x.get("version"), "commit": x.get("commit")} for x in lock if x.get("name") in FT_DEPS}
    if r.returncode:
        info["erro"] = (r.stderr or r.stdout)[-1500:]
        return None, info
    return deps, info


def compilar(work: Path, deps: Path | None) -> dict:
    out: dict = {}
    ut = exe(work / "ivt_celular_ut")
    r = subprocess.run([ldc(), "-unittest", "-main", f"-of={ut}", str(D_DIR / "ivt_celular.d"), f"-od={work / 'o_ut'}"],
                       capture_output=True, text=True, timeout=900)
    u = subprocess.run([str(ut)], capture_output=True, text=True, timeout=600) if r.returncode == 0 else None
    out["unittest_ok"] = bool(u and u.returncode == 0)
    out["unittest_saida"] = ((u.stdout + u.stderr) if u else r.stderr)[-800:]
    ivt = exe(work / "alvo_ivt")
    r = subprocess.run([ldc(), "-O", "-release", f"-of={ivt}", f"-I{D_DIR}", str(D_DIR / "p14_alvo.d"), str(D_DIR / "ivt_celular.d"),
                        f"-od={work / 'o_ivt'}"], capture_output=True, text=True, timeout=900)
    out["ivt"] = str(ivt) if r.returncode == 0 else None
    out["ivt_erro"] = r.stderr[-800:] if r.returncode else None
    out["ft"] = None
    if deps:
        ft = exe(work / "alvo_ft")
        inc = [f"-I{deps / 'facetrack-d' / 'source'}", f"-I{deps / 'inmath'}", f"-I{deps / 'fghj' / 'source'}",
               f"-I{deps / 'mir-algorithm' / 'source'}", f"-I{deps / 'mir-core' / 'source'}"]
        r = subprocess.run([ldc(), "-O", "-release", "-d-version=FT", "-i", f"-of={ft}", f"-I{D_DIR}", *inc, str(D_DIR / "p14_alvo.d"),
                            f"-od={work / 'o_ft'}"], capture_output=True, text=True, timeout=1800)
        out["ft"] = str(ft) if r.returncode == 0 else None
        out["ft_erro"] = r.stderr[-1500:] if r.returncode else None
    return out


def montar_netns() -> dict | None:
    """Celular numa rede própria (Linux, com root ou sudo sem senha)."""
    if platform.system() != "Linux" or not shutil.which("ip"):
        return None
    s = sudo()
    subprocess.run([*s, "ip", "netns", "del", NETNS], capture_output=True)
    subprocess.run([*s, "ip", "link", "del", "ivt-p14-pc"], capture_output=True)
    cmds = [["ip", "netns", "add", NETNS], ["ip", "link", "add", "ivt-p14-pc", "type", "veth", "peer", "name", "ivt-p14-c"],
            ["ip", "link", "set", "ivt-p14-c", "netns", NETNS], ["ip", "addr", "add", "10.77.0.1/24", "dev", "ivt-p14-pc"],
            ["ip", "link", "set", "ivt-p14-pc", "up"],
            ["ip", "netns", "exec", NETNS, "ip", "addr", "add", "10.77.0.2/24", "dev", "ivt-p14-c"],
            ["ip", "netns", "exec", NETNS, "ip", "addr", "add", "10.77.0.3/24", "dev", "ivt-p14-c"],
            ["ip", "netns", "exec", NETNS, "ip", "link", "set", "ivt-p14-c", "up"],
            ["ip", "netns", "exec", NETNS, "ip", "link", "set", "lo", "up"]]
    for c in cmds:
        r = subprocess.run([*s, *c], capture_output=True, text=True)
        if r.returncode:
            return None
    return {"celular": "10.77.0.2", "atacante": "10.77.0.3", "pc": "10.77.0.1", "prefixo": [*s, "ip", "netns", "exec", NETNS]}


def desmontar_netns() -> None:
    s = sudo()
    subprocess.run([*s, "ip", "netns", "del", NETNS], capture_output=True)
    subprocess.run([*s, "ip", "link", "del", "ivt-p14-pc"], capture_output=True)


# --------------------------------------------------------------------------------------------
# uma rodada: celular simulado + receptor

def rodada(alvo: str, binario: str, proto: str, cenario: str, rede: dict, work: Path) -> dict:
    roteiro = CENARIOS[cenario]
    nome = f"{alvo}_{proto}_{cenario}"
    rot = work / f"roteiro_{cenario}.json"
    rot.write_text(json.dumps(roteiro), encoding="utf-8")
    log = work / f"envios_{nome}.jsonl"
    pronto = work / f"pronto_{nome}"
    pronto.unlink(missing_ok=True)
    sim = subprocess.Popen([*rede.get("prefixo", []), sys.executable, str(SIM), "--ip", rede["celular"], "--ip-atacante", rede["atacante"],
                            "--roteiro", str(rot), "--log", str(log), "--pronto", str(pronto), *PERFIS.get(cenario, [])],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    t0 = time.time()
    while not pronto.exists() and time.time() - t0 < 20:
        time.sleep(0.05)
    saida = work / f"alvo_{nome}.json"
    saida.unlink(missing_ok=True)
    args = [binario, alvo, proto, rede["celular"], str(roteiro[-1]["ate_s"] + 1), str(saida)]
    if alvo == "ivt" and rede.get("pc"):
        args.append(rede["pc"])
    t1 = time.perf_counter()
    if platform.system() != "Windows":
        import resource
        antes = resource.getrusage(resource.RUSAGE_CHILDREN)
    # o facetrack-d escreve no console o pacote ruim como veio, em bytes quaisquer
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except subprocess.TimeoutExpired:
        sim.kill()
        sim.communicate()
        return {"travou": True, "s": round(time.perf_counter() - t1, 1)}
    cpu = None
    if platform.system() != "Windows":
        depois = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = round((depois.ru_utime + depois.ru_stime) - (antes.ru_utime + antes.ru_stime), 2)
    sim_out, sim_err = sim.communicate(timeout=60)
    res = {"codigo_saida": r.returncode, "s": round(time.perf_counter() - t1, 1), "cpu_s": cpu}
    if r.returncode != 0 or not saida.is_file():
        res["processo_caiu"] = True
        res["stderr"] = (r.stderr or "")[-600:]
        return res
    alvo_j = json.loads(saida.read_text(encoding="utf-8"))
    if not log.is_file():
        # o simulador do celular não chegou a mandar nada (visto uma vez no runner Windows):
        # vira falha da rodada com o motivo, e não exceção que esconde as outras rodadas
        return {**res, "simulador_falhou": True, "simulador_rc": sim.returncode,
                "simulador_pronto": pronto.exists(), "simulador_stderr": (sim_err or "")[-600:]}
    envios = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    try:
        res["pedidos_recebidos_pelo_celular"] = json.loads(sim_out.strip().splitlines()[-1])["pedidos"][proto]
    except (IndexError, KeyError, ValueError):
        pass
    res.update(avaliar(alvo_j, envios, proto, roteiro))
    return res


def avaliar(alvo: dict, envios: list[dict], proto: str, roteiro: list[dict]) -> dict:
    inicio = next((e["inicio_ms"] for e in envios if "inicio_ms" in e), None)
    env = {e["n"] % 10000: e["ms"] for e in envios if e.get("p") == proto}
    vistos = alvo.get("amostras", [])
    out = {"caiu": alvo.get("caiu"), "iniciou": alvo.get("iniciou"), "amostras": len(vistos)}
    if alvo.get("estatisticas"):
        out["estatisticas"] = alvo["estatisticas"]
    if inicio is None:
        return out

    rotulos = []
    for i, r in enumerate(roteiro):
        k = sum(1 for x in roteiro[:i + 1] if x["modo"] == r["modo"])
        rotulos.append(("antes" if k == 1 else "depois") if r["modo"] == "normal" else r["modo"])

    def trecho(ms):
        t = (ms - inicio) / 1000
        for r, nome in zip(roteiro, rotulos):
            if t < r["ate_s"]:
                return nome
        return "fim"
    # cada quadro pertence ao trecho em que o celular o mandou; o atraso é de quando o consumidor viu
    mandados: dict[str, set] = {}
    for e in envios:
        if e.get("p") == proto:
            mandados.setdefault(trecho(e["ms"]), set()).add(e["n"] % 10000)
    visto_em: dict[int, int] = {}
    falsos = 0
    for ms, q, jaw, _ in vistos:
        if abs(jaw - 1.0) < 1e-6:
            falsos += 1
        if q >= 0 and q not in visto_em:
            visto_em[q] = ms
    por = {}
    for tr in rotulos:
        m = mandados.get(tr, set())
        lat = sorted(visto_em[q] - env[q] for q in m if q in visto_em and q in env)
        por[tr] = {"mandados": len(m), "vistos": sum(1 for q in m if q in visto_em),
                   "entrega": None if not m else round(sum(1 for q in m if q in visto_em) / len(m), 4),
                   "atraso_ms_p50": lat[len(lat) // 2] if lat else None, "atraso_ms_p95": lat[int(len(lat) * 0.95)] if lat else None,
                   "atraso_ms_max": lat[-1] if lat else None}
    out["por_trecho"] = por
    out["falsos_aceitos"] = falsos
    # volta: do fim do último evento até a primeira amostra de um quadro mandado depois dele
    eventos = [r["ate_s"] for r in roteiro if r["modo"] != "normal"]
    if eventos:
        fim_evento = inicio + 1000 * max(eventos)
        novos = sorted(visto_em[q] for q in mandados.get("depois", set()) if q in visto_em)
        out["volta_ms"] = (novos[0] - fim_evento) if novos else None
    else:
        out["volta_ms"] = None
    out["ultima_amostra_s"] = round((vistos[-1][0] - inicio) / 1000, 2) if vistos else None
    return out


# --------------------------------------------------------------------------------------------
# o coletor do dono contra o celular simulado (é o mesmo script que roda no notebook dele)

def testar_coletor(work: Path) -> dict:
    rot = work / "roteiro_coletor.json"
    # o coletor em escala 0,05: VTS 33 s com eventos em 9 s e 18 s, iFacialMocap 12 s
    rot.write_text(json.dumps([{"ate_s": 11, "modo": "normal"}, {"ate_s": 12, "modo": "mudo"}, {"ate_s": 21, "modo": "normal"},
                               {"ate_s": 22, "modo": "esquece"}, {"ate_s": 70, "modo": "normal"}]), encoding="utf-8")
    pronto = work / "pronto_coletor"
    pronto.unlink(missing_ok=True)
    sim = subprocess.Popen([sys.executable, str(SIM), "--ip", "127.0.0.2", "--roteiro", str(rot), "--log", str(work / "envios_coletor.jsonl"),
                            "--pronto", str(pronto)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           encoding="utf-8", errors="replace")
    t0 = time.time()
    while not pronto.exists() and time.time() - t0 < 20:
        time.sleep(0.05)
    saida = work / "resultado-celular.json"
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "p14_celular_dono.py"), "--ip", "127.0.0.2", "--escala", "0.05",
                        "--sem-pausas", "--saida", str(saida)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300)
    sim.kill()
    sim.communicate()
    out = {"codigo_saida": r.returncode}
    if r.returncode or not saida.is_file():
        out["erro"] = (r.stderr or r.stdout)[-1500:]
        return out
    j = json.loads(saida.read_text(encoding="utf-8"))
    v, i = j.get("vts", {}), j.get("ifm", {})
    out.update({"vts_conectou": v.get("conectou"), "vts_por_segundo": v.get("por_segundo"), "vts_parametros": v.get("n_parametros"),
                "vts_eventos": v.get("eventos"), "ifm_conectou": i.get("conectou"), "ifm_por_segundo": i.get("por_segundo"),
                "ifm_parametros": i.get("n_parametros"),
                "sem_ip_no_resultado": "127.0.0" not in saida.read_text(encoding="utf-8")})
    return out


def run_compare(work: Path) -> dict:
    rep = {"schema_version": 1, "stage": "P14", "sistema": platform.platform(), "python": sys.version.split()[0],
           "cenarios": CENARIOS}
    deps, info = preparar_ft(work)
    rep["facetrack_d"] = info
    rep["compilacao"] = compilar(work, deps)
    rep["coletor"] = testar_coletor(work)
    rede = montar_netns()
    if rede:
        rep["rede"] = {"tipo": "network namespace (veth)", "celular": "rede separada", "atacante": "outro IP da rede do celular"}
    else:
        rede = {"celular": "127.0.0.2", "atacante": "127.0.0.3", "pc": "127.0.0.1"}
        rep["rede"] = {"tipo": "loopback (127.0.0.2 celular, 127.0.0.3 atacante)"}
    rep["rodadas"] = {}
    try:
        for alvo in ("ivt", "ft"):
            b = rep["compilacao"].get(alvo)
            if not b:
                continue
            if alvo == "ft" and "prefixo" not in rede:
                rep["rodadas"]["ft"] = {"nota": "sem namespace de rede: o facetrack-d prende 0.0.0.0:21412, a porta do celular"}
                continue
            for proto in ("vts", "ifm"):
                for cen in CENARIOS:
                    rep["rodadas"][f"{alvo}_{proto}_{cen}"] = rodada(alvo, b, proto, cen, rede, work)
    finally:
        if "prefixo" in rede:
            desmontar_netns()
    return rep


def summary(rep: dict) -> dict:
    out = {"unittest_ok": rep.get("compilacao", {}).get("unittest_ok"), "rede": rep.get("rede", {}).get("tipo"),
           "coletor": rep.get("coletor"), "rodadas": {}}
    for k, v in rep.get("rodadas", {}).items():
        if "por_trecho" not in v:
            out["rodadas"][k] = {x: v.get(x) for x in ("processo_caiu", "travou", "codigo_saida", "caiu", "nota", "stderr",
                                                                 "simulador_falhou", "simulador_rc", "simulador_stderr")
                                 if v.get(x) is not None}
            continue
        pt = v["por_trecho"]
        d = pt.get("depois", {})
        out["rodadas"][k] = {"caiu": v.get("caiu"), "falsos": v.get("falsos_aceitos"), "volta_ms": v.get("volta_ms"),
                             "entrega_antes": pt.get("antes", {}).get("entrega"), "entrega_depois": d.get("entrega"),
                             "atraso_depois_p50_max": [d.get("atraso_ms_p50"), d.get("atraso_ms_max")],
                             "evento": {t: [pt[t]["entrega"], pt[t]["atraso_ms_max"]] for t in pt if t not in ("antes", "depois")}}
    return out


def falhas(rep: dict) -> list[str]:
    out = []
    c = rep.get("compilacao", {})
    if not c.get("unittest_ok"):
        out.append("unittest do receptor falhou")
    if not c.get("ivt"):
        out.append("receptor novo não compilou")
    col = rep.get("coletor", {})
    if not (col.get("vts_conectou") and col.get("ifm_conectou") and col.get("sem_ip_no_resultado")):
        out.append("o coletor do dono não funcionou contra o celular simulado")
    for k, r in rep.get("rodadas", {}).items():
        if not k.startswith("ivt_"):
            continue
        if r.get("simulador_falhou"):
            out.append(f"o celular simulado não mandou nada em {k} (falha do teste, não do receptor)")
        elif r.get("processo_caiu") or r.get("caiu") or r.get("travou"):
            out.append(f"receptor novo caiu ou travou em {k}")
        elif r.get("falsos_aceitos"):
            out.append(f"receptor novo aceitou pacote falso em {k}")
        elif (r.get("por_trecho", {}).get("depois", {}).get("entrega") or 0) < 0.9:
            out.append(f"receptor novo entregou menos de 90% depois do evento em {k}")
    return out


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("comparar")
    c.add_argument("--output", required=True)
    c.add_argument("--work")
    r = sub.add_parser("resumo")
    r.add_argument("--report", required=True)
    r.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "resumo":
        s = summary(json.loads(Path(a.report).read_text(encoding="utf-8")))
        Path(a.output).write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(s, indent=1, ensure_ascii=False))
        return 0
    work = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="p14-"))
    work.mkdir(parents=True, exist_ok=True)
    rep = run_compare(work)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary(rep), indent=1, ensure_ascii=False))
    p = falhas(rep)
    for x in p:
        print("::error title=P14::" + x)
    return 1 if p else 0


if __name__ == "__main__":
    raise SystemExit(main())
