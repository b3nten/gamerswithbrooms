"""Bake the Eclipse caldera into an indexed mesh. Requires Python 3.10+ and NumPy."""

from itertools import pairwise
from math import cos, exp, sin, tau
from pathlib import Path
from random import Random

import numpy as np
from mesh_export import export

root = Path(__file__).resolve().parents[1] / "assets/eclipse"
root.mkdir(exist_ok=True)
rng = Random(5913)
erosion = Random(997).uniform
r = rng.uniform
vertices, indices, smooth = [], [], []
columns = []


def face(points, mode=0, tone=(1.0, 1.0, 1.0), uv=None):
    first = len(vertices)
    indices.extend(first + i for i in (0, 1, 2, 0, 2, 3))
    for p, material in zip(points, uv or [(0.0, 0.0)] * 4):
        vertices.append((*p, *material, *tone, mode / 16))


# The lava shelf is below the ice. A collar of broken rock seals the cut.
face([(-134, -0.12, 134), (134, -0.12, 134), (134, -0.12, -134), (-134, -0.12, -134)], 2)
for dx, dz, width, depth in [(1, 0, 3.5, 24), (0, 1, 24, 3.5), (-1, 0, 3.5, 24), (0, -1, 24, 3.5)]:
    face(
        [
            (dx * width - dz * i, y, dz * width + dx * i)
            for i, y in [(depth, -0.75), (-depth, -0.75), (-depth, 0), (depth, 0)]
        ],
        4,
    )


def pillar(x, z, radius, h, base=-1.1, lean=0, small=False):
    # Fracture along a sloping plane, bevel only the exposed lip and
    # vary the cross-section along a common joint direction.
    n = rng.choice([5, 6, 6, 7])
    phase = r(-0.28, 0.28) + erosion(-0.47, 0.47)
    # A common cooling direction survives in groups, interrupted by shear
    # planes and displaced fragments. Tilt tall stacks away from the ice.
    span = h - base
    aspect = erosion(0.68, 1.33)
    fault = 0.14 * sin(z * 0.42 + x * 0.82) + erosion(-0.13, 0.13)
    displacement = min(span, 6.0) * fault
    if not small:
        lean += min(span, 10.0) * (erosion(-0.095, 0.11) + 0.094 * sin(z * 0.28 + x * 0.81))
    twist = erosion(-0.31, 0.31)
    taper = erosion(0.1, 0.36)
    tone = r(0.56, 0.99)
    corners = []
    for i in range(n):
        a = phase + tau * i / n + r(-0.086, 0.086)
        rad = radius * r(0.79, 1.22)
        corners.append((sin(a) * rad, cos(a) * rad * aspect, r(-0.19, 0.19) * radius))
    cut = r(-0.51, 0.49)
    bevel = min((h - base) * 0.19, radius * r(0.08, 0.22))
    rings = []
    profile = [(0, 1.08), (0.63, 0.98), (1 - bevel / (h - base), 1.0), (1, r(0.73, 0.92))]
    if small:
        profile = [(0, 1.11), (0.71, 1.12), (1, erosion(0.43, 0.77))]
    elif h > 2.0 and abs(x) < 18:
        # Sub-horizontal cooling joints with chipped lips and weathered offsets.
        f = 0.38 + 0.16 * sin(3.8 * x + z)
        profile[1:2] = [(f - 0.061, 1.10), (f, 0.83), (f + 0.054, 1.05), (0.74, 0.94)]
    for t, scale in profile:
        ring = []
        for u, v, j in corners:
            # A coupled cross-section prevents abrupt pinched corners.
            t0 = t + t * (1 - t) * (0.21 * sin(u + z) + 0.18 * cos(v + x))
            angle = twist * t0
            warp = (1 + 0.13 * sin(t0 * 9.1 + u * 8.6 + x + z * 1.3)) * (1.0 + (0.55 - t0) * taper)
            rough = (u * cut + j) * min(1.0, span / (radius * 1.5))
            u0 = u * cos(angle) - v * sin(angle)
            v0 = u * sin(angle) + v * cos(angle)
            ring.append(
                (
                    x + u0 * scale * warp + lean * t0,
                    base + (span + rough) * t0,
                    z + v0 * scale * warp + displacement * t0,
                )
            )
        rings.append(ring)
    if radius > 0.23:
        columns.append((x + lean * 0.68, z + displacement * 0.68, radius * 0.85, radius * 0.85 * aspect, h))
    # Tint carries reflectance, contact occlusion and heat at the foot.
    heat = r(0.15, 0.97)
    for k, (bot, top) in enumerate(pairwise(rings)):
        for j in range(n):
            face(
                [bot[j - 1], bot[j], top[j], top[j - 1]],
                0,
                (tone, r(0.71, 1), heat),
                [(0, profile[k][0])] * 2 + [(0, profile[k + 1][0])] * 2,
            )
    center = (x + lean, h + bevel * 0.08, z + displacement)
    for j in range(n):
        face([rings[-1][j - 1], rings[-1][j], center, center], 0, (tone, 1.0, heat), [(0, 1)] * 4)


