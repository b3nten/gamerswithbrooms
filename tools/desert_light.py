"""Offline orthographic sunlight and ground contact bake for the quarter."""

import numpy as np
from PIL import Image, ImageFilter


def raster(triangles, width, height):
    """Parallel barycentric depth rasterization in batches of similar area."""
    depth = np.full(width * height, -128, dtype="f")
    lo = np.ceil(triangles[:, :, :2].min(axis=1)).astype("i").clip(0, [width, height])
    hi = (
        np.floor(triangles[:, :, :2].max(axis=1))
        .astype("i")
        .clip(-1, [width - 1, height - 1])
    )
    w, h = (hi - lo + 1).T
    bins = np.ceil(np.log2(np.maximum(1, w * h))).astype("i")
    for level in range(bins.max() + 1):
        size = 2**level
        ids = np.flatnonzero((bins == level) & (w * h > 0))
        batch = max(1, 400000 // size)
        offsets = np.arange(size, dtype="i")
        for j in range(0, len(ids), batch):
            ids_batch = ids[j : j + batch]
            x0, y0 = lo[ids_batch].T
            x = x0[:, None] + offsets % w[ids_batch, None]
            y = y0[:, None] + offsets // w[ids_batch, None]
            p, q, r = triangles[ids_batch].transpose(1, 2, 0)[:, :, :, None]
            a, b = q - p, r - p
            det = a[0] * b[1] - a[1] * b[0]
            u = x.astype("f") - p[0]
            v = y.astype("f") - p[1]
            inv = np.divide(1, det, out=np.zeros_like(det), where=abs(det) > 1e-7)
            s = (u * b[1] - v * b[0]) * inv
            t = (v * a[0] - u * a[1]) * inv
            mask = (
                (s >= 0)
                & (t >= 0)
                & (s + t <= 1)
                & (inv != 0)
                & (y <= hi[ids_batch, 1, None])
            )
            z = p[2] + s * a[2] + t * b[2]
            np.maximum.at(depth, (y[mask] * width + x[mask]), z[mask])
    return depth.reshape(height, width)


def blur(field, radius):
    img = Image.fromarray(np.clip(field * 255, 0, 255).astype("uint8"))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(radius))) / 255.0


def bake(root, data, terrain, gravel):
    first, last = terrain
    points = np.concatenate((data[:first, :3], data[last:, :3])).reshape(-1, 4, 3)
    tri = points[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3, 3)

    # Keep in sync with DESERT_SUN in the client.
    def project(x, y, z):
        return ((x + 0.34 * z) * 60 + 2048, (y + 0.38 * z) * 60 + 1024, -z)

    depth = raster(np.stack(project(*tri.transpose(2, 0, 1)), axis=2), 4096, 3072)

    def visibility(x, y, z, bias):
        u, v, d = project(x, y, z)
        return (
            depth[
                np.rint(v).astype("i").clip(0, 3071),
                np.rint(u).astype("i").clip(0, 4095),
            ]
            <= d + bias
        ).astype("f")

    data[:, 8] = visibility(*data[:, :3].T, 0.115)
    data[first:last, 8] = 1
    # Terrain was triangulated at runtime density; bake against exactly those slopes.
    ground = (
        data[first:last, :3].reshape(-1, 4, 3)[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3, 3)
    )

    def overhead(t):
        x, y, z = t.transpose(2, 0, 1)
        return raster(np.stack((x * 32 + 512, z * 32 + 1024, y), axis=2), 1024, 2048)

    bank = np.maximum(0, overhead(ground))
    v, u = np.indices(bank.shape, dtype="f")
    shadow = blur(visibility((u - 512) / 32, bank, (v - 1024) / 32, 0.044), 0.92)
    coverage = np.clip((overhead(tri) - bank) * 8, 0, 1)
    contact = 1 - 0.55 * blur(coverage, 2) - 0.39 * blur(coverage, 11)
    # Mottled ripples and dark impact stains blend into the natural relief.
    for x, z in [(-7.42, 9), (7.77, -3.8), (-6.35, -17)]:
        contact *= 1 - 0.6 * np.exp(
            -((u / 32 - 16 - x) ** 2 + (v / 32 - 32 - z) ** 2) * 0.16
        )
    fields = np.stack((shadow * 255, contact * 255, np.asarray(gravel)), axis=2)
    Image.fromarray(fields.astype("uint8")).save(root / "sunlight.png")
