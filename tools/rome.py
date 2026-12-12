"""Build the Imperial arena. Requires numpy, Pillow and Python 3.10+."""

import random
from itertools import pairwise
from math import cos, pi, sin, tau
from pathlib import Path

import numpy as np
from mesh_export import export
from PIL import Image, ImageColor, ImageDraw, ImageFont
from rome_light import bake

root = Path(__file__).resolve().parents[1] / "assets/rome"
root.mkdir(exist_ok=True)
random.seed(3231)
r = random.uniform
pick = random.choice
rng = np.random.default_rng(914)
vertices = []
indices = []
smooth = []
ivory = "f4deb7"
bronze = "d69c48"
red = "c82323"
cream = "ffe5b8"
stone = "e3caac"
ash = "b6987e"


def frame(x=0, y=0, z=0, a=0):
    global ox, oy, oz, c, s
    ox, oy, oz, c, s = x, y, z, cos(a), sin(a)


frame()


def face(points, col, kind=0, uv=None):
    i = len(vertices)
    indices.extend([i, i + 1, i + 2, i, i + 2, i + 3])
    rgb = tuple(x / 255 for x in bytes.fromhex(col)) if isinstance(col, str) else col
    for (x, y, z), (u, v) in zip(points, uv or [(0, 0)] * 4):
        vertices.append((ox + x * c + z * s, oy + y, oz - x * s + z * c, u, v, *rgb, kind / 16))


def box(x, y, z, w, h, d, col, kind=0, slope=0):
    p = [
        (x + i * w / 2, y + j * h / 2 + slope * i, z + k * d / 2)
        for k in (-1, 1)
        for j in (-1, 1)
        for i in (-1, 1)
    ]
    for ids in [(0, 2, 3, 1), (4, 5, 7, 6), (0, 4, 6, 2), (1, 3, 7, 5), (2, 6, 7, 3), (0, 1, 5, 4)]:
        face([p[i] for i in ids], col, kind)


def panel(x, y, z, w, h, uv, kind, col="ffffff"):
    u, v, a, b = uv
    face(
        [
            (x - w / 2, y - h / 2, z),
            (x + w / 2, y - h / 2, z),
            (x + w / 2, y + h / 2, z),
            (x - w / 2, y + h / 2, z),
        ],
        col,
        kind,
        [(u, b), (a, b), (a, v), (u, v)],
    )


def field(w, h, n, m):
    return np.asarray(
        Image.fromarray(rng.standard_normal((m, n)).astype("f")).resize((w, h), Image.Resampling.BICUBIC)
    )


details = Image.new("RGB", (2048, 2048))
fonts = Path("/System/Library/Fonts/Supplemental")
serif = str(fonts / "Times New Roman Bold.ttf") if fonts.exists() else "DejaVuSerif-Bold.ttf"


# Hand drawn gold embroidery. A radiant Roman eagle with clasped olive wreath.
def standard():
    banner = Image.new("RGB", (512, 1024), "#aa1112")
    d = ImageDraw.Draw(banner)
    gold = "#ffcc62"
    for i, width in [(13, 6), (25, 3), (44, 3)]:
        d.rectangle((i, i, 511 - i, 1023 - i), outline=gold, width=width)
    for i in range(46):
        for x in (34, 478):
            y = 35 + i * 21
            d.polygon([(x - 6, y), (x, y + 9), (x + 6, y), (x, y - 9)], gold)

    def leaf(x, y, a, w, h):
        d.polygon(
            [
                (x + u * cos(a) - v * sin(a), y + u * sin(a) + v * cos(a))
                for u, v in [(0, -h), (w, 0), (0, h), (-w, 0)]
            ],
            gold,
        )

    for side in (-1, 1):

        def line(pts, width, side=side):
            d.line([(256 + side * x, y) for x, y in pts], gold, width, joint="curve")

        line([(0, 602), (106, 566), (158, 511), (174, 436), (166, 352)], 4)
        for t in np.linspace(0, 1.98, 14):
            x = 256 + side * 172 * sin(t)
            y = 431 + 166 * cos(t)
            leaf(x, y, side * (1.08 - t), 7, 24)
            leaf(x - side * 17 * sin(t), y - 16 * cos(t), side * (2.2 - t), 7, 23)
        for k in range(8):
            line([(22, 426 + k * 4), (94 - k * 6, 367 + k * 10), (140 - k * 9, 325 + k * 18)], 8)
        line([(8, 448), (50, 495), (88, 497)], 9)
        for k in range(3):
            line([(28, 458), (10 + 20 * k, 532)], 12)
        for y in (110, 780, 913):
            line([(13, y), (158, y)], 3)
            leaf(256 + side * 171, y, 0, 7, 11)
    d.ellipse((227, 386, 284, 469), gold)
    d.polygon([(238, 407), (241, 373), (224, 356), (275, 354), (293, 372), (267, 371), (272, 420)], gold)
    for k in range(12):
        a = k * tau / 12
        leaf(256 + 65 * sin(a), 245 + 65 * cos(a), -a, 7, 24)
    d.ellipse((219, 208, 293, 282), fill=gold)
    d.text((256, 684), "SPQR", font=ImageFont.truetype(serif, 112), fill=gold, anchor="mm")
    leaf(256, 847, 0, 19, 48)
    return banner


