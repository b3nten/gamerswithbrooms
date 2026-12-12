from pathlib import Path
from math import pi, tau

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d

width, height = 4096, 640
resolution = width * 14
rng = np.random.default_rng(7247)
along = np.arange(resolution) * (tau / resolution) - pi
altitude = np.arange(height)[:, None] / height


def turbulence(correlation):
    values = gaussian_filter1d(rng.standard_normal(resolution), correlation * resolution / tau, mode='wrap')
    return values / values.std()


def curtain(phase, floor, strength):
    broad = turbulence(.096)
    streaks = turbulence(.014)
    rays = turbulence(.003)
    dust = turbulence(.0007)
    offset = along + phase
    ripple = 10 * offset + 1.2 * np.sin(4 * offset) + .26 * turbulence(.046)
    folds = 31 * offset + np.sin(5 * offset) + .43 * turbulence(.023)
    azimuth = along + .041 * np.cos(ripple) + .009 * np.cos(folds) + .0016 * streaks
    base = floor + .075 * np.sin(4 * offset + .5) + .049 * np.sin(ripple) + .013 * np.sin(folds)
    base += .018 * broad + .0018 * streaks
    spread = .087 + .058 * (1 + np.sin(3 * offset)) + .023 * broad + .012 * streaks + .013 * rays
    brightness = np.exp(.31 * broad + .18 * streaks + .28 * rays + .13 * dust)
    brightness *= strength * (.62 + .38 * np.cos(5 * offset - .72)) * (1 - .68 * np.exp(-((azimuth - .29) / .14)**2))
    energy = np.zeros((height, width, 3), dtype=np.float32)
    for row in range(height):
        elevation = row / height
        rise = elevation - base
        intensity = brightness * np.exp(-np.maximum(0., rise) / np.maximum(.034, spread))
        intensity *= .5 + .5 * np.tanh((rise - .009) / .014)
        bend = azimuth - rise * (.13 + .18 * np.sin(azimuth - .34))
        columns = ((bend / tau + .5) * width) % width
        col = columns.astype(int)
        fraction = columns - col
        curtain_blue = np.clip((rise - .013) / .22, 0, 1)
        for channel, spectrum in enumerate((1 - curtain_blue, curtain_blue, np.exp(-np.square((rise - .004) / .013)))):
            density = intensity * spectrum * (width / resolution)
            energy[row, :, channel] = np.bincount(col, density * (1 - fraction), minlength=width) + np.bincount((col + 1) % width, density * fraction, minlength=width)
    return energy


def smooth_rise(offset):
    return .5 + .5 * np.tanh(offset / .009)


def bake():
    density = curtain(.44, .252, .39) + curtain(-.26, .384, .18) + curtain(.886, .169, .14)
    azimuth = np.linspace(-pi, pi, width, endpoint=False)
    field = azimuth + .105 * altitude
    wave = field + .033 * np.sin(16 * field + .38) + .014 * np.sin(29 * field - .6)
    ribbon = .294 + .072 * np.sin(wave * 5 - 1.) + .042 * np.sin(14 * wave + .28) + .015 * np.cos(21 * wave - .48)
    offset = altitude - ribbon
    spread = .071 + .037 * np.sin(7 * field + 2.4)
    radiance = np.exp(-np.maximum(offset, 0) / spread) * smooth_rise(offset)
    variation = .64 + .3 * np.sin(field * 7 + 2.) + .065 * np.sin(139 * field) + .045 * np.sin(271 * field)
    density[:, :, 0] += 1.25 * radiance * variation
    density[:, :, 1] += 4.65 * radiance * variation * np.maximum(0., offset)
    density[:, :, 2] += .28 * variation * np.exp(-((offset - .009) / .013)**2)
    density = .45 * gaussian_filter(density, (2.1, .61, 0), mode='wrap') + .38 * gaussian_filter(density, (6, 2.4, 0), mode='wrap') + .17 * gaussian_filter(density, (18, 8, 0), mode='wrap')
    mask = np.clip(altitude / .081, 0, 1) * np.clip((1 - altitude) / .28, 0, 1)
    density *= mask[:, :, None]
    tint = np.array([[.024, 1.05, .456], [.46, .19, 1.02], [.255, .55, .37]])
    radiance = 1 - np.exp(-np.einsum('ijk,kl->ijl', density, tint))
    assert np.isfinite(radiance).all()
    pixels = np.sqrt(radiance[::-1]).clip(0, 1)
    Image.fromarray((pixels * 255 + .5).astype(np.uint8)).save(Path(__file__).resolve().parents[1] / 'assets/lake/aurora.png', optimize=True)


if __name__ == '__main__':
    bake()
