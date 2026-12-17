"""Read P17 fixtures in a GIMP 3 batch subprocess on the current DISPLAY."""

import json
import os
from pathlib import Path
import subprocess
import sys


def read_fixture():
    from gi.repository import Gegl, Gio, Gimp

    source = Gio.File.new_for_path(os.environ["P17_GIMP_INPUT"])
    image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, source)
    if image is None:
        raise ValueError("O GIMP não abriu o PSD.")
    def snapshot(layer):
        item = dict(name=layer.get_name(), opacity=round(layer.get_opacity() * 255 / 100),
                    visible=layer.get_visible(), mode=layer.get_mode().value_nick,
                    blend_space=layer.get_blend_space().value_nick,
                    composite_space=layer.get_composite_space().value_nick)
        if layer.is_group():
            item["children"] = [snapshot(child) for child in layer.get_children()]
        else:
            _, left, top = layer.get_offsets()
            width, height = layer.get_width(), layer.get_height()
            rect = Gegl.Rectangle.new(0, 0, width, height)
            pixels = layer.get_buffer().get(rect, 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
            item.update(left=left, top=top, width=width, height=height, rgba=bytes(pixels).hex())
        mask = layer.get_mask()
        if mask is not None:
            width, height = mask.get_width(), mask.get_height()
            rect = Gegl.Rectangle.new(0, 0, width, height)
            gray = mask.get_buffer().get(rect, 1.0, "Y u8", Gegl.AbyssPolicy.NONE)
            item["mask"] = dict(width=width, height=height, enabled=layer.get_apply_mask(),
                                gray=bytes(gray).hex())
        return item

    layers = [snapshot(layer) for layer in image.get_layers()]
    width, height = image.get_width(), image.get_height()
    # Sample GIMP's projection, without flattening or changing the PSD.
    rendered = Gimp.Layer.new_from_visible(image, image, "P17")
    if rendered is None or (rendered.get_width(), rendered.get_height()) != (width, height):
        raise ValueError("Projeção do GIMP ausente ou com dimensões divergentes.")
    rect = Gegl.Rectangle.new(0, 0, width, height)
    pixels = rendered.get_buffer().get(rect, 1.0, "R'G'B'A u8", Gegl.AbyssPolicy.NONE)
    doc = dict(width=width, height=height, layers=layers, projection=bytes(pixels).hex())
    Path(os.environ["P17_GIMP_OUTPUT"]).write_text(
        json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    image.delete()


if __name__ == "__main__":
    if os.environ.get("P17_GIMP_BATCH") == "1":
        read_fixture()
    else:
        command, source, target = sys.argv[1:]
        if command != "read":
            raise ValueError("Use read.")
        target = Path(target).resolve()
        env = dict(os.environ, P17_GIMP_BATCH="1", P17_GIMP_INPUT=str(Path(source).resolve()),
                   P17_GIMP_OUTPUT=str(target), P17_GIMP_SCRIPT=str(Path(__file__).resolve()))
        target.unlink(missing_ok=True)
        subprocess.run(
            ["gimp", "-n", "-i", "-d", "-f", "--batch-interpreter=python-fu-eval",
             "-b", "import os, runpy; runpy.run_path(os.environ['P17_GIMP_SCRIPT'], run_name='__main__')", "--quit"],
            check=True, timeout=50, env=env,
        )
        if not target.is_file():
            raise ValueError("O GIMP não produziu o relatório.")
