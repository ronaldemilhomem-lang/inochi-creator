"""P17. Recompose the pilot's normalized RGBA8 layers without using the embedded preview."""
import numpy as np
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


def _hue(back, front):
    # W3C Compositing and Blending 1, 10.2.1, straight RGB in [0, 1].
    weights = np.array([0.30, 0.59, 0.11])
    lum = (back @ weights)[..., None]
    span = np.ptp(front, axis=-1, keepdims=True)
    sat = np.ptp(back, axis=-1, keepdims=True)
    scaled = (front - front.min(axis=-1, keepdims=True)) * np.divide(
        sat, span, out=np.zeros_like(span), where=span > 0)
    delta = scaled - (scaled @ weights)[..., None]
    # Rescale around the target luminance if a channel leaves the gamut.
    low = -delta.min(axis=-1, keepdims=True)
    high = delta.max(axis=-1, keepdims=True)
    factor = np.minimum(np.divide(lum, low, out=np.ones_like(low), where=low > lum),
                        np.divide(1 - lum, high, out=np.ones_like(high), where=high > 1 - lum))
    return lum + delta * factor


def _blend(dst, src, offset, mode):
    x, y = offset
    left, right = max(0, x), min(dst.width, x + src.width)
    top, bottom = max(0, y), min(dst.height, y + src.height)
    if right <= left or bottom <= top:
        return
    # Restrict intermediate buffers to strips of the intersection.
    for row in range(top, bottom, 64):
        end = min(row + 64, bottom)
        bg = np.asarray(dst.crop((left, row, right, end)), dtype=np.float64) / 255
        fg = np.asarray(src.crop((left-x, row-y, right-x, end-y)), dtype=np.float64) / 255
        b, ab = bg[..., :3], bg[..., 3:]
        f, af = fg[..., :3], fg[..., 3:]
        if mode == "multiply":
            mixed = b * f
        elif mode == "screen":
            mixed = b + f - b * f
        else:
            mixed = _hue(b, f)
        alpha = af + ab * (1 - af)
        premult = af * ((1 - ab) * f + ab * mixed) + (1 - af) * ab * b
        rgb = np.divide(premult, alpha, out=np.zeros_like(b), where=alpha > 0)
        rgba = np.concatenate((rgb, alpha), axis=-1)
        buf = np.floor(np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8)
        dst.paste(Image.fromarray(buf), (left, row))


def compose(size, layers, *, bottom_first=False):
    """Flat manifests are front-first. ag-psd snapshots are back-first."""
    result = Image.new("RGBA", size)
    for layer in layers if bottom_first else reversed(layers):
        if not layer["visible"]:
            continue
        mode = layer.get("blend", "normal")
        if mode not in ("normal", "multiply", "screen", "hue"):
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
        if mode == "normal":
            result.alpha_composite(src, dest=offset)
        else:
            _blend(result, src, offset, mode)
    return result
