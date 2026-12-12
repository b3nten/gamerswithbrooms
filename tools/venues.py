"""Make small, indexed gallery backgrounds from the native valley captures."""

from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

root = Path(__file__).resolve().parents[1]
out = root / "assets/venues"
out.mkdir(exist_ok=True)

# Fade into navy behind the live map name. The same thumbnail is reused
# in the small preview on the lobby form, without baking text into either.
size = (400, 256)
fade = Image.new("L", (1, size[1]))
for y in range(size[1]):
    t = min(1, max(0, (y / size[1] - 0.52) / 0.47))
    fade.putpixel((0, y), round(229 * t * t * (3 - 2 * t)))
mask = fade.resize(size)
for venue in ("lake", "mars", "nyc", "desert", "kyoto", "alps", "rome", "atlantis", "eclipse"):
    capture = "valley.jpg" if venue == "lake" else f"{venue}-valley.jpg"
    with Image.open(root / "previews" / capture) as image:
        tile = ImageOps.fit(image.convert("RGB"), size, Image.Resampling.LANCZOS)
        tile = tile.filter(ImageFilter.UnsharpMask(1.05, 74, 3))
        tile.paste((6, 16, 35), mask=mask)
        tile.quantize(256).save(out / f"{venue}.png", optimize=True)