for side in (-1, 1):
    for j in range(70):
        z = j * 0.71 - 24.45
        pillar(
            side * r(3.91, 4.23), z, r(0.48, 0.73), r(-0.09, 0.16) + 0.153 * cos(z * 0.63 + side), small=True
        )
    for j in range(20):
        pillar(r(-3.4, 3.4), side * r(24.32, 24.54), r(0.5, 0.75), r(0.02, 0.24), small=True)
    for j in range(148):
        z = r(-24, 24)
        rad = r(0.05, 0.29)
        x = side * (3.29 + rad + r(0, 1.04))
        pillar(x, z, rad, r(0.26, 1.1) * rad, -0.09, small=True)
    # Two stepped colonnades with gaps for the molten channels.
    for row in range(6):
        for j in range(-19, 21):
            z = j * 2.03 + (row % 2) * 1.01
            x = 6.95 + row * 1.86
            h = 1.35 + row * 1.78 + sin(z * 0.34 + side) * 1.22 + cos(z * 0.15) * 1.15
            h += exp(-(((z + side * 12 + 8) / 5) ** 2)) * row * 1.48
            h *= 0.84 + 0.18 * sin(x * 1.9 + z)
            vent = -17 if side < 0 else -29
            if abs(z - vent) < 2.3 and row < 4:
                h = min(h, -0.16 + 0.54 * row)
            gap = abs(z + side * 7 + 5 - row * 1.91)
            if gap < 2.2 or abs(z + 27 + side * 3 + row * 0.73) < 2.6:
                continue
            if row == 0 and rng.random() < 0.48:
                continue
            pillar(
                side * (x + r(-0.57, 0.66) + 0.43 * sin(z * 0.63 + side)),
                z + erosion(-0.68, 0.68),
                erosion(1.04, 1.68),
                max(0.26, h + r(-1.42, 1.45)),
                lean=side * (0.19 * row + r(-0.21, 0.28)),
            )
    for j in range(72):
        z = r(-40, 40)
        x = r(17, 36)
        pillar(side * x, z, r(1.62, 4.21), r(6, 18) + 4 * sin(z * 0.24), lean=side * r(-2, 2))
    for i in range(34):
        x = r(-16, 16)
        pillar(x, side * r(33, 44), r(0.98, 2.4), max(0.38, abs(x) * 0.39 + r(-1.6, 1.9)), lean=x * 0.07)


# Cooled talus at the toes of the cliffs, down to individual shards at
# the lava boundary. Keep the central channel free of freestanding debris.
for side in (-1, 1):
    for _ in range(24):
        z = r(-31, 32)
        x = r(5.92, 7.81)
        for scale in (1.0, 0.64, 0.42, 0.22):
            rad = scale * r(0.54, 0.98)
            fall = x + (scale - 1) * r(0.4, 1.42)
            pillar(
                side * fall,
                z + r(-1.11, 1.12),
                rad,
                rad * r(0.65, 1.55),
                -0.32,
                lean=r(-0.53, 0.48) * rad,
                small=True,
            )

# Jagged rim with successive ridges. Keep a notch behind the eclipse.
for layer in range(2):
    rings = []
    for k in range(7):
        row = []
        for j in range(280):
            a = tau * j / 280
            f = k / 6
            peak = 18 + 5 * cos(a * 13) + 3 * sin(a * 31) + 2.6 * cos(a * 67) + r(-2, 2)
            peak *= 0.38 + 0.62 * min(1.0, abs(sin(a)) * 2.34)
            rad = 50 + layer * 44 + 27 * f + r(-1, 1)
            row.append((rad * sin(a), -2 + f * peak * (1 + 0.48 * layer), rad * cos(a)))
        rings.append(row)
    for low, high in pairwise(rings):
        for j in range(len(low)):
            face([low[j], low[j - 1], high[j - 1], high[j]], 1, (0.52, 0.61, 0.73))


# Asymmetric stratovolcano. The crater edge, branching gullies and lobes
# of incandescent basalt all share the same radial tessellation.
def cone(cx, cz, radius, peak):
    count = 144
    rings = []
    start = len(vertices)
    for k in range(29):
        u = k / 28
        row = []
        for j in range(count):
            a = tau * j / count
            groove = sin(21 * a + u * 3) + 0.59 * sin(37 * a - u * 5) + 0.46 * cos(71 * a + u * 7)
            rim = 0.033 * sin(3 * a) + 0.014 * cos(8 * a) + 0.007 * sin(17 * a)
            rad = radius * ((1 - u) * 0.86 + 0.19) * (1 + 0.094 * groove + 0.13 * sin(a * 5))
            y = -1.8 + (peak + 1.8) * u**1.83 * (1 + rim * u) + 0.23 * groove + r(-0.24, 0.24)
            row.append((cx + rad * sin(a), y, cz + rad * cos(a)))
        rings.append(row)
    for k, (low, high) in enumerate(pairwise(rings)):
        for j in range(count):
            face(
                [low[j - 1], low[j], high[j], high[j - 1]],
                3,
                (0.77, 0.62, 0.49),
                [(i / count, t / 28) for i, t in [(j - 1, k), (j, k), (j, k + 1), (j - 1, k + 1)]],
            )
    smooth.append((start, len(vertices)))
    for j in range(count):
        center = (cx, peak - 0.71, cz)
        face([rings[-1][j - 1], rings[-1][j], center, center], 2)


