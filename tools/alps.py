"""Build the glacial valley. Requires numpy, Pillow and Python 3.10+."""

import random
from itertools import pairwise
from math import cos, exp, pi, sin, tau
from pathlib import Path

import numpy as np
from mesh_export import export
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1] / "assets/alps"
root.mkdir(exist_ok=True)
random.seed(3231)
r = random.uniform
pick = random.choice
rng = np.random.default_rng(914)
vertices = []
indices = []
smooth = []
snow = "eff7ff"
timber = "69412d"
iron = "323340"
slate = "646374"
warm = "ffc568"
red = "f21c26"


def frame(x=0, y=0, z=0, a=0):
    global ox, oy, oz, c, s
    ox, oy, oz, c, s = x, y, z, cos(a), sin(a)


frame()


# Material IDs in the vertex alpha byte. Baked mountains, snow, stone, pine,
# train, tram and emissive objects share the same material.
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


# Bake multi-scale rock strata and snow accumulation at much higher spatial
# frequency than the mesh. Conservative horizon sweep for self shadowing.
atlas = Image.new("RGB", (2048, 2048))


def mountain(index, w, h, left, top, nx, nz):
    frame(0, 0, 0, index * pi / 2)
    x = np.linspace(-248, 248, w, dtype="f")[None, :]
    d = np.linspace(73, 246, h, dtype="f")[:, None]
    hmap = np.zeros((h, w), dtype="f")
    peaks = [
        (-198, 174, 104),
        (-148, 168, 87),
        (-112, 180, 72),
        (-63, 211, 64),
        (-31, 207, 58),
        (21, 192, 86),
        (69, 205, 54),
        (105, 167, 85),
        (158, 188, 117),
        (210, 168, 92),
    ]
    for px, pz, cap in peaks:
        if index:
            px += r(-15, 15)
            cap *= r(0.58, 1.05)
        dx = abs(x - px + (d - pz) * r(-0.52, 0.52))
        dz = abs(d - pz)
        flank = (dx**1.32 + (dz * 0.94) ** 1.32) ** (1 / 1.32)
        hmap = np.maximum(hmap, cap - flank * r(0.82, 1.21))
    base = field(w, h, 14, 5)
    ridge = field(w, h, 31, 11)
    # Uneven neighboring shoulders and narrow buttresses descend from
    # the main cirque. The second ridge is offset and recedes into haze.
    if index == 0:
        for px, pz, cap, xs, zs, shear in [
            (-140, 183, 105, 0.56, 1.45, 0.41),
            (-102, 192, 83, 0.95, 1.2, -0.42),
            (-54, 195, 54, 1.47, 1.23, 0.6),
            (-18, 218, 73, 0.89, 1.3, 0.28),
            (8, 185, 77, 1.61, 1.23, 0.45),
            (28, 196, 87, 2.0, 1.7, -0.15),
            (39, 194, 73, 1.43, 1.21, -0.32),
            (56, 195, 48, 1.75, 0.88, 0.62),
            (87, 194, 85, 1.2, 1.44, 0.3),
            (119, 180, 95, 1.42, 0.99, -0.43),
        ]:
            lateral = x - px + shear * (d - pz)
            shoulder = cap - xs * abs(lateral) - zs * abs(d - pz)
            hmap = np.maximum(hmap, shoulder)
    relief = base * 6 + ridge * 3
    for k in (32, 64, 128, 256, 512, 1024):
        relief -= (abs(field(w, h, k, max(2, k // 7))) - 0.67) * (134 / k)
        relief += field(w, h, k, k // 3) * (44 / k)
    # Bend the fine gullies around spurs, with deeper clefts on cliffs.
    cols = np.arange(w, dtype="f")[None, :]
    warp = base * 1.8 + ridge * 0.89 + 0.42 * np.sin(0.13 * d + 0.033 * x + ridge * 0.51)
    resolution = 496 / (w - 1)
    warped = cols + warp / resolution
    offset = np.floor(warped).astype("i")
    blend = warped - offset.astype("f")
    relief = (
        np.take_along_axis(relief, offset % w, axis=1) * (1 - blend)
        + np.take_along_axis(relief, (offset + 1) % w, axis=1) * blend
    )
    rock = np.maximum(0, hmap + relief * 1.21 + 9)

    morph = np.clip((d - 73) / 53, 0, 1)
    rock = rock * morph + (1 - morph) * -6
    dx = 496 / (w - 1)
    dz = 173 / (h - 1)
    zgrad, xgrad = np.gradient(rock, dz, dx)
    length = np.sqrt(1 + zgrad * zgrad + xgrad * xgrad)
    sx = -0.42 * c + s
    sz = -0.42 * s - c
    lighting = np.clip((0.53 - sx * xgrad + sz * zgrad) / (length * 1.21), 0, 1)
    shade = rock.copy()
    shift = -sx * dz / (dx * abs(sz))
    rows = range(h - 2, -1, -1) if sz < 0 else range(1, h)
    for i in rows:
        prior = shade[i + 1 if sz < 0 else i - 1]
        # Accumulate sub-pixel travel instead of rounding a shallow angle to zero.
        stride = round(i * shift) - round((i - 1) * shift)
        shade[i] = np.maximum(shade[i], np.roll(prior, stride) - 0.53 * dz / abs(sz))
    cast = np.clip(1 - (shade - rock) * 0.48, 0, 1)
    strata = 0.5 + 0.5 * np.sin(rock * 2.6 + x * 0.33 + base * 1.55)
    # Keep steep rock faces dark and deposit snow on leeward ledges.
    # Curvature at several radii gives the rock a baked crevice shadow.
    curvature = np.zeros_like(rock)
    for interval in (3, 8, 19):
        curvature += np.clip(
            (np.roll(rock, interval, axis=1) + np.roll(rock, -interval, axis=1) - 2 * rock) / (interval * dx),
            -1,
            1,
        )
    ledge = 1 / length + 0.031 * curvature + 0.048 * ridge + 0.088 * base + 0.002 * rock - 0.047 * strata
    ice = np.clip((ledge - 0.497) * 6 + 0.48, 0, 1)
    crevice = np.clip(0.92 - 0.14 * curvature, 0.35, 1.12)
    shadow = np.array([0.155, 0.27, 0.51], dtype="f")
    sunlight = np.array([1.5, 1.00, 0.55], dtype="f")
    ambient = (0.48 + 0.54 / length) * (0.70 + 0.25 * strata)
    tone = (shadow * ambient[..., None] + sunlight * (lighting * cast)[..., None]) * (
        0.115 + 0.90 * ice[..., None]
    )
    # Grazing light along the high, exposed ridgelines.
    west = np.clip((xgrad * 0.84 - zgrad * 0.13 + 0.32) / length, 0, 1)
    crest = np.clip((rock - 29 + ridge * 3) / 34, 0, 1) ** 1.3
    tone += np.array([1.46, 1.03, 0.67], dtype="f") * (west * crest * (0.18 + 0.82 * ice))[..., None]
    tone *= crevice[..., None]
    # Thin veils of spindrift pool against the lower gullies.
    ribbon = np.exp(-(((rock - 35 + ridge * 1.79 - base * 3.2 - 0.055 * x) / 5.6) ** 2))
    haze = 0.16 * ribbon * np.clip(0.71 + 0.58 * base + 0.33 * ridge, 0, 1)
    tone = tone * (1.0 - haze[..., None]) + np.array([0.55, 0.72, 0.98], dtype="f") * haze[..., None]
    tone += np.array([0.035, 0.074, 0.152], dtype="f") * np.clip(1 - rock[..., None] / 81, 0, 1)
    image = Image.fromarray((np.clip(tone * 0.53, 0, 1) ** 0.4545 * 255).astype("uint8"))
    atlas.paste(image, (left, top))

    def point(i, j):
        return (x[0, i], rock[j, i], -d[j, 0])

    start = len(vertices)
    across = np.linspace(0, w - 1, nx + 1, dtype=int)
    depth = np.linspace(0, h - 1, nz + 1, dtype=int)
    if index == 0:
        # Reallocate topology to the silhouette visible from the ice.
        across = np.interp(across, [0, 0.19 * w, 0.81 * w, w - 1], [0, 0.345 * w, 0.655 * w, w - 1]).astype(
            int
        )
        depth = np.interp(depth, [0, 0.24 * h, 0.79 * h, h - 1], [0, 0.51 * h, 0.756 * h, h - 1]).astype(int)
    for a, b in pairwise(across):
        for p, q in pairwise(depth):
            cells = [(a, p), (b, p), (b, q), (a, q)]
            face(
                [point(i, j) for i, j in cells],
                "ffffff",
                1,
                [((left + i + 0.5) / 2048, (top + j + 0.5) / 2048) for i, j in cells],
            )
    smooth.append((start, len(vertices)))


mountain(0, 2048, 1024, 0, 0, 380, 31)
mountain(1, 1024, 512, 0, 1024, 175, 20)
mountain(3, 1024, 512, 1024, 1024, 175, 20)
mountain(2, 2048, 512, 0, 1536, 210, 22)
atlas.quantize(colors=256, dither=Image.Dither.NONE).save(root / "atlas.png")
print("peaks ready", flush=True)

# A compact secondary atlas packs detailed snow-laden spruce silhouettes,
# masonry, timber grain, roughness, and station lettering.
details = Image.new("RGB", (1024, 1024))
boughs = random.Random(194).uniform
for k in range(2):
    fir = Image.new("RGB", (512, 1024))
    pen = ImageDraw.Draw(fir)
    pen.polygon([(244, 1024), (256, 9), (268, 1024)], "#40343b")
    for j in range(124):
        t = 1 - j / 125
        y = int(925 * t + 11)
        side = (-1) ** j
        reach = side * (208 * t**0.76 + 9) * r(0.32, 1.07)
        drop = abs(reach) * r(0.16, 0.46)
        samples = [(256 + reach * i / 13, y + drop * sin(pi * i / 24) + r(-3, 3)) for i in range(14)]
        pen.line(samples, "#11242f", width=4)
        for i, (x, v) in enumerate(samples):
            length = (1.32 - i / 15) * (t * 29 + 13) * r(0.4, 1.1)
            for _ in range(10):
                dx = r(-length, length) * 0.73
                dy = r(-4, length)
                pen.line(
                    (x, v, x + dx, v + dy),
                    pick(["#132c38", "#1a3d47", "#305159", "#23454a"]),
                    width=int(r(2, 7)),
                )
            if j % 7 != 1:
                y0 = v - length * 0.19
                pen.ellipse((x - length * 0.47, y0 - 4, x + length * 0.47, y0 + length * 0.55), "#657b96")
                pen.ellipse(
                    (x - length * 0.47, y0 - length * 0.08, x + length * 0.43, y0 + length * 0.26),
                    pick(["#c5d6ed", "#e6edfa", "#94b4cb"]),
                )
                # Pinched tufts of windblown snow catch on layered needles.
                for _ in range(5):
                    u = x + boughs(-0.42, 0.42) * length
                    y1 = y0 + boughs(-0.24, 0.34) * length
                    pen.line((u, y1, u + side * 0.21 * length, y1 + 0.12 * length), "#e1edf7", 2)
                    y2 = y0 + length * boughs(0.24, 0.65)
                    pen.line((u, y2, u + side * length * 0.12, y2 + length * 0.5), "#244353", 2)
    details.paste(fir.resize((256, 512), Image.Resampling.LANCZOS), (256 * k, 0))
tile = Image.new("RGB", (512, 512), "#4f4e50")
pen = ImageDraw.Draw(tile)
for y in range(0, 512, 32):
    for x in range(-64, 512, 64):
        u = x + (y // 32 % 2) * 32
        pen.rectangle((u, y, u + 61, y + 29), pick(["#aaa19a", "#988e83", "#aca09a", "#b9ada4", "#897e71"]))
        pen.line((u, y + 1, u + 61, y + 1), "#dccdc1", 2)
        pen.line((u, y + 28, u + 61, y + 28), "#796d68", 2)
aggregate = field(512, 512, 62, 62) * 8 + field(512, 512, 512, 512) * 9
tile = Image.fromarray(np.clip(np.asarray(tile) + aggregate[:, :, None], 0, 255).astype("uint8"))
details.paste(tile, (512, 0))
grain = field(512, 512, 24, 82) * 10 + aggregate + field(512, 512, 7, 478) * 22
wood = Image.fromarray(np.clip(184 + grain, 0, 255).astype("uint8")).convert("RGB")
pen = ImageDraw.Draw(wood)
for y in range(0, 512, 36):
    pen.line((0, y, 512, y), "#484344", 3)
    pen.line((0, y + 3, 512, y + 3), "#f4e6dc")
details.paste(wood, (0, 512))
frost = field(512, 512, 512, 512) * 19 + field(512, 512, 6, 11) * 20 + field(512, 512, 49, 37) * 12
# Wind-carved slope packed into a spare channel of the frost tile.
# Preserve the original elevation grain in red for line-edge ice and rocks.
draft = field(512, 512, 12, 8)
u, v = np.meshgrid(np.arange(512), np.arange(512))
flake = field(512, 512, 79, 29)
wave = v + 0.061 * u + 0.114 * frost + draft * 6.1 + flake * 1.64
wind = np.sin(wave * 0.192) + 0.44 * np.sin(wave * 0.55 + draft)
drift = 0.59 * wind + 0.25 * flake + 0.85 * draft
dv, du = np.gradient(drift)


# Broad drifts around the two long banks, rising to rocky portal aprons.
def height(x, z):
    edge = max(abs(x) - 2.79, abs(z) - 23.19)
    ripples = 0.13 * sin(x * 2.34 + 0.52 * z) + 0.08 * cos(x * 4.4 + z * 1.74) + 0.031 * sin(z * 5.87)
    apron = min(1, max(0, edge * 1.88))
    shoulder = max(0, min(1, (edge - 1.5) * 0.29))
    slope = max(0, abs(x) - 12)
    wall = exp(-(((z + 49) / 16) ** 2)) * min(1, max(0, (abs(x) - 31) / 19))
    return (
        -0.18
        + apron * (0.47 + ripples)
        + shoulder * (0.55 + 0.35 * cos(z * 0.41 + x) + 0.34 * sin(x * 0.73 + z * 0.21))
        + slope * (0.17 + 0.055 * sin(z * 0.33) + 0.064 * cos(x * 0.43 + z * 0.098))
        + wall * 15
        + max(0, abs(z) - 44) * 0.057
    )


# Weighted contact and directional shadows are baked into drift vertices.
trees = []
for side in (-1, 1):
    for i in range(255):
        x = side * r(26, 93)
        z = r(-89, 85)
        if abs(z + 56) < 4:
            continue
        trees.append((x, z, r(4, 12.3)))
    for z in [-34, -31, -27, -17, -12, -8, -2, 2, 8, 14, 22, 28, 34]:
        x = r(9, 20) * side
        if side < 0 and -29 < z < -12:
            continue
        if side > 0 and -7 < z < 12:
            continue
        trees.append((x, z, r(5, 11)))
    for j in range(115):
        trees.append((r(-38, 38), side * r(61, 93), r(3, 10)))
for x, z in [(-7, -9), (8, -20), (-11, 21), (14, 14), (-13, 10), (9, -25)]:
    trees.append((x, z, r(7, 10)))


# Keep the entire moving cabin clear of the spruce cards. Shorten
# trees in the cable corridor before baking their shadows.
def cable(x):
    return 18.54 + 0.14 * x + 0.0027 * x * x


def clear_height(x, z, h):
    if abs(z + 30) < 1.15 + h * 0.255 and abs(x) < 22 + h * 0.255:
        return min(h, cable(x - 1.6) - 4.4 - height(x, z))
    return h


trees = [(x, z, clear_height(x, z, h)) for x, z, h in trees]
assert all(h > 0 for _, _, h in trees)

# Coarse shadows for the scatter use the same anchors as the final mesh.
stones = [(pick([-1, 1]) * r(4.17, 10.5), r(-26, 29), r(0.15, 0.61)) for _ in range(92)]


def grid_pos(axis):
    return np.unique(np.r_[axis, -axis])


frame()
xs = grid_pos(
    np.r_[
        0,
        1.6,
        np.arange(2.52, 4.84, 0.155),
        np.arange(5.06, 14, 0.55),
        np.arange(14, 38, 1.8),
        np.arange(38, 103, 3),
    ]
)
zs = grid_pos(np.r_[np.arange(0, 24.7, 0.415), np.arange(25, 37, 1.5), np.arange(37, 103, 3)])
xx, zz = np.meshgrid(xs, zs)
ao = np.ones_like(xx)
for x, z, h in trees:
    u, v = xx - x, zz - z
    reach = np.clip((0.42 * u + v) * 0.85, 0, h * 1.7)
    shade = ((u - 0.42 * reach) ** 2 + (v - reach) ** 2) / (h * (0.17 - 0.083 * reach / h)) ** 2
    ao *= 1 - 0.42 * np.exp(-shade)
for x, z, rad in [(-14, -21, 6), (15, 4, 6)]:
    ao *= 1 - 0.55 * np.exp(-((xx - x) ** 2 + (zz - z - 4) ** 2) / (rad * rad))
# Project the boulders onto the drifts at higher resolution than
# the vertex shade. The third frost channel carries this local lightmap.
snow_shade = np.ones((512, 512), dtype="f")
for x, z, h in stones:
    x0, x1 = np.clip(np.array([x - 2 * h, x + 3 * h]) * 16 + 256, 0, 512).astype(int)
    z0, z1 = np.clip(np.array([z - 2 * h, z + 4 * h]) * 8 + 256, 0, 512).astype(int)
    q, p = np.mgrid[z0:z1, x0:x1]
    dx = ((p + 0.5) / 16 - 16 - x) / h
    dz = ((q + 0.5) / 8 - 32 - z) / h
    v = np.clip((dx * 0.42 + dz) * 0.85, 0, 1.47)
    radius = (dx - 0.42 * v) ** 2 + (dz - v) ** 2
    occlusion = np.clip((1.13 - 0.21 * v - radius) * 1.61, 0, 1)
    snow_shade[z0:z1, x0:x1] *= (1.0 - 0.65 * occlusion) * (1.0 - 0.59 * np.exp(-0.68 * (dx * dx + dz * dz)))
frost_pack = np.stack([164 + frost, 127 - (du * 0.92 + dv * 0.55) * 64, 255 * snow_shade**0.4545], axis=2)
details.paste(Image.fromarray(np.clip(frost_pack, 0, 255).astype("uint8")), (512, 512))
details.save(root / "district.png")
ao = np.clip(ao, 0.08, 1)
start = len(vertices)
for j, (z, v) in enumerate(pairwise(zs)):
    for i, (x, u) in enumerate(pairwise(xs)):
        if max(abs(x), abs(u)) < 2.56 and max(abs(z), abs(v)) < 23:
            continue
        pts = [(x, height(x, z), z), (x, height(x, v), v), (u, height(u, v), v), (u, height(u, z), z)]
        face(pts, snow, 2, [(ao[j, i], 0), (ao[j + 1, i], 0), (ao[j + 1, i + 1], 0), (ao[j, i + 1], 0)])
smooth.append((start, len(vertices)))

# Spruce cards rotate about vertical in the vertex shader, shared by both views.
for x, z, h in trees:
    frame(x, height(x, z) - 0.58, z)
    # The shader recovers the card center from its UV and encoded size.
    tile = pick([0, 0.25])
    panel(0, h * 0.5, 0, h * 0.51, h, (tile + 0.001, 0.001, tile + 0.249, 0.499), 4, (h / 24, 1, 1))

# Masonry viaduct and voussoirs. Profile and raised radial blocks on both sides.
frame(0, 0, -56)
rock = "b2aa9b"
for arch in range(-4, 5):
    x = arch * 14
    for i in range(22):
        a, b = pi * i / 22, pi * (i + 1) / 22
        for side in (-1, 1):

            def arch_pt(t, rad, z, side=side, x=x):
                return x + rad * cos(t), 3.1 + rad * sin(t), side * z

            p, q = arch_pt(a, 6.23, 2.28), arch_pt(b, 6.23, 2.28)
            face([q, p, (p[0], 10.12, p[2]), (q[0], 10.12, q[2])][::side], rock, 3)
            face(
                [arch_pt(t, rad, 2.36) for t, rad in [(a, 6.22), (a, 6.86), (b, 6.86), (b, 6.22)]][::side],
                pick(["c6beae", "b4ab9f", "9b9388"]),
            )
        face(
            [
                arch_pt(a, 6.23, 2.28),
                arch_pt(b, 6.23, 2.28),
                arch_pt(b, 6.23, -2.28),
                arch_pt(a, 6.23, -2.28),
            ],
            "585361",
            3,
        )
    box(x + 7, 5, 0, 1.56, 10.24, 4.56, rock, 3)
    box(x + 7, 1.3, 0, 2.12, 3.61, 5.1, "938a82", 3)
    box(x + 7, 3.26, 0, 2.35, 0.42, 5.3, "b8aa92")
    box(x + 7, 3.53, 0, 2.42, 0.14, 5.44, snow)
    box(x, 9.5, 2.44, 0.58, 1.17, 0.22, "ccbb9f")
    for j in range(10):
        box(x + j * 1.4 - 7, 10.84, 2.23, 0.059, 0.93, 0.065, iron)
    box(x - 6, 13.33, -1.95, 0.13, 6, 0.13, iron)
    box(x - 6, 16.1, -0.97, 0.11, 0.11, 2.16, iron)
box(0, 10.19, 0, 127, 0.36, 4.88, "93887a")
box(0, 10.41, 0, 127, 0.12, 5, snow)
box(0, 11.31, 2.23, 127, 0.07, 0.078, iron)
box(0, 16.05, 0, 127, 0.048, 0.05, iron)

# Steel rails emerge through the snow. The top of the rail is 10.55 m.
for rail in (-0.76, 0.76):
    box(0, 10.505, rail, 86, 0.09, 0.12, iron)


def driving_cab(direction):
    # Cross sections from skirt to roof. Each strip wraps around both corners.
    sections = [
        (0.28, 7.22, 1.13, iron, 5),
        (0.48, 7.53, 1.29, iron, 5),
        (0.65, 7.62, 1.34, "151929", 5),
        (0.75, 7.67, 1.36, "870f18", 5),
        (1.07, 7.73, 1.38, red, 5),
        (1.39, 7.69, 1.39, red, 5),
        (1.46, 7.66, 1.415, red, 5),
        (1.58, 7.61, 1.415, "fff4d4", 5),
        (1.73, 7.53, 1.39, "910e19", 5),
        (1.81, 7.49, 1.39, "101929", 5),
        (2.78, 6.76, 1.37, "293c54", 6),
        (2.92, 6.64, 1.37, "101929", 5),
        (3.13, 6.43, 1.36, red, 5),
        (3.29, 6.22, 1.34, slate, 5),
        (3.43, 6.00, 1.3, snow, 5),
        (3.45, 5.96, 1.29, snow, 5),
    ]

    def ring(y, reach, width):
        return [
            (
                direction * (5.95 + (reach - 5.95) * max(0, cos(a)) ** 0.55),
                y,
                direction * width * np.sign(a) * abs(sin(a)) ** 0.64,
            )
            for a in np.linspace(-pi / 2, pi / 2, 17)
        ]

    start = len(vertices)
    for low, high in pairwise(sections):
        bottom, top = ring(*low[:3]), ring(*high[:3])
        for j in range(16):
            color, mode = high[3:]
            if mode == 6 and j in (2, 13):
                color, mode = "121b26", 5
            face([bottom[j], top[j], top[j + 1], bottom[j + 1]], color, mode)
    smooth.append((start, len(vertices)))
    for side in (-1, 1):
        # Flush lamp bezels follow the curvature around the nose.
        for offset, angles, h, color, mode in [
            (0.018, (0.28, 0.53, 0.78), 0.15, "101929", 5),
            (0.03, (0.34, 0.49, 0.66), 0.071, warm if direction > 0 else "ff2412", 7),
        ]:

            def lens(a, dy, offset=offset, side=side):
                return (
                    direction * (5.95 + (1.77 + offset) * cos(a) ** 0.55),
                    1.11 + dy + 0.14 * (a - 0.4),
                    direction * side * 1.38 * sin(a) ** 0.64,
                )

            for a, b in pairwise(angles):
                face(
                    [lens(a, -side * h), lens(a, side * h), lens(b, side * h), lens(b, -side * h)],
                    color,
                    mode,
                )
        box(6.14 * direction, 1.4, side * 1.37, 0.075, 1.41, 0.055, "800f1d", 5)
    box(7.65 * direction, 0.56, 0, 0.36, 0.32, 0.58, iron, 5)
    for y in (0.94, 1.04, 1.14, 1.24):
        box(7.74 * direction, y, 0, 0.04, 0.045, 0.7, "381924", 5)


# The red electric express moves as a single mesh section. Return through
# the mountain portals, with no per-car draw or CPU transform updates.
for i in range(6):
    frame(12.45 * (i - 2.5), 10.42, -56)
    box(0, 1.59, 0, 12.27, 2.21, 2.72, red, 5)
    box(0, 2.23, 0, 12.31, 1.55, 2.76, "830c19", 5)
    box(0, 2.34, 0, 11.92, 1.19, 2.81, "131d2a", 5)
    box(0, 3.08, 0, 12.21, 0.24, 2.79, iron, 5)
    box(0, 3.29, 0, 11.92, 0.25, 2.65, slate, 5)
    box(0, 3.43, 0, 11.91, 0.07, 2.62, snow, 5)
    box(0, 1.51, 0, 12.32, 0.155, 2.86, "fff4d4", 5)
    box(0, 0.62, 0, 12.28, 0.25, 2.78, iron, 5)
    box(0, 0.46, 0, 12.42, 0.37, 1.96, iron, 5)
    for j in range(-4, 5):
        u = 1.28 * j
        box(u, 2.36, 0, 1.18, 1.09, 2.845, pick(["354859", "607583", "47596b"]), 6)
        box(u, 2.01, 1.43, 0.34, 0.39, 0.03, "192a37", 5)
    for side in (-1, 1):
        box(4.4 * side, 0.47, 0, 1.86, 0.41, 2.58, "21232d", 5)
        for axle in (-0.58, 0.58):
            for z in (-0.76, 0.76):
                hub = 4.4 * side + axle
                for k in range(10):
                    a, b = k * tau / 10, (k + 1) * tau / 10
                    face(
                        [
                            (hub + 0.31 * sin(t), 0.44 + 0.31 * cos(t), z + d)
                            for t, d in ((a, 0.1), (b, 0.1), (b, -0.1), (a, -0.1))
                        ],
                        "262736",
                        5,
                    )
                    outer = z + (0.1 if z > 0 else -0.1)
                    rim = [(hub + 0.31 * sin(t), 0.44 + 0.31 * cos(t), outer) for t in (a, b)]
                    if z > 0:
                        rim.reverse()
                    face([*rim, (hub, 0.44, outer), (hub, 0.44, outer)], "181923", 5)
        box(5.61 * side, 1.74, 0, 0.75, 2.17, 2.89, "e82423", 5)
        box(5.61 * side, 2.27, 0, 0.51, 0.76, 2.94, "192337", 5)
        box(5.61 * side, 1.31, 1.45, 0.035, 1.20, 0.025, "930f19", 5)
        box(5.61 * side, 0.67, 1.45, 0.78, 0.075, 0.11, slate, 5)
        box(6.17 * side, 1.52, 0, 0.12, 2.18, 2.32, iron, 5)
    if i in (0, 5):
        direction = 1 if i else -1
        driving_cab(direction)
        for side in (-1, 1):
            box(1.1 * side, 4.51, 0, 2.2, 0.10, 0.16, iron, 5, -side * 1.06)
        box(0, 5.57, 0, 0.13, 0.12, 1.42, iron, 5)
        box(0, 1, 1.42, 0.72, 0.18, 0.04, "fffafa", 5)
        box(0, 1, 1.42, 0.18, 0.69, 0.04, "fffafa", 5)


# Timber chalets with deep eaves and paneled balconies.
def chalet(x, z, a, scale, lit):
    frame(x, height(x, z) - 1.1, z, a)
    start = len(vertices)
    plaster = pick(["eee4cf", "dadad5", "dacab4"])
    box(0, 2, 0, 8.4, 4.24, 7.5, plaster)
    box(0, 0.74, 0, 8.59, 1.59, 7.67, "817c79", 3)
    trim = pick(["782d23", "374942", "524140"])
    if abs(z) < 45:
        for side in [-1, 1]:
            for k in [-1, 0, 1]:
                box(side * 4.26, 2.48, k * 2.58, 0.19, 1.78, 1.49, timber)
                box(side * 4.37, 2.48, k * 2.58, 0.06, 1.34, 1.14, "34485c")
                box(side * 4.41, 2.48, k * 2.58, 0.065, 1.36, 0.078, timber)
                box(side * 4.41, 2.56, k * 2.58, 0.065, 0.078, 1.24, timber)
                box(side * 4.43, 1.67, k * 2.58, 0.37, 0.16, 1.6, snow)
            box(side * 4.26, 4.07, 0, 0.35, 0.24, 7.96, timber)
            for j in range(3):
                box(side * (0.45 + 1.57 * j), 8.28 - j * 0.94, 4.09, 0.23, 0.34, 1.34, timber)
            box(side * 2.48, 7.35, 4.68, 5.06, 0.34, 0.19, timber, 8, -1.46 * side)
            box(side * 2.47, 7.67, 4.77, 5.06, 0.088, 0.067, "975c35", 0, -1.46 * side)
        box(0, 7.41, 3.89, 0.25, 2.38, 0.23, timber)
        box(0, 6.66, 3.88, 8.61, 0.16, 0.26, timber)
    box(0, 5.34, 0, 8.53, 2.66, 7.64, timber, 8)
    for i in range(6):
        box(0, 6.81 + i * 0.37, 0, 8.28 - 1.29 * i, 0.41, 7.63, timber, 8)
    for side in [-1, 1]:
        box(side * 2.47, 7.52, 0, 5.1, 0.41, 9.5, iron, 0, -1.46 * side)
        box(side * 2.47, 7.87, 0, 5.1, 0.41, 9.62, snow, 0, -1.46 * side)
        box(side * 3.95, 3.71, 3.82, 0.24, 5.93, 0.24, timber)
        box(side * 4.82, 6.3, 0, 0.29, 0.22, 9.61, timber)
    box(2.67, 8.46, 1, 0.79, 2.73, 0.76, "908578", 3)
    box(2.67, 9.85, 1, 0.94, 0.19, 0.88, snow)
    for j in range(3):
        for y in [2.38, 5.44]:
            u = (j - 1) * 2.51
            box(u, y, 3.86, 1.54, 1.69, 0.19, "3e3027")
            is_lit = (lit and (j != 0 or y > 3)) or j == 1
            panel(u, y, 3.98, 1.26, 1.32, (0, 0, 1, 1), 9, "ffac52" if is_lit else "394b64")
            box(u, y, 4.02, 0.08, 1.42, 0.1, timber)
            box(u, y + 0.22, 4.03, 1.42, 0.069, 0.12, timber)
            if abs(z) < 45:
                box(u, y - 0.33, 4.03, 1.38, 0.055, 0.088, timber)
                box(u, y + 0.78, 4.03, 1.63, 0.15, 0.23, timber)
            box(u, y - 0.83, 4.03, 1.63, 0.11, 0.24, snow)
            for side in [-1, 1]:
                box(u + side * 0.92, y, 3.95, 0.36, 1.65, 0.11, trim, 8)
    box(0, 4.11, 4.42, 9.1, 0.28, 1.61, timber)
    box(0, 5.05, 5.17, 9.2, 0.22, 0.2, timber)
    box(0, 5.21, 5.17, 9.24, 0.11, 0.26, snow)
    for k in range(25):
        box(k * 0.366 - 4.4, 4.62, 5.16, 0.21, 0.85, 0.099, timber)
    for i in range(start, len(vertices)):
        u, v, w, *rest = vertices[i]
        vertices[i] = (x + (u - x) * scale, oy + (v - oy) * scale, z + (w - z) * scale, *rest)


chalet(-18.6, -20, 0.61, 1.08, True)
chalet(18.4, 4, -0.97, 0.94, False)
for i in range(9):
    chalet(-32 + i * 8.28, -69 - 6 * (i % 2), r(-0.35, 0.35), 0.77, i % 3 == 1)
for x, z in [(-26, -32), (-23, -10), (29, -25), (23, -34), (-16, 28), (0, 41), (15, 37)]:
    chalet(x, z, pi if z > 0 else 0, r(0.86, 1.24), True)

# The carriage follows this sagging span in street.wesl. Segment
# spacing keeps the chord within 3 mm of the analytic curve.
frame()
for a, b in pairwise(range(-24, 25, 2)):
    for y in (0, 0.19):
        box(
            (a + b) / 2,
            (cable(a) + cable(b)) / 2 + y,
            -30,
            b - a + 0.008,
            0.058,
            0.051,
            iron,
            0,
            (cable(b) - cable(a)) / 2,
        )
for side in (-1, 1):
    x = side * 24
    top = cable(x)
    foot = height(x, -30) - 0.9
    box(x, foot + 0.55, -30.98, 1.38, 2.24, 1.34, rock, 3)
    box(x, foot + 1.69, -30.98, 1.5, 0.15, 1.48, snow)
    for leg in (-1, 1):
        box(x + leg * 0.44, (top + foot) / 2, -30.98, 0.16, top - foot, 0.19, iron)
    for j in range(9):
        step = (top - foot - 1.1) / 9
        box(x, foot + 1.1 + (j + 0.5) * step, -30.98, 0.93, 0.18, 0.11, iron, 0, (-1) ** j * step / 2)
    box(x, top - 0.28, -30.62, 1.72, 0.22, 2.36, iron)
    box(x, top - 0.135, -30.62, 1.79, 0.075, 2.39, snow)
    for j in (-1, 1):
        box(x + j * 0.54, top - 0.09, -30, 0.29, 0.29, 0.25, slate)
    for y in (0, 0.19):
        box(x + side * 28, top + 6 + y, -30, 56, 0.06, 0.05, iron, 0, side * 6)

# Local X is measured from the grip. The rigid hanger swings about
# this point while the bogie follows the changing slope of the cable.
frame(0, 18.54, -30)
box(0, 0.105, 0, 1.29, 0.17, 0.32, iron, 10.25)
for k in [-1, 1]:
    box(k * 0.46, 0.05, 0, 0.23, 0.35, 0.4, "181d27", 10.25)
    box(k * 0.24, -0.87, 0, 0.61, 0.14, 0.15, iron, 10, -k * 0.34)
box(0, -0.31, 0, 0.16, 0.88, 0.21, iron, 10)
box(0, -1.22, 0, 1.37, 0.32, 0.65, "20242c", 10)


# Bulged, rounded cabin with dark structural mullions across the glazing.
def cabin_ring(rad, y):
    def bevel(a):
        return np.sign(a) * abs(a) ** 0.58

    return [(1.36 * rad * bevel(sin(t)), y, 1.03 * rad * bevel(cos(t))) for t in np.arange(24) * tau / 24]


cabin = [
    (-3.77, 0.01, iron),
    (-3.76, 0.63, iron),
    (-3.64, 0.83, iron),
    (-3.4, 0.96, red),
    (-3.05, 1.0, red),
    (-2.96, 1.02, snow),
    (-2.88, 1.02, iron),
    (-1.91, 0.962, "789fd1"),
    (-1.81, 0.94, "364964"),
    (-1.61, 0.94, red),
    (-1.48, 0.87, snow),
    (-1.37, 0.71, snow),
    (-1.36, 0.01, snow),
]
start = len(vertices)
for (y0, r0, _), (y1, r1, col) in pairwise(cabin):
    bottom = cabin_ring(r0, y0)
    top = cabin_ring(r1, y1)
    for j in range(24):
        face([bottom[j - 1], bottom[j], top[j], top[j - 1]], col, 10)
smooth.append((start, len(vertices)))
# Glazing bars follow the inward rake of the window, with a separate
# sill so the verticals terminate cleanly above the white band.
for u in [-0.08, 0.08, -0.96, 0.96]:
    for side in (-1, 1):
        z = side * (1.06 if abs(u) < 0.2 else 0.948)
        face(
            [
                (u + dx, y, z * scale)
                for dx, y, scale in [
                    (-0.037 * side, -2.88, 1),
                    (0.037 * side, -2.88, 1),
                    (0.037 * side, -1.84, 0.938),
                    (-0.037 * side, -1.84, 0.938),
                ]
            ],
            "111d2c",
            10,
        )
for u in [-1, 1]:
    box(1.34 * u, -2.39, 0, 0.113, 1.07, 0.081, "111d2c", 10)
    box(0.175 * u, -2.64, 1.052, 0.039, 0.29, 0.046, iron, 10)
    for y in (-2.76, -2.52):
        box(0.175 * u, y, 1.024, 0.058, 0.039, 0.099, slate, 10)
    box(0.42 * u, -3.766, 0, 0.093, 0.087, 1.09, "161b27", 10)
    box(0.55 * u, -3.274, 0.984, 0.13, 0.195, 0.055, "f7f3da", 10)
    box(0.55 * u, -3.274, 0.984, 0.23, 0.102, 0.055, "f7f3da", 10)
box(0, -3.26, 1.015, 0.031, 0.54, 0.028, "7c101c", 10)
box(0, -1.68, 0.982, 0.68, 0.145, 0.046, "211f2b", 10)
for u in range(-3, 4):
    box(u * 0.08, -1.68, 1.01, 0.026, 0.11, 0.022, slate, 10)
# Sparse rails to catch the sunlight along the banks.
for side in (-1, 1):
    x = side * 6.42
    for j in range(6):
        z = (j - 2.5) * 7
        if side > 0 and j in (1, 2):
            continue
        frame(x, height(x, z), z, pi / 2)
        for i in range(3):
            box(i * 2.36 - 2.36, 0.42, 0, 0.14, 1.94, 0.14, timber, 8)
            box(i * 2.36 - 2.36, 1.45, 0, 0.19, 0.18, 0.19, snow)
        for y in [0.57, 1.15]:
            box(0, y, 0, 4.99, 0.14, 0.14, timber, 8)
            box(0, y + 0.093, 0, 4.98, 0.065, 0.171, snow)
# Smooth, asymmetrical glacial boulders. The fragment shader adds
# crystalline noise and patches of snow along the upper surface.
frame()
start = len(vertices)
for x, z, h in stones:
    frame(x, height(x, z) - 0.11 * h, z, r(0, tau))
    col = pick(["77767c", "595558", "787b82"])
    stretch = r(0.78, 1.31)
    slope = r(-0.36, 0.36)
    rings = []
    for v, rad in [(-1.35, 0.53), (-0.16, 0.99), (0.27, 0.94), (0.58, 0.7), (0.73, 0.38)]:
        ring = []
        for j in range(9):
            a = tau * j / 9 + r(-0.11, 0.11)
            u = sin(a) * rad * r(0.86, 1.17)
            w = cos(a) * rad * r(0.84, 1.16)
            ring.append((u * h * stretch, h * (v + u * slope + r(-0.14, 0.14)), w * h))
        rings.append(ring)
    rings.append([(0.04 * h, 0.82 * h, 0)] * 9)
    for low, high in pairwise(rings):
        for j in range(9):
            face([low[j - 1], low[j], high[j], high[j - 1]], col, 11)
smooth.append((start, len(vertices)))


def check_cabin_clearance():
    # Bound the swinging cabin over adjacent 10 cm intervals along the
    # monotonic cable. Grip and hanger sit above this envelope.
    scene = np.asarray(vertices).reshape(-1, 4, 9)
    fixed = scene[np.abs(scene[:, 0, 8] * 16 - 10) > 0.5, :, :3]
    lo, hi = fixed.min(axis=1), fixed.max(axis=1)
    overlap = (lo[:, 2] < -28.91) & (hi[:, 2] > -31.09)
    lo, hi = lo[overlap], hi[overlap]
    for x in np.arange(-20, 20, 0.1):
        near = (lo[:, 0] < x + 1.65) & (hi[:, 0] > x - 1.55)
        hit = near & (hi[:, 1] > cable(x) - 3.86) & (lo[:, 1] < cable(x + 0.1) - 1.30)
        assert not hit.any(), f"Gondola obstructed near {x:.1f} m by {lo[hit]}"


check_cabin_clearance()
export(root / "valley.glb", vertices, indices, smooth_ranges=smooth, compact=True, landscape=True)
