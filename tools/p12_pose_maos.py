#!/usr/bin/env python3
"""P12: pose do corpo e mãos com o MediaPipe (API C chamada do D), com oclusão, perda de
pontos e calibração, contra cenas com a pose conhecida.

O corpo de teste é a malha base do MakeHuman (CC0) com o esqueleto e os pesos dele, posta em
pose e renderizada em D (tools/p12/p12_cena.d). Cada quadro guarda os pontos verdadeiros.
O Pose Landmarker (lite, full e heavy) e o Hand Landmarker rodam pela `libmediapipe` do pacote
mediapipe 1.3.0, chamada do D (tools/p12/p12_mp_c.d), como na P11.

    python tools/p12_pose_maos.py comparar --output relatorio.json [--previa pasta]
    python tools/p12_pose_maos.py resumo --report relatorio.json --output resumo.json

Nada vai para o repositório além do relatório: o MakeHuman, os modelos e o pacote são baixados
no teste e conferidos pelo SHA-256 de docs/p12/candidatos.json; os quadros ficam na pasta de
trabalho e não são gravados em lugar nenhum.

SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p11"))
sys.path.insert(0, str(ROOT / "tools" / "p12"))
import p11_rastreamento as p11  # noqa: E402

CATALOG = ROOT / "docs" / "p12" / "candidatos.json"
D_CENA = ROOT / "tools" / "p12" / "p12_cena.d"
D_MP = ROOT / "tools" / "p12" / "p12_mp_c.d"
MODELOS_POSE = ("pose_lite", "pose_full", "pose_heavy")

# pontos do corpo avaliados (os que têm equivalente no esqueleto)
AVAL = [0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]
BRACOS = [11, 12, 13, 14, 15, 16]
NOME_LADO = {"L": "esquerda", "R": "direita"}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def exe_nome(p: Path) -> Path:
    return p.with_suffix(".exe") if platform.system() == "Windows" else p


def fetch(name: str, work: Path) -> tuple[Path, dict]:
    e = catalog()["fontes"][name]
    dest = work / name
    if "baixar" in e:
        dest.mkdir(parents=True, exist_ok=True)
        ok, hs = {}, {}
        for f, d in e["baixar"].items():
            subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(dest / f), d["url"]], check=True, timeout=900)
            hs[f] = sha256(dest / f)
            ok[f] = hs[f] == d["sha256"]
        return dest, {"versao": e.get("versao"), "sha256_ok": all(ok.values()), "arquivos": ok, "sha256": hs,
                      "mb": {f: round((dest / f).stat().st_size / 2 ** 20, 2) for f in e["baixar"]}}
    p11.git_fetch(e["repositorio"], e["commit"], e.get("sparse"), dest)
    ok = {f: (dest / f).is_file() and sha256(dest / f) == h for f, h in e["arquivos"].items()}
    return dest, {"repositorio": e["repositorio"], "commit": e["commit"], "sha256_ok": all(ok.values()), "arquivos": ok}


def ldc() -> str:
    x = shutil.which("ldc2")
    if not x:
        raise SystemExit("ldc2 não está no PATH")
    return x


# --------------------------------------------------------------------------------------------
# cenas

def _lista(a, nd=2):
    import numpy as np
    a = np.asarray(a, dtype=float)
    return [None if not np.all(np.isfinite(v)) else [round(float(x), nd) for x in v] for v in a]


def construir_cenas(saida: Path, work: Path, previa: Path | None = None, so: list[str] | None = None) -> dict:
    import numpy as np
    import cena as cena11
    import cenas as C
    from corpo import Corpo
    t0 = time.perf_counter()
    mh, info = fetch("makehuman", work)
    corpo = Corpo(mh / "makehuman")
    cbin = work / "corpo.bin"
    corpo.gravar_bin(cbin)
    exe = exe_nome(work / "p12_cena")
    b = subprocess.run([ldc(), "-O", "-release", f"-of={exe}", str(D_CENA), f"-od={work / 'obj_cena'}"], capture_output=True, text=True)
    if b.returncode:
        raise SystemExit("p12_cena não compilou: " + b.stderr[-1500:])
    seqs = C.sequencias()
    if so:
        seqs = [s for s in seqs if s["nome"] in so or (s["base"] in so)]
    saida.mkdir(parents=True, exist_ok=True)
    meta = {"schema_version": 1, "W": C.W, "H": C.H, "fov": C.FOV, "fps": C.FPS, "corpo": info,
            "malha": {"vertices": corpo.nv, "triangulos": int(len(corpo.tris)), "ossos": len(corpo.ossos)}, "sequencias": []}
    finais: dict[str, tuple] = {}
    s_render = 0.0
    for s in seqs:
        if s["base"] is not None:
            img_b, gt_b = finais[s["base"]]
            imgs = img_b[:, :, ::-1] if s["espelho"] else img_b
            if s["degr"] != "limpo":
                imgs = np.stack([cena11.degradar(np.ascontiguousarray(q), s["degr"], 1000 + i) for i, q in enumerate(imgs)])
            gts = []
            for g in gt_b:
                g = json.loads(json.dumps(g))
                if s["espelho"]:
                    def esp(lst):
                        return [None if v is None else [round(C.W - v[0], 2), v[1]] for v in lst]
                    g["pose2d"] = esp(g["pose2d"])
                    for lado in g["maos"]:
                        g["maos"][lado]["2d"] = esp(g["maos"][lado]["2d"])
                gts.append(g)
        else:
            mats, gts, desenhos = [], [], []
            for p, ocl in zip(s["params"], s["oclusores"]):
                rot, R, t = C.montar(corpo, p, s["lugar"])
                G = corpo.globais(rot, R, t)
                mats.append(corpo.matrizes_pele(G).astype("<f4"))
                pose3d, maos3d = corpo.marcos(G)
                pose2d = C.projetar(pose3d)
                maos2d = {k: C.projetar(v) for k, v in maos3d.items()}
                # oclusores que seguem a mão
                ocl_res = []
                for o in ocl:
                    if "cobre" in o:
                        lado, idx = o["cobre"]
                        xy = maos2d[lado][idx]
                        m = o["margem"]
                        ocl_res.append({"ret": (float(xy[:, 0].min() - m), float(xy[:, 1].min() - m),
                                                float(xy[:, 0].max() + m), float(xy[:, 1].max() + m)), "cor": o["cor"]})
                    else:
                        ocl_res.append(o)
                desenhos.append(ocl_res)

                def flags(xy, X):
                    na = (xy[:, 0] >= 0) & (xy[:, 0] < C.W) & (xy[:, 1] >= 0) & (xy[:, 1] < C.H) & (X[:, 2] < -0.05)
                    oc = C.dentro(ocl_res, xy)
                    return [bool(a) for a in na], [bool(a and not b) for a, b in zip(na, oc)]
                pn, pv = flags(pose2d, pose3d)
                g = {"pose2d": _lista(pose2d), "pose3d": _lista(pose3d, 4), "pose_na_imagem": pn, "pose_visivel": pv,
                     "oclusores": [list(map(lambda v: round(v, 1), o["ret"])) for o in ocl_res], "maos": {}}
                for lado in ("L", "R"):
                    hn, hv = flags(maos2d[lado], maos3d[lado])
                    g["maos"][lado] = {"2d": _lista(maos2d[lado]), "3d": _lista(maos3d[lado], 4), "na_imagem": hn, "visivel": hv}
                g["params"] = {k: round(float(v), 3) for k, v in p.items()}
                gts.append(g)
            qb = work / f"q_{s['nome']}.bin"
            with open(qb, "wb") as f:
                f.write(b"IVTQ" + struct.pack("<2I", len(mats), len(corpo.ossos)))
                for m in mats:
                    f.write(m.tobytes())
            raw = work / f"r_{s['nome']}.raw"
            t1 = time.perf_counter()
            subprocess.run([str(exe), str(cbin), str(qb), str(C.W), str(C.H), str(C.FOV), str(raw)], check=True, timeout=3600)
            s_render += time.perf_counter() - t1
            imgs = np.fromfile(raw, dtype="uint8").reshape(len(mats), C.H, C.W, 3)
            raw.unlink()
            qb.unlink()
            imgs = np.stack([C.desenhar(q, d) for q, d in zip(imgs, desenhos)])
            if s["degr"] != "limpo":
                imgs = np.stack([cena11.degradar(q, s["degr"], 1000 + i) for i, q in enumerate(imgs)])
        finais[s["nome"]] = (imgs, gts)
        arq = f"quadros_{s['nome']}.npy"
        np.save(saida / arq, np.ascontiguousarray(imgs))
        meta["sequencias"].append({"nome": s["nome"], "tipo": s["tipo"], "arquivo": arq, "indices": list(range(len(gts))),
                                   "W": C.W, "H": C.H, "espelho": s["espelho"], "degr": s["degr"], "base": s["base"],
                                   "lugar": list(s["lugar"]) if s["base"] is None else None, "notas": s["notas"], "gt": gts})
    meta["quadros"] = sum(len(s["gt"]) for s in meta["sequencias"])
    meta["s_cenas"] = round(time.perf_counter() - t0, 1)
    meta["s_render"] = round(s_render, 1)
    (saida / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    if previa:
        from PIL import Image
        previa.mkdir(parents=True, exist_ok=True)
        escolha = [("bracos", 100), ("objeto", 60), ("mesa", 60), ("longe", 25), ("gestos", 70), ("duas_maos", 130),
                   ("mao_perto", 60), ("mao_oclusao", 40), ("gestos_espelho", 70)]
        imgs = [finais[n][0][k] for n, k in escolha if n in finais]
        while len(imgs) % 3:
            imgs.append(np.zeros_like(imgs[0]))
        linhas = [np.concatenate(imgs[i:i + 3], axis=1) for i in range(0, len(imgs), 3)]
        Image.fromarray(np.concatenate(linhas, axis=0)).resize((960, 240 * len(linhas))).save(previa / "p12-cenas.png")
    return meta


# --------------------------------------------------------------------------------------------
# rastreadores

def rodar_mp(exe: Path, lib: Path, tarefa: str, modelo: Path, cenas_dir: Path, saida: Path, prefixo: list[str] | None = None,
             num: int | None = None) -> tuple[dict | None, dict]:
    args = [*(prefixo or []), str(exe), str(lib), tarefa, str(modelo), str(cenas_dir), str(saida)]
    if num:
        args.append(str(num))
    t0 = time.perf_counter()
    r = subprocess.run(args, capture_output=True, text=True, timeout=5400)
    info = {"s_rodar": round(time.perf_counter() - t0, 1)}
    if r.returncode or not saida.is_file():
        info["erro"] = (r.stderr or r.stdout)[-2000:]
        return None, info
    return json.loads(saida.read_text(encoding="utf-8")), info


def sonda_rede(exe: Path, lib: Path, modelo: Path, cenas_dir: Path, work: Path) -> dict:
    """Só no Linux: conta as conexões de rede que a libmediapipe tenta abrir (strace) e roda de
    novo sem rede nenhuma (unshare -n) para ver se o resultado muda."""
    out: dict = {"sistema": platform.system()}
    # o endereço do envio de uso (Clearcut) está dentro da própria biblioteca?
    dados = lib.read_bytes()
    out["url_de_registro_na_biblioteca"] = b"https://play.googleapis.com/log" in dados
    if platform.system() != "Linux":
        out["nota"] = "conexões medidas só no Linux (strace e unshare)"
        return out
    mini = work / "cenas_sonda"
    mini.mkdir(exist_ok=True)
    meta = json.loads((cenas_dir / "meta.json").read_text(encoding="utf-8"))
    s = next(x for x in meta["sequencias"] if x["nome"] == "neutro")
    shutil.copy(cenas_dir / s["arquivo"], mini / s["arquivo"])
    (mini / "meta.json").write_text(json.dumps({"sequencias": [{k: s[k] for k in ("nome", "arquivo", "indices", "W", "H")}]}),
                                    encoding="utf-8")
    base, _ = rodar_mp(exe, lib, "pose", modelo, mini, work / "sonda_base.json")
    if shutil.which("strace"):
        log = work / "strace.txt"
        rodar_mp(exe, lib, "pose", modelo, mini, work / "sonda_strace.json",
                 prefixo=["strace", "-f", "-e", "trace=connect", "-o", str(log)])
        txt = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
        cons = re.findall(r"connect\(\d+, \{sa_family=(AF_INET6?), sin6?_port=htons\((\d+)\), (?:sin_addr=inet_addr\(\"([^\"]+)\"\)|"
                          r"sin6_flowinfo=[^,]+, inet_pton\(AF_INET6, \"([^\"]+)\")", txt)
        out["conexoes"] = [{"familia": a, "porta": int(b), "endereco": c or d} for a, b, c, d in cons]
        out["conexoes_fora_dns"] = sum(1 for c in out["conexoes"] if c["porta"] != 53)
        out["proxy_no_ambiente"] = bool(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"))
    else:
        out["strace"] = "ausente"
    pref = ["unshare", "-n"] if hasattr(os, "geteuid") and os.geteuid() == 0 else ["sudo", "-n", "unshare", "-n"]
    sem, info = rodar_mp(exe, lib, "pose", modelo, mini, work / "sonda_sem_rede.json", prefixo=pref)
    out["sem_rede"] = info
    if base and sem:
        pa = [q[0] for q in base["sequencias"][0]["quadros"]]
        pb = [q[0] for q in sem["sequencias"][0]["quadros"]]
        out["sem_rede"]["resultado_igual"] = pa == pb
        out["sem_rede"]["quadros"] = len(pa)
    return out


def preparar_mp(work: Path) -> tuple[Path, Path, dict, dict]:
    cat11 = p11.catalog()
    pym, env = p11.venv(work / "venv-mp", cat11["fontes"]["mediapipe"]["pip"])
    lib = next((p for p in (work / "venv-mp").rglob("libmediapipe.*") if p.suffix in (".so", ".dll")), None)
    if lib is None:
        raise SystemExit("sem libmediapipe no pacote")
    exe = exe_nome(work / "p12_mp_c")
    t0 = time.perf_counter()
    b = subprocess.run([ldc(), "-O", f"-of={exe}", str(D_MP), f"-od={work / 'obj_mp'}"], capture_output=True, text=True, timeout=900)
    if b.returncode:
        raise SystemExit("p12_mp_c não compilou: " + b.stderr[-1500:])
    env["s_compilar"] = round(time.perf_counter() - t0, 1)
    env["biblioteca"] = lib.name
    env["mb_biblioteca"] = round(lib.stat().st_size / 2 ** 20, 1)
    env["mb_executavel"] = round(exe.stat().st_size / 2 ** 20, 2)
    local = os.environ.get("IVT_P12_MODELOS")   # só para desenvolver sem acesso ao servidor dos modelos
    if local:
        e = catalog()["fontes"]["mediapipe_modelos"]["baixar"]
        hs = {f: sha256(Path(local) / f) for f in e}
        return exe, lib, env, {"dir": Path(local), "local": True, "sha256": hs, "sha256_ok": all(hs[f] == e[f]["sha256"] for f in e)}
    modelos, minfo = fetch("mediapipe_modelos", work)
    return exe, lib, env, {"dir": modelos, **minfo}


# --------------------------------------------------------------------------------------------
# métricas

def _np():
    import numpy as np
    return np


def pct(v, p):
    np = _np()
    v = [x for x in v if x is not None and math.isfinite(x)]
    return None if not v else round(float(np.percentile(v, p)), 4)


def _ang(a, b, c):
    """Ângulo em b (graus) entre b→a e b→c."""
    np = _np()
    u, w = np.asarray(a, float) - np.asarray(b, float), np.asarray(c, float) - np.asarray(b, float)
    nu, nw = np.linalg.norm(u), np.linalg.norm(w)
    if nu < 1e-9 or nw < 1e-9:
        return None
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(u, w) / (nu * nw))))))


def _ang_vet(u, w):
    np = _np()
    nu, nw = np.linalg.norm(u), np.linalg.norm(w)
    if nu < 1e-9 or nw < 1e-9:
        return None
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(u, w) / (nu * nw))))))


def angulos_corpo(P3, mp: bool) -> dict:
    """Ângulos que um rig usa, de 33 pontos 3D. Para o MediaPipe (pontos de mundo) o y aponta
    para baixo e o z cresce para longe da câmera; a verdade está na câmera (y para cima, z
    negativo à frente). Converte o MediaPipe para o mesmo sentido antes."""
    np = _np()
    X = np.array([[np.nan] * 3 if v is None else v for v in P3], dtype=float)
    if mp:
        X = X * np.array([1, -1, -1])
    r = {}
    for lado, (o, c, p, q, j, t) in {"e": (11, 13, 15, 23, 25, 27), "d": (12, 14, 16, 24, 26, 28)}.items():
        a = _ang(X[o], X[c], X[p])
        r[f"cotovelo_{lado}"] = None if a is None else 180 - a
        baixo = (X[23] + X[24]) / 2 - (X[11] + X[12]) / 2
        r[f"ombro_{lado}"] = _ang_vet(X[c] - X[o], baixo)
        a = _ang(X[q], X[j], X[t])
        r[f"joelho_{lado}"] = None if a is None else 180 - a
    d = X[11] - X[12]
    r["tronco_giro"] = math.degrees(math.atan2(d[2], d[0])) if np.all(np.isfinite(d)) else None
    r["tronco_incl"] = math.degrees(math.atan2(d[1], d[0])) if np.all(np.isfinite(d)) else None
    return {k: (None if v is None or not math.isfinite(v) else v) for k, v in r.items()}


DEDO_IDX = {"polegar": (1, 2, 3, 4), "indicador": (5, 6, 7, 8), "medio": (9, 10, 11, 12), "anelar": (13, 14, 15, 16),
            "minimo": (17, 18, 19, 20)}


def curvas_mao(M3) -> dict:
    """Curva de cada dedo: soma das flexões das juntas (graus). No polegar, MCP e IP."""
    np = _np()
    X = np.asarray(M3, dtype=float)
    r = {}
    for d, (a, b, c, t) in DEDO_IDX.items():
        if d == "polegar":
            js = [(a, b, c), (b, c, t)]
        else:
            js = [(0, a, b), (a, b, c), (b, c, t)]
        s = 0.0
        for p, q, w in js:
            ang = _ang(X[p], X[q], X[w])
            if ang is None:
                s = None
                break
            s += 180 - ang
        r[d] = s
    return r


def _quadros(res: dict, nome: str):
    s = next((x for x in res["sequencias"] if x["nome"] == nome), None)
    return None if s is None else s["quadros"]


def avaliar_pose(meta: dict, res: dict) -> dict:
    np = _np()
    seqs = {s["nome"]: s for s in meta["sequencias"]}
    out = {"sequencias": {}}
    # calibração: desvio médio de cada ponto (em comprimentos de tronco) e viés de cada ângulo
    # no neutro, depois de 1 s para assentar
    def escala(g):
        P = np.array([[np.nan] * 2 if v is None else v for v in g["pose2d"]], dtype=float)
        return float(np.linalg.norm((P[11] + P[12]) / 2 - (P[23] + P[24]) / 2)), P

    def pred2d(q):
        return np.array([v[:2] for v in q[0][0]["img"]], dtype=float) if q[0] else None

    neutro_q = _quadros(res, "neutro") or []
    off, vies = {}, {}
    acum = {k: [] for k in AVAL}
    acum_ang: dict = {}
    for i, q in enumerate(neutro_q):
        if i < 30 or not q[0]:
            continue
        g = seqs["neutro"]["gt"][i]
        s, G = escala(g)
        Pp = pred2d(q)
        for k in AVAL:
            if g["pose_visivel"][k] and np.all(np.isfinite(G[k])):
                acum[k].append((Pp[k] - G[k]) / s)
        ag, ap = angulos_corpo(g["pose3d"], False), angulos_corpo(q[0][0].get("mundo"), True)
        for k in ag:
            if ag[k] is not None and ap[k] is not None:
                acum_ang.setdefault(k, []).append(ap[k] - ag[k])
    for k, v in acum.items():
        if v:
            off[k] = np.mean(v, axis=0)
    for k, v in acum_ang.items():
        vies[k] = float(np.mean(v))
    out["calibracao"] = {"quadros": max(0, len(neutro_q) - 30), "desvio_ponto": {str(k): [round(float(x), 4) for x in v] for k, v in off.items()},
                         "vies_angulo": {k: round(v, 2) for k, v in vies.items()}}

    todos = {"erro2d": [], "erro2d_cal": [], "ang": {}, "ang_cal": {}}
    vis = {"visivel": [], "oculto": [], "fora": []}
    tempos, cpus = [], []
    for nome, s in seqs.items():
        if s["tipo"] != "corpo":
            continue
        qs = _quadros(res, nome)
        if qs is None:
            continue
        cal = s.get("lugar") != [0.0, 0.05, -3.4] and not s["espelho"]
        det, presente, fantasma = 0, 0, 0
        e2, e2c, ang, angc = [], [], {}, {}
        perdido_desde, voltas, saidas = None, [], []
        estado_gt, estado_mp, ultimo_gt = None, None, None
        for i, (q, g) in enumerate(zip(qs, s["gt"])):
            tempos.append(q[1])
            cpus.append(q[2])
            n_vis = sum(1 for k in (0, 11, 12, 13, 14, 15, 16, 23, 24) if g["pose_visivel"][k])
            tem = bool(q[0])
            if n_vis >= 3:
                presente += 1
                det += tem
            elif n_vis == 0 and tem:
                fantasma += 1
            # perda e volta: quadros entre a pessoa voltar (3+ pontos) e o rastreador achar
            gt_ok = n_vis >= 3
            if ultimo_gt is not None and gt_ok and not ultimo_gt:
                perdido_desde = i
            if perdido_desde is not None and tem:
                voltas.append(i - perdido_desde)
                perdido_desde = None
            if ultimo_gt is not None and not gt_ok and ultimo_gt:
                estado_gt = i
            if estado_gt is not None and not tem:
                saidas.append(i - estado_gt)
                estado_gt = None
            ultimo_gt = gt_ok
            if not tem:
                continue
            sc, G = escala(g)
            Pp = pred2d(q)
            for k in AVAL:
                if g["pose_visivel"][k] and np.all(np.isfinite(G[k])):
                    e = float(np.linalg.norm(Pp[k] - G[k]) / sc)
                    e2.append(e)
                    if cal and k in off:
                        e2c.append(float(np.linalg.norm(Pp[k] - off[k] * sc - G[k]) / sc))
            for k in range(33):
                if g["pose2d"][k] is None:
                    continue
                v = q[0][0]["img"][k][3]
                cat = "visivel" if g["pose_visivel"][k] else ("oculto" if g["pose_na_imagem"][k] else "fora")
                vis[cat].append(v)
            ag, ap = angulos_corpo(g["pose3d"], False), angulos_corpo(q[0][0].get("mundo"), True)
            for k in ag:
                # só com os três pontos do ângulo visíveis
                pts = {"cotovelo_e": (11, 13, 15), "cotovelo_d": (12, 14, 16), "ombro_e": (11, 13, 23, 24),
                       "ombro_d": (12, 14, 23, 24), "joelho_e": (23, 25, 27), "joelho_d": (24, 26, 28),
                       "tronco_giro": (11, 12), "tronco_incl": (11, 12)}[k]
                if ag[k] is None or ap[k] is None or not all(g["pose_visivel"][p] for p in pts):
                    continue
                d = ap[k] - ag[k]
                if k == "tronco_giro":
                    d = (d + 180) % 360 - 180
                ang.setdefault(k, []).append(abs(d))
                if cal and k in vies:
                    angc.setdefault(k, []).append(abs(d - vies[k]))
        row = {"quadros": len(qs), "com_pessoa": presente, "detectou": det,
               "deteccao": None if not presente else round(det / presente, 4), "fantasma": fantasma,
               "erro2d_p50": pct(e2, 50), "erro2d_p95": pct(e2, 95), "erro2d_cal_p50": pct(e2c, 50), "erro2d_cal_p95": pct(e2c, 95),
               "angulos_p50": {k: pct(v, 50) for k, v in ang.items()}, "angulos_p95": {k: pct(v, 95) for k, v in ang.items()},
               "angulos_cal_p50": {k: pct(v, 50) for k, v in angc.items()}, "angulos_cal_p95": {k: pct(v, 95) for k, v in angc.items()}}
        if voltas or saidas:
            row["quadros_para_voltar"] = voltas
            row["quadros_para_largar"] = saidas
        if nome == "neutro":
            # tremor: desvio do movimento quadro a quadro do pulso e do cotovelo, em px
            tr = []
            for k in (13, 14, 15, 16):
                serie = [np.array(q[0][0]["img"][k][:2]) - np.array(g["pose2d"][k]) for q, g in zip(qs[30:], s["gt"][30:])
                         if q[0] and g["pose2d"][k] is not None]
                if len(serie) > 3:
                    d = np.diff(np.array(serie), axis=0)
                    tr.append(float(np.sqrt((d ** 2).sum(axis=1).mean())))
            row["tremor_px"] = round(float(np.mean(tr)), 3) if tr else None
        out["sequencias"][nome] = row
        todos["erro2d"] += e2
        todos["erro2d_cal"] += e2c
        for k, v in ang.items():
            todos["ang"].setdefault(k, []).extend(v)
        for k, v in angc.items():
            todos["ang_cal"].setdefault(k, []).extend(v)
    bracos = [x for k in ("cotovelo_e", "cotovelo_d", "ombro_e", "ombro_d") for x in todos["ang_cal"].get(k, [])]
    bracos_raw = [x for k in ("cotovelo_e", "cotovelo_d", "ombro_e", "ombro_d") for x in todos["ang"].get(k, [])]
    out["geral"] = {
        "erro2d_p50": pct(todos["erro2d"], 50), "erro2d_p95": pct(todos["erro2d"], 95),
        "erro2d_cal_p50": pct(todos["erro2d_cal"], 50), "erro2d_cal_p95": pct(todos["erro2d_cal"], 95),
        "bracos_ang_p50": pct(bracos_raw, 50), "bracos_ang_p95": pct(bracos_raw, 95),
        "bracos_ang_cal_p50": pct(bracos, 50), "bracos_ang_cal_p95": pct(bracos, 95),
        "angulos_p50": {k: pct(v, 50) for k, v in todos["ang"].items()},
        "angulos_cal_p50": {k: pct(v, 50) for k, v in todos["ang_cal"].items()},
        "angulos_cal_p95": {k: pct(v, 95) for k, v in todos["ang_cal"].items()},
        "visibilidade": {cat: {"pontos": len(v), "acima_0_5": None if not v else round(sum(1 for x in v if x >= 0.5) / len(v), 4),
                               "p50": pct(v, 50)} for cat, v in vis.items()},
        "ms_p50": pct(tempos, 50), "ms_p95": pct(tempos, 95), "cpu_ms_p50": pct(cpus, 50),
    }
    com = sum(r["com_pessoa"] for r in out["sequencias"].values())
    out["geral"]["deteccao"] = None if not com else round(sum(r["detectou"] for r in out["sequencias"].values()) / com, 4)
    return out


def avaliar_maos(meta: dict, res: dict) -> dict:
    np = _np()
    seqs = {s["nome"]: s for s in meta["sequencias"]}

    def tam(g2d):
        P = np.array(g2d, dtype=float)
        return float(np.linalg.norm(P[9] - P[0]))

    # casa cada mão achada com a verdadeira mais próxima (média dos 21 pontos)
    def casar(q, g):
        pares = {}
        livres = list(range(len(q[0])))
        for lado in ("L", "R"):
            G = np.array(g["maos"][lado]["2d"], dtype=float)
            if not np.all(np.isfinite(G)):
                continue
            melhor, dm = None, None
            for k in livres:
                Pp = np.array([v[:2] for v in q[0][k]["img"]], dtype=float)
                d = float(np.linalg.norm(Pp - G, axis=1).mean())
                if dm is None or d < dm:
                    melhor, dm = k, d
            if melhor is not None and dm < 0.6 * max(tam(G), 1.0):
                pares[lado] = melhor
                livres.remove(melhor)
        return pares, livres

    # Curva dos dedos de duas fontes do MediaPipe: os pontos de mundo (metros) e os pontos da
    # imagem com o z relativo (pixels). Calibração por mão e por dedo com a mão aberta (q 15–44)
    # e fechada (q 60–89) de maos_neutro; a curva calibrada vai de 0 (aberta) a 1 (fechada).
    FONTES = {"mundo": lambda r: r["mundo"], "imagem": lambda r: [v[:3] for v in r["img"]]}
    qn = _quadros(res, "maos_neutro") or []
    ref = {f: {} for f in FONTES}
    for f, pega in FONTES.items():
        acum = {"aberta": {}, "fechada": {}}
        acum_gt = {"aberta": {}, "fechada": {}}
        for faixa, a, b in (("aberta", 15, 45), ("fechada", 60, 90)):
            for i in range(a, min(b, len(qn))):
                q, g = qn[i], seqs["maos_neutro"]["gt"][i]
                pares, _ = casar(q, g)
                for lado, k in pares.items():
                    cp, cg = curvas_mao(pega(q[0][k])), curvas_mao(g["maos"][lado]["3d"])
                    for d in DEDO_IDX:
                        if cp[d] is not None:
                            acum[faixa].setdefault((lado, d), []).append(cp[d])
                        acum_gt[faixa].setdefault((lado, d), []).append(cg[d])
        for chave in set(acum["aberta"]) & set(acum["fechada"]):
            ref[f][chave] = (float(np.mean(acum["aberta"][chave])), float(np.mean(acum["fechada"][chave])),
                             float(np.mean(acum_gt["aberta"][chave])), float(np.mean(acum_gt["fechada"][chave])))

    out = {"calibracao": {f: {f"{l}_{d}": [round(x, 1) for x in v] for (l, d), v in sorted(ref[f].items())} for f in FONTES},
           "sequencias": {}}
    tot = {"e2d": [], "tips": [], "oc": [], "lado": {"crua": [0, 0], "espelhada": [0, 0]}, "tam": [],
           "curva": {f: {"graus": [], "norm": [], "estado": [], "gesto": []} for f in FONTES}}
    tempos, cpus = [], []
    for nome, s in seqs.items():
        qs = _quadros(res, nome)
        if qs is None:
            continue
        presentes, achadas, falsas = 0, 0, 0
        lado_ok, lado_n = 0, 0
        e2d, tips, e_oc = [], [], []
        cv = {f: {"graus": [], "norm": [], "estado": [], "gesto": []} for f in FONTES}
        por_tam = []
        perdido, voltas = None, []
        ultimo = None
        for i, (q, g) in enumerate(zip(qs, s["gt"])):
            tempos.append(q[1])
            cpus.append(q[2])
            pares, livres = casar(q, g)
            falsas += len(livres)
            vis_algum = False
            for lado in ("L", "R"):
                m = g["maos"][lado]
                nvis = sum(m["visivel"])
                if not (m["visivel"][0] or m["na_imagem"][0]) or nvis < 8:
                    continue
                vis_algum = True
                presentes += 1
                G = np.array(m["2d"], dtype=float)
                h = tam(G)
                ach = lado in pares
                por_tam.append((h, ach))
                achadas += ach
                if not ach:
                    continue
                r = q[0][pares[lado]]
                Pp = np.array([v[:2] for v in r["img"]], dtype=float)
                e = np.linalg.norm(Pp - G, axis=1) / h
                for k in range(21):
                    if m["visivel"][k]:
                        e2d.append(float(e[k]))
                        if k in (4, 8, 12, 16, 20):
                            tips.append(float(e[k]))
                    elif m["na_imagem"][k]:
                        e_oc.append(float(e[k]))
                rot = r.get("lado")
                if rot:
                    lado_n += 1
                    lado_ok += (rot == "Left") == (lado == "L")
                cg = curvas_mao(m["3d"])
                for f, pega in FONTES.items():
                    cp = curvas_mao(pega(r))
                    # dedo "certo": dobrado (> 0,5) ou esticado igual à verdade, só quando a verdade
                    # está clara (fora de 0,3–0,7, isto é, fora das transições); gesto: os 5 certos
                    n_ok, n_claro = 0, 0
                    for d in DEDO_IDX:
                        if cp[d] is None or cg[d] is None:
                            continue
                        cv[f]["graus"].append(abs(cp[d] - cg[d]))
                        if (lado, d) in ref[f]:
                            ao, af, go, gf = ref[f][(lado, d)]
                            if abs(af - ao) > 1e-6 and abs(gf - go) > 1e-6:
                                npd, ngt = (cp[d] - ao) / (af - ao), (cg[d] - go) / (gf - go)
                                cv[f]["norm"].append(abs(npd - ngt))
                                if abs(ngt - 0.5) > 0.2:
                                    ok = (npd > 0.5) == (ngt > 0.5)
                                    cv[f]["estado"].append(ok)
                                    n_ok += ok
                                    n_claro += 1
                    if n_claro == 5:
                        cv[f]["gesto"].append(n_ok == 5)
            tem = bool(pares)
            if ultimo is not None and vis_algum and not ultimo:
                perdido = i
            if perdido is not None and tem:
                voltas.append(i - perdido)
                perdido = None
            ultimo = vis_algum

        def resumo_curva(c):
            return {"graus_p50": pct(c["graus"], 50), "graus_p95": pct(c["graus"], 95), "cal_p50": pct(c["norm"], 50),
                    "cal_p95": pct(c["norm"], 95), "dedos_certos": None if not c["estado"] else round(sum(c["estado"]) / len(c["estado"]), 4),
                    "gesto_certo": None if not c["gesto"] else round(sum(c["gesto"]) / len(c["gesto"]), 4)}
        row = {"quadros": len(qs), "maos_presentes": presentes, "achadas": achadas,
               "deteccao": None if not presentes else round(achadas / presentes, 4), "nao_casadas": falsas,
               "lado_igual_anatomico": None if not lado_n else round(lado_ok / lado_n, 4),
               "erro2d_p50": pct(e2d, 50), "erro2d_p95": pct(e2d, 95), "pontas_p50": pct(tips, 50), "pontas_p95": pct(tips, 95),
               "tampados_p50": pct(e_oc, 50), "tampados_p95": pct(e_oc, 95),
               "curva": {f: resumo_curva(c) for f, c in cv.items()}}
        if voltas:
            row["quadros_para_voltar"] = voltas
        out["sequencias"][nome] = row
        acc = tot["lado"]["espelhada" if s["espelho"] else "crua"]
        acc[0] += lado_ok
        acc[1] += lado_n
        if s["tipo"] == "mao":
            tot["e2d"] += e2d
            tot["tips"] += tips
            for f in FONTES:
                for k in cv[f]:
                    tot["curva"][f][k] += cv[f][k]
        tot["oc"] += e_oc
        tot["tam"] += por_tam
    faixas = [(0, 40), (40, 70), (70, 110), (110, 1e9)]
    def resumo_curva(c):
        return {"graus_p50": pct(c["graus"], 50), "graus_p95": pct(c["graus"], 95), "cal_p50": pct(c["norm"], 50),
                "cal_p95": pct(c["norm"], 95), "dedos_certos": None if not c["estado"] else round(sum(c["estado"]) / len(c["estado"]), 4),
                "gesto_certo": None if not c["gesto"] else round(sum(c["gesto"]) / len(c["gesto"]), 4)}
    out["geral"] = {
        "erro2d_p50": pct(tot["e2d"], 50), "erro2d_p95": pct(tot["e2d"], 95), "pontas_p50": pct(tot["tips"], 50),
        "tampados_p50": pct(tot["oc"], 50), "tampados_p95": pct(tot["oc"], 95),
        "curva": {f: resumo_curva(c) for f, c in tot["curva"].items()},
        "lado_igual_anatomico": {k: None if not v[1] else round(v[0] / v[1], 4) for k, v in tot["lado"].items()},
        "deteccao_por_tamanho_px": {f"{a:.0f}-{b:.0f}" if b < 1e8 else f"{a:.0f}+": (lambda xs: None if not xs else
                                    {"maos": len(xs), "deteccao": round(sum(xs) / len(xs), 4)})([ok for h, ok in tot["tam"] if a <= h < b])
                                    for a, b in faixas},
        "ms_p50": pct(tempos, 50), "ms_p95": pct(tempos, 95), "cpu_ms_p50": pct(cpus, 50),
    }
    return out


def escolher_pose(av: dict) -> dict:
    """O modelo mais barato que fica perto do melhor: detecção até 1 ponto percentual abaixo e
    ângulo calibrado dos braços (cotovelos e ombros, p50) até 2° acima. O p95 vem junto no
    relatório: nele pesam os braços apontados para a câmera, que nenhum modelo acerta bem."""
    ok = {m: v for m, v in av.items() if v and "geral" in v and v["geral"].get("bracos_ang_cal_p50") is not None}
    if not ok:
        return {"escolha": None, "motivo": "nenhum modelo avaliado"}
    best50 = min(v["geral"]["bracos_ang_cal_p50"] for v in ok.values())
    bestdet = max(v["geral"]["deteccao"] or 0 for v in ok.values())
    regra = "o mais barato com detecção ≥ melhor − 1 pp e ângulo dos braços calibrado (p50) ≤ melhor + 2°"
    for m in MODELOS_POSE:   # do mais barato ao mais caro
        if m not in ok:
            continue
        g = ok[m]["geral"]
        if (g["deteccao"] or 0) >= bestdet - 0.01 and g["bracos_ang_cal_p50"] <= best50 + 2:
            return {"escolha": m, "regra": regra, "melhor_p50": best50, "melhor_deteccao": bestdet}
    m = min(ok, key=lambda k: ok[k]["geral"]["bracos_ang_cal_p50"])
    return {"escolha": m, "regra": regra + " (nenhum passou: o de menor p50)", "melhor_p50": best50}


# --------------------------------------------------------------------------------------------

def run_compare(work: Path, previa: Path | None, so: list[str] | None = None) -> dict:
    rep = {"schema_version": 1, "stage": "P12", "sistema": platform.platform(), "python": sys.version.split()[0]}
    cenas_dir = work / "cenas"
    t0 = time.perf_counter()
    meta = construir_cenas(cenas_dir, work, previa, so)
    rep["cenas"] = {"quadros": meta["quadros"], "s_cenas": meta["s_cenas"], "s_render": meta["s_render"], "malha": meta["malha"],
                    "corpo": meta["corpo"], "W": meta["W"], "H": meta["H"], "fov": meta["fov"],
                    "sequencias": {s["nome"]: {"quadros": len(s["gt"]), "tipo": s["tipo"], "notas": s["notas"]} for s in meta["sequencias"]}}
    exe, lib, env, modelos = preparar_mp(work)
    rep["ambiente"] = env
    rep["modelos"] = {k: v for k, v in modelos.items() if k != "dir"}
    mdir = modelos["dir"]
    rep["pose"] = {}
    for m in MODELOS_POSE:
        arq = mdir / f"{m}.task"
        res, info = rodar_mp(exe, lib, "pose", arq, cenas_dir, work / f"{m}.json")
        row = {**info, "mb_modelo": round(arq.stat().st_size / 2 ** 20, 2)}
        if res:
            row["memoria"] = res["memoria"]
            row["ms_criar"] = res["ms_criar"][0] if res["ms_criar"] else None
            row.update(avaliar_pose(meta, res))
        rep["pose"][m] = row
    rep["escolha_pose"] = escolher_pose(rep["pose"])
    arq = mdir / "hand.task"
    res, info = rodar_mp(exe, lib, "mao", arq, cenas_dir, work / "hand.json", num=2)
    row = {**info, "mb_modelo": round(arq.stat().st_size / 2 ** 20, 2)}
    if res:
        row["memoria"] = res["memoria"]
        row["ms_criar"] = res["ms_criar"][0] if res["ms_criar"] else None
        row.update(avaliar_maos(meta, res))
    rep["maos"] = row
    rep["rede"] = sonda_rede(exe, lib, mdir / "pose_lite.task", cenas_dir, work)
    rep["s_total"] = round(time.perf_counter() - t0, 1)
    return rep


def summary(rep: dict) -> dict:
    out = {"cenas": rep.get("cenas", {}).get("quadros"), "escolha_pose": rep.get("escolha_pose"), "pose": {}, "rede": rep.get("rede")}
    for m, v in rep.get("pose", {}).items():
        if "geral" not in v:
            out["pose"][m] = {"erro": v.get("erro", "")[-300:]}
            continue
        g = v["geral"]
        out["pose"][m] = {k: g.get(k) for k in ("deteccao", "erro2d_p50", "erro2d_cal_p50", "bracos_ang_p50", "bracos_ang_cal_p50",
                                                 "bracos_ang_cal_p95", "ms_p50", "ms_p95", "cpu_ms_p50")}
        out["pose"][m]["visivel_oculto_fora"] = {k: x["acima_0_5"] for k, x in g["visibilidade"].items()}
        out["pose"][m]["mb_modelo"] = v.get("mb_modelo")
    mo = rep.get("maos", {})
    if "geral" in mo:
        g = mo["geral"]
        out["maos"] = {k: g.get(k) for k in ("erro2d_p50", "pontas_p50", "tampados_p50", "curva", "lado_igual_anatomico",
                                             "deteccao_por_tamanho_px", "ms_p50", "ms_p95")}
        out["maos"]["deteccao"] = {n: s["deteccao"] for n, s in mo["sequencias"].items()}
    else:
        out["maos"] = {"erro": mo.get("erro", "")[-300:]}
    return out


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # o console do Windows não é UTF-8
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("comparar")
    c.add_argument("--output", required=True)
    c.add_argument("--previa")
    c.add_argument("--work")
    c.add_argument("--so", nargs="*", help="só estas sequências (para testar)")
    r = sub.add_parser("resumo")
    r.add_argument("--report", required=True)
    r.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "resumo":
        rep = json.loads(Path(a.report).read_text(encoding="utf-8"))
        s = summary(rep)
        Path(a.output).write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(s, indent=1, ensure_ascii=False))
        return 0
    work = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="p12-"))
    work.mkdir(parents=True, exist_ok=True)
    rep = run_compare(work, Path(a.previa) if a.previa else None, a.so)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary(rep), indent=1, ensure_ascii=False))
    problemas = falhas(rep)
    for p in problemas:
        print("::error title=P12::" + p)
    return 1 if problemas else 0


def falhas(rep: dict) -> list[str]:
    """O que faz o comando sair com erro: fonte com SHA-256 diferente ou rastreador que não rodou."""
    out = []
    if not rep["cenas"]["corpo"].get("sha256_ok"):
        out.append("MakeHuman com SHA-256 diferente: " + json.dumps(rep["cenas"]["corpo"].get("arquivos")))
    if not rep["modelos"].get("sha256_ok"):
        out.append("modelo do MediaPipe com SHA-256 diferente: " + json.dumps(rep["modelos"].get("sha256")))
    for m, v in rep["pose"].items():
        if "erro" in v:
            out.append(f"{m} não rodou")
    if "erro" in rep["maos"]:
        out.append("hand não rodou")
    return out


if __name__ == "__main__":
    raise SystemExit(main())
