"""Bake the Atlantis observatory into two indexed mesh sections with two small material atlases."""

import random
from math import cos, pi, sin, tau
from pathlib import Path

import numpy as np
from mesh_export import export
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1] / "assets" / "atlantis"
root.mkdir(exist_ok=True)
random.seed(347)
r = random.uniform
pick = random.choice
rng = np.random.default_rng(67)
image = Image.new("RGBA", (1024, 1024))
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


# Hammered bronze, patinated steel, grooved column facings and limestone.
grain = noise(256)
vein = noise(7) + 0.22 * noise(22) + 0.075 * noise(100)
worn = np.exp(-abs(vein) * 9)
# The monochrome tiles need only one colour channel. Store the two
# components of a slope map in GB and mineral exposure in linear alpha.
def relief(index, value, height, weathering):
    dy, dx = np.gradient(height)
    slopes = np.stack((dx, dy), axis=-1)
    packed = np.clip(0.5 - 0.5 * slopes, 0, 1)
    # atlas.png uses the sRGB loader. Encode the slopes before quantizing.
    srgb = np.where(
        packed < 0.0031308, 12.92 * packed, 1.055 * packed ** (1 / 2.4) - 0.055
    )
    tile(index, np.dstack((value, srgb * 255, weathering * 255)))


brushing = noise(64, 4)
hammer = noise(9)
cast = noise(22)
patina = noise(9)
edge = np.minimum.reduce((x, y, 1 - x, 1 - y))
bevel = np.minimum(edge * 256, 9)
oxide = np.clip(0.31 - 0.4 * hammer + 0.35 * worn - 0.14 * grain, 0, 1)
relief(
    0,
    210 + 7 * grain + 10 * brushing + 15 * hammer - 16 * worn,
    0.045 * grain + 0.48 * hammer + 0.13 * brushing + 0.26 * bevel - 0.48 * oxide,
    oxide**3,
)
relief(
    1,
    198 + 8 * grain + 12 * cast + 6 * patina - 37 * worn,
    0.11 * grain + 0.36 * bevel + cast - 0.62 * worn,
    np.clip(0.3 - 0.34 * patina - 0.13 * cast, 0, 1),
)
reed = np.cos(tau * x * 4)
groove = np.exp(-18 * abs(np.sin(4 * x * pi)))
relief(
    2,
    204 + 9 * grain + 23 * reed - 124 * groove,
    0.07 * grain + 3.9 * reed - groove + 0.18 * bevel,
    worn,
)
pits = noise(55)
blocks = noise(7)
relief(
    3,
    176 + 17 * grain + 18 * pits + 28 * blocks - 44 * worn,
    0.16 * grain + 0.84 * pits + 3.2 * blocks - 1.2 * worn,
    np.clip(0.56 - blocks * 0.34 + 0.26 * worn, 0, 1),
)
# Scalloped nacre mosaics with brass inlay, stamped stud plates.
for i in range(2):
    a, b = x * 4, y * 4
    radius = np.sqrt(((a + 0.5) % 1 - 0.5) ** 2 + (b % 1) ** 2)
    outer = np.sqrt((a % 1 - 0.5) ** 2 + ((b + 0.5) % 1) ** 2)
    m = np.where((radius < 0.56) & (b % 1 < 0.5), radius, outer)
    wave = np.cos(m * 56)
    value = 0.94 + 0.11 * np.sin(m * 14) + 0.09 * wave + 0.04 * grain - 0.32 * worn
    value *= np.where((a * 8 % 1 < 0.076) | (b * 8 % 1 < 0.07), 0.61, 1)
    base = value[:, :, None] * ([62, 121, 124] if not i else [35, 69, 84])
    base[wave > 0.79] = [206, 157, 85]
    edge = np.minimum(np.minimum(x, y), np.minimum(1 - x, 1 - y))
    base[edge < 0.023] = [5, 16, 22]
    base[(edge > 0.024) & (edge < 0.033)] = [239, 184, 98]
    tile(i + 4, base)