details.paste(standard(), (1024, 0))


def shade(color, scale):
    return tuple(min(255, round(c * scale)) for c in ImageColor.getrgb(color))


# Bespoke multi-row crowd cutouts, including coloured tunics, shaded
# drapery, head wreaths and upraised arms. Each row is reused at random.
crowd = Image.new("RGB", (1024, 1024))
d = ImageDraw.Draw(crowd)
for j in range(8):
    for i in range(16):
        if r(0, 1) < 0.095:
            continue
        x = i * 64 + 32 + r(-3, 3)
        y = j * 128 + r(37, 68)
        robe = pick(
            [
                "#d5ba91",
                "#c6946c",
                "#f0e0bd",
                "#692122",
                "#462926",
                "#29414e",
                "#733336",
                "#a15e3a",
                "#eee1c4",
            ]
        )
        skin = pick(["#b67e60", "#a6664d", "#d49662", "#82513c"])
        # Keep the full silhouette inside its 64 px cell. Each spectator
        # will have a separate pose, even in the top tier.
        d.ellipse((x - 23, y + 16, x + 23, y + 64), robe)
        d.polygon(
            [(x - 21, y + 35), (x + 22, y + 33), (x + 26, j * 128 + 127), (x - 25, j * 128 + 127)], robe
        )
        side = pick([-1, 1])
        d.polygon([(x - 20, y + 30), (x - 8, y + 37), (x - 19, j * 128 + 124)], shade(robe, 0.61))
        d.polygon([(x + 18, y + 31), (x + 10, y + 38), (x + 17, j * 128 + 124)], shade(robe, 1.21))
        d.arc((x - 17, y + 8, x + 17, y + 36), 15, 170, shade(robe, 0.58), 4)
        for k in range(3):
            d.line([(x - 16 * side + k * 4, y + 25), (x + 12 * side, y + 53 + k * 8)], "#6e4f41", 2)
        if r(0, 1) < 0.42:
            d.line([(x + side * 17, y + 26), (x + side * 23, y + 11), (x + side * 22, y - 26)], skin, 8)
            d.ellipse((x + side * 22 - 6, y - 33, x + side * 22 + 5, y - 20), skin)
        d.ellipse((x - 11, y - 6, x + 11, y + 22), skin)
        d.pieslice((x - 11, y - 6, x + 11, y + 22), 78, 262, shade(skin, 0.69))
        d.pieslice(
            (x - 13, y - 10, x + 13, y + 17), 152, 376, pick(["#322326", "#3a291e", "#d1a259", "#281817"])
        )
        d.line((x - 9, y + 6, x - 2, y + 6), "#442a27", 2)
        d.line((x + 9, y + 6, x + 2, y + 6), "#442a27", 2)
        d.line((x - 5, y + 15, x + 4, y + 15), "#58312c", 2)
details.paste(crowd, (0, 1024))

