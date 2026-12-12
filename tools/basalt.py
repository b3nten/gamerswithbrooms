"""Bake the tileable basalt albedo and linear normal / lava field for Eclipse.

The normal is tangent-space, with X and Y increasing along U and V. Recover
the positive Z component after unpacking RG. The blue channel stores heat.
"""

from pathlib import Path

import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[1] / "assets" / "eclipse"
root.mkdir(exist_ok=True)
rng = np.random.default_rng(2026)
N = 1024
y, x = np.indices((N, N), dtype=np.float32)


def noise(nx, ny=None):
    """Wrap the full cubic kernel on both sides of the sample domain."""
    ny = ny or nx
    source = rng.standard_normal((ny, nx), dtype=np.float32)
    tile = Image.fromarray(np.pad(source, 2, mode="wrap"))
    result = tile.resize((N, N), Image.Resampling.BICUBIC, box=(2, 2, nx + 2, ny + 2))
    return np.asarray(result)


def fbm(scale, octaves, decay, aspect=1):
    return sum(
        noise(scale << i, (scale << i) * aspect) * decay**i for i in range(octaves)
    )


def displace(a, u, v):
    xi = np.floor(u).astype(int)
    yi = np.floor(v).astype(int)
    a0 = a[yi % N, xi % N] * (1 - u + xi) + a[yi % N, (xi + 1) % N] * (u - xi)
    a1 = a[(yi + 1) % N, xi % N] * (1 - u + xi) + a[(yi + 1) % N, (xi + 1) % N] * (
        u - xi
    )
    return (a0 * (1 - v + yi) + a1 * (v - yi)).astype("f")


def cells(u, v, count):
    """F1, F2 distances and a stable random value per fractured plate."""
    u = u * (count / N)
    v = v * (count / N)
    ix, iy = np.floor(u).astype(np.int32), np.floor(v).astype(np.int32)
    u, v = (u - ix).astype("f"), (v - iy).astype("f")
    seed = rng.uniform(0.06, 0.94, (count, count, 3)).astype("f")
    best = np.full_like(u, 100)
    second = best.copy()
    tone = np.zeros_like(u)
    # The two closest nuclei can cross a cell boundary in either axis.
    for a in range(-2, 3):
        for b in range(-2, 3):
            sx, sy, h = seed[(iy + b) % count, (ix + a) % count].transpose(2, 0, 1)
            d = (sx + a - u) ** 2 + (sy + b - v) ** 2
            tone = np.where(d < best, h, tone)
            second = np.minimum(second, np.maximum(best, d))
            best = np.minimum(best, d)
    return np.sqrt(best), np.sqrt(second), tone


def ramp(a):
    s = np.clip(a, 0, 1)
    return s * s * (3 - 2 * s)


