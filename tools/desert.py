"""Build the abandoned quarter, wrecks and wind-sculpted sand in sheet coordinates."""

import random
from itertools import pairwise
from math import cos, dist, pi, sin, tau
from pathlib import Path

import numpy as np
from desert_light import bake
from mesh_export import export
from PIL import Image, ImageDraw, ImageFilter

root = Path(__file__).resolve().parents[1] / "assets/desert"
root.mkdir(exist_ok=True)
random.seed(321)
r = random.uniform
pick = random.choice
rng = np.random.default_rng(74)
# Periodic fractal plaster erosion, with fine aggregate at grazing angles.
field = np.zeros((1024, 1024))
for n in (8, 16, 32, 64, 128, 256, 512, 1024):
    noise = rng.normal(size=(n, n))
    tile = Image.fromarray(np.tile(noise, (3, 3)).astype("f")).resize(
        (3072, 3072), Image.Resampling.BICUBIC
    )
    field += np.asarray(tile)[1024:2048, 1024:2048]
# Generate colour and tangent-space relief from the same weathered surface.
# Long scratches catch the low sun. Small cavities hold dark dust.
pits = Image.new("L", (1024, 1024))
brush = ImageDraw.Draw(pits)
for u, v in rng.integers(0, 1024, size=(7200, 2)):
    w = int(1 + rng.exponential(1.5))
    brush.ellipse(
        (u - w, v - w * 0.64, u + w, v + w * 0.64), int(rng.integers(18, 143))
    )
for u, v in rng.integers(0, 1024, size=(160, 2)):
    brush.line(
        (u, v, u + rng.normal(0, 21), v + rng.normal(0, 12)), int(rng.integers(20, 81))
    )
cavities = np.asarray(pits.filter(ImageFilter.GaussianBlur(0.62)), dtype="f")
albedo = np.clip(226 + field * 11 - 36 * (field < -4.2) - cavities * 0.83, 18, 255)


# Pack roughness variation and albedo alongside tangent XY. Z is
# reconstructed in the shader. Sand uses a separate wind-ripple bake.
def surface(path, height, colour, wear):
    dx = np.roll(height, 1, axis=1) - np.roll(height, -1, axis=1)
    dy = np.roll(height, 1, axis=0) - np.roll(height, -1, axis=0)
    scale = 127.5 / np.sqrt(dx * dx + dy * dy + 1)
    baked = np.stack([127.5 + dx * scale, 127.5 + dy * scale, colour, wear], axis=2)
    # Quantize the noisier channels slightly for PNG compression.
    Image.fromarray(np.clip(np.rint(baked / 6) * 6, 0, 255).astype("uint8")).save(
        root / path
    )


height = field * 0.037 - cavities * 0.007 - 0.17 * (field < -4.2)
surface("grit.png", height, albedo, 128 + field * 19 - cavities)


def windblown_sand():
    # In a 3.77 m tile each texel spans 3.7 mm. Warp the ridgelines in
    # whole periods so the windward slopes meet at the wrap boundary.
    v, u = np.indices(field.shape) * (tau / 1024)
    drift = 2.8 * np.sin(u + 2 * v) + 1.1 * np.sin(3 * u - 4 * v)
    phase = 9 * u - 16 * v + drift + 0.51 * np.sin(6 * u + 5 * v) + 0.051 * field
    ripple = (np.sin(phase) + 0.32 * np.sin(2 * phase)) * (
        0.58 + 0.32 * np.sin(2 * u + v) + 0.13 * np.sin(4 * v - u)
    )

    # Faceted pea gravel collects in patches, with fine chips around the
    # larger stones. Write a height field, not additional scene geometry.
    rand = np.random.default_rng(670)
    chips = np.zeros_like(field)
    pigment = np.zeros_like(field)
    for cx, cy in rand.uniform(0, 1024, (140, 2)):
        spread = rand.uniform(12, 51)
        for x, y in rand.normal((cx, cy), spread, (28, 2)):
            size = 1.2 + 7.5 * rand.random() ** 4
            reach = int(size + 1)
            offsets = np.arange(-reach, reach + 1)
            dx = (offsets - x % 1)[None, :]
            dy = (offsets - y % 1)[:, None]
            angle = rand.uniform(0, tau)
            a = dx * cos(angle) + dy * sin(angle)
            b = (dy * cos(angle) - dx * sin(angle)) * rand.uniform(1, 2)
            edge = np.maximum(np.maximum(abs(a), abs(b)), 0.74 * abs(a + b))
            h = np.clip((size - edge) * 0.68, 0, size * 0.38)
            at = np.ix_(
                (int(np.floor(y)) + offsets) % 1024,
                (int(np.floor(x)) + offsets) % 1024,
            )
            pigment[at] = np.where(h > chips[at], rand.uniform(-99, 38), pigment[at])
            chips[at] = np.maximum(chips[at], h)

    # Cast tiny shadows along the same sun vector as the ground lightmap.
    shade = np.zeros_like(field)
    for step in range(1, 9):
        caster = np.roll(chips, (step, round(-0.34 * step)), axis=(0, 1))
        shade = np.maximum(shade, caster - chips - 0.38 * step)
    sand_height = ripple * 1.08 + field * 0.029 + chips
    tone = 217 + field * 5.1 + 14 * ripple + pigment - 92 * np.minimum(1, shade)
    return sand_height, tone


# Store fractured concrete in the spare channel of the sand tile. Branches
# taper to hairlines. Stamp into neighbouring periods before filtering so
# a fracture that crosses a UV seam continues on the other side.
def fracture_tile():
    rand = random.Random(891)
    cracks = Image.new("L", (3072, 3072))
    pen = ImageDraw.Draw(cracks)

    def split(x, y, angle, steps, width):
        for i in range(steps):
            angle += rand.uniform(-0.66, 0.66)
            stride = rand.uniform(3, 14)
            u, v = x + stride * cos(angle), y + stride * sin(angle)
            thickness = max(1, round(width * (1 - i / steps)))
            for dx in (0, 1024, 2048):
                for dy in (0, 1024, 2048):
                    pen.line((x + dx, y + dy, u + dx, v + dy), 255, thickness)
            if thickness > 2 and rand.random() < 0.17:
                split(u, v, angle + rand.choice((-1, 1)), rand.randint(4, 15), 2)
            x, y = u, v

    for _ in range(32):
        split(rand.randrange(1024), rand.randrange(1024), rand.random()*tau,
              rand.randint(13, 53), rand.randint(3, 7))

    def blur(radius):
        return np.asarray(cracks.filter(ImageFilter.GaussianBlur(radius)), dtype="f")[
            1024:2048, 1024:2048
        ]

    # A shallow pale bevel flanks the darker recessed fracture.
    return 126 + 0.54 * blur(3.4) - 0.94 * blur(0.72)


surface("relief.png", *windblown_sand(), fracture_tile())

# Independent stream keeps fine detailing from shifting the district layout.
fine = random.Random(647)
vertices = []
indices = []


def frame(x=0, z=0, yaw=0, roll=0, pitch=0):
    global origin, rotation
    origin = np.array([x, 0, z])
    a, b = cos(yaw), sin(yaw)
    c, d = cos(roll), sin(roll)
    e, f = cos(pitch), sin(pitch)
    rotation = (
        np.array([[a, 0, b], [0, 1, 0], [-b, 0, a]])
        @ np.array([[c, -d, 0], [d, c, 0], [0, 0, 1]])
        @ np.array([[1, 0, 0], [0, e, -f], [0, f, e]])
    )


