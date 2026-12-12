"""Bake a tileable, stylized planetary map for the Ares Basin sky."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

root = Path(__file__).resolve().parents[1] / "assets" / "mars"
W, H = 768, 384
rng = np.random.default_rng(1972)
v, u = np.indices((H, W), dtype="f")
lat = 90 - (v + 0.5) * 180 / H


def field(n, stretch=1):
    # Crop the middle period after interpolation so both ends of the
    # longitude axis have the same slope as well as the same value.
    a = rng.standard_normal((stretch * n // 2, n), dtype="f")
    return np.asarray(
        Image.fromarray(np.tile(a, (1, 3))).resize((3 * W, H), Image.Resampling.BICUBIC)
    )[:, W : 2 * W]


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def project(coords):
    return [(round((x + 180) * W / 360), round((90 - y) * H / 180)) for x, y in coords]


# Hand-drawn continental silhouettes. Work in degrees to make it easy to
# place features and wrap islands across the anti-meridian.
mask = Image.new("L", (W, H))
pen = ImageDraw.Draw(mask)
for outline in [
    [
        (-168, 66),
        (-156, 71),
        (-124, 69),
        (-108, 72),
        (-96, 68),
        (-83, 69),
        (-94, 59),
        (-80, 52),
        (-78, 62),
        (-58, 53),
        (-66, 46),
        (-60, 45),
        (-74, 40),
        (-81, 31),
        (-80, 25),
        (-88, 30),
        (-97, 27),
        (-97, 19),
        (-90, 19),
        (-86, 22),
        (-87, 16),
        (-78, 8),
        (-82, 8),
        (-94, 16),
        (-106, 21),
        (-117, 33),
        (-125, 44),
        (-124, 51),
        (-139, 60),
        (-151, 59),
        (-164, 54),
        (-158, 60),
    ],
    [
        (-80, 9),
        (-73, 12),
        (-62, 10),
        (-51, 4),
        (-49, -1),
        (-35, -6),
        (-39, -18),
        (-48, -25),
        (-54, -34),
        (-63, -42),
        (-68, -55),
        (-74, -53),
        (-71, -32),
        (-75, -16),
        (-81, -5),
    ],
    [(-73, 78), (-52, 84), (-15, 81), (-23, 70), (-45, 59), (-58, 65), (-54, 74)],
    [
        (-17, 14),
        (-16, 28),
        (-5, 36),
        (11, 37),
        (20, 32),
        (33, 31),
        (43, 12),
        (51, 11),
        (42, -1),
        (39, -13),
        (34, -24),
        (27, -34),
        (18, -35),
        (11, -19),
        (13, -9),
        (9, 4),
        (-7, 5),
    ],
    [
        (-10, 36),
        (-9, 44),
        (-2, 44),
        (-5, 49),
        (7, 54),
        (15, 55),
        (5, 59),
        (18, 69),
        (31, 71),
        (24, 60),
        (41, 68),
        (61, 69),
        (73, 73),
        (96, 77),
        (119, 73),
        (138, 72),
        (165, 69),
        (180, 68),
        (180, 64),
        (161, 59),
        (156, 50),
        (151, 60),
        (140, 54),
        (134, 44),
        (126, 39),
        (129, 35),
        (122, 38),
        (120, 28),
        (109, 20),
        (106, 10),
        (100, 14),
        (104, 1),
        (99, 6),
        (98, 16),
        (89, 22),
        (79, 8),
        (71, 20),
        (66, 25),
        (57, 25),
        (50, 30),
        (55, 21),
        (44, 13),
        (34, 31),
        (28, 37),
        (23, 36),
        (19, 44),
        (12, 46),
        (17, 39),
        (14, 38),
        (8, 44),
        (3, 43),
        (-1, 37),
    ],
    [
        (112, -22),
        (121, -17),
        (130, -12),
        (138, -17),
        (143, -11),
        (154, -27),
        (150, -37),
        (139, -35),
        (130, -31),
        (116, -35),
    ],
    [(130, 32), (140, 39), (143, 45), (146, 43), (141, 35)],
    [(95, 6), (106, -6), (102, -5)],
    [(108, 1), (117, 7), (119, -3), (113, -4)],
    [(105, -7), (116, -8), (114, -10)],
    [(131, -2), (142, -3), (151, -10), (140, -9)],
    [(166, -46), (173, -41), (178, -36), (174, -43)],
    [(44, -16), (50, -12), (47, -25), (43, -24)],
    [(-6, 58), (-3, 51), (2, 51), (-3, 58)],
    [(-25, 64), (-16, 67), (-13, 64)],
    [(-85, 22), (-73, 19), (-78, 22)],
]:
    pen.polygon(project(outline), 255)
x = (u + 1.97 * field(96) + 1.33 * field(260) + 0.68 * field(660)).astype(int) % W
y = np.clip(v + 1.52 * field(130) + 0.97 * field(480), 0, H - 1).astype(int)
land = np.asarray(mask)[y, x] > 0
land |= lat < -72 + 3.2 * field(19 * 2)
shelf = (
    np.asarray(
        Image.fromarray(land.astype("uint8") * 255).filter(ImageFilter.GaussianBlur(3))
    )
    / 255
)
terrain = 0.44 * field(28) + 0.31 * field(98) + 0.17 * field(310) + 0.08 * field(720)
desert = smooth(1.5 - abs(abs(lat) - 25) * 0.09 + terrain * 0.66)
biome = np.where(land, 0.29 + 0.67 * desert, 0.22 * shelf)
relief = np.where(land, 0.53 + terrain * 0.43, 0.29 + terrain * 0.13 + 0.64 * shelf)
snow = smooth((abs(lat) + terrain * 5 - 59) / 16)
relief = relief * (1 - snow) + snow

# Clusters of warm settlement lights. The shader reveals these through
# the moving terminator and attenuates them under passing cloud.
lights = Image.new("L", (W, H))
pen = ImageDraw.Draw(lights)
for route in [
    [(-122, 48), (-123, 38), (-118, 34), (-112, 33)],
    [(-99, 19), (-100, 26), (-97, 33), (-95, 30), (-84, 34), (-81, 28)],
    [(-87, 42), (-83, 42), (-79, 44), (-74, 41), (-71, 42)],
    [(-84, 34), (-77, 39), (-74, 41)],
    [(-77, -12), (-71, -33), (-58, -35)],
    [(-47, -23), (-43, -22), (-39, -13)],
    [(-74, 5), (-67, 10)],
    [(-3, 54), (0, 51), (4, 52), (10, 53), (13, 52), (20, 52), (31, 50), (38, 56)],
    [(-4, 40), (2, 41), (2, 49), (7, 50), (9, 45), (12, 42)],
    [(9, 45), (17, 48), (24, 45), (29, 41)],
    [(31, 31), (31, 26)],
    [(3, 6), (7, 5)],
    [(28, -26), (31, -30)],
    [(40, 21), (47, 24), (55, 25)],
    [(67, 25), (73, 31), (77, 29), (88, 23), (91, 24)],
    [(73, 19), (77, 13), (80, 13), (88, 23)],
    [(100, 14), (106, 11)],
    [(114, 23), (121, 31), (117, 40), (108, 34), (104, 31), (114, 23)],
    [(127, 38), (129, 35)],
    [(131, 33), (135, 35), (140, 36)],
    [(107, -6), (112, -7)],
    [(151, -34), (145, -37)],
]:
    coords = project(route)
    pen.line(coords, 115, 3)
    for a, b in coords:
        pen.ellipse((a - 4, b - 4, a + 4, b + 4), 230)
lights = np.asarray(lights.filter(ImageFilter.GaussianBlur(2))) / 255
cities = lights * (0.13 + 1.14 * smooth(0.18 + field(540) * 0.97)) * land

# Advect a multi-scale field along broad jet streams. Curl the fronts
# around storm eyes before sampling so the wisps spiral continuously.
a = u.copy()
b = v + field(20) * 4 + field(64) * 1.4 + field(256) * 0.52
for cx, cy, radius in [
    (-127, 24, 16),
    (-44, 43, 12),
    (69, -31, 11),
    (158, 18, 16),
    (-157, -49, 17),
]:
    px, py = project([(cx, cy)])[0]
    dx, dy = (a - px + W / 2) % W - W / 2, b - py
    angle = np.sign(cy) * 4.6 * np.exp(-(dx * dx + dy * dy) / (radius * radius * 3))
    a, b = (
        (px + dx * np.cos(angle) - dy * np.sin(angle)) % W,
        py + dx * np.sin(angle) + dy * np.cos(angle),
    )
density = np.zeros_like(u)
for n, weight in [
    (16, 0.27),
    (34, 0.23),
    (74, 0.19),
    (148, 0.15),
    (296, 0.11),
    (590, 0.09),
]:
    density += (
        weight
        * field(n, 2)[np.rint(b).astype(int).clip(0, H - 1), np.rint(a).astype(int) % W]
    )
cloud = smooth(0.19 + density * 1.36 + smooth((abs(lat) - 42) / 21) * 0.36)
cloud = cloud * (1 - snow) + snow * 0.4
channels = np.stack([biome, relief, cities, cloud], axis=-1)
# Preserve the independent layers as linear data in the PNG.
image = Image.fromarray(np.clip(np.rint(channels * 63) * 4, 0, 255).astype("uint8"))
image.save(root / "earth.png")
