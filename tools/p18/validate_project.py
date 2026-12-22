"""Compare ordered PNG frames or embedded PSD composites with decoded exports."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from pilot import BACKGROUND, Clip, encode, run


def validate(paths, ffmpeg="ffmpeg", reader="ffmpeg", ffprobe="ffprobe"):
    if len(paths) < 2:
        raise ValueError("Forneça pelo menos dois quadros em ordem.")
    frames = []
    for path in paths:
        with Image.open(path, formats=("PNG", "PSD")) as image:
            w, h = image.size
            if w % 2 or h % 2 or (frames and image.size != frames[0].size):
                raise ValueError("Use dimensões pares e iguais em todos os quadros.")
            # Keep the in-memory comparison bounded even for large originals.
            if w * h * len(paths) > 20_000_000:
                raise ValueError("Selecione uma amostra de até 20 megapixels no total.")
            frames.append(image.convert("RGBA"))

    clip = Clip(w, h, 10, len(frames))

    def frame_factory(clip, index, flatten):
        sprite = frames[index]
        if not flatten:
            return sprite
        bg = Image.new("RGBA", sprite.size, BACKGROUND)
        return Image.alpha_composite(bg, sprite).convert("RGB")

    with TemporaryDirectory() as directory:
        root = Path(directory)
        palette, gif, mp4 = root / "palette.png", root / "clip.gif", root / "clip.mp4"
        for target in (palette, gif, mp4):
            encode(ffmpeg, None, clip, target, frame_factory=frame_factory,
                   palette=palette if target == gif else None, ffprobe=ffprobe)

        raw = run(reader, "-v", "error", "-nostdin", "-i", str(mp4),
                  "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")
        decoded = np.frombuffer(raw, dtype=np.uint8).reshape(clip.frames, h, w, 3)
        visible = gif_error = mp4_error = 0
        with Image.open(gif) as animation:
            for i, frame in enumerate(frames):
                animation.seek(i)
                actual = np.asarray(animation.convert("RGBA"))
                expected = np.asarray(frame, dtype=np.int16)
                mask = expected[:, :, 3] >= 128
                if not np.array_equal(mask, actual[:, :, 3] >= 128):
                    raise ValueError(f"Transparência divergente no quadro {i + 1}.")
                visible += int(mask.sum())
                gif_error += int(np.abs(expected[mask, :3] - actual[mask, :3]).sum())
                flat = np.asarray(frame_factory(clip, i, True), dtype=np.int16)
                mp4_error += int(np.abs(flat - decoded[i]).sum())

    return dict(width=w, height=h, frames=clip.frames, fps=clip.fps,
                gif_alpha_matches=True, visible_pixels=visible,
                gif_visible_rgb_mae=gif_error / (3 * visible) if visible else None,
                mp4_rgb_mae=mp4_error / decoded.size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--reader", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    print(json.dumps(validate(**vars(parser.parse_args())), indent=2))