frame()


def face(points, color, brightness=1):
    p = np.array(points) @ rotation.T + origin
    i = len(vertices)
    indices.extend((i, i + 1, i + 2, i, i + 2, i + 3))
    rgb = tuple(
        np.clip(
            (np.frombuffer(bytes.fromhex(color), dtype="u1") / 255) ** 2 * brightness,
            0,
            1,
        )
    )
    # Project UVs continuously across adjoining faces, including the sand.
    vertices.extend((*pos, 0, 0, *rgb, 1) for pos in p)


def bevel(x, y, z, w, h, l, col, b=0.045):
    # Chamfered sheet metal with a narrow highlight along the folded edges.
    b = min(b, w * 0.21, h * 0.21, l * 0.21)
    rings = []
    for dy, inset in [(-h / 2, b), (-h / 2 + b, 0), (h / 2 - b, 0), (h / 2, b)]:
        a, c = w / 2 - inset, l / 2 - inset
        rings.append(
            [
                (x + u, y + dy, z + v)
                for u, v in [
                    (a - b, c),
                    (a, c - b),
                    (a, -c + b),
                    (a - b, -c),
                    (-a + b, -c),
                    (-a, -c + b),
                    (-a, c - b),
                    (-a + b, c),
                ]
            ]
        )
    for i, ring in enumerate(rings):
        for k in range(8):
            if i:
                face(
                    [rings[i - 1][k - 1], rings[i - 1][k], ring[k], ring[k - 1]],
                    col,
                    1.32 if i == 3 else 1.0,
                )
            if i in (0, 3):
                mid = (x, ring[k][1], z)
                face(
                    [mid, ring[k - 1], ring[k], mid]
                    if i
                    else [mid, ring[k], ring[k - 1], mid],
                    col,
                )


def box(x, y, z, w, h, l, col, tilt=0):
    points = [
        (x + i * w / 2, y + j * h / 2 + k * tilt, z + k * l / 2)
        for k in (-1, 1)
        for j in (-1, 1)
        for i in (-1, 1)
    ]
    for ids in [
        (0, 2, 3, 1),
        (4, 5, 7, 6),
        (0, 4, 6, 2),
        (1, 3, 7, 5),
        (2, 6, 7, 3),
        (0, 1, 5, 4),
    ]:
        face([points[i] for i in ids], col)


def rod(a, b, radius, col, n=6, end=None):
    a, b = np.array(a), np.array(b)
    axis = (b - a) / dist(a, b)
    u = np.cross(axis, [1, 0, 0] if abs(axis[0]) < 0.9 else [0, 1, 0])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    if radius > 0.075 and abs(origin[0]) < 9 and abs(origin[2]) < 23:
        n = 14 if radius > 0.29 else 8
    if radius < 0.055:
        n = min(n, 4)
    ring = [u * cos(t * tau / n) + v * sin(t * tau / n) for t in range(n)]
    for i, q in enumerate(ring):
        p = ring[i - 1]
        h = radius if end is None else end
        face([a + p * radius, a + q * radius, b + q * h, b + p * h], col)
        if radius > 0.07:
            face([a, a + q * radius, a + p * radius, a], col)
            face([b, b + p * h, b + q * h, b], col)


ash = "322c29"
iron = "51453a"
rust = "94512d"
sand = "d6a369"
steel = "706557"
black = "1b1b1b"
sides = (-1, 1)


def tank():
    # Collapsed suspension, missing skirt panels and loose tread plates.
    bevel(0, 0.85, 0, 2.7, 0.85, 5.7, iron)
    bevel(0, 1.29, 0, 3.28, 0.38, 5.8, "857151")
    bevel(0, 1.04, 3.0, 3.14, 0.32, 0.58, iron)
    for j in range(9):
        x = (j - 4) * 0.34
        bevel(x, 1.17, 3.18, 0.319, 0.34, 0.38, fine.choice([steel, iron, ash]))
        rod((x, 1.21, 3.34), (x, 1.21, 3.406), 0.045, ash, 8)
    for side in sides:
        for j in range(9):
            t = j * pi / 8
            box(
                side * 1.41,
                0.54 + 0.47 * cos(t),
                2.83 + 0.46 * sin(t),
                0.65,
                0.11,
                0.137,
                ash,
                0.055 * cos(t),
            )
            rod(
                (side * 1.1, 0.54 + 0.47 * cos(t), 2.83 + 0.46 * sin(t)),
                (side * 1.78, 0.54 + 0.47 * cos(t), 2.83 + 0.46 * sin(t)),
                0.059,
                iron,
                8,
            )
        rod((side * 1.13, 1.43, 2.98), (side * 1.13, 1.43, 3.15), 0.147, ash, 20)
        rod((side * 1.13, 1.43, 3.15), (side * 1.13, 1.43, 3.18), 0.112, steel, 20)
    for s in sides:
        x = s * 1.41
        for j in range(7):
            z = (j - 3) * 0.82
            y = 0.51 + 0.18 * (abs(j - 3) == 3)
            rod((x - 0.26, y, z), (x + 0.26, y, z), 0.4, black, 14)
            rod((x + s * 0.26, y, z), (x + s * 0.3, y, z), 0.32, iron, 12)
            rod(
                (x + s * 0.3, y, z),
                (x + s * 0.34, y, z),
                0.14,
                pick([rust, ash, steel]),
                8,
            )
            for k in range(8):
                t = k * tau / 8
                u, v = y + 0.235 * sin(t), z + 0.235 * cos(t)
                rod((x + s * 0.30, u, v), (x + s * 0.344, u, v), 0.038, steel, 6)
        for j in range(26):
            z = (j - 12.5) * 0.236
            h = max(abs(z) - 2.33, 0)
            box(
                x,
                0.09 + h * 0.85,
                z,
                0.69,
                0.13,
                0.217,
                ash,
                h * 0.19 * (1 if z > 0 else -1),
            )
            box(x + s * 0.35, 0.097 + h * 0.85, z, 0.048, 0.086, 0.12, steel)
            if j < 22 or s == 1:
                box(
                    x,
                    1.12 - 0.45 * h,
                    z,
                    0.69,
                    0.12,
                    0.22,
                    pick([ash, iron]),
                    -0.07 * h,
                )
        for j in range(8):
            if j in [2, 5] and s < 0:
                continue
            z = j * 0.69 - 2.38
            bevel(
                s * 1.72,
                1.15,
                z,
                0.14,
                0.59,
                0.66,
                pick([iron, "8b744e", steel]),
                r(-0.12, 0.08),
            )
            box(s * 1.8, 1.36, z, 0.045, 0.058, 0.43, ash)
    for j in range(12):
        box(0, 1.51, -2.5 + j * 0.091, 2.1, 0.07, 0.056, black)
    rod((0, 1.44, 0.14), (0, 1.78, 0.14), 1.12, black, 12)
    rod((0.1, 1.71, 0.28), (0.18, 2.38, 0.18), 1.55, "786748", 10, 1.02)
    for j in range(10):
        t = j * tau / 10
        rod(
            (1.46 * sin(t), 1.78, 0.28 + 1.46 * cos(t)),
            (1.04 * sin(t) + 0.13, 2.31, 0.18 + 1.04 * cos(t)),
            0.043,
            iron,
        )
    rod((-0.34, 2.38, 0.3), (-0.34, 2.5, 0.3), 0.43, black, 12)
    rod((-0.34, 2.49, -0.08), (-0.35, 2.52, -0.21), 0.42, iron, 12)
    rod((0, 2, 1), (-1.17, 1.24, 4.83), 0.124, ash, 10)
    rod((0, 2, 1), (-0.39, 1.75, 2.28), 0.26, steel, 10)
    rod((-1.11, 1.28, 4.66), (-1.21, 1.22, 4.96), 0.17, iron, 10)
    for i in range(4):
        box(-0.87 + i * 0.55, 1.84, -1.11, 0.52, 0.55, 0.52, pick([iron, ash, rust]))
    # Torn side panels, fasteners, exposed grilles and loops of bent tubing.
    for side in sides:
        for i in range(7):
            z = i * 0.71 - 2.14
            bevel(
                side * 1.33, 1.55, z, 0.49, 0.19, 0.64, fine.choice([ash, steel, iron])
            )
            for d in [-0.2, 0.2]:
                rod(
                    (side * 1.78, 1.29, z + d), (side * 1.83, 1.29, z + d), 0.033, steel
                )
        for i in range(4):
            x = side * (0.32 + i * 0.24)
            box(x, 1.52, 2.6, 0.16, 0.055, 0.43, ash)
            for k in range(5):
                box(x, 1.56, 2.44 + k * 0.075, 0.143, 0.025, 0.026, steel)
        for j in range(3):
            prev = None
            for i in range(14):
                t = i / 13
                pt = (
                    side * (1.05 + 0.38 * sin(pi * t)),
                    2.13 - 0.31 * sin(pi * t) + j * 0.05,
                    -0.93 + t * 1.82,
                )
                if i:
                    rod(prev, pt, 0.031, ash, 5)
                prev = pt
    for i in range(28):
        t = tau * i / 28
        x, z = 0.18 + 0.88 * sin(t), 0.18 + 0.88 * cos(t)
        rod((x, 2.36, z), (x, 2.423, z), 0.037, steel)
    for i in range(8):
        t = i * 0.085 + 0.32
        a = (-1.17 * t, 2 - 0.76 * t, 1 + 3.83 * t)
        b = (a[0] - 0.012, a[1] - 0.008, a[2] + 0.039)
        rod(a, b, 0.143, iron, 24)
    bevel(0.49, 2.49, 0.29, 0.48, 0.24, 0.53, iron)
    for i in range(6):
        box(0.49, 2.62, 0.1 + i * 0.07, 0.42, 0.025, 0.03, steel)
    rod((0.76, 2.2, -0.3), (1.1, 3.66, -1.2), 0.018, black)


