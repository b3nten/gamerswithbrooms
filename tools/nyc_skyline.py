"""Bake the distant city at the end of the avenue and in the glass facades."""

from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def skyline():
    """Return a 96 m square blue-hour city plate. The plaza is on its centerline."""
    rng = Random(34832)
    rand = rng.random
    noise_rng = np.random.default_rng(142)
    size = 1024
    y, x = np.mgrid[:size, :size].astype("f") / size

    def field(w, h):
        samples = noise_rng.standard_normal((h, w)).astype("f")
        return np.asarray(Image.fromarray(samples).resize((size, size), Image.Resampling.BICUBIC))

    def rgb(a):
        return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))

    def tint(color, gain):
        return tuple(int(np.clip(c * gain, 0, 255)) for c in color)

    # Storm clouds lift over a warm band of rain and scattered light. Stretch
    # the wisps laterally, then distort the broad layer with the high octaves.
    bank = field(5, 12)
    wisps = field(16, 56) + 0.5 * field(44, 116) + 0.21 * field(89, 211) + 0.09 * field(213, 421)
    cloud = np.tanh(0.89 * bank + 0.44 * wisps + 0.31 * field(10, 21))
    horizon = np.exp(-(((y - 0.49) / 0.29) ** 2))
    sky = np.array([30, 45, 81]) + np.stack((86 * horizon, 76 * horizon, 66 * horizon), axis=-1)
    sky += (cloud[..., None] + 0.2 * wisps[..., None]) * np.array([11, 11, 14])
    sky += np.array([39, 29, 22]) * (np.exp(-((x - 0.41) ** 2 / 0.048 + (y - 0.32) ** 2 / 0.033)))[..., None]
    plate = rgb(sky)

    # Each stage has its own tint, fog and window spacing. Lit bays share
    # a temperature within a suite, occasionally spilling onto a return wall.
    def block(cx, top, width, bottom, pitch, base, depth, split=0.67, style=0):
        left = cx - width // 2
        right = left + width
        corner = left + int(width * split)
        bright, dark = (1.03, 0.77) if split > 0.5 else (0.78, 1.055)
        draw.rectangle((left, top, right, bottom), fill=tint(base, dark))
        draw.rectangle((left, top, corner, bottom), fill=tint(base, bright))
        draw.line((left, top, right, top), fill=tint(base, 1.48))
        draw.line((corner, top, corner, bottom), fill=tint(base, 1.38))
        for a, b, light in ((left, corner, bright), (corner, right, dark)):
            if b - a < 3:
                continue
            bays = max(1, round((b - a) / (0.66 * pitch)))
            spacing = (b - a) / bays
            for k in range(bays):
                side = round(a + k * spacing)
                gain = (0.81 + 0.38 * rand()) * light
                draw.line((side, top + 1, side, bottom), fill=tint(base, gain))
                if style == 1 and k % 3 == 0:
                    draw.line(
                        (side, top + 1, side, bottom), fill=tint(base, 1.37 * light), width=max(1, pitch // 5)
                    )
            for t in range(top + 3, bottom, pitch):
                if style == 2 or rand() < 0.105:
                    draw.line((a, t - 1, b, t - 1), fill=tint(base, 0.69 * light))
                if rand() < 0.105:
                    continue
                suite = None
                exposure = (0.46 + 0.65 * rand()) * (0.73 if depth < 2 else 1)
                for k in range(bays):
                    if k == 0 or rand() < 0.42:
                        if rand() < 0.27:
                            suite = rng.choice(
                                [
                                    (254, 195, 126),
                                    (255, 226, 183),
                                    (178, 205, 241),
                                    (227, 241, 255),
                                    (136, 188, 237),
                                ]
                            )
                        else:
                            suite = None
                    x0 = round(a + k * spacing) + 1
                    w = max(1, int(spacing * (0.48 if style == 1 else 0.72)))
                    h = max(1, int(pitch * rng.uniform(0.31, 0.58)))
                    if t + h > bottom:
                        break
                    if suite and rand() > 0.19:
                        gain = exposure * (0.8 + 0.54 * rand())
                        color = tint(suite, gain)
                    else:
                        gain = (0.72 + 0.47 * rand()) * light
                        color = tint(base, gain)
                    draw.rectangle((x0, t, x0 + w - 1, t + h - 1), fill=color)
                    if h >= 3 and suite:
                        draw.line((x0, t, x0 + w - 1, t), fill=tint(color, 1.34))
                        if rand() < 0.35:
                            draw.point((x0, t + h - 1), fill=tint(base, 0.7))

    def aerial(cx, roof, h, bright=False):
        draw.line((cx, roof - h, cx, roof), fill=(131, 157, 200) if bright else (64, 76, 100))
        draw.line((cx, roof - h // 2, cx, roof), fill=(172, 184, 202) if bright else (68, 80, 100), width=2)
        draw.ellipse((cx - 1, roof - h - 1, cx + 1, roof - h + 1), fill=(255, 99, 75))

    def ordinary(cx, top, width, pitch, depth):
        color = tint((45, 61, 89), rng.uniform(0.82, 1.27))
        split = rng.choice([0.31, 0.68, 0.75])
        style = rng.randrange(3)
        if rand() < 0.6:
            aerial(cx, top, rng.randint(13, 47))
        for _ in range(4):
            u = cx + rng.randint(-width // 3, width // 3)
            draw.rectangle((u, top - rng.randint(3, 10), u + width // 9, top + 7), fill=color)
        if rand() < 0.43:
            block(cx, top, width * 3 // 4, top + 28, pitch, color, depth, split, style)
            top += rng.randint(17, 28)
        block(cx, top, width, size, pitch, color, depth, split, style)
        if depth >= 2 and rand() < 0.5:
            draw.line(
                (cx - width // 2, top + 4, cx + width // 2, top + 4),
                fill=rng.choice([(174, 218, 245), (245, 178, 114)]),
                width=2,
            )
        if rand() < 0.5:
            draw.point((cx + width // 2, top - 1), fill=(255, 107, 86))

    def pinnacle(cx):
        # Narrow, luminous lantern on a progressively stepped limestone shaft.
        aerial(cx, 137, 99, True)
        for h, w in [(70, 3), (94, 7), (126, 13), (146, 24), (196, 42), (230, 63), (285, 79), (416, 105)]:
            edge = cx - w // 2
            draw.rectangle((edge, h, cx + w // 2, 660), fill=(56, 63, 86))
            for i in range(edge + 1, cx + w // 2, 4 if w < 45 else 6):
                factor = 1.0 - 0.54 * abs(i - cx) / (w * 0.5)
                draw.line((i, h + 1, i, 530), fill=tint((255, 208, 141), factor), width=2)
            draw.line((edge, h, cx + w // 2, h), fill=(255, 232, 188), width=2)
            if w >= 24:
                draw.line((edge, h + 4, cx + w // 2, h + 4), fill=(202, 140, 90))
                draw.line((edge, h + 11, cx + w // 2, h + 11), fill=(44, 49, 71))
        for h, w, bottom in [(250, 64, 285), (304, 80, 416), (435, 105, 1024)]:
            block(cx, h, w, bottom, 9, (68, 75, 96), 3, 0.72, 1)
            for k in (-1, 1):
                for d in (0, 5):
                    u = cx + k * (w // 2 - d)
                    draw.line((u, h - 17, u, bottom - 1), fill=(133, 117, 108), width=2)
                    draw.line((u, h - 16, u, h + 23), fill=(250, 193, 125))
        for h, w in [(157, 23), (211, 42), (266, 64), (346, 77), (398, 77)]:
            draw.line((cx - w // 2, h, cx + w // 2, h), fill=(76, 68, 80), width=3)
            draw.line((cx - w // 2, h + 1, cx + w // 2, h + 1), fill=(233, 182, 119))
        draw.line((cx, 68, cx, 193), fill=(255, 236, 202), width=2)

    def silver(cx):
        aerial(cx, 278, 65, True)
        block(cx, 351, 71, 1024, 8, (48, 66, 97), 3, 0.34, 2)
        for j in range(7):
            w = 34 - j * 4
            h = 354 - j * 12
            draw.polygon(
                [(cx - w, h + 3), (cx - w, h - 18), (cx, h - 46), (cx + w, h - 18), (cx + w, h + 3)],
                fill=(42, 69, 97),
            )
            draw.line(
                [(cx - w, h), (cx - w, h - 17), (cx, h - 45), (cx + w, h - 17), (cx + w, h)],
                fill=(186, 219, 242),
                width=2,
            )
            for s in (-1, 1):
                draw.line((cx + s * w, h + 1, cx + s * w, h + 18), fill=(141, 184, 224))
        # Stepped steel vaults and triangular traces of warm penthouse light.
        for j in range(6):
            h = 353 - j * 14
            w = 29 - 4 * j
            peak = h - 19
            draw.line([(cx - w, h), (cx, peak), (cx + w, h)], fill=(106, 162, 207), width=2)
            for s in (-1, 1):
                draw.line((cx + s * w, h, cx + s * w, h + 7), fill=(139, 174, 206))
            draw.polygon([(cx - 2, peak + 10), (cx, peak + 4), (cx + 2, peak + 10)], fill=(214, 193, 155))
        for s in (-1, 1):
            draw.line((cx + s * 34, 348, cx + s * 34, 428), fill=(143, 206, 246), width=2)

    for depth in range(5):
        layer = Image.new("RGBA", plate.size)
        draw = ImageDraw.Draw(layer)
        if depth in (0, 1):
            cx = -20
            while cx < 1050:
                width = rng.randint(24, 49) + depth * 8
                roof = rng.randint(305, 523) + depth * 88
                if abs(cx - 512) < 60:
                    roof += 126
                ordinary(cx, roof, width, 4 + depth, depth)
                cx += width - rng.randint(1, 10)
        if depth == 2:
            for cx, top, w in [
                (44, 305, 101),
                (113, 380, 60),
                (198, 174, 84),
                (275, 291, 58),
                (335, 389, 49),
                (577, 449, 39),
                (735, 233, 56),
                (826, 339, 98),
                (907, 199, 57),
                (999, 329, 100),
            ]:
                ordinary(cx, top, w, 7, depth)
        if depth == 3:
            pinnacle(405)
            silver(651)
            for cx, top, w in [
                (18, 508, 80),
                (123, 343, 76),
                (303, 507, 93),
                (719, 531, 81),
                (840, 494, 108),
                (977, 455, 98),
            ]:
                ordinary(cx, top, w, 9, depth)
        if depth == 4:
            cx = 20
            while cx < 1090:
                width = rng.randint(57, 117)
                ordinary(cx, rng.randint(588, 792), width, rng.randint(8, 13), depth)
                cx += width - rng.randint(3, 17)
        opacity = (0.36, 0.47, 0.82, 0.97, 0.97)[depth]
        content = layer.convert("RGB")
        if depth < 2:
            content = content.filter(ImageFilter.GaussianBlur(0.67))
        alpha = layer.getchannel("A").point(lambda p, opacity=opacity: int(p * opacity))
        plate.paste(content, mask=alpha)

    # Thin mist obscures the lower stories. Multiple radii mimic optical bloom
    # from bright windows and the incandescent floodlights under the crowns.
    a = np.asarray(plate, dtype="f")
    mist = np.clip((y - 0.36) * 0.42 + 0.07 * cloud, 0, 0.27)
    a = a * (1 - mist[..., None]) + np.array([114, 125, 159]) * mist[..., None]
    light = rgb(np.maximum(0, a - 112) * 1.72)
    for radius, strength in [(2, 0.38), (7, 0.35), (23, 0.64)]:
        a += np.asarray(light.filter(ImageFilter.GaussianBlur(radius))) * strength
    # A small number of overexposed points pick up lens diffraction.
    for u, v in [(405, 96), (651, 237), (200, 188), (372, 231), (682, 557), (792, 343)]:
        dx, dy = x * size - u, y * size - v
        star = np.exp(-abs(dx) * 1.95 - abs(dy) * 0.152) + np.exp(-abs(dy) * 2.19 - abs(dx) * 0.14)
        a += star[..., None] * np.array([104, 104, 119])
    hush = np.exp(-(((x - 0.5) / 0.048) ** 4)) * np.clip((y - 0.29) * 4.0, 0, 1)
    a = a * (1 - 0.71 * hush[..., None]) + np.array([60, 76, 107]) * (0.71 * hush[..., None])
    return rgb(a + field(size, size)[..., None] * 0.89)
