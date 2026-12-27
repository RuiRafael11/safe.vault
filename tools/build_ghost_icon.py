"""Package the Cofre Local artwork as a multi-resolution Windows icon."""
from pathlib import Path
from PIL import Image

brand = Path(__file__).resolve().parents[1] / "assets" / "brand"
sizes = [(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
with Image.open(brand / "cofre-ghost.png") as image:
    image.save(brand / "cofre-ghost.ico", format="ICO", sizes=sizes)
with Image.open(brand / "cofre-ghost.ico") as icon:
    assert icon.ico.sizes() == set(sizes)
    for size in sizes:
        frame = icon.ico.getimage(size)
        assert frame.mode == "RGBA" and frame.getpixel((0, 0))[3] < 10
