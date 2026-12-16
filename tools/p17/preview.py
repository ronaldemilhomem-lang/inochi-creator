"""P17. Recompose the pilot's normalized RGBA8 layers without using the embedded preview."""
from PIL import Image, ImageChops


def _opacity(image, opacity):
    if type(opacity) is not int or not 0 <= opacity <= 255:
        raise ValueError("Opacidade inválida")
    image.putalpha(image.getchannel("A").point([(v * opacity + 127) // 255 for v in range(256)]))


def _raster(layer):
    size = layer["width"], layer["height"]
    raw = bytes.fromhex(layer["rgba"])
    if min(size) <= 0 or len(raw) != 4 * size[0] * size[1]:
        raise ValueError("Buffer RGBA incompatível")
    return Image.frombytes("RGBA", size, raw)


def compose(size, layers, *, bottom_first=False):
    """Flat manifests are front-first. ag-psd snapshots are back-first."""
    result = Image.new("RGBA", size)
    for layer in layers if bottom_first else reversed(layers):
        if not layer["visible"]:
            continue
        if layer.get("blend", "normal") != "normal":
            raise ValueError("Modo de mistura fora do piloto de composição")
        if "children" in layer:
            if "mask" in layer:
                raise ValueError("Máscara de grupo fora do piloto")
            src = compose(size, layer["children"], bottom_first=bottom_first)
            offset = (0, 0)
        else:
            src = _raster(layer)
            offset = layer["left"], layer["top"]
            if "mask" in layer:
                mask = layer["mask"]
                gray = _raster(mask)
                r, g, b, _ = gray.split()
                if r.tobytes() != g.tobytes() or r.tobytes() != b.tobytes():
                    raise ValueError("Máscara não monocromática")
                coverage = Image.new("L", src.size, mask["defaultColor"])
                coverage.paste(r, (mask["left"] - offset[0], mask["top"] - offset[1]))
                src.putalpha(ImageChops.multiply(src.getchannel("A"), coverage))
        _opacity(src, layer["opacity"])
        result.alpha_composite(src, dest=offset)
    return result
