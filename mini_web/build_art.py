"""Export the archived scene's exact layers and flag pixels for the browser."""

import importlib.util
import json
from pathlib import Path

from PIL import Image

from mini_desktop.flags import flag_image
from mini_desktop.locale import SUPPORTED
from .server import GOLD, STATIC


def build():
    ref = GOLD / "reference"
    spec = importlib.util.spec_from_file_location("mini05_original_intro", ref / "gui/cyber_intro.py")
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    scene = original.CyberIntro(ref / "assets/splash/cyber_intro.png", (960, 540))
    scene.init_matrix()
    folder = STATIC / "gold"
    folder.mkdir(exist_ok=True)
    scene.background.save(folder / "background.png", optimize=True)
    scene.background.crop((0, 0, 586, 455)).save(folder / "hero.png", optimize=True)
    scene.logo.save(folder / "mark.png", optimize=True)
    for name, mask, color in (("eyes", scene.eye_mask, (160, 255, 0)), ("matrix", scene.matrix_mask, (0, 0, 0))):
        image = Image.new("RGBA", mask.size, (*color, 255))
        image.putalpha(mask)
        image.save(folder / f"{name}.png", optimize=True)
    for code in SUPPORTED:
        if not flag_image(code).save(str(folder / f"{code}.png")):
            raise OSError(f"Cannot export flag {code}")
    model = {"bounds": scene.bounds, "streams": scene.matrix_streams, "line": max(10, round(16 * scene.sy))}
    (folder / "scene.json").write_text(json.dumps(model, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
