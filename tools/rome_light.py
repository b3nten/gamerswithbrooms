"""Bake the actual arcade, podium and statuary into Rome's two existing maps."""

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# One master projection at 48 pixels per metre. Court bounds match street.wesl.
PPM = 48
SIZE = (64 * PPM, 104 * PPM)


def tracks():
    """Compression and small sand ridges along the paths from the four gates."""
    rng = np.random.default_rng(431)
    sand = Image.new("L", SIZE, 206)
    draw = ImageDraw.Draw(sand)

    def stroke(points, value, width):
        xy = (np.asarray(points) + [32, 52]) * PPM
        draw.line(xy.ravel().tolist(), fill=value, width=round(width * PPM), joint="curve")

    def path(a, b, c, depth):
        t = np.linspace(0, 1, 801)[:, None]
        line = (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t**2 * c
        distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        # Two interrupted ruts and displaced sand at their edges.
        normal = np.gradient(line, axis=0)[:, ::-1] * [1, -1]
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        for width in [-0.49, 0.49]:
            curve = line + width * normal
            for i in range(0, 780, 40):
                val = rng.uniform(0.25, 1) * depth
                stroke((curve - normal * 0.061)[i : i + 42], int(206 + val * 0.5), 0.069)
                stroke(curve[i : i + 42], int(206 - val), 0.094)
        # Sandal prints. Alternate sides of a curved stride, with a short heel.
        step = 0.3
        sign = 1
        while step < distances[-1]:
            i = np.searchsorted(distances, step)
            centre = line[i] + normal[i] * sign * rng.uniform(0.075, 0.15)
            tangent = normal[i, ::-1] * [-1, 1] + sign * normal[i] * 0.12
            val = rng.uniform(0.45, 1.15) * depth
            for start, end, w in [(-0.10, -0.062, 0.094), (-0.02, 0.129, 0.124)]:
                ends = centre + tangent * np.array([[start], [end]])
                stroke(ends + 0.048, int(206 + val * 0.48), w)
                stroke(ends, int(206 - val * 1.42), w)
            step += rng.uniform(0.53, 0.78)
            sign *= -1

    for side in [-1, 1]:
        for end in [-1, 1]:

            def pt(x, z, side=side, end=end):
                return [side * x, end * z]

            lane = rng.uniform(5, 5.58)
            path(pt(16, 0), pt(lane, 2), pt(lane, 13), rng.uniform(55, 85))
            path(pt(lane, 13), pt(lane, 28), pt(0.16, 32), rng.uniform(51, 80))
            path(pt(15.8, 0.5), pt(8, 6), pt(9, 19), rng.uniform(22, 37))
    wear = sand.filter(ImageFilter.GaussianBlur(0.86)).resize((1024, 1024), Image.Resampling.LANCZOS)
    # The gate paths and wind-scoured patches occupy only the arena floor.
    # Keep the unused texels constant so the atlas stays compressible.
    crop = (256, 192, 768, 832)
    dirt = np.asarray(wear.crop(crop), dtype="f").copy()
    for scale, strength in [(17, 6), (42, 3.5), (143, 2.7)]:
        noise = Image.fromarray(rng.standard_normal((scale * 2, scale)).astype("f"))
        dirt += strength * np.asarray(noise.resize((512, 640), Image.Resampling.BICUBIC))
    wear.paste(Image.fromarray(np.clip(dirt, 0, 255).astype("uint8")), crop)
    return wear


def bake(root, details, vertices, indices, first_statue):
    data = np.asarray(vertices, dtype="f")
    triangles = np.asarray(indices).reshape(-1, 3)
    mode = data[triangles[:, 0], 8] * 16
    # Exclude fabric and animated cutouts. Keep the stone benches behind them.
    valid = ~np.isin(mode, [2, 4, 5, 9]) & (data[triangles, 1].max(axis=1) > 0.2)
    x, y, z = data[:, :3].T
    projected = np.column_stack((x + 0.33 * y / 0.49 + 32, z + y / 0.49 + 52)) * PPM
    mask = Image.new("L", SIZE, 255)
    pen = ImageDraw.Draw(mask)

    def cast(selection):
        for tri in projected[triangles[selection & valid]]:
            pen.polygon(tri.ravel().tolist(), fill=0)

    def soften(radius):
        return mask.filter(ImageFilter.GaussianBlur(radius * PPM))

    def encode(field, size):
        linear = np.asarray(field.resize(size, Image.Resampling.LANCZOS), dtype="f") / 255
        return Image.fromarray(np.rint(255 * linear ** (1 / 2.2)).astype("uint8"))

    # Keep a separate gallery-only mask for marble so a statue can't shadow
    # its own sun-facing surfaces. Both masks share a single texture fetch.
    cast(triangles[:, 0] < first_statue)
    gallery = soften(0.135)
    cast(triangles[:, 0] >= first_statue)
    court = Image.blend(soften(0.047), soften(0.145), 0.55)
    size = (1024, 1024)
    details.paste(Image.merge("RGB", (encode(court, size), encode(gallery, size), tracks())), (0, 0))
    details.save(root / "district.png")
    ice = court.crop(tuple(round(t * PPM) for t in (28.5, 28, 35.5, 76)))
    encode(ice, (256, 1024)).convert("RGB").save(root / "sunlight.png")
