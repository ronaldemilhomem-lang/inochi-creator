#!/usr/bin/env python3
"""Generate invalid INP/INX fixtures from a valid file (Q01/Q06). Deterministic, stdlib only.

Each mutant breaks one structural rule of the container read by inochi2d 0.8.7. The
manifest records the original and mutant hashes; every mutant must be rejected by
tools/inx_inspect.py, and the editor must refuse it with a message and without crashing
or touching other files (A06/Q06).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inx_inspect  # noqa: E402


def layout(data: bytes) -> dict:
    json_length = struct.unpack(">I", data[8:12])[0]
    json_end = 12 + json_length
    slot_count_at = json_end + 8
    first_slot_at = slot_count_at + 4
    return {"json_length": json_length, "json_end": json_end, "slot_count_at": slot_count_at,
            "first_slot_at": first_slot_at}


def mutants(data: bytes) -> list[tuple[str, str, bytes]]:
    inx_inspect.inspect(data)  # the source itself must be valid
    lay = layout(data)
    json_mid = 12 + lay["json_length"] // 2
    huge = struct.pack(">I", 0xFFFFFFF0)
    first = lay["first_slot_at"]
    return [
        ("vazio", "arquivo de 0 bytes", b""),
        ("so-magico", "apenas os 8 bytes mágicos", data[:8]),
        ("magico-invalido", "bytes mágicos trocados", b"XXXXXXXX" + data[8:]),
        ("json-tamanho-enorme", "tamanho do JSON maior que o arquivo", data[:8] + huge + data[12:]),
        ("json-truncado", "corte no meio do JSON", data[:json_mid]),
        ("json-corrompido", "um byte do JSON substituído por 0xFF", data[:json_mid] + b"\xff" + data[json_mid + 1:]),
        ("sem-secao-texturas", "corte logo após o JSON", data[:lay["json_end"]]),
        ("secao-texturas-errada", "marcador TEX_SECT trocado", data[:lay["json_end"]] + b"NOT_TEX!" + data[lay["json_end"] + 8:]),
        ("textura-tamanho-enorme", "tamanho da primeira textura maior que o arquivo",
         data[:first] + huge + data[first + 4:]),
        ("textura-truncada", "corte no meio da primeira textura", data[:first + 5 + 16]),
        ("ultimo-byte-removido", "arquivo sem o último byte", data[:-1]),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    data = args.source.read_bytes()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {"schema_version": 1, "source": args.source.name, "source_sha256": hashlib.sha256(data).hexdigest(),
                "mutants": []}
    code = 0
    for name, description, blob in mutants(data):
        path = args.output / f"{args.source.stem}-{name}.inx"
        path.write_bytes(blob)
        try:
            inx_inspect.inspect(blob)
            rejected, error = False, None
        except inx_inspect.InxError as exc:
            rejected, error = True, str(exc)
        if not rejected:
            code = 1
        manifest["mutants"].append({"file": path.name, "description": description, "bytes": len(blob),
                                    "sha256": hashlib.sha256(blob).hexdigest(), "rejected_by_inspector": rejected,
                                    "error": error, "expected_in_editor": "recusar com mensagem, sem travar e sem alterar outros arquivos"})
    (args.output / "manifesto.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"mutants": len(manifest["mutants"]),
                      "rejected": sum(m["rejected_by_inspector"] for m in manifest["mutants"])}))
    return code


if __name__ == "__main__":
    sys.exit(main())