frame(-7.42, 9, 1.22, -0.155, 0.08)
tank()
frame(-6.35, -17, 0.83, 0.12, 0.04)
tank()
frame(8.5, 22, -0.24, 0.04, -0.04)
tank()

# Split aircraft shell. Leave the cabin doorway and several panes open.
frame(7.77, -3.8, -1.74, -0.275, 0.085)
glass = "527884"
sections = [
    (-4, 0.54, 0.53, 1.68),
    (-2.9, 1.21, 1.13, 1.53),
    (-1.7, 1.38, 1.36, 1.48),
    (0.75, 1.38, 1.38, 1.46),
    (1.99, 1.25, 1.27, 1.39),
    (2.83, 1.12, 0.83, 1.08),
    (3.62, 0.74, 0.49, 0.91),
    (3.86, 0.27, 0.25, 1.0),
    (3.91, 0.007, 0.007, 1.0),
]


def point(k, i):
    j = min(int(k), len(sections) - 2)
    t = k - j
    a, b, c, d = [
        np.array(sections[min(max(idx, 0), len(sections) - 1)])
        for idx in (j - 1, j, j + 1, j + 2)
    ]
    z, w, h, y = b + 0.5 * t * (
        c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))
    )
    t = tau * (i - 0.5) / 12
    return (w * sin(t), y + h * cos(t), z)


shell_start = len(vertices)
for k in range(len(sections) - 1):
    for i in range(12):
        window = k in (3, 4, 5) and i in (1, 2, 3, 9, 10, 11)
        if k == 2 and i in (2, 3, 4, 8, 9, 10):
            continue
        col = (
            pick([glass, "364854", "41545c"])
            if window
            else pick(
                ["82775e", "6b6850", "82775e", "78684f"]
                if k > 1
                else [ash, iron, black]
            )
        )
        # Broad windshield, narrow side glazing and a buckled metal nose.
        if window and (k == 5 or i in (3, 9)):
            window = False
            col = "77694e" if k != 5 else "605948"
        for u in range(4):
            for v in range(4):
                a, b = k + u / 4, i + v / 4
                if (
                    window
                    and (k, i) in [(4, 10), (3, 2), (4, 1)]
                    and fine.random() < 0.8
                ):
                    continue
                face(
                    [
                        point(a, b),
                        point(a + 0.25, b),
                        point(a + 0.25, b + 0.25),
                        point(a, b + 0.25),
                    ],
                    col,
                )
            if not window:
                rod(point(k, i + u / 4), point(k, i + (u + 1) / 4), 0.018, iron, 5)
                if i not in (0, 6):
                    x, y, z = point(k, i + u / 4)
                    rod(
                        (x, y, z),
                        (x + (0.04 if i < 6 else -0.04), y, z),
                        0.021,
                        steel,
                        5,
                    )
        if window or k == 2:
            for j in range(4):
                a = j / 4
                rod(point(k + a, i), point(k + a + 0.25, i), 0.035, ash)
                rod(point(k, i + a), point(k, i + a + 0.25), 0.035, ash)
        if k == 2 and i in (1, 5, 7, 11):
            rod(point(k, i), point(k + 1, i), 0.06, steel)
shell = (shell_start, len(vertices))
for j in range(14):
    a = 2.52 + j * 0.09
    rod(point(3.02, a), point(3.96, a), 0.014, ash, 5)
for j in range(6):
    for i in range(12):
        a, b = 5 + j / 6, i + 0.5
        rod(point(a, b), point(a, b + 0.3), 0.02, steel, 5)
for side in sides:
    bevel(side * 1.32, 1.51, 1.23, 0.08, 0.105, 0.45, steel)
    for i in range(5):
        bevel(side * 1.335, 1.21 + i * 0.04, 1.46, 0.075, 0.021, 0.56, ash)
    rod((side * 0.74, 1.75, 2.76), (side * 0.33, 1.95, 2.66), 0.028, ash, 8)
    for j in range(12):
        t = j / 12
        rod(
            (side * (1.27 - 0.32 * t), 1.43, 1.98 + t),
            (side * (1.27 - 0.32 * t), 1.43, 2.03 + t),
            0.026,
            steel,
            6,
        )

