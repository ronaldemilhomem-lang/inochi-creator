"""Access the native PhotoshopAPI library through its Python bindings."""

import json
from pathlib import Path
import sys

import numpy as np
import photoshopapi as api
from embedded_preview import publish


def write(source, target):
    width, height = source["width"], source["height"]
    doc = api.LayeredFile_8bit(api.enum.ColorMode.rgb, width, height)
    for layer in source["layers"]:
        layer_width, layer_height = layer["width"], layer["height"]
        pixels = np.frombuffer(bytes.fromhex(layer["rgba"]), dtype=np.uint8)
        channels = np.ascontiguousarray(pixels.reshape(layer_height, layer_width, 4)
                                         .transpose(2, 0, 1))
        image = api.ImageLayer_8bit(
            channels, layer["name"], width=layer_width, height=layer_height,
            opacity=layer["opacity"] / 255, is_visible=layer["visible"],
            compression=api.enum.Compression.rle,
        )
        # PhotoshopAPI 0.9.1 drops half-pixels through constructor positions.
        # The center setters preserve them for odd sizes on either axis.
        image.center_x = layer["left"] + layer_width / 2
        image.center_y = layer["top"] + layer_height / 2
        doc.add_layer(image)
    publish(source, target, doc.write)


def read(source):
    doc = api.LayeredFile_8bit.read(source)
    layers = []
    for layer in doc.layers:
        if not isinstance(layer, api.ImageLayer_8bit):
            raise ValueError("Esperada camada raster plana.")
        channels = layer.get_image_data()
        alpha = channels.get(-1, np.full((layer.height, layer.width), 255, np.uint8))
        rgba = np.stack([channels[0], channels[1], channels[2], alpha], axis=-1)
        layers.append({
            "name": layer.name,
            "left": round(layer.center_x - layer.width / 2),
            "top": round(layer.center_y - layer.height / 2),
            "width": layer.width, "height": layer.height,
            "opacity": round(layer.opacity * 255), "visible": layer.is_visible,
            "rgba": rgba.tobytes().hex(),
        })
    return {"width": doc.width, "height": doc.height, "layers": layers}


if __name__ == "__main__":
    command, source, target = sys.argv[1:]
    source, target = Path(source), Path(target)
    if command == "write":
        write(json.loads(source.read_text(encoding="utf-8")), target)
    elif command == "read":
        target.write_text(json.dumps(read(source), ensure_ascii=False), encoding="utf-8")
    else:
        raise ValueError("Use read ou write.")
