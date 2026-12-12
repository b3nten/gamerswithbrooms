import argparse
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates

root = Path(__file__).resolve().parents[1] / 'assets' / 'lake'
root.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(10917)
size = 2048
rows, cols = np.indices((size, size), dtype=np.float32)


def noise(cells, stretch=1):
    across = int(cells * stretch)
    samples = rng.standard_normal((cells, across), dtype=np.float32)
    return map_coordinates(samples, (rows * (cells / size), cols * (across / size)), order=3, mode='grid-wrap')


def blur(field, radius):
    return gaussian_filter(field, radius, mode='wrap')


def export(name, *channels):
    pixels = np.stack(channels, axis=-1)
    if name == 'glaze':
        # Reuse a shorter tile for the fine polish. Average the 2x2 slopes,
        # preserving their RMS strength, before encoding them at 1024 square.
        pixels = pixels.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3))
        pixels[..., :2] = 0.5 + (pixels[..., :2] - 0.5) * 1.22
        pixels[..., 2] = 0.39 + (pixels[..., 2] - 0.39) * 1.23
    directory = Path(__file__).parent if name == 'powder' else root
    Image.fromarray(np.clip(pixels * 255 + 0.5, 0, 255).astype('uint8')).save(directory / (name + '.png'), optimize=True)


def normals(height):
    dx, dy = [np.roll(height, 1, axis) - np.roll(height, -1, axis) for axis in (1, 0)]
    scale = 0.5 / np.sqrt(1 + dx * dx + dy * dy)
    return 0.5 + dx * scale, 0.5 + dy * scale, 0.5 + scale


def strokes():
    surface = Image.new('L', (size, size))
    draw = ImageDraw.Draw(surface)
    for index in range(1300):
        length = int(rng.exponential(74)) + 8
        angle = rng.uniform(-np.pi, np.pi)
        bend = rng.normal(0, 0.00052)
        offset = rng.uniform(0, size, 2)
        distance = np.linspace(0, length, 12)
        curve = angle + bend * distance
        intensity = int(rng.uniform(23, 135))
        points = np.column_stack((np.cos(curve), np.sin(curve))) * distance[:, None] + offset
        for shift in ((0, 0), (-size, 0), (size, 0), (0, -size), (0, size)):
            draw.line(list(map(tuple, points + shift)), intensity, 1)
    return blur(np.asarray(surface, dtype=np.float32) / 255, 0.54)


def faults():
    surface = Image.new('L', (size, size))
    draw = ImageDraw.Draw(surface)

    def split(point, angle, length, weight):
        path = [point]
        for step in range(length):
            angle += rng.normal(0, 0.103)
            point = point + rng.uniform(4, 23) * np.array((np.sin(angle), np.cos(angle)))
            path.append(point)
            if weight > 75 and rng.random() < 0.084:
                split(point, angle + rng.choice([-1, 1]) * rng.uniform(0.5, 1.4), rng.integers(4, 31), weight // 2)
        for shift_x in (-size, 0, size):
            for shift_y in (-size, 0, size):
                draw.line(list(map(tuple, np.array(path) + (shift_x, shift_y))), weight, 2 if weight > 155 else 1)

    for index in range(23):
        split(rng.uniform(0, size, 2), rng.uniform(0, 6.28), rng.integers(18, 140), int(rng.uniform(80, 240)))
    field = np.asarray(surface, dtype='f') / 255
    return (0.72 * field + 0.6 * blur(field, 1.5) + 0.92 * blur(field, 6)) * (0.71 + 0.14 * noise(88))


def bake():
    scratch = strokes()
    cracks = faults()
    cloud = sum(noise(5 * 2**octave) * 0.68**octave for octave in range(8))
    bubbles = rng.random(cloud.shape, dtype=np.float32) > 0.9975
    silver = blur(bubbles.astype('f'), 0.86) * np.maximum(1.7 + cloud, 0.2)
    export('inclusions', 0.48 + cloud * 0.134, cracks, silver + scratch * 0.85)
    granules = rng.standard_normal(cloud.shape, dtype=np.float32)
    pebbles = blur(granules, 1.34)
    ridges = 0.26 * noise(25) + 0.042 * noise(165) + 0.12 * pebbles - 0.41 * scratch
    tangent, bitangent, _ = normals(ridges)
    export('glaze', tangent, bitangent, 0.39 + 0.19 * pebbles + 0.04 * granules + scratch)


def powder():
    random = np.random.default_rng(32177)
    pixels = 896
    y, x = np.indices((pixels, pixels), dtype='f') / pixels

    def layer(h, w, v=y, u=x):
        samples = random.standard_normal((h, w), dtype='f')
        return map_coordinates(samples, (v * h, u * w), order=3, mode='grid-wrap')

    bent = y + 0.011 * layer(6, 5) + 0.0024 * layer(19, 14) + 0.00055 * layer(62, 48)
    combs = layer(24, 7, bent)
    crust = 0.47 * combs + 0.13 * np.tanh(3 * combs) + 0.135 * layer(63, 19, bent)
    crust += 0.048 * layer(151, 84, bent) + 0.18 * layer(28, 22)
    grains = random.standard_normal(x.shape, dtype='f')
    pits = (grains < -2.18).astype('f')
    crystals = (grains > 2.22).astype('f')
    dust = 0.28 * blur(grains, 1.8) + 0.074 * blur(grains, 0.56)
    dust += 0.36 * blur(crystals, 0.58) - 1.02 * blur(pits, 1.06)
    snow = crust + dust * np.clip(0.85 + 0.18 * layer(12, 8), 0.4, 1.28)
    tangent, bitangent, up = normals(snow)
    export('powder', tangent, 1 - bitangent, up)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--powder-only', action='store_true')
    if not parser.parse_args().powder_only:
        bake()
    powder()
