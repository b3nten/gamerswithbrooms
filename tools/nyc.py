"""Generate Broadway's indexed glTF mesh and shared texture atlas."""

import itertools
import random
from math import cos, pi, sin, tau
from pathlib import Path

import numpy as np
from mesh_export import export
from nyc_skyline import skyline
from PIL import Image, ImageDraw, ImageFilter, ImageFont

root = Path(__file__).resolve().parents[1] / "assets/nyc"
root.mkdir(exist_ok=True)
random.seed(42)
pick = random.choice
atlas = Image.new("RGB", (2048, 2048))
fonts = Path("/System/Library/Fonts/Supplemental")
bold = "Arial Black.ttf" if fonts.exists() else "DejaVuSans-Bold.ttf"
serif = "Georgia.ttf" if fonts.exists() else "DejaVuSerif.ttf"


def label(text, rect, ink="white", face=bold):
    x, y, w, h = rect
    font = ImageFont.truetype(str(fonts / face) if fonts.exists() else face, 110)
    mask = Image.new("L", (int(font.getlength(text)) + 32, 180))
    ImageDraw.Draw(mask).text((8, 0), text, font=font, fill=255)
    tile.paste(ink, (x, y, x + w, y + h), mask.crop(mask.getbbox()).resize((w, h), Image.Resampling.LANCZOS))