# Differential cooling produces rough columnar plates and subordinate cracks.
u = x + 31 * fbm(4, 7, 0.52)
v = y + 37 * fbm(4, 7, 0.48)
first, second, plate = cells(u, v, 7)
seam = (second - first) * 64
_, _, salt = cells(x, y, 128)
grain = fbm(128, 4, 0.68)
broad = fbm(5, 6, 0.59)
vein = fbm(11, 6, 0.54)
fracture = abs(vein + 0.21 * noise(64)) * 12
# Irregular joints open periodically, narrowing to hairline cracks.
width = np.clip(1.78 + 1.45 * fbm(6, 6, 0.58) + 0.26 * grain, 0.37, 6.7)
edge = seam / width
primary = 0.64 * np.exp(-(edge**2)) + 0.37 * np.exp(-0.22 * edge)
# Fine, incomplete stress fractures branch away from the principal faults.
hairline = np.exp(-abs(vein + 0.16 * noise(56)) * 10) * np.exp(-seam / 22)
secondary = (
    np.maximum(np.exp(-fracture * 0.69), hairline)
    * ramp(0.49 + 0.55 * broad)
    * np.exp(-seam / 38)
)
heat = 0.115 + 0.052 * broad + 0.026 * grain + 0.053 * (plate - 0.5)
cool = ramp(0.53 + 0.47 * fbm(4, 5, 0.52) + 0.21 * grain)
heat += np.maximum(primary * (0.61 + 0.54 * cool), secondary * 0.93)
# Taper the discontinuous cell colour out at the shared plate boundary.
heat -= 0.053 * (plate - 0.5) * (1 - ramp(seam / 4))
heat = np.clip(heat, 0.045, 1)
# Long, almost horizontal laminations are folded by the rock, then
# interrupted by fractures and fine patches of mineral efflorescence.
sy = y + 17 * fbm(4, 5, 0.48) + 4.6 * vein
sx = x + 4 * broad
strata = displace(fbm(12, 4, 0.61, 7), sx, sy)
joints = displace(noise(7, 38), sx, sy)
flaking = np.exp(-abs(joints) * 10) * ramp(0.55 + 0.22 * vein)
crust = fbm(24, 5, 0.71)
pores = ramp((0.58 * grain + 0.45 * noise(190) + 0.5 * salt - 1.12) * 2.46)
mineral = ramp((fbm(14, 6, 0.63) + 0.18 * grain - 1.03) * 2.15)
broken = 1 - ramp(seam / 6.5)
shale = (
    0.77 * broad
    + 0.77 * strata
    + 0.84 * crust
    + 0.22 * grain
    + 0.45 * joints
    + 1.19 * (plate - 0.5)
)
relief = (
    1.25 * shale
    - 2.7 * pores
    - 4.4 * flaking
    - 6.2 * broken
    + 0.86 * mineral
    - 3.1 * secondary
)
# Centred differences use wrapped samples so tangent normals match at edges.
dx = (np.roll(relief, 1, 1) - np.roll(relief, -1, 1)) * 0.215
dy = (np.roll(relief, 1, 0) - np.roll(relief, -1, 0)) * 0.215
inv = 1 / np.sqrt(dx**2 + dy**2 + 1)
packed = np.stack([127.5 * (1 + dx * inv), 127.5 * (1 + dy * inv), 255 * heat], axis=2)
# Quantize below visible grain to keep browser downloads small.
data = np.clip(np.rint(packed / 3) * 3, 0, 255).astype("uint8")
data[..., :2] = np.clip(np.rint((packed[..., :2] - 128) / 4) * 4 + 128, 0, 255)
# Cool greys move toward ochre and pale feldspar in the weathered bands.
lum = (
    19 * shale
    - 33 * pores
    - 30 * flaking
    - 42 * broken
    + 21 * mineral
    + 6 * grain
    - 26 * secondary
)
lum = 111 + np.clip(lum - np.median(lum), -71, 84)
tint = ramp((mineral + 0.16 * vein + 0.06 * grain) * 1.22)
# Quantize luminance and weathering independently to keep the RGB
# triples consistent across repeated colours for PNG compression.
lum = np.rint(lum / 3) * 3
tint = np.rint(tint * 5) / 5
albedo = np.stack(
    [lum - 12 + tint * 16, lum + 2 + tint * 2, lum + 13 - tint * 19], axis=2
)
albedo = np.clip(np.rint(albedo), 0, 255).astype("uint8")
for name, array in [("atlas", albedo), ("district", data)]:
    path = root / (name + ".png")
    Image.fromarray(array).save(path, optimize=True)
    print(name, round(path.stat().st_size / 1048576, 2), "MiB")
    print(np.round(np.percentile(array, [1, 10, 50, 90, 99], axis=(0, 1))))
    for axis in [0, 1]:
        delta = abs(np.diff(array.astype("f"), axis=axis))
        boundary = abs(array.take(0, axis).astype("f") - array.take(-1, axis))
        print(
            "mean edge / interior variation",
            axis,
            round(float(boundary.mean() / delta.mean()), 2),
        )
print("incandescent area", float((heat > 0.95).mean()))
