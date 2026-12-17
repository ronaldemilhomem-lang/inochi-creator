"""Apuração offline do protocolo de coerência P16."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

COLUMNS = ["avaliador", "clipe", "trilha", "coerente", "observacao", "rodada"]
CLIPS = [f"voz{v}-{i:02}" for v in (1, 2) for i in range(1, 21)]


def session(report):
    if report.get("corpus") != "real":
        raise ValueError("A avaliação humana exige o relatório de vozes reais.")
    candidate = report.get("acoustic_candidate")
    if candidate not in ("baseline", "bilabial"):
        raise ValueError("Identifique a versão do método acústico no relatório.")
    samples = report.get("samples", [])
    if [s["id"] for s in samples] != CLIPS:
        raise ValueError("Esperados 40 clipes na ordem da prévia, de voz1-01 a voz2-20.")
    if any(s["voice"] != s["id"].split("-")[0] for s in samples):
        raise ValueError("Voz incompatível com o clipe.")
    payload = json.dumps(report, sort_keys=True, allow_nan=False).encode()
    return sha256(payload).hexdigest()


def templates(report, directory):
    token = session(report)
    directory.mkdir(parents=True, exist_ok=False)
    for number in range(1, 4):
        with (directory / f"avaliador-{number}.csv").open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(COLUMNS)
            for clip in CLIPS:
                for track in "AB":
                    writer.writerow([str(number), clip, track, "", "", token])


def tally(report, files):
    token = session(report)
    seen, raters = set(), set()
    counts = Counter()
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f, strict=True)
            if rows.fieldnames != COLUMNS:
                raise ValueError(f"{path.name}: cabeçalho inválido.")
            current = set()
            for row in rows:
                rater, clip, track, vote, _, batch = (row[k] for k in COLUMNS)
                if None in row or batch != token or not rater.strip() or rater != rater.strip():
                    raise ValueError(f"{path.name}, linha {rows.line_num}: rodada ou avaliador inválido.")
                if clip not in CLIPS or track not in ("A", "B") or vote not in ("0", "1"):
                    raise ValueError(f"{path.name}, linha {rows.line_num}: clipe, trilha ou voto inválido.")
                key = rater, clip, track
                if key in seen:
                    raise ValueError(f"Voto duplicado em {clip}, trilha {track}.")
                seen.add(key)
                current.add(rater)
                # Mesmo índice e alternância de review.html.
                acoustic = (CLIPS.index(clip) + int(track == "B")) % 2 == 0
                counts[report["acoustic_candidate"] if acoustic else "rhubarb"] += int(vote)
            if len(current) != 1 or current & raters:
                raise ValueError("Use um arquivo por avaliador, com identificadores distintos.")
            raters.update(current)
    if len(raters) != 3 or len(seen) != 240:
        raise ValueError(f"Avaliação incompleta com {len(seen)} de 240 votos.")
    return {"rodada": token, "votos": len(seen), "metodos": {
        name: {"coerentes": n, "total": 120, "percentual": round(n * 100 / 120, 2),
               "atingiu_80_porcento": n >= 96} for name, n in counts.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--preparar", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.report.read_text(encoding="utf-8"))
        if args.preparar:
            templates(data, args.directory)
        else:
            files = [args.directory / f"avaliador-{n}.csv" for n in (1, 2, 3)]
            print(json.dumps(tally(data, files), indent=2, ensure_ascii=False))
    except (ValueError, OSError, TypeError, KeyError, AttributeError, csv.Error) as exc:
        parser.exit(1, f"P16: {exc}\n")