# Bake cut limestone, porosity, dirt caught in the joints and tangent normals.
# Two stacked 1024 square tiles, one dry sand, one travertine block coursing.
atlas = Image.new("RGB", (2048, 2048))
u, v = np.meshgrid(np.arange(1024, dtype="f"), np.arange(1024, dtype="f"))
for tile in range(2):
    stain = field(1024, 1024, 11, 11)
    marble = field(1024, 1024, 83, 157)
    grit = field(1024, 1024, 1024, 1024)
    erode = field(1024, 1024, 389, 367)
    if tile == 0:
        course = np.floor(v / 128)
        x = u + (course % 2) * 128 + field(1024, 1024, 91, 56) * 1.1
        z = v + field(1024, 1024, 51, 71) * 0.8
        edge = np.minimum(abs(x % 256 - 128), abs((z + 64) % 128 - 64))
        seam = np.clip((edge - 1 + erode + grit * 0.56) / 6, 0, 1)
        pits = np.maximum(0, erode - 1.1) * 1.32
        blocks = np.sin(np.floor((x + 128) / 256) * 23.6 + course * 7)
        relief = seam * 3.7 + marble * 0.56 + grit * 0.26 - pits
        value = 189 + blocks * 12 + stain * 8 + marble * 7 + grit * 7 + seam * 33 - 26 * pits
        value *= 0.45 + 0.55 * seam
    else:
        # Only fine grain repeats. Broad variation lives in the court bake.
        relief = marble * 0.79 + grit * 0.24 + erode * 0.26
        value = 188 + marble * 5 + grit * 11 + erode * 6
    dy, dx = np.gradient(relief)
    norm = np.sqrt(dx * dx + dy * dy + 1)
    packed = np.stack([127 - 127 * dx / norm, 127 - 127 * dy / norm, value], axis=2)
    atlas.paste(Image.fromarray(np.clip(packed, 0, 255).astype("uint8")), (0, tile * 1024))
# Ornamental horizontal relief. Running scrolls, fluted acanthus, egg-and-dart.
d = ImageDraw.Draw(details)
for i in range(8):
    y = 1024 + i * 128
    d.rectangle((1024, y, 2047, y + 127), "#86705c")
    d.rectangle((1024, y + 3, 2047, y + 13), "#ecd6b4")
    d.rectangle((1024, y + 105, 2047, y + 116), "#f6deb4")
    for k in range(16):
        x = 1024 + 64 * k
        d.ellipse((x + 3, y + 22, x + 60, y + 95), "#453b37")
        d.ellipse((x + 7, y + 22, x + 57, y + 88), "#c2a47c")
        d.arc((x + 10, y + 23, x + 54, y + 80), 105, 337, "#f1dfbb", 5)
        d.polygon([(x + 31, y + 29), (x + 46, y + 46), (x + 31, y + 76), (x + 17, y + 46)], "#99806c")
        d.line((x + 31, y + 39, x + 31, y + 74), "#fff0c8", 4)
atlas.crop((0, 0, 1024, 2048)).save(root / "atlas.png")


# Vertex alpha selects limestone, dressed stone, sand, frieze, fabric, crowd,
# marble, gilded bronze and the shaded interiors of the vomitoria.
def bay(i, n, rx, rz):
    a = i * tau / n
    half = pi / n
    dx, dz = rx * cos(a), rz * sin(a)
    frame(rx * sin(a) * cos(half), 0, -rz * cos(a) * cos(half), np.arctan2(-dz, dx))
    return 2 * sin(half) * np.hypot(dx, dz)


def shaft(x, z, sections, n, col=ivory, mode=1):
    start = len(vertices)
    for (y0, r0), (y1, r1) in pairwise(sections):
        for k in range(n):

            def pt(j, h, rad, x=x, z=z, n=n):
                return (x + rad * sin(tau * (j % n) / n), h, z + rad * cos(tau * (j % n) / n))

            face([pt(k, y0, r0), pt(k + 1, y0, r0), pt(k + 1, y1, r1), pt(k, y1, r1)], col, mode)
    smooth.append((start, len(vertices)))


def ledge(w, y, h, d, col, kind=1):
    # Only the front edge and the soffit are visible from arena level.
    face([(-w / 2, y, d), (w / 2, y, d), (w / 2, y + h, d), (-w / 2, y + h, d)], col, kind)
    face([(-w / 2, y, -1.8), (w / 2, y, -1.8), (w / 2, y, d), (-w / 2, y, d)], ash, 1)


def arch(w, y, h, rad, rise, spandrel, depth):
    # Fitted stone arch intrados, spandrels, extruded keystones and voussoirs.
    head = y + h
    spring = head - spandrel - rise
    n = 13
    for k in range(n):
        a, b = k * pi / n, (k + 1) * pi / n

        def p(t, d, z, spring=spring, rad=rad, rise=rise):
            return ((rad + d) * cos(t), spring + (rise + d) * sin(t), z)

        a0, a1 = p(a, 0, 0), p(b, 0, 0)
        face([a1, a0, (a0[0], head, 0), (a1[0], head, 0)], stone)
        face([p(a, 0, 0), p(b, 0, 0), p(b, 0, -depth), p(a, 0, -depth)], "b59980")
        keystone = k == n // 2
        outer = 0.53 if keystone else 0.31
        front = 0.215 if keystone else 0.106
        face(
            [p(a, -0.02, front), p(a, outer, front), p(b, outer, front), p(b, -0.02, front)],
            pick([ivory, stone, "d6bda0", "ead1ac"]),
            1,
        )
        face([p(a, -0.02, front), p(b, -0.02, front), p(b, 0, 0), p(a, 0, 0)], ash, 1)
    for side in (-1, 1):
        edge = w / 2
        width = edge - rad
        box(side * (edge - width / 2), y + h / 2, -depth / 2, width + 0.016, h, depth, stone)
        box(side * (rad + 0.143), (spring + y) / 2, 0.05, 0.3, spring - y, 0.139, ivory, 1)
        box(side * (edge - width / 2), spring - 0.09, 0, width + 0.13, 0.2, 0.45, ivory, 1)