cone(-19, -72, 32, 19)
cone(15, 84, 35, 18)

# Uneven falls curve over a series of lips into the channel. The UV
# follows the flow, independent of the world-space strata on each side.
for side, z, height in [(-1, -17, 6.1), (1, -29, 8.8)]:
    for dz in [-2.45, 2.45]:
        for k in range(5):
            pillar(
                side * (7.9 + 1.42 * k),
                z + dz,
                1.28,
                (k + 1) * height * 0.25 + r(-0.71, 0.85),
                lean=side * 0.58,
            )
    for dz in [-1, 1]:
        pillar(side * 13.4, z + dz, 1.65, height + 0.1)
    strips = []
    for x, y, width in [
        (13, 1, 2.15),
        (11.92, 1.01, 1.86),
        (11.48, 0.96, 1.74),
        (10.9, 0.65, 1.45),
        (10.31, 0.57, 1.68),
        (9.63, 0.53, 1.8),
        (9.1, 0.32, 1.62),
        (8.21, 0.27, 1.8),
        (7.83, 0.18, 1.68),
        (7.32, 0.06, 1.97),
        (6.5, -0.04, 2.38),
    ]:
        strips.append(
            [
                (side * (x + r(-0.13, 0.13)), y * height + r(-0.13, 0.12), z + side * (j / 12 - 1) * width)
                for j in range(25)
            ]
        )
    for k, (up, down) in enumerate(pairwise(strips)):
        for j in range(24):
            face(
                [up[j], down[j], down[j + 1], up[j + 1]],
                6,
                (0.96, 0.83, 0.62),
                [
                    (j / 24, k / 10),
                    (j / 24, (k + 1) / 10),
                    ((j + 1) / 24, (k + 1) / 10),
                    ((j + 1) / 24, k / 10),
                ],
            )

# Rising cinders, using a per-particle random seed and unit corners.
corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
for i in range(675):
    side = rng.choice((-1, 1))
    x, z = side * r(4.7, 11), r(-38, 33)
    face(
        [(x + 0.012 * u, -0.11 + 0.012 * v, z) for u, v in corners],
        5,
        (r(0.02, 0.99), r(0.01, 0.99), r(0.04, 1.0)),
        corners,
    )


def bake_basalt():
    # Gather neighboring rock silhouettes in a small height field. Store
    # ambient occlusion and direct light independently so incandescent veins
    # remain luminous inside the crevices.
    field = np.full((768, 768), -0.12, dtype="f")
    for x, z, rx, rz, h in columns:
        cx, cz = 384 + 8 * x, 384 + 8 * z
        dx, dz = rx * 8, rz * 8
        left, right = np.clip([int(cx - dx), int(cx + dx) + 1], 0, 768)
        low, high = np.clip([int(cz - dz), int(cz + dz) + 1], 0, 768)
        v, u = np.mgrid[low:high, left:right]
        dist = ((u - cx) / dx) ** 2 + ((v - cz) / dz) ** 2
        height = np.where(dist < 1.0, h - 0.21 * rx * dist, -0.12)
        tile = field[low:high, left:right]
        np.maximum(tile, height, out=tile)
    data = np.array(vertices, dtype="f")
    mask = data[:, 8] == 0
    x, y, z = data[mask, :3].T

    def height(u, v):
        col = np.clip(np.rint(384 + 8 * u).astype(int), 0, 767)
        row = np.clip(np.rint(384 + 8 * v).astype(int), 0, 767)
        return field[row, col]

    occlusion = np.zeros_like(x)
    for i in range(9):
        u, v = cos(i * tau / 9), sin(i * tau / 9)
        horizon = np.zeros_like(x)
        for step in (0.44, 0.8, 1.4, 2.4, 4.6):
            rise = height(x + u * step, z + v * step) - y
            horizon = np.maximum(horizon, rise / (step + 0.14))
        occlusion += horizon / np.sqrt(1 + horizon * horizon)
    # The eclipse sits very low. Attenuate direct light behind stacked
    # pillars, leaving a cool skylight contribution in the shadows.
    blocked = np.zeros_like(x)
    for step in (0.59, 1.31, 2.18, 3.2, 4.45, 5.9, 7.64, 9.63, 12.0, 15.0, 18.0, 22.0):
        shadow = (height(x + 0.05 * step, z - step) - y - 0.225 * step) / (0.72 + 0.083 * step)
        blocked = np.maximum(blocked, shadow)
    data[mask, 3] = 1.0 - np.clip(blocked, 0.0, 1.0)
    data[mask, 6] *= np.clip(1.08 - 0.87 * occlusion / 9, 0.25, 1.0)
    return data


vertices = bake_basalt()
export(root / "valley.glb", vertices, indices, smooth_ranges=smooth, compact=True, landscape=True)
