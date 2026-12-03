#!/usr/bin/env python3
"""A06: medição no PC do dono (perfil mínimo). Vai no pacote de medição como medir.py.

Dê dois cliques. O script:
1. anota o hardware (CPU, memória, GPU, OpenGL, plano de energia), sem nome do PC nem usuário;
2. baixa o Aka e a Midori do repositório oficial (Inochi2D/example-models, commit fixado) e
   confere o SHA-256; se não conseguir, segue com os três modelos de teste do pacote;
3. QC04: abre cada modelo 5 vezes no editor e mede o tempo até a janela e a memória;
4. QC05: salva, reabre e compara cada modelo com o build de automação, inclusive o render;
5. grava resultado-medicao.json, um resumo curto e sem caminhos, para colar no chat.

Não use o PC enquanto as janelas abrem e fecham (alguns minutos).
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))

MODELS_COMMIT = "cd95dd00ddff63b1f7d2b84a19914c3c70d05945"
MODELS = {"Aka.inx": ("dbf82ffb86d1c761bca883ad37ec1c47487a447f8104290b459ce60aaee81e0f", 17731911),
          "Midori.inx": ("bfa33997dad3b7b94bca3a0dc61241fd5f2464ed9e3d28381bafc8ad5fcc870a", 20585829)}
URL = "https://media.githubusercontent.com/media/Inochi2D/example-models/{commit}/{name}"
TEST_MODELS = ("chibi-30.inx", "anime-150.inx", "assimetrico-400.inx")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch_models(target: Path, extra: list[Path]) -> tuple[list[Path], list[str]]:
    """Official models: given paths (CI) or downloaded and verified (owner's PC)."""
    found, notes = [], []
    for name, (digest, size) in MODELS.items():
        given = next((p for p in extra if p.name == name), None)
        path = given or target / name
        if given is None:
            try:
                urllib.request.urlretrieve(URL.format(commit=MODELS_COMMIT, name=name), path)
            except OSError as exc:
                notes.append(f"{name}: download falhou ({exc.__class__.__name__})")
                continue
        if path.stat().st_size != size or sha256(path) != digest:
            notes.append(f"{name}: SHA-256 diferente do fixado; não usado")
            continue
        found.append(path)
    return found, notes


def hardware() -> dict:
    import hardware_profile as hp
    summary = {"python": platform.python_version()}
    for key, collect in (("windows", hp.collect_windows), ("cpu", hp.collect_cpu), ("memory", hp.collect_memory),
                         ("gpus", hp.collect_gpus), ("power_plan", hp.collect_power_plan),
                         ("graphics_api", hp.collect_graphics)):
        try:
            summary[key] = collect()
        except Exception as exc:  # noqa: BLE001 - o resumo registra o que não deu para ler
            summary[key] = {"erro": exc.__class__.__name__}
    memory = summary.get("memory") or {}
    if isinstance(memory, dict):
        memory.pop("modules", None)
    return summary


def summarize(qc04: dict, qc05: dict) -> dict:
    """Short result without paths, to paste in the chat."""
    opens = {r["fixture"]: {"abertas": f"{r['abertas']}/{r['repeticoes']}",
                            "tempos_s": [x["seconds_to_title"] for x in r["execucoes"]],
                            "p50_s": r["tempo_ate_janela_s"]["p50"], "p95_s": r["tempo_ate_janela_s"]["p95"],
                            "pico_mib": r["pico_working_set_mib"]["max"], "crashdumps": sum(len(x["crashdumps"]) for x in r["execucoes"])}
             for r in qc04["fixtures"]}
    saves = {}
    for r in qc05["qc05"]:
        entry = {"aprovado": r["aprovado"], "falhas": [f[:160] for f in r["failures"]][:3]}
        if "m13" in r:
            entry["m13"] = {k: r["m13"].get(k) for k in ("pixels_dentro_4", "ssim_blocos_8", "identico")}
            entry["salvo_1_igual_salvo_2"] = r.get("salvo_1_igual_salvo_2_em_bytes")
        saves[r["fixture"]] = entry
    return {"qc04": {"resultado": qc04["result"], "originais_preservados": qc04["originals_preserved"],
                     "modelos": opens},
            "qc05": {"aprovado": qc05["qc05_aprovado"], "modelos": saves}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mesa", action="store_true", help="Só no CI: sem GPU, usa o Mesa")
    parser.add_argument("--modelo-oficial", type=Path, action="append", default=[], help="Só no CI: Aka/Midori locais")
    parser.add_argument("--sem-pausa", action="store_true")
    args = parser.parse_args(argv)
    if os.name != "nt":
        print("Esta medição roda no Windows.")
        return 2
    import a06_open_models as opener
    import a06_roundtrip as roundtrip
    build = json.loads((HERE / "pacote-medicao.json").read_text(encoding="utf-8-sig"))
    print("Medição do InochiVTuber (A06). Não use o PC até terminar; as janelas vão abrir e fechar.\n")
    result = {"schema_version": 1, "stage": "A06", "commit": build["commit"],
              "executaveis_sha256": build["executaveis_sha256"], "gl": "Mesa (CI)" if args.mesa else "GPU da máquina"}
    print("1/4 Lendo o hardware...")
    result["hardware"] = hardware()
    with tempfile.TemporaryDirectory(prefix="ivt-medicao-") as temp:
        work = Path(temp)
        print("2/4 Baixando Aka e Midori do repositório oficial...")
        official, notes = fetch_models(work, args.modelo_oficial)
        result["avisos"] = notes
        models = official + [HERE / "modelos" / n for n in TEST_MODELS]
        result["modelos"] = [m.name for m in models]
        common = ["--out-dir", str(HERE / "programa")] + (["--mesa"] if args.mesa else [])
        fixtures = [a for m in models for a in ("--fixture", str(m))]
        print(f"3/4 Abrindo {len(models)} modelos, 5 vezes cada (QC04)...")
        opener.main(common + fixtures + ["--repeat", "5", "--settle", "3", "--output", str(work / "qc04.json")])
        print("4/4 Salvando, reabrindo e comparando (QC05)...")
        roundtrip.main(common + fixtures + ["--output", str(work / "qc05.json")])
        result.update(summarize(json.loads((work / "qc04.json").read_text(encoding="utf-8")),
                                json.loads((work / "qc05.json").read_text(encoding="utf-8"))))
    output = HERE / "resultado-medicao.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\nResumo:")
    for name, row in result["qc04"]["modelos"].items():
        print(f"  {name}: abriu {row['abertas']}, típico {row['p50_s']} s, pior {row['p95_s']} s, memória {row['pico_mib']} MiB")
    print(f"  Salvar e reabrir: {'aprovado' if result['qc05']['aprovado'] else 'com diferenças (ver arquivo)'}")
    print(f"\nResultado gravado em {output.name}, nesta pasta. Cole o conteúdo dele no chat.")
    print("No PowerShell, nesta pasta: Get-Content resultado-medicao.json -Raw | Set-Clipboard")
    if not args.sem_pausa:
        input("\nPressione Enter para fechar...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