def banner(x, y, z, w, h, seed):
    nx, ny = 8, 10

    def p(i, j):
        a, b = i / nx, j / ny
        return (
            x + (a - 0.5) * w,
            y - b * h + 0.09 * w * (abs(a - 0.5) * 2) ** 3 * b,
            z + 0.048 * w * cos((a * 3 + seed) * tau),
        )

    for i in range(nx):
        for j in range(ny):
            cells = [(i, j + 1), (i + 1, j + 1), (i + 1, j), (i, j)]
            # Red and green store the outward cloth axis in the local bay.
            # Blue distinguishes a top rail from a vertical pole.
            axis = (0.5 + 0.5 * s, 0.5 + 0.5 * c, 1)
            face([p(a, b) for a, b in cells], axis, 4, [(a / nx, b / ny) for a, b in cells])
    # Projecting brackets keep the hem and wind-blown folds clear of the shaft.
    for side in (-1, 1):
        box(x + side * w * 0.25, y + 0.018, z * 0.5, 0.087, 0.102, z, bronze, 7)
    box(x, y + 0.018, z, w * 1.18, 0.083, 0.1, bronze, 7)


for tier in range(2):
    for i in range(40):
        if tier and min(i, 40 - i) < 3:
            continue
        w = bay(i, 40, 31, 51)
        y = 11.5 + tier * 8.6
        arch(w, y, 8.1, w * 0.34, 1.8, 1.1, 2.46)
        x = -w * 0.5
        box(x, y + 0.31, 0.23, 1.18, 0.64, 0.82, stone)
        shaft(x, 0.29, [(y + 0.57, 0.53), (y + 0.86, 0.412), (y + 6.69, 0.337), (y + 6.94, 0.51)], 10)
        box(x, y + 7.02, 0.31, 1.18, 0.24, 1.12, ivory, 1)
        ledge(w + 0.21, y + 7.19, 0.14, 0.49, cream)
        ledge(w + 0.14, y + 7.33, 0.43, 0.36, stone, 3)
        ledge(w + 0.36, y + 7.76, 0.34, 0.67, ivory)
        ledge(w + 0.4, y - 0.66, 0.68, 0.51, ivory)
        if i % 4 == 2:
            banner(x, y + 6.85, 1.31, 1.96, 5.41, i * 0.17)
        if tier and i % 2 == 0:
            box(x, y + 9.41, 0, 0.15, 3.54, 0.15, ash, 1)
            shaft(x, 0, [(y + 11.17, 0.05), (y + 11.4, 0.22), (y + 11.76, 0.01)], 8, bronze, 7)
            axis = (0.5 + 0.5 * s, 0.5 + 0.5 * c, 0)
            for j in range(16):
                for row in range(2):
                    u, v = j / 16, (j + 1) / 16
                    lo, hi = row / 2, (row + 1) / 2
                    uv = [(u, hi), (v, hi), (v, lo), (u, lo)]
                    face([(x + t * 3.9, y + 11.1 - d * 2.38, 0) for t, d in uv], axis, 4, uv)
        if tier == 0:
            # Corinthian capitals, plinth moldings and brass trim in the reveal.
            shaft(
                x,
                0.29,
                [(y + 0.43, 0.54), (y + 0.63, 0.62), (y + 0.73, 0.49), (y + 0.85, 0.54), (y + 0.96, 0.433)],
                12,
            )
            shaft(
                x,
                0.29,
                [(y + 6.35, 0.35), (y + 6.42, 0.45), (y + 6.5, 0.39), (y + 6.82, 0.62), (y + 6.91, 0.64)],
                12,
            )
            for j in range(-2, 3):
                shaft(
                    x + 0.455 * sin(j * 0.57),
                    0.29 + 0.455 * cos(j * 0.57),
                    [(y + 6.47, 0.043), (y + 6.75, 0.134), (y + 6.87, 0.054)],
                    5,
                )
            ledge(w + 0.25, y + 7.68, 0.066, 0.52, bronze, 7)
            for j in range(11):
                box((j - 5) * w / 11, y + 7.16, 0.57, w / 18, 0.17, 0.27, ivory, 1)


