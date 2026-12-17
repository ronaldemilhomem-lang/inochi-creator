"""Ensaio Windows isolado do pacote P19, com fonte sintética e Mesa."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from p19.analise import erro_transporte_cpu


def exigir(ok, mensagem):
    if not ok:
        raise RuntimeError(mensagem)


def conferir(antes, depois, digest):
    exigir(antes["parcial"] is True and len(antes["sessoes"]) == 1, "origem inesperada")
    coleta = antes["coleta_em_andamento"]
    exigir(coleta["numero"] == 2 and coleta["parcial"] is True and coleta["amostras"] > 0,
           "sem coleta parcial na segunda sessão")
    exigir(depois["parcial"] is False and not depois["preflight_faltou"], "diagnóstico ou final incompleto")
    exigir(depois["retomada"] == {"origem_sha256": digest, "sessoes_reutilizadas": 1,
                                   "aberturas_reutilizadas": True}, "retomada divergente")
    exigir(depois["aberturas"] == antes["aberturas"] and set(depois["aberturas"]) == {"Aka.inx", "Midori.inx"},
           "aberturas divergentes")
    exigir(depois["sessoes"][0] == antes["sessoes"][0], "primeira sessão alterada")
    exigir([s["numero"] for s in depois["sessoes"]] == [1, 2] and "coleta_em_andamento" not in depois,
           "sessões fora de ordem ou parciais")
    exigir(len(depois["metas"]) == 5 and all(m["resultado"] == "inconclusiva" for m in depois["metas"].values()),
           "ensaio sintético não pode avaliar metas")
    for s in [depois["preflight"], *depois["sessoes"]]:
        exigir(not erro_transporte_cpu(s["editor"]), "Spout2 sem envio CPU válido")
        exigir(not s["faltou"] and not s["amostrador_parcial"] and s["rastreio"]["fonte"] == "sintetica"
               and s["rastreio"]["fps"] > 0 and s["editor"]["fps"] > 0 and s["receptor"]["quadros_novos"] > 0
               and s["latencia_estimada_p95_ms"] is not None, "telemetria incompleta")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pacote", type=Path)
    ap.add_argument("modelos", type=Path)
    ap.add_argument("saida", type=Path)
    a = ap.parse_args()
    exigir(sys.platform == "win32", "requer Windows")
    a.saida.mkdir(parents=True, exist_ok=False)
    origem = a.saida / "parcial.json"
    fim = a.saida / "retomado.json"
    cmd = [sys.executable, "-u", str(a.pacote / "medir.py"), "--mesa", "--sem-pausas",
           "--escala", "0.05", "--sessoes", "2", "--aberturas", "1", "--fonte", "sintetica"]
    for nome in ("Aka.inx", "Midori.inx"):
        cmd.extend(["--modelo-oficial", str((a.modelos / nome).resolve())])
    proc = subprocess.Popen([*cmd, "--saida", str(origem)])
    try:
        prazo = time.monotonic() + 600
        while time.monotonic() < prazo:
            exigir(proc.poll() is None, f"medição encerrou antes da interrupção ({proc.returncode})")
            try:
                dados = json.loads(origem.read_bytes())
            except (OSError, ValueError):
                time.sleep(0.5)
                continue
            etapa = dados.get("coleta_em_andamento", {})
            if etapa.get("numero") == 2 and etapa.get("amostras", 0) > 0:
                print("Coleta parcial da sessão 2 registrada, encerrando árvore de teste.", flush=True)
                break
            time.sleep(0.5)
        else:
            raise TimeoutError("sem coleta na segunda sessão")
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], check=True, timeout=30)
        proc.wait(timeout=15)
    raw = origem.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    subprocess.run([*cmd, "--retomar", str(origem), "--saida", str(fim)], check=True, timeout=600)
    exigir(origem.read_bytes() == raw, "original foi modificado")
    resultado = json.loads(fim.read_bytes())
    conferir(json.loads(raw), resultado, digest)
    print(json.dumps({"retomada": resultado["retomada"], "sessoes": len(resultado["sessoes"]),
                      "original_intacto": True, "metas_avaliadas": False}))


if __name__ == "__main__":
    main()
