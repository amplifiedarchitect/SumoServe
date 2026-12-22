# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see ../../LICENSE.md).
"""The installers' pictures: Sumo's setup from Sumo's logo master, SumoServe's own setup
from SumoServe's mark, the running sumo, into installer-art/serve/:
    sumo-setup.ico                      the setup file, its uninstaller and the Apps list (16-256 px)
    wizard-small.png / wizard-large.png the wizard's pictures (Inno Setup sizes, clear ground: the page shows through)
into build/installer-art/ (gitignored). SumoServe's own icons stay with the app (sumorun/assets/make_icons.py).
Usage: python3 make_art.py [LOGO.png] [OUT_DIR]
"""
import os
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assets"))
from make_icons import square  # noqa: E402  (the same framing as SumoServe's pictures)

REPO = Path(__file__).resolve().parents[2]
LOGO = Path(os.environ.get("SUMO_LOGO") or REPO.parent / "sumo/browser/packages/browser/sumo/rename/assets/sumo-logo-1024.png")
OUT = REPO / "build" / "installer-art"
SERVE_LOGO = REPO / "sumorun" / "assets" / "logo-source.png"      # SumoServe's mark, the running sumo


def on_clear(img: Image.Image, w: int, h: int, scale: float) -> Image.Image:
    """The picture centered on a transparent w x h ground."""
    bg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    s = min(w, h) * scale / max(img.size)
    pic = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
    bg.alpha_composite(pic, ((w - pic.width) // 2, (h - pic.height) // 2))
    return bg


def main(src: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    sq = square(Image.open(src).convert("RGBA"))
    sq.resize((256, 256), Image.LANCZOS).save(out / "sumo-setup.ico", sizes=[
        (16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)])
    for old in ("wizard-small.bmp", "wizard-large.bmp"):          # stale .bmp pictures left in the folder by older runs
        (out / old).unlink(missing_ok=True)
    on_clear(sq, 55, 58, 0.95).save(out / "wizard-small.png")
    on_clear(sq, 164, 314, 0.8).save(out / "wizard-large.png")
    print("installer art:", ", ".join(sorted(p.name for p in out.iterdir())), "->", out)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else OUT)
    else:
        main(LOGO, OUT)                       # Sumo's setup: Sumo's logo
        main(SERVE_LOGO, OUT / "serve")       # SumoServe's own setup: the running sumo
