"""Bake a north-up, linear monochrome lunar portrait for the Kyoto sky."""

from pathlib import Path

import numpy as np
from PIL import Image


def bake(path):
    rng = np.random.default_rng(1769)
    scale = 4
    size = 256 * scale
    radius = size / 2
    y, x = np.indices((size, size), dtype=np.float32)
    x = (x + 0.5) / radius - 1
    y = (y + 0.5) / radius - 1
    distance = np.hypot(x, y)
    visible = distance <= 1
    # Leave three pixels of material beyond the nominal limb for filtering.
    mask = distance <= 1 + 3 / 128
    depth = np.sqrt(np.maximum(0, 1 - distance**2))

    def field(freq):
        a = rng.standard_normal((freq, freq), dtype="f")
        return np.array(
            Image.fromarray(a).resize((size, size), Image.Resampling.BICUBIC)
        )

    def fbm(freq, levels, persistence):
        return sum(field(freq << k) * persistence**k for k in range(levels))

    # Broad northern seas overlap, with smaller isolated basalt plains at
    # the eastern limb. Folded coastlines break up the underlying basins.
    u = x + 0.041 * fbm(12, 6, 0.65)
    v = y + 0.039 * fbm(12, 6, 0.65)
    maria = np.zeros_like(x)
    for cx, cy, w, h, tilt, shade in [
        (-0.65, -0.16, 0.22, 0.41, 0.26, 0.86),
        (-0.36, -0.4, 0.31, 0.26, -0.42, 1),
        (-0.58, 0.08, 0.32, 0.17, -0.51, 0.89),
        (-0.3, 0.18, 0.15, 0.14, 0, 0.99),
        (-0.16, -0.02, 0.18, 0.095, -0.28, 0.69),
        (-0.02, -0.69, 0.43, 0.075, -0.09, 0.75),
        (0.29, -0.38, 0.19, 0.17, -0.19, 0.96),
        (0.42, -0.15, 0.21, 0.17, 0.4, 0.9),
        (0.7, -0.25, 0.09, 0.155, -0.6, 1.03),
        (0.64, 0.06, 0.107, 0.18, 0.29, 0.78),
        (0.4, 0.23, 0.09, 0.08, 0.2, 0.85),
        (-0.71, 0.45, 0.14, 0.062, 0.83, 0.65),
    ]:
        dx, dy = u - cx, v - cy
        c, s = np.cos(tilt), np.sin(tilt)
        d = np.hypot((dx * c + dy * s) / w, (dy * c - dx * s) / h)
        maria = np.maximum(maria, shade * np.clip((1.14 - d) * 2.7, 0, 1))
    fine = fbm(52, 5, 0.78)
    terrain = 0.72 - 0.316 * maria + 0.061 * fbm(8, 6, 0.72)
    terrain += (0.043 - 0.012 * maria) * fine
    terrain += 0.033 * depth

    # Scrape bowls and uplift rims on the local tangent plane. The reduced
    # radial axis compresses the craters near the limb in orthographic view.
    elevation = np.zeros_like(x)
    ejecta = np.zeros_like(x)

    def impact(cx, cy, r, gain):
        px, py = int((cx + 1) * radius), int((cy + 1) * radius)
        pad = int(2.6 * radius * r) + 2
        region = np.s_[max(0, py - pad) : py + pad, max(0, px - pad) : px + pad]
        dx, dy = x[region] - cx, y[region] - cy
        norm = max(np.hypot(cx, cy), 0.001)
        foreshorten = np.sqrt(max(0.052, 1 - norm**2))
        radial = (dx * cx + dy * cy) / (norm * foreshorten)
        tangential = (dx * cy - dy * cx) / norm
        d = np.hypot(radial, tangential) / r + 0.018 * fine[region]
        rim = np.exp(-(((d - 1) / 0.174) ** 2))
        bowl = np.clip((0.97 - d) * 1.74, 0, 1)
        peak = np.exp(-((d / 0.21) ** 2))
        elevation[region] += r * gain * (0.42 * rim - bowl + 0.46 * peak)
        ejecta[region] += gain * (0.096 * rim - 0.068 * bowl + 0.025 * peak)

    for r in np.geomspace(0.059, 0.004, 2500):
        # Small, common impacts dominate the population.
        r = 0.004 + 0.044 * ((r - 0.004) / 0.055) ** 9
        cx, cy = rng.uniform(-1, 1, 2)
        if (
            cx * cx + cy * cy < 1
            and rng.random()
            > 0.78 * maria[int((cy + 1) * radius), int((cx + 1) * radius)]
        ):
            impact(cx, cy, r, rng.uniform(0.32, 0.94))

    # Fresh craters cast fragmented, bright rays across the older plains.
    for cx, cy, width, length, strength in [
        (-0.15, 0.64, 0.028, 0.72, 0.38),
        (-0.31, -0.16, 0.031, 0.28, 0.22),
        (0.79, 0.31, 0.023, 0.34, 0.17),
        (-0.7, -0.33, 0.019, 0.17, 0.16),
    ]:
        impact(cx, cy, width, 1.42)
        dx, dy = x - cx, y - cy
        d = np.hypot(dx, dy)
        angle = np.arctan2(dy, dx) + 0.012 * fine
        angular = np.zeros(1024, dtype="f")
        arc = np.arange(1024)
        for _ in range(39):
            delta = abs((arc - rng.uniform(0, 1024) + 512) % 1024 - 512)
            angular += rng.uniform(0.33, 1.15) * np.exp(
                -((delta / rng.uniform(1.1, 6.4)) ** 2)
            )
        spokes = angular[(angle * (1024 / (2 * np.pi))).astype(int) % 1024]
        rays = np.minimum(spokes, 1.22) * np.exp(-d / length) * (0.75 + 0.14 * fine)
        ejecta += (
            strength
            * (np.exp(-((d / (width * 2.3)) ** 2)) + 1.18 * rays)
            * np.clip((d / width - 0.56) * 2.7, 0, 1)
        )
    dy, dx = np.gradient(elevation, 1 / radius)
    light = (0.83 * dx + 0.46 * dy) / np.sqrt(1 + dx**2 + dy**2)
    value = terrain + ejecta + 0.217 * light
    value += 0.65 - value[visible].mean()
    image = Image.fromarray(np.clip(value, 0.22, 1))
    image = image.resize((256, 256), Image.Resampling.LANCZOS)
    pixels = np.clip(np.asarray(image) * 255 + 0.5, 56, 255).astype("uint8")
    pixels[~mask[scale // 2 :: scale, scale // 2 :: scale]] = 0
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).convert("RGB").save(path, optimize=True)


if __name__ == "__main__":
    bake(Path(__file__).resolve().parents[1] / "assets/kyoto/moon.png")
