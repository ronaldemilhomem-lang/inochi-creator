"""Exercise nested folder masks through the Windows editor and a fresh INX session."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/p17"))
from test_preflight import make_layer, make_psd


def fixture(reference=False, overlap=False, hidden=False):
    # File order is bottom to top. Folder markers have no raster of their own.
    def end():
        return make_layer("Divider", kind=3, width=0, height=0)

    def group(name, width, kind, row, hidden=False):
        record, data = make_layer(name, kind=kind, width=width, height=64, mask=not reference,
                                  blend=b"pass", hidden=hidden)
        if reference:
            return record, data
        return record, data[:2] + row * 64

    def part(name, left, row, local=False):
        record, data = make_layer(name, left=left, width=64, height=64, mask=local and not reference)
        if reference:
            data = data[:-4096] + row * 64
        elif local:
            data = data[:-4096] + bytes([192]) * 4096
        return record, data

    solid = bytes([255]) * 64
    inner = bytes([255, 128, 0, 255]) * 16
    outer = bytes([128, 255, 255, 0]) * 32
    # 192 × 128 // 255 = 96. Inner and outer masks cover different columns.
    first = bytes([96, 96, 0, 0]) * 16
    return make_psd([
        end(), end(), part("Iris", 0, first, local=True),
        group("Olhos", 64, 2, inner, hidden),
        part("Cabelo", 0 if overlap else 64, outer[64:]),
        group("Rosto", 128, 1, outer),
        part("Fora", 128, solid),
    ], width=192, height=64)


ALIGNED_REFERENCES = {"soft-offset": "soft-aligned", "soft-white": "soft-white-ref"}


def colored_pair(kind):
    """Independent reference: compose two colored pieces first, then fade the group."""
    from PIL import Image
    from test_preflight import pack
    side = 128
    def part(name, image):
        record, _ = make_layer(name, width=side, height=side)
        return record, b"".join(pack("H", 0) + band.tobytes() for band in image.split())

    blue = Image.new("RGBA", (side, side), (0, 0, 255, 255))
    red = Image.new("RGBA", blue.size, (255, 0, 0, 128))
    if kind == "background-only":
        return make_psd([part("Background", Image.new("RGBA", blue.size, (40,40,40,255)))], side, side)
    attenuated = kind == "deep-attenuated"
    masked_back = kind == "deep-masked-back"
    faded_back = kind == "deep-faded-back" or masked_back
    nested = kind == "deep-nested-stack"
    stack = kind == "deep-stack" or nested
    sibling = kind == "deep-sibling" or faded_back or stack
    above = kind == "deep-above"
    multi = kind == "deep-multi" or sibling or above
    flat_multi = kind == "multi"
    if flat_multi:
        kind = "soft-conflict"
    reference_opacity = kind == "attenuated"
    if reference_opacity:
        kind = "soft-conflict"
    if attenuated or multi:
        kind = "deep-soft-conflict"
    deep = kind.startswith("deep-")
    if deep:
        kind = kind.removeprefix("deep-")
    edge = kind in ("middle-edge", "middle-edge-ref")
    if edge:
        kind = kind.replace("-edge", "")
    gap = kind in ("soft-gap", "soft-gap-ref", "soft-gap-edge")
    foreground = []
    if gap or kind in ("soft-overlay", "soft-overlay-offset", "overlay-only", "middle", "middle-ref"):
        # Independent layers above the masked folder. They overlap each
        # other and the two animated pieces at different alpha levels.
        band = Image.new("RGBA", blue.size)
        band.paste((255, 0, 255, 96), (0, 30, 128, 88))
        stripe = Image.new("RGBA", blue.size)
        stripe.paste((0, 255, 255, 255), (55, 0, 73, 128))
        foreground = [part("Band", band), part("Stripe", stripe)]
        if kind == "overlay-only":
            return make_psd(foreground, side, side)
    aligned_case = kind in ALIGNED_REFERENCES or kind in ALIGNED_REFERENCES.values()
    shared = gap or kind in ("soft-shared", "soft-shared-ref", "soft-shared-conflict")
    if foreground or shared or aligned_case or kind in ("soft-opacity", "overlap-opacity", "independent", "clipped", "partial", "separate", "overlapping", "rings",
                                "soft", "soft-ref", "soft-conflict", "soft-base", "soft-slope", "soft-external"):
        # Opposite exteriors and different opacities. Neither rectangle
        # may follow its piece when the two siblings move independently.
        def folder(name, left, opacity, level, outside, width=64, top=0, height=128):
            record, _ = make_layer(name, kind=1, left=left, top=top, width=width, height=height, mask=True)
            data = bytearray(record)
            pos = data.index(b"8BIMnorm") + 8
            data[pos] = opacity
            data[pos+28] = outside
            return bytes(data), pack("H", 0) + bytes([level]) * (width*height)
        divider = make_layer("Divider", kind=3, width=0, height=0)
        red.putalpha(255)
        outer = make_layer("Outer", kind=1, width=0, height=0)
        if kind in ("middle", "middle-ref"):
            # Both holes overlap on the left, where the back piece moves.
            # The reference stores full-size black-exterior stencil planes.
            def hole(name, x, y, radius):
                mask = Image.new("L", blue.size, 255)
                from PIL import ImageDraw
                box = (x-radius, y-radius, x+radius, y+radius)
                ImageDraw.Draw(mask).ellipse(box, fill=0)
                left = top = outside = 0
                if kind == "middle":
                    left, top, right, bottom = box
                    mask = mask.crop((left, top, right+1, bottom+1))
                    outside = 255
                record, _ = folder(name, left, 255, 0, outside, mask.width, top, mask.height)
                return record, pack("H", 0) + mask.tobytes()
            record, _ = folder("Outer", 0, 255, 0, 0, side)
            fade = record, pack("H", 0) + bytes(range(64,192))*side
            def solid(name, color):
                return part(name, Image.new("RGBA", blue.size, color))
            # Separate the filtered edge of the background texture from
            # the moving silhouettes. Also keep the original coincident
            # edges as a full-frame comparison against the reference.
            margin = 0 if edge else 16
            width = side + 2*margin
            bg, _ = make_layer("Background", left=-margin, top=-margin, width=width, height=width)
            rgba = b"".join(pack("H", 0) + bytes([v])*(width*width) for v in (40,40,40,255))
            return make_psd([(bg, rgba), divider, divider,
                solid("Yellow", "yellow"), part("Blue", blue), hole("Back", 47, 60, 16),
                divider, solid("Green", "lime"), part("Red", red), hole("Group", 38, 66, 27),
                fade, *foreground], side, side)
        if kind in ("soft-opacity", "overlap-opacity"):
            record, channels = outer
            header = bytearray(record)
            header[header.index(b"8BIMnorm")+8] = 128
            outer = bytes(header), channels
        if kind.startswith("soft"):
            if aligned_case:
                # The reference uses Pillow to place both masks on the
                # parent's grid. The source has no pre-aligned channels.
                root_box = (7, 9, 120, 118)
                white = kind in ("soft-white", "soft-white-ref")
                def shifted(name, box, sample):
                    x, y, right, bottom = box
                    img = Image.new("L", (right-x, bottom-y))
                    img.putdata([sample(i, j) for j in range(img.height) for i in range(img.width)])
                    outside = 255 if white and name != "Outer" else 0
                    if kind in ALIGNED_REFERENCES.values() and name != "Outer":
                        grid = Image.new("L", (113, 109), outside)
                        outside = 0
                        grid.paste(img, (x-root_box[0], y-root_box[1]))
                        img = grid
                        x, y = root_box[:2]
                    record, _ = folder(name, x, 255, 0, outside, img.width, top=y, height=img.height)
                    return record, pack("H", 0) + img.tobytes()
                green = Image.new("RGBA", blue.size, (0, 255, 0, 255))
                yellow = Image.new("RGBA", blue.size, (255, 255, 0, 255))
                return make_psd([divider, divider, part("Yellow", yellow), part("Blue", blue),
                    shifted("Back", (-9, 16, 90, 138), lambda x, y: 244-2*x),
                    divider, part("Green", green), part("Red", red),
                    shifted("Group", root_box if white else (37, -4, 132, 99), lambda x, y: 32+x+y),
                    shifted("Outer", root_box, lambda x, y: 64+x+y//2)], side, side)
            # Two feathered groups overlap only in the opaque center of
            # the parent. Reference masks are precombined with Pillow.
            from PIL import ImageChops
            def ramp(fn):
                row = bytes(max(0, min(255, fn(x))) for x in range(128))
                return Image.frombytes("L", (128, 128), row*128)
            fade = ramp(lambda x: min(x, 127-x)*7)
            back = ramp(lambda x: (80-x)*8)
            front = ramp(lambda x: (x-47)*8)
            if kind == "soft-slope":
                fade = ramp(lambda x: 64+x)
            if foreground or kind in ("soft-conflict", "soft-external", "soft-shared-conflict"):
                fade = Image.new("L", (128, 128), 128)
            if gap:
                # Both gradients contribute in columns 24..42. Bilinear
                # sampling also touches columns 23 and 43.
                back = ramp(lambda x: (43-x)*6)
                front = ramp(lambda x: (x-23)*4)
                fade = ramp(lambda x: max((23-x)*11, (x-43)*3))
                if kind == "soft-gap-edge":
                    fade.putpixel((23, 70), 128)
            def group(name, image):
                left, outside = 0, 0
                cropped = kind in ("soft-shared", "soft-shared-conflict", "soft-overlay-offset")
                if cropped and name != "Outer":
                    # Omit fully visible strips on opposite sides. The PSD
                    # background byte restores them in document coordinates.
                    left, right = (16, 128) if name == "Back" else (0, 110)
                    image = image.crop((left, 0, right, 128))
                    outside = 255
                # The flat reference fades each complete subgroup once.
                opacity = 128 if flat_multi and name != "Outer" else 255
                record, _ = folder(name, left, opacity, 255, outside, image.width)
                return record, pack("H", 0) + image.tobytes()
            if kind == "soft-gap-ref":
                # Precompose independently, rounding each 8-bit product.
                def product(mask):
                    data = bytes(round(a*b/255) for a, b in zip(mask.tobytes(), fade.tobytes()))
                    return Image.frombytes("L", mask.size, data)
                back, front = product(back), product(front)
            elif kind in ("soft-ref", "soft-shared-ref"):
                # At the fading edges the active child is fully opaque.
                back = ImageChops.multiply(back, fade)
                front = ImageChops.multiply(front, fade)
            elif kind not in ("soft-base", "soft-opacity"):
                outer = group("Outer", fade)
            green = Image.new("RGBA", blue.size, (0, 255, 0, 255))
            yellow = Image.new("RGBA", blue.size, (255, 255, 0, 255))
            extra = [part("Background", green)] if shared or kind == "soft-external" else []
            def pieces(lower, moving):
                if reference_opacity:
                    # Independent flat reference: assign the same opacity
                    # directly to the lower piece with no Detail folder.
                    record, channels = lower
                    record = bytearray(record)
                    record[record.index(b"8BIMnorm")+8] = 128
                    return [(bytes(record), channels), moving]
                if not deep:
                    return [lower, moving]
                # Preserve the flat draw order while moving one piece inside
                # Front and exposing a second piece two folders deeper.
                def folder_tag(name):
                    record, channels = make_layer(name, kind=1, width=0, height=0)
                    if ((attenuated and name == "Detail") or (multi and name == "Front")
                            or (faded_back and name == "Nested")):
                        record = bytearray(record)
                        record[record.index(b"8BIMnorm")+8] = 128
                    return bytes(record), channels
                extra_piece = [part("Sibling", green)] if sibling else []
                if stack:
                    extra_piece.append(part("Mid", Image.new("RGBA", blue.size, (0,0,255,128))))
                    extra_piece.append(part("Near", Image.new("RGBA", blue.size, (255,0,0,64))))
                if nested:
                    far, mid, near = extra_piece
                    extra_piece = [divider, far, divider, mid, near,
                                   folder_tag("Colors"), folder_tag("Backdrop")]
                if masked_back:
                    # A translucent red piece over blue. Only the right half
                    # of their folder contributes, at 192/255 and 128/255.
                    top = Image.new("RGBA", blue.size, (255,0,0,128))
                    extra_piece.extend([divider, part("Second", blue), part("Third", top),
                                        folder("Nested", 64, 128, 192, 0)])
                elif faded_back:
                    extra_piece.extend([divider, part("Second", blue), part("Third", red),
                                        folder_tag("Nested")])
                layers = [*extra_piece, divider, divider, lower, folder_tag("Detail"), moving, folder_tag("Front")]
                if above:
                    stripe = Image.new("RGBA", blue.size)
                    stripe.paste((255, 0, 255, 255), (0, 54, side, 74))
                    layers.append(part("Sibling", stripe))
                return layers
            return make_psd([*extra, divider, divider, *pieces(part("Yellow", yellow), part("Blue", blue)),
                             group("Back", back), divider, *pieces(part("Green", green), part("Red", red)),
                             group("Group", front), outer, *foreground], side, side)
        if kind == "rings":
            # The front ring covers part of the back ring. Both masks
            # start with zero and have a hole through the center.
            def ring(name, inner, radius):
                record, _ = folder(name, 0, 255, 255, 0, 128)
                pixels = bytes(255 if inner**2 <= (x-64)**2+(y-64)**2 < radius**2 else 0
                               for y in range(128) for x in range(128))
                return record, pack("H", 0) + pixels
            green = Image.new("RGBA", blue.size, (0, 255, 0, 255))
            yellow = Image.new("RGBA", blue.size, (255, 255, 0, 255))
            return make_psd([divider, divider, part("Yellow", yellow), part("Blue", blue),
                             ring("Back", 6, 52), divider, part("Green", green), part("Red", red),
                             ring("Group", 24, 63), folder("Outer", 0, 255, 128, 0, 128)], side, side)
        if kind == "separate":
            # Full-size pieces overlap, but their masks leave an 8px gap.
            outer, _ = folder("Outer", 32, 170, 128, 0)
            pixels = pack("H", 0) + (bytes([128])*32 + bytes([64])*32)*128
            return make_psd([divider, divider, part("Blue", blue), folder("Back", 0, 128, 192, 0, 60),
                             divider, part("Red", red), folder("Group", 68, 192, 128, 0, 60),
                             (outer, pixels)], side, side)
        if kind == "overlap-opacity":
            green = Image.new("RGBA", blue.size, (0, 255, 0, 255))
            return make_psd([part("Background", green), divider, divider, part("Blue", blue),
                             folder("Back", 0, 128, 192, 0), divider, part("Red", red),
                             folder("Group", 32, 192, 255, 0), outer], side, side)
        if kind == "overlapping":
            return make_psd([divider, divider, part("Blue", blue), folder("Back", 0, 128, 192, 0),
                             divider, part("Red", red), folder("Group", 32, 192, 255, 0),
                             folder("Outer", 32, 255, 128, 0)], side, side)
        if kind != "independent":
            outer = folder("Outer", 32, 255, 255 if kind == "clipped" else 128, 0)
        return make_psd([divider, divider, part("Blue", blue), folder("Back", 0, 128, 192, 0),
                         divider, part("Red", red), folder("Group", 64, 192, 128, 255),
                         outer], side, side)
    if kind == "reference":
        whole = Image.alpha_composite(blue, red)
        whole.putalpha(128)
        return make_psd([part("Merged", whole)], side, side)
    if kind.startswith("pair-"):
        # Each pair reproduces the independent 85x71 offset reference,
        # except "empty" where the two black masks have no common pixels.
        def mask(name, box, outside, sample):
            left, top, right, bottom = box
            record, _ = make_layer(name, kind=1, mask=True, left=left, top=top,
                                   width=right-left, height=bottom-top)
            pos = record.index(b"8BIMnorm") + 36
            record = record[:pos] + bytes([outside]) + record[pos+1:]
            return record, pack("H", 0) + bytes(sample(x, y)
                for y in range(top, bottom) for x in range(left, right))

        def levels(x, y):
            return (64 if x < 53 else 192) if y < 58 else (160 if x < 53 else 224)

        def split(x, y):
            return 128 if y < 58 else 255

        if kind == "pair-bb":
            a = ((-7, 23, 96, 106), 0, levels)
            b = ((11, 9, 113, 94), 0, split)
        elif kind == "pair-ww":
            a = ((11, 23, 65, 94), 255, lambda x, y: levels(x, y) if x >= 53 or y >= 58 else 32)
            b = ((53, 23, 96, 94), 255, lambda x, y: split(x, y) if x < 65 else (96 if y < 58 else 224))
        elif kind == "pair-empty":
            a = ((2, 5, 42, 63), 0, levels)
            b = ((42, 9, 113, 94), 0, split)
        else:
            a = ((11, 23, 96, 94), 0, levels)
            b = ((0, 4, 108, 58), 255, split)
            if kind == "pair-wb":
                a, b = b, a
        divider = make_layer("Divider", kind=3, width=0, height=0)
        return make_psd([divider, divider, part("Blue", blue), part("Red", red),
                         mask("Group", *b), mask("Outer", *a)], side, side)

    siblings = kind.startswith(("siblings-", "baseline-"))
    if siblings:
        layout, bg = kind.split("-")
        kind = "offset-" + bg
    paired = kind in ("paired-black", "paired-white")
    shifted = paired or kind in ("offset-black", "offset-white")
    if kind.startswith("baked-"):
        # Independent reference in document coordinates, without a group.
        alpha = Image.new("L", blue.size, 255 if kind == "baked-white" else 0)
        for box, level in [((11, 23, 53, 58), 32), ((53, 23, 96, 58), 96),
                           ((11, 58, 53, 94), 160), ((53, 58, 96, 94), 224)]:
            alpha.paste(level, box)
        blue.putalpha(alpha)
        return make_psd([part("Merged", blue)], side, side)
    masked = shifted or kind in ("masked", "black", "white")
    opacity = 255 if masked else 128
    bounds = dict(left=11, top=23, width=85, height=71) if shifted else dict(width=side, height=side)
    folder, pixels = make_layer("Group", kind=1, mask=masked, **bounds)
    pos = folder.index(b"8BIMnorm") + 8
    folder = folder[:pos] + bytes([opacity]) + folder[pos+1:]
    if shifted:
        pixels = pack("H", 0) + bytes(32 + 64*(x >= 42) + 128*(y >= 35)
                                      for y in range(71) for x in range(85))
    elif kind in ("black", "white"):
        pixels = pack("H", 0) + b"".join(bytes([v])*32 for v in (0, 64, 128, 255))*side
    elif masked:
        pixels = pack("H", 0) + bytes([128]) * (side * side)
    if kind in ("white", "offset-white", "paired-white"):
        offset = pos + 8 + 4 + 16
        folder = folder[:offset] + bytes([255]) + folder[offset+1:]
    if siblings:
        # Direct green sibling between two subgroups. Both it and the red
        # piece are translucent, so changing the order affects all channels.
        green = Image.new("RGBA", blue.size, (0, 255, 0, 128))
        divider = make_layer("Divider", kind=3, width=0, height=0)
        bottom, top = [part("Blue", blue)], [part("Red", red)]
        if layout == "siblings":
            bottom = [divider, *bottom, make_layer("Back", kind=1, width=0, height=0)]
            top = [divider, *top, make_layer("Front", kind=1, blend=b"pass", width=0, height=0)]
        return make_psd([divider, *bottom, part("Green", green), *top, (folder, pixels)], side, side)
    if paired:
        # A vertical split on the inner mask crosses a four-level outer
        # mask. Rounded products equal the offset fixture in every quadrant.
        outer, _ = make_layer("Outer", kind=1, mask=True, **bounds)
        if kind == "paired-white":
            outer = outer[:offset] + bytes([255]) + outer[offset+1:]
        inner_data = pack("H", 0) + bytes([128])*85*35 + bytes([255])*85*36
        outer_data = pack("H", 0) + b"".join(
            (bytes([left])*42 + bytes([right])*43)*rows
            for left, right, rows in [(64, 192, 35), (160, 224, 36)])
        divider = make_layer("Divider", kind=3, width=0, height=0)
        return make_psd([divider, divider, part("Blue", blue), part("Red", red),
                         (folder, inner_data), (outer, outer_data)], side, side)
    return make_psd([make_layer("Divider", kind=3, width=0, height=0), part("Blue", blue),
                     part("Red", red), (folder, pixels)], side, side)


def offset_region(target, footprint, outside):
    """Keep only flat 9x9 neighborhoods in the shared silhouette."""
    import numpy as np
    from PIL import Image, ImageFilter
    def erode(mask):
        return np.asarray(Image.fromarray(mask.astype(np.uint8)).filter(ImageFilter.MinFilter(9))) != 0
    region = np.zeros_like(footprint, dtype=bool)
    counts = {}
    for value in (32, 96, 160, 224, outside):
        flat = erode(footprint & (np.abs(target.astype(np.int16) - value) <= 1))
        counts[str(value)] = int(flat.sum())
        if counts[str(value)] < 100:
            raise RuntimeError(f"Área de referência insuficiente para alfa {value}.")
        region |= flat
    return region, counts


def check_groups(root, exe):
    from a06_roundtrip import run_script, puppet_json, texture_contents, SETTLE_FRAMES, compare_rgba

    def execute(label, steps):
        log = run_script(root/"app", exe, root/label, steps, 180, False)
        print(label, log, flush=True)
        if (not log["concluido"] or log["exit_code"] != 0 or log["timeout"] or log["crashdumps"]
                or len(log["passos"]) != len(steps) or any("excecao" in r for r in log["passos"])):
            raise RuntimeError(f"Sessão de grupos incompleta: {label}")
        return log["passos"]

    def capture(name):
        return [dict(acao="esperar", quadros=5*SETTLE_FRAMES),
                dict(acao="capturar", arquivo=str(root/(name+".rgba")))]

    def load(name, keep=True):
        return dict(acao="importar_psd", arquivo=str(root/(name+".psd")), aceitar=True, pastas=keep)

    def save(name):
        return dict(acao="salvar_como", arquivo=str(root/(name+".inx")))

    for name, data in [("nested", fixture()), ("expected", fixture(reference=True)),
                       ("overlap", fixture(overlap=True)), ("hidden", fixture(hidden=True))]:
        (root/(name+".psd")).write_bytes(data)

    rows = execute("groups", [load("expected"), save("expected"), *capture("expected"),
                              load("nested"), save("nested"), *capture("nested"),
                              load("overlap"), dict(acao="estado")])
    if not all(row["ok"] for row in rows[:8]):
        raise RuntimeError("Falha ao importar grupos.")
    if not rows[8]["ok"] or rows[8]["mesmo_projeto"] or rows[9]["texturas"] != 3:
        raise RuntimeError("Sobreposição aninhada não foi importada.")
    reopened = execute("groups-reopen", [
        dict(acao="abrir", arquivo=str(root/"nested.inx")), save("again"), *capture("again"),
        load("hidden"), save("hidden"), load("hidden", False), save("flat")])
    if not all(row["ok"] for row in reopened):
        raise RuntimeError("Falha ao reabrir ou achatar grupos.")

    def read(name):
        path = root/(name+".inx")
        refs, hashes = texture_contents(path)
        nodes = {}
        def visit(node, parent):
            key = parent + "/" + node["name"]
            ids = refs.get(node["uuid"], [])
            nodes[key] = (node.get("enabled", True), hashes[ids[0]] if ids else None)
            for child in node.get("children") or []:
                visit(child, key)
        for child in puppet_json(path)["nodes"]["children"]:
            visit(child, "")
        return nodes

    expected = read("expected")
    if (set(expected) != {"/Rosto", "/Rosto/Olhos", "/Rosto/Olhos/Iris", "/Rosto/Cabelo", "/Fora"}
            or sum(v[1] is not None for v in expected.values()) != 3
            or read("nested") != expected or read("again") != expected):
        raise RuntimeError("Hierarquia ou textura divergente.")
    hidden, flat = read("hidden"), read("flat")
    if (hidden["/Rosto/Olhos"][0] or not hidden["/Rosto/Olhos/Iris"][0]
            or set(flat) != {"/Iris", "/Cabelo", "/Fora"} or flat["/Iris"][0]
            or not flat["/Cabelo"][0] or not flat["/Fora"][0]):
        raise RuntimeError("Visibilidade herdada incorreta.")
    image = (root/"expected.rgba").read_bytes()
    if (not any(image[3::4]) or image != (root/"nested.rgba").read_bytes()
            or image != (root/"again.rgba").read_bytes()):
        raise RuntimeError("Aparência dos grupos divergente.")
    steps = []
    for name in ("reference", "masked", "opacity"):
        filename = "colored-" + name
        (root/(filename+".psd")).write_bytes(colored_pair(name))
        steps.extend([load(filename), save(filename), *capture(filename)])
    results = execute("colors", steps)
    if not all(row["ok"] for row in results):
        raise RuntimeError("Falha ao compor as camadas coloridas.")
    pieces = read("colored-masked")
    artwork = {k: v for k, v in pieces.items() if k != "/Group/Máscara PSD"}
    if set(artwork) != {"/Group", "/Group/Red", "/Group/Blue"} or artwork != read("colored-opacity"):
        raise RuntimeError("A composição perdeu as peças ou alterou as texturas.")
    again = execute("colors-reopen", [dict(acao="abrir", arquivo=str(root/"colored-masked.inx")),
                    save("colored-again"), *capture("colored-again")])
    if not all(r["ok"] for r in again) or read("colored-again") != pieces:
        raise RuntimeError("As peças mudaram após reabrir o grupo.")
    def pixels(name):
        return (root/("colored-"+name+".rgba")).read_bytes()
    if not pixels("masked") == pixels("opacity") == pixels("again"):
        raise RuntimeError("Máscara, opacidade e reabertura divergiram.")
    w, h = results[3]["largura"], results[3]["altura"]
    metrics = compare_rgba(pixels("reference"), pixels("masked"), w, h)
    print("group-comparison", metrics, flush=True)
    if not metrics["aprovado"]:
        raise RuntimeError("A cena com sobreposição divergiu da referência composta.")
    # Move the upper part without changing the camera or importing a new PSD.
    # The revealed blue must regain the group's full alpha, not its old
    # contribution under the red part.
    import numpy as np
    def sequence():
        steps = []
        for dx, visible in [(32, True), (64, True), (96, True), (128, True),
                            (0, False), (0, True)]:
            label = str(dx) if visible else "hidden"
            steps += [dict(acao="pose_grupo_psd", x=dx, visivel=visible),
                      dict(acao="esperar", quadros=5),
                      dict(acao="capturar", arquivo=str(root/(prefix+label+".rgba")))]
        return steps

    def frame(path):
        return np.fromfile(path, dtype=np.uint8).reshape(h, w, 4).astype(np.int16)

    motion = {}
    for name in ("opacity", "masked"):
        prefix = "pose-" + name + "-"
        scripted = [dict(acao="abrir", arquivo=str(root/("colored-"+name+".inx"))),
                    dict(acao="esperar", quadros=5*SETTLE_FRAMES), *sequence()]
        poses = execute("motion-"+name, scripted)
        if not all(r["ok"] for r in poses) or any(
                abs(r["opacidade_grupo"] - 128/255) > 0.0001 for r in poses[2::3]):
            raise RuntimeError("O grupo perdeu a opacidade dinâmica após reabrir.")
        original = frame(root/("colored-"+name+".rgba"))
        hidden = frame(root/(prefix+"hidden.rgba"))
        restored = frame(root/(prefix+"0.rgba"))
        counts = []
        for dx in (32, 64, 96, 128):
            moved = frame(root/(prefix+str(dx)+".rgba"))
            exposed = (hidden[:,:,3] >= 126) & (moved[:,:,0] <= 1)
            exact = np.max(np.abs(hidden-moved), axis=2) <= 1
            counts.append(int(np.count_nonzero(exposed & exact)))
        center = hidden[h//2, w//2].tolist()
        motion[name] = dict(exposed=counts, hidden_center=center, restored=bool(np.array_equal(original, restored)))
        print("motion-check", name, motion[name], flush=True)
        if (counts[0] == 0 or any(a >= b for a,b in zip(counts, counts[1:]))
                or abs(center[3]-128) > 1 or center[2] < 126 or center[0] > 1
                or not motion[name]["restored"]):
            raise RuntimeError("Transparência incorreta durante o movimento.")
    # Group-local coverage is sampled after the two pieces are composited.
    variable = {}
    for bg in ("black", "white"):
        label = "field-" + bg
        source = root/(label+".psd")
        source.write_bytes(colored_pair(bg))
        steps = [load(label), save(label), *capture(label)]
        if not all(r["ok"] for r in execute("import-"+bg, steps)):
            raise RuntimeError("Falha ao importar máscara variável.")
        prefix = label+"-"
        poses = execute("test-"+bg, [dict(acao="abrir", arquivo=str(root/(label+".inx"))),
                        *capture(prefix+"again"), *sequence()])
        if not all(r["ok"] for r in poses):
            raise RuntimeError("Falha ao mover peças com máscara variável.")
        initial = frame(root/(label+".rgba"))
        after = frame(root/(prefix+"again.rgba"))
        hidden = frame(root/(prefix+"hidden.rgba"))
        restored = frame(root/(prefix+"0.rgba"))
        yy, xx = h//2, w//2
        samples = [xx-120, xx-40, xx+40, xx+120]
        target = np.array([0, 64, 128, 255])
        levels = initial[yy, samples, 3]
        moved = [frame(root/(prefix+str(dx)+".rgba")) for dx in (32, 64, 96, 128)]
        outside = int(moved[-1][yy,xx+230,3])
        variable[bg] = dict(levels=levels.tolist(), outside=outside,
                            hidden_blue=hidden[yy,samples,2].tolist(),
                            reopened=bool(np.array_equal(initial, after)),
                            restored=bool(np.array_equal(initial, restored)))
        print("field-check", bg, variable[bg], flush=True)
        if (not variable[bg]["reopened"] or not variable[bg]["restored"]
                or any(np.max(np.abs(image[yy,samples,3]-target)) > 2
                       for image in [initial, hidden, *moved])
                or np.max(np.abs(hidden[yy,samples,2]-target)) > 2
                or abs(outside - (128 if bg == "white" else 0)) > 2
                or initial[yy,samples[-1],0] < 125 or moved[-1][yy,samples[-1],0] > 1):
            raise RuntimeError("Cobertura variável incorreta durante movimento.")
    # Both masks fully cover the two initial pieces. The outside fill must
    # not tint the silhouette while no part extends beyond the field.
    black = frame(root/"field-black.rgba")
    white = frame(root/"field-white.rgba")
    delta = np.abs(black-white).max(axis=2)
    edges = dict(max_delta=int(delta.max()), over_four=int(np.count_nonzero(delta > 4)))
    print("field-edges", edges, flush=True)
    if edges["over_four"]:
        raise RuntimeError("Fundo externo contaminou o limite da máscara.")
    # Compare against a baked layer away from filtered transitions. Use
    # the opaque blue base as the common footprint even after moving Red.
    footprint = np.abs(frame(root/"colored-opacity.rgba")[:, :, 3] - 128) <= 1
    offsets = {}
    for bg in ("black", "white"):
        baked, label = "baked-"+bg, "offset-"+bg
        for name in (baked, label):
            (root/(name+".psd")).write_bytes(colored_pair(name))
        steps = [load(baked), *capture(baked), load(label), save(label), *capture(label)]
        if not all(r["ok"] for r in execute("offset-import-"+bg, steps)):
            raise RuntimeError("Falha ao importar máscara deslocada.")
        prefix = label+"-"
        poses = execute("offset-motion-"+bg, [dict(acao="abrir", arquivo=str(root/(label+".inx"))),
                        *capture(prefix+"again"), *sequence()])
        if not all(r["ok"] for r in poses):
            raise RuntimeError("Falha na sequência com máscara deslocada.")
        initial = frame(root/(label+".rgba"))
        if any(not np.array_equal(initial, frame(root/(prefix+n+".rgba"))) for n in ("again", "0")):
            raise RuntimeError("A máscara deslocada mudou ao reabrir ou restaurar a pose.")
        target = frame(root/(baked+".rgba"))[:, :, 3]
        region, counts = offset_region(target, footprint, 255 if bg == "white" else 0)
        errors = {}
        for pose in ("again", "32", "64", "96", "128", "hidden"):
            image = frame(root/(prefix+pose+".rgba"))
            errors[pose] = int(np.max(np.abs(image[:, :, 3][region] - target[region])))
        offsets[bg] = dict(samples=counts, max_delta=errors, reopened=True, restored=True)
        print("offset-check", bg, offsets[bg], flush=True)
        if max(errors.values()) > 2:
            raise RuntimeError("A cobertura deslocada divergiu da referência.")
    suffixes = ("", "-again", "-32", "-64", "-96", "-128", "-hidden", "-0")
    paired = {}
    for bg in ("black", "white", "bb", "ww", "bw", "wb", "empty"):
        label = ("paired-" if bg in ("black", "white") else "pair-") + bg
        reference_bg = "white" if bg in ("white", "ww") else "black"
        (root/(label+".psd")).write_bytes(colored_pair(label))
        steps = [load(label), save(label), *capture(label)]
        if not all(r["ok"] for r in execute("pair-import-"+bg, steps)):
            raise RuntimeError("Falha ao importar duas máscaras de grupo.")
        nodes = read(label)
        if not {"/Outer", "/Outer/Group", "/Outer/Group/Blue", "/Outer/Group/Red"} <= set(nodes):
            raise RuntimeError("A composição perdeu a hierarquia do PSD.")
        prefix = label+"-"
        poses = execute("pair-motion-"+bg, [dict(acao="abrir", arquivo=str(root/(label+".inx"))),
                        *capture(prefix+"again"), *sequence()])
        if not all(r["ok"] for r in poses):
            raise RuntimeError("Falha ao animar peças no subgrupo.")
        for suffix in suffixes:
            actual = root/(label+suffix+".rgba")
            if bg == "empty":
                if np.any(frame(actual)[:, :, 3]):
                    raise RuntimeError("Máscaras sem interseção deixaram pixels visíveis.")
                continue
            expected_frame = root/("offset-"+reference_bg+suffix+".rgba")
            if actual.read_bytes() != expected_frame.read_bytes():
                raise RuntimeError(f"Duas máscaras divergiram da referência em {label}{suffix}.")
        paired[bg] = dict(exact_frames=len(suffixes), hierarchy=True)
        print("paired-check", bg, paired[bg], flush=True)
    siblings = {}
    for bg in ("black", "white"):
        for layout in ("baseline", "siblings"):
            label = layout+"-"+bg
            (root/(label+".psd")).write_bytes(colored_pair(label))
            if not all(r["ok"] for r in execute("import-"+label, [load(label), save(label), *capture(label)])):
                raise RuntimeError("Falha ao importar peças irmãs.")
            prefix = label+"-"
            poses = execute("motion-"+label, [dict(acao="abrir", arquivo=str(root/(label+".inx"))),
                            *capture(prefix+"again"), *sequence()])
            if not all(r["ok"] for r in poses):
                raise RuntimeError("Falha ao mover a peça no grupo compartilhado.")
        nodes = read("siblings-"+bg)
        if not {"/Group/Back/Blue", "/Group/Green", "/Group/Front/Red"} <= set(nodes):
            raise RuntimeError("A estrutura de pastas mudou.")
        for suffix in suffixes:
            actual = root/("siblings-"+bg+suffix+".rgba")
            reference = root/("baseline-"+bg+suffix+".rgba")
            if not np.array_equal(frame(actual)[:, :, 3][footprint],
                                  frame(root/("offset-"+bg+suffix+".rgba"))[:, :, 3][footprint]):
                raise RuntimeError(f"Alfa do grupo divergente em {bg}{suffix}.")
            if actual.read_bytes() != reference.read_bytes():
                raise RuntimeError(f"Composição de subgrupos divergente em {bg}{suffix}.")
        initial = frame(root/("siblings-"+bg+".rgba"))
        hidden = frame(root/("siblings-"+bg+"-hidden.rgba"))
        if (not np.array_equal(initial, frame(root/("siblings-"+bg+"-0.rgba")))
                or not np.array_equal(initial, frame(root/("siblings-"+bg+"-again.rgba")))
                or not np.any(initial[:,:,0] > 90) or np.any(hidden[:,:,0] > 1)
                or not np.any((hidden[:,:,1] > 90) & (hidden[:,:,2] > 90))):
            raise RuntimeError("Cores ou restauração incorretas entre subgrupos.")
        siblings[bg] = dict(exact_frames=len(suffixes), hierarchy=True, restored=True)
        print("siblings-check", bg, siblings[bg], flush=True)
    def check_independent(case):
        (root/(case+".psd")).write_bytes(colored_pair(case))
        steps = [load(case), save(case), *capture(case)]
        if not all(r["ok"] for r in execute(case+"-import", steps)):
            raise RuntimeError("Falha na importação de grupos independentes.")
        nodes = read(case)
        if case.startswith("deep-"):
            for group, moving, lower in (("Back", "Blue", "Yellow"), ("Group", "Red", "Green")):
                base = "/Outer/" + group
                required = {base+"/Front/"+moving, base+"/Front/Detail/"+lower, base+"/Máscara PSD"}
                if not required <= set(nodes):
                    raise RuntimeError(f"Hierarquia ou máscara ausente em {case}: {required-set(nodes)}")
        elif not {"/Outer/Back/Blue", "/Outer/Group/Red"} <= set(nodes):
            raise RuntimeError("Subgrupos independentes perdidos.")
        steps = [dict(acao="abrir", arquivo=str(root/(case+".inx"))), *capture(case+"-again")]
        changes = [("front", False, 64, True), ("hidden", False, 0, False),
                   ("back", True, 64, True), ("reset", True, 0, True), ("both", False, 0, True)]
        for label, back, dx, visible in changes:
            steps += [dict(acao="pose_grupo_psd", x=dx, visivel=visible, fundo=back),
                      dict(acao="esperar", quadros=5),
                      dict(acao="capturar", arquivo=str(root/(case+"-"+label+".rgba")))]
        poses = execute(case+"-motion", steps)
        if not all(r["ok"] for r in poses):
            raise RuntimeError("Falha ao mover subgrupos independentes.")
        original = frame(root/(case+".rgba"))
        for label in ("again", "both"):
            if not np.array_equal(original, frame(root/(case+"-"+label+".rgba"))):
                raise RuntimeError("Divergência ao reabrir ou restaurar os subgrupos.")
        if case == "deep-nested-stack":
            for group in ("Back", "Group"):
                base = "/Outer/"+group+"/Backdrop"
                required = {base+"/Sibling", base+"/Colors/Mid", base+"/Colors/Near"}
                if not required <= set(nodes):
                    raise RuntimeError(f"Hierarquia de fundo perdida: {required-set(nodes)}")
            suffixes = ("", "-again", "-front", "-hidden", "-back", "-reset", "-both")
            for suffix in suffixes:
                if (root/(case+suffix+".rgba")).read_bytes() != (root/("deep-stack"+suffix+".rgba")).read_bytes():
                    raise RuntimeError(f"Ordem de fundo divergente em {suffix}.")
            print("nested-stack-check", len(suffixes), "exact", flush=True)
            return len(suffixes)
        if case in ("deep-sibling", "deep-stack", "deep-faded-back", "deep-masked-back"):
            for name in ("Back", "Group"):
                base = "/Outer/"+name
                if not {base+"/Sibling", base+"/Front/Máscara PSD"} <= set(nodes):
                    raise RuntimeError("Fundo independente ou máscara interna ausente.")
            # Sample opposite sides where only one subgroup contributes.
            # Green behind half-strength blue/red, then the outer 128 fade.
            blue, red = [0,64,64,128], [64,64,0,128]
            green, yellow = [0,128,0,128], [64,128,0,128]
            if case == "deep-stack":
                for name in ("Back", "Group"):
                    base = "/Outer/"+name
                    if not {base+"/Near", base+"/Mid"} <= set(nodes):
                        raise RuntimeError("Camadas de fundo perdidas ao salvar.")
                # Independent source-over reference in PSD order.
                def expected(piece):
                    bg = np.array([0., 255., 0.])
                    for color, alpha in [([0,0,255],128), ([255,0,0],64), (piece,128)]:
                        bg = bg*(1-alpha/255) + np.array(color)*(alpha/255)
                    return [*np.rint(bg*128/255).astype(int), 128]
                blue, red, green, yellow = map(expected, ([0,0,255], [255,0,0], [0,255,0], [255,255,0]))
            if case in ("deep-faded-back", "deep-masked-back"):
                for name in ("Back", "Group"):
                    base = "/Outer/"+name+"/Nested"
                    if not {base+"/Second", base+"/Third"} <= set(nodes):
                        raise RuntimeError("Camadas da pasta de fundo ausentes.")
                # Reference: compose red over blue FIRST, fade the result
                # once over green, then apply the moving piece and outer fade.
                def expected_back(piece, right):
                    masked = case == "deep-masked-back"
                    group = np.array([128,0,127] if masked else [255,0,0], dtype=float)
                    fade = (128/255) * ((192/255 if right else 0) if masked else 1)
                    bg = group*fade + np.array([0,255,0])*(1-fade)
                    result = np.array(piece)*(128/255) + bg*(127/255)
                    return [*np.rint(result*128/255).astype(int), 128]
                blue = expected_back([0,0,255], False)
                yellow = expected_back([255,255,0], False)
                red = expected_back([255,0,0], True)
                green = expected_back([0,255,0], True)
            errors = []
            for label, left, right in [("", blue, red), ("-again", blue, red),
                    ("-front", blue, red), ("-hidden", blue, green),
                    ("-back", yellow, green), ("-reset", blue, green), ("-both", blue, red)]:
                img = frame(root/(case+label+".rgba"))
                samples = img[h//2, [w//2-120,w//2+120]]
                print("behind-check", case, label, samples.tolist(), flush=True)
                errors.append(int(np.max(np.abs(samples-[left,right]))))
            if max(errors) > 2:
                raise RuntimeError("Fundo independente alterado pela opacidade da pasta.")
            return errors
        if case == "deep-above":
            for group in ("Back", "Group"):
                base = "/Outer/"+group
                if not {base+"/Sibling", base+"/Front/Máscara PSD"} <= set(nodes):
                    raise RuntimeError("Camada independente ou opacidade interna ausente.")
            errors = []
            for suffix in ("", "-again", "-front", "-hidden", "-back", "-reset", "-both"):
                img = frame(root/(case+suffix+".rgba"))
                ref = frame(root/("deep-multi"+suffix+".rgba"))
                # The opaque foreground stripe replaces both subgroups at
                # the center row. Away from it only the moving pieces remain.
                for x in (w//2-120, w//2+120):
                    if np.max(np.abs(img[h//2,x]-[128,0,128,128])) > 2:
                        raise RuntimeError(f"Opacidade vazou para a camada independente em {suffix}.")
                rows = [h//2-100, h//2+100]
                errors.append(int(np.max(np.abs(img[rows]-ref[rows]))))
            print("sibling-fade-check", errors, flush=True)
            if max(errors) > 2:
                raise RuntimeError("Opacidade interna divergente durante o movimento.")
            return errors
        if case == "multi":
            # Verify that the reference actually attenuates the group and
            # that moving each covering piece exposes a different color.
            full = frame(root/"soft-conflict.rgba")
            if np.count_nonzero(full[:,:,3] > original[:,:,3]+20) < 100:
                raise RuntimeError("Opacidade do grupo sem efeito visível.")
            for a, b in (("again", "front"), ("hidden", "back")):
                left = frame(root/(case+"-"+a+".rgba"))
                right = frame(root/(case+"-"+b+".rgba"))
                if np.count_nonzero(np.any(left != right, axis=2)) < 100:
                    raise RuntimeError("Movimento do grupo sem efeito visível.")
            return
        if case == "attenuated":
            # Hiding Red must reveal a dimmer Green piece.
            dim = frame(root/"attenuated-hidden.rgba")
            full = frame(root/"soft-conflict-hidden.rgba")
            if np.count_nonzero(full[:,:,1] > dim[:,:,1]+20) < 100:
                raise RuntimeError("Referência de opacidade sem efeito visível.")
            return
        if case.startswith("deep-"):
            reference = case.removeprefix("deep-")
            suffixes = ("", "-again", "-front", "-hidden", "-back", "-reset", "-both")
            for suffix in suffixes:
                if (root/(case+suffix+".rgba")).read_bytes() != (root/(reference+suffix+".rgba")).read_bytes():
                    raise RuntimeError(f"Composição de quatro níveis divergente em {case}{suffix}.")
            print("deep-check", case, len(suffixes), "exact", flush=True)
            return len(suffixes)
        if case in ALIGNED_REFERENCES.values():
            return
        if case in ALIGNED_REFERENCES:
            suffixes = ("", "-again", "-front", "-hidden", "-back", "-reset", "-both")
            for suffix in suffixes:
                actual = root/(case+suffix+".rgba")
                reference = root/(ALIGNED_REFERENCES[case]+suffix+".rgba")
                if actual.read_bytes() != reference.read_bytes():
                    raise RuntimeError(f"Deslocamento de degradê divergente em {suffix}.")
            changed = []
            for left, right in [("again", "front"), ("hidden", "back")]:
                a = frame(root/(case+"-"+left+".rgba"))
                b = frame(root/(case+"-"+right+".rgba"))
                changed.append(int(np.count_nonzero(np.any(a != b, axis=2))))
                if not np.array_equal(a[:,:,3], b[:,:,3]):
                    raise RuntimeError("O degradê deslocado acompanhou a peça.")
            if min(changed) < 100 or not 0 < original[h//2,w//2,3] < 255:
                raise RuntimeError("Movimento ou sobreposição parcial ausente.")
            print("offset-gradient-check", case, len(suffixes), changed, flush=True)
            return dict(exact_frames=len(suffixes), changed_pixels=changed)
        if case in ("soft-overlay", "soft-overlay-offset"):
            if not {"/Band", "/Stripe", "/Outer/Máscara PSD"} <= set(nodes):
                raise RuntimeError("Máscara dinâmica ou camadas superiores ausentes.")
            # Render the foreground separately. Source-over in premultiplied
            # RGBA must match drawing it after the isolated folder's fade.
            top = frame(root/"overlay-only.rgba").astype(np.int32)
            if not all(np.count_nonzero(top[:,:,3] == a) > 100 for a in (96, 255)):
                raise RuntimeError("Referência sem as duas opacidades de primeiro plano.")
            errors = []
            for suffix in ("", "-again", "-front", "-hidden", "-back", "-reset", "-both"):
                base = frame(root/("soft-conflict"+suffix+".rgba")).astype(np.int32)
                target = top + (base * (255-top[:,:,3:4]) + 127)//255
                actual = frame(root/(case+suffix+".rgba"))
                errors.append(int(np.max(np.abs(actual-target))))
                if case == "soft-overlay-offset" and not np.array_equal(
                        actual, frame(root/("soft-overlay"+suffix+".rgba"))):
                    raise RuntimeError(f"Máscaras deslocadas divergentes em {suffix}.")
            print("foreground-check", case, errors, flush=True)
            if max(errors) > 2:
                raise RuntimeError("A máscara alterou a composição em primeiro plano.")
            return errors
        if case == "soft-opacity":
            if "/Outer/Máscara PSD" not in nodes:
                raise RuntimeError("Opacidade final ausente.")
            for suffix in ("", "-again", "-front", "-hidden", "-back", "-reset", "-both"):
                if (root/(case+suffix+".rgba")).read_bytes() != (root/("soft-conflict"+suffix+".rgba")).read_bytes():
                    raise RuntimeError(f"Opacidade e máscara uniforme divergentes em {suffix}.")
            print("uniform-fade-check", "7 exact frames", flush=True)
            return 7
        if case == "overlap-opacity":
            if not {"/Background", "/Outer/Back/Máscara PSD", "/Outer/Group/Máscara PSD"} <= set(nodes):
                raise RuntimeError("Recortes independentes ausentes.")
            # Red over blue at 192 and 96, then a single 128/255 fade over green.
            samples = {}
            for label, expected in [("again", [96,147,12,255]), ("front", [0,207,48,255]),
                                    ("hidden", [0,207,48,255]), ("back", [0,255,0,255]),
                                    ("reset", [0,207,48,255]), ("both", [96,147,12,255])]:
                sample = frame(root/(case+"-"+label+".rgba"))[h//2,w//2-40]
                samples[label] = sample.tolist()
                print("opacity-overlap", label, samples[label], flush=True)
                if np.max(np.abs(sample-expected)) > 2:
                    raise RuntimeError("Opacidade aplicada antes de compor as peças.")
            return samples
        if case in ("soft-base", "soft-conflict", "soft-slope"):
            if case == "soft-base":
                return
            errors = []
            for suffix in ("", "-again", "-front", "-hidden", "-back", "-reset", "-both"):
                img = frame(root/(case+suffix+".rgba"))
                ref = frame(root/("soft-base"+suffix+".rgba"))
                if case == "soft-conflict":
                    # The reference already contains the animated children.
                    # Apply the parent exactly once to all premultiplied channels.
                    target = (ref.astype(np.int32)*128+127)//255
                    errors.append(int(np.max(np.abs(img-target))))
                else:
                    # Independent check of the parent ramp across the overlap.
                    x = w//2 + np.array([-100, -40, 0, 40, 100])
                    alpha = img[h//2,x,3].astype(float)
                    base = ref[h//2,x,3].astype(float)
                    ratios = 255*alpha/np.maximum(1, base)
                    if np.min(base) < 150 or np.any(np.diff(ratios) < 5) or abs(ratios[2]-128) > 3:
                        raise RuntimeError(f"Degradê principal incorreto em {suffix}: {ratios}")
                    errors.append(float(abs(ratios[2]-128)))
            print("fade-check", case, errors, flush=True)
            if max(errors) > 3:
                raise RuntimeError("Composição divergente após a máscara principal.")
            before = frame(root/(case+"-again.rgba"))
            moved = frame(root/(case+"-front.rgba"))
            if not np.any(moved[:,:,1] > before[:,:,1]+10):
                raise RuntimeError("O movimento não revelou a peça verde.")
            return errors
        if case in ("soft-gap", "soft-gap-ref"):
            if not {"/Outer/Back/Máscara PSD", "/Outer/Group/Máscara PSD",
                    "/Background", "/Band", "/Stripe"} <= set(nodes):
                raise RuntimeError("Degradês independentes ou camadas externas ausentes.")
            if case.endswith("-ref"):
                return
            suffixes = ("", "-again", "-front", "-hidden", "-back", "-reset", "-both")
            for suffix in suffixes:
                if (root/(case+suffix+".rgba")).read_bytes() != (root/(case+"-ref"+suffix+".rgba")).read_bytes():
                    raise RuntimeError(f"Sobreposição invisível divergente em {suffix}.")
            changes = []
            for a, b in (("again", "front"), ("hidden", "back")):
                before = frame(root/(case+"-"+a+".rgba"))
                after = frame(root/(case+"-"+b+".rgba"))
                changes.append(int(np.count_nonzero(np.any(before != after, axis=2))))
            if min(changes) < 100:
                raise RuntimeError("Uma das peças móveis não alterou a imagem.")
            print("gap-check", len(suffixes), changes, flush=True)
            return dict(exact_frames=len(suffixes), changed_pixels=changes)
        if case in ("soft", "soft-ref", "soft-shared", "soft-shared-ref"):
            if not {"/Outer/Group/Green", "/Outer/Back/Yellow"} <= set(nodes):
                raise RuntimeError("Subgrupo com degradê perdeu uma peça.")
            if case.endswith("-ref"):
                return
            if case == "soft-shared":
                if "/Background" not in nodes or original[h//2,w//2,3] != 255:
                    raise RuntimeError("O fundo externo perdeu a opacidade.")
                # The opaque green background reveals the fade in RGB.
                levels = np.unique(original[h//2,:,1])
            else:
                levels = np.unique(original[h//2,:,3])
            if len(levels) < 64:
                raise RuntimeError("O degradê foi reduzido a um recorte binário.")
            for suffix in ("", "-again", "-front", "-hidden", "-back", "-reset", "-both"):
                img = frame(root/(case+suffix+".rgba"))
                ref = frame(root/(case+"-ref"+suffix+".rgba"))
                if not np.array_equal(img, ref):
                    raise RuntimeError(f"Degradê divergente em {suffix}.")
            front = frame(root/(case+"-front.rgba"))
            back = frame(root/(case+"-back.rgba"))
            if (not np.any(front[:,:,1] > original[:,:,1]+20)
                    or not np.any(back[:,:,0] > 100)):
                raise RuntimeError("Movimento não revelou as peças de baixo.")
            print("soft-check", case, len(levels), "levels, 7 exact frames", flush=True)
            return dict(levels=len(levels), exact_frames=7)
        if case in ("middle", "middle-ref", "middle-edge", "middle-edge-ref"):
            if not {"/Background", "/Band", "/Stripe", "/Outer/Group/Máscara PSD",
                    "/Outer/Back/Máscara PSD"} <= set(nodes):
                raise RuntimeError("Recortes dinâmicos ou camadas externas ausentes.")
            if case.endswith("-ref"):
                return
            suffixes = ("", "-again", "-front", "-hidden", "-back", "-reset", "-both")
            for suffix in suffixes:
                if (root/(case+suffix+".rgba")).read_bytes() != (root/(case+"-ref"+suffix+".rgba")).read_bytes():
                    raise RuntimeError(f"Recorte de pasta intermediária divergente em {suffix}.")
            changed = []
            for a, b in (("again", "front"), ("hidden", "back")):
                before = frame(root/(case+"-"+a+".rgba"))
                after = frame(root/(case+"-"+b+".rgba"))
                changed.append(int(np.count_nonzero(np.any(before != after, axis=2))))
                delta = before[:,:,3] != after[:,:,3]
                print("middle-alpha", case, b, int(delta.sum()), flush=True)
                # On a fully opaque background every alpha must remain
                # unchanged. At filtered texture borders a moving piece
                # can cover more of a partially transparent edge texel.
                if case == "middle" and delta.any():
                    raise RuntimeError("O movimento alterou a opacidade do fundo.")
                if case == "middle-edge":
                    alpha = frame(root/"background-only.rgba")[:,:,3]
                    if np.any(delta & ((alpha == 255) | (alpha == 0))):
                        raise RuntimeError("Variação fora da borda filtrada do fundo.")
            if min(changed) < 100 or original[h//2,w//2].tolist() != [0,255,255,255]:
                raise RuntimeError("Movimento ausente ou primeiro plano alterado.")
            print("middle-check", len(suffixes), changed, flush=True)
            return dict(exact_frames=len(suffixes), changed_pixels=changed)
        if case == "rings":
            if not {"/Outer/Group/Green", "/Outer/Back/Yellow"} <= set(nodes):
                raise RuntimeError("Peças inferiores ausentes.")
            # Probe both sides of each ring and the hole. All colored
            # pixels must retain the fade of the parent exactly once.
            red, green = [128,0,0,128], [0,128,0,128]
            blue, yellow = [0,0,128,128], [128,128,0,128]
            samples = {}
            for label, left, middle, right in [
                    ("again", red, blue, red), ("front", green, blue, red),
                    ("hidden", green, blue, green), ("back", green, yellow, green),
                    ("reset", green, blue, green), ("both", red, blue, red)]:
                img = frame(root/(case+"-"+label+".rgba"))
                row = img[h//2, w//2+np.array([-120, -40, 0, 40, 120])]
                expected = np.array([left, middle, [0,0,0,0], blue, right])
                print("rings-check", label, row.tolist(), flush=True)
                if np.max(np.abs(row-expected)) > 2:
                    raise RuntimeError(f"Recorte ou cor divergente em {label}.")
                samples[label] = row.tolist()
            return samples
        if case == "clipped":
            for label in ("again", "front", "hidden", "back", "reset", "both"):
                img = frame(root/(case+"-"+label+".rgba"))
                ref = frame(root/("independent-"+label+".rgba"))
                # Compare the interiors separately from the filtered boundaries.
                row = h//2
                inside = [w//2-40, w//2+40]
                outside = [w//2-120, w//2+120]
                if (np.max(np.abs(img[row,inside]-ref[row,inside])) > 2
                        or np.any(img[row,outside,3] > 1)):
                    raise RuntimeError(f"Recorte externo incorreto em {label}.")
        # Premultiplied source-over: 192 + (1 - 192/255) * 96 = 216.
        samples = {}
        expected = [("again", [216, 96]), ("front", [96, 96]),
                    ("hidden", [96, 0]), ("back", [0, 0]), ("reset", [96, 0])]
        if case == "overlapping":
            expected = [("again", [108, 96]), ("front", [48, 96]),
                        ("hidden", [48, 0]), ("back", [0, 0]), ("reset", [48, 0])]
        if case == "separate":
            expected = [("again", [32, 16]), ("front", [32, 16]),
                        ("hidden", [32, 0]), ("back", [0, 0]), ("reset", [32, 0])]
        for label, expected_alpha in expected:
            img = frame(root/(case+"-"+label+".rgba"))
            if case == "separate" and np.any(img[h//2, [w//2-120, w//2, w//2+120], 3] > 1):
                raise RuntimeError("A máscara vazou no intervalo ou fora da pasta.")
            if case == "overlapping":
                if np.any(img[h//2, [w//2-120, w//2+120], 3] > 1):
                    raise RuntimeError("Vazamento fora da pasta principal.")
                if label == "front" and not (img[h//2,w//2-40,2] >= 46 and img[h//2,w//2-40,0] <= 1):
                    raise RuntimeError("A peça azul não recuperou sua cor ao ser revelada.")
            samples[label] = img[h//2, [w//2-40, w//2+40], 3].tolist()
            print("independent-check", case, label, samples[label], flush=True)
            if np.max(np.abs(np.array(samples[label])-expected_alpha)) > 2:
                raise RuntimeError("Máscara ou opacidade aplicada fora do próprio grupo.")
        return samples

    independent = check_independent("independent")
    clipped = check_independent("clipped")
    separate = check_independent("separate")
    overlap = check_independent("overlapping")
    rings = check_independent("rings")
    check_independent("soft-ref")
    soft = check_independent("soft")
    check_independent("soft-gap-ref")
    soft["gap"] = check_independent("soft-gap")
    edge = "soft-gap-edge"
    (root/(edge+".psd")).write_bytes(colored_pair(edge))
    if not all(r["ok"] for r in execute(edge+"-import", [load(edge), save(edge)])):
        raise RuntimeError("Falha ao importar o limite semitransparente.")
    boundary = read(edge)
    if (not {"/Outer/Back/Blue", "/Outer/Group/Red"} <= set(boundary)
            or any(key.endswith("/Máscara PSD") for key in boundary)):
        raise RuntimeError("Um vizinho semitransparente permitiu distribuir a máscara.")
    print("gap-edge-check", "fallback", flush=True)
    check_independent("middle-ref")
    soft["middle"] = check_independent("middle")
    (root/"background-only.psd").write_bytes(colored_pair("background-only"))
    steps = [load("background-only"), *capture("background-only")]
    if not all(r["ok"] for r in execute("background-reference", steps)):
        raise RuntimeError("Falha ao obter o fundo isolado.")
    check_independent("middle-edge-ref")
    soft["middle_edge"] = check_independent("middle-edge")
    check_independent("soft-shared-ref")
    soft["shared"] = check_independent("soft-shared")
    check_independent("soft-base")
    soft["fade_errors"] = check_independent("soft-conflict")
    soft["uniform_frames"] = check_independent("soft-opacity")
    soft["opacity_overlap"] = check_independent("overlap-opacity")
    check_independent("attenuated")
    soft["detail_opacity"] = check_independent("deep-attenuated")
    check_independent("multi")
    soft["multi_opacity"] = check_independent("deep-multi")
    soft["sibling_fade"] = check_independent("deep-above")
    soft["behind"] = check_independent("deep-sibling")
    soft["stack"] = check_independent("deep-stack")
    soft["nested_stack"] = check_independent("deep-nested-stack")
    soft["faded_back"] = check_independent("deep-faded-back")
    soft["masked_back"] = check_independent("deep-masked-back")
    soft["deep"] = {name: check_independent("deep-"+name)
                    for name in ("soft-conflict", "soft-opacity", "soft-shared")}
    (root/"overlay-only.psd").write_bytes(colored_pair("overlay-only"))
    steps = [load("overlay-only"), *capture("overlay-only")]
    if not all(r["ok"] for r in execute("overlay-reference", steps)):
        raise RuntimeError("Falha ao importar o primeiro plano de referência.")
    soft["foreground"] = check_independent("soft-overlay")
    soft["foreground_offset"] = check_independent("soft-overlay-offset")
    soft["slope_center_errors"] = check_independent("soft-slope")
    for case, reference in ALIGNED_REFERENCES.items():
        check_independent(reference)
        soft[case.removeprefix("soft-")] = check_independent(case)
    # An unrelated opaque sibling must not be faded by the root mask.
    (root/"soft-external.psd").write_bytes(colored_pair("soft-external"))
    if not all(r["ok"] for r in execute("soft-external-import", [load("soft-external"), *capture("external")])):
        raise RuntimeError("Falha ao importar com camada externa.")
    external = frame(root/"external.rgba")[h//2,w//2].tolist()
    print("external-check", external, flush=True)
    if external[3] != 255 or external[1] < 150:
        raise RuntimeError("Máscara da pasta atingiu o fundo externo.")
    soft["external_center"] = external
    # A partial parent over two overlapping gradients cannot be applied
    # separately. The fallback must see the original, unmodified masks.
    conflict = "soft-shared-conflict"
    (root/(conflict+".psd")).write_bytes(colored_pair(conflict))
    if not all(r["ok"] for r in execute(conflict, [load(conflict), *capture(conflict)])):
        raise RuntimeError("Falha ao importar máscaras deslocadas em conflito.")
    if (root/(conflict+".rgba")).read_bytes() != (root/"external.rgba").read_bytes():
        raise RuntimeError("A sobreposição com fundo externo alterou a composição.")
    soft["shared_conflict_exact"] = True
    print("shared-conflict-check", "exact", flush=True)
    # The partial parent must attenuate the composited result only once.
    (root/"partial.psd").write_bytes(colored_pair("partial"))
    if not all(r["ok"] for r in execute("partial-import", [load("partial"), *capture("partial")])):
        raise RuntimeError("Falha ao importar máscara externa parcial.")
    partial = frame(root/"partial.rgba")[h//2, [w//2-120, w//2-40, w//2+40, w//2+120], 3]
    print("partial-check", partial.tolist(), flush=True)
    if np.max(np.abs(partial - [0, 108, 48, 0])) > 2:
        raise RuntimeError("A máscara parcial alterou a sobreposição.")
    return dict(soft=soft, rings=rings, separate=separate, overlap_alpha=overlap["again"], overlap_motion=overlap, independent=independent, clipped=clipped, partial=partial.tolist(), siblings=siblings, paired=paired, offsets=offsets, edges=edges, variable=variable, motion=motion, paths=sorted(expected), textures=3, inherited_visibility=True,
                nested_overlap=True, reference_exact=True, reopen_exact=True,
                colored_overlap=metrics, opacity_matches_mask=True, colored_reopen_exact=True)