for side in sides:
    bevel(side * 1.28, 0.74, -0.5, 0.18, 0.15, 2.53, iron)
    bevel(side * 1.23, 2.29, -0.5, 0.12, 0.12, 2.53, steel)
    for j in range(3):
        z = -1.58 + j * 1.13
        rod((side * 1.2, 0.69, z), (side * 1.62, 0.38, z), 0.042, steel)
    rod((side * 1.62, 0.38, -1.58), (side * 1.62, 0.38, 0.68), 0.045, iron)
    for j in range(11):
        x = side * (0.98 - 0.055 * j)
        box(x, 2.62, -1.68 + j * 0.142, 0.3, 0.46, 0.081, ash, -0.046)
    for j in range(3):
        bevel(side * 0.59, 1.0, -1.4 + j * 0.78, 0.59, 0.16, 0.63, ash)
        bevel(side * 0.86, 1.34, -1.4 + j * 0.78, 0.14, 0.68, 0.62, black)
    rod((side * 0.57, 1.74, 2.98), (side * 0.18, 1.81, 3.21), 0.018, black)
    rod((side * 0.27, 0.95, 3.82), (side * 0.28, 0.95, 3.92), 0.104, steel, 12)
for j in range(5):
    rod((0, 3.13 + j * 0.1, -0.45), (0, 3.19 + j * 0.1, -0.45), 0.27, steel, 14)
for i in range(10):
    a = tau * i / 10
    rod(
        (0.27 * sin(a), 3.38, -0.45 + 0.27 * cos(a)),
        (0.46 * sin(a), 3.64, -0.45 + 0.46 * cos(a)),
        0.043,
        iron,
    )

box(0, 0.68, -0.4, 2, 0.13, 3.3, black)
box(0, 1.3, -0.32, 0.18, 1.6, 2.35, ash)
for s in sides:
    rod((s * 0.62, 2.72, -2.46), (s * 0.62, 2.72, 0.43), 0.42, iron, 12)
    rod((s * 0.62, 2.72, -2.5), (s * 0.62, 2.72, -2.65), 0.31, black, 12)
    rod((s * 0.61, 0.7, 1.24), (s * 1.66, 0.32, 1.45), 0.09, iron)
    rod((s * 1.53, 0.35, 1.45), (s * 1.84, 0.35, 1.45), 0.39, black, 12)
rod((0, 2.84, -0.45), (0, 3.69, -0.45), 0.17, ash, 10)
for i in range(4):
    t = i * pi / 2 + 0.2

    def blade(u, v, h, t=t):
        return (u * sin(t) + v * cos(t), 3.62 - h, -0.45 + u * cos(t) - v * sin(t))

    length = [5, 3.4, 6.2, 2.3][i]
    for a, b in pairwise(np.linspace(0.13, length, 18)):
        p = [
            blade(u, v, max(0, u - 1.6) ** 2 * 0.123)
            for u, v in [(a, -0.18), (b, -0.18), (b, 0.18), (a, 0.18)]
        ]
        face(p, ash)
        face(p[::-1], iron)
        rod(p[0], p[1], 0.026, steel, 5)
        rod(p[2], p[3], 0.028, iron, 5)
    rod(blade(0, 0, 0), blade(1.6, 0, 0), 0.066, steel)
frame(11.27, -3.17, -1.08, 0.18)
rod((0, 1.36, 0), (0, 0.74, -5.7), 0.57, iron, 10, 0.19)
rod((0, 0.68, -5.5), (0, 2.62, -6.15), 0.49, "59533e", 6, 0.24)
for i in range(4):
    t = i * pi / 2 + 0.37
    rod((-0.46, 2.23, -6), (-0.46, 2.23 + sin(t), -6 + cos(t)), 0.058, ash, 4)

wreck_end = len(vertices)
plaster = ["b69470", "d9bc93", "caa375", "ab8163", "d4b588"]


# Faded canvas shop awnings and woven balcony runners give the street a
# history at eye level. Use a separate random stream for façade details.
cloth = random.Random(1909)


def frontage(floors):
    dye = cloth.choice(["962f1e", "aa3d25", "1b6462", "34515a", "953421"])
    if cloth.random() < 0.72:
        width = cloth.uniform(3.6, 6.4)
        center = cloth.uniform(-1.24, 1.24)
        for s in sides:
            x = center + s * width / 2
            rod((x, 2.52, 3.47), (x, 2.02, 5.37), 0.041, iron, 5)
            rod((x, 0.24, 5.37), (x, 2.02, 5.37), 0.045, iron, 5)
        rod(
            (center - width / 2, 2.02, 5.37),
            (center + width / 2, 2.02, 5.37),
            0.039,
            iron,
        )

        def canopy(i, j):
            u = i / 19
            v = j / 5
            return (
                center + (u - 0.5) * width,
                2.53
                - 0.52 * v
                - 0.18 * sin(v * pi)
                + 0.04 * cos(u * 19 * pi)
                - 0.11 * sin(pi * u),
                3.51 + v * 1.86,
            )

        for i in range(19):
            fabric = dye if i % 3 else "d0ae7e"
            intact = cloth.choice([5, 5, 5, 4, 3])
            for j in range(intact):
                q = [
                    canopy(i, j),
                    canopy(i, j + 1),
                    canopy(i + 1, j + 1),
                    canopy(i + 1, j),
                ]
                face(q, fabric)
                face(q[::-1], fabric, 0.56)
            a, b = canopy(i, intact), canopy(i + 1, intact)
            h = cloth.uniform(0.12, 0.29) if intact == 5 else cloth.uniform(0.4, 1.02)
            face(
                [
                    a,
                    (a[0] - 0.05, a[1] - h, a[2] + 0.1),
                    (b[0] - 0.06, b[1] - h * 0.83, b[2] + 0.1),
                    b,
                ],
                fabric,
            )
    for j in range(1, floors):
        if cloth.random() < 0.45:
            continue
        x = cloth.choice([-1.25, 1.25])
        y = j * 3 + 1.18
        # Carved wood screen around a recessed opening.
        for k in range(6):
            box(x - 0.62 + k * 0.246, y + 0.59, 3.62, 0.048, 1.26, 0.053, iron)
        for k in range(3):
            box(x, y + k * 0.6, 3.62, 1.41, 0.057, 0.067, iron)
        for k in range(8):
            t = k / 8
            x1 = x - 0.81 + 1.62 * t
            x2 = x1 + 0.203
            a = 3.64 + 0.045 * sin(k * 2)
            b = 3.64 + 0.045 * sin((k + 1) * 2)
            for v, w, c in [
                (0, 0.09, "ddbc8c"),
                (0.09, 1.36, dye),
                (1.36, 1.45, "c2914d"),
                (1.45, 1.68, dye),
            ]:
                face(
                    [
                        (x1, y - v, a),
                        (x1, y - w, a + 0.05),
                        (x2, y - w, b + 0.05),
                        (x2, y - v, b),
                    ],
                    c,
                )
    # Loops of slack service cable break the rigid horizontal floor lines.
    for h in [3.07, 3.35]:
        prev = (-4.9, h, 3.74)
        for i in range(1, 13):
            t = i / 12
            pt = (-4.9 + 9.8 * t, h - 0.52 * sin(t * pi), 3.75 + 0.14 * sin(t * 6))
            rod(prev, pt, 0.019, ash, 3)
            prev = pt


