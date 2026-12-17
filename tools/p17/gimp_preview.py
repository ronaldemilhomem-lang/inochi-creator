"""Optional preview of GIMP's perceptual RGB blending on the P17 RGB8 fixtures."""
import numpy as np
from PIL import Image

from preview import _raster

# Linear sRGB to D50 XYZ, normalized by the reference white for Lab.
_XYZ = np.array([[.4360747, .3850649, .1430804],
                 [.2225045, .7168786, .0606169],
                 [.0139322, .0971045, .7141733]])
_XYZ /= _XYZ.sum(axis=1, keepdims=True)
_RGB = np.linalg.inv(_XYZ)
_D = 6 / 29


def _lab_components(rgb):
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    xyz = linear @ _XYZ.T
    f = np.where(xyz > _D**3, np.cbrt(xyz), xyz / (3 * _D**2) + 4 / 29)
    x, y, z = np.moveaxis(f, -1, 0)
    return y, 500 * (x - y), 200 * (y - z)


def lch_hue(back, front):
    """Keep backdrop lightness and chroma, borrowing the foreground hue."""
    y, a, b = _lab_components(back)
    _, u, v = _lab_components(front)
    chroma = np.hypot(u, v)
    scale = np.divide(np.hypot(a, b), chroma, out=np.zeros_like(y), where=chroma > 1e-6)
    f = np.stack((y + u * scale / 500, y, y - v * scale / 200), axis=-1)
    xyz = np.where(f > _D, f**3, 3 * _D**2 * (f - 4 / 29))
    linear = np.clip(xyz @ _RGB.T, 0, 1)
    rgb = np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear**(1 / 2.4) - .055)
    return np.where((chroma > 1e-6)[..., None], rgb, back)


def _stack(size, layers, bottom_first):
    width, height = size
    dst = np.zeros((height, width, 4), dtype=np.float64)
    for layer in layers if bottom_first else reversed(layers):
        if not layer["visible"]:
            continue
        if "children" in layer:
            if "mask" in layer:
                raise ValueError("Máscara de grupo fora do piloto.")
            src = _stack(size, layer["children"], bottom_first)
            x = y = 0
        else:
            x, y = layer["left"], layer["top"]
            src = np.asarray(_raster(layer), dtype=np.float64) / 255
            if "mask" in layer:
                m = layer["mask"]
                gray = _raster(m).getchannel("R")
                coverage = Image.new("L", (layer["width"], layer["height"]), m["defaultColor"])
                coverage.paste(gray, (m["left"] - x, m["top"] - y))
                src[..., 3] *= np.asarray(coverage) / 255
        left, top = max(0, x), max(0, y)
        right, bottom = min(width, x + src.shape[1]), min(height, y + src.shape[0])
        if right <= left or bottom <= top:
            continue
        bg = dst[top:bottom, left:right]
        fg = src[top-y:bottom-y, left-x:right-x]
        b, ab = bg[..., :3], bg[..., 3:]
        f, af = fg[..., :3], fg[..., 3:] * (layer["opacity"] / 255)
        mode = layer.get("blend", "normal")
        if mode == "normal":
            mixed = f
        elif mode == "multiply":
            mixed = b * f
        elif mode == "screen":
            mixed = b + f - b * f
        elif mode == "hue":
            mixed = lch_hue(b, f)
        else:
            raise ValueError("Modo fora do piloto GIMP.")
        alpha = af + ab * (1 - af)
        premult = af * ((1 - ab) * f + ab * mixed) + (1 - af) * ab * b
        np.divide(premult, alpha, out=b, where=alpha > 0)
        ab[:] = alpha
    return dst


def compose_gimp(size, layers, *, bottom_first=False):
    """Round once after masks, opacity, groups and layer composition."""
    rgba = _stack(size, layers, bottom_first)
    return Image.fromarray(np.rint(np.clip(rgba, 0, 1) * 255).astype(np.uint8))