# Thin bronze leading and a crown of lancets on each opal glass pane.
lancet = np.abs(2 * x - 1) ** 1.6
frame_edge = np.minimum(y, 1 - y) - (0.045 + 0.085 * (1 - lancet))
leading = np.minimum(abs(frame_edge), abs(frame_edge + 0.036))
glass = 229 + 9 * grain - 28 * np.cos(x * 8 * tau) ** 12
glass *= 0.66 + 0.52 * np.sin(pi * y)
glass *= np.where(leading < 0.014, 0.14, np.where(frame_edge < 0, 0.65, 1))
tile(6, glass)
tile(7, 248 + 3 * grain - 43 * worn)
# Generate branching sea fans directly at half-texel resolution.
for variation in range(8):
    coral = Image.new("RGBA", (512, 512))
    draw = ImageDraw.Draw(coral)

    def branch(cx, cy, angle, length, depth, variation=variation, draw=draw):
        tx, ty = cx + sin(angle) * length, cy - cos(angle) * length
        if not 13 < tx < 499 or not 12 < ty < 500:
            return
        diameter = int((depth + 1) ** 1.39 * (1.9 if variation % 2 else 0.93))
        tint = int(r(210, 245) - depth * 17)
        draw.line((cx, cy, tx, ty), fill=(tint, tint, tint, 255), width=diameter)
        d = diameter * 0.51
        draw.ellipse((tx - d, ty - d, tx + d, ty + d), fill=(tint, tint, tint, 255))
        if depth:
            for k in [-1, 1]:
                branch(
                    tx,
                    ty,
                    0.86 * angle + r(0.13, 0.67) * k,
                    length * r(0.62, 0.98),
                    depth - 1,
                )
        else:
            d = r(1.7, 5)
            draw.ellipse((tx - d, ty - d, tx + d, ty + d), fill="white")

    for k in range(-3, 4):
        branch(256, 495, 0.44 * k, r(66, 113), 6 if variation % 2 else 7)
    # Keep fine edges premultiplied across mip levels.
    rgba = np.array(coral.resize((256, 256)), dtype=np.float32)
    rgba[:, :, :3] *= rgba[:, :, 3:4] / 255
    tile(8 + variation, rgba)
image.save(root / "atlas.png")
vertices, indices = [], []
smooth = []
brass = ("ffbf68", 1, 0)
bronze = ("bd7437", 1, 0)
aqua = ("37606a", 0, 1)
steel = ("203846", 0, 1)
flute = ("497481", 0, 2)
lamp = ("ffdf9b", 3, 6)
strip = ("64ffff", 4, 7)
rock = ("69857c", 5, 3)


def frame(x=0, z=0, yaw=0):
    global ox, oz, c, s
    ox, oz, c, s = x, z, cos(yaw), sin(yaw)


frame()


def face(points, mat, reverse=False):
    col, mode, index = mat
    rgb = tuple(u / 255 for u in bytes.fromhex(col))
    divisions = 1 if mode == 11 else 4
    a, b = index % divisions, index // divisions
    corners = [(0.01, 0.99), (0.99, 0.99), (0.99, 0.01), (0.01, 0.01)]
    if mode == 11:
        corners = [(0, 0), (1, 0), (1, 1), (0, 1)]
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
            mode / 16,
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


def staff(p, q, a, b, mat, n=5):
    p, q = np.array(p), np.array(q)
    axis = q - p
    axis = axis / np.linalg.norm(axis)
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


def curve(cx, cy, z, profile, start, end, n=32):
    # Extrude a moulding along the inside of the viewing tunnel.
    prev = None
    for i in range(n + 1):
        a = start + (end - start) * i / n
        row = [(cx + cos(a) * rad, cy + sin(a) * rad, z + dz) for rad, dz, _ in profile]
        if prev:
            for k, (_, _, mat) in enumerate(profile[:-1]):
                if mat:
                    face([prev[k], prev[k + 1], row[k + 1], row[k]], mat)
        prev = row


def mould(cx, cy, z, rad, width, depth, mat, start=0, end=tau, n=32):
    curve(
        cx,
        cy,
        z,
        [
            (rad, -depth, mat),
            (rad, depth, mat),
            (rad + width, depth, mat),
            (rad + width, -depth, mat),
            (rad, -depth, None),
        ],
        start,
        end,
        n,
    )


def fixture(x, z):
    column(
        x,
        z,
        [
            (h, d, m)
            for h, d, m in [
                (0, 0.34, steel),
                (0.12, 0.34, bronze),
                (0.18, 0.28, brass),
                (0.24, 0.25, steel),
                (0.39, 0.194, aqua),
                (0.54, 0.139, bronze),
                (0.62, 0.221, brass),
                (0.73, 0.268, steel),
                (0.78, 0.245, brass),
                (0.81, 0.23, lamp),
                (1.43, 0.209, lamp),
                (1.52, 0.19, brass),
                (1.57, 0.235, steel),
                (1.62, 0.221, bronze),
                (1.69, 0.099, brass),
                (1.76, 0, brass),
            ]
        ],
        12,
    )
    for i in range(6):
        a = tau * i / 6
        staff(
            (x + 0.25 * sin(a), 0.74, z + 0.25 * cos(a)),
            (x + 0.214 * sin(a), 1.55, z + 0.214 * cos(a)),
            0.026,
            0.014,
            bronze,
            4,
        )