def ruin(floors):
    frontage(floors)
    col = pick(plaster)
    side = pick(sides)
    for j in range(floors):
        y = 3 * j
        cut = max(0, j - floors + 3) * r(0.75, 1.63)
        w = 10 - cut
        box(-side * cut / 2, y + 0.1, 0, w, 0.26, 7, steel)
        box(-side * cut / 2, y + 0.13, 3.53, w, 0.29, 0.18, col)
        box(0, y + 1.5, -3.32, 9.9, 3, 0.25, iron)
        for s in sides:
            if s != side or cut < 1:
                for z in [-2.32, 0, 2.32]:
                    box(s * 4.83, y + 0.49, z, 0.31, 0.98, 2.32, col)
                    box(s * 4.83, y + 2.64, z, 0.31, 0.72, 2.32, col)
                    for edge in sides:
                        box(s * 4.83, y + 1.63, z + edge * 0.86, 0.31, 1.3, 0.6, col)
                    box(s * 4.94, y + 0.95, z, 0.46, 0.12, 1.32, steel)
                    if j % 2:
                        box(s * 4.57, y + 1.57, z, 0.05, 1.52, 1.24, ash)
            else:
                for m in range(8):
                    z = -3 + m * 0.8
                    rod(
                        (s * 4.24, y, z),
                        (s * 4.97, y + 0.48 * sin(z), z + 0.2),
                        0.025,
                        iron,
                        5,
                    )
            box(s * 2.4, y + 1.5, 0, 0.25, 3, 6, ash)
        for k in range(4):
            x = (k - 1.5) * 2.5
            if x * side > 5 - cut:
                for m in range(7):
                    u = x + r(-1, 1)
                    rod(
                        (u, y, 3.3),
                        (u + r(-0.6, 0.6), y + r(0.32, 2.4), 3.3 + r(-0.32, 0.32)),
                        0.028,
                        ash,
                        4,
                    )
                continue
            paint = col if x * side < 4 - cut else steel
            box(x - 0.94, y + 1.5, 3.34, 0.64, 3, 0.38, paint)
            box(x + 0.94, y + 1.5, 3.34, 0.64, 3, 0.38, paint)
            box(x, y + 2.68, 3.34, 1.26, 0.64, 0.38, paint)
            if j:
                box(x, y + 0.55, 3.34, 1.26, 1.1, 0.38, paint)
                box(x, y + 1.1, 3.55, 1.45, 0.115, 0.25, "e6c69b")
            if random.random() < 0.47:
                box(x, y + 1.63, 3.12, 1.32, 1.52, 0.12, pick([black, ash, "364144"]))
                box(x, y + 1.65, 3.25, 0.055, 1.52, 0.12, steel)
            if fine.random() < 0.4:
                box(x - 0.59, y + 1.72, 3.57, 0.063, 1.41, 0.075, iron)
                box(x + 0.59, y + 1.72, 3.57, 0.063, 1.41, 0.075, iron)
                box(x, y + 2.36, 3.57, 1.26, 0.085, 0.09, iron)
                for m in range(fine.randrange(5)):
                    box(x, y + 2.26 - 0.112 * m, 3.58, 1.17, 0.092, 0.068, steel)
            if fine.random() < 0.29:
                box(x + 0.85, y + 2.24, 3.76, 0.73, 0.44, 0.43, "a19a81")
                for m in range(6):
                    box(x + 0.83, y + 2.11 + 0.052 * m, 3.986, 0.55, 0.024, 0.02, ash)
                rod((x + 1.23, y + 2.24, 3.68), (x + 1.23, y - 0.24, 3.68), 0.038, iron)
            if j and random.random() < 0.21:
                box(x, y + 0.23, 4, 2.54, 0.17, 1.34, col)
                for m in range(8):
                    box(x - 1.16 + m * 0.33, y + 0.68, 4.6, 0.04, 0.89, 0.045, ash)
                box(x, y + 1.12, 4.6, 2.55, 0.06, 0.06, iron)
        # Exposed brickwork and spalled edges on the missing bay.
        if cut > 1:
            for row in range(10):
                for m in range(fine.randrange(1, 5)):
                    u = side * (2.3 + 0.29 * m - 0.14 * (row % 2))
                    box(
                        u,
                        y + 0.14 + row * 0.19,
                        3.48,
                        0.276,
                        0.176,
                        0.23,
                        fine.choice(["966448", "815b48", steel]),
                        fine.uniform(-0.04, 0.04),
                    )
        if cut > 1:
            box(side * (5 - cut), y + 0.28, 2, 1.85, 0.24, 2.9, steel, -0.72)
            for m in range(10):
                box(
                    side * (5 - cut) + r(-0.72, 0.72),
                    y + r(0.22, 0.63),
                    r(1, 3.7),
                    0.4,
                    r(0.18, 0.53),
                    0.48,
                    pick(plaster),
                    r(-0.18, 0.18),
                )
    box(-side * 2, y + 3, 0, 5.9, 0.23, 6.92, col)
    # Jagged remains of a roof parapet.
    for j in range(22):
        x = -side * 2 - 2.77 + j * 0.265
        height = int(2 + 2 * sin(j * 0.37) + fine.random() * 2)
        if height:
            box(x, y + 3.05 + 0.12 * height, 3.35, 0.26, 0.24 * height, 0.24, col)
        if j % 4 == 0:
            rod(
                (x, y + 3, 3.26),
                (x + fine.uniform(-0.44, 0.44), y + 4.47, 3.2),
                0.025,
                iron,
                5,
            )

    if random.random() < 0.7:
        rod((-side * 3, y + 3, 1), (-side * 3, y + 4.57, 1), 0.83, ash, 12)
        rod((-side * 3, y + 4.57, 1), (-side * 3, y + 4.72, 1), 0.86, iron, 12)
    for m in range(2):
        x = -side * r(1, 4)
        rod((x, y + 3, 2), (x, y + 5.7, 2), 0.036, ash)
        for h in [4.8, 5.4]:
            box(x, y + h, 2, 1.28, 0.04, 0.04, ash)


for s in sides:
    for j in range(-2, 3):
        frame(s * r(16, 21), j * 11.8, -s * pi / 2 + r(-0.1, 0.1))
        ruin(random.randint(2, 5))
    for x in [-12, 0, 12]:
        frame(x + s * 2, s * r(35, 41), 0 if s < 0 else pi)
        floors = random.randint(2, 4)
        ruin(2 if x == 0 else floors)
frame()
for s in sides:
    for j in range(30):
        x, z = r(-65, 65), s * r(46, 79)
        box(x, 4, z, r(5, 12), r(8, 19), 8, pick(plaster))


# The central skyline is visible along the entire length of the ice.
# Open ring strips keep hidden end caps out of the bake and draw.
def lathe(x, z, profile, count, ribs=False):
    for (y, radius, colour), (top, end, _) in pairwise(profile):

        def point(i, h, size):
            t = i * tau / count
            scale = size * (1.023 if ribs and i % 2 else 1)
            return (x + scale * sin(t), h, z + scale * cos(t))

        for i in range(count):
            face(
                [
                    point(i, y, radius),
                    point(i + 1, y, radius),
                    point(i + 1, top, end),
                    point(i, top, end),
                ],
                colour,
            )


def arcade(x, z, radius, bottom, count, w, h):
    # Silhouetted pointed openings with a limestone archivolt.
    for i in range(count):
        t = i * tau / count

        def at(u, v, t=t):
            return (
                x + radius * sin(t) + u * cos(t),
                bottom + v,
                z + radius * cos(t) - u * sin(t),
            )

        for j in range(-3, 3):
            a, b = j / 3, (j + 1) / 3

            def peak(q):
                return h * (1 - 0.36 * abs(q) ** 1.5)

            face(
                [at(w * a, 0), at(w * b, 0), at(w * b, peak(b)), at(w * a, peak(a))],
                "17161a",
            )
            face(
                [
                    at(w * a, peak(a)),
                    at(w * b, peak(b)),
                    at(w * b, peak(b) + 0.17),
                    at(w * a, peak(a) + 0.17),
                ],
                "f6cc85",
            )