def save(i, bloom=0):
    img = tile
    if bloom:
        blur = np.array(tile.filter(ImageFilter.GaussianBlur(9)))
        img = Image.fromarray(np.minimum(255, np.array(tile) + bloom * blur).astype("uint8"))
    atlas.paste(img, (i % 4 * 512, i // 4 * 512))


# Office interiors, different curtain walls and prewar masonry.
for i in range(4):
    tile = Image.new("RGB", (512, 512), ["#182038", "#39283b", "#122336", "#26233c"][i])
    d = ImageDraw.Draw(tile)
    if i % 2:
        for y in range(0, 512, 5):
            for x in range(-8, 512, 14):
                u = x + (y % 2) * 7
                d.rectangle((u, y, u + 12, y + 3), pick(["#422c39", "#533542", "#392c3b"]))
    for y in range(0, 512, 64):
        d.rectangle((0, y, 511, y + 3), "#101426")
        d.line((0, y + 4, 511, y + 4), "#667687")
        for x in range(0, 512, 32):
            a, b = x + (6 if i % 2 else 1), y + 9
            glass = pick(
                [
                    "#142035",
                    "#29374d",
                    "#11172a",
                    "#182338",
                    "#1a3851",
                    "#527691",
                    "#a27759",
                    "#ffce91",
                    "#a3c5cb",
                    "#42374c",
                ]
            )
            d.rectangle((a - 1, b - 2, x + 30, y + 52), "#090e1d")
            d.rectangle((a, b, x + 28, y + 49), glass)
            d.polygon([(a, b), (x + 28, b), (x + 24, b + 9), (a + 3, b + 9)], "#ffffff36")
            if random.random() < 0.55:
                d.rectangle((a + 4, b + 3, x + 22, b + 4), "#fceac1")
            for k in range(random.randrange(7)):
                d.line((a, b + k * 3, x + 28, b + k * 3), "#403440")
            for k in range(3):
                u = random.randint(a, x + 24)
                d.rectangle((u, y - random.randrange(14) + 48, u + 4, y + 49), "#131426")
            d.line((x + 17, b, x + 17, y + 50), "#172038", 2)
            d.line((a - 2, y + 53, x + 30, y + 53), "#72737e")
            if i == 2:
                d.line((x, y, x, y + 64), "#71a4b3", 2)
    save(i, 0.12)

# Illustrated dial and license plate.
for i in [6, 10]:
    tile = Image.new("RGB", (512, 512), "#08142c" if i == 6 else "#eff4f6")
    d = ImageDraw.Draw(tile)
    if i == 6:
        # Bronze and verdigris radial enamel inlay for the clock tower.
        for j in range(128):
            t = j * tau / 128
            d.line((256, 256, 256 + 370 * cos(t), 256 + 370 * sin(t)), "#4d4140" if j % 4 else "#e8a553", 2)
        for r, metal in [
            (253, "#401a1c"),
            (247, "#ffe6ac"),
            (241, "#925222"),
            (237, "#080f21"),
            (225, "#2b4748"),
            (221, "#fdb24d"),
            (217, "#161327"),
            (205, "#ffdc8b"),
            (201, "#161325"),
            (144, "#f09932"),
            (141, "#0a2731"),
            (129, "#73532f"),
            (126, "#0b1d23"),
        ]:
            d.ellipse((256 - r, 256 - r, 256 + r, 256 + r), metal)
        for j in range(60):
            t = j * tau / 60
            x, y = sin(t), -cos(t)
            l = 187 if j % 5 else 192
            d.line((256 + x * l, 256 + y * l, 256 + x * 198, 256 + y * 198), "#ffe895", 3 if j % 5 else 8)
            u, v = 256 + x * 233, 256 + y * 233
            d.ellipse((u - 3, v - 3, u + 3, v + 3), "#ffde9e")
            d.line(
                (
                    256 + x * 36,
                    256 + y * 36,
                    256 + x * (122 if j % 5 else 94),
                    256 + y * (122 if j % 5 else 94),
                ),
                "#a37036",
                2,
            )
        for j in range(12):
            t = j * tau / 12
            digits = str(j or 12)
            width = 32 if len(digits) == 2 else 19
            x = round(256 + 165 * sin(t) - width / 2)
            y = round(256 - 165 * cos(t) - 13)
            label(digits, (x, y, width, 26), "#fff2c3", serif)
        # Shader-driven hands and a raised brass pivot sit above this enamel.
        bloom = np.array(tile.filter(ImageFilter.GaussianBlur(10)))
        tile = Image.fromarray(np.clip(np.array(tile) + bloom * [0.72, 0.4, 0.13], 0, 255).astype("uint8"))
    elif i == 10:
        d.rectangle((0, 0, 512, 97), "#123467")
        label("NEW YORK", (88, 22, 336, 58))
        label("4K73-A", (39, 140, 434, 243), "#0d2145")
        label("TAXI", (177, 425, 158, 53), "#162648")
    save(i, 0.22)

for n, word in [(3, "NYC TAXI"), (4, "N E W   Y O R K"), (8, "SUBWAY    N  Q  R"), (10, "WINTER   CLASSIC")]:
    tile = Image.new("RGB", (512, 512), "#0c1620")
    y = n % 4 * 128
    d = ImageDraw.Draw(tile)
    d.rectangle((2, y + 4, 509, y + 123), fill="#ffbb21" if n == 3 else "#0d1522", outline="#cb9a58", width=4)
    label(
        word,
        (28, y + 30, 456, 68),
        "#181719" if n == 3 else "#f5cd8e" if n == 4 else "white",
        serif if n == 4 else bold,
    )
    if n == 10:
        # Both signs share the third column.
        tile.paste(atlas.crop((1024, 1536, 1536, 1664)), (0, 0))
    save(12 + n // 4, 0.16)

# Four architectural facades. Bake stained stone, warm vestibules, fanlights,
# handrails and light pooling beneath the soffits into the facade atlas.
district = Image.new("RGB", (2048, 2048))
rng = np.random.default_rng(8341)
for style in range(4):
    tile = Image.new("RGB", (2048, 512), "#101522")
    d = ImageDraw.Draw(tile)
    arch = style in (0, 3)
    bronze = "#75573c"
    stone = "#373946" if arch else "#192638"
    for y in range(0, 512, 32):
        for x in range(-64, 2048, 96):
            u = x + (y // 32 % 2) * 48
            d.rectangle((u, y, u + 95, y + 30), stone)
            d.line((u, y, u + 94, y), "#495366")
    for j in range(8):
        x = j * 256 + 128
        tint = [(255, 188, 104), (180, 212, 233), (221, 158, 84), (253, 190, 119)][style]

        def glass(a, b, ink, d=d, x=x, arch=arch):
            if arch:
                d.rounded_rectangle((x - a, b, x + a, 594), radius=a, fill=ink)
            else:
                d.rectangle((x - a, b, x + a, 512), fill=ink)

        for a, b, ink in [
            (106, 32, "#585765"),
            (102, 35, "#242839"),
            (96, 45, "#948165"),
            (91, 49, "#111726"),
            (86, 55, "#594a40"),
        ]:
            glass(a, b, ink)
        intensity = 0.47 if j not in (3, 4) else 0.98
        for k in range(78, 0, -2):
            glass(k, 144 - k, tuple(int(t * intensity * (0.99 - 0.74 * k / 78)) for t in tint))
        for k in range(5):
            u = x - 68 + k * 34
            d.rectangle((u - 11, 156, u + 11, 435), "#282432")
            for y in range(162, 440, 41):
                d.rectangle(
                    (u - 9, y, u + 9, y + 33),
                    tuple(int(t * intensity * rng.uniform(0.52, 0.9)) for t in tint),
                )
        if arch:
            for k in range(11):
                t = k * pi / 10
                d.line((x, 144, x + 81 * cos(t), 144 - 81 * sin(t)), "#332a2b", 5)
            for r in [28, 54, 73]:
                d.arc((x - r, 144 - r, x + r, 144 + r), 180, 360, bronze, 4)
        else:
            for k in range(-3, 4):
                d.rectangle((x + k * 21 - 3, 65, x + k * 21 + 3, 198), "#302d34")
        for y in [142, 225, 278, 430]:
            d.rectangle((x - 86, y, x + 86, y + 6), "#1a1922")
            d.line((x - 86, y, x + 86, y), "#deb375", 2)
        for sign in (-1, 1):
            u = x + sign * 36
            d.rectangle((u - 32, 295, u + 32, 493), "#191c25", outline=bronze, width=4)
            d.rectangle((u - 25, 302, u + 25, 444), tuple(int(t * intensity * 0.61) for t in tint))
            d.line((u - sign * 18, 363, u - sign * 18, 411), "#f2c587", 4)
        d.rectangle((x - 106, 493, x + 106, 500), "#171820")
        d.line((x, 73, x, 178), "#181b22", 4)
        d.ellipse((x - 12, 171, x + 12, 196), "#ffe8ab")
        d.line((x - 17, 180, x + 17, 180), "#d89a51", 3)
    light = np.array(tile.filter(ImageFilter.GaussianBlur(19))).astype("f")
    stone_noise = np.asarray(
        Image.fromarray(rng.normal(0, 3, (128, 512)).astype("f")).resize(
            (2048, 512), Image.Resampling.BICUBIC
        )
    )[:, :, None]
    art = np.asarray(tile) * 0.91 + light * 0.27 + stone_noise
    district.paste(Image.fromarray(art.clip(0, 255).astype("uint8")), (0, style * 512))
district.resize((1024, 1024), Image.Resampling.LANCZOS).save(root / "district.png")

# Reserve the last square above the sign strips for seamless asphalt roughness.
noise_rng = np.random.default_rng(417)


def field(size):
    grid = noise_rng.random((size, size))
    xy = np.arange(512) * size / 512
    index = xy.astype(int)
    t = xy - index
    t = t * t * (3 - 2 * t)
    for _ in range(2):
        grid = (grid[:, index] * (1 - t) + grid[:, (index + 1) % size] * t).T
    return grid


# Periodic water depth and signed slopes share the asphalt tile. The game
# samples this atlas as sRGB, so encode the three data channels accordingly.
height = sum(weight * field(n) for weight, n in [(0.45, 5), (0.24, 11), (0.19, 29), (0.12, 66)])
aggregate = field(512)
puddle = np.clip(0.49 + (height - 0.5) * 2.84 + 0.15 * (aggregate - 0.5), 0, 1)
relief = 0.27 * field(86) + 0.25 * field(256) + 0.44 * aggregate
# Broken tire trails through the water and sparse pitting.
x, y = np.mgrid[:512, :512]
trail = np.sin(y * tau / 512 * 2 + 0.06 * np.sin(x * tau / 512)) ** 16
puddle *= 1 - 0.53 * trail
relief += (aggregate < 0.13) * 0.13 + trail * 0.04
slope_x = np.roll(relief, 1, 1) - np.roll(relief, -1, 1)
slope_z = np.roll(relief, 1, 0) - np.roll(relief, -1, 0)
linear = np.clip(np.stack([puddle, 0.5 + slope_x, 0.5 + slope_z], axis=2), 0, 1)
srgb = np.where(linear < 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055)
tile = Image.fromarray(np.rint(255 * srgb).astype("uint8"))
save(11)
# Fill the unused two-by-two block with the distant city. A limited palette
# keeps the fine window patterns affordable in the shared RGB atlas.
sky = skyline().resize((640, 640), Image.Resampling.LANCZOS)
atlas.paste(sky.quantize(128).convert("RGB"), (0, 512))


def rain_glass():
    """Beads and runoff on a half-metre square of glass. RG stores slopes."""
    droplets = np.random.default_rng(107)
    height = np.zeros((256, 256), dtype="f")
    for j in range(640):
        x, y = droplets.integers(0, 256, 2)
        radius = 0.77 + 2.5 * droplets.random() ** 4
        trail = droplets.uniform(7, 41) if j % 37 == 0 else 0.0
        dy, dx = np.mgrid[-int(trail) - 5 : 6, -7:8]
        tail = np.clip(-dy / max(1, trail), 0, 1)
        u = dx + tail * (1.2 + np.sin(0.27 * dy))
        v = np.clip(dy, -trail, 0)
        r = radius * (1 - 0.63 * tail)
        drop = np.sqrt(np.maximum(0, r * r - u * u - (dy - v) ** 2 * 0.69))
        np.maximum.at(height, ((y + dy) % 256, (x + dx) % 256), drop)
    dx, dy = [(np.roll(height, 1, k) - np.roll(height, -1, k)) * 0.5 for k in [1, 0]]
    slopes = np.sqrt(1 + dx * dx + dy * dy)
    channels = np.stack(
        [0.5 + 0.5 * dx / slopes, 0.5 + 0.5 * dy / slopes, np.minimum(1, height * 0.79)], axis=-1
    )
    return Image.fromarray(np.rint(255 * channels ** (1 / 2.2)).astype("uint8"))


atlas.paste(rain_glass(), (768, 512))
atlas.save(root / "atlas.png")

# Local +Z faces the street. UVs index the atlas. Alpha encodes the surface
# type for street.wesl (solid, printed, LED, neon, asphalt, glass, paint, chrome, district).
vertices, indices = [], []
steel, dark, gold, white = "46536d", "151927", "ffa52b", "fff3cd"
blue, honey = "3b627e", "916737"


def frame(x, z, angle=0):
    global ox, oz, c, s
    ox, oz, c, s = x, z, cos(angle), sin(angle)


def quad(points, color, mode=0, tex=0):
    index = len(vertices)
    u, v = (tex % 4) * 512, (tex // 4) * 512
    h = 512
    if tex >= 12:
        u, v, h = (tex - 12) // 4 * 512, 1536 + (tex % 4) * 128, 128
    if tex >= 36:
        u, v, h = 0, (tex - 36) * 512, 512
        mode = 8
    rgb = tuple(int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    for (x, y, z), (a, b) in zip(points, [(4, h - 4), (508, h - 4), (508, 4), (4, 4)]):
        vertices.append(
            (
                ox + c * x + s * z,
                y,
                oz - s * x + c * z,
                (u + a * (4 if tex >= 36 else 1)) / 2048 if mode in (1, 2, 8) else 0,
                (v + b) / 2048 if mode in (1, 2, 8) else 0,
                *rgb,
                mode / 8,
            )
        )
    indices.extend(index + i for i in (0, 1, 2, 2, 3, 0))


def panel(x, y, z, w, h, tex, mode=1, color="ffffff"):
    quad(
        [
            (x - w / 2, y - h / 2, z),
            (x + w / 2, y - h / 2, z),
            (x + w / 2, y + h / 2, z),
            (x - w / 2, y + h / 2, z),
        ],
        color,
        mode,
        tex,
    )


def box(x, y, z, w, h, length, color, mode=0):
    p = [
        (x + a * w / 2, y + b * h / 2, z + t * length / 2)
        for b in (-1, 1)
        for a, t in [(-1, 1), (1, 1), (1, -1), (-1, -1)]
    ]
    for face in [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)]:
        quad([p[i] for i in face], color, mode)


def tube(x, y, z, r, h, color, mode=0, axis=1, n=10):
    def point(i, b):
        a = tau * i / n
        u, v = r * cos(a), r * sin(a)
        return [(x + b, y + u, z + v), (x + v, y + b, z + u), (x + u, y + v, z + b)][axis]

    for i in range(n):
        quad([point(i, -h / 2), point(i + 1, -h / 2), point(i + 1, h / 2), point(i, h / 2)], color, mode)
        quad(
            [
                point(i, h / 2),
                point(i + 1, h / 2),
                (x + (axis == 0) * h / 2, y + (axis == 1) * h / 2, z + (axis == 2) * h / 2),
                point(i, h / 2),
            ],
            color,
            mode,
        )


def clock_tower():
    # Stepped sunburst crown above the end-of-street marquee.
    brass = "af7141"
    glow = "ffbf64"
    box(0, 20.88, 1.39, 13.02, 11.06, 1.68, "222739")
    for side in [-1, 1]:
        for j in range(7):
            h = 13.4 - j * 0.85
            x = side * (0.56 + j * 0.906)
            box(x, 21.2 + h / 2, 1.35, 0.882, h, 1.91, brass)
            box(x, 21.2 + h / 2, 2.327, 0.6, h - 0.32, 0.08, "222036")
            box(x, 21.2 + h / 2, 2.381, 0.102, h - 0.71, 0.06, glow, 3)
            box(x, 20.97, 2.21, 0.089, 10.6, 0.095, glow, 3)
        for j in range(4):
            x = side * (6.77 + j * 0.38)
            h = 25 - j * 3
            box(x, 4 + h / 2, 1.06, 0.36, h, 2.07, "574042")
            box(x, 4 + h / 2, 2.15, 0.113, h - 0.36, 0.1, glow, 3)
    for i in range(6):
        box(
            0,
            15.51 + i * 0.146,
            2.28,
            13.8 - i * 0.71,
            0.108,
            0.53,
            brass if i % 2 else glow,
            0 if i % 2 else 3,
        )
    panel(0, 21.87, 2.56, 11.3, 11.3, 6, 2)
    # Lathe a stepped bronze bezel around the enamel face. Profile depth
    # stays in metres while X and Y scale with the tower below.
    profile = [
        (4.82, 2.57, "452e2c", 0),
        (4.86, 2.74, "9a5732", 0),
        (4.91, 2.78, glow, 3),
        (5.02, 2.78, brass, 0),
        (5.11, 2.69, "76432e", 0),
        (5.29, 2.69, "495161", 0),
        (5.36, 2.8, brass, 0),
        (5.45, 2.83, "ffe3a6", 3),
        (5.5, 2.78, brass, 0),
        (5.58, 2.49, "673829", 0),
    ]
    for j in range(120):
        a, b = tau * j / 120, tau * (j + 1) / 120
        for inner, outer in itertools.pairwise(profile):
            quad(
                [
                    (r * cos(t), 21.87 + r * sin(t), z)
                    for (r, z, _, _), t in [(inner, a), (outer, a), (outer, b), (inner, b)]
                ],
                outer[2],
                outer[3],
            )
        if j % 2 == 0:
            tube(
                5.2 * cos(a), 21.87 + 5.2 * sin(a), 2.735, 0.061 if j % 10 else 0.089, 0.11, "ffb347", 3, 2, 6
            )
    tube(0, 21.87, 2.67, 0.32, 0.21, "80523d", 0, 2, 24)
    tube(0, 21.87, 2.79, 0.22, 0.09, glow, 3, 2, 20)
    tube(0, 35, 1.28, 0.13, 6.4, glow, 3, 1, 8)


def tower(x, z, angle, w, floors, style, arcade=False):
    frame(x, z, angle)
    height = 4 + floors * 3
    box(0, height / 2, -8, w, height, 16, "28293d")
    for j in range(0, floors, 8):
        panel(0, 16 + j * 3, 0.015, w, 24, style)
        for side in [-1, 1]:
            u = side * (w / 2 + 0.02)
            y = 4 + 3 * j
            quad(
                [
                    (u, y, -8 + 8 * side),
                    (u, y, -8 - 8 * side),
                    (u, y + 24, -8 - 8 * side),
                    (u, y + 24, -8 + 8 * side),
                ],
                "ffffff",
                1,
                style,
            )
    box(0, height, -8, w + 0.6, 0.6, 16.6, steel)
    box(0, height + 1, -8, w * 0.63, 2, 9, dark)
    if not arcade:
        return
    # The first two floors sit behind a continuous stone arcade.
    for edge in [-1, 1] if z == 0 else [-1 if (z > 0) == (x > 0) else 1] if abs(z) == 36 else []:
        frame(x + 8 * (1 if x > 0 else -1), z + edge * w / 2 * (1 if x > 0 else -1), angle + edge * pi / 2)
        panel(0, 3.45, 0.056, 16, 6.9, 36 + style)
        for j in range(-2, 3):
            box(j * 3.94, 3.5, 0.22, 0.38, 7, 0.47, "646477")
        box(0, 7, 0.2, 16, 0.28, 0.66, steel)
        frame(x, z, angle)
    panel(0, 3.45, 0.32, w, 6.9, 36 + style)
    stone = "777783" if style in (0, 3) else "4b5360"
    for i in range(9):
        u = w * (i / 8 - 0.5)
        box(u, height / 2, 0.4, 0.47, height, 0.76, stone)
        box(u, 3.49, 0.86, 0.61, 7, 0.84, stone)
        for y in [0.32, 6.59, 6.91]:
            box(u, y, 0.91, 0.82, 0.22, 0.96, "655344")
        for q in [-0.18, 0, 0.18]:
            box(u + q, 3.46, 1.31, 0.037, 6, 0.094, "313439")
        if i % 2 == 1:
            box(u, 2.52, 1.41, 0.31, 1.51, 0.31, "281f20")
            box(u, 2.52, 1.47, 0.24, 1.28, 0.26, "ffae47" if style != 1 else "c2e0ff", 3)
            box(u, 2.52, 1.61, 0.041, 1.36, 0.05, "412e22")
    for y in range(7, height, 12):
        box(0, y, 0.74, w + 0.38, 0.27, 1.22, steel)
        box(0, y - 0.22, 0.68, w + 0.25, 0.08, 1.29, "887965")
    for i in range(8):
        u = w * ((i + 0.5) / 8 - 0.5)
        box(u, 6.58, 1.18, w * 0.105, 0.28, 0.18, "232937")
        box(u, 6.34, 1.16, w * 0.103, 0.033, 0.16, "ba8d5b", 3)
        box(u, 0.24, 0.84, w * 0.102, 0.33, 0.93, "53505b")
    if style == 2:
        for i in (-3, -2, 2, 3):
            box(i * w / 8, height * 0.5, 0.83, 0.058, height - 12, 0.08, "b98954", 3)
    if abs(z) == 36:
        box(0, 2.73, 1.34, w * 0.38, 0.36, 3.56, "29262b")
        for y in [2.55, 2.92]:
            box(0, y, 3.14, w * 0.38, 0.05, 0.05, "ffd98e", 3)


# Broader blocks and taller storeys dwarf the street fixtures. Stretch
# architecture only, keeping the road, cab and ice in metres.
for side in [-1, 1]:
    for i, z in enumerate([-64, -36, 0, 36, 64]):
        tower(
            side * (17.7 + i % 3),
            z,
            -side * pi / 2,
            29.94 if z == 0 else 27.94,
            8 * (3 + i % 2),
            (i + side) % 4,
            arcade=True,
        )
    for i in range(7):
        tower(
            side * random.randrange(36, 45),
            (i - 3) * 28,
            -side * pi / 2,
            27.94,
            8 * random.randrange(3, 6),
            i % 4,
        )
    angle = 0 if side < 0 else pi
    for i in [-2, -1, 1, 2]:
        tower(i * 24, side * (80 + abs(i) * 4), angle, 23.92, 8 * random.randrange(3, 6), i % 4, arcade=True)
for k, v in enumerate(vertices):
    vertices[k] = (v[0], v[1] * 1.52, *v[2:])

for side in [-1, 1]:
    angle = 0 if side < 0 else pi
    # Blue-hour backcloth and a pair of stepped office towers across the
    # distant intersection. The crown is silhouetted against the haze.
    frame(0, side * 180, angle)
    panel(0, 75, 0, 350, 174, 0, 0)
    for i in [-1, 1]:
        tower(i * 17, side * 133, angle, 13, 8, 0)
        frame(i * 17, side * 133, angle)
        h = 30 if i < 0 else 22
        for j in range(4):
            box(0, h + 2 * j, -6, 12 - j * 2.4, 4, 10 - j, "37445b")
            box(0, h + 2 * j + 2, -6, 12 - j * 2.4, 0.11, 10 - j, "d58b48", 3)
        tube(0, h + 12, -6, 0.18, 10, "464457", n=6)
    frame(0, side * 101, angle)
    box(0, -0.13, 0, 32, 0.22, 46, "303347", 4)
    first = len(vertices)
    tower(0, side * 119, angle, 16, 8, 2, arcade=True)
    frame(0, side * 119, angle)
    box(0, 8, 1.3, 13, 15, 1.8, "393340")
    panel(0, 7.85, 2.24, 12.85, 14.3, 36)
    for i in range(-4, 5):
        box(1.585 * i, 8, 2.33, 0.25, 15, 0.36, "847463")
        box(1.585 * i, 9, 2.53, 0.065, 11, 0.08, "f29a39", 3)
    clock_tower()
    box(0, 4.1, 2.63, 13.8, 2.44, 0.41, "36231a")
    panel(0, 4.1, 2.85, 13.48, 2.19, 16, 2)
    for k in range(first, len(vertices)):
        x, y, *rest = vertices[k]
        vertices[k] = (x * 1.26, y * 1.26, *rest)


def taxi():
    """Loft a sedan along its wheelbase, cutting the lower sill around each tire."""
    paint, glass, chrome = 6, 5, 7
    yellow = "ffb00b"

    def loft(rings, material, mode, closed=False):
        for a, b in itertools.pairwise(rings):
            for j in range(0 if closed else 1, len(a)):
                quad([a[j - 1], b[j - 1], b[j], a[j]], material, mode)

    # Profile coordinates travel from the driver's sill across the hood to the opposite sill.
    stations = sorted(
        set(
            [
                -2.44,
                -2.42,
                -2.37,
                -2.31,
                -2.23,
                -2.12,
                -2,
                -1.1,
                -0.9,
                0,
                0.8,
                1.1,
                1.97,
                2.1,
                2.22,
                2.32,
                2.39,
                2.42,
                2.44,
            ]
            + [round(x + 0.39 * cos(i * pi / 24), 6) for x in (-1.5, 1.5) for i in range(25)]
        )
    )
    sections = []
    for x in stations:
        f = max(0, abs(x) - 2) / 0.44
        w = 0.944 - 0.23 * f**4 - 0.023 * cos(x * 2)
        top = 0.937 - 0.089 * f * f - 0.048 * x
        arch = abs(abs(x) - 1.5)
        base = 0.324 + max(0, 0.376**2 - arch**2) ** 0.5 if arch <= 0.39 else 0.184 + 0.052 * f * f
        flare = 0.025 * max(0, 1 - arch / 0.58)
        rim = [
            (x, base, w - 0.05 + flare),
            (x, base + 0.022, w - 0.014 + flare),
            (x, base + 0.06, w + flare),
            (x, base + 0.077, w + flare),
            (x, base * 0.48 + top * 0.52, w - 0.008),
            (x, top - 0.098, w),
            (x, top - 0.054, w - 0.012),
            (x, top - 0.018, w - 0.042),
            (x, top, w - 0.1),
            (x, top + 0.008, w - 0.19),
        ]
        sections.append(rim + [(x, top + 0.023, 0)] + [(a, b, -z) for a, b, z in reversed(rim)])
    loft(sections, yellow, paint)
    for side in [-1, 1]:
        section = sections[0 if side < 0 else -1]
        for k in range(10):
            a, b = section[k : k + 2]
            quad([a, (a[0], a[1], -a[2]), (b[0], b[1], -b[2]), b][::side], yellow, paint)
    box(0, 0.235, 0, 4.55, 0.15, 1.71, "0a0913")
    # Rounded shoulder, receding windshield, roof gutters and black window seals.
    # Side glass is part of the loft so the pillars meet the belt line exactly.
    roof = []
    stations = [
        (-2.04, 1.02),
        (-1.91, 1.06),
        (-1.76, 1.137),
        (-1.62, 1.21),
        (-1.55, 1.25),
        (-1.20, 1.381),
        (-1.06, 1.426),
        (-0.93, 1.455),
        (-0.78, 1.47),
        (-0.54, 1.48),
        (-0.4, 1.48),
        (-0.315, 1.479),
        (-0.15, 1.474),
        (0.035, 1.456),
        (0.16, 1.42),
        (0.27, 1.376),
        (0.54, 1.24),
        (0.81, 1.097),
        (1.04, 0.974),
        (1.18, 0.88),
    ]
    for x, h in stations:
        low = 0.94 - 0.048 * x
        w = 0.895 - 0.35 * max(0, h - low)
        edge = max(low, h - 0.072)
        strip = [
            (x, low - 0.064, 0.91),
            (x, low, 0.878),
            (x, low + 0.013, 0.875),
            (x, edge, w + 0.033),
            (x, edge + 0.014, w + 0.024),
            (x, h - 0.019, w - 0.014),
            (x, h - 0.006, w - 0.087),
            (x, h + 0.009, w * 0.51),
        ]
        roof.append(strip + [(x, h + 0.014, 0)] + [(a, b, -z) for a, b, z in reversed(strip)])
    for i, (a, b) in enumerate(itertools.pairwise(roof)):
        for j in range(16):
            k = min(j, 15 - j)
            material = paint
            if 4 <= i <= 17 and k in (1, 2, 3):
                material = glass if k == 2 and i != 10 else 0
            if (1 <= i <= 5 or i >= 14) and k >= 5:
                material = glass
            quad(
                [a[j], b[j], b[j + 1], a[j + 1]],
                {paint: yellow, glass: "18243b", 0: "0d1120"}[material],
                material,
            )
    for side in [-1, 1]:
        # Twin parked wipers and a narrow bright trim along the beltline.
        points = [
            (0.981, 1.043, side * 0.048),
            (0.97, 1.04, side * 0.641),
            (0.954, 1.05, side * 0.641),
            (0.965, 1.052, side * 0.048),
        ]
        quad(points[::side], "141928")
        for j in range(5, 17):
            a, b = roof[j][1], roof[j + 1][1]
            quad(
                [
                    (x, y + dy, side * (z + 0.014))
                    for (x, y, z), dy in [(a, -0.014), (b, -0.014), (b, 0.004), (a, 0.004)]
                ][::side],
                "b1b4cb",
                chrome,
            )
        for x in [-0.39, 1.02, -1.1]:
            for j in range(4):

                def seam(t, dx, x=x, side=side):
                    u = x + dx + (0.11 if x < -0.8 else -0.05) * t * t
                    return (u, 0.25 + (0.65 - 0.04 * x) * t, side * (0.951 - 0.023 * cos(u * 2)))

                quad(
                    [seam(j / 4, 0), seam(j / 4, 0.009), seam((j + 1) / 4, 0.009), seam((j + 1) / 4, 0)][
                        ::side
                    ],
                    "422709",
                )
        # Black rocker trim and checker vinyl on the lower doors.
        for i in range(24):
            u = -0.981 + 0.081 * i
            v = 0.953 - 0.023 * cos(u * 2)
            lo = 0.32 + 0.046 * (i % 2)
            quad(
                [
                    (x, y, side * v)
                    for x, y in [(u, lo), (u + 0.081, lo), (u + 0.081, lo + 0.046), (u, lo + 0.046)]
                ][::side],
                "171726",
            )
        for x in [-0.95, -0.18]:
            z = 0.95 - 0.023 * cos(x * 2)
            box(x, 0.78 - 0.05 * x, side * z, 0.17, 0.036, 0.025, "603812")
            box(x, 0.79 - 0.05 * x, side * (z + 0.01), 0.16, 0.023, 0.032, yellow, paint)
        box(0, 0.24, side * 0.93, 2.16, 0.041, 0.035, "b85e0a", paint)
        box(0.78, 0.965, side * 0.925, 0.12, 0.052, 0.21, dark)
        rings = []
        for j in range(9):
            a = pi * (j + 0.02) / 8.04
            rings.append(
                [
                    (
                        0.8 - 0.095 * cos(a),
                        1.014 + 0.067 * sin(a) * sin(t),
                        side * 1.023 + 0.133 * sin(a) * cos(t),
                    )
                    for t in np.arange(12) * tau / 12
                ][::-1]
            )
        loft(rings, yellow, paint, True)
        box(0.863, 1.007, side * 1.026, 0.027, 0.012, 0.174, white, 3)
        # Swept projector housings wrap onto each front fender.
        for end in [-1, 1]:
            y = 0.565 if end == 1 else 0.74
            profile = [
                (2.453, 0.335, 0.02, 0.11),
                (2.456, 0.51, 0, 0.145),
                (2.45, 0.68, 0.012, 0.16),
                (2.424, 0.782, 0.03, 0.171),
                (2.365, 0.878, 0.066, 0.169),
                (2.278, 0.946, 0.111, 0.158),
                (2.13, 0.973, 0.16, 0.164),
            ]
            for a, b in itertools.pairwise(profile):
                for t0, t1, shade, kind in [
                    (0, 0.13, "161826", 0),
                    (0.13, 0.61, "8c9ead" if end > 0 else "bd0214", 7 if end > 0 else 3),
                    (0.61, 0.83, "d4ebff" if end > 0 else "ff3541", 3),
                    (0.83, 1, "191521", 0),
                ]:
                    quad(
                        [
                            (end * x, y + lo + t * (hi - lo), side * z)
                            for (x, z, lo, hi), t in [(b, t0), (a, t0), (a, t1), (b, t1)]
                        ][:: side * end],
                        shade,
                        kind,
                    )
            if end == 1:
                for z in [0.51, 0.65]:
                    tube(2.459, y + 0.069, side * z, 0.054, 0.02, "172132", 0, 0, 24)
                    tube(2.474, y + 0.069, side * z, 0.039, 0.014, "ebfaff", 3, 0, 24)
            else:
                box(-2.459, 0.757, side * 0.528, 0.017, 0.036, 0.361, "ff0516", 3)
        for x in [-1.5, 1.5]:
            # Recessed wheel arch lining closes the gap behind the wheel.
            for k in range(12):
                quad(
                    [
                        (x + 0.397 * cos(t), 0.326 + 0.397 * sin(t), side * z)
                        for t, z in [
                            (pi * k / 12, 0.694),
                            (pi * (k + 1) / 12, 0.694),
                            (pi * (k + 1) / 12, 0.951),
                            (pi * k / 12, 0.951),
                        ]
                    ][::-side],
                    "080910",
                )
            tube(x, 0.326, side * 0.73, 0.353, 0.205, "050611", axis=2, n=24)
            # Rounded sidewall, tread grooves, machined rims and hub bolts.
            tire = []
            for z, r in [
                (0.706, 0.27),
                (0.71, 0.31),
                (0.73, 0.336),
                (0.76, 0.342),
                (0.91, 0.342),
                (0.944, 0.334),
                (0.958, 0.31),
                (0.964, 0.27),
                (0.961, 0.218),
            ]:
                tire.append(
                    [(x + r * cos(t), 0.326 + r * sin(t), side * z) for t in np.arange(32) * tau / 32][
                        ::-side
                    ]
                )
            loft(tire, "10111a", 0, True)
            tube(x, 0.326, side * 0.926, 0.237, 0.086, "0c0e16", axis=2, n=24)
            if side < 0:
                continue
            tube(x, 0.326, 0.972, 0.213, 0.01, "485164", chrome, 2, 24)
            tube(x, 0.326, 0.98, 0.191, 0.01, "141623", 0, 2, 36)
            for j in range(12):
                a = tau * j / 12
                quad(
                    [
                        (x + r * cos(a + t), 0.326 + r * sin(a + t), 0.99)
                        for r, t in [(0.054, 0), (0.201, 0.12), (0.201, 0.29), (0.054, 0.33)]
                    ],
                    "a5adc6",
                    chrome,
                )
            tube(x, 0.326, 0.994, 0.079, 0.016, "9eabc5", chrome, 2, 24)
            for j in range(5):
                a = tau * j / 5
                tube(x + 0.052 * cos(a), 0.326 + 0.052 * sin(a), 1.006, 0.011, 0.018, dark, axis=2, n=8)
    # Wide lower intake, horizontal slats and chrome brow.
    for y, w, v in [(0.216, 0.623, 0.456), (0.602, 0.36, 0.393)]:
        h = 0.34 if y < 0.3 else 0.088
        quad([(2.449, y, w), (2.449, y, -w), (2.449, y + h, -v), (2.449, y + h, v)], "090c14")
        for j in range(8):
            t = j / 8
            box(2.456, y + t * h, 0, 0.012, 0.009, 2 * (w + t * (v - w)), "404554", chrome)
    # Brake intakes and daytime running strips set into the bumper.
    for s in [-1, 1]:
        for x, depth, y, z, w, h, mat, mode in [
            (2.447, 0.018, 0.352, 0.719, 0.246, 0.142, "211c24", 0),
            (2.457, 0.013, 0.361, 0.729, 0.191, 0.027, "ffc054", 3),
            (2.457, 0.016, 0.299, 0.724, 0.195, 0.012, "93918f", chrome),
            (2.428, 0.033, 0.245, 0.661, 0.201, 0.044, "1b1c25", 0),
        ]:
            box(x, y, z * s, depth, h, w, mat, mode)
    box(2.461, 0.691, 0, 0.012, 0.023, 0.79, "e1ebfa", chrome)
    tube(2.47, 0.646, 0, 0.059, 0.018, "e9efff", chrome, 0, 24)
    # Raised trunk, inset plate, wraparound bumper and exhaust.
    box(-2.455, 0.717, 0, 0.034, 0.026, 1.23, "afb7c4", chrome)
    box(-2.45, 0.598, 0, 0.022, 0.202, 0.63, "c76d0a", paint)
    box(-2.452, 0.493, 0, 0.019, 0.012, 0.87, "68370c")
    box(-2.45, 0.264, 0, 0.024, 0.128, 1.32, "211e27")
    tube(-2.415, 0.196, 0.51, 0.053, 0.138, "c3c9dc", chrome, 0, 20)
    for side in [-1, 1]:
        y = 0.385 if side == 1 else 0.607
        box(2.481 * side, y, 0, 0.031, 0.154, 0.322, "ecf2f4")
        quad(
            [
                (2.498 * side, y + h, -side * z)
                for z, h in [(-0.159, -0.076), (0.159, -0.076), (0.159, 0.076), (-0.159, 0.076)]
            ],
            "ffffff",
            1,
            10,
        )
    box(-0.345, 1.51, 0, 1.23, 0.095, 0.504, dark)
    for side in [-1, 1]:
        quad(
            [
                (-0.95, 1.55, 0.251 * side),
                (0.26, 1.55, 0.251 * side),
                (0.26, 1.85, 0.043 * side),
                (-0.95, 1.85, 0.043 * side),
            ][::side],
            "ffffff",
            2,
            22,
        )
        x = -0.345 + side * 0.605
        quad([(x, 1.55, 0.25), (x, 1.55, -0.25), (x, 1.85, -0.043), (x, 1.85, 0.043)][::side], steel)
    box(-0.345, 1.85, 0, 1.22, 0.026, 0.092, "c5d0d7", chrome)
    tube(0.372, 0.575, 0.947, 0.144, 0.029, "10121c", axis=2, n=40)
    box(0.372, 0.57, 0.966, 0.029, 0.151, 0.012, yellow)
    box(0.372, 0.642, 0.966, 0.143, 0.028, 0.012, yellow)
    panel(-0.69, 0.652, 0.963, 0.342, 0.071, 15)


def subway():
    # Cast iron subway railings, enamel station signs and two-tone globe lamps.
    iron = "164640"
    box(0, 0.162, 0, 5.5, 0.022, 2.2, "090e18")
    for i in range(9):
        box(2.57 - 0.27 * i, 0.18, 0, 0.029, 0.012, 2.02, "544d41")
    for sign in [-1, 1]:
        z = sign * 1.07
        for x in [-2.69, -1.34, 0, 1.34, 2.69]:
            box(x, 0.79, z, 0.097, 1.27, 0.097, iron)
            for y in [0.24, 1.34]:
                box(x, y, z, 0.15, 0.091, 0.15, iron)
        for i in range(-22, 23):
            box(0.117 * i, 0.74, z, 0.031, 1.07, 0.031, iron)
        for y in [0.31, 1.14, 1.36]:
            box(0, y, z, 5.49, 0.067, 0.061, iron)
        tube(2.69, 1.42, z, 0.065, 2.47, iron, n=12)
        for y in [1.42, 2.46, 2.54]:
            tube(2.69, y, z, 0.114, 0.07, iron)
        for j in range(10):
            t = pi * (j + 0.5) / 10
            tube(
                2.69,
                2.78 - 0.212 * cos(t),
                z,
                0.212 * sin(t),
                0.069,
                "f1ffdb" if j < 5 else "00ed85",
                3,
                n=16,
            )
        box(1.22, 1.74, z, 2.95, 0.7, 0.1, dark)
        if sign > 0:
            panel(1.22, 1.74, z + 0.059, 2.91, 0.658, 20, 2)
    for y in [0.31, 1.14, 1.36]:
        box(-2.69, y, 0, 0.067, 0.067, 2.14, iron)
    for i in range(-8, 9):
        box(-2.69, 0.74, i * 0.118, 0.031, 1.07, 0.031, iron)


def plaza_tree():
    # Tapering winter branches in a raised stone planter with warm fairy lights.
    box(0, 0.398, 0, 1.53, 0.49, 1.53, "4a5064")
    box(0, 0.64, 0, 1.6, 0.09, 1.6, "90909c")
    box(0, 0.695, 0, 1.46, 0.023, 1.46, "e1e6ff")
    tube(0, 1.76, 0, 0.137, 2.21, "392831", n=14)

    def branch(start, end, r):
        a = np.array(start)
        b = np.array(end)
        axis = b - a
        u = np.cross(axis, [0, 0, 1])
        u /= np.linalg.norm(u)
        v = np.cross(axis, u) / np.linalg.norm(axis)

        def point(t, j):
            angle = tau * j / 5
            return a + t * axis + r * (1 - 0.56 * t) * (u * cos(angle) + v * sin(angle))

        for j in range(5):
            quad([point(0, j), point(0, j + 1), point(1, j + 1), point(1, j)], "473338")
        for t in [0.28, 0.74]:
            x, y, z = point(t, 2)
            # The two sides of the street face inward in local coordinates.
            glow = "ffcb79"
            panel(x, y, z + 0.038, 0.098, 0.098, 0, 3, glow)
            # A second facet so the bulbs remain visible looking down the street.
            u = x + 0.04 * (1 if oz < 0 else -1) * (1 if ox > 0 else -1)
            quad(
                [
                    (u, y - 0.046, z + 0.046),
                    (u, y - 0.046, z - 0.046),
                    (u, y + 0.046, z - 0.046),
                    (u, y + 0.046, z + 0.046),
                ][:: 1 if u > x else -1],
                glow,
                3,
            )

    for j in range(10):
        angle = j * 2.39996
        base = 2.08 + j * 0.078
        reach = 0.72 + 0.27 * sin(j * 13)
        mid = (reach * cos(angle), base + 0.91, reach * sin(angle))
        branch((0, base, 0), mid, 0.091)
        for k in [-1, 0, 1]:
            tip = (
                mid[0] + 0.89 * cos(angle + k),
                base + 2.4 + 0.53 * cos(k + j),
                mid[2] + 0.89 * sin(angle + k),
            )
            branch(mid, tip, 0.043)
            branch(
                tip,
                (tip[0] + 0.36 * cos(angle + k * 2), tip[1] + 0.59, tip[2] + 0.36 * sin(angle + k * 2)),
                0.019,
            )


# The wider ice apron has no geometry underneath it in the mirror pass.
for side in [-1, 1]:
    frame(0, 0)
    box(7.45 * side, -0.13, 0, 7.9, 0.22, 156, "303347", 4)
    box(0, -0.13, 51 * side, 7.0, 0.22, 54, "303347", 4)
    # Break up the canyon with cross streets between the theater blocks.
    for z in [-18.5, 18.5]:
        box(25 * side, -0.13, z, 27.2, 0.22, 7, "303347", 4)
        for i in range(-4, 5):
            box(13 * side, -0.014, z + i * 0.72, 2.73, 0.01, 0.39, "aaa9a6", 4)
    for z, length in [(0, 30), (-50, 56), (50, 56)]:
        box(17.2 * side, 0.06, z, 11.6, 0.18, length, "575469", 4)
        for i in range(int(length / 2)):
            box(11.43 * side, 0.08, z - length / 2 + 1 + 2 * i, 0.22, 0.19, 1.975, "817d8a")
    for j in range(-14, 15):
        box(7.86 * side, -0.014, j * 3.9, 0.098, 0.009, 1.77, "d8d4c8", 4)
    for j in range(-14, 15):
        box(j * 0.76, -0.013, side * 26, 0.43, 0.01, 2.7, "c8c7c9", 4)
    if side < 0:
        frame(side * 13.45, -25, -side * pi / 2)
        subway()
    for z in [-46, -13, 26]:
        frame(side * 13.45, z, -side * pi / 2)
        plaza_tree()
    frame(0.7 * side, 0)
    neon = blue if side < 0 else honey
    for j in range(-11, 12):
        z = 2 * j
        box(2.86 * side, 0.14, z, 0.19, 0.32, 1.98, "24283e")
        box(2.86 * side, 0.32, z, 0.21, 0.055, 1.98, "babed0")
        box(2.75 * side, 0.22, z, 0.025, 0.027, 1.88, neon, 3)
        box(2.75 * side, 0.08, z, 0.025, 0.045, 1.93, "828599")
        box(2.86 * side, 0.17, z + 0.97, 0.25, 0.39, 0.07, steel)
        # Steel retaining plates with recessed light channels and bolted joints.
        box(2.742 * side, 0.168, z, 0.012, 0.026, 1.92, "10121c")
        box(2.739 * side, 0.297, z, 0.03, 0.028, 1.92, "747f8b", 7)
        box(2.731 * side, 0.186, z + 0.97, 0.031, 0.34, 0.117, "556377", 7)
        for y in [0.068, 0.282]:
            tube(2.71 * side, y, z + 0.97, 0.019, 0.034, "bfc5c2", 7, 0, 6)
    frame(6.6 * side, 0)
    for z in [-29, -9, 11, 31]:
        x = 5.1 * side
        tube(x, 2.3, z, 0.071, 4.65, "8693a3", n=20)
        for y, r, h in [
            (0.08, 0.214, 0.18),
            (0.19, 0.196, 0.08),
            (0.46, 0.153, 0.51),
            (0.74, 0.19, 0.07),
            (0.79, 0.16, 0.05),
            (0.85, 0.11, 0.083),
            (3.11, 0.09, 0.04),
            (3.55, 0.09, 0.04),
            (4.46, 0.096, 0.06),
        ]:
            tube(x, y, z, r, h, "313944" if y < 1 else "94aabc", n=16)
        for i in range(12):
            a = i * tau / 12
            tube(x + 0.152 * sin(a), 0.456, z + 0.152 * cos(a), 0.012, 0.47, steel, n=5)
        box(4.6 * side, 4.6, z, 1.2, 0.1, 0.14, steel)
        box(4.1 * side, 4.52, z, 0.76, 0.15, 0.44, dark)
        box(4.1 * side, 4.425, z, 0.72, 0.08, 0.43, white, 3)
    frame(1.5 * side, 0)
    for z in [-14, 14]:
        tube(4.6 * side, 0.003, z, 0.376, 0.04, dark, n=32)
        for i in range(-3, 4):
            box(4.6 * side, 0.024, z + i * 0.088, 0.49, 0.01, 0.029, steel)


export(root / "broadway.glb", vertices, indices, compact=True, landscape=True)
vertices.clear()
indices.clear()
frame(0, 0)
taxi()
export(root / "taxi.glb", vertices, indices, smooth_trim=True, compact=True)