# Arena podium and stepped cavea. The densely populated stone benches
# are narrow audience cards with real inter-row parallax.
for i in range(28):
    w = bay(i, 28, 16, 32)
    gate = i % 7 == 0
    if gate:
        arch(w, 0.02, 4.69, w * 0.41, 1.27, 0.69, 2.8)
        panel(0, 2.1, -2.79, w, 4.6, (0, 0, 1, 1), 8)
        for k in range(13):
            box((k - 6) * w * 0.064, 2.05, -1.3, 0.055, 4.25, 0.085, "4c3223", 1)
    else:
        box(0, 2.24, -0.55, w + 0.06, 4.94, 1.13, stone)
    ledge(w + 0.13, 0.04, 0.48, 0.21, ash)
    ledge(w + 0.19, 0.52, 0.13, 0.32, ivory)
    ledge(w + 0.1, 4.19, 0.37, 0.17, stone, 3)
    ledge(w + 0.18, 4.58, 0.19, 0.43, ivory)
    box(-w * 0.5, 2.12, 0.19, 0.82, 4.19, 0.55, ivory)
    box(-w * 0.5, 3.98, 0.21, 1.2, 0.39, 0.86, ivory, 1)
    if i % 2 or min(i, 28 - i) <= 1:
        banner(-w / 2, 4.24, 1.16, 1.31, 2.92, i * 0.61)
    if not gate:
        # Blind niches, inset framed reliefs and projecting marble pilasters.
        if i % 3 != 2:
            for side in [-1, 1]:
                u = side * (w * 0.5 - 0.7)
                box(u, 2.37, 0.115, 0.19, 2.84, 0.28, ash, 1)
                box(u, 2.37, 0.26, 0.083, 2.87, 0.132, ivory, 1)
            for h in [1.02, 3.71]:
                box(0, h, 0.16, w - 1.27, 0.152, 0.21, ivory, 1)
            box(0, 3.55, 0.068, w - 1.59, 0.177, 0.128, stone, 3)
            # Carved sun disc, raised bosses and concentric border.
            for k in range(24):

                def coin(t, rad, z):
                    return (rad * sin(t), 2.32 + rad * cos(t), z)

                a, b = tau * k / 24, tau * (k + 1) / 24
                for rad, depth, rad2, depth2, col in [
                    (0.89, 0.04, 0.79, 0.18, ivory),
                    (0.79, 0.18, 0.72, 0.09, bronze),
                    (0.72, 0.09, 0.01, 0.14, ash),
                ]:
                    face(
                        [
                            coin(a, rad, depth),
                            coin(b, rad, depth),
                            coin(b, rad2, depth2),
                            coin(a, rad2, depth2),
                        ][::-1],
                        col,
                        1,
                    )
                if k % 2 == 0:
                    face(
                        [
                            coin(a - 0.14, 0.21, 0.18),
                            coin(a, 0.71, 0.19),
                            coin(a + 0.14, 0.21, 0.18),
                            coin(a, 0.01, 0.27),
                        ][::-1],
                        bronze,
                        7,
                    )
        else:
            for j in (-1, 1):
                box(j * w * 0.24, 2.43, 0.086, 0.78, 2.26, 0.137, "634b3a", 1)
                for k in (-1, 0, 1):
                    box(j * w * 0.24 + k * 0.236, 2.43, 0.18, 0.081, 2.33, 0.091, "4a3528", 1)
                for h in (1.31, 3.54):
                    box(j * w * 0.24, h, 0.15, 1.04, 0.25, 0.41, ivory, 1)
        # Close the exposed underside of each column with a solid plinth.
        box(-w * 0.5, 0.26, 0.45, 0.99, 0.64, 0.99, ash, 1)
        box(-w * 0.5, 0.55, 0.45, 1.03, 0.15, 1.04, stone, 1)
        shaft(-w * 0.5, 0.48, [(0.51, 0.41), (0.74, 0.35), (3.56, 0.29), (3.64, 0.34), (3.77, 0.43)], 12)
    else:
        for y in (1.02, 2.45):
            box(0, y, -1.21, w * 0.84, 0.114, 0.13, "5f493d", 1)