for side in (-1, 1):
    box(5.1 * side, -0.31, 0, 3.2, 0.59, 56, steel)
    box(0, -0.31, 26 * side, 7, 0.59, 4, steel)
    for j in range(-14, 14):
        for k in range(2):
            x = (4.28 + 1.56 * k) * side
            face(
                [
                    (x - 0.78, 0, 2 * j + 2),
                    (x + 0.78, 0, 2 * j + 2),
                    (x + 0.78, 0, 2 * j),
                    (x - 0.78, 0, 2 * j),
                ],
                ("ffffff", 2, 4 + k),
            )
    for x, h, w, mat in [
        (3.6, 0.125, 0.21, aqua),
        (3.59, 0.144, 0.17, brass),
        (3.87, 0.012, 0.048, bronze),
        (4.96, 0.013, 0.055, brass),
        (5.17, 0.016, 0.064, strip),
        (6.34, 0.312, 0.49, steel),
        (6.34, 0.355, 0.445, bronze),
        (6.34, 0.39, 0.4, brass),
        (6.31, 0.96, 0.15, bronze),
        (6.31, 1.0, 0.125, brass),
    ]:
        box(
            side * x, h * 0.5 if h < 0.33 else h, 0, w, h if h < 0.33 else 0.05, 56, mat
        )
    for j in range(-14, 15):
        box(side * 6.31, 0.68, j * 2, 0.085, 0.6, 0.085, aqua)
    for j in range(4):
        x = (j - 2) * 1.75
        for k in range(2):
            z = (25 + k * 2) * side
            face(
                [
                    (x, 0, z + 1),
                    (x + 1.75, 0, z + 1),
                    (x + 1.75, 0, z - 1),
                    (x, 0, z - 1),
                ],
                ("ffffff", 2, 4),
            )
    box(0, 0.074, 24.11 * side, 7, 0.16, 0.24, steel)
    box(0, 0.157, 24.11 * side, 7, 0.036, 0.193, brass)

for j in range(-3, 4):
    z = 8 * j
    for side in (-1, 1):
        fixture(side * 5.15, z)
        x = side * 6.46
        column(
            x,
            z,
            [
                (0, 0.62, steel),
                (0.51, 0.59, steel),
                (0.61, 0.53, bronze),
                (0.69, 0.46, brass),
                (1.45, 0.34, flute),
                (1.54, 0.36, brass),
                (1.85, 0.44, aqua),
                (2.05, 0.47, bronze),
            ],
            12,
        )
        for k in [-1, 0, 1]:
            h = 2.28 - abs(k) * 0.41
            box(
                x - side * 0.472, h * 0.5 + 0.22, z + k * 0.194, 0.093, h, 0.118, bronze
            )
            box(
                x - side * 0.532,
                h * 0.5 + 0.27,
                z + k * 0.194,
                0.037,
                h - 0.18,
                0.061,
                strip,
            )
    curve(
        0,
        2,
        z,
        [
            (6.01, -0.32, bronze),
            (6.01, -0.21, aqua),
            (6.01, -0.06, strip),
            (6.01, 0.06, aqua),
            (6.01, 0.21, bronze),
            (6.01, 0.32, brass),
            (6.09, 0.39, steel),
            (6.58, 0.39, bronze),
            (6.7, 0.28, aqua),
            (6.7, -0.28, bronze),
            (6.58, -0.39, steel),
            (6.09, -0.39, brass),
            (6.01, -0.32, None),
        ],
        0,
        pi,
        36,
    )
    for side in [-1, 1]:
        mould(0, 2, z + side * 0.394, 6.23, 0.093, 0.024, brass, 0, pi, 36)
    # Sealed cross-section under the removable roof in tactical view.
    for side in (-1, 1):
        box(6.278 * side, 2.951, z, 0.646, 0.049, 0.74, steel)
    # Gilded fluting terminates behind diamond-shaped keystones.
    for k in [3, 9, 15]:
        a = pi * k / 18
        for side in (-1, 1):
            frame()
            for w, h, depth, mat in [
                (0.57, 0.455, 0.42, bronze),
                (0.48, 0.38, 0.46, brass),
                (0.33, 0.31, 0.5, aqua),
                (0.115, 0.167, 0.52, strip),
            ]:
                pts = [
                    (
                        rad * cos(a) - u * sin(a),
                        2 + rad * sin(a) + u * cos(a),
                        z + side * depth,
                    )
                    for u, rad in [
                        (-w, 6.316),
                        (0, 6.316 - h),
                        (w, 6.316),
                        (0, 6.316 + h),
                    ]
                ]
                face(pts, mat, side > 0)
    # Bosses with inlaid enamel studs.
    for q in range(1, 18):
        a = pi * q / 18
        x, y = 6.29 * cos(a), 2 + 6.29 * sin(a)
        staff((x, y, z - 0.451), (x, y, z + 0.451), 0.094, 0.094, bronze, 6)
        for side in [-1, 1]:
            staff(
                (x, y, z + side * 0.451), (x, y, z + side * 0.487), 0.082, 0, brass, 6
            )
