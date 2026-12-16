"""Cruza o pré-verificador com PSDs produzidos pelas duas bibliotecas do piloto."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from preflight import inspect
from preview import compose
from benchmark import composite_diff, diff

HERE = Path(__file__).resolve().parent


def codes(report):
    return sorted({i["code"] for i in report["issues"]} | {
        i["code"] for layer in report["layers"] for i in layer["issues"]})


def run(command, timeout=300):
    try:
        p = subprocess.run([str(x) for x in command], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return dict(returncode=p.returncode, log=(p.stdout + p.stderr)[-20000:])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(returncode=None, log=str(exc))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    flat = run([sys.executable, HERE / "benchmark.py", output / "flat"])
    advanced = run(["node", HERE / "advanced_roundtrip.cjs", output / "advanced"])
    problems = []
    if flat["returncode"] != 0:
        problems.append("Falha de execução do piloto plano.")
    if advanced["returncode"] != 0:
        problems.append("Round-trip avançado não exato ou falhou.")
    rows = []
    previews = []
    for fixture in ("camadas", "limites", "nome-longo"):
        manifest_path = output / "flat" / (fixture + ".json")
        expected = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else None
        for writer in ("ag-psd", "photoshopapi"):
            path = output / "flat" / f"{fixture}-{writer}.psd"
            if not path.is_file():
                problems.append(f"Faltou {path.name}.")
                continue
            before = sha256(path.read_bytes()).hexdigest()
            report = inspect(path)
            if sha256(path.read_bytes()).hexdigest() != before:
                problems.append(f"Inspeção alterou {path.name}.")
            if report["status"] in ("invalido", "fora_escopo"):
                problems.append(f"Pré-verificador não reconheceu {path.name}: {report['status']}")
            if writer == "ag-psd" and expected:
                reread = output / "flat" / f"{fixture}-ag-psd-ag-psd.json"
                if not reread.is_file():
                    problems.append(f"Leitura ausente para {fixture}.")
                else:
                    doc = json.loads(reread.read_text(encoding="utf-8"))
                    errors = diff(expected, doc)
                    image = compose((doc["width"], doc["height"]), doc["layers"])
                    metrics = composite_diff(expected["composite"], image.tobytes().hex())
                    if errors or metrics["alpha_differences"] or metrics["visible_rgb_differences"]:
                        problems.append(f"Prévia ou camadas divergentes em {fixture}: {errors}, {metrics}")
                    image.save(output / f"{fixture}-preview.png")
                    previews.append(dict(file=path.name, **metrics))
            elif not expected:
                problems.append(f"Manifesto ausente para {fixture}.")
            if writer == "photoshopapi":
                if report["status"] != "incompativel_legado" or "ZIP" not in codes(report):
                    problems.append(f"{path.name}: a caracterização anterior do ZIP não se repetiu.")
            elif expected:
                layers = list(reversed(report["layers"]))
                keys = ("name", "left", "top", "width", "height", "opacity", "visible")
                actual = [{k: a[k] for k in keys} for a in layers]
                wanted = [{k: a[k] for k in keys} for a in expected["layers"]]
                if actual != wanted:
                    problems.append(f"{path.name}: o pré-verificador divergiu dos metadados de referência.")
                if any(x in codes(report) for x in ("ZIP", "MASCARA", "CANAIS")):
                    problems.append(f"{path.name}: bloqueio inesperado no caso raster simples.")
            rows.append(dict(file=path.name, sha256=before, preflight=report))
    for name, mask in (("advanced-mask", True), ("advanced-no-mask", False)):
        path = output / "advanced" / f"{name}.psd"
        if not path.is_file():
            problems.append(f"Faltou {path.name}.")
            continue
        report = inspect(path)
        wanted = "incompativel_legado" if mask else "revisar"
        if report["status"] != wanted or not {"GRUPO_OCULTO", "MISTURA"} <= set(codes(report)):
            problems.append(f"{name}: classificação divergente ({report['status']}, {codes(report)}).")
        if ("MASCARA" in codes(report)) != mask:
            problems.append(f"{name}: máscara identificada incorretamente.")
        rows.append(dict(file=path.name, sha256=sha256(path.read_bytes()).hexdigest(), preflight=report))
    control = output / "advanced" / "preview-control.json"
    if control.is_file():
        doc = json.loads(control.read_text(encoding="utf-8"))
        size = (doc["width"], doc["height"])
        ref = compose(size, doc["expected"], bottom_first=True)
        image = compose(size, doc["observed"], bottom_first=True)
        metrics = composite_diff(ref.tobytes().hex(), image.tobytes().hex())
        if not doc["exact"] or image.tobytes() != ref.tobytes():
            problems.append("Prévia divergente no controle com grupo e máscara.")
        if (image.getpixel((10, 12))[3] != 0 or image.getpixel((0, 1))[3] != 0
                or image.getpixel((1, 2))[3] == 0 or image.getpixel((7, 3))[3] == 0):
            problems.append("Visibilidade do grupo, máscara ou camada normal incorreta.")
        image.save(output / "preview-normal.png")
        previews.append(dict(file="preview-normal.psd", **metrics))
    control = output / "advanced" / "blend-control.json"
    if control.is_file():
        doc = json.loads(control.read_text(encoding="utf-8"))
        image = compose((3, 1), doc["observed"], bottom_first=True)
        expected = bytes([32, 64, 64, 255, 160, 192, 255, 255, 255, 106, 106, 255])
        metrics = composite_diff(expected.hex(), image.tobytes().hex())
        if not doc["exact"] or image.tobytes() != expected:
            problems.append("Controle de mistura divergente.")
        image.save(output / "preview-blends.png")
        previews.append(dict(file="preview-blends.psd", **metrics))
    advanced_report = output / "advanced" / "advanced-report.json"
    if advanced_report.is_file():
        for doc in json.loads(advanced_report.read_text(encoding="utf-8"))["cases"]:
            size = (doc["width"], doc["height"])
            ref = compose(size, doc["expected"], bottom_first=True)
            image = compose(size, doc["observed"], bottom_first=True)
            if not doc["exact"] or image.tobytes() != ref.tobytes():
                problems.append(f"Prévia divergente em {doc['case']}.")
            image.save(output / (doc["case"] + ".png"))
            previews.append(dict(file=doc["case"] + ".psd",
                                 **composite_diff(ref.tobytes().hex(), image.tobytes().hex())))
    if len(previews) != 7:
        problems.append("Faltam prévias recompostas.")
    print(json.dumps({"previews": previews}))
    result = {"previews": previews, "flat": flat, "advanced": advanced, "files": rows, "problems": problems,
              "passed": len(rows) == 8 and not problems}
    (output / "matrix-report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n",
                                              encoding="utf-8")
    print(json.dumps({"files":[{"file":r["file"],"status":r["preflight"]["status"],
                               "codes":codes(r["preflight"])} for r in rows],
                      "problems":problems,"passed":result["passed"]}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
