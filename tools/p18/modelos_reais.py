"""Verifica MP4 e GIF do piloto P18 a partir das referências renderizadas na Q05."""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image

import pilot


def verificar_modelo(modelo, args, manifesto):
    poses = []
    for indice in range(6):
        nome = f"{modelo}--{indice:02d}"
        with Image.open(args.referencias / (nome + ".png")) as imagem:
            rgba = imagem.convert("RGBA")
        if sha256(rgba.tobytes()).hexdigest() != manifesto[nome]["sha256_rgba"]:
            raise ValueError(f"Pixels divergentes na referência {nome}")
        poses.append(rgba)
    largura, altura = poses[0].size
    largura += largura % 2
    altura += altura % 2
    clip = pilot.Clip(largura, altura, 24, 60 * 24)

    @lru_cache(maxsize=12)
    def pose(indice, opaca):
        quadro = Image.new("RGBA", (largura, altura))
        quadro.paste(poses[indice], (0, 0))
        if opaca:
            fundo = Image.new("RGBA", quadro.size, pilot.BACKGROUND)
            return Image.alpha_composite(fundo, quadro).convert("RGB")
        return quadro

    def desenhar(clip, indice, flatten=False):
        return pose(indice // clip.fps % len(poses), flatten)

    saidas = {}
    with patch.object(pilot, "draw_frame", desenhar), TemporaryDirectory() as tmp:
        trabalho = Path(tmp)
        wav = trabalho / "audio.wav"
        pilot.write_audio(wav, clip.duration)
        mp4 = args.saida / (modelo + ".mp4")
        pilot.encode(args.encoder, None, clip, mp4, audio=wav)
        streams = pilot.metadata(args.probe, mp4)["streams"]
        qualidade = pilot.mp4_quality(args.leitor, mp4, clip)
        pilot.check_mp4(streams, clip, qualidade)
        saidas["mp4"] = dict(quadros=int(streams[0]["nb_read_frames"]), segundos=float(streams[0]["duration"]), **qualidade)

        paleta = trabalho / "paleta.png"
        gif = args.saida / (modelo + ".gif")
        pilot.encode(args.encoder, None, clip, paleta)
        pilot.encode(args.encoder, None, clip, gif, palette=paleta)
        with Image.open(gif) as imagem:
            if imagem.n_frames != clip.frames or imagem.info.get("loop") != 0:
                raise ValueError("Contagem de quadros ou repetição do GIF incorreta")
            tempo = 0
            desvio_max = 0
            erro_cor_max = 0
            for i in range(imagem.n_frames):
                imagem.seek(i)
                atual = np.asarray(imagem.convert("RGBA"))
                ref = np.asarray(desenhar(clip, i))
                visivel = ref[:, :, 3] >= 128
                if not np.array_equal(atual[:, :, 3] == 255, visivel):
                    raise ValueError(f"Máscara alfa divergente no quadro {i}")
                # O GIF reduz a imagem a 256 cores. Medimos o erro por canal em RGB.
                delta = atual[:, :, :3].astype(np.int16) - ref[:, :, :3]
                erro_cor_max = max(erro_cor_max, float(np.abs(delta[visivel]).mean()))
                tempo += imagem.info["duration"]
                desvio_max = max(desvio_max, abs(tempo - (i + 1) * 1000 / clip.fps))
            if desvio_max > 20:
                raise ValueError("Desvio temporal acima do limite de 20 ms")
        saidas["gif"] = dict(quadros=clip.frames, segundos=tempo / 1000, divergencias_mascara=0,
                             maior_desvio_ms=round(desvio_max, 2), maior_erro_medio_rgb=round(erro_cor_max, 2))
    print(modelo, json.dumps(saidas, ensure_ascii=True), flush=True)
    return saidas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("referencias", type=Path)
    parser.add_argument("saida", type=Path)
    parser.add_argument("--encoder", required=True, type=Path)
    parser.add_argument("--leitor", default="ffmpeg")
    parser.add_argument("--probe", default="ffprobe")
    args = parser.parse_args()
    args.saida.mkdir(exist_ok=True, parents=True)
    manifesto = json.loads((args.referencias.parent / "referencias.json").read_text(encoding="utf-8"))["cenas"]
    versao = pilot.run(args.encoder, "-version").decode()
    if not versao.startswith("ffmpeg version 7.1.5") or not all(
        f"--disable-{flag}" in versao for flag in ("gpl", "nonfree", "version3")
    ):
        raise ValueError("É necessário o FFmpeg 7.1.5 do perfil P18.")
    dados = {modelo: verificar_modelo(modelo, args, manifesto) for modelo in ("Aka", "Midori")}
    (args.saida / "modelos.json").write_text(json.dumps(dados, indent=2) + "\n", encoding="utf-8")
