"""Generate Broadway's single indexed glTF primitive and shared texture atlas."""

import itertools
import json
import random
import struct
from math import cos, pi, sin, tau
from pathlib import Path

import numpy as np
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

# Original illustrated LED campaigns.
for i in range(4, 11):
    tile = Image.new(
        "RGB",
        (512, 512),
        ["#0e1738", "#bd0827", "#120e30", "#061421", "#38104d", "#0d3044", "#eff4f6"][i - 4],
    )
    d = ImageDraw.Draw(tile)
    if i == 4:
        for r in range(230, 0, -2):
            d.ellipse((256 - r, 253 - r, 256 + r, 253 + r), (255, 185 - r // 2, 55 + r // 3))
        for y in range(265, 500, 18):
            d.rectangle((0, y, 512, y + (y - 260) // 18), "#241034")
        for x in range(0, 512, 14):
            h = random.randint(300, 418)
            d.rectangle((x, h, x + 16, 512), "#110e28")
            for y in range(h + 5, 450, 9):
                d.point((x + 6, y), "#ffd197")
        label("NYC", (46, 126, 420, 200))
        label("M I D T O W N", (94, 430, 324, 32), "#ffae77")
    elif i == 5:
        for x in range(-512, 512, 58):
            d.line((x, 512, x + 512, 0), "#ee2537", 24)
        label("HURRY", (26, 52, 460, 175))
        label("HARD", (26, 249, 460, 178))
        label("NEW YORK   /   CURLING CLUB", (53, 458, 406, 18))
    elif i == 6:
        for j in range(90):
            y = j * 3
            d.ellipse(
                (-65 + y, 15 + y, 565 - y // 2, 385 + y // 2), outline=(236 - j * 2, 35 + j * 2, 199), width=2
            )
        label("NOVA", (39, 201, 434, 110), "white", serif)
        label("S O U N D   /   0 7", (110, 458, 292, 20))
    elif i == 7:
        for r in range(227, 0, -1):
            d.ellipse((256 - r, 256 - r, 256 + r, 256 + r), (2, 235 - r // 2, 255 - r // 3))
        for j in range(3):
            d.polygon(
                [
                    (-80, 460 + j * 21),
                    (172, 135 + j * 30),
                    (223, 220 + j * 18),
                    (311, 90 + j * 30),
                    (570, 446 + j * 25),
                ],
                ["#dafafa", "#197f9c", "#06182b"][j],
            )
        label("APEX", (37, 293, 438, 120))
        label("A L P I N E", (150, 439, 212, 25))
    elif i == 8:
        for k in range(22):
            r = 350 - 15 * k
            d.arc((256 - r, 256 - r, 256 + r, 256 + r), k * 17, k * 17 + 245, "#f73991", 7)
        label("42", (83, 82, 346, 310))
        label("B R O A D W A Y", (72, 439, 368, 28))
    elif i == 9:
        for k in range(40):
            d.line(
                [(x, 256 + int(140 * sin(x * 0.012 + k * 0.05)) + k * 3) for x in range(512)], "#18bad2", 2
            )
        label("ICE", (52, 96, 408, 240))
        label("AFTER HOURS", (72, 396, 368, 44))
    elif i == 10:
        d.rectangle((0, 0, 512, 97), "#123467")
        label("NEW YORK", (88, 22, 336, 58))
        label("4K73-A", (39, 140, 434, 243), "#0d2145")
        label("TAXI", (177, 425, 158, 53), "#162648")
    save(i, 0.22)

strips = [
    "BROADWAY",
    "W  42  ST",
    "ONE WAY",
    "NYC TAXI",
    "MIDTOWN   •   LIVE   /   NEW YORK CITY",
    "EMPIRE   THEATRE",
    "COFFEE   &   BAGELS",
    "7 AV   PIZZA",
    "SUBWAY   N  Q  R",
    "NIGHT   MARKET",
    "WINTER   CLASSIC",
    "CURL   NYC",
    "THE   GRAND",
    "JAZZ   CLUB",
    "OPEN   24 H",
    "MANHATTAN",
]
for i in range(4):
    tile = Image.new("RGB", (512, 512))
    d = ImageDraw.Draw(tile)
    for j in range(4):
        n = i * 4 + j
        y = j * 128
        bg = [
            "#006553",
            "#006553",
            "#080910",
            "#ffbb21",
            "#092042",
            "#741129",
            "#322138",
            "#bf2613",
            "#141622",
            "#152d40",
            "#143d65",
            "#321552",
            "#351728",
            "#1f1834",
            "#af1744",
            "#182135",
        ][n]
        d.rectangle((0, y, 511, y + 127), bg)
        d.rectangle((7, y + 7, 504, y + 120), outline="#fff2c7", width=3)
        label(
            strips[n],
            (27, y + 30, 290 if n == 2 else 458, 68),
            "black" if n == 3 else "#ffebad" if n in [5, 6, 12, 13] else "white",
            serif if n in [5, 6, 12, 13] else bold,
        )
        if n == 2:
            d.polygon(
                [
                    (335, y + 56),
                    (426, y + 56),
                    (426, y + 34),
                    (480, y + 64),
                    (426, y + 94),
                    (426, y + 72),
                    (335, y + 72),
                ],
                "white",
            )
    save(12 + i, 0.13)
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


roughness = sum(weight * field(n) for weight, n in [(0.4, 4), (0.25, 9), (0.2, 26), (0.1, 78), (0.05, 206)])
tile = Image.fromarray((255 * np.stack([roughness, field(86), field(512)], axis=-1)).astype("uint8"))
save(11)
atlas.save(root / "atlas.png")

# Local +Z faces the street. UVs index the atlas. Alpha encodes the surface
# type for street.wesl (solid, printed, LED, neon, asphalt, glass, paint, chrome, district).
vertices, indices = [], []
steel, dark, gold, white = "46536d", "151927", "ffa52b", "fff3cd"
cyan, pink = "29dfff", "ff275e"


def frame(x, z, angle=0):
    global ox, oz, c, s
    ox, oz, c, s = x, z, cos(angle), sin(angle)


def quad(points, color, mode=0, tex=0):
    index = len(vertices)
    u, v = (tex % 4) * 512, (tex // 4) * 512
    h = 512
    if tex >= 12:
        u, v, h = (tex - 12) // 4 * 512, 1536 + (tex % 4) * 128, 128
    if tex >= 28:
        # Photographic district texture. The bottom two rows are eight campaigns.
        u, v, h = (tex - 28) % 4 * 512, 1024 + (tex - 28) // 4 * 512, 512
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
                (u + a * (4 if tex >= 36 else 1)) / 2048,
                (v + b) / 2048,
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


def billboard(x, y, z, w, h, ad):
    box(x, y, z, w + 0.32, h + 0.35, 0.36, dark)
    panel(x, y, z + 0.19, w, h, ad, 2)
    for a in [-1, 1]:
        box(x + a * (w / 2 + 0.11), y, z + 0.19, 0.055, h, 0.09, cyan if ad % 2 else pink, 3)
        box(x, y + a * (h / 2 + 0.25), z, w + 0.6, 0.12, 0.62, steel)


def tower(x, z, angle, w, floors, style, shop=None):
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
    if shop is None:
        return
    # Shop windows turn the corner into the side streets.
    if 14 < abs(z) < 30 or abs(z) == 7.5:
        edge = -1 if (z > 0) == (x > 0) else 1
        if abs(z) < 10:
            edge = -edge
        frame(x + 8 * (1 if x > 0 else -1), z + edge * w / 2 * (1 if x > 0 else -1), angle + edge * pi / 2)
        panel(0, 1.98, 0.056, 16, 3.96, 36 + (shop + 1) % 2)
        for j in [-7.85, -2.71, 2.71, 7.85]:
            box(j, 2, 0.138, 0.27, 4, 0.28, "564451")
        box(0, 4, 0.2, 16, 0.21, 0.56, steel)
        box(0, 3.88, 0.32, 16, 0.039, 0.058, white, 3)
        frame(x, z, angle)
    for i in range(9):
        u = w * (i / 8 - 0.5)
        box(u, height / 2 + 2, 0.08, 0.22, height - 4, 0.3, "374158" if style % 2 == 0 else "634555")
        if style == 2:
            box(u, height / 2 + 2, 0.25, 0.04, height - 4, 0.05, cyan, 3)
    for y in range(4, height, 6):
        box(0, y, 0.21, w + 0.26, 0.18, 0.54, steel)
    panel(0, 1.98, 0.05, w, 3.96, 36 + shop % 2)
    for u in [-w / 2 + 0.17, w / 2 - 0.17]:
        box(u, 2, 0.19, 0.32, 4, 0.37, steel)
        for y in [0.18, 0.46, 3.5, 3.73]:
            box(u, y, 0.2, 0.44, 0.16, 0.52, "847975")
    if shop % 2:
        box(0, 3.16, 1.19, w * 0.425, 0.59, 2.4, "481823")
        panel(0, 3.16, 2.41, w * 0.42, 0.55, 12 + shop, 2)
        for i in range(32):
            for depth in [0.74, 1.47, 2.28]:
                tube((i - 15.5) * w * 0.013, 2.83, depth, 0.039, 0.084, white, 3, n=6)
        for y in [2.9, 3.43]:
            box(0, y, 2.414, w * 0.425, 0.032, 0.05, gold, 3)
    ad = 28 + (shop + int(x > 0) * 3) % 8
    if shop % 3:
        billboard(0, 8.25, 0.78, w * 0.92, 7.6, ad)
    else:
        billboard(-w * 0.226, 8.25, 0.78, w * 0.51, 7.6, ad)
        billboard(w * 0.262, 9.3, 0.76, w * 0.4, 9.7, 4 + shop % 6)
    if style != 1:
        billboard(-w * 0.14, 17, 0.7, w * 0.58, 8.8, 28 + (shop + 2) % 8)
    else:
        # Iron fire escape with alternating stairs and balusters.
        for level in range(5):
            y = 13 + level * 3
            box(0, y, 0.95, 6, 0.17, 1.7, dark)
            box(0, y + 1, 1.75, 6, 0.08, 0.08, steel)
            for j in range(20):
                box(-2.85 + j * 0.3, y + 0.5, 1.75, 0.043, 1, 0.043, dark)
            for j in range(14):
                box((-1) ** level * (j - 7) * 0.25, y + j * 0.215, 1, 0.28, 0.08, 0.9, steel)


for side in [-1, 1]:
    for i, shop in enumerate([7, 12, 6, 13, 8, 5]):
        tower(
            side * (17.5 + (i % 3) * 1.4),
            (i - 2.5) * 15 + (-7 if i < 2 else 7 if i > 3 else 0),
            -side * pi / 2,
            14.94,
            8 * (2 + i % 3),
            (i + side) % 4,
            shop + (side == 1),
        )
    for i in range(9):
        tower(
            side * random.randrange(37, 52),
            (i - 4) * 19,
            -side * pi / 2,
            18,
            8 * random.randrange(3, 6),
            i % 4,
        )
    angle = 0 if side < 0 else pi
    for i in [-2, -1, 1, 2]:
        tower(i * 21, side * (56 + abs(i) * 4), angle, 16, 8 * random.randrange(2, 5), i % 4, 9 + i)
    # Low distant blocks leave a ribbon of sky above the cross streets.
    for direction in [-1, 1]:
        tower(direction * 13, side * 92, angle, 15, 8, 0)
        frame(direction * 13, side * 92, angle)
        panel(0, 2, 0.1, 15, 4, 36)
        box(0, 28, 0.12, 15, 0.12, 0.18, white, 3)
    frame(0, side * 78, angle)
    box(0, -0.13, 0, 26, 0.22, 26, "303347", 4)
    tower(0, side * 64, angle, 13, 16, 2, 10)
    frame(0, side * 64, angle)
    billboard(0, 10, 2, 12.8, 11, 4 if side < 0 else 8)
    billboard(0, 21, 2, 12.8, 10, 6 if side < 0 else 7)
    billboard(0, 3.25, 2, 13.4, 1.75, 16)
    for i in range(5):
        box(0, 53 + i * 2, -5, 12 - i * 2, 2.2, 10 - i, steel)
        box(0, 54 + i * 2, -5, 12 - i * 2, 0.22, 10 - i, white, 3)
    tube(0, 67, -5, 0.2, 11, pink, 3)
    for x in [-15, 15]:
        frame(x, side * 48, angle)
        billboard(0, 7, 0, 4.4, 12, 29 if x < 0 else 32)
        box(0, 1, 0, 1, 2, 1, steel)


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
        for x in [-0.95, -0.18]:
            z = 0.95 - 0.023 * cos(x * 2)
            box(x, 0.78 - 0.05 * x, side * z, 0.17, 0.036, 0.025, "603812")
            box(x, 0.79 - 0.05 * x, side * (z + 0.01), 0.16, 0.023, 0.032, yellow, paint)
        box(0, 0.24, side * 0.93, 2.16, 0.041, 0.035, "b85e0a", paint)
        box(0.78, 0.965, side * 0.925, 0.12, 0.052, 0.21, dark)
        rings = []
        for j in range(13):
            a = pi * (j + 0.02) / 12.04
            rings.append(
                [
                    (
                        0.8 - 0.095 * cos(a),
                        1.014 + 0.067 * sin(a) * sin(t),
                        side * 1.023 + 0.133 * sin(a) * cos(t),
                    )
                    for t in np.arange(20) * tau / 20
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
            tube(x, 0.326, side * 0.73, 0.353, 0.205, "050611", axis=2, n=48)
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
                    [(x + r * cos(t), 0.326 + r * sin(t), side * z) for t in np.arange(48) * tau / 48][
                        ::-side
                    ]
                )
            loft(tire, "10111a", 0, True)
            tube(x, 0.326, side * 0.926, 0.237, 0.086, "0c0e16", axis=2, n=36)
            if side < 0:
                continue
            tube(x, 0.326, 0.972, 0.213, 0.01, "485164", chrome, 2, 36)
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


def bench():
    for x in [-0.89, 0.89]:
        for z in [-0.2, 0.2]:
            box(x, 0.37, z, 0.072, 0.45, 0.073, dark)
        box(x, 0.57, 0, 0.078, 0.074, 0.56, steel)
        box(x, 0.84, -0.25, 0.061, 0.54, 0.06, dark)
        box(x, 0.815, 0, 0.058, 0.053, 0.51, steel)
        box(x, 0.68, 0.218, 0.056, 0.268, 0.062, steel)
    for j in range(6):
        box(0, 0.62, 0.204 - j * 0.083, 2.02, 0.044, 0.071, "a1613d")
    for j in range(4):
        box(0, 0.768 + j * 0.097, -0.209, 2.02, 0.079, 0.047, "ae7548")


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
            panel(x, y, z + 0.038, 0.098, 0.098, 0, 3, "ffd180")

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
    box(7.45 * side, -0.13, 0, 7.9, 0.22, 130, "303347", 4)
    box(0, -0.13, 44.5 * side, 7.0, 0.22, 41, "303347", 4)
    # Break up the canyon with cross streets between the theater blocks.
    for z in [-18.5, 18.5]:
        box(25 * side, -0.13, z, 27.2, 0.22, 7, "303347", 4)
        for i in range(-4, 5):
            box(13 * side, -0.014, z + i * 0.72, 2.73, 0.01, 0.39, "aaa9a6")
    for z, length in [(0, 30), (-43.5, 43), (43.5, 43)]:
        box(17.2 * side, 0.06, z, 11.6, 0.18, length, "575469", 4)
        for i in range(int(length / 2)):
            box(11.43 * side, 0.08, z - length / 2 + 1 + 2 * i, 0.22, 0.19, 1.975, "817d8a")
    for j in range(-14, 15):
        box(7.86 * side, -0.014, j * 3.9, 0.098, 0.009, 1.77, "d8d4c8")
    for j in range(-14, 15):
        box(j * 0.76, -0.013, side * 26, 0.43, 0.01, 2.7, "c8c7c9")
    for z in [-25, 10]:
        frame(side * 13.45, z, -side * pi / 2)
        subway()
    for z in [-9, 3, 27]:
        frame(side * 12.87, z, -side * pi / 2)
        bench()
    for z in [-30, -12, 0, 14, 30]:
        frame(side * 13.45, z, -side * pi / 2)
        plaza_tree()
    frame(0.7 * side, 0)
    neon = cyan if side < 0 else pink
    for j in range(-11, 12):
        z = 2 * j
        box(2.86 * side, 0.14, z, 0.19, 0.32, 1.98, "24283e")
        box(2.86 * side, 0.32, z, 0.21, 0.055, 1.98, "babed0")
        box(2.75 * side, 0.22, z, 0.025, 0.045, 1.88, neon, 3)
        box(2.75 * side, 0.08, z, 0.025, 0.045, 1.93, "828599")
        box(2.86 * side, 0.17, z + 0.97, 0.25, 0.39, 0.07, steel)
        # Steel retaining plates with recessed light channels and bolted joints.
        box(2.742 * side, 0.168, z, 0.012, 0.026, 1.92, "10121c")
        box(2.739 * side, 0.297, z, 0.03, 0.028, 1.92, "747f8b", 7)
        box(2.731 * side, 0.186, z + 0.97, 0.031, 0.34, 0.117, "556377", 7)
        for y in [0.068, 0.282]:
            tube(2.71 * side, y, z + 0.97, 0.019, 0.034, "bfc5c2", 7, 0, 6)
        for dz in [-0.84, 0.84]:
            box(2.737 * side, 0.118, z + dz, 0.016, 0.055, 0.083, "ff8a22", 3)
    frame(2.4 * side, 0)
    for z in [-21, -7, 7, 21]:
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
        if abs(z) == 21:
            # Arch carries the signal and the hanging street blade.
            for j in range(14):

                def arm(t, a, x=x, side=side, z=z):
                    return (
                        x - side * 1.98 * t,
                        4.22 + 0.51 * sin(pi * t) + 0.048 * cos(a),
                        z + 0.048 * sin(a),
                    )

                for k in range(10):
                    face = [
                        arm(t, a * tau / 10)
                        for t, a in [(j / 14, k), ((j + 1) / 14, k), ((j + 1) / 14, k + 1), (j / 14, k + 1)]
                    ]
                    quad(face[::side], "91a1ae")
            tube(4.11 * side, 4.22, z, 0.028, 2.06, steel, axis=0)
            box(4.12 * side, 3.965, z, 1.67, 0.406, 0.052, steel)
            panel(4.12 * side, 3.965, z + 0.03, 1.65, 0.39, 12 + (z > 0))
            box(x, 3.36, z, 1.34, 0.342, 0.084, steel)
            panel(x, 3.36, z + 0.046, 1.32, 0.32, 14)
            frame(x + 2.4 * side, z, -side * pi * 0.42)
            box(0, 2.96, 0, 1.52, 0.33, 0.06, steel)
            panel(0, 2.96, 0.039, 1.51, 0.31, 12 + (z < 0))
            frame(2.4 * side, 0)
            u = 3.12 * side
            box(u, 3.605, z, 0.394, 1.18, 0.29, "d88d08")
            for i in range(3):
                y = 3.985 - i * 0.382
                tube(u, y, z + 0.151, 0.172, 0.067, "131821", axis=2, n=24)
                tube(
                    u, y, z + 0.191, 0.134, 0.02, ["ff1005", "372310", "082a21"][i], 3 if i == 0 else 0, 2, 24
                )
                for j in range(14):
                    quad(
                        [
                            (u + 0.158 * cos(a * pi / 14), y + 0.158 * sin(a * pi / 14), z + b)
                            for a, b in [(j, 0.178), (j + 1, 0.178), (j + 1, 0.39), (j, 0.39)]
                        ],
                        "1a202c",
                    )
            # Pedestrian lantern with a raised amber palm.
            u = 4.72 * side
            for y in [2.08, 2.68]:
                tube(4.905 * side, y, z, 0.034, 0.39, gold, axis=0)
            box(u, 2.38, z, 0.581, 0.56, 0.262, "e8a41a")
            box(u, 2.38, z + 0.138, 0.51, 0.49, 0.021, "050610")
            box(u, 2.332, z + 0.154, 0.185, 0.148, 0.012, "ff581c", 3)
            for j in range(4):
                box(
                    u + (j - 1.5) * 0.046,
                    2.45,
                    z + 0.154,
                    0.037,
                    0.121 - 0.018 * abs(1 - j),
                    0.012,
                    "ff581c",
                    3,
                )
            box(u - 0.108, 2.37, z + 0.154, 0.039, 0.096, 0.012, "ff581c", 3)
    frame(1.5 * side, 0)
    for z in [-14, 14]:
        tube(4.6 * side, 0.003, z, 0.376, 0.04, dark, n=32)
        for i in range(-3, 4):
            box(4.6 * side, 0.024, z + i * 0.088, 0.49, 0.01, 0.029, steel)
        x = 10.23 * side
        # Ribbed cast iron barrel, stepped bonnet and hexagonal operating nut.
        for y, r, h in [
            (0.19, 0.159, 0.09),
            (0.248, 0.171, 0.039),
            (0.292, 0.153, 0.04),
            (0.59, 0.139, 0.57),
            (0.87, 0.164, 0.03),
        ]:
            tube(x, y, z, r, h, "151821", n=24)
        for j in range(20):
            a = j * tau / 20
            tube(x + 0.138 * cos(a), 0.583, z + 0.138 * sin(a), 0.008, 0.536, "262a32", n=5)
        for y, r, h in [
            (0.898, 0.18, 0.037),
            (0.93, 0.193, 0.034),
            (0.96, 0.176, 0.032),
            (0.988, 0.15, 0.031),
            (1.024, 0.122, 0.042),
            (1.062, 0.10, 0.039),
            (1.103, 0.079, 0.049),
            (1.15, 0.057, 0.052),
        ]:
            tube(x, y, z, r, h, "b9bbbc", 7, n=24 if y < 1.15 else 6)
        for j in range(12):
            a = j * tau / 12
            tube(x + 0.153 * cos(a), 0.966, z + 0.153 * sin(a), 0.014, 0.039, steel, n=6)
        for d, r, length in [
            (0.16, 0.073, 0.09),
            (0.209, 0.079, 0.025),
            (0.242, 0.062, 0.046),
            (0.272, 0.03, 0.025),
        ]:
            tube(x - side * d, 0.681, z, r, length, "29272a", axis=0, n=12 if d < 0.27 else 6)
    for j in range(-3, 4):
        x = 4 * side
        z = j * 6.48 + side * 0.7
        box(x, 0.006, z, 0.384, 0.052, 0.384, "14141a")
        tube(x, 0.054, z, 0.181, 0.05, "251518", n=20)
        tube(x, 0.082, z, 0.171, 0.038, "8a2510", n=20)
        for i in range(6):
            for k in range(20):
                quad(
                    [
                        (
                            x + (0.154 - 0.021 * t) * sin(a),
                            0.094 + 0.086 * t,
                            z + (0.154 - 0.021 * t) * cos(a),
                        )
                        for t, a in [
                            (i, tau * k / 20),
                            (i, tau * (k + 1) / 20),
                            (i + 1, tau * (k + 1) / 20),
                            (i + 1, tau * k / 20),
                        ]
                    ],
                    white if i in (2, 4) else "ef4d0b",
                )
        tube(x, 0.61, z, 0.029, 0.02, "8a2510", n=16)


def export(name):
    data = np.array(vertices, dtype="<f4")
    # Smooth adjacent loft sections while retaining hard edges on stamped trim.
    triangles = data[np.array(indices).reshape(-1, 6)[:, :3], :3]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    normals = np.repeat(normals, 4, axis=0)
    if name == "taxi.glb":
        smooth = data[:, 8] >= 5 / 8
        _, groups = np.unique(data[smooth][:, [0, 1, 2, 8]], axis=0, return_inverse=True)
        average = np.zeros((groups.max() + 1, 3))
        np.add.at(average, groups, normals[smooth])
        normals[smooth] = average[groups]
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    binary = bytearray()
    views, accessors = [], []

    def add(array, kind, component=5126):
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": array.nbytes})
        binary.extend(array.tobytes())
        accessors.append(
            {"bufferView": len(views) - 1, "componentType": component, "count": len(array), "type": kind}
        )
        return len(views) - 1

    attrs = {
        "POSITION": add(data[:, :3], "VEC3"),
        "TEXCOORD_0": add(data[:, 3:5], "VEC2"),
        "COLOR_0": add(np.rint(data[:, 5:] * 255).astype("u1"), "VEC4", 5121),
    }
    accessors[attrs["COLOR_0"]]["normalized"] = True
    attrs["NORMAL"] = add(normals, "VEC3")
    accessors[0].update(min=data[:, :3].min(0).tolist(), max=data[:, :3].max(0).tolist())
    primitive = {"attributes": attrs, "indices": add(np.array(indices, dtype="<u4"), "SCALAR", 5125)}
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [primitive]}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    header = json.dumps(doc).encode()
    header += b" " * (-len(header) % 4)
    with (root / name).open("wb") as f:
        f.write(struct.pack("<4sIIII", b"glTF", 2, 28 + len(header) + len(binary), len(header), 0x4E4F534A))
        f.write(header)
        f.write(struct.pack("<I4s", len(binary), b"BIN\0"))
        f.write(binary)


export("broadway.glb")
vertices.clear()
indices.clear()
frame(0, 0)
taxi()
export("taxi.glb")
