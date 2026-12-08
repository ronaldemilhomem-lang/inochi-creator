#!/usr/bin/env python3
"""P10: referência 3D — render offscreen, projeção, contexto GPU, leitores glTF e Raylib. Stdlib only.

`prototipo` compila tools/p10 com o ldc2 do PATH: unittests (projeção e leitor glTF), leitura dos
            modelos de exemplo do glTF (Khronos, commit fixado) e da cabeça de referência, e o fuzz
            do leitor (arquivos estragados de propósito).
`leitores`  baixa fastgltf (com simdjson) e cgltf em commits fixados (docs/p10/candidatos.json),
            confere os SHA-256, compila um teste C++ e roda a mesma leitura e o mesmo fuzz.
`raylib`    baixa e compila a Raylib fixada e renderiza a cabeça de referência numa janela
            escondida, num processo à parte (precisa de X11: no Linux, rodar com xvfb-run); mede
            a projeção pelos marcos, o tempo e a memória.
`editor`    roda o build de automação: a cabeça renderizada fora da tela no contexto OpenGL do
            editor, a projeção conferida pelos marcos, a cena do Inochi2D antes e depois (pixels e
            estado do OpenGL), ciclos de criar e apagar, e o painel medido.
`resumo`    resume um relatório de `editor`.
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
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "p10"))
import cabeca  # noqa: E402

D_DIR = ROOT / "tools" / "p10"
CATALOG = ROOT / "docs" / "p10" / "candidatos.json"
SIZE = 512


def executable(path: Path) -> Path:
    return path.with_suffix(".exe") if platform.system() == "Windows" and not path.suffix else path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_fetch(repo: str, commit: str, paths: list[str] | None, dest: Path) -> None:
    def git(*args):
        subprocess.run(["git", *args], cwd=dest, check=True, capture_output=True, text=True, timeout=900)
    dest.mkdir(parents=True)
    git("init", "-q")
    git("config", "core.autocrlf", "false")   # no Windows, o SHA-256 é dos bytes do repositório
    git("remote", "add", "origin", repo)
    if paths:
        git("config", "core.sparseCheckout", "true")
        (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(paths) + "\n", encoding="utf-8")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit)
    git("checkout", "-q", "FETCH_HEAD")


def fetch_entry(name: str, work: Path) -> tuple[Path, dict]:
    """Baixa uma fonte do catálogo (Git num commit fixado, ou arquivos por URL) e confere o SHA-256."""
    entry = json.loads(CATALOG.read_text(encoding="utf-8"))["fontes"][name]
    dest = work / name
    if "baixar" in entry:
        dest.mkdir(parents=True)
        hashes = {}
        for f, d in entry["baixar"].items():
            subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(dest / f), d["url"]], check=True, timeout=600)
            hashes[f] = sha256(dest / f) == d["sha256"]
        return dest, {"versao": entry["versao"], "sha256_ok": all(hashes.values()), "arquivos": hashes}
    git_fetch(entry["repositorio"], entry["commit"], entry.get("sparse"), dest)
    hashes = {f: (dest / f).is_file() and sha256(dest / f) == h for f, h in entry["arquivos"].items()}
    return dest, {"repositorio": entry["repositorio"], "commit": entry["commit"], "versao": entry.get("versao"),
                  "sha256_ok": all(hashes.values()), "arquivos": hashes}


def count_lines(paths) -> int:
    return sum(len(Path(p).read_text(encoding="utf-8", errors="replace").splitlines()) for p in paths)


def sample_models(work: Path) -> tuple[list[Path], dict]:
    dest, info = fetch_entry("modelos_exemplo", work)
    entry = json.loads(CATALOG.read_text(encoding="utf-8"))["fontes"]["modelos_exemplo"]
    head = work / "cabeca.glb"
    head.write_bytes(cabeca.gerar())
    return [head] + [dest / m for m in entry["modelos"]], info


# --------------------------------------------------------------------------------------------
# fuzz: os mesmos arquivos estragados para todos os leitores

def mutations(seeds: list[Path], n: int, out: Path, seed: int = 1010) -> list[Path]:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    for src in seeds:
        if src.suffix == ".gltf":   # os .gltf estragados continuam achando o .bin
            for b in src.parent.glob("*.bin"):
                shutil.copy(b, out / b.name)
    files = []
    for i in range(n):
        src = seeds[i % len(seeds)]
        data = bytearray(src.read_bytes())
        kind = i % 5
        if kind == 0:      # bytes trocados
            for _ in range(rng.randint(1, 8)):
                data[rng.randrange(len(data))] = rng.randrange(256)
        elif kind == 1:    # corte
            data = data[:rng.randrange(1, len(data))]
        elif kind == 2:    # número do JSON trocado por um enorme ou negativo
            text = data.decode("latin-1")
            idx = [k for k in range(len(text) - 1) if text[k] == ":" and text[k + 1].isdigit()]
            if idx:
                k = rng.choice(idx) + 1
                end = k
                while end < len(text) and text[end].isdigit():
                    end += 1
                text = text[:k] + rng.choice(["4294967295", "999999999999", "-1", "0", "65536"]) + text[end:]
            data = bytearray(text.encode("latin-1"))
        elif kind == 3:    # tamanho de pedaço do GLB ou byteLength trocado
            if data[:4] == b"glTF" and len(data) > 20:
                struct.pack_into("<I", data, rng.choice([8, 12]), rng.choice([0, 1, 0xFFFFFFF0, len(data) * 2]))
            else:
                text = data.decode("latin-1").replace('"byteLength":', '"byteLength":9', 1)
                data = bytearray(text.encode("latin-1"))
        else:              # bloco do meio repetido
            a = rng.randrange(len(data))
            b = min(len(data), a + rng.randint(1, 64))
            data = data[:b] + data[a:b] + data[b:]
        path = out / f"m{i:04d}{src.suffix}"
        path.write_bytes(bytes(data))
        files.append(path)
    return files


def hostile(out: Path) -> list[Path]:
    """Arquivos estragados de propósito, um defeito por arquivo (o primeiro é válido): o que cada
    leitor faz com eles diz se ele confere o que lê."""
    import base64
    out.mkdir(parents=True, exist_ok=True)
    pos = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)

    def doc(idx=(0, 1, 2), mut=None, data=None):
        bin_ = pos + struct.pack("<3H", *idx) + b"\0\0"
        d = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
             "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
             "buffers": [{"byteLength": len(bin_), "uri": "data:application/octet-stream;base64," + base64.b64encode(bin_).decode()}],
             "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 36}, {"buffer": 0, "byteOffset": 36, "byteLength": 6}],
             "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]},
                           {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"}]}
        if mut:
            mut(d)
        return (data or json.dumps(d)).encode()

    def setp(path, value):
        def f(d):
            o = d
            for k in path[:-1]:
                o = o[k]
            o[path[-1]] = value
        return f

    cases = {
        "valido": doc(),
        "no_em_ciclo": doc(mut=setp(["nodes"], [{"mesh": 0, "children": [1]}, {"children": [0]}])),
        "filho_inexistente": doc(mut=setp(["nodes"], [{"mesh": 0, "children": [7]}])),
        "malha_inexistente": doc(mut=setp(["nodes", 0, "mesh"], 9)),
        "acessor_alem_da_vista": doc(mut=setp(["accessors", 0, "count"], 1000)),
        "vista_alem_do_buffer": doc(mut=setp(["bufferViews", 0, "byteLength"], 4096)),
        "contagem_enorme": doc(mut=setp(["accessors", 0, "count"], 4294967295)),
        "indice_alem_dos_vertices": doc(idx=(0, 1, 7)),
        "deslocamento_desalinhado": doc(mut=setp(["accessors", 0, "byteOffset"], 1)),
        "passo_menor_que_o_elemento": doc(mut=setp(["bufferViews", 0, "byteStride"], 4)),
        "esparso_fora": doc(mut=setp(["accessors", 0, "sparse"], {"count": 1, "indices": {"bufferView": 1, "componentType": 5123},
                                                                   "values": {"bufferView": 0}})) ,
        "base64_quebrado": doc(mut=setp(["buffers", 0, "uri"], "data:application/octet-stream;base64,@@@@****")),
        "tipo_errado_em_position": doc(mut=setp(["accessors", 0, "type"], "VEC2")),
        "cena_inexistente": doc(mut=setp(["scene"], 5)),
        "chave_repetida": doc(data=doc().decode().replace('"scene": 0,', '"scene": 0, "scene": 0,', 1)),
        "lixo_depois_do_json": doc(data=doc().decode() + ' {"asset": {"version": "2.0"}}'),
        "json_aninhado_fundo": doc(data='{"asset":{"version":"2.0"},"extras":' + "[" * 200000 + "]" * 200000 + "}"),
        "cadeia_de_nos_longa": doc(mut=setp(["nodes"], [{"mesh": 0, "children": [1]}] + [{"children": [i + 2]} for i in range(19998)] + [{}])),
    }
    # esparso_fora: índice 0 aponta o primeiro vértice; troca para um índice além da contagem
    files = []
    for name, data in cases.items():
        path = out / f"h_{name}.gltf"
        if name == "esparso_fora":
            d = json.loads(data)
            bin_ = pos + struct.pack("<3H", 0, 1, 2) + b"\0\0" + struct.pack("<H", 99) + b"\0\0"
            d["buffers"][0] = {"byteLength": len(bin_), "uri": "data:application/octet-stream;base64," + base64.b64encode(bin_).decode()}
            d["bufferViews"].append({"buffer": 0, "byteOffset": 44, "byteLength": 2})
            d["accessors"][0]["sparse"]["indices"]["bufferView"] = 2
            data = json.dumps(d).encode()
        path.write_bytes(data)
        files.append(path)
    # GLB que diz ter mais bytes do que tem
    glb = bytearray(cabeca.gerar())
    struct.pack_into("<I", glb, 8, len(glb) + 4096)
    (out / "h_glb_tamanho_mentido.glb").write_bytes(bytes(glb))
    files.append(out / "h_glb_tamanho_mentido.glb")
    return files


def run_batch(cmd: list[str], files: list[Path], work: Path) -> dict:
    """Roda o leitor em lote; se o processo morre, o arquivo em andamento conta como queda e o
    lote recomeça no seguinte."""
    result = {"ok": 0, "erro": 0, "falha": 0, "queda": 0, "quedas": [], "por_arquivo": {}}
    pending = list(files)
    while pending:
        lst = work / "lote.txt"
        lst.write_text("\n".join(map(str, pending)) + "\n", encoding="utf-8")
        run = subprocess.run([*cmd, "lote", str(lst)], capture_output=True, text=True, timeout=1800)
        done = {}
        for line in run.stdout.splitlines():
            if "\t" in line:
                f, res = line.rsplit("\t", 1)
                done[f] = res
        for f in pending[:len(done)]:
            res = done.get(str(f), "erro")
            result[res] += 1
            result["por_arquivo"][f.name] = res
        if len(done) >= len(pending):
            break
        crashed = pending[len(done)]
        result["queda"] += 1
        result["por_arquivo"][crashed.name] = "queda"
        if len(result["quedas"]) < 10:
            result["quedas"].append(crashed.name)
        pending = pending[len(done) + 1:]
    result["arquivos"] = len(files)
    return result


# os hostis que são glTF válido (os outros têm um defeito cada)
HOSTIS_VALIDOS = {"h_valido.gltf", "h_json_aninhado_fundo.gltf", "h_cadeia_de_nos_longa.gltf"}


def hostile_verdict(res: dict) -> dict:
    per = res["por_arquivo"]
    return {"aceitou_invalido": sorted(f for f, r in per.items() if r == "ok" and f not in HOSTIS_VALIDOS),
            "recusou_valido": sorted(f for f, r in per.items() if r == "erro" and f in HOSTIS_VALIDOS),
            "quedas_ou_falhas": sorted(f for f, r in per.items() if r in ("queda", "falha"))}


# --------------------------------------------------------------------------------------------
# prototipo (D)

def build_d(exe: Path) -> dict:
    compiler = shutil.which("ldc2")
    if not compiler:
        raise SystemExit("ldc2 não encontrado no PATH")
    exe = executable(exe)
    exe.parent.mkdir(parents=True, exist_ok=True)
    tests = exe.with_name(exe.stem + "_unittest" + exe.suffix)
    libs = [str(D_DIR / "ivt_gltf.d"), str(D_DIR / "ivt_proj.d")]
    unit = subprocess.run([compiler, "-unittest", "-main", f"-I{D_DIR}", f"-of={tests}", *libs], capture_output=True, text=True)
    unit_run = subprocess.run([str(tests)], capture_output=True, text=True) if unit.returncode == 0 else None
    # sem -release: os limites de vetor continuam conferidos (um acesso fora vira "falha" no fuzz)
    main = subprocess.run([compiler, "-O", f"-I{D_DIR}", f"-of={exe}", str(D_DIR / "p10_gltf.d"), *libs],
                          capture_output=True, text=True)
    return {"exe": exe, "compilador": subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0],
            "unittest_ok": bool(unit_run and unit_run.returncode == 0),
            "unittest_saida": ((unit_run.stdout + unit_run.stderr) if unit_run else unit.stderr).strip()[-2000:],
            "executavel_ok": main.returncode == 0, "executavel_erro": main.stderr.strip()[-2000:]}


def build_cgltf_d(exe: Path, cg: Path) -> dict:
    """cgltf compilado pelo próprio LDC (ImportC): sem compilador de C no build do editor."""
    import time
    exe = executable(exe)
    exe.parent.mkdir(parents=True, exist_ok=True)
    t = time.perf_counter()
    r = subprocess.run([shutil.which("ldc2"), "-O", f"-P-I{cg}", f"-I{D_DIR}", f"-of={exe}", str(D_DIR / "p10_cgltf_d.d"),
                        str(D_DIR / "cgltf_impl.c")], capture_output=True, text=True, timeout=900)
    return {"exe": exe, "compilou": r.returncode == 0, "s_compilar": round(time.perf_counter() - t, 1),
            "erro": r.stderr.strip()[-1500:] if r.returncode else ""}


def read_models(cmd: list[str], models: list[Path]) -> list[dict]:
    run = subprocess.run([*cmd, "ler", *map(str, models)], capture_output=True, text=True, timeout=900)
    if run.returncode != 0:
        return [{"erro": run.stderr[-1000:]}]
    rows = json.loads(run.stdout)
    for r in rows:
        r["arquivo"] = Path(r["arquivo"]).name
    return rows


def run_prototype(exe: Path, fuzz_n: int) -> dict:
    built = build_d(exe)
    report = {"schema_version": 1, "stage": "P10", "sistema": platform.platform(),
              **{k: v for k, v in built.items() if k != "exe"}}
    if built["executavel_ok"]:
        with tempfile.TemporaryDirectory(prefix="ivt-p10-") as temp:
            work = Path(temp)
            models, info = sample_models(work)
            report["modelos_exemplo"] = info
            report["leitura"] = read_models([str(built["exe"])], models)
            seeds = [models[0], *[m for m in models if m.name in ("Box.glb", "BoxInterleaved.gltf", "Duck.glb", "SimpleSparseAccessor.gltf")]]
            hostile_files = hostile(work / "hostis")
            fuzz_files = mutations(seeds, fuzz_n, work / "fuzz")
            report["hostis"] = run_batch([str(built["exe"])], hostile_files, work)
            report["hostis"]["veredito"] = hostile_verdict(report["hostis"])
            report["fuzz"] = run_batch([str(built["exe"])], fuzz_files, work)
            del report["fuzz"]["por_arquivo"]
            # cgltf chamado do D (ImportC): a mesma leitura, no mesmo compilador do editor
            cg, cg_info = fetch_entry("cgltf", work)
            ci = build_cgltf_d(work / "cgltf_d" / "p10_cgltf_d", cg)
            row = {"fonte": cg_info, **{k: v for k, v in ci.items() if k != "exe"}}
            if ci["compilou"]:
                row["tamanho_executavel"] = Path(ci["exe"]).stat().st_size
                row["leitura"] = read_models([str(ci["exe"])], models)
                row["hostis"] = run_batch([str(ci["exe"])], hostile_files, work)
                row["hostis"]["veredito"] = hostile_verdict(row["hostis"])
                row["fuzz"] = run_batch([str(ci["exe"])], fuzz_files, work)
                del row["fuzz"]["por_arquivo"]
            report["cgltf_importc"] = row
    return report


# --------------------------------------------------------------------------------------------
# leitores (fastgltf e cgltf)

def run_readers(work: Path, fuzz_n: int) -> dict:
    """fastgltf, cgltf e o leitor em D lado a lado: os mesmos modelos, os mesmos arquivos hostis
    e o mesmo fuzz. O fuzz e os hostis usam um build com AddressSanitizer e UBSan nas bibliotecas
    C/C++ (um acesso fora da memória vira queda, como o limite de vetor do D vira falha)."""
    import concurrent.futures as cf
    import time
    report = {"schema_version": 1, "stage": "P10", "sistema": platform.platform(), "leitores": {}}
    cxx = shutil.which("g++")
    report["compilador"] = subprocess.run([cxx, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    models, info = sample_models(work)
    report["modelos_exemplo"] = info
    seeds = [models[0], *[m for m in models if m.name in ("Box.glb", "BoxInterleaved.gltf", "Duck.glb", "SimpleSparseAccessor.gltf")]]
    fuzz_files = mutations(seeds, fuzz_n, work / "fuzz")
    hostile_files = hostile(work / "hostis")
    harness = D_DIR / "p10_leitores.cpp"
    fg, fg_info = fetch_entry("fastgltf", work)
    sj, sj_info = fetch_entry("simdjson", work)
    su, su_info = fetch_entry("simdutf", work)
    cg, cg_info = fetch_entry("cgltf", work)
    fg_entry = json.loads(CATALOG.read_text(encoding="utf-8"))["fontes"]["fastgltf"]
    fg_srcs = [fg / f for f in fg_entry["fontes_compiladas"]]
    san = ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined", "-fno-omit-frame-pointer"]
    objs = work / "obj"
    objs.mkdir()

    def compile_one(args):
        src, out, flags = args
        t = time.perf_counter()
        r = subprocess.run([cxx, *flags, "-c", str(src), "-o", str(out)], capture_output=True, text=True, timeout=3600)
        return out, r.returncode, time.perf_counter() - t, [l for l in r.stderr.splitlines() if "error" in l][:4]

    fg_inc = [f"-I{fg / 'include'}", f"-I{sj}", f"-I{su}"]
    jobs = [(sj / "simdjson.cpp", objs / "simdjson.o", ["-O2", "-std=c++20", f"-I{sj}"]),
            (su / "simdutf.cpp", objs / "simdutf.o", ["-O2", "-std=c++20", f"-I{su}"])]
    for f in fg_srcs:
        jobs.append((f, objs / f"{f.stem}.o", ["-O2", "-std=c++20", *fg_inc]))
        jobs.append((f, objs / f"{f.stem}.asan.o", [*san, "-std=c++20", *fg_inc]))
    jobs += [(harness, objs / "h-fastgltf.o", ["-O2", "-std=c++20", "-DIVT_FASTGLTF", *fg_inc]),
             (harness, objs / "h-fastgltf.asan.o", [*san, "-std=c++20", "-DIVT_FASTGLTF", *fg_inc]),
             (harness, objs / "h-cgltf.o", ["-O2", "-std=c++17", "-DIVT_CGLTF", f"-I{cg}"]),
             (harness, objs / "h-cgltf.asan.o", [*san, "-std=c++17", "-DIVT_CGLTF", f"-I{cg}"])]
    with cf.ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
        built = {out.name: (rc, secs, errs) for out, rc, secs, errs in pool.map(compile_one, jobs)}
    errors = {k: v[2] for k, v in built.items() if v[0] != 0}

    def link(name, objects, flags=()):
        exe = work / name
        r = subprocess.run([cxx, *flags, *map(str, objects), "-o", str(exe)], capture_output=True, text=True, timeout=600)
        return exe if r.returncode == 0 else None

    secs = lambda names: round(sum(built[n][1] for n in names), 1)
    fg_o = [objs / f"{f.stem}.o" for f in fg_srcs]
    fg_a = [objs / f"{f.stem}.asan.o" for f in fg_srcs]
    deps = [objs / "simdjson.o", objs / "simdutf.o"]
    exes = {
        "fastgltf": (link("h-fastgltf", [objs / "h-fastgltf.o", *fg_o, *deps]),
                     link("a-fastgltf", [objs / "h-fastgltf.asan.o", *fg_a, *deps], ["-fsanitize=address,undefined"]),
                     fg_info | {"simdjson": sj_info, "simdutf": su_info},
                     secs(["simdjson.o", "simdutf.o", "h-fastgltf.o", *[o.name for o in fg_o]]),
                     {"biblioteca": count_lines([*fg_srcs, *(fg / "include" / "fastgltf").glob("*.hpp")]),
                      "simdjson": count_lines([sj / "simdjson.h", sj / "simdjson.cpp"]),
                      "simdutf": count_lines([su / "simdutf.h", su / "simdutf.cpp"])}),
        "cgltf": (link("h-cgltf", [objs / "h-cgltf.o"]), link("a-cgltf", [objs / "h-cgltf.asan.o"], ["-fsanitize=address,undefined"]),
                  cg_info, secs(["h-cgltf.o"]), {"biblioteca": count_lines([cg / "cgltf.h"])}),
    }
    for name, (exe, asan, src_info, compile_s, lines) in exes.items():
        row = dict(src_info)
        row["compilou"] = exe is not None and asan is not None
        if not row["compilou"]:
            row["erros_compilacao"] = errors
        row["s_compilar"] = compile_s
        row["linhas_fonte"] = lines
        if exe:
            row["tamanho_executavel"] = exe.stat().st_size
            row["leitura"] = read_models([str(exe)], models)
        if asan:
            row["hostis"] = run_batch([str(asan)], hostile_files, work)
            row["hostis"]["veredito"] = hostile_verdict(row["hostis"])
            row["fuzz"] = run_batch([str(asan)], fuzz_files, work)
        report["leitores"][name] = row
    if shutil.which("ldc2"):
        t = time.perf_counter()
        d = build_d(work / "d" / "p10_gltf")
        row = {"compilador": d["compilador"], "compilou": d["executavel_ok"], "unittest_ok": d["unittest_ok"],
               "s_compilar": round(time.perf_counter() - t, 1),
               "linhas_fonte": {"biblioteca": count_lines([D_DIR / "ivt_gltf.d"])}}
        if d["executavel_ok"]:
            row["tamanho_executavel"] = Path(d["exe"]).stat().st_size
            row["leitura"] = read_models([str(d["exe"])], models)
            row["hostis"] = run_batch([str(d["exe"])], hostile_files, work)
            row["hostis"]["veredito"] = hostile_verdict(row["hostis"])
            row["fuzz"] = run_batch([str(d["exe"])], fuzz_files, work)
        report["leitores"]["d"] = row
    # fuzz: quem aceita o quê (não há gabarito para um arquivo estragado ao acaso)
    accepted = {k: {f for f, r in v["fuzz"]["por_arquivo"].items() if r == "ok"}
                for k, v in report["leitores"].items() if "fuzz" in v}
    if accepted:
        every = set.intersection(*accepted.values())
        report["fuzz_comparacao"] = {"aceitos_por_todos": len(every),
                                     **{f"so_{k}_aceita": len(v - set.union(*(w for n, w in accepted.items() if n != k)))
                                        for k, v in accepted.items()},
                                     **{f"{k}_recusa_e_outro_aceita": len(set.union(*(w for n, w in accepted.items() if n != k)) - v)
                                        for k, v in accepted.items()}}
    for v in report["leitores"].values():
        if "fuzz" in v:
            del v["fuzz"]["por_arquivo"]
    return report


# --------------------------------------------------------------------------------------------
# casos de projeção (os mesmos para o editor e a Raylib)

MARK_NAMES = list(cabeca.MARCOS)
MARK_COLORS = [[int(round(c * 255)) for c in cabeca.MARCOS[n][1]] for n in MARK_NAMES]


def projection_cases() -> list[dict]:
    cases = []
    for ax in (-45, -30, -15, 0, 15, 30, 45):
        for ay in (-30, 0, 30):
            for az in (-20, 0, 20):
                cases.append({"angulos": [ax, ay, az], "perspectiva": True})
    for ang in ([80, 0, 0], [-80, 0, 0], [0, 60, 0], [0, -60, 0], [0, 0, 90], [35, 25, -15]):
        cases.append({"angulos": ang, "perspectiva": True})
    for ang in ([0, 0, 0], [30, 0, 0], [0, 30, 0], [0, 0, 30], [35, 25, -15]):
        cases.append({"angulos": ang, "perspectiva": False})
    return cases


def check_projection(cases: list[dict], measured: list[dict], width: int, height: int) -> dict:
    """Compara os marcos medidos com a projeção calculada em Python (tools/p10/cabeca.py). Só os
    marcos inteiros à mostra entram no erro do centroide; os parciais são só contados; os ocultos
    não podem ter nenhum pixel."""
    errs, ratios = [], []
    counts = {"inteiro": 0, "inteiro_sem_pixel": 0, "parcial": 0, "oculto_ok": 0, "oculto_aparece": 0}
    worst = None
    for case, meas in zip(cases, measured):
        persp = case["perspectiva"]
        R = cabeca._rot(*case["angulos"])
        for k, name in enumerate(MARK_NAMES):
            centre = cabeca.MARCOS[name][0]
            px, cx, cy = meas["marcas"][k]
            sit = cabeca.situacao_marco(name, case["angulos"], perspectiva=persp)
            if sit == "inteiro":
                if px == 0:
                    counts["inteiro_sem_pixel"] += 1
                    continue
                counts["inteiro"] += 1
                ex, ey = cabeca.projetar(centre, case["angulos"], width, height, perspectiva=persp)
                e = math.hypot(cx - ex, cy - ey)
                errs.append(e)
                if worst is None or e > worst[0]:
                    worst = (e, case["angulos"], persp, name)
                # área esperada do disco (aproximada: raio na profundidade do centro)
                if persp:
                    z = 3.0 - sum(R[2][i] * centre[i] for i in range(3))
                    r_px = cabeca.RAIO_MARCO / math.sqrt(z * z - cabeca.RAIO_MARCO ** 2) / math.tan(math.radians(15)) * height / 2
                else:
                    r_px = cabeca.RAIO_MARCO / 0.8 * height / 2
                ratios.append(px / (math.pi * r_px * r_px))
            elif sit == "parcial":
                counts["parcial"] += 1
            elif px == 0:
                counts["oculto_ok"] += 1
            else:
                counts["oculto_aparece"] += 1
    errs.sort()
    return {"marcos_inteiros_erro_max_px": errs[-1] if errs else None,
            "marcos_inteiros_erro_medio_px": sum(errs) / len(errs) if errs else None,
            "marcos_inteiros_erro_p95_px": errs[int(0.95 * (len(errs) - 1))] if errs else None,
            "area_medida_sobre_esperada": [min(ratios), max(ratios)] if ratios else None,
            "pior": {"erro_px": worst[0], "angulos": worst[1], "perspectiva": worst[2], "marco": worst[3]} if worst else None,
            **counts}


def png(rgba: bytes, w: int, h: int) -> bytes:
    raw = b"".join(b"\0" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# --------------------------------------------------------------------------------------------
# editor

def editor_script(work: Path, puppet: Path) -> tuple[list[dict], Path, list[Path]]:
    glb = work / "cabeca.glb"
    glb.write_bytes(cabeca.gerar())
    out = work / "projecao.json"
    saved = [work / f"img{i}.rgba" for i in range(3)]
    cases = projection_cases()
    first_ortho = next(i for i, c in enumerate(cases) if not c["perspectiva"])
    save_idx = [cases.index({"angulos": [0, 0, 0], "perspectiva": True}), cases.index({"angulos": [35, 25, -15], "perspectiva": True}),
                first_ortho]
    steps = [
        {"acao": "abrir", "arquivo": str(puppet)},
        {"acao": "esperar", "quadros": 10},
        {"acao": "ref3d", "modelo": str(glb), "largura": SIZE, "altura": SIZE},
        {"acao": "ref3d_projecao", "casos": cases, "cores": MARK_COLORS, "saida": str(out),
         "salvar": {str(i): str(p) for i, p in zip(save_idx, saved)}},
        {"acao": "ref3d_conflito", "casos": [[0, 0, 0], [30, 10, 0], [-45, -20, 15], [80, 0, 0], [0, 60, -30]]},
        {"acao": "ref3d_conflito", "casos": [[0, 0, 0]], "controle": True},
        # 1º lote: aquece o driver e o alocador; 2º: cada um com o seu shader; 3º: o desenho final
        {"acao": "ref3d_ciclos", "n": 300, "largura": SIZE, "altura": SIZE},
        {"acao": "ref3d_ciclos", "n": 300, "largura": SIZE, "altura": SIZE, "programa_proprio": True},
        {"acao": "ref3d_ciclos", "n": 300, "largura": SIZE, "altura": SIZE},
        {"acao": "ref3d_painel", "abrir": False},
        {"acao": "esperar", "quadros": 10},
        {"acao": "medir", "quadros": 30, "janela": "Viewport###Viewport"},
        {"acao": "ref3d_painel", "abrir": True, "angulos": [25, 10, -8], "perspectiva": True},
        {"acao": "esperar", "quadros": 10},
        {"acao": "medir", "quadros": 30, "janela": "Referencia 3D IVT###Ref3DIVT"},
        {"acao": "ref3d_painel", "abrir": True},
        {"acao": "ref3d_painel", "abrir": False},
        {"acao": "esperar", "quadros": 3},
        {"acao": "ref3d_fim"},
        {"acao": "esperar", "quadros": 3},
        {"acao": "estado"},
    ]
    return steps, out, saved


def run_editor(out_dir: Path, exe: str, mesa: bool, xvfb: bool, timeout: float, puppet: Path | None, images: Path | None) -> dict:
    import a06_roundtrip as roundtrip
    windows = platform.system() == "Windows"
    with tempfile.TemporaryDirectory(prefix="ivt-p10-") as temp:
        work = Path(temp)
        if puppet is None:
            import q01_fixtures
            data = q01_fixtures.corpus()["chibi-30.inx"][0]
            puppet = work / "chibi-30.inx"
            puppet.write_bytes(data)
        puppet = puppet.resolve()
        if windows:
            import a06_open_models
            a06_open_models.prepare_app(out_dir, work, mesa, exe=exe)
        else:
            shutil.copytree(out_dir, work / "app")
        steps, out, saved = editor_script(work, puppet)
        # o Mesa (llvmpipe) diz no log qual chamada do OpenGL deu erro: aponta a origem do erro
        # que o editor original gera
        old = os.environ.get("MESA_DEBUG")
        os.environ["MESA_DEBUG"] = "1"
        try:
            run = roundtrip.run_script(work / "app", exe, work / "processo", steps, timeout, xvfb)
        finally:
            if old is None:
                del os.environ["MESA_DEBUG"]
            else:
                os.environ["MESA_DEBUG"] = old
        log = work / "processo" / "saida.log"
        mesa = {}
        if log.is_file():
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                if "Mesa" in line and ("error" in line.lower() or "warning" in line.lower()):
                    mesa[line.strip()] = mesa.get(line.strip(), 0) + 1
        measured = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else None
        if images:
            images.mkdir(parents=True, exist_ok=True)
            for i, p in enumerate(saved):
                if p.is_file():
                    (images / f"p10-cabeca-{i}.png").write_bytes(png(p.read_bytes(), SIZE, SIZE))
    report = {"schema_version": 1, "stage": "P10", "sistema": platform.platform(), "boneco": puppet.name,
              "processo": {k: run.get(k) for k in ("exit_code", "timeout", "concluido", "crashdumps", "relatorios_de_erro")},
              "mensagens_do_mesa": dict(sorted(mesa.items(), key=lambda kv: -kv[1])[:20]),
              "passos": run["passos"]}
    if measured:
        report["projecao"] = check_projection(projection_cases(), measured["casos"], measured["largura"], measured["altura"])
        ms = sorted(c["ms_render"] for c in measured["casos"])
        rd = sorted(c["ms_leitura"] for c in measured["casos"])
        report["projecao"]["ms_render_mediana"] = ms[len(ms) // 2]
        report["projecao"]["ms_leitura_mediana"] = rd[len(rd) // 2]
        report["projecao"]["erros_antes"] = measured["erros_antes"]
        report["projecao"]["erros_gl"] = measured["erros_gl"]
    return report


def summary(report: dict) -> dict:
    steps = report["passos"]
    by = lambda a: [s for s in steps if s.get("acao") == a]
    conf = by("ref3d_conflito")
    cyc = by("ref3d_ciclos")
    meds = by("medir")
    pan = by("ref3d_painel")
    out = {"processo": report["processo"], "falhas": [s.get("acao") for s in steps if not s.get("ok")],
           "mensagens_do_mesa": report.get("mensagens_do_mesa"),
           "boneco": report.get("boneco"), "carga": {k: by("ref3d")[0].get(k) for k in ("vertices", "triangulos", "primitivas", "ms_leitura", "ms_envio", "memoria_antes",
                                                         "memoria_depois")} if by("ref3d") else None,
           "projecao": report.get("projecao")}
    if conf:
        out["conflito"] = {"casos": len(conf[0]["casos"]), "iguais": conf[0]["iguais"], "estados_conferidos": conf[0]["estados_conferidos"],
                           "pixels_da_cena": conf[0]["casos"][0]["pixels_da_cena"], "viewport": conf[0]["viewport"],
                           "base_bytes_diferentes": conf[0].get("base_bytes_diferentes"),
                           "fisica_parada": conf[0].get("fisica_parada"), "automacoes_paradas": conf[0].get("automacoes_paradas"),
                           "bytes_diferentes": [c["bytes_diferentes"] for c in conf[0]["casos"]],
                           "estado_diferente": sorted({d for c in conf[0]["casos"] for d in c["estado_diferente"]}),
                           **{k: conf[0].get(k) for k in ("erros_antes", "erros_inochi2d", "erros_captura", "erros_ref3d")}}
        if len(conf) > 1:
            out["controle"] = {"bytes_diferentes": conf[1]["casos"][0]["bytes_diferentes"],
                               "estado_diferente": conf[1]["casos"][0]["estado_diferente"]}
    keys = ("ms_por_ciclo", "memoria_antes", "memoria_por_25_ciclos", "heap_gc_por_25_ciclos", "objetos_criados",
            "objetos_vivos", "erros_antes", "erros_gl")
    for name, c in zip(("ciclos_aquecimento", "ciclos_programa_proprio", "ciclos"), cyc):
        out[name] = {k: c.get(k) for k in keys}
        mem = c.get("memoria_por_25_ciclos") or []
        if mem and c.get("memoria_antes", -1) > 0:
            out[name]["kb_por_ciclo"] = (mem[-1] - c["memoria_antes"]) / 1024 / (len(mem) * 25)
    later = [c for c in cyc[1:] if c.get("memoria_por_25_ciclos") and c.get("memoria_antes", -1) > 0]
    if len(later) == 2 and out.get("carga"):
        # o que cada ciclo pede ao driver: cor RGBA8 e profundidade (4 bytes) no tamanho cheio e na
        # metade, mais os vértices (10 floats) e os índices (uint32)
        alloc = SIZE * SIZE * 8 + (SIZE // 2) ** 2 * 8 + out["carga"]["vertices"] * 40 + out["carga"]["triangulos"] * 12
        grown = sum(c["memoria_por_25_ciclos"][-1] - c["memoria_antes"] for c in later)
        n = sum(len(c["memoria_por_25_ciclos"]) * 25 for c in later)
        out["vazamento"] = {"kb_alocados_por_ciclo": alloc / 1024, "kb_crescidos_por_ciclo_depois_do_aquecimento": grown / 1024 / n,
                            "fracao": grown / n / alloc}
    if len(meds) >= 2:
        def m(s):
            v = sorted(s["quadros_ms"])
            return {"ms_mediana": v[len(v) // 2], "ms_max": v[-1], "vertices": sorted(s["vertices"])[len(s["vertices"]) // 2]}
        out["quadro_sem_painel"] = m(meds[0])
        out["quadro_com_painel"] = m(meds[1])
    if len(pan) >= 3:
        out["painel_ms_render_mediana"] = pan[2].get("ms_render_mediana")
    if by("ref3d_fim"):
        out["fim"] = {k: by("ref3d_fim")[0].get(k) for k in ("objetos_vivos", "programa_comum_vivo", "erros_gl")}
    return out


def editor_ok(summ: dict) -> bool:
    """O render 3D não gera erro do OpenGL nem muda a cena do Inochi2D; a projeção bate com a
    calculada; nada sobra depois dos ciclos; o controle prova que a comparação pega estado vazado."""
    p = summ.get("projecao") or {}
    c = summ.get("conflito") or {}
    k = summ.get("ciclos") or {}
    ctrl = summ.get("controle") or {}
    return bool(summ["processo"]["concluido"] and not summ["falhas"]
                and p.get("marcos_inteiros_erro_max_px") is not None and p["marcos_inteiros_erro_max_px"] <= 0.5
                and p.get("inteiro_sem_pixel") == 0 and p.get("oculto_aparece") == 0 and not p.get("erros_gl")
                and c.get("base_bytes_diferentes") == 0
                and c.get("iguais") == c.get("casos") and c.get("pixels_da_cena", 0) > 0
                and not c.get("erros_ref3d") and not c.get("erros_captura")
                and ctrl.get("bytes_diferentes", 0) > 0
                and all((summ.get(n) or {}).get("objetos_vivos") == 0 and not (summ.get(n) or {}).get("erros_gl")
                        for n in ("ciclos_aquecimento", "ciclos_programa_proprio", "ciclos"))
                and (summ.get("vazamento") or {}).get("fracao", 1) < 0.05
                and summ.get("fim") == {"objetos_vivos": 0, "programa_comum_vivo": False, "erros_gl": []})


# --------------------------------------------------------------------------------------------
# raylib

def run_raylib(work: Path) -> dict:
    """A Raylib fixada compilada aqui (GLFW em X11, OpenGL 3.3) renderiza a cabeça numa janela
    escondida, num processo à parte: os mesmos casos de projeção do editor."""
    import time
    src, info = fetch_entry("raylib", work)
    report = {"schema_version": 1, "stage": "P10", "sistema": platform.platform(), "raylib": info}
    cc = shutil.which("gcc")
    report["compilador"] = subprocess.run([cc, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    raysrc = src / "src"
    objs, errors = [], []
    t = time.perf_counter()
    for c in ("rcore.c", "rshapes.c", "rtextures.c", "rtext.c", "rmodels.c", "rglfw.c"):
        o = work / (c[:-2] + ".o")
        r = subprocess.run([cc, "-O2", "-std=gnu99", "-DPLATFORM_DESKTOP_GLFW", "-D_GLFW_X11", "-DGRAPHICS_API_OPENGL_33", "-D_GNU_SOURCE",
                            f"-I{raysrc}", f"-I{raysrc / 'external' / 'glfw' / 'include'}", "-c", str(raysrc / c), "-o", str(o)],
                           capture_output=True, text=True, timeout=900)
        if r.returncode:
            errors.append(f"{c}: " + "; ".join(l for l in r.stderr.splitlines() if "error" in l)[:400])
        objs.append(str(o))
    exe = work / "h-raylib"
    r = subprocess.run([cc, "-O2", f"-I{raysrc}", str(D_DIR / "p10_raylib.c"), *objs, "-o", str(exe),
                        "-lGL", "-lm", "-lpthread", "-ldl", "-lrt", "-lX11"], capture_output=True, text=True, timeout=900)
    report["s_compilar"] = round(time.perf_counter() - t, 1)
    report["compilou"] = r.returncode == 0 and not errors
    if not report["compilou"]:
        report["erros"] = (errors + [l for l in r.stderr.splitlines() if "error" in l or "undefined" in l])[:8]
        return report
    report["tamanho_executavel"] = exe.stat().st_size
    report["linhas_fonte"] = count_lines(p for p in raysrc.rglob("*") if p.suffix in (".c", ".h"))
    glb = work / "cabeca.glb"
    glb.write_bytes(cabeca.gerar())
    cases = projection_cases()
    cfg = work / "casos.txt"
    cfg.write_text("".join(f"{c['angulos'][0]} {c['angulos'][1]} {c['angulos'][2]} {1 if c['perspectiva'] else 0}\n" for c in cases))
    cores = work / "cores.txt"
    cores.write_text("".join(f"{a} {b} {c}\n" for a, b, c in MARK_COLORS))
    run = subprocess.run([str(exe), str(glb), str(cfg), str(cores), str(SIZE)], capture_output=True, text=True, timeout=900)
    report["saida_codigo"] = run.returncode
    if run.returncode != 0:
        report["erro"] = run.stderr[-1500:]
        return report
    res = json.loads(run.stdout)
    for k in ("ms_iniciar", "ms_carregar", "malhas", "gl", "memoria"):
        report[k] = res.get(k)
    report["projecao"] = check_projection(cases, res["casos"], SIZE, SIZE)
    ms = [c["ms_render"] for c in res["casos"]]
    report["projecao"]["ms_render_primeiro"] = ms[0]
    rest = sorted(ms[1:])
    report["projecao"]["ms_render_mediana"] = rest[len(rest) // 2]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("prototipo", "leitores", "raylib", "editor", "resumo"))
    parser.add_argument("--exe", type=Path, help="prototipo: onde compilar o executável de medida")
    parser.add_argument("--fuzz", type=int, default=500)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "out")
    parser.add_argument("--app-exe", default=None)
    parser.add_argument("--inx", type=Path, help="editor: boneco a abrir (padrão: chibi-30 do Q01)")
    parser.add_argument("--imagens", type=Path, help="editor: onde gravar PNG de três renders")
    parser.add_argument("--mesa", action="store_true")
    parser.add_argument("--xvfb", action="store_true")
    parser.add_argument("--timeout", type=float, default=1200)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    def save(report):
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if args.command == "prototipo":
        report = run_prototype(args.exe, args.fuzz)
        save(report)
        fz = report.get("fuzz", {})
        hs = report.get("hostis", {})
        checks = {"unittest": report.get("unittest_ok"), "executavel": report.get("executavel_ok"),
                  "modelos_sha256": report.get("modelos_exemplo", {}).get("sha256_ok"),
                  "leitura": all(r.get("ok") for r in report.get("leitura", [{}])),
                  "hostis_nenhum_invalido_passa": bool(hs) and not hs["veredito"]["aceitou_invalido"]
                  and hs["por_arquivo"].get("h_valido.gltf") == "ok" and not hs["veredito"]["quedas_ou_falhas"],
                  "fuzz_sem_falha_nem_queda": bool(fz) and fz["falha"] == 0 and fz["queda"] == 0}
        ci = report.get("cgltf_importc", {})
        checks["cgltf_importc"] = bool(ci.get("compilou") and ci.get("fonte", {}).get("sha256_ok")
                                       and all(r.get("ok") for r in ci.get("leitura", [{}]))
                                       and [(r.get("vertices"), r.get("triangulos")) for r in ci.get("leitura", [])]
                                       == [(r.get("vertices"), r.get("triangulos")) for r in report.get("leitura", [])]
                                       and not ci.get("hostis", {}).get("veredito", {}).get("quedas_ou_falhas", [1])
                                       and ci.get("fuzz", {}).get("queda", 1) == 0 and ci.get("fuzz", {}).get("falha", 1) == 0)
        print("::notice title=p10_prototipo::" + json.dumps(checks, ensure_ascii=False))
        return 0 if all(checks.values()) else 1
    if args.command == "leitores":
        with tempfile.TemporaryDirectory(prefix="ivt-p10l-") as temp:
            report = run_readers(Path(temp), args.fuzz)
        save(report)
        checks = {k: bool(v.get("sha256_ok", True) and v.get("compilou") and all(r.get("ok") for r in v.get("leitura", [{}])))
                  for k, v in report["leitores"].items()}
        print("::notice title=p10_leitores::" + json.dumps(checks, ensure_ascii=False))
        return 0 if all(checks.values()) else 1
    if args.command == "raylib":
        with tempfile.TemporaryDirectory(prefix="ivt-p10r-") as temp:
            report = run_raylib(Path(temp))
        save(report)
        ok = bool(report.get("raylib", {}).get("sha256_ok") and report.get("compilou") and report.get("saida_codigo") == 0)
        print("::notice title=p10_raylib::" + json.dumps({"compilou": report.get("compilou"),
                                                           "projecao": (report.get("projecao") or {}).get("marcos_inteiros_erro_max_px")}))
        return 0 if ok else 1
    if args.command == "editor":
        exe = args.app_exe or ("inochi-creator-automacao.exe" if platform.system() == "Windows" else "inochi-creator-automacao")
        report = run_editor(args.out_dir, exe, args.mesa, args.xvfb, args.timeout, args.inx, args.imagens)
        save(report)
        summ = summary(report)
        print("::notice title=p10_editor::" + json.dumps({"falhas": summ["falhas"], "projecao": summ.get("projecao"),
                                                          "conflito": summ.get("conflito")}, ensure_ascii=False))
        return 0 if editor_ok(summ) else 1
    if args.command == "resumo":
        result = summary(json.loads(args.report.read_text(encoding="utf-8")))
        text = json.dumps(result, ensure_ascii=False, indent=1)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