# Ribbed guardrail braces. Two concentric fans per bay.
for side in (-1, 1):
    for i in range(-3, 3):
        frame(6.31 * side, i * 8 + 4, pi / 2)
        for x in (-2, 2):
            for rad in (0.32, 0.46):
                mould(x, 0.403, 0, rad, 0.038, 0.037, bronze, 0, pi, 12)
            for j in range(7):
                a = (j + 0.5) * pi / 7
                staff(
                    (x, 0.401, 0),
                    (x + 0.31 * cos(a), 0.401 + 0.31 * sin(a), 0),
                    0.024,
                    0.009,
                    brass,
                    4,
                )
        for sign in (-1, 1):
            # Articulated corner bracket between each hoop and glass stringer.
            for k in range(3):
                h = 0.95 + 0.41 * k
                d = 2.04 + 0.39 * k
                x0 = 3.77 * sign
                prev = (x0, 2 + h, 0)
                for j in range(1, 9):
                    a = pi * j / 16
                    pt = (
                        x0 - sign * d * (1 - cos(a)),
                        2 + h + (5.345 - 2 - h) * sin(a),
                        -0.516 * side * sin(a),
                    )
                    staff(prev, pt, 0.024, 0.024, bronze if k != 1 else brass, 4)
                    prev = pt
frame()
for a in [pi / 6, pi / 2, 5 * pi / 6]:
    box(6.69 * cos(a), 2 + 6.69 * sin(a), 0, 0.137, 0.137, 56, bronze)

# Portal with a radial grille, stepped voussoirs and circular tracery.
for side in [-1, 1]:
    frame(0, side * 27.6, 0 if side < 0 else pi)
    for rad, w, d, mat in [
        (5.71, 0.47, 0.36, steel),
        (5.57, 0.16, 0.38, bronze),
        (5.51, 0.065, 0.392, strip),
        (5.34, 0.16, 0.311, brass),
        (4.97, 0.088, 0.15, brass),
        (4.72, 0.055, 0.12, bronze),
    ]:
        mould(0, 2, 0, rad, w, d, mat, -0.43, pi + 0.43, 48)
    for j in range(39):
        a = -0.342 + j * (pi + 0.684) / 38

        def ray(rad, a=a):
            return (rad * cos(a), 2 + rad * sin(a), 0)

        staff(ray(4.76 if j % 3 else 4.34), ray(5.5), 0.028, 0.094, brass, 5)
    for k in (-1, 1):
        box(k * 5.9, 1, 0, 1.38, 2, 0.66, flute)
        for j in range(4):
            h = 1.59 + j * 0.23
            box(k * (4.12 + j * 0.26), h * 0.5, 0.26, 0.19, h, 0.42, bronze)
            box(k * (4.12 + j * 0.26), h * 0.5, 0.485, 0.064, h * 0.87, 0.051, lamp)
    for h, w, d, mat in [
        (0.21, 13, 1.17, steel),
        (0.45, 12, 0.88, bronze),
        (0.6, 11.5, 0.57, steel),
        (0.74, 10, 0.54, brass),
    ]:
        box(0, h, 0, w, 0.17, d, mat)
    for rad, mat in [(1.08, bronze), (0.95, strip), (0.88, aqua), (0.71, brass)]:
        mould(0, 0.65, 0.39, rad, 0.1, 0.15, mat, 0, pi, 24)
    for j in range(11):
        a = 0.1 + j * (pi - 0.2) / 10
        staff(
            (0, 0.65, 0.47),
            (0.76 * cos(a), 0.65 + 0.76 * sin(a), 0.47),
            0.086,
            0.032,
            brass,
        )
    for j in range(9):
        a = 0.21 + j * (pi - 0.42) / 8
        staff(
            (1.14 * cos(a), 0.65 + 1.14 * sin(a), 0.5),
            (1.62 * cos(a), 0.65 + 1.62 * sin(a), 0.5),
            0.079,
            0,
            brass,
        )
