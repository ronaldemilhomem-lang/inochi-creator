"""Complete a staged PhotoshopAPI RGB8 PSD with its merged image."""
import os
from pathlib import Path
import struct
import tempfile

from PIL import Image

from preflight import Reader, inspect
from preview import compose


def _checked_layers(path, size):
    report = inspect(path, hash_channels=True)
    if report["status"] in ("invalido", "fora_escopo"):
        raise ValueError("PSD fora do perfil de composição.")
    header = report["header"]
    if (header["width"], header["height"]) != size:
        raise ValueError("Dimensões divergentes.")
    return report["layers"]


def _embed(staged, source):
    size = source["width"], source["height"]
    before = _checked_layers(staged, size)
    if len(before) != len(source["layers"]):
        raise ValueError("Quantidade de camadas divergente.")
    rgba = compose(size, source["layers"])
    # Photoshop stores RGB against white. Keep the original alpha separately.
    rgb = Image.alpha_composite(Image.new("RGBA", size, "white"), rgba).convert("RGB")
    with staged.open("r+b") as f:
        r = Reader(f, os.fstat(f.fileno()).st_size)
        r.skip(12)
        if r.u16() != 3:
            raise ValueError("Esperada saída RGB nativa de três canais.")
        r.skip(12)
        for _ in range(2):
            r.skip(r.u32())
        layers = r.child(r.u32())
        info = layers.child(layers.u32())
        count_at = f.tell()
        count = info.i16()
        if count <= 0 or count != len(before):
            raise ValueError("Contagem de camadas inesperada.")
        # Negative layer count identifies the fourth plane as merged transparency.
        f.seek(12)
        f.write(struct.pack(">H", 4))
        f.seek(count_at)
        f.write(struct.pack(">h", -count))
        f.seek(layers.end)
        f.write(b"\0\0")  # RAW, planar RGB then alpha
        for channel in "RGB":
            f.write(rgb.getchannel(channel).tobytes())
        f.write(rgba.getchannel("A").tobytes())
        f.truncate()
    if _checked_layers(staged, size) != before:
        raise ValueError("Camadas alteradas ao incorporar a imagem.")
    with Image.open(staged, formats=["PSD"]) as check:
        if (check.mode != "RGBA" or check.getchannel("A").tobytes() != rgba.getchannel("A").tobytes()
                or check.convert("RGB").tobytes() != rgb.tobytes()):
            raise ValueError("Imagem incorporada divergente.")


def publish(source, target, write_native):
    """Keep the destination intact on any writer or validation failure."""
    target = Path(target)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".p17-") as folder:
        staged = Path(folder) / "native.psd"
        write_native(staged)
        _embed(staged, source)
        os.replace(staged, target)
