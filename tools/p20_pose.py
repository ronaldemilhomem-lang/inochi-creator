"""Compare os dois pacotes Pose Full sem executar ou extrair modelos."""
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/"
MEMBROS = {"pose_detector.tflite", "pose_landmarks_detector.tflite"}
LIMITE = 16 * 1024 * 1024


def resumir(dados, esperado):
    sha = hashlib.sha256(dados).hexdigest()
    if sha != esperado:
        raise ValueError(f"Pacote diferente da referência, SHA-256 recebido {sha}")
    with ZipFile(io.BytesIO(dados)) as z:
        if len(z.infolist()) != 2 or set(z.namelist()) != MEMBROS:
            raise ValueError("Conteúdo inesperado no pacote Pose Full")
        if sum(i.file_size for i in z.infolist()) > LIMITE:
            raise ValueError("Pacote descompactado acima do limite")
        membros = {nome: hashlib.sha256(z.read(nome)).hexdigest() for nome in sorted(MEMBROS)}
    return {"sha256": sha, "membros": membros}


def comparar():
    fontes = json.loads((ROOT / "docs/p12/candidatos.json").read_text(encoding="utf-8"))
    origem = fontes["fontes"]["mediapipe_modelos"]["baixar"]["pose_full.task"]
    registro = json.loads((ROOT / "docs/p20/registro.json").read_text(encoding="utf-8"))
    dep = next(d for d in registro["dependencias"] if d["id"] == "mediapipe-pose-maos")
    ficha = dep["fichas_modelos"]["pose_full.task"]
    resultado = {}
    for versao, sha in (("1", origem["sha256"]), ("latest", ficha["sha256_publicado"])):
        url = BASE + versao + "/pose_landmarker_full.task"
        if versao == "1" and origem["url"] != url:
            raise ValueError("Origem P12 inesperada")
        with urlopen(url, timeout=45) as resposta:
            dados = resposta.read(LIMITE + 1)
        if len(dados) > LIMITE:
            raise ValueError("Download acima do limite")
        resultado[versao] = resumir(dados, sha)
    resultado["iguais"] = resultado["1"]["membros"] == resultado["latest"]["membros"]
    return resultado


if __name__ == "__main__":
    resultado = comparar()
    print(json.dumps(resultado, sort_keys=True))
    salvo = json.loads((ROOT / "docs/p20/pose-full.json").read_text(encoding="utf-8"))
    if not resultado["iguais"] or resultado != salvo:
        raise SystemExit("A comparação não confirma a evidência salva.")
