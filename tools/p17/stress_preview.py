"""P17 synthetic repeated composition. No editor, PSD encoding or user files."""
import gc
import hashlib
import json
from pathlib import Path
import platform
import statistics
import sys
import time

import numpy as np
import PIL
import psutil

from gimp_preview import compose_gimp


def scene(width, height):
    """One backdrop plus eleven patterned layers in three nested groups."""
    def plane(i, w, h, x, y):
        row = bytes((i * 19 % 256, i * 31 % 256, i * 43 % 256, 180 + i)) * w
        accent = bytes((180, i, 37, 128)) * w
        pattern = (row.hex() * 6 + accent.hex())
        return dict(width=w, height=h, left=x, top=y, visible=True,
                    opacity=255-i*5, blend=("normal", "multiply", "screen", "hue")[i % 4],
                    rgba=pattern * (h // 7) + row.hex() * (h % 7))

    w, h = width // 3, height // 3
    layers = [plane(i, w, h, ((i-1) % 4)*w - w//4, ((i-1)//4)*h - h//8)
              for i in range(1, 12)]
    for i in (1, 5, 9):
        layer = layers[i]
        mw, mh = w//2, h//2
        layer["mask"] = dict(left=layer["left"]+w//3, top=layer["top"]-1,
                             width=mw, height=mh, defaultColor=255 if i == 5 else 0,
                             rgba="808080ff" * (mw * mh))

    def group(children):
        return dict(visible=True, opacity=213, children=children)

    nested = group(layers[:4] + [group(layers[4:8] + [group(layers[8:])])])
    return [nested, plane(0, width, height, 0, 0)]


def digest(image):
    # Avoid allocating another full-size RGBA buffer just for the checksum.
    h = hashlib.sha256()
    for y in range(0, image.height, 64):
        with image.crop((0, y, image.width, min(y+64, image.height))) as strip:
            h.update(strip.tobytes())
    return h.hexdigest()


def peak_bytes(process):
    if sys.platform == "win32":
        return process.memory_info().peak_wset
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


def measure(size=(3840, 2160), cycles=6):
    if cycles < 2 or sys.platform not in ("linux", "win32"):
        raise ValueError("Use Windows ou Linux e pelo menos dois ciclos.")
    process = psutil.Process()
    layers = scene(*size)
    baseline = process.memory_info().rss
    runs = []
    for _ in range(cycles):
        start = time.perf_counter()
        with compose_gimp(size, layers) as image:
            elapsed = time.perf_counter() - start
            checksum = digest(image)
        del image
        gc.collect()
        runs.append(dict(seconds=elapsed, sha256=checksum, rss_after_bytes=process.memory_info().rss,
                         peak_bytes=peak_bytes(process)))
    return dict(platform=sys.platform, python=platform.python_version(), numpy=np.__version__,
                pillow=PIL.__version__, size=size, layers=12, groups=3, masks=3,
                baseline_bytes=baseline, runs=runs, peak_bytes=max(r["peak_bytes"] for r in runs),
                rss_change_after_first_bytes=runs[-1]["rss_after_bytes"]-runs[0]["rss_after_bytes"],
                median_seconds=statistics.median(r["seconds"] for r in runs),
                repeatable=len({r["sha256"] for r in runs}) == 1)


if __name__ == "__main__":
    result = measure()
    data = json.dumps(result, indent=2)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(data + "\n", encoding="utf-8")
    print(data)
    raise SystemExit(0 if result["repeatable"] else 1)
