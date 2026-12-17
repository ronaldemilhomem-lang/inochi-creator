"""P17: isolated PSD export with layer/composite verification and atomic publication.

Input: normalized RGBA8 manifest (layers in back-to-front order, explicit blend).
No editor or rig is touched. Uses only the provisional ag-psd writer/reader.
SPDX-License-Identifier: BSD-2-Clause
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from preflight import inspect
from preview import compose

HERE = Path(__file__).resolve().parent
MAX_PIXELS = 16_000_000  # pilot budget, not a product limit
MAX_MANIFEST_BYTES = 140_000_000
COMMON = {"name", "visible", "opacity", "blend"}
RASTER = {"left", "top", "width", "height", "rgba"}
MASK = RASTER | {"right", "bottom", "defaultColor"}
BLENDS = {"normal", "multiply", "screen", "hue"}


def validate_manifest(doc):
    """Reject unsupported fields instead of silently flattening or dropping them."""
    if not isinstance(doc, dict) or set(doc) != {"width", "height", "layers"}:
        raise ValueError("Manifesto deve conter width, height e layers.")
    budget = 0
    count = 0

    def dimensions(w, h):
        nonlocal budget
        if type(w) is not int or type(h) is not int or not 1 <= w <= 30000 or not 1 <= h <= 30000:
            raise ValueError("Dimensões inválidas para PSD RGB8.")
        budget += w*h
        if budget > MAX_PIXELS:
            raise ValueError("Orçamento de pixels do piloto excedido.")

    def raster(layer):
        w,h = layer["width"], layer["height"]
        dimensions(w,h)
        for k in ("left","top"):
            if type(layer[k]) is not int or not -(2**31) <= layer[k] <= 2**31-1:
                raise ValueError("Offset inválido.")
        if layer["left"]+w > 2**31-1 or layer["top"]+h > 2**31-1:
            raise ValueError("Retângulo fora do campo PSD.")
        data=layer["rgba"]
        if not isinstance(data,str) or len(data)!=8*w*h:
            raise ValueError("Buffer RGBA inválido.")
        try:
            decoded=bytes.fromhex(data)
        except ValueError as exc:
            raise ValueError("Buffer RGBA inválido.") from exc
        if decoded.hex()!=data:
            raise ValueError("RGBA deve ser hexadecimal canônico minúsculo.")
        return decoded

    def layers(items, depth=0):
        nonlocal count
        if not isinstance(items,list) or not items or depth>32:
            raise ValueError("Lista de camadas vazia ou profundidade fora do piloto.")
        for layer in items:
            count+=1
            if count>4096 or not isinstance(layer,dict) or not COMMON <= set(layer):
                raise ValueError("Camada inválida ou limite de camadas excedido.")
            if (not isinstance(layer["name"],str) or type(layer["visible"]) is not bool
                    or type(layer["opacity"]) is not int or not 0<=layer["opacity"]<=255
                    or not isinstance(layer["blend"],str) or layer["blend"] not in BLENDS):
                raise ValueError("Metadados ou modo de mistura fora do piloto.")
            if "children" in layer:
                if set(layer)!=COMMON|{"children"}:
                    raise ValueError("Recurso de grupo fora do piloto.")
                # A full canvas is composed for every isolated group.
                dimensions(doc["width"],doc["height"])
                layers(layer["children"],depth+1)
            else:
                valid=COMMON|RASTER
                if set(layer) not in (valid,valid|{"mask"}):
                    raise ValueError("Recurso raster desconhecido.")
                raster(layer)
                if "mask" in layer:
                    m=layer["mask"]
                    if not isinstance(m,dict) or set(m)!=MASK:
                        raise ValueError("Máscara fora do piloto.")
                    data=raster(m)
                    if (type(m["right"]) is not int or type(m["bottom"]) is not int
                            or m["right"]!=m["left"]+m["width"] or m["bottom"]!=m["top"]+m["height"]
                            or type(m["defaultColor"]) is not int or m["defaultColor"] not in (0,255)):
                        raise ValueError("Geometria ou fundo de máscara inválido.")
                    if any(data[i]!=data[i+1] or data[i]!=data[i+2] or data[i+3]!=255 for i in range(0,len(data),4)):
                        raise ValueError("A máscara deve ser monocromática e opaca.")

    dimensions(doc["width"],doc["height"])
    layers(doc["layers"])
    return doc


def appearance_metrics(expected, observed):
    """Compare exact alpha/opaque RGB and rendered error over black/white.

    Global merged RGB is white-matted in PSD; straight RGB quantization grows
    as alpha decreases. For exact alpha the two backgrounds bound all solid RGB
    backgrounds. This does not relax the independent byte-exact layer comparison.
    """
    if len(expected)!=len(observed) or not expected or len(expected)%4:
        raise ValueError("Dimensões incompatíveis na composição.")
    e=np.frombuffer(expected,dtype=np.uint8).reshape(-1,4)
    o=np.frombuffer(observed,dtype=np.uint8).reshape(-1,4)
    alpha=opaque=max_raw=max_bg=over=0
    for start in range(0,len(e),65536):
        x=e[start:start+65536].astype(np.int32)
        y=o[start:start+65536].astype(np.int32)
        delta=np.abs(x[:,:3]-y[:,:3])
        alpha+=int(np.count_nonzero(x[:,3]!=y[:,3]))
        opaque+=int(np.count_nonzero((x[:,3]==255)&np.any(delta!=0,axis=1)))
        max_raw=max(max_raw,int(delta.max(initial=0)))
        errors=[]
        for bg in (0,255):
            xb=(x[:,:3]*x[:,3:]+bg*(255-x[:,3:])+127)//255
            yb=(y[:,:3]*y[:,3:]+bg*(255-y[:,3:])+127)//255
            errors.append(np.abs(xb-yb))
        err=np.maximum(*errors)
        max_bg=max(max_bg,int(err.max(initial=0)))
        over+=int(np.count_nonzero(np.any(err>1,axis=1)))
    return dict(pixels=len(e),alpha_differences=alpha,opaque_rgb_differences=opaque,
                raw_rgb_max_delta=max_raw,background_rgb_max_delta=max_bg,
                pixels_over_one_level=over,passed=alpha==opaque==over==0)


def adapter(command, source, dest):
    result=subprocess.run(["node",str(HERE/"tree_adapter.cjs"),command,str(source),str(dest)],
                          capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=120)
    if result.returncode:
        raise RuntimeError(f"ag-psd {command} falhou: {result.stderr[-1200:]}")


def verified_export(doc, target, *, replace=False, invoke=adapter, inspect_psd=inspect):
    validate_manifest(doc)
    target=Path(target)
    if target.exists() and not replace:
        raise FileExistsError("Destino existente; use --replace explicitamente.")
    expected=compose((doc["width"],doc["height"]),doc["layers"],bottom_first=True).tobytes()
    # Temporary files on the same filesystem. Never send unverified PSD to destination.
    with tempfile.TemporaryDirectory(prefix=".p17-",dir=target.parent) as work:
        w=Path(work)
        source,staged,reread=w/"manifest.json",w/"staged.psd",w/"read.json"
        source.write_text(json.dumps(dict(doc,composite=expected.hex()),ensure_ascii=False),encoding="utf-8")
        invoke("write",source,staged)
        report=inspect_psd(staged)
        if report["status"] in ("invalido","fora_escopo"):
            raise ValueError(f"PSD gravado fora do perfil: {report['status']}")
        invoke("read",staged,reread)
        got=json.loads(reread.read_text(encoding="utf-8"))
        if any(got.get(k)!=doc[k] for k in ("width","height","layers")):
            raise ValueError("Camadas ou metadados divergentes; destino preservado.")
        metrics=appearance_metrics(expected,bytes.fromhex(got["composite"]))
        if not metrics["passed"]:
            raise ValueError(f"Composição divergente; destino preservado: {metrics}")
        # Sync file content before committing. This is not a full crash-recovery guarantee.
        with staged.open("r+b") as f:
            os.fsync(f.fileno())
        if replace:
            os.replace(staged,target)
        else:
            # Atomic no-clobber publication on NTFS/ext4; fail safely if unsupported.
            os.link(staged,target)
        return dict(layer_exact=True,preflight=report["status"],appearance=metrics)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--replace",action="store_true")
    a=p.parse_args()
    try:
        if a.manifest.resolve()==a.output.resolve():
            raise ValueError("Entrada e saída não podem apontar para o mesmo arquivo.")
        if a.manifest.stat().st_size>MAX_MANIFEST_BYTES:
            raise ValueError("Manifesto excede o orçamento do piloto.")
        doc=json.loads(a.manifest.read_text(encoding="utf-8"))
        print(json.dumps(verified_export(doc,a.output,replace=a.replace),ensure_ascii=False))
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        p.exit(1,f"P17: {exc}\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
