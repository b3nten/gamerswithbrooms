"""Low-detail red-crowned cranes, in flight beyond the shrine."""

from itertools import pairwise
from math import cos, sin, tau


def flock(vertices, indices):
    # UVs carry the formation slot and hinge selector. The shader moves
    # the body and the inner/outer wing panels from the same local frame.
    white = (0.94, 0.9, 0.84)
    ink = (0.14, 0.13, 0.18)

    def quad(points, color, wing=False):
        i = len(vertices)
        for x, y, z in points:
            vertices.append((16 + x, 19.6 + y, -54 + z, slot, int(wing), *color, 1))
        indices.extend((i, i + 1, i + 2, i, i + 2, i + 3))

    def loft(profile, color, sides=6, offset=0):
        def ring(x, y, r):
            return [
                (x, y + r * cos(tau * j / sides), offset + r * sin(tau * j / sides))
                for j in range(sides)
            ]

        for a, b in pairwise(profile):
            left, right = ring(*a), ring(*b)
            for j in range(sides):
                quad([left[j - 1], left[j], right[j], right[j - 1]], color)

    for slot in range(5):
        loft(
            [
                (-0.39, 0.03, 0.063),
                (-0.205, 0, 0.153),
                (0.09, 0, 0.165),
                (0.37, 0.02, 0.098),
                (0.6, 0.035, 0.017),
            ],
            white,
            8,
        )
        loft(
            [(-1.01, 0.089, 0.043), (-0.81, 0.053, 0.044), (-0.56, 0.04, 0.059), (-0.32, 0.033, 0.077)],
            ink,
        )
        loft([(-1.13, 0.098, 0.04), (-1.066, 0.10, 0.079), (-0.97, 0.084, 0.05)], white)
        loft([(-1.37, 0.078, 0.002), (-1.115, 0.095, 0.039)], ink, 4)
        loft([(-1.12, 0.151, 0.009), (-1.06, 0.166, 0.029), (-1.0, 0.132, 0.014)], (0.95, 0.13, 0.09), 5)
        for side in (-1, 1):
            loft(
                [(0.26, -0.068, 0.028), (0.68, -0.062, 0.019), (1.04, -0.096, 0.011)],
                ink,
                4,
                0.052 * side,
            )
            # Cambered coverts narrow towards the wrist. Splayed primary
            # feathers give the trailing edge a broken silhouette.
            profile = [
                (0.06, -0.24, 0.36, 0.056),
                (0.4, -0.31, 0.36, 0.098),
                (0.68, -0.34, 0.28, 0.096),
                (0.94, -0.24, 0.26, 0.075),
                (1.19, -0.15, 0.185, 0.058),
            ]

            def section(span, front, back, y, side=side):
                z = side * span
                return [(front, y, z), (front * 0.62 + back * 0.38, y + 0.036, z), (back, y - 0.044, z)]

            for a, b in pairwise(profile):
                inner, outer = section(*a), section(*b)
                for j in (0, 1):
                    pts = [inner[j], outer[j], outer[j + 1], inner[j + 1]]
                    color = white if j == 0 or a[0] < 0.4 else ink
                    quad(pts, color, True)
                    quad(pts[::-1], color, True)
            for j in range(6):
                u = j / 5
                x = -0.16 + 0.33 * u
                tip = x + 0.05 + 0.27 * u
                z = side * (1.54 + 0.038 * sin(5.4 * u) - 0.207 * u * u)
                pts = [
                    (x - 0.072, 0.061, side * 1.085),
                    (x + 0.05, 0.061, side * 1.085),
                    (tip + 0.029, 0.012, z),
                    (tip - 0.037, 0.032, z),
                ]
                quad(pts, ink, True)
                quad(pts[::-1], ink, True)
