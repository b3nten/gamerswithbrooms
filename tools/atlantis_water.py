"""Bake an HDR water shader's relief, beam, ripple and caustic masks into one PNG."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

root = Path(__file__).resolve().parents[1] / "assets" / "atlantis"
root.mkdir(exist_ok=True)
rng = np.random.default_rng(681)
r = rng.uniform
w, h = 2048, 768


def periodic(width, height, count, rows):
    """Bicubic wrap in both axes."""
    a = np.pad(rng.normal(size=(rows, count)).astype("f"), 2, mode="wrap")
    return np.asarray(
        Image.fromarray(a).resize(
            (width, height), Image.Resampling.BICUBIC, box=(2, 2, count + 2, rows + 2)
        )
    )


def gray(a):
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def reef():
    # Shallow continental shelf behind five ridges of seamounts.
    x = np.arange(w) / w
    y = np.arange(h)[:, None] / h
    sky = np.ones((h, w)) * 255
    detail = sum(periodic(w, h, 24 * 2**k, 9 * 2**k) * 0.68**k for k in range(6))
    for j in range(5):
        ridge = (
            0.415
            + j * 0.076
            + sum(periodic(w, 1, 7 * 2**k, 1) * (0.081 * 0.48**k) for k in range(9))
        )
        ridge -= 0.056 * np.sin(x * 4 * np.pi) ** 2
        if j == 0:
            # Preserve the luminous open channel visible down the sheet.
            ridge += 0.08 * np.cos(x * 4 * np.pi) ** 10
        silhouette = Image.new("L", (w, h))
        pen = ImageDraw.Draw(silhouette)
        for _ in range(370):
            xx = int(r(2, w - 2))
            yy = ridge[0, xx] * h + 3
            size = r(2, 20)
            if j < 3 and size > 18:
                # Scattered shoals of narrow limestone spires.
                for k in range(3):
                    tx = xx + r(-9, 9)
                    top = yy - size * r(1, 3)
                    width = r(1, 6)
                    pen.polygon(
                        [
                            (tx - width - 3, yy + 22),
                            (tx - width, top + 5),
                            (tx, top),
                            (tx + width, top + 2),
                            (tx + width + 3, yy + 19),
                        ],
                        fill=255,
                    )
            else:
                for k in range(4):
                    xx += r(-2, 2)
                    neck = yy - r(0, size)
                    pen.line([(xx, yy), (xx + 2, neck)], fill=255, width=1)
                    for _ in range(4):
                        pen.line(
                            [(xx + 1, r(neck, yy)), (xx + r(-5, 4), neck + r(-3, 3))],
                            fill=255,
                        )
        shape = np.maximum(np.asarray(silhouette) / 255, y > ridge)
        # Project striations down each reef wall. Exposed shelves catch
        # filtered light, while the foot of each wall disappears in haze.
        flutes = np.roll(detail, 80 * j, axis=1)
        rim = np.exp(-np.maximum(0, y - ridge) * 23)
        ledge = np.tanh(flutes + 0.35 * detail)
        shade = 160 - 29 * j + 5 * detail + rim * (26 + 27 * ledge)
        sky = np.where(shape > 0, np.minimum(sky, shade), sky)
    # Keep clear water around the surface and increase absorption at depth.
    sky *= 1 - np.clip((y - 0.12) * 0.46, 0, 0.21)
    # Distant schools break the broad shafts into ribbons.
    fish = gray(sky)
    pen = ImageDraw.Draw(fish)
    for _ in range(15):
        xx, yy = r(0, w), r(110, 325)
        for _ in range(int(r(18, 100))):
            delta = rng.normal() * 23
            xy = (xx + delta, yy + 0.23 * delta + rng.normal() * 6)
            pen.ellipse(
                (*xy, xy[0] + r(1, 3), xy[1] + r(0.2, 1)), fill=int(r(130, 213))
            )
    return fish.filter(ImageFilter.GaussianBlur(0.61))


def rays():
    # Radial transmission seen through the surface, blurred more at depth.
    base = sum(periodic(w, h, 26 * 2**k, 2) * 0.72**k for k in range(7))
    bands = np.maximum(base + 0.75, 0) ** 2
    direct = gray(255 * (1 - np.exp(-0.225 * bands)))
    shafts = direct.filter(ImageFilter.GaussianBlur(0.64))
    scattered = direct.filter(ImageFilter.GaussianBlur(6))
    depth = np.arange(h)[:, None] / h
    mix = np.clip(0.07 + 1.44 * depth**2, 0, 0.92)
    return gray(np.asarray(shafts) * (1 - mix) + np.asarray(scattered) * mix)


def ripples():
    # Refract a dense grid of rays by a multi-scale water surface. Count the
    # rays landing in each texel of the receiving plane to resolve fold caustics.
    size = h * 3
    wave = sum(periodic(size, size, 12 * 2**k, 14 * 2**k) * 0.26**k for k in range(4))
    gx = np.roll(wave, 1, axis=1) - np.roll(wave, -1, axis=1)
    gy = np.roll(wave, 1, axis=0) - np.roll(wave, -1, axis=0)
    x = ((np.arange(size) + gx * 1250) / 3).astype(int) % h
    y = ((np.arange(size)[:, None] + gy * 1250) / 3).astype(int) % h
    counts = np.bincount((y * h + x).ravel(), minlength=h * h).reshape(h, h)
    density = gray(counts * 5).filter(ImageFilter.GaussianBlur(1.45))
    # Bias glints toward the narrow crests of the capillary waves. Broad
    # troughs stay dark enough to see detail against the refracted sun.
    capillary = periodic(size, size, 85, 92)
    glint = np.exp(-((capillary + 30 * gx + 13 * gy) / 0.28) ** 2)
    shimmer = gray(
        96 + gx * 1300 + gy * 920 + 43 * capillary + 91 * glint
    ).resize((h, h), Image.Resampling.LANCZOS)

    def pad(tile):
        channel = Image.new("L", (w, h))
        channel.paste(tile)
        # Supply the bilinear footprint beyond the right edge of the tile.
        channel.paste(tile.crop((0, 0, 4, h)), (h, 0))
        return channel

    return pad(shimmer), pad(density)


backdrop = reef()
beams = rays()
surface, caustics = ripples()
# Within one code value of the source. Leave the slow depth gradient and
# projected caustics untouched while reducing entropy in the moving layers.
steps = [3 * round(i / 3) for i in range(256)]
Image.merge(
    "RGBA", (backdrop, beams.point(steps), surface.point(steps), caustics)
).save(root / "district.png")
