#!/usr/bin/env python3
"""Mutation check for the P03 ABI test suite (stdlib only).

Copies the pilot to a temporary tree, injects one known defect at a time in the C++ module
or the D binding, rebuilds and runs the test executable. Every mutation must be detected
(a failing test or an aborted process); the unmutated baseline must pass. Proves that the
suite can fail for each contract rule it claims to check. Linux or Windows.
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

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = platform.system() == "Windows"
CPP = "modulo/src/ivt_piloto.cpp"

AFFINE_RESULT_PREFLIGHT = (
    "        for (std::uint64_t i = 0; i < count; ++i) {\n"
    "            const float x = in_xy[2 * i], y = in_xy[2 * i + 1];\n"
    "            const float next_x = a * x + c * y + tx;\n"
    "            const float next_y = b * x + d * y + ty;\n"
    "            if (!std::isfinite(next_x) || !std::isfinite(next_y)) {\n"
    "                fail(IVT_ERR_LIMIT_EXCEEDED, \"resultado fora do intervalo float32 finito\");\n"
    "            }\n"
    "        }\n"
)

MUTATIONS = [
    {"id": "M01", "regra": "uma operação por handle (BUSY)", "arquivo": CPP, "modo": "estatico",
     "de": '        require(matrix6 != nullptr, "matriz nula");\n        BusyScope busy(handle);\n',
     "para": '        require(matrix6 != nullptr, "matriz nula");\n'},
    {"id": "M02", "regra": "buffer insuficiente não é escrito", "arquivo": CPP, "modo": "estatico",
     "de": "    if (capacity < needed) return IVT_ERR_BUFFER_TOO_SMALL;\n",
     "para": "    if (capacity < needed) {\n        if (buffer != nullptr && capacity != 0) std::memset(buffer, 'x', "
             "static_cast<std::size_t>(capacity));\n        return IVT_ERR_BUFFER_TOO_SMALL;\n    }\n"},
    {"id": "M03", "regra": "saída anulada em falha", "arquivo": CPP, "modo": "estatico",
     "de": '        require(out_buffer != nullptr, "out_buffer nulo");\n        *out_buffer = nullptr;\n',
     "para": '        require(out_buffer != nullptr, "out_buffer nulo");\n'},
    {"id": "M04", "regra": "nenhum objeto do módulo vaza", "arquivo": CPP, "modo": "estatico",
     "de": "        auto result = std::make_unique<ivt_piloto_buffer>();\n",
     "para": "        auto* leaked = new ivt_piloto_buffer();\n        (void)leaked;\n"
             "        auto result = std::make_unique<ivt_piloto_buffer>();\n"},
    {"id": "M05", "regra": "mensagem de erro por thread", "arquivo": CPP, "modo": "estatico",
     "de": "thread_local std::string t_last_error;\n", "para": "std::string t_last_error;\n"},
    {"id": "M06", "regra": "sucesso termina com mensagem vazia", "arquivo": CPP, "modo": "estatico",
     "de": "        body();\n        // Uma chamada reentrante que falhou dentro de um callback não pode deixar\n"
           "        // mensagem de erro após o sucesso da operação externa.\n        t_last_error.clear();\n",
     "para": "        body();\n"},
    {"id": "M07", "regra": "cancelamento atendido", "arquivo": CPP, "modo": "estatico",
     "de": "    if (handle->cancel_requested.exchange(false, std::memory_order_acq_rel)) {\n",
     # Condição não constante: com /WX o MSVC recusa "if (false && ...)" (C4127).
     "para": "    if (handle->cancel_requested.load() && handle->max_vertices == 0) {\n"},
    {"id": "M08", "regra": "UTF-8 validado", "arquivo": CPP, "modo": "estatico",
     "de": "bool valid_utf8_without_nul(const unsigned char* bytes, std::uint64_t length) noexcept {\n",
     "para": "bool valid_utf8_without_nul(const unsigned char* bytes, std::uint64_t length) noexcept {\n"
             "    if (bytes != nullptr || length == 0) return true;\n"},
    {"id": "M09", "regra": "exceção de tipo desconhecido contida", "arquivo": CPP, "modo": "estatico",
     "de": '    } catch (...) {\n        set_error("exceção interna de tipo desconhecido contida", nullptr);\n'
           "        return IVT_ERR_INTERNAL;\n    }\n",
     "para": "    }\n"},
    {"id": "M10", "regra": "sobreposição parcial recusada", "arquivo": CPP, "modo": "estatico",
     "de": "        if (in_begin != out_begin && in_begin < out_begin + bytes && out_begin < in_begin + bytes) {\n",
     "para": "        if (bytes == 0 && in_begin != out_begin) {\n"},
    {"id": "M11", "regra": "valores não finitos recusados", "arquivo": CPP, "modo": "estatico",
     "de": "bool all_finite(const float* values, std::uint64_t n) noexcept {\n",
     "para": "bool all_finite(const float* values, std::uint64_t n) noexcept {\n"
             "    if (values != nullptr || n == 0) return true;\n"},
    {"id": "M12", "regra": "campos futuros não zerados recusados", "arquivo": CPP, "modo": "estatico",
     "de": "                if (bytes[i] != 0) fail(", "para": "                if (bytes[i] == 255) fail("},
    {"id": "M13", "regra": "limite de vértices do resultado", "arquivo": CPP, "modo": "estatico",
     "de": "        if (count > handle->max_vertices || (count << iterations) > handle->max_vertices) {\n",
     "para": "        if (count > handle->max_vertices) {\n"},
    {"id": "M14", "regra": "exceção D volta ao chamador D", "arquivo": "d/source/ivt/piloto/package.d",
     "modo": "estatico",
     "de": "        context.pending = throwable;\n", "para": "        cast(void) throwable;\n"},
    {"id": "M15", "regra": "versão maior conferida antes de ligar", "arquivo": "d/source/ivt/piloto/c.d",
     "modo": "dinamico",
     "de": "        if (!abiCompatible(found))\n", "para": "        if (found == 0)\n"},
    {"id": "M16", "regra": "overflow do resultado recusado", "arquivo": CPP, "modo": "estatico",
     "de": AFFINE_RESULT_PREFLIGHT, "para": ""},
    {"id": "M17", "regra": "overflow não escreve resultado parcial", "arquivo": CPP, "modo": "estatico",
     "de": "            if (!std::isfinite(next_x) || !std::isfinite(next_y)) {\n",
     "para": "            out_xy[2 * i] = next_x;\n            out_xy[2 * i + 1] = next_y;\n"
             "            if (!std::isfinite(next_x) || !std::isfinite(next_y)) {\n"},
]


def lib(stem: str) -> str:
    return f"{stem}.dll" if WINDOWS else f"lib{stem}.so"


def exe(stem: str) -> str:
    return f"{stem}.exe" if WINDOWS else stem


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs)


def prepare(tree: Path) -> Path:
    pilot = tree / "pilotos/p03-abi"
    shutil.copytree(ROOT / "pilotos/p03-abi/modulo", pilot / "modulo")
    shutil.copytree(ROOT / "pilotos/p03-abi/d", pilot / "d", ignore=shutil.ignore_patterns(".dub"))
    shutil.copytree(ROOT / "native/include", tree / "native/include")
    shutil.copytree(ROOT / ".deps/bindbc-loader", tree / ".deps/bindbc-loader",
                    ignore=shutil.ignore_patterns(".git", ".dub", "lib"))
    configure = ["cmake", "-S", str(pilot / "modulo"), "-B", str(pilot / "build/cmake")]
    configure += ["-G", "Visual Studio 17 2022", "-A", "x64"] if WINDOWS else ["-DCMAKE_BUILD_TYPE=Release"]
    result = run(configure)
    if result.returncode:
        raise RuntimeError("cmake configurar: " + result.stdout + result.stderr)
    return pilot


def build_and_run(pilot: Path, mode: str, dub_home: Path) -> dict:
    target = "ivt_piloto_estatico" if mode == "estatico" else "ivt_piloto"
    built = run(["cmake", "--build", str(pilot / "build/cmake"), "--config", "Release", "--target", target])
    if built.returncode:
        return {"compilou": False, "log": (built.stdout + built.stderr)[-1500:]}
    command = ["dub", "build", "--root", str(pilot / "d"), "--skip-registry=all", "--compiler=ldc2",
               "--build=release", f"--config={mode}", "--force"] + (["--arch=x86_64"] if WINDOWS else [])
    built = run(command, env=dict(os.environ, DUB_HOME=str(dub_home)))
    if built.returncode:
        return {"compilou": False, "log": (built.stdout + built.stderr)[-1500:]}
    out = pilot / "build/d"
    report = pilot / "build" / f"mutacao-{mode}.json"
    report.unlink(missing_ok=True)
    arguments = [str(out / exe(f"ivt-abi-teste-{mode}")), "--relatorio", str(report)]
    if mode == "dinamico":
        shutil.copy2(pilot / "build/cmake/saida" / lib("ivt_piloto"), out)
        arguments += ["--modulo", lib("ivt_piloto"), "--caminho-absoluto", str(out / lib("ivt_piloto"))]
        for stem, flag in (("ivt_piloto_v2", "--variante-v2"), ("ivt_piloto_incompleto", "--variante-incompleta")):
            built = run(["cmake", "--build", str(pilot / "build/cmake"), "--config", "Release", "--target", stem])
            if built.returncode:
                return {"compilou": False, "log": (built.stdout + built.stderr)[-1500:]}
            shutil.copy2(pilot / "build/cmake/saida" / lib(stem), out)
            arguments += [flag, lib(stem)]
    result = run(arguments, cwd=out, timeout=300)
    data = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}
    failed = [t["id"] for t in data.get("testes", []) if t["resultado"] != "aprovado"]
    return {"compilou": True, "codigo_saida": result.returncode, "relatorio_gravado": report.is_file(),
            "testes_reprovados": failed, "fatal": data.get("fatal", "")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dub-home", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/abi-mutacoes.json")
    parser.add_argument("--only", action="append", default=[], metavar="ID")
    args = parser.parse_args(argv)

    results = []
    with tempfile.TemporaryDirectory(prefix="ivt-p03-mut-") as temporary:
        pilot = prepare(Path(temporary))
        baseline = {mode: build_and_run(pilot, mode, args.dub_home) for mode in ("estatico", "dinamico")}
        baseline_ok = all(b.get("codigo_saida") == 0 and not b["testes_reprovados"] for b in baseline.values())
        for mutation in MUTATIONS:
            if args.only and mutation["id"] not in args.only:
                continue
            path = pilot / mutation["arquivo"]
            original = path.read_text(encoding="utf-8")
            if original.count(mutation["de"]) != 1:
                results.append({"id": mutation["id"], "regra": mutation["regra"], "resultado": "trecho_nao_unico"})
                continue
            path.write_text(original.replace(mutation["de"], mutation["para"]), encoding="utf-8")
            try:
                outcome = build_and_run(pilot, mutation["modo"], args.dub_home)
            finally:
                path.write_text(original, encoding="utf-8")
            detected = outcome["compilou"] and outcome["codigo_saida"] != 0
            aborted = outcome["compilou"] and not outcome["relatorio_gravado"]
            results.append({"id": mutation["id"], "regra": mutation["regra"], "modo": mutation["modo"],
                            "resultado": "detectada" if detected else
                            ("nao_compilou" if not outcome["compilou"] else "NAO_DETECTADA"),
                            "processo_abortou": aborted, **outcome})
    detected = sum(r["resultado"] == "detectada" for r in results)
    ok = baseline_ok and detected == len(results) and results
    report = {"schema_version": 1, "plataforma": "windows-x86_64" if WINDOWS else "linux-x86_64",
              "linha_de_base_aprovada": baseline_ok, "linha_de_base": baseline,
              "mutacoes": results, "detectadas": detected, "total": len(results),
              "resultado": "aprovado" if ok else "reprovado"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {"resultado": report["resultado"], "linha_de_base": baseline_ok, "detectadas": f"{detected}/{len(results)}",
               "nao_detectadas": [r["id"] for r in results if r["resultado"] != "detectada"]}
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title=abi_mutacoes::{json.dumps(summary, ensure_ascii=False)}")
    print(json.dumps(summary, ensure_ascii=False))
    for r in results:
        print(f"{r['id']} {r['resultado']:<14} reprovados={r.get('testes_reprovados')} abortou={r.get('processo_abortou')} {r['regra']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
