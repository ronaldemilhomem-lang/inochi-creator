"""Run the verified PSD exporter on seven fixtures from the real library matrix."""
import argparse
from pathlib import Path
import json
from hashlib import sha256

from export_verified import verified_export, appearance_metrics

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
            rows.append(dict(case=name,sha256=sha256(target.read_bytes()).hexdigest(),**result))
        except Exception as exc:
            rows.append(dict(case=name,error=f"{type(exc).__name__}: {exc}"))
    result=dict(baseline=baseline,files=rows,passed=len(rows)==7 and all(r.get("layer_exact") and r.get("appearance",{}).get("passed") for r in rows))
    (a.output/"export-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