for x, z, h in [(-6, -44, 23), (21, -37, 19), (-19, 35, 22)]:
    lathe(
        x,
        z,
        [
            (0, 1.81, "ceb28b"),
            (h - 6, 1.31, steel),
            (h - 5.55, 1.99, sand),
            (h - 5.27, 1.99, iron),
            (h - 5.26, 1.18, "dcb88a"),
            (h - 2.3, 1.1, steel),
            (h - 1.8, 1.68, sand),
            (h - 1.53, 1.68, iron),
            (h - 1.52, 0.92, "c99565"),
            (h, 0.92, sand),
            (h + 0.18, 1.12, "38535a"),
            (h + 0.83, 0.98, iron),
            (h + 2.94, 0.11, sand),
            (h + 4, 0.015, sand),
        ],
        20,
    )
    arcade(x, z, 1.201, h - 5.22, 9, 0.28, 2.38)
    for i in range(16):
        a = i * tau / 16
        dx, dz = x + 1.9 * sin(a), z + 1.9 * cos(a)
        rod((dx, h - 5.28, dz), (dx, h - 4.48, dz), 0.049, iron, 4)
    lathe(x, z, [(h - 4.52, 1.94, steel), (h - 4.41, 1.94, steel)], 16)
    x += 6
    lathe(
        x,
        z,
        [
            (0, 4.12, "c2a574"),
            (8.4, 4.12, iron),
            (8.65, 4.43, sand),
            (8.92, 4.43, "d5ae7a"),
            (8.94, 4.12, "d5ae7a"),
            (11, 4.12, steel),
            (11.23, 4.45, "9f7447"),
            (11.51, 4.45, sand),
            (11.57, 4, sand),
        ],
        32,
    )
    arcade(x, z, 4.135, 9, 18, 0.47, 1.61)
    lathe(
        x,
        z,
        [
            (11.57, 4, "2b6866"),
            (12.32, 4.08, "407d78"),
            (13.34, 3.89, "326963"),
            (14.2, 3.38, "336762"),
            (15.05, 2.37, "366660"),
            (15.68, 1.12, "386768"),
            (16.19, 0.31, "e0aa58"),
            (16.39, 0.31, sand),
            (16.67, 0.11, sand),
            (18.35, 0.024, sand),
        ],
        48,
        True,
    )

palms_start = len(vertices)
# Drooping utility wires and palms.
for s in sides:
    last = None
    for j in range(5):
        x, z = s * 9.7, j * 13 - 26
        tip = np.array([x + r(-1, 1), r(6, 9), z])
        rod((x, 0, z), tip, 0.14, iron, 7, 0.09)
        box(*tip, 2.6, 0.15, 0.18, ash)
        if last is not None:
            for dx in [-1.0, 0.12, 0.96]:
                sag = r(0.5, 2.6)
                prev = None
                for k in range(9):
                    t = k / 8
                    p = last * (1 - t) + tip * t + [dx, -sag * 4 * t * (1 - t), 0]
                    if k:
                        rod(prev, p, 0.022, black, 3)
                    prev = p
        last = tip
    for z in [-29, -12, 0, 16, 30]:
        x = s * r(9, 13)
        h = r(6, 12)
        rod((x + s, 0, z), (x, h, z), 0.37, iron, 8, 0.16)
        for j in range(17):
            t = j * 2.4
            reach = r(2.3, 4.3)
            lift = r(0.9, 2.3)
            fall = r(1, 3.4)

            def leaf(u, v, x=x, z=z, h=h, reach=reach, lift=lift, fall=fall, t=t):
                return (
                    x + u * reach * sin(t) + v * cos(t),
                    h + lift * sin(u * 2.37) - fall * u * u - abs(v),
                    z + u * reach * cos(t) - v * sin(t),
                )

            for k in range(6):
                a, b = k / 6, (k + 1) / 6
                w = 0.34 * sin((a + 0.065) * pi)
                p = [leaf(a, 0), leaf(b, 0), leaf(b + 0.06, w), leaf(a + 0.08, w)]
                col = pick(["605b33", "63512b", "3f4527", "80703a"])
                face(p, col)
                face(p[::-1], col)
                for m in range(2):
                    u = a + m / 12
                    tip = u + fine.uniform(0.04, 0.12)
                    q = [
                        leaf(u, 0),
                        leaf(u + 0.082, 0),
                        leaf(tip + 0.047, -w),
                        leaf(tip, -w),
                    ]
                    face(q, col)
                    face(q[::-1], col)
# Relief falls below the waterline inside the perimeter.
frame()


def bank(x, z):
    edge = max(abs(x) - 2.68, abs(z) - 23.24)
    wave = (
        0.13 * sin(x * 2 + z * 0.46)
        + 0.08 * cos(z * 2 - x)
        + 0.035 * sin(z * 5 + x * 3)
        + 0.014 * sin(17 * x + 4 * z + sin(z * 3))
    )
    h = min(1, max(0, edge * 1.55))
    return (
        x,
        -0.115
        # Keep isolated troughs from exposing the outer ice plane.
        + h * max(0.158, 0.32 + wave)
        + max(0, min(1, edge - 4)) * (0.56 + 0.42 * sin(x + z * 0.68)),
        z,
    )


grid = np.r_[np.arange(0, 4.6, 0.17), np.arange(4.6, 14, 0.44), 17, 24, 40, 80]
xs = np.r_[-grid[:0:-1], grid]
zs = np.r_[-80, -40, -32, np.arange(-28, 28, 0.28), 32, 40, 80]
ground_start = len(vertices)
for x, u in pairwise(xs):
    for z, v in pairwise(zs):
        if max(abs(x), abs(u)) < 2.62 and max(abs(z), abs(v)) < 23:
            continue
        face(
            [bank(x, z), bank(x, v), bank(u, v), bank(u, z)],
            sand,
            1.0,
        )
terrain = (ground_start, len(vertices))


# Sample the actual two triangles of each cell. The analytic bank has
# sub-grid ripples that can leave small debris suspended above a hollow.
elevations = np.array([[bank(x, z)[1] for z in zs] for x in xs])


def ground(x, z):
    i = xs.searchsorted(x) - 1
    j = zs.searchsorted(z) - 1
    u = (x - xs[i]) / (xs[i + 1] - xs[i])
    v = (z - zs[j]) / (zs[j + 1] - zs[j])
    a = elevations[i, j]
    b = elevations[i + 1, j + 1]
    if u < v:
        return (1 - v) * a + (v - u) * elevations[i, j + 1] + u * b
    return (1 - u) * a + (u - v) * elevations[i + 1, j] + v * b


# Broken masonry with chipped, offset fracture planes and gravel.
# Small gravel is drawn into the ground texture instead of being
# submitted again for every camera. Keep the biggest chunks in 3D.
gravel = Image.new("L", (1024, 2048), 192)
scatter = ImageDraw.Draw(gravel)


def pebble(x, z, size):
    u, v = 512 + x * 32, 1024 + z * 32
    w = max(0.55, size * 32)
    scatter.ellipse((u - w * 1.35, v - w * 0.4, u + w * 0.7, v + w * 1.55), 72)
    scatter.polygon(
        [(u - w, v), (u - w * 0.3, v - w), (u + w, v - w * 0.5), (u + w * 0.46, v + w)],
        110,
    )
    scatter.line((u - w * 0.3, v - w, u + w, v - w * 0.5), 233, 1)


