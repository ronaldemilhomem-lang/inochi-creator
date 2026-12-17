"""Run the verified PSD exporter on seven fixtures from the real library matrix."""
import argparse
from pathlib import Path
import json
from hashlib import sha256

import numpy as np
from PIL import Image, __version__ as pillow_version
from preflight import inspect
from preview import compose
from export_verified import verified_export, appearance_metrics


def composite_metrics(expected, decoded):
    """Compare ag-psd's white-matted composite as exposed by Pillow 13."""
    if decoded.size != expected.size or decoded.mode not in ("RGB", "RGBA"):
        raise ValueError("Composição PSD com tamanho ou modo inesperado.")
    got = np.asarray(decoded.convert("RGBA"))
    alpha = np.asarray(expected.getchannel("A"))
    alpha_errors = int(np.count_nonzero(got[:, :, 3] != alpha))
    # Apply the matte exactly once, only to the straight RGBA reference.
    white = Image.new("RGBA", expected.size, "white")
    rgb = np.asarray(Image.alpha_composite(white, expected).convert("RGB"))
    delta = np.abs(rgb.astype(np.int16) - got[:, :, :3]).max(axis=2)
    opaque_errors = int(np.count_nonzero((alpha == 255) & (delta != 0)))
    visible_max = int(delta.max(where=alpha != 0, initial=0))
    return dict(pillow=pillow_version, mode=decoded.mode, alpha_differences=alpha_errors,
                opaque_rgb_differences=opaque_errors, visible_white_max_delta=visible_max,
                passed=alpha_errors == opaque_errors == 0 and visible_max <= 1)


def read_composite(path, doc):
    expected = compose((doc["width"], doc["height"]), doc["layers"], bottom_first=True)
    with Image.open(path, formats=["PSD"]) as decoded:
        return composite_metrics(expected, decoded)


def verify_channels(path, doc):
    """Compare raster planes in file order, including hidden and off-canvas pixels."""
    def leaves(layers):
        for layer in layers:
            if "children" in layer:
                yield from leaves(layer["children"])
            else:
                yield layer

    report = inspect(path, hash_channels=True)
    if report["status"] in ("invalido", "fora_escopo"):
        raise ValueError("Estrutura PSD inválida ou fora do piloto.")
    rasters = (layer for layer in report["layers"] if not layer["group_type"])
    checked = odd = 0
    for index, (layer, source) in enumerate(zip(rasters, leaves(doc["layers"]), strict=True)):
        if any(layer[k] != source[k] for k in ("left", "top", "width", "height")):
            raise ValueError(f"Geometria divergente na camada {index}.")
        rgba = bytes.fromhex(source["rgba"])
        planes = {c["id"]: c for c in layer["channels"]}
        for offset, channel_id in enumerate((0, 1, 2, -1)):
            channel = planes.get(channel_id, {})
            if channel.get("sha256") != sha256(rgba[offset::4]).hexdigest():
                raise ValueError(f"Pixels divergentes na camada {index}, canal {channel_id}.")
            checked += 1
            odd += channel["length"] % 2
    if not checked:
        raise ValueError("Nenhum canal verificado.")
    return dict(checked=checked, odd_lengths=odd, passed=True)


def documents(source):
    for name in ("camadas","limites","nome-longo"):
        doc=json.loads((source/"flat"/(name+".json")).read_text(encoding="utf-8"))
        yield name,dict(width=doc["width"],height=doc["height"],
                        layers=[dict(x,blend="normal") for x in reversed(doc["layers"])])
    for filename in ("preview-control.json","blend-control.json","advanced-report.json"):
        data=json.loads((source/"advanced"/filename).read_text(encoding="utf-8"))
        for doc in data.get("cases",[data]):
            yield doc["case"],dict(width=doc["width"],height=doc["height"],layers=doc["expected"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixtures",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    rows=[]
    # Compare the old embedded previews using the new independent visible metric.
    baseline=[]
    for name in ("camadas","limites","nome-longo"):
        d=json.loads((a.fixtures/"flat"/(name+".json")).read_text(encoding="utf-8"))
        for writer in ("ag-psd","photoshopapi"):
            got=(a.fixtures/"flat"/f"{name}-{writer}-composite.hex").read_text(encoding="ascii")
            baseline.append(dict(case=name,writer=writer,**appearance_metrics(bytes.fromhex(d["composite"]),bytes.fromhex(got))))
    for name,doc in documents(a.fixtures):
        target=a.output/f"{name}.psd"
        try:
            result=verified_export(doc,target)
            result["raster_channels"] = verify_channels(target, doc)
            result["independent_composite"] = read_composite(target, doc)
            rows.append(dict(case=name,sha256=sha256(target.read_bytes()).hexdigest(),**result))
        except Exception as exc:
            rows.append(dict(case=name,error=f"{type(exc).__name__}: {exc}"))
    passed = len(rows) == 7 and all(
        r.get("layer_exact") and r["appearance"]["passed"] and r["independent_composite"]["passed"]
        and r["raster_channels"]["passed"]
        for r in rows
    )
    result = dict(baseline=baseline, files=rows, passed=passed)
    (a.output/"export-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
