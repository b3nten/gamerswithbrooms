"""Bake Momiji valley into two indexed mesh sections with two small material atlases."""

import random
from math import cos, pi, sin, sqrt, tau
from pathlib import Path

import numpy as np
from kyoto_cranes import flock
from kyoto_moon import bake as moon
from mesh_export import export
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1] / "assets" / "kyoto"
root.mkdir(exist_ok=True)
random.seed(347)
r = random.uniform
pick = random.choice
rng = np.random.default_rng(67)
image = Image.new("RGB", (1024, 1024))
x, y = np.meshgrid(np.arange(256) / 256, np.arange(256) / 256)


def noise(nx, ny=None):
    return np.asarray(
        Image.fromarray(rng.normal(size=(ny or nx, nx)).astype("f")).resize(
            (256, 256), Image.Resampling.BICUBIC
        )
    )


def tile(index, pixels):
    a = np.asarray(pixels)
    if a.ndim == 2:
        a = np.repeat(a[:, :, None], 3, axis=2)
    image.paste(
        Image.fromarray(np.clip(a, 0, 255).astype("uint8")),
        ((index % 4) * 256, (index // 4) * 256),
    )


# Work in a small repeated texture space. Texture borders get a two texel
# inset in the mesh, and the shader limits the mip level to prevent bleed.
coarse = noise(5)
fine = noise(256)
film = noise(24)
u = x + 0.01 * coarse + 0.002 * film
grain = np.sin(u * 235 + noise(11, 4) * 2)
tile(0, 212 + coarse * 13 + 10 * noise(120, 4) + film * 6 + fine * 8 - 38 * grain**8)
veins = noise(8) + noise(27) * 0.19 + fine * 0.04
tile(1, 193 + film * 23 + coarse * 20 + fine * 17 - 89 * np.exp(-21 * abs(veins)))
tile(2, 218 + 12 * noise(8) + 6 * fine - 51 * np.exp(-abs(np.sin(x * pi * 13)) * 14))
# Ribbed ceramic roof and decorative fascia
ribs = np.cos(16 * pi * x)
course = y * 5 + 0.098 * ribs
tile(
    3,
    147
    + 36 * ribs
    + 26 * noise(74, 5)
    + 8 * fine
    + 36 * np.cos(course * tau)
    - 83 * (course % 1 < 0.062),
)
# Maple bark. Repeat a toroidal grain field around the trunk, with
# slopes in RG and the exposed ridges in B. Keep the atlas RNG sequence.
strips = noise(48, 9)
splits = noise(19, 4)


def repeat_field(field):
    a = 0.5 - 0.5 * np.cos(tau * x)
    b = 0.5 - 0.5 * np.cos(tau * y)
    field = field * a + np.roll(field, 128, 1) * (1 - a)
    return field * b + np.roll(field, 128, 0) * (1 - b)


strips = repeat_field(strips)
grooves = np.exp(-np.abs(repeat_field(splits) + 0.087 * strips) * 8)
height = strips * 0.38 + 0.063 * fine - grooves * 1.05
dx = np.roll(height, 1, 1) - np.roll(height, -1, 1)
dy = np.roll(height, 1, 0) - np.roll(height, -1, 0)
bark = np.stack(
    (
        0.5 + dx * 0.44,
        0.5 + dy * 0.44,
        0.53 + 0.146 * strips - 0.38 * grooves + fine * 0.056,
    ),
    axis=2,
)
tile(4, 255 * np.clip(bark, 0.01, 1) ** (1 / 2.2))
tile(5, 150 + 54 * noise(15) + 39 * noise(48) + 28 * fine)
# Shoji paper, narrow lattice, partial blinds and distant silhouettes.
paper = Image.new("RGB", (256, 256))
for j in range(4):
    dx = (x * 4 - j - 0.5) ** 2
    radiant = 0.36 + 0.7 * np.exp(-2.9 * (dx * 0.5 + (y - r(0.28, 0.63)) ** 2))
    radiant *= r(0.61, 1.13)
    if j == 0:
        panel = radiant
    else:
        panel = np.where(x > j * 0.25, radiant, panel)
panel = np.clip(panel + fine * 0.018 + film * 0.015, 0, 1)
glow = panel[:, :, None] * [255, 191, 94] + [20, 2, 1]
glow[(x * 24 % 1 < 0.12) | (y * 11 % 1 < 0.09)] = [95, 47, 32]
glow[(x * 4 % 1 < 0.066) | (y < 0.05) | (y > 0.9)] = [40, 22, 26]
tile(6, glow)
# Lantern ribbing, bright at the centre and amber towards the crown.
# Narrow bamboo ribs and a seam behind the translucent washi. One
# vertical run of the tile spans the entire lantern, including both caps.
folds = np.abs((y * 16 + film * 0.014 + 0.5) % 1 - 0.5)
ribs = 1 - 0.34 * np.exp(-((folds / 0.084) ** 2))
rim = np.clip(1 - (abs(y - 0.5) * 2) ** 3, 0, 1)
seam = 1 - 0.18 * np.exp(-(((x - 0.5) / 0.012) ** 2))
glow = (0.58 + 0.42 * rim) * ribs * seam + 0.018 * fine + 0.031 * film
tile(7, glow[:, :, None] * [255, 195, 128] + (12, 0, 0))
# Moss between damp granite paving stones.
for j in range(4):
    offset = noise(12) * 0.008 + fine * 0.003
    joints = np.maximum(
        abs((x * 2 + 0.5 * (y > 0.5) + offset) % 1 - 0.5),
        abs((y * 2 + offset) % 1 - 0.5),
    )
    tint = (
        176
        + 16 * noise(5)
        + 18 * film
        + 18 * fine
        - 115 * (joints > 0.482)
        + 27 * ((joints > 0.461) & (joints < 0.475))
    )
    leaf = Image.fromarray(
        np.clip(tint[:, :, None] * [1, 1, 0.99], 0, 255).astype("uint8")
    )
    pen = ImageDraw.Draw(leaf)
    for k in range(55):
        i, v = r(0, 256), r(0, 256)
        col = pick(["#c14217", "#7b2715", "#c87516", "#692b19", "#bd3b0f"])
        pen.polygon([(i - 4, v), (i, v - 3), (i + 3, v + 1), (i, v + 4)], fill=col)
    tile(8 + j, leaf)
# Shrine banners bear a gold five-petal plum blossom sewn into brocade.
for k in range(4):
    fabric = np.clip(
        (0.87 + 0.08 * np.sin(x * 23 + 0.56 * coarse) + 0.022 * fine)[:, :, None]
        * [(199, 37, 19), (45, 54, 89), (246, 199, 142), (97, 30, 41)][k],
        0,
        255,
    )
    cloth = Image.fromarray(fabric.astype("uint8"))
    pen = ImageDraw.Draw(cloth)
    ink = "#ffdb84" if k != 2 else "#ab3920"
    for j in range(5):
        angle = j * tau / 5 - pi / 2
        u, v = 128 + 51 * cos(angle), 96 + 18 * sin(angle)
        pen.ellipse((u - 32, v - 11, u + 32, v + 11), ink)
    pen.ellipse((110, 90, 146, 101), ink)
    pen.ellipse((25, 59, 231, 133), outline=ink, width=4)
    for off in (5, 13):
        pen.rectangle((off, off // 3, 255 - off, 255 - off // 3), outline=ink, width=2)
    tile(12 + k, cloth)
image.save(root / "atlas.png")

# Thousands of individual, lobed maple leaves are drawn into alpha-tested
# branch cards. Keep RGB premultiplied in the transparent parts for mipmaps.
leaves = Image.new("RGBA", (1024, 1024))
for variation in range(4):
    layer = Image.new("RGBA", (512, 512))
    pen = ImageDraw.Draw(layer)
    if variation != 3:
        for i in range(20):
            angle = r(0, tau)
            x0, y0 = 255 + r(42, 157) * cos(angle), 251 + r(47, 165) * sin(angle)
            pen.line((252, 317, x0, y0), fill=(56, 22, 22, 255), width=3)
            for j in range(80):
                t = r(0, tau)
                length = sqrt(r(0, 1))
                cx = x0 + 83 * length * cos(t)
                cy = y0 + 61 * length * sin(t)
                if not (24 < cx < 488 and 24 < cy < 488):
                    continue
                value = r(0.38, 1.0) * (1.32 - 0.0016 * cy)
                tint = pick(
                    [(247, 150, 43), (255, 196, 71), (236, 98, 31), (245, 164, 57)]
                )
                if variation == 1:
                    tint = pick([(217, 110, 52), (194, 67, 18), (254, 159, 48)])
                col = tuple(min(255, round(c * value)) for c in tint) + (255,)
                phi = r(0, tau)
                size = r(7, 21)
                lobes = [
                    0.2,
                    1,
                    0.51,
                    0.86,
                    0.4,
                    0.77,
                    0.34,
                    0.47,
                    0.15,
                    0.12,
                    0.15,
                    0.47,
                    0.34,
                    0.77,
                    0.4,
                    0.86,
                    0.51,
                    1,
                ]
                pen.polygon(
                    [
                        (
                            cx + size * w * cos(phi + (k + 0.5) * tau / 18),
                            cy + size * w * sin(phi + (k + 0.5) * tau / 18) * 0.83,
                        )
                        for k, w in enumerate(lobes)
                    ],
                    fill=col,
                )
    else:
        lobes = [
            1,
            0.28,
            0.76,
            0.24,
            0.58,
            0.18,
            0.27,
            0.093,
            0.28,
            0.18,
            0.58,
            0.24,
            0.76,
            0.28,
        ]
        pen.polygon(
            [
                (256 + 205 * w * sin(k * tau / 14), 288 - 234 * w * cos(k * tau / 14))
                for k, w in enumerate(lobes)
            ],
            fill=(252, 150, 49, 255),
        )
        for k in range(0, 14, 2):
            pen.line(
                (
                    256,
                    288,
                    256 + 197 * lobes[k] * sin(k * tau / 14),
                    288 - 225 * lobes[k] * cos(k * tau / 14),
                ),
                fill=(166, 42, 11, 255),
                width=4,
            )
        pen.line((256, 288, 243, 454), fill=(249, 114, 22, 255), width=7)
    leaves.paste(layer, (variation % 2 * 512, variation // 2 * 512))
leaves.save(root / "district.png")

vertices, indices = [], []
smooth = []
# Alpha stores material type, matching the shared street vertex layout.
# Material 0..5 use real UVs. The higher modes index the maple atlas.
wood = ("b93216", 0, 0)
red = ("eb461d", 0, 0)
ebony = ("31222a", 0, 0)
bronze = ("a5652a", 1, 2)
gold = ("f4ba55", 1, 2)
stone = ("827e85", 0, 1)
dark = ("494956", 0, 1)
moss = ("7b813f", 0, 5)
roof = ("475467", 2, 3)
paper = ("ffb257", 3, 6)
lantern = ("ffb045", 4, 7)


def frame(x=0, z=0, yaw=0):
    global ox, oz, c, s
    ox, oz, c, s = x, z, cos(yaw), sin(yaw)


frame()


def face(points, mat, reverse=False):
    col, mode, index = mat
    rgb = tuple(u / 255 for u in bytes.fromhex(col))
    divisions = 2 if mode >= 6 else 4
    a, b = index % divisions, index // divisions
    corners = [(0.01, 0.99), (0.99, 0.99), (0.99, 0.01), (0.01, 0.01)]
    if reverse:
        points = points[::-1]
        corners = corners[::-1]
    i = len(vertices)
    vertices.extend(
        (
            ox + c * x + s * z,
            y,
            oz - s * x + c * z,
            (a + u) / divisions,
            (b + v) / divisions,
            *rgb,
            mode / 8,
        )
        for (x, y, z), (u, v) in zip(points, corners)
    )
    indices.extend((i, i + 1, i + 2, i, i + 2, i + 3))


def box(x, y, z, w, h, d, mat, top=True):
    corners = [
        (x + i * w / 2, y + j * h / 2, z + k * d / 2)
        for j in (-1, 1)
        for i, k in [(-1, 1), (1, 1), (1, -1), (-1, -1)]
    ]
    for k in range(4):
        q = (k + 1) % 4
        face([corners[i] for i in (k, q, q + 4, k + 4)], mat)
    if top:
        face(corners[4:], mat)
        face(corners[:4][::-1], mat)


def column(x, z, profile, n=8):
    ring = None
    for y, radius, mat in profile:
        row = [
            (
                x + radius * sin((j + 0.5) * tau / n),
                y,
                z + radius * cos((j + 0.5) * tau / n),
            )
            for j in range(n)
        ]
        if ring is not None:
            for j in range(n):
                face([ring[j - 1], ring[j], row[j], row[j - 1]], mat)
        ring = row


def timber(u, v, width, rise):
    # Store unwrapped UVs. The shader wraps into tile 4 after computing
    # derivatives, so a texture seam doesn't select the coarsest mip.
    for k, (a, b) in enumerate(
        ((u, v), (u + width, v), (u + width, v + rise), (u, v + rise))
    ):
        old = vertices[k - 4]
        vertices[k - 4] = (*old[:3], a, b, *old[5:])


def staff(p, q, a, b, mat, n=5, overlap=0.0):
    p, q = np.array(p), np.array(q)
    axis = q - p
    axis = axis / np.linalg.norm(axis)
    p = p - axis * overlap
    q = q + axis * overlap
    u = np.cross(axis, (1, 0, 0) if abs(axis[0]) < 0.9 else (0, 1, 0))
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    ring = [cos(j * tau / n) * u + sin(j * tau / n) * v for j in range(n)]
    for j in range(n):
        face(
            [
                p + ring[j - 1] * a,
                p + ring[j] * a,
                q + ring[j] * b,
                q + ring[j - 1] * b,
            ],
            mat,
        )
        if mat[1] == 0.25:
            timber(j / n, 0, 1 / n, np.linalg.norm(q - p) / 1.55)


def lantern_ball(x, y, z, scale):
    # Distance to the closest point on the sheet. Reserve the denser
    # profile for lamps players can pass directly under.
    px, pz = ox + c * x + s * z, oz - s * x + c * z
    near = abs(px) < 14 and abs(pz) < 31
    count = 10 if near else 7
    # Separate lacquer caps keep a crisp lip above and below the paper.
    for side in (-1, 1):
        profile = [
            (y + side * 0.322 * scale, 0.154 * scale, ebony),
            (y + side * 0.394 * scale, 0.154 * scale, ebony),
        ]
        # Keep the first two corners distinct on the downward cap too,
        # since the exporter takes the face normal from the first triangle.
        column(x, z, profile[:2] if side > 0 else profile[1::-1], count)
        h, radius, _ = profile[1]
        rim = [
            (
                x + radius * sin((i + 0.5) * tau / count),
                h,
                z + radius * cos((i + 0.5) * tau / count),
            )
            for i in range(count)
        ]
        if side < 0:
            rim.reverse()
        for j in range(1, count - 1):
            face([rim[0], rim[j], rim[j + 1], rim[0]], ebony)

    start = len(vertices)
    ring = None
    last = None
    profile = [
        (-0.327, 0.15),
        (-0.24, 0.226),
        (-0.12, 0.259),
        (0.12, 0.259),
        (0.24, 0.226),
        (0.327, 0.15),
    ]
    if not near:
        profile = [profile[i] for i in (0, 2, 3, 5)]
    for h, radius in profile:
        row = [
            (
                x + radius * scale * sin(j * tau / count),
                y + scale * h,
                z + radius * scale * cos(j * tau / count),
            )
            for j in range(count)
        ]
        if ring is not None and last is not None:
            for j in range(count):
                face([ring[j - 1], ring[j], row[j], row[j - 1]], lantern)
                for k, (u, v) in enumerate(
                    ((j, last), (j + 1, last), (j + 1, h), (j, h))
                ):
                    idx = len(vertices) - 4 + k
                    old = vertices[idx]
                    # Duplicate the seam vertices so
                    # neighbouring rings can share all other vertices.
                    vertices[idx] = (
                        *old[:3],
                        0.7525 + 0.245 * u / count,
                        0.375 - 0.245 * v / 0.654,
                        *old[5:],
                    )
        last = h
        ring = row
    smooth.append((start, len(vertices)))


def gate(x, z, w, yaw):
    frame(x, z, yaw)
    for side in (-1, 1):
        u = side * w
        column(
            u,
            0,
            [
                (0, 0.61, dark),
                (0.29, 0.65, stone),
                (0.36, 0.56, dark),
                (0.41, 0.52, bronze),
                (1.24, 0.46, ebony),
                (1.32, 0.44, gold),
                (5.75, 0.363, red),
                (5.84, 0.458, bronze),
                (5.97, 0.451, ebony),
            ],
            16,
        )
        box(u, 4.52, 0, 0.88, 0.74, 0.78, wood)
        box(u, 4.53, 0, 0.93, 0.51, 0.815, red)
        box(u, 5.9, 0, 1.44, 0.26, 1.14, red)
        lantern_ball(u * 0.74, 4.02, 0.33, 1.25)
        staff((u * 0.74, 4.49, 0.33), (u * 0.74, 4.75, 0.13), 0.033, 0.033, bronze)
        box(u * 0.74, 3.386, 0.33, 0.03, 0.42, 0.03, red)
    box(0, 4.66, 0, w * 2 + 2.4, 0.37, 0.32, red)
    box(0, 4.84, 0, w * 2 + 2.5, 0.071, 0.42, bronze)
    box(0, 5.42, 0, 0.73, 1.42, 0.48, ebony)
    box(0, 5.42, 0.257, 0.6, 1.155, 0.065, bronze)
    box(0, 5.42, 0.32, 0.52, 1.065, 0.07, ("ffffff", 5, 13))
    for j in range(20):
        l = j / 10 - 1
        h = l + 0.1
        for y, height, d, mat in [
            (6.04, 0.37, 0.53, red),
            (6.408, 0.088, 0.64, gold),
            (6.49, 0.31, 0.76, ebony),
        ]:

            def at(t, v, k, y=y, d=d):
                return (t * (w + 2.38), y + v + 0.66 * t**4, d * k)

            face([at(l, 0, 1), at(h, 0, 1), at(h, height, 1), at(l, height, 1)], mat)
            face(
                [at(h, 0, -1), at(l, 0, -1), at(l, height, -1), at(h, height, -1)], mat
            )
            face([at(l, 0, -1), at(h, 0, -1), at(h, 0, 1), at(l, 0, 1)], mat)
            face(
                [
                    at(l, height, 1),
                    at(h, height, 1),
                    at(h, height, -1),
                    at(l, height, -1),
                ],
                mat,
            )
    for j in range(24):

        def rope(u):
            return (u * w, 3.63 + 0.74 * u * u, 0.46)

        a, b = j / 12 - 1, (j + 1) / 12 - 1
        staff(rope(a), rope(b), 0.048, 0.048, bronze, overlap=0.008)
        if j % 3 == 0 and j != 0:
            u, v, w0 = rope(a)
            for k in range(4):
                y = v - 0.082 * k
                u0 = u - 0.04 * (k % 2)
                p = [
                    (u0 - 0.067, y - 0.09, w0),
                    (u0 + 0.048, y - 0.09, w0),
                    (u0 + 0.094, y, w0),
                    (u0 - 0.018, y, w0),
                ]
                face(p, ("fff7da", 0, 2))
                face(p, ("fff7da", 0, 2), True)


def hall(x, z, y, yaw, width, levels):
    frame(x, z, yaw)
    box(0, y * 0.5, 0, width * 1.29, y, width * 1.29, stone)
    for j in range(8):
        box(
            0,
            (j + 0.95) * y / 8,
            width * 0.68 + 0.47 * (7 - j),
            width * 0.66,
            0.056,
            0.56,
            dark,
        )
        box(
            0,
            (j + 0.5) * y / 8,
            width * 0.68 + 0.47 * (7 - j),
            width * 0.66,
            y / 8,
            0.52,
            stone,
        )
    for side in [-1, 1]:
        for j in range(4):
            u = side * width * 0.331
            rise = (j * 2 + 1) * y / 8
            off = width * 0.68 + 0.47 * (7 - j * 2)
            box(u, rise * 0.5 + 0.46, off, 0.145, rise + 0.92, 0.145, wood, False)
            box(u, rise + 0.88, off, 0.173, 0.085, 0.173, gold)
            if j % 2 == 0:
                lantern_ball(u, rise + 1.174, off, 0.81)
            if j:
                staff(
                    (u, rise + 0.71, off),
                    (u, rise + 0.71 - y * 0.25, off + 0.94),
                    0.07,
                    0.07,
                    red,
                )
    for lv in range(levels):
        base = y + lv * 3.68
        w = width * 0.5 * (1 - 0.097 * lv)
        for k in range(4):
            frame(x, z, yaw + k * pi / 2)
            box(0, base + 0.2, w, w * 2 + 0.61, 0.43, 1.07, ebony)
            box(0, base + 0.46, w, w * 2 + 0.67, 0.07, 1.14, gold)
            panel = [
                (-w, base + 0.47, w),
                (w, base + 0.47, w),
                (w, base + 3.02, w),
                (-w, base + 3.02, w),
            ]
            face(panel, paper)
            for j in range(5):
                u = w * (j / 2 - 1)
                box(u, base + 1.68, w + 0.075, 0.215, 2.8, 0.274, wood, False)
                box(u, base + 0.74, w + 0.075, 0.25, 0.28, 0.291, ebony, False)
                box(u, base + 2.844, w + 0.26, 0.32, 0.28, 0.803, wood)
                box(u, base + 3.0, w + 0.46, 0.61, 0.12, 0.99, red)
                if j % 2 == 0:
                    lantern_ball(u, base + 2.33, w + 0.782, 0.96)
                    box(u, base + 2.82, w + 0.782, 0.042, 0.34, 0.042, ebony, False)
            for offset, mat in [(0.79, red), (1.16, red), (1.23, gold), (2.76, bronze)]:
                box(0, base + offset, w + 0.42, w * 2 + 0.83, 0.074, 0.081, mat)
            for j in range(9):
                box(
                    w * (j / 4 - 1),
                    base + 0.885,
                    w + 0.42,
                    0.078,
                    0.81,
                    0.081,
                    wood,
                    False,
                )
            box(0, base + 3.07, w, w * 2 + 0.98, 0.28, 1.31, wood)
            # Concave hip roof. Swept tips with gold and charcoal fascia.
            edge = w + 1.88

            def eave(u, t, v=0, edge=edge, base=base, lv=lv):
                d = edge * (1.0 - t * 0.986)
                rise = (2.94 if lv == levels - 1 else 2.03) * t**1.67
                return (u * d, base + 3.19 + rise + u**4 * 0.74 * (1 - t) ** 2 + v, d)

            for j in range(14):
                a, b = j / 7 - 1, (j + 1) / 7 - 1
                for m in range(4):
                    low, high = m / 4, (m + 1) / 4
                    face(
                        [eave(a, low), eave(b, low), eave(b, high), eave(a, high)], roof
                    )
                face(
                    [eave(a, 0, -0.19), eave(b, 0, -0.19), eave(b, 0), eave(a, 0)],
                    ebony,
                )
                face(
                    [
                        eave(a, 0, -0.23),
                        eave(b, 0, -0.23),
                        eave(b, 0, -0.19),
                        eave(a, 0, -0.19),
                    ],
                    gold,
                )
                face(
                    [
                        eave(a, 0, -0.232),
                        eave(b, 0, -0.232),
                        eave(b, 0.4, -0.22),
                        eave(a, 0.4, -0.22),
                    ],
                    wood,
                    True,
                )
                staff(eave(a, 0, -0.25), eave(a, 0.33, -0.29), 0.059, 0.062, bronze, 4)
            for j in range(5):
                staff(
                    eave(1, j / 5, 0.077),
                    eave(1, (j + 1) / 5, 0.077),
                    0.105,
                    0.093,
                    bronze,
                    6,
                )
            lantern_ball(*eave(0.959, 0, -0.836), 1.12)
            staff(eave(0.959, 0, -0.45), eave(0.959, 0, -0.11), 0.033, 0.033, bronze)
    frame(x, z)
    y += 3.68 * (levels - 1) + 6.13
    column(0, 0, [(y, 0.47, ebony), (y + 0.47, 0.21, bronze), (y + 3.9, 0.02, gold)], 9)
    for j in range(8):
        column(
            0,
            0,
            [
                (y + 0.34 + j * 0.31, 0.493 - j * 0.032, bronze),
                (y + 0.49 + j * 0.31, 0.235 - j * 0.02, gold),
            ],
            10,
        )


gate(0, -25.55, 4.12, 0)
gate(0, 26.4, 4.16, pi)
hall(-2.85, -44.0, 1.76, 0.18, 12.2, 4)
hall(-15.65, -23.4, 2.2, 0.46, 8.87, 3)
hall(14.86, -11, 1.8, -1.08, 8.84, 2)
hall(-16.7, 0.8, 1.19, 1.21, 9.7, 1)
hall(4.0, 40.0, 2.0, pi, 10.0, 3)
print("Architecture", len(indices) // 3)


def stone_lamp(x, z):
    frame(x, z)
    column(
        0,
        0,
        [
            (0, 0.4, stone),
            (0.13, 0.36, stone),
            (0.22, 0.29, dark),
            (0.27, 0.188, stone),
            (0.857, 0.138, stone),
            (0.94, 0.27, dark),
            (1.04, 0.334, stone),
            (1.092, 0.28, bronze),
            (1.42, 0.28, lantern),
            (1.49, 0.421, dark),
            (1.56, 0.42, stone),
            (1.78, 0.14, stone),
            (1.82, 0.124, dark),
            (1.92, 0.141, stone),
            (2.053, 0.001, stone),
        ],
        6,
    )
    for j in range(6):
        a = tau * (j + 0.5) / 6
        box(0.27 * sin(a), 1.27, 0.27 * cos(a), 0.06, 0.41, 0.06, ebony, False)


for side in (-1, 1):
    for j in range(-3, 4):
        stone_lamp(side * 4.35, 7 * j + side * 0.54)
    for j in range(-18, 19):
        frame(side * 6.12, j * 1.48)
        box(0, 0.54, 0, 0.154, 1.12, 0.154, wood)
        box(0, 1.126, 0, 0.189, 0.086, 0.195, gold)
        for y in (0.35, 0.91, 1.0):
            box(0, y, 0, 0.117, 0.075, 1.48, ebony if y > 0.98 else red)
        if j % 5 == 1:
            box(0.0, 1.61, 0, 0.062, 3.25, 0.062, bronze)
            box(0.0, 3.2, 0, 0.08, 0.079, 1.42, ebony)
            pattern = pick([12, 13, 15])
            pick([12, 13, 15])  # preserve subsequent seeded garden arrangement
            for k in range(7):

                def edge(i, side=side):
                    return [
                        (side * 0.093, 1.14 + 2.05 * i / 7, -0.56),
                        (side * 0.093, 1.14 + 2.05 * i / 7, 0.56),
                    ]

                row = edge(k) + edge(k + 1)[::-1]
                for reverse in [True, False]:
                    face(row, ("ffffff", 5, pattern), reverse)
                    for off in range(1, 5):
                        v = vertices[-off]
                        vertices[-off] = (
                            *v[:4],
                            0.997 - 0.244 * (v[1] - 1.14) / 2.05,
                            *v[5:],
                        )

frame()
for side in (-1, 1):
    for j in range(-18, 19):
        for i in range(2):
            x = side * (4.25 + i * 1.49)
            z = j * 1.45
            box(x, 0.014, z, 1.494, 0.06, 1.449, ("848696", 0, pick([8, 9, 10, 11])))
        box(side * 3.595, 0.062, j * 1.45, 0.18, 0.202, 1.443, dark)
        box(side * 3.609, 0.163, j * 1.45, 0.19, 0.047, 1.443, stone)
    box(0, -0.24, side * 31.25, 79, 0.48, 14.5, stone)
    box(0, 0.05, side * 24.15, 7, 0.22, 0.302, dark)
    # Broken ground beneath the red balustrades.
    for k in range(6):
        for j in range(-13, 13):

            def hill(i, l, side=side):
                x = 6.2 + i * 1.28
                z = 2 * l
                y = (0.31 + 0.21 * cos(z * 0.9 + x) + 0.18 * sin(z * 0.71 - x)) * min(
                    1.0, i
                )
                return (side * x, y, z)

            face(
                [hill(k, j), hill(k, j + 1), hill(k + 1, j + 1), hill(k + 1, j)],
                moss,
                side < 0,
            )
    box(side * 32, -0.1, 0, 45, 0.18, 120, moss)
    box(0, -0.33, side * 57, 100, 0.64, 41, moss)


def rock(x, z, scale):
    frame(x, z, r(0, pi))
    ring = None
    n = 6
    for h, d in [(-0.37, 1), (0.24, 0.94), (0.53, 0.72), (0.66, 0.09)]:
        row = [
            (
                d * scale * sin(j * tau / n) * r(0.73, 1.21),
                scale * (h + r(-0.09, 0.09)),
                d * 0.84 * scale * cos(j * tau / n) * r(0.76, 1.2),
            )
            for j in range(n)
        ]
        if ring:
            for i in range(n):
                face(
                    [ring[i - 1], ring[i], row[i], row[i - 1]],
                    moss if h > 0.54 else pick([dark, stone]),
                )
        ring = row


def maple(x, z, height, scale):
    frame(x, z)
    bark = ("714835", 0.25, 4)
    base = np.array([0.0, -0.2, 0.0])
    mid = np.array([r(-0.62, 0.62), height * 0.44, r(-0.35, 0.35)])
    crown = np.array([r(-0.76, 0.76), height * 0.76, r(-0.52, 0.52)])
    knot = (base + mid) * 0.46 + np.array([0.21 * sin(z), 0, 0.23 * cos(x)])
    # Continuous rings keep the taper closed through changes of direction.
    first = len(vertices)
    ring = None
    prev_height = 0.0
    for center, radius in [
        (base, 0.373),
        (knot, 0.272),
        (mid, 0.256),
        (crown, 0.134),
        (crown + [0, 0.26, 0], 0.0),
    ]:
        row = [
            center
            + radius * scale * np.array([sin(j * tau / 10), 0, cos(j * tau / 10)])
            for j in range(10)
        ]
        if ring is not None:
            for i in range(10):
                face([ring[i - 1], ring[i], row[i], row[i - 1]], bark)
                timber(
                    i * 0.3, prev_height / 1.55, 0.3, (center[1] - prev_height) / 1.55
                )
        prev_height = center[1]
        ring = row
    smooth.append((first, len(vertices)))
    tint = pick(
        [
            ["ff922d", "ffc149", "ffe477"],
            ["f63210", "f75a22", "ff8014"],
            ["ff3417", "fb5a26", "f33e13"],
        ]
    )
    for j in range(7):
        alpha = 2.4 * j
        spread = np.array([cos(alpha), 0, sin(alpha)])
        side = np.array([-sin(alpha), 0, cos(alpha)])
        root = mid if j < 4 else crown
        joint = root + scale * (spread * r(0.73, 1.77) + [0, r(0.51, 1.45), 0])
        staff(root, joint, 0.136 * scale, 0.086 * scale, bark, 6, overlap=0.066 * scale)
        for k in [-1, 1]:
            end = joint + scale * (
                spread * r(0.53, 1.55) + side * 0.84 * k + [0, r(0.23, 1.1), 0]
            )
            staff(joint, end, 0.092 * scale, 0.0, bark, 5, overlap=0.079 * scale)
            for m in range(3):
                canopy = end + scale * (
                    spread * r(-0.41, 0.82)
                    + side * r(-0.65, 0.61)
                    + [0, r(-0.29, 0.59), 0]
                )
                a = alpha + m * 2.0
                across = np.array([cos(a), 0, sin(a)]) * scale * r(1.13, 2.09)
                up = np.array([-sin(a), r(0.16, 1.24), cos(a)]) * scale * r(0.76, 1.34)
                pts = [
                    canopy + across * i + up * t
                    for i, t in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
                ]
                mat = (pick(tint), 6, pick([0, 1, 2]))
                face(pts, mat)
                face(pts, mat, True)


for side in (-1, 1):
    for i, z in enumerate([-31, -24, -18, -11, -4, 3.5, 9.0, 15.6, 23.0, 28.0]):
        if (side > 0 and i in (1, 2, 3)) or (side < 0 and i in (1,)):
            continue
        x = side * r(7.45, 9.35)
        if side > 0 and i == 0:
            x += 9
        if side > 0 and i == 4:
            x += 2.6
        if side < 0 and i in (0, 2):
            x -= 3
        maple(x, z, r(5.8, 8.6), r(1.08, 1.61))
        for _ in range(8):
            rock(x + r(-1.15, 1.15), z + r(-1.44, 1.44), r(0.42, 1.56))
    for j in range(14):
        x = side * r(19.0, 33.0)
        z = r(-49.0, 39.0)
        maple(x, z, r(8.3, 14.7), r(1.45, 2.12))
    for j in range(55):
        rock(side * r(6.82, 8.3), r(-27, 27), r(0.18, 1.42))

# The near and far ridges have different heights so the mist separates them.
frame()
for m in range(3):
    prev = None
    for i in range(161):
        a = tau * i / 160
        h = 8 + 11 * m + 5 * sin(9 * a + m) + 3 * sin(17 * a) + r(-1.8, 1.8)
        if sin(a) > 0 and cos(a) < -0.91:
            h *= 0.44
        row = [
            (sin(a) * d, height, cos(a) * d)
            for d, height in [
                (36 + 15 * m, -2),
                (54 + 21 * m, h * 0.61),
                (76 + 29 * m, h),
            ]
        ]
        if prev is not None:
            for k in range(2):
                face([prev[k], row[k], row[k + 1], prev[k + 1]], ("33354b", 0, 1), True)
        prev = row

print("Garden", len(indices) // 3)
for i in range(850):
    x = pick([-1, 1]) * r(3.04, 6.18)
    z = r(-23.88, 23.88)
    h = 0.008 if abs(x) < 3.5 else 0.048
    if abs(abs(x) - 3.59) < 0.106:
        continue
    frame(x, z, r(0, tau))
    size = r(0.049, 0.138)
    face(
        [
            (-size, h, size),
            (size, h, size),
            (size, h + 0.009, -size),
            (-size, h, -size),
        ],
        (pick(["ff8a2b", "ffbd26", "fb3505"]), 6, 3),
    )
frame()
for i in range(216):
    # Use a tiny valid quad. Its centre seeds the vertex animation.
    x = pick([-1, 1]) * r(2.86, 7.0)
    y = r(0, 10)
    z = r(-27, 27)
    pts = [(x, y, z), (x + 0.01, y, z), (x + 0.01, y + 0.01, z), (x, y + 0.01, z)]
    mat = (pick(["ff8514", "ffbf55", "fa3015"]), 7, 3)
    face(pts, mat)
    face(pts, mat, True)

moon(root / "moon.png")
flock(vertices, indices)
export(root / "valley.glb", vertices, indices, smooth_ranges=smooth, compact=True, landscape=True)