for i in range(4750):
    x = pick(sides) * (2.97 + random.random() ** 1.55 * 10)
    z = r(-27, 27)
    y = ground(x, z)
    size = r(0.026, 0.19) * min(3, (abs(x) - 2.56) * 0.74) * (1 if i < 1600 else 0.33)
    if size < 0.164:
        pebble(x, z, size)
        continue
    frame(x, z, r(0, pi), r(-0.28, 0.28))
    origin[1] = y - 0.015
    y = 0.0
    col = pick(plaster + [iron, ash, rust, steel])
    if i % 9 == 0:
        box(0, y, 0, size * 1.7, size * 0.53, size, col, size * r(-0.5, 0.5))
        continue
    n = 5
    h = size * r(0.25, 1.1)
    l = r(0.65, 1.5)
    ring = [
        (
            sin(tau * j / n) * size * r(0.6, 1.12),
            cos(tau * j / n) * size * l * r(0.6, 1.12),
        )
        for j in range(n)
    ]
    prev = None
    for scale, level in [(1, -0.29), (0.69, 0.83)]:
        row = [(u * scale, y + h * (level + r(-0.2, 0.2)), v * scale) for u, v in ring]
        if prev:
            for k in range(n):
                face([prev[k - 1], prev[k], row[k], row[k - 1]], col, r(0.76, 1.09))
        prev = row
    for k in range(n):
        face([(0, y + h, 0), row[k - 1], row[k], (0, y + h, 0)], col)

# Each collapse has a broken slab, a section of brickwork and a fan of
# smaller fragments. Keep the wrecks visible along the axis of play.
concrete = ["9a9183", "b2a595", "8d8478", "c5b6a1", "8c7b68"]
clay = ["a95033", "bd6745", "8c4835", "c68055", "7e4638"]
chip_colors = concrete + clay + [ash, iron, "554c41", "ded2ba"]


def chip(x, y, z, size, col):
    # Splinters have a chipped ridge, with the base buried in the sand.
    w = size * r(0.48, 1.45)
    pts = [
        (x - size, y, z - w * 0.33),
        (x - size * 0.42, y - size * 0.18, z + w),
        (x + size, y, z + w * 0.27),
        (x + size * 0.52, y, z - w),
    ]
    top = (x + size * r(-0.4, 0.4), y + size * r(0.31, 1.12), z)
    cap = [
        (
            a * 0.57 + top[0] * 0.43,
            top[1] + fine.uniform(-0.19, 0.08) * size,
            b * 0.64 + z * 0.36,
        )
        for a, _, b in pts
    ]
    for i in range(4):
        face([pts[i - 1], pts[i], cap[i], cap[i - 1]], col, r(0.67, 1.19))
    face(cap, col)
    face(pts[::-1], col, 0.6)


def slab(width, length, depth):
    col = pick(concrete)
    # Jagged split through a reinforced slab. The two lips still have
    # pale render, with rough darker aggregate between them.
    rim = []
    # Walk the rim in angular order so even deep fractures cannot
    # fold the top surface back across the centre of the slab.
    for j in range(44):
        t = tau * j / 44
        damage = 0.52 if 5 <= j <= 11 else 0.87
        radius = r(damage, 1.02) / max(abs(sin(t)), abs(cos(t)))
        rim.append((sin(t) * radius * width * 0.5, cos(t) * radius * length * 0.5))
    prev = None
    for scale, level in [
        (0.86, -0.48),
        (0.97, -0.35),
        (1, -0.08),
        (0.94, 0.34),
        (0.91, 0.45),
        (0.88, 0.5),
    ]:
        row = [
            (
                x * scale + r(-0.027, 0.027),
                depth * (level + r(-0.085, 0.085)),
                z * scale + r(-0.022, 0.022),
            )
            for x, z in rim
        ]
        if level in (-0.48, 0.5):
            row = [(x, level * depth, z) for x, _, z in row]
        for i, q in enumerate(row):
            p = row[i - 1]
            if prev:
                tint = pick(concrete) if level < 0.44 else "d9c6ae"
                face([prev[i - 1], prev[i], q, p], tint, r(0.61, 1.12))
                if level < 0.44:
                    for _ in range(1 if i % 3 == 0 else 0):
                        u = r(0.15, 0.85)
                        chip(
                            p[0] * u + q[0] * (1 - u),
                            q[1],
                            p[2] * u + q[2] * (1 - u),
                            r(0.018, 0.057),
                            pick(concrete + [iron, ash]),
                        )
            if level == 0.5:
                face([(0, 0.5 * depth, 0), p, q, (0, 0.5 * depth, 0)], col)
            elif not prev:
                face([(0, -0.48 * depth, 0), q, p, (0, -0.48 * depth, 0)], steel)
        prev = row
    # Surface cracks branch and taper through remnants of the render.
    for j in range(5):
        x, z = fine.uniform(-0.3, 0.3) * width, -length * 0.37
        for i in range(14):
            dx = fine.uniform(-0.067, 0.07)
            dz = fine.uniform(0.017, 0.104)
            y = depth * 0.5 + 0.002
            a = 0.011 * (1 - i / 15)
            p = [
                (x - a, y, z),
                (x + dx - a * 0.78, y, z + dz),
                (x + dx + a, y, z + dz),
                (x + a, y, z),
            ]
            face(p, "3d3933")
            if i in (3, 8):
                face(
                    [
                        (x - a, y, z),
                        (x - 0.135, y, z + 0.049),
                        (x + a, y, z),
                        (x - a, y, z),
                    ],
                    ash,
                )
            x, z = x + dx, z + dz
    for j in range(5):
        x = (j - 2) * width * 0.147
        pt = (x, 0, -length * 0.28)
        stretch = r(0.36, 0.91)
        bias = r(-0.34, 0.34)
        bend = r(-0.33, 0.54)
        for i in range(1, 10):
            t = i / 9
            q = (x + bias * t * t, bend * t * t, -length * 0.28 - stretch * t)
            rod(pt, q, 0.018, iron if j % 2 else rust, 6)
            pt = q
    for _ in range(24):
        chip(
            r(-0.36, 0.36) * width,
            depth * 0.49,
            r(-0.31, 0.31) * length,
            r(0.014, 0.068),
            pick(chip_colors),
        )


fine_wall = random.Random(792)


def broken_wall():
    for j in range(6):
        for i in range(6 - j + random.randrange(2)):
            x = 0.318 * (i - 2.5) + 0.15 * (j % 2)
            y = 0.143 * j
            brick = pick(clay)
            if j == 0:
                # Continue each tilted wall down through the dune, preserving
                # the clay courses even where the uphill end is buried.
                for course in range(1, 6):
                    box(
                        x,
                        -0.143 * course,
                        0.0,
                        0.308,
                        0.134,
                        0.193,
                        fine_wall.choice(clay),
                    )
                    box(x, -0.143 * course - 0.069, 0.0, 0.318, 0.019, 0.188, "a89881")
                box(x, -1.31, 0.0, 0.318, 1.09, 0.211, "756658")
            box(x, y, 0.0, 0.306, 0.132, 0.192, brick, r(-0.012, 0.012))
            box(x, y - 0.069, 0, 0.318, 0.019, 0.188, "b4a58c")
            if random.random() < 0.55:
                box(x, y, 0.107, 0.298, 0.126, 0.029, pick(concrete))
            else:
                chip(x, y, 0.089, 0.036, iron)
    for i in range(3):
        x = i * 0.3 - 0.74
        rod((x, 0, -0.09), (x + r(-0.18, 0.18), 0.96, -0.11), 0.017, iron, 5)


