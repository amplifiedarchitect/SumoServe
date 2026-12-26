# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see ../LICENSE.md).
"""SumoServe's icon set from one picture of the wrestler (transparent PNG, any size):
    sumo-run.ico          the app, the Start menu, the desktop and the installer (16-256 px)
    sumo-run.icns         the Mac app
    sumo-run-tray.png     the notification-area icon (64 px; Windows scales it to 16-32)
    sumorun-mark.png      the page's header and overlays (256 px)
    sumorun-icon.png      the page's favicon (64 px)
    wizard-small.bmp / wizard-large.bmp   the installer's pictures (Inno Setup sizes, on the AA ink ground)
Usage: python3 make_icons.py SOURCE.png OUT_DIR
"""
import sys
from pathlib import Path

from PIL import Image

INK = (14, 17, 22)


def square(img: Image.Image, pad: float = 0.04) -> Image.Image:
    """The picture's own outline, centered on a transparent square with a small margin."""
    box = img.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox() or (0, 0, *img.size)
    img = img.crop(box)
    side = int(max(img.size) * (1 + 2 * pad))
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
    return out


def on_ground(img: Image.Image, w: int, h: int, scale: float) -> Image.Image:
    bg = Image.new("RGB", (w, h), INK)
    s = min(w, h) * scale / max(img.size)
    pic = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
    bg.paste(pic, ((w - pic.width) // 2, (h - pic.height) // 2), pic)
    return bg


def main(src: str, out: str) -> None:
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    sq = square(Image.open(src).convert("RGBA"))
    big = sq.resize((256, 256), Image.LANCZOS)
    big.save(out_dir / "sumo-run.ico", sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64),
                                               (128, 128), (256, 256)])
    sq.resize((1024, 1024), Image.LANCZOS).save(out_dir / "sumo-run.icns")
    big.save(out_dir / "sumorun-mark.png")
    sq.resize((64, 64), Image.LANCZOS).save(out_dir / "sumorun-icon.png")
    square(Image.open(src).convert("RGBA"), pad=0.0).resize((64, 64), Image.LANCZOS).save(out_dir / "sumo-run-tray.png")
    on_ground(sq, 55, 58, 0.95).save(out_dir / "wizard-small.bmp")
    on_ground(sq, 164, 314, 0.8).save(out_dir / "wizard-large.bmp")
    print("icons:", ", ".join(sorted(p.name for p in out_dir.iterdir())))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