frame()
print("Gallery", len(indices) // 3)

# Keep the sea garden independent of the seeded fish and plankton paths.
garden = random.Random(8027)


def encrust(h, cap):
    """Grow tiered table corals and fans from a ruined column."""
    yaw = garden.uniform(0, tau)
    # The rim of each shelf catches the light, with a dark underside.
    tint = garden.choice(["b96c41", "ad4861", "308c85"])
    for tier in range(2):
        a = yaw + tier * 0.51
        w = garden.uniform(0.66, 1.12) * (1 - 0.26 * tier)
        cx, cz = 1.04 * sin(a), 1.04 * cos(a)
        y = h - 1.48 + 0.42 * tier
        edge = []
        for j in range(10):
            t = j * tau / 10
            d = w * garden.uniform(0.79, 1.15)
            edge.append(
                (
                    cx + d * sin(t),
                    y + d * (0.26 + 0.1 * sin(3 * t + a)),
                    cz + d * cos(t),
                )
            )
        lower = [(u, v - 0.063 * w, z) for u, v, z in edge]
        for j in range(10):
            face([lower[j - 1], lower[j], edge[j], edge[j - 1]], ("ffbc7b", 9, 0))
            center = (cx, y, cz)
            face([center, edge[j - 1], edge[j], center], (tint, 9, 3))
            root = (cx, y - 0.23, cz)
            face([root, lower[j], lower[j - 1], root], ("48293d", 9, 3))
    # Keep the small fans asymmetric so the outline of each capital survives.
    for j in range(3):
        a = yaw + j * 1.97
        dx, dz = 0.54 * sin(yaw), 0.54 * cos(yaw)
        half = garden.uniform(0.37, 0.94)
        points = [
            (
                dx + half * (u * sin(a) + v * 0.37),
                h + cap - 0.09 + half * v,
                dz + half * u * cos(a),
            )
            for u, v in ((-1, -0.38), (1, -0.38), (1, 1.72), (-1, 1.72))
        ]
        mat = (tint, 6, garden.randrange(8, 16))
        face(points, mat)
        face(points, mat, True)


def kelp(x, y, z, scale):
    """A loose fan of twisting ribbon blades swept along the tunnel."""
    frame(x, z)
    flow = garden.uniform(0.36, 0.82)
    for blade in range(6):
        a = blade * 2.4
        height = scale * garden.uniform(1.65, 3.46)
        width = garden.uniform(0.067, 0.148)
        phase = garden.uniform(-1, 1)
        mid = garden.choice(["4b9e75", "317761", "78985a"])
        prev = None
        for j in range(8):
            t = j / 7
            theta = a + 2.65 * t + 0.36 * sin(8 * t + phase)
            w = width * (0.07 + sin(pi * t) ** 0.61)
            center = (
                sin(a) * (0.18 + 0.38 * t) + 0.13 * sin(9 * t + phase),
                y + height * t,
                cos(a) * (0.23 + 0.61 * t) + flow * t * t + 0.16 * sin(7 * t + phase),
            )
            row = [
                (
                    center[0] + k * w * cos(theta),
                    center[1],
                    center[2] + k * w * sin(theta),
                )
                for k in (-1, 1)
            ]
            if prev:
                points = [prev[0], prev[1], row[1], row[0]]
                mat = (mid if j < 6 else "95c978", 9, 1)
                first = len(vertices)
                face(points, mat)
                face(points, mat, True)
                # Bytes 144..151 all round to mode 9. Each blade row has
                # one sway weight, including vertices shared across faces.
                for k in range(first, len(vertices)):
                    vertex = vertices[k]
                    row_index = j if vertex[1] == center[1] else j - 1
                    vertices[k] = (*vertex[:-1], (144 + row_index) / 255)
            prev = row


# Eroded ruins, crooked columns and colonies of sea fans.
for side in [-1, 1]:
    for i in range(15):
        x = side * r(11, 24)
        z = i * 5 - 35
        frame(x, z, r(0, tau))
        h = r(0.31, 11)
        start = len(vertices)
        column(
            0,
            0,
            [
                (-4, 2, rock),
                (-0.6, 1.5, rock),
                (-0.31, 1.2, rock),
                (h - 0.38, 0.83, ("60847f", 5, 2)),
                (h - 0.33, 0.98, rock),
                (h - 0.12, 0.97, rock),
                (h, 1.17, rock),
                (h + 0.19, 1.31, rock),
                (h + 0.26, 0, rock),
            ],
            10,
        )
        if i % 3:
            box(0, h + 0.38, 0, 2.57, 0.38, 2.57, rock)
            box(0, h + 0.59, 0, 2.39, 0.13, 2.36, rock)
            if i % 2:
                box(0, h + 0.88, 0.2, 2.28, 0.46, 1.9, rock)
        else:
            column(
                0,
                0,
                [
                    (h + 0.19, 1.24, rock),
                    (h + 0.36, 1.21, rock),
                    (h + 0.51, 0.98, rock),
                    (h + 1.46, 0.79, rock),
                    (h + 1.47, 0, rock),
                ],
                10,
            )
        if h > 2.2 and i % 4 != 0:
            encrust(h, 1.47 if i % 3 == 0 else (1.11 if i % 2 else 0.65))
        for k in range(start, len(vertices)):
            vx, vy, vz, *rest = vertices[k]
            tilt = 0.28 * cos(i * 11 + side)
            chips = max(0.0, min(vy - h + 0.32, 1.0)) * sin(vz * 4.67 + vx * 1.46)
            vertices[k] = (
                vx + vy * tilt,
                vy - 0.4 * abs(chips),
                vz + vy * 0.17 * sin(i),
                *rest,
            )
    for j in range(4):
        frame(side * (16 + j * 5.6), side * r(45, 56), r(0, tau))
        h = r(9, 22)
        column(
            0,
            0,
            [
                (-5, 3, rock),
                (1.2, 2, rock),
                (h - 2, 1.57, ("63847d", 5, 2)),
                (h, 2.59, rock),
                (h + 0.43, 0, rock),
            ],
            10,
        )


def reef(x, y, z, size):
    frame(x, z, r(0, tau))
    prev = None
    for h, rad in [(-1.3, 1.11), (0.39, 0.95), (0.78, 0.71), (0.91, 0.029)]:
        row = [
            (
                sin(i * tau / 7) * size * rad * r(0.82, 1.21),
                y + size * (h + r(-0.14, 0.17)),
                cos(i * tau / 7) * size * rad * r(0.85, 1.15),
            )
            for i in range(7)
        ]
        if prev:
            for i in range(7):
                face([prev[i - 1], prev[i], row[i], row[i - 1]], rock)
        prev = row
    hue = pick(
        [
            ["ca2450", "ff562a"],
            ["df5923", "ebbc52"],
            ["6d347f", "9d72bb"],
            ["378486", "76c2ad"],
        ]
    )
    for k in range(4):
        ox, oz = r(-0.6, 0.6) * size, r(-0.55, 0.55) * size
        color = pick(hue)
        h = y + 0.53 * size
        scale = r(0.34, 1.13) * size
        for i in range(3):
            a = i * tau / 3
            dx, dz = cos(a) * scale, sin(a) * scale
            tx, tz = ox + 0.31 * dz, oz - 0.31 * dx
            pts = [
                (ox - dx, h, oz - dz),
                (ox + dx, h, oz + dz),
                (tx + dx, h + scale * 1.64, tz + dz),
                (tx - dx, h + scale * 1.64, tz - dz),
            ]
            mat = (color, 6, pick(range(8, 16)))
            face(pts, mat)
            face(pts, mat, True)
        staff(
            (ox, h, oz),
            (ox, h + size * 0.43, oz),
            0.119 * size,
            0.044 * size,
            (color, 9, 3),
        )


for side in [-1, 1]:
    for j in range(57):
        size = r(0.54, 2.14) * (0.82 + 0.32 * cos(j * 0.71))
        x, y, z = side * (6.98 + size * r(1.04, 3.47)), r(-1.74, -0.97), r(-32, 32)
        reef(x, y, z, size)
        if j % 5 == 1:
            kelp(x, y + 0.41 * size, z, min(1.52, 0.94 + 0.45 * size))
    for j in range(24):
        x = r(-13, 13)
        reef(x, -1.31, side * r(30, 38), r(0.81, 1.37) + abs(x) * 0.14)
frame()
print("Reef", len(indices) // 3)


def encode_origin(start, x, z):
    # Live swimmers orbit their school origins. Keep the atlas coordinates
    # in the fractional part of UV, and bake the shared centre into the rest.
    for k in range(start, len(vertices)):
        px, py, pz, u, v, *color = vertices[k]
        vertices[k] = (px, py, pz, u + 60 + round(x), v + 60 + round(z), *color)


def manta(x, y, z, size):
    def pt(a, b, c):
        return x + size * a, y + size * b, z + size * c

    top = ("18506a", 8, 1)
    belly = ("74a5af", 8, 7)
    gloss = ("49767b", 8, 0)
    start = len(vertices)
    row = None
    for i in range(-32, 33):
        u = i / 32
        span = abs(u)
        prev = row
        row = []
        front = 1.36 - 0.69 * span - 1.58 * span**2
        back = -2.22 + 0.98 * sin(pi * span * 0.93) + 1.23 * span
        # Roll both edges into a narrow tip without crossing the leading edge.
        back = min(back, front - 0.034)
        assert back < front
        mid = 0.66 * span**2 - 0.37 * sin(pi * span)
        thick = (0.09 + 0.52 * np.exp(-23 * span**2)) * (1 - span**4) + 0.004
        for j in range(20):
            a = tau * j / 20
            row.append(
                pt(
                    back + (front - back) * (0.5 + 0.5 * cos(a)),
                    mid + thick * sin(a) * (1 + 0.51 * cos(a)),
                    span * 4.75 * np.sign(u),
                )
            )
        if prev:
            for j in range(20):
                mat = (
                    belly
                    if j > 10 or j == 0
                    else (gloss if j == 1 or j == 4 and 0.18 < span < 0.48 else top)
                )
                face([prev[j - 1], prev[j], row[j], row[j - 1]], mat)
    smooth.append((start, len(vertices)))
    for side in [-1, 1]:
        # Rolled cephalic fins, with the pale inner lip turning inward.
        # A pinched section gives a groove down the length of the roll.
        fin_start = len(vertices)
        previous = None
        for i in range(12):
            f = i / 11
            width = 0.31 * (1 - f**1.6) ** 0.62 + 0.008
            rise = -0.12 * sin(pi * f) + 0.17 * f**3 - 0.095
            spread = 0.68 + 0.17 * sin(pi * f) - 0.16 * f
            ring = []
            for j in range(14):
                a = j * tau / 14 + f * 1.26
                pinch = 0.48 if j == 9 else 1.0
                ring.append(
                    pt(
                        0.7 + 1.58 * f,
                        rise + width * pinch * cos(a),
                        side * (spread + width * pinch * sin(a)),
                    )
                )
            if previous:
                for j in range(14):
                    mat = belly if j in (8, 11) else top
                    face(
                        [previous[j - 1], previous[j], ring[j], ring[j - 1]],
                        mat,
                        side < 0,
                    )
            previous = ring
        smooth.append((fin_start, len(vertices)))
        # Lateral eyes sit just outside the roll at its root.
        staff(
            pt(0.93, -0.09, 0.86 * side),
            pt(0.93, -0.09, 1.11 * side),
            size * 0.165,
            size * 0.085,
            gloss,
            10,
        )
        staff(
            pt(0.93, -0.09, 1.105 * side),
            pt(0.93, -0.09, 1.16 * side),
            size * 0.082,
            size * 0.006,
            ("031925", 8, 0),
            10,
        )
    # The taper follows one centreline, with enough joints for the
    # delayed lateral wave at the end of each fin stroke.
    last = None
    for i in range(15):
        f = i / 14
        radius = 0.015 + 0.153 * (1 - f) ** 2.1
        ring = [
            pt(
                -1.55 - 4.71 * f,
                0.09 * sin(pi * f) - 0.18 * f * f + radius * cos(j * tau / 6),
                radius * sin(j * tau / 6),
            )
            for j in range(6)
        ]
        if last:
            for j in range(6):
                face([last[j - 1], ring[j - 1], ring[j], last[j]], top)
        last = ring
    staff(pt(-1.54, 0.16, 0), pt(-2.15, 0.75, 0), size * 0.268, 0.006, top)

    # Pack the individual scale into the low bits of the material tag.
    # Local coordinates in the fractional UVs keep wing motion and markings
    # continuous across all quads, including the horns and tail.
    code = 124 + round((size - 1.2) / 0.06)
    assert round(code * 16 / 255) == 8
    for k in range(start, len(vertices)):
        px, py, pz, _, _, red, green, blue, _ = vertices[k]
        u = 0.72 + (px - x) / (10 * size)
        v = 0.5 + (pz - z) / (10 * size)
        assert 0 < u < 1 and 0 < v < 1
        vertices[k] = (px, py, pz, u, v, red, green, blue, code / 255)
    encode_origin(start, x, z)


manta(-3.6, 5.34, -43, 1.78)
manta(1, 6.71, 41, 1.19)
manta(0.9, 13.68, -5, 1.27)
manta(-8.7, 13.01, -23, 1.4)


def shoal(x, y, z, n, s):
    start = len(vertices)
    mode = 7.25 if abs(x) > 12 else 7
    for _ in range(n):
        first = len(vertices)
        ox = x + random.gauss(0, 3.33) * s
        oy = y + random.gauss(0, 0.81) * s
        oz = z + random.gauss(0, 1.3) * s
        size = s * r(0.4, 1.07)
        angle = r(-0.28, 0.28)

        def pt(a, b, c, ox=ox, oy=oy, oz=oz, size=size, angle=angle):
            return ox + size * a, oy + size * (b + a * angle), oz + size * c

        top = (pick(["386c7e", "216382", "df9441", "1b5269"]), mode, 0)
        belly = ("aecfd8", mode, 0)
        prev = None
        for a, h in [(-0.48, 0.04), (-0.07, 0.183), (0.24, 0.14), (0.49, 0.011)]:
            row = [
                pt(a, h * sin(j * tau / 6), h * 0.56 * cos(j * tau / 6))
                for j in range(6)
            ]
            if prev:
                for j in range(6):
                    face(
                        [prev[j - 1], prev[j], row[j], row[j - 1]],
                        top if 0 < j <= 3 else belly,
                        True,
                    )
            prev = row
        for sign in [-1, 1]:
            points = [
                pt(-0.37, 0, 0),
                pt(-0.69, 0.22 * sign, 0),
                pt(-0.58, 0.04 * sign, 0),
                pt(-0.48, -0.03 * sign, 0),
            ]
            face(points, top)
            face(points, top, True)
        # The sixteen byte values that round to mode 7 encode two paths
        # and eight body lengths. Fixed UVs describe the fish before pitch.
        code = (112 if mode > 7 else 104) + round((size - 0.24) * 7)
        assert 104 <= code < 120 and (code >= 112) == (mode > 7)
        for k in range(first, len(vertices)):
            px, py, pz, _, _, red, green, blue, _ = vertices[k]
            a = (px - ox) / size
            b = (py - oy) / size - a * angle
            u, v = 0.58 + 0.8 * a, 0.5 + 2 * b
            assert 0 < u < 1 and 0 < v < 1
            vertices[k] = (px, py, pz, u, v, red, green, blue, code / 255)
    encode_origin(start, x, z)


for side in [-1, 1]:
    shoal(-1, 2.8, side * 36, 64, 1.14)
    shoal(1, 11.34, side * 17, 74, 0.61)
    for j in [-12, 9]:
        shoal(side * 18, 3.77, j, 48, 0.68)

for i in range(1550):
    x, y, z = r(-17, 17), r(0, 14), r(-41, 41)
    if abs(x) < 6.71 and y < 8.7 and abs(z) < 28:
        continue
    face(
        [(x, y, z), (x + 0.01, y, z), (x + 0.01, y + 0.01, z), (x, y + 0.01, z)],
        ("92eaff", 11, 0),
    )
# Inward facing cube encloses the scene even in the reflection pass.
for i in range(4):
    frame(0, 0, i * pi / 2)
    face(
        [(-150, -150, -150), (150, -150, -150), (150, 150, -150), (-150, 150, -150)],
        ("ffffff", 10, 0),
    )
frame()
for y in [-150, 150]:
    face(
        [(-150, y, 150), (150, y, 150), (150, y, -150), (-150, y, -150)],
        ("ffffff", 10, 0),
        y > 0,
    )
export(root / "valley.glb", vertices, indices, smooth_ranges=smooth, compact=True, landscape=True)
