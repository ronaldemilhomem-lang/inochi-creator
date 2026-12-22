"""Optional preview of GIMP's perceptual RGB blending on the P17 RGB8 fixtures."""
import numpy as np
from PIL import Image

_BAND_PIXELS = 65536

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


def _region(layer, left, top, right, bottom):
    """Decode only the intersecting rectangle of a normalized RGBA8 manifest."""
    width = layer["width"]
    data = layer["rgba"]
    if len(data) != width * layer["height"] * 8:
        raise ValueError("Buffer RGBA incompatível")
    x, y = left - layer["left"], top - layer["top"]
    w, h = right - left, bottom - top
    start = (y * width + x) * 8
    if w == width:
        raw = bytes.fromhex(data[start:start + h * w * 8])
    else:
        raw = b"".join(bytes.fromhex(data[i:i + w * 8])
                       for i in range(start, start + h * width * 8, width * 8))
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4)


def _apply_mask(fg, mask, left, top, right, bottom):
    x, y = mask["left"], mask["top"]
    x0, y0 = max(left, x), max(top, y)
    x1, y1 = min(right, x + mask["width"]), min(bottom, y + mask["height"])
    coverage = np.full(fg.shape[:2], mask["defaultColor"], dtype=np.uint8)
    if x1 > x0 and y1 > y0:
        coverage[y0-top:y1-top, x0-left:x1-left] = _region(mask, x0, y0, x1, y1)[..., 0]
    fg[..., 3] *= coverage / 255


def _stack(width, start, end, layers, bottom_first):
    dst = np.zeros((end - start, width, 4), dtype=np.float64)
    for layer in layers if bottom_first else reversed(layers):
        if not layer["visible"]:
            continue
        if "children" in layer:
            if "mask" in layer:
                raise ValueError("Máscara de grupo fora do piloto.")
            fg = _stack(width, start, end, layer["children"], bottom_first)
            bg = dst
        else:
            x, y = layer["left"], layer["top"]
            left, top = max(0, x), max(start, y)
            right, bottom = min(width, x + layer["width"]), min(end, y + layer["height"])
            if right <= left or bottom <= top:
                continue
            fg = _region(layer, left, top, right, bottom) / 255
            if "mask" in layer:
                _apply_mask(fg, layer["mask"], left, top, right, bottom)
            bg = dst[top-start:bottom-start, left:right]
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
    width, height = size
    result = Image.new("RGBA", size)
    rows = max(1, _BAND_PIXELS // width)
    for start in range(0, height, rows):
        end = min(start + rows, height)
        rgba = _stack(width, start, end, layers, bottom_first)
        np.clip(rgba, 0, 1, out=rgba)
        rgba *= 255
        np.rint(rgba, out=rgba)
        result.paste(Image.fromarray(rgba.astype(np.uint8)), (0, start))
    return result
