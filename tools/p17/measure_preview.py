"""Measure one synthetic full-HD composition per fresh Linux process."""
import hashlib
import json
import sys
import time

from gimp_preview import compose_gimp


def scene(width, height):
    def raster(color, **attrs):
        return dict(width=width, height=height, left=0, top=0, visible=True,
                    opacity=211, rgba=color * (width * height), **attrs)

    mask = raster("808080ff", defaultColor=255)
    mask.update(left=-17, top=13)
    foreground = raster("ff1020aa", blend="hue", mask=mask)
    group = dict(visible=True, opacity=183, children=[foreground, raster("00aa22cc")])
    return [group, raster("9a23e7ff")]


if __name__ == "__main__":
    if sys.platform != "linux":
        raise SystemExit("A medição em KiB requer Linux.")
    import resource

    size = (1920, 1080)
    layers = scene(*size)
    start = time.perf_counter()
    image = compose_gimp(size, layers)
    elapsed = time.perf_counter() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(dict(size=size, peak_kib=peak, seconds=elapsed,
                          rgba_sha256=hashlib.sha256(image.tobytes()).hexdigest())))
