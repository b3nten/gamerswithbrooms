"""Bake a seamless refracted light field for the observatory's ice."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

out = Path(__file__).resolve().parents[1] / "assets/atlantis"
out.mkdir(exist_ok=True)
size = 512
rng = np.random.default_rng(341)
# Integrate a regular grid of incident rays across a periodic wave field.
# Integer wave frequencies let the focal patterns flow across tile seams.
x = np.arange(2048, dtype="f") / 2048
z = x[:, None]
dx = np.zeros((len(x), len(x)), dtype="f")
dz = np.zeros_like(dx)
for _ in range(21):
    k, m = rng.integers(-7, 8, size=2).tolist()
    wave = np.cos(2 * np.pi * (k * x + m * z + rng.random()))
    scale = 0.019 / (k * k + m * m + 2) ** 0.76
    dx += k * scale * wave
    dz += m * scale * wave
# Store the divergence of the rays as light intensity, plus the two
# deflection axes for animating a second independently drifting field.
u = ((x + dx) * size).astype(int) % size
v = ((z + dz) * size).astype(int) % size
bins = np.bincount((v * size + u).ravel(), minlength=size**2).reshape(size, size)
padded = Image.fromarray(np.minimum(255, np.pad(bins, 5, mode="wrap") * 2).astype("u1"))
light = np.asarray(padded.filter(ImageFilter.GaussianBlur(1.1)))[5:-5, 5:-5]
packed = np.stack(
    (light, 128 + 2300 * dx[::4, ::4], 128 + 2300 * dz[::4, ::4]), axis=-1
)
Image.fromarray(np.clip(packed, 0, 255).astype("u1")).save(out / "caustic.png")