def seating(i, row, aisle):
    # Join neighbouring bays at their exact ellipse corners. Each step
    # has a riser and a solid tread, including the landing at the arcade.
    def corner(side, level, height):
        angle = (i + side) * tau / 48
        f = min(level, 12) / 12
        rx, rz = 16.95 + 13 * f, 33.4 + 16 * f
        if level == 12:
            rx, rz = 31.4, 51.4
        return (rx * sin(angle), 4.91 + height * 6.22 / 12, -rz * cos(angle))

    frame()
    steps = 2 if aisle else 1
    for j in range(steps):
        level = row + j / steps
        height = level + 1 / steps - 1
        front = [corner(side, level, height) for side in (-0.5, 0.5)]
        bottom = [corner(side, level, height - 1 / steps) for side in (-0.5, 0.5)]
        back = [corner(side, level + 1 / steps, height) for side in (-0.5, 0.5)]
        face(bottom + front[::-1], ash, 1)
        face(front + back[::-1], stone if aisle else "a08b76", 1)
        if aisle and j == 0:
            # The first half-step sits below the adjacent bench on each side.
            for k, side in enumerate((-0.5, 0.5)):
                wall = [front[k], back[k], corner(side, level + 0.5, row), corner(side, level, row)]
                face(wall if k == 0 else wall[::-1], ash, 1)
        if row == 11:
            # Bridge the 48 seating bays to the 40 arches of the gallery.
            face(back + [corner(side, 12, 13) for side in (0.5, -0.5)], ash, 1)


for i in range(48):
    for row in range(12):
        f = row / 12
        y = 4.31 + 6.22 * f
        aisle = i % 6 == 3 and row < 8
        seating(i, row, aisle)
        if aisle:
            continue
        w = bay(i, 48, 16.95 + 13 * f, 33.4 + 16 * f)
        t = pick(range(8))
        u = pick(range(5)) * 0.03125
        seats = round(w / 0.61)
        pitch = w / seats
        for seat in range(seats):
            left = u + seat / 32
            assert left + 1 / 32 <= 0.5
            tile = (left + 0.0006, 0.501 + t / 16, left + 1 / 32 - 0.0006, 0.561 + t / 16)
            # Leave the layout RNG unchanged. Colour stores three stable
            # animation parameters shared by all four corners of the seat.
            seed = (i * 12 + row) * 16 + seat
            motion = tuple((seed * k % 251) / 251 for k in (73, 157, 47))
            panel((seat - (seats - 1) / 2) * pitch, y + 1.05, 0, pitch, 1.59, tile, 5, motion)

# Sand, carved stone coping and tessellated floor. Ice sits flush inside.
frame()
for sign in [-1, 1]:
    box(sign * 18, -0.53, 0, 29.3, 0.96, 69, "ecc080", 2)
    box(0, -0.53, sign * 30, 7.1, 0.96, 12.28, "ecc080", 2)
    box(sign * 3.13, 0.033, 0, 0.59, 0.146, 47.5, cream, 0)
    box(0, 0.033, sign * 23.47, 6.13, 0.146, 0.57, cream, 0)
    box(sign * 3.5, 0.042, 0, 0.18, 0.179, 47.5, red, 1)
    box(0, 0.042, sign * 23.82, 7.13, 0.179, 0.16, red, 1)
    box(sign * 3.9, 0.023, 0, 0.53, 0.137, 48.08, ivory, 9)
    box(0, 0.023, sign * 24.19, 8.33, 0.137, 0.51, ivory, 9)
    for i in range(26):
        z = (i - 12.5) * 1.82
        box(sign * 2.82, 0.055, z, 0.12, 0.148, 1.8, pick([ivory, stone, cream]), 1)
    for i in range(7):
        box((i - 3) * 0.791, 0.055, sign * 23.15, 0.777, 0.147, 0.12, stone, 1)