def roofing():
    # Torn corrugated sheet with a curled edge and flaking paint.
    prev = None
    for j in range(25):
        x = (j - 12) * 0.047
        row = []
        for i in range(8):
            z = (i - 3.5) * 0.23
            y = (
                (j % 2) * 0.034
                + 0.17 * x * x
                + 0.31 * z * z
                + 0.05 * sin(6 * x + 3 * z)
            )
            row.append((x, y, z + r(-0.14, 0.12) if i == 7 else z))
        if prev:
            for i in range(7):
                quad = [prev[i], prev[i + 1], row[i + 1], row[i]]
                face(quad, pick(["625d50", "526365", "566363", rust]))
                face(quad[::-1], iron)
        prev = row


for s, locations in [
    (-1, [-24, -10, -4, 2, 15.6, 20.4]),
    (1, [-22, -16, -10, 2.9, 9.2, 15.9]),
]:
    for j, z in enumerate(locations):
        x = s * r(5.3, 6.55)
        yaw = -s * r(0.44, 1.38)
        frame(x, z, yaw, r(-0.31, 0.31), r(0.28, 0.94))
        origin[1] = ground(x, z) + 0.14
        slab(r(1.16, 2.39), r(1.04, 2.13), r(0.22, 0.41))
        frame(x + s * 1.14, z + 0.46, yaw - 1, r(-0.5, 0.5), r(-0.52, 0.36))
        origin[1] = ground(x + s * 1.14, z + 0.46) - 0.028
        broken_wall()
        if j % 2 == 0:
            frame(x - 0.44 * s, z - 1.19, yaw, 0.23, -0.35)
            origin[1] = ground(x - 0.44 * s, z - 1.19) - 0.05
            roofing()
        for i in range(58):
            u, v = x + r(-1.75, 1.77), z + r(-1.83, 1.85)
            height = ground(u, v)
            frame(u, v, r(-pi, pi), r(-0.54, 0.54), r(-0.44, 0.44))
            origin[1] = height - 0.044
            if i < 14:
                width = r(0.17, 0.42)
                box(0, 0.049, 0, width, 0.147, 0.21, pick(clay), r(-0.03, 0.03))
                mortar = pick(concrete)
                if i % 2:
                    box(0.01, 0.119, 0, width * 0.65, 0.024, 0.154, mortar)
                else:
                    for offset in (-0.28, 0, 0.28):
                        box(width * offset, 0.127, 0, width * 0.166, 0.015, 0.112, ash)

            else:
                chip(0, 0, 0, r(0.068, 0.36), pick(chip_colors))
        # Fine debris trails off towards the water, with a few larger
        # fragments embedded in the wet sand.
        frame()
        for _ in range(850):
            u = s * r(2.92, 6.88)
            v = z + r(-2.65, 2.65)
            size = 0.012 + random.random() ** 3 * 0.068
            if size < 0.072:
                pebble(u, v, size)
            else:
                chip(u, ground(u, v) - 0.006, v, size, pick(chip_colors))

data = np.asarray(vertices, dtype="f")
vertices.clear()
p = data[:, :3].reshape(-1, 4, 3)
norm = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
norm /= np.maximum(np.linalg.norm(norm, axis=1, keepdims=True), 1e-8)
dominant = np.argmax(abs(norm), axis=1).repeat(4)
x, y, z = data[:, :3].T
data[:, 3] = np.where(dominant == 0, z, x) / 3.7
data[:, 4] = np.where(dominant == 1, z, y) / 3.7
# Increase texel density for chips, spalled concrete and dust.
data[terrain[1] :, 3:5] *= 3.1
assert not np.any((abs(x) < 2.375) & (abs(z) < 22.85) & (y >= 0)), (
    "Scenery overlaps the sheet"
)

# Bake contact shading from hemispherical depth projections of the static scene.
# Gather surface samples inside large faces to keep thin wall shadows continuous.
centers = p.mean(axis=1)
cloud = [p.reshape(-1, 3), centers]
for n in (3, 7, 16):
    faces = p[np.max(np.ptp(p, axis=1), axis=1) > n * 0.16]
    for i in range(1, n):
        for j in range(1, n):
            u, v = i / n, j / n
            cloud.append(
                (faces[:, 0] * (1 - u) + faces[:, 1] * u) * (1 - v)
                + (faces[:, 3] * (1 - u) + faces[:, 2] * u) * v
            )
cloud = np.concatenate(cloud)
shading = np.zeros(len(data), dtype="f")
weight = shading.copy()
for i in range(24):
    t = i * 2.4
    h = (i + 0.5) / 24
    axis = np.array(
        [sin(t) * cos(h * pi / 2), sin(h * pi / 2), cos(t) * cos(h * pi / 2)], dtype="f"
    )
    right = np.array([cos(t), 0, -sin(t)], dtype="f")
    up = np.cross(axis, right)
    u, v, d = cloud @ right, cloud @ up, cloud @ axis
    idx = np.clip((u * 20 + 1024).astype("i"), 0, 2047) + 2048 * np.clip(
        (v * 20 + 1024).astype("i"), 0, 2047
    )
    depth = np.full(2048**2, -100, dtype="f")
    np.maximum.at(depth, idx, d)
    blocked = depth[idx[: len(data)]] - d[: len(data)] > 0.12
    w = np.maximum(0, norm @ axis).repeat(4)
    shading += w * blocked
    weight += w
ao = 1 - 0.82 * shading / np.maximum(0.001, weight)
# Smoke staining and sand caught on the lower hulls.
for cx, cz in [(-7.42, 9), (7.77, -3.8), (-6.35, -17)]:
    soot = np.exp(-((x - cx) ** 2 + (z - cz) ** 2) * 0.27)
    ao *= 1 - 0.41 * soot
# Average the terrain shading at shared corners so adjacent triangles can
# reference one vertex and the dunes are free of hard lighting seams.
start, stop = terrain
_, ids = np.unique(data[start:stop, :3], axis=0, return_inverse=True)
avg = np.bincount(ids, weights=ao[start:stop]) / np.bincount(ids)
ao[start:stop] = avg[ids] * (
    0.91 + 0.09 * np.sin(z[start:stop] * 0.5 + x[start:stop] * 1.5)
)
data[:, 5:8] *= ao[:, None]

# Project opaque geometry along the sun direction into a depth buffer.
# Store visibility in vertex alpha for objects and a continuous lightmap
# on the bank and ice. No shadow draw of this mesh is needed at runtime.
bake(root, data, terrain, gravel)
# U tile offset tags metal, concrete, palm foliage, sand and rubble.
for category, (a, b) in enumerate(
    pairwise([0, wreck_end, palms_start, start, stop, len(data)])
):
    data[a:b, 3] += 128 * category

# Blend normals over wind ripples and curved aircraft skin, keeping fractures sharp.
export(
    root / "quarter.glb",
    data,
    indices,
    smooth_ranges=[terrain, shell],
    compact=True,
    landscape=True,
)