# Six marble personifications of Victory. Lofted robes, laurel crowns and
# outstretched hands. The near key pair are silhouetted against the gallery.
def monument(px, pz, a):
    frame(px, 0, pz, a)
    for y, w, h, col, material in [
        (0.16, 2.89, 0.43, ash, 0),
        (0.46, 2.72, 0.18, stone, 1),
        (0.62, 2.48, 0.2, ivory, 1),
        (1.24, 2.25, 1.15, stone, 0),
        (1.83, 2.42, 0.14, bronze, 7),
        (1.99, 2.61, 0.22, stone, 3),
        (2.17, 2.81, 0.19, ivory, 1),
    ]:
        box(0, y, 0, w, h, w, col, material)
    for side in (-1, 1):
        box(side * 0.97, 1.27, 1.16, 0.21, 1.17, 0.16, ivory, 1)
        box(side * 1.16, 1.27, 0.97, 0.16, 1.17, 0.21, ivory, 1)
    shaft(0, 0, [(2.2, 1.21), (2.38, 1.13), (2.4, 0.01)], 20, ivory)
    handed = 1 if px < 0 else -1
    start = len(vertices)

    def loft(sections, n=12, rib=0, col=ivory, mode=6):
        rings = []
        for x, y, z, w, d in sections:
            ring = []
            for i in range(n):
                t = tau * i / n
                dr = 1 + rib * cos(t * 10 + y * 1.5)
                ring.append(
                    (handed * (x + w * sin(t) * dr), y + rib * 0.44 * sin(t * 2), z + d * cos(t) * dr)
                )
            rings.append(ring)
        for lower, upper in pairwise(rings):
            for i in range(n):
                face([lower[i - 1], lower[i], upper[i], upper[i - 1]][::handed], col, mode)

    def oval(x, y, z, w, h, d, col=ivory, mode=6, n=10):
        loft(
            [(x, y + sin(t) * h, z, w * cos(t), d * cos(t)) for t in np.linspace(-1.54, 1.54, 7)],
            n,
            0,
            col,
            mode,
        )

    # Contrapposto and weight shifting onto the left knee.
    for leg in [-1, 1]:
        u = leg * 0.29
        f = leg * 0.17
        oval(u, 2.48, f + 0.11, 0.175, 0.175, 0.38)
        loft(
            [
                (u, 2.49, f, 0.155, 0.15),
                (u, 2.7, f, 0.133, 0.135),
                (u, 3.16, f, 0.235, 0.22),
                (u, 3.51, f + 0.14, 0.197, 0.226),
                (u * 0.82, 4.18, 0, 0.31, 0.27),
                (u * 0.81, 4.75, 0, 0.27, 0.32),
            ]
        )
    loft(
        [
            (-0.07, 2.44, -0.19, 0.68, 0.45),
            (-0.09, 2.78, -0.15, 0.64, 0.44),
            (-0.03, 3.34, -0.04, 0.61, 0.53),
            (0.023, 3.85, 0.01, 0.58, 0.46),
            (0.04, 4.44, 0, 0.61, 0.38),
            (0.02, 4.79, 0, 0.51, 0.35),
            (-0.04, 5.17, 0, 0.48, 0.31),
            (-0.06, 5.55, 0.02, 0.62, 0.41),
            (-0.02, 5.88, 0.02, 0.675, 0.39),
            (0, 6.08, -0.022, 0.62, 0.293),
            (0, 6.2, 0, 0.23, 0.22),
        ],
        40,
        0.101,
    )
    loft([(-0.03, 4.78, 0, 0.573, 0.391), (-0.02, 4.91, 0, 0.548, 0.376)], 28, 0.04, bronze, 7)
    loft(
        [
            (-0.49, 2.42, -0.28, 0.62, 0.35),
            (-0.59, 3.37, -0.26, 0.49, 0.31),
            (-0.47, 4.64, -0.17, 0.376, 0.33),
            (-0.62, 5.26, -0.16, 0.23, 0.36),
            (-0.54, 5.96, -0.06, 0.37, 0.39),
            (-0.38, 6.23, -0.02, 0.26, 0.33),
        ],
        32,
        0.14,
    )
    # Garlands overlapping the pleats of the toga.
    for k in range(3):
        loft(
            [
                (
                    -0.51 + u * 1.1,
                    6.1 - 0.98 * u + 0.15 * k - 0.31 * sin(pi * u),
                    0.28 + 0.163 * sin(pi * u),
                    0.18,
                    0.082,
                )
                for u in np.linspace(0, 1, 10)
            ],
            8,
        )
    loft([(0, 5.98, 0, 0.21, 0.21), (0, 6.41, 0, 0.177, 0.185)])
    loft(
        [
            (0, 6.31, 0.185, 0.124, 0.129),
            (0.01, 6.46, 0.081, 0.253, 0.27),
            (0.01, 6.7, 0.055, 0.292, 0.311),
            (0, 6.91, 0.025, 0.268, 0.277),
            (0, 7.04, -0.017, 0.119, 0.157),
        ],
        18,
    )
    oval(0.014, 6.62, 0.349, 0.043, 0.086, 0.055)
    oval(0, 6.469, 0.335, 0.087, 0.014, 0.021)
    for side in (-1, 1):
        oval(0.114 * side, 6.706, 0.332, 0.109, 0.026, 0.032)
        oval(0.107 * side, 6.656, 0.335, 0.047, 0.022, 0.008, ash)
        oval(0.278 * side, 6.61, 0, 0.044, 0.083, 0.052)
    oval(0, 6.87, -0.021, 0.332, 0.247, 0.334)
    for j in range(14):
        t = tau * j / 14
        oval(0.287 * sin(t), 6.89 - 0.094 * abs(sin(t)), 0.28 * cos(t) - 0.025, 0.095, 0.103, 0.088, n=7)
        oval(0.323 * sin(t), 6.94 + 0.042 * cos(t), 0.33 * cos(t), 0.089, 0.057, 0.075, bronze, 7, 7)
    # Raised arm, bent at the elbow, the opposite arm gathered at the waist.
    oval(0.57, 5.94, 0, 0.297, 0.283, 0.32)
    loft(
        [
            (0.59, 5.81, 0, 0.26, 0.24),
            (0.84, 6.01, 0, 0.26, 0.236),
            (1.073, 6.31, 0.024, 0.241, 0.164),
            (1.18, 6.41, 0.076, 0.197, 0.164),
            (1.274, 6.66, 0.12, 0.177, 0.165),
            (1.34, 7.05, 0.16, 0.104, 0.114),
            (1.37, 7.24, 0.18, 0.133, 0.099),
        ]
    )
    oval(1.37, 7.26, 0.18, 0.141, 0.178, 0.088)
    for j in range(4):
        oval(1.295 + j * 0.063, 7.42, 0.18, 0.041, 0.126 - 0.014 * abs(j - 1), 0.047, n=6)
    oval(1.254, 7.285, 0.233, 0.058, 0.106, 0.053)
    loft([(-0.8, 5.05, 0.16, 0.17, 0.15), (-0.79, 5.33, 0.12, 0.203, 0.17), (-0.696, 5.91, 0, 0.245, 0.225)])
    loft(
        [
            (-0.83, 5.015, 0.186, 0.17, 0.11),
            (-0.73, 5.139, 0.27, 0.216, 0.153),
            (-0.439, 5.232, 0.43, 0.183, 0.135),
            (-0.322, 5.298, 0.466, 0.133, 0.125),
        ]
    )
    oval(-0.24, 5.288, 0.48, 0.173, 0.104, 0.11)
    smooth.append((start, len(vertices)))
    # Open wreath formed by gilded pairs of embossed laurel leaves.
    for side in [-1, 1]:
        for k in range(13):
            a = side * k * 0.222

            def leaf_point(t, rad, z):
                return (handed * (1.37 + sin(t) * rad), 7.89 - cos(t) * rad, 0.214 + z)

            for index in [-1, 1]:
                outline = [
                    leaf_point(a - 0.26, 0.47, 0),
                    leaf_point(a, 0.535 + index * 0.051, 0.05),
                    leaf_point(a + 0.197, 0.48 + index * 0.151, 0),
                    leaf_point(a, 0.445 + index * 0.055, 0.05),
                ]
                face(outline, bronze, 7)
                face(outline[::-1], "efa932", 7)

    # A small hemisphere of depth maps around the sculpture estimates
    # contact shade between intersecting folds and recessed facial planes.
    position = np.asarray(vertices[start:])[:, :3]
    position -= position.mean(axis=0)
    visible = np.zeros(len(position))
    for i in range(36):
        az = i * 2.4
        e = i / 36
        h = np.sqrt(1 - e * e)
        depth = position @ np.array([sin(az) * h, e, cos(az) * h])
        u = position @ np.array([cos(az), 0, -sin(az)])
        v = position @ np.array([-sin(az) * e, h, -cos(az) * e])
        sample = (u * 14 + 80).astype(int) + 160 * (v * 14 + 80).astype(int)
        surface = np.full(160**2, -9.0)
        np.maximum.at(surface, sample, depth)
        visible += surface[sample] - depth < 0.039
    for j, weight in enumerate(visible):
        x, y, z, _, v, *attrs = vertices[start + j]
        vertices[start + j] = (x, y, z, weight / 36, v, *attrs)


first_statue = len(vertices)
for side in (-1, 1):
    monument(side * 7.34, -22.5, -side * 0.45)
    monument(side * 7.34, 22.5, pi + side * 0.45)
    monument(side * 11.5, -5, -side * 0.98)

bake(root, details, vertices, indices, first_statue)
export(root / "valley.glb", vertices, indices, smooth_ranges=smooth, compact=True, landscape=True)
