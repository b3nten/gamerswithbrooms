from functools import cache
from pathlib import Path

import bpy
import numpy as np
from mathutils.geometry import delaunay_2d_cdt

root = Path(__file__).resolve().parents[1] / 'assets' / 'lake'
rng = np.random.default_rng(9134)
scatter = np.random.default_rng(6753)
cos, sin = np.cos(1.03), np.sin(1.03)


def field(east, north, scale):
    across, along = east / scale, north / scale
    left, low = np.floor(across).astype(int), np.floor(along).astype(int)
    horizontal, vertical = across - left, along - low
    horizontal *= horizontal * (3 - 2 * horizontal)
    vertical *= vertical * (3 - 2 * vertical)
    samples = rng.uniform(-1, 1, (512, 512))

    def row(index):
        return samples[left % 512, index % 512] * (1 - horizontal) + samples[(1 + left) % 512, index % 512] * horizontal

    return row(low) * (1 - vertical) + row(low + 1) * vertical


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def blend(a, b, factor):
    return a + (b - a) * factor


def cabin(east, north):
    x, y = east + 10.9, north - 11.5
    return x * cos + y * sin, x * sin - y * cos


def texture(name, pixels, linear=True):
    image = bpy.data.images.new(name, pixels.shape[1], pixels.shape[0], alpha=False)
    if linear:
        image.colorspace_settings.name = 'Non-Color'
    image.pixels.foreach_set(pixels.astype('f').ravel())
    image.pack()
    return image


def powder_finish():
    random = np.random.default_rng(1158)
    facets = random.normal(0, 1, (512, 512))
    gloss = np.maximum(0, facets - 1.79)
    for axis in (0, 1):
        gloss += 0.27 * (np.roll(gloss, -1, axis) + np.roll(gloss, 1, axis))
    rough = np.clip(0.71 - 0.03 * facets - 0.53 * gloss, 0.24, 0.81)
    pixels = np.stack((np.ones_like(rough), np.round(rough * 32) / 32, np.zeros_like(rough), np.ones_like(rough)), axis=-1)
    return texture('Crystals', pixels)


@cache
def granite():
    y, x = np.indices((512, 512)) / 512

    def seam(u, v, cols, rows):
        u, v = u * cols, v * rows
        table = rng.uniform(-1, 1, (rows, cols))
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        s, t = u - i, v - j
        return sum(table[(j + b) % rows, (i + a) % cols] * abs(1 - a - s) * abs(1 - b - t) for a in (0, 1) for b in (0, 1))

    bend = 0.058 * seam(x, y, 5, 6) + 0.013 * seam(x, y, 19, 18) + 0.002 * seam(x, y, 74, 63)
    fractures = seam(x + bend, y, 66, 9) + 0.38 * seam(x + bend, y, 148, 27)
    shelves = seam(x, y + bend, 16, 92)
    grain = seam(x, y, 234, 208)
    tone = 0.95 - 0.31 * abs(fractures) + 0.12 * shelves + 0.095 * grain - 0.33 * np.exp(-abs(fractures) * 13)
    tone = np.clip(np.round(tone * 36) / 36, 0.12, 1)
    return texture('Glacial striations', np.stack((tone, tone, tone, np.ones_like(tone)), axis=-1), False)


def material(name, powder=False, stone=False):
    finish = bpy.data.materials.new(name)
    graph = finish.node_tree
    shader = graph.nodes.get('Principled BSDF')
    shader.inputs['Roughness'].default_value = 0.87
    if stone:
        color = graph.nodes.new('ShaderNodeTexImage')
        color.image = granite()
    else:
        color = graph.nodes.new('ShaderNodeVertexColor')
        color.layer_name = 'Occlusion'
    graph.links.new(color.outputs[0], shader.inputs['Base Color'])
    if powder:
        image = graph.nodes.new('ShaderNodeTexImage')
        image.image = bpy.data.images.load(str(Path(__file__).with_name('powder.png')))
        image.image.colorspace_settings.name = 'Non-Color'
        bump = graph.nodes.new('ShaderNodeNormalMap')
        graph.links.new(image.outputs[0], bump.inputs['Color'])
        graph.links.new(bump.outputs[0], shader.inputs['Normal'])
        fleck = graph.nodes.new('ShaderNodeTexImage')
        fleck.image = powder_finish()
        split = graph.nodes.new('ShaderNodeSeparateColor')
        graph.links.new(fleck.outputs[0], split.inputs[0])
        graph.links.new(split.outputs['Green'], shader.inputs['Roughness'])
        shader.inputs['Metallic'].default_value = 0
    return finish


def surface(name, coordinates, ambient, faces, powder=False, uv=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(coordinates.tolist(), [], faces.tolist(), shade_flat=False)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(material(name, powder, uv is not None))
    colors = mesh.color_attributes.new(name='Occlusion', type='BYTE_COLOR', domain='POINT')
    rgba = np.column_stack((ambient, np.ones(len(ambient))))
    colors.data.foreach_set('color', rgba.astype('f').ravel())
    if powder:
        uv = coordinates[:, :2] @ np.array([[0.86, -0.51], [0.51, 0.86]]) / 2.13
    if uv is not None:
        mapping = mesh.uv_layers.new(name='Rime')
        indices = np.zeros(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get('vertex_index', indices)
        mapping.data.foreach_set('uv', uv[indices].astype('f').ravel())
    if powder:
        mesh.calc_tangents()
    return obj


def footsteps():
    tracks = []
    for start, heading, count in [((-3.74, 7.13), 2.59, 7), ((3.53, 12.42), 0.52, 3), ((4.45, 14.22), 1.38, 3)]:
        x, y = start
        for i in range(count):
            side = (-1)**i
            angle = heading + scatter.uniform(-0.08, 0.08)
            width = side * scatter.uniform(0.085, 0.14)
            tracks.append((x - width * np.sin(angle), y + width * np.cos(angle), angle + side * 0.13))
            distance = scatter.uniform(0.46, 0.59)
            x += distance * np.cos(angle)
            y += distance * np.sin(angle)
    return tracks


def outcrops():
    sites = [(7.9, -23), (6.5, -15.4), (8.9, -12), (7.6, -4), (6.3, 4.8), (9.1, 9.8),
             (8.3, 17.8), (6.8, 20.8), (8.7, 24), (-7.6, -20), (-6.1, -10.7), (-8.8, -5),
             (-6.9, 2.1), (-7.6, 18.6), (-6.4, 23), (-5.2, 28.8), (2.7, 29), (7.1, 28.3),
             (-5.9, -29.3), (-2.8, -27.4), (5.9, -28.2)]
    rocks = []
    for x, y in sites:
        radius = scatter.uniform(0.48, 1.04)
        for i in range(scatter.integers(4, 9)):
            a, b = (x, y) if not i else (x + scatter.normal(0, 1.1), y + scatter.normal(0, 1.25))
            r = radius if not i else radius * scatter.uniform(0.18, 0.71)
            if abs(a) < 5.08 + r and abs(b) < 26 + r:
                continue
            if np.hypot(a - 6.5, b - 13.8) < 3.1 + r or max(map(abs, cabin(a, b))) < 5.3 + r:
                continue
            if any(np.hypot(a - u, b - v) < 0.81 * (r + w) for u, v, w, *_ in rocks):
                continue
            rocks.append((a, b, r, r * scatter.uniform(0.58, 0.97), scatter.uniform(0, np.pi)))
    return rocks


def terrain_mesh(tracks, rocks):
    points = [np.array([(x, y) for x, y, *_ in rocks])]
    for step, width, length in [(1.65, 70, 70), (0.63, 20, 40), (0.29, 14, 34), (0.145, 10, 30), (0.083, 6, 26), (0.052, 11, 18)]:
        y, x = np.mgrid[-length:length:step, -width:width:step].reshape(2, -1)
        x += scatter.uniform(-0.22, 0.22, len(x)) * step
        y += scatter.uniform(-0.22, 0.22, len(y)) * step
        edge = np.maximum(abs(x), abs(y) - 20)
        u, v = cabin(x, y)
        walk = (abs(u) < 0.97) & (v > 3.8) & (v < 9.1)
        porch = (abs(u) < 3.35) & (v >= 2.85) & (v <= 4.2)
        fine = walk | porch | (np.hypot(x - 5.4, y - 13.9) < 2.84)
        spacing = np.select([fine, edge < 5.5, edge < 9, edge < 13, edge < 19], [0.052, 0.083, 0.145, 0.29, 0.63], 1.65)
        keep = (spacing == step) & (edge > 2.78)
        points.append(np.column_stack((x[keep], y[keep])))
    border = np.linspace(-4.06, 4.06, 112, endpoint=False)
    for side in (-1, 1):
        for u, v in [(side * border, 4.06 * side), (4.06 * side, -side * border)]:
            points.append(np.column_stack((-10.9 + u * cos + v * sin, 11.5 + u * sin - v * cos)))
    for x, y, angle in tracks:
        b, a = np.mgrid[-0.133:0.14:0.019, -0.23:0.24:0.019].reshape(2, -1)
        a += scatter.uniform(-0.003, 0.003, len(a))
        b += scatter.uniform(-0.003, 0.003, len(b))
        points.append(np.column_stack((x + a * np.cos(angle) - b * np.sin(angle), y + a * np.sin(angle) + b * np.cos(angle))))
    coords, _, faces, *_ = delaunay_2d_cdt(np.concatenate(points).tolist(), [], [], 0, 0.004, False)
    coords = np.array(coords)
    assert np.allclose(coords[:len(rocks)], points[0])
    return coords.T, np.array(faces)


def banks(east, north, tracks):
    rolling = field(east, north, 4.8)
    drifts = field(east, north, 1.4)
    grit = field(east, north, 0.39)
    ridge = field(east, north, 0.17)
    weather = field(east, north, 3.4)
    crust = field(east, north, 0.25)
    along = 0.86 * east + 0.51 * north
    cross = 0.86 * north - 0.51 * east + 0.58 * rolling + 0.17 * drifts + 0.041 * grit
    waves = field(along * 0.31, cross, 0.64)
    flutes = field(along * 0.25, cross, 0.27)
    wisps = field(along * 0.17, cross, 0.113)
    combs = 0.084 * waves + 0.041 * np.tanh(2.4 * waves) + 0.034 * flutes + 0.012 * wisps
    edge = np.maximum(abs(east) - 3.05, abs(north) - 23.28)
    shore = np.maximum(abs(east) - 7.45, abs(north) - 28.8) + 1.18 * rolling + 0.53 * drifts
    shore += 1.26 * np.sin(north * 0.24 + east * 0.18)
    height = -0.043 + smooth(-0.3, 1.86, shore) * (0.49 + 0.09 * drifts + 0.041 * grit)
    height += np.maximum(0, shore) * (0.113 + 0.079 * rolling + 0.02 * drifts)
    crest = edge - 1.26 + 0.44 * drifts + 0.39 * rolling + 0.13 * grit + 0.14 * flutes
    depth = (0.23 + 0.117 * rolling + 0.074 * grit + 0.046 * crust) * smooth(-0.73, 0.31, weather + 0.32 * drifts)
    height += depth * np.exp(-np.square(crest / (0.84 + 0.24 * np.tanh(crest * 3))))
    height += (0.063 + 0.067 * weather + 0.041 * drifts + combs) * smooth(0.27, 2.1, edge + 0.54 * wisps)
    height += 0.014 * ridge + 0.013 * crust + 0.018 * wisps + 0.045 * np.maximum(0, flutes + 0.23 * drifts)
    height += 0.065 * smooth(0.24, 0.83, wisps + 0.31 * flutes + 0.14 * ridge) * np.exp(-np.square((edge - 0.97) / 0.89))
    camp = np.hypot((east - 5.85) * 1.14, north - 13.85)
    stack = np.hypot((east - 4.58) * 0.77, north - 16.17)
    camp = np.minimum(camp, 1.24 + stack)
    camp = np.minimum(camp, np.hypot((east - 7.65) * 0.72, north - 13.56) + 0.55)
    apron = smooth(3.36, 2.42, camp - 0.19 * drifts - 0.15 * grit)
    height = blend(height, 0.071 + grit * 0.009 + ridge * 0.004, apron)
    height += 0.085 * np.exp(-np.square((camp - 2.89 - 0.22 * drifts) / 0.36)) * (1 + drifts * 0.55)
    u, v = cabin(east, north)
    wall = np.maximum(abs(u), abs(v)) - 4
    lip = np.hypot(np.maximum(0, abs(u) - 3.93), np.maximum(0, abs(v) - 3.93))
    landing = smooth(2.43, 0.34, lip + (0.48 * drifts + 0.17 * grit) * smooth(0.21, 1.56, lip))
    height = blend(height, 0.62 + smooth(0.04, 0.59, wall) * (0.05 + 0.044 * waves + 0.016 * ridge), landing)
    lane = abs(u + 0.094 * np.sin(v * 1.55) + 0.069 * grit + 0.03 * ridge)
    path = smooth(4.09, 4.47, v) * smooth(9.29, 8.55, v)
    packed = smooth(1.41, 0.56, lane) * path
    grade = smooth(9.14, 4.5, v)
    height = blend(height, 0.013 + 0.607 * grade + 0.011 * grit + 0.008 * ridge, packed)
    height += path * np.exp(-np.square((lane - 0.94) / 0.24)) * (0.135 + 0.067 * flutes + 0.038 * ridge)
    light = np.hypot(abs(east) - 4.45, np.minimum(abs(north), abs(abs(north) - 19.8)))
    height = blend(height, 0.035 + 0.014 * grit + 0.009 * ridge, smooth(1.14, 0.55, light))
    shade = np.clip(0.9 + 0.031 * grit + 0.043 * drifts + 0.024 * ridge + 0.053 * rolling + 0.037 * flutes, 0.62, 1)
    shade *= 1 - 0.17 * packed - 0.08 * apron
    foundation = np.hypot(np.maximum(0, abs(u) - 3.2), np.maximum(0, abs(v - 0.17) - 2.79))
    stair = np.hypot(np.maximum(0, abs(u) - 0.84), np.maximum(0, abs(v - 3.24) - 0.4))
    shade *= 1 - 0.66 * np.exp(-np.square(foundation / 0.49))
    shade *= 1 - 0.58 * np.exp(-np.square(stair / 0.21))
    runners = v - 3.66 + 0.14 * (u + 2.05)
    shade *= 1 - 0.71 * np.exp(-np.square(np.maximum(abs(u + 2.05) - 0.48, 0) / 0.17) - np.square(runners / 0.29))
    shade *= 1 - 0.57 * np.exp(-np.square((abs(u - 1.86) - 0.18) / 0.15) - np.square((v - 3.36) / 0.16))
    shade *= 1 - 0.51 * np.exp(-np.square(light / 0.39))
    fire = np.hypot(east - 5.47, north - 13.6)
    shade *= 1 - 0.64 * np.exp(-np.square((fire - 0.62) / 0.24))
    shade *= 1 - 0.19 * np.exp(-np.square(fire / 1.11))
    for across, along, yaw, width in [(5.95, 15.36, -0.24, 1.04), (7.32, 13.18, -1.82, 1.04), (4.58, 16.17, -0.35, 0.73)]:
        dx, dy = east - across, north - along
        length = np.maximum(abs(dx * np.cos(yaw) + dy * np.sin(yaw)) - width, 0)
        depth = dx * np.sin(yaw) - dy * np.cos(yaw)
        shade *= 1 - 0.73 * np.exp(-((length / 0.23) ** 2 + (depth / 0.43) ** 2))
    for x, y, angle in tracks:
        local = (abs(east - x) < 0.29) & (abs(north - y) < 0.29)
        dx, dy = east[local] - x, north[local] - y
        a, b = dx * np.cos(angle) + dy * np.sin(angle), dy * np.cos(angle) - dx * np.sin(angle)
        toe = ((abs(a - 0.051) / 0.109)**3 + (abs(b) / 0.062)**3)**(1/3)
        heel = ((abs(a + 0.103) / 0.047)**4 + (abs(b) / 0.051)**4)**0.25
        d = np.minimum(toe, heel) + scatter.uniform(-0.09, 0.09, len(a))
        sole = smooth(1.14, 0.68, d)
        height[local] += 0.009 * np.exp(-np.square((d - 1.22) / 0.31)) - sole * (0.028 + 0.004 * np.sin(a * 159))
        shade[local] *= 1 - 0.41 * sole
    height = blend(-0.046, height, smooth(0.02, 0.61, edge + smooth(0.03, 0.46, edge) * (0.14 * grit + 0.11 * wisps)))
    return height, shade


def stone(x, y, a, b, angle, base, capped):
    count = 14 if a > 0.39 else 9
    t = (np.arange(count) + scatter.uniform(-0.19, 0.19, count)) * 2 * np.pi / count
    phase = scatter.uniform(0, np.pi * 2)
    radius = 1 + 0.11 * np.cos(3 * t + phase) + 0.075 * np.sin(4 * t - phase) + scatter.uniform(-0.067, 0.067, count)
    u, v = radius * np.cos(t), radius * np.sin(t)
    lift = a * scatter.uniform(0.49, 1.1)
    slope = scatter.uniform(-0.22, 0.22) * u + scatter.uniform(-0.2, 0.2) * v
    profile = [(0.77, -1.27, 0.033), (1, -0.04, 0.065), (0.94, 0.49, 0.137), (0.71, 0.88, 0.081), (0.32, 1, 0.095)]
    if capped:
        profile = [(0.65, 0.44, 0.23), (0.93, 0.63, 0.54), (0.96, 0.84, 0.79), (0.8, 1.09, 0.94), (0.5, 1.24, 0.97), (0.21, 1.3, 0.97)]
    rings = []
    for i, (r, h, brightness) in enumerate(profile):
        rough = 0.024 if capped else 0.059
        extent = r * scatter.uniform(1 - rough, 1 + rough, count)
        z = h + slope * min(1, r * 1.65) + scatter.uniform(-rough, rough, count)
        if capped:
            z += np.sin(3 * t + phase) * (0.125 if i < 3 else 0.043)
        dx, dy = a * (u * extent + 0.115 * z), b * v * extent
        tone = brightness * scatter.uniform(1 - rough * 4, 1 + rough * 2, count)
        rings.append(np.column_stack((x + dx * np.cos(angle) - dy * np.sin(angle), y + dx * np.sin(angle) + dy * np.cos(angle), base + lift * z, tone)))
    grid = np.arange(len(rings) * count).reshape(-1, count)
    i, j = grid[:-1].ravel(), np.roll(grid[:-1], -1, 1).ravel()
    tip = rings[-1].mean(axis=0)
    tip[2] += 0.019 * lift
    rings.append(tip[None])
    lid = np.column_stack((grid[-1], np.roll(grid[-1], -1), np.full(count, grid.size)))
    faces = np.vstack((np.column_stack((i, j, j + count)), np.column_stack((i, j + count, i + count)), lid))
    return np.concatenate(rings), faces


def snowfield():
    tracks, rocks = footsteps(), outcrops()
    (east, north), faces = terrain_mesh(tracks, rocks)
    height, shade = banks(east, north, tracks)
    for x, y, a, b, angle in rocks:
        area = (abs(east - x) < 2.6 * a) & (abs(north - y) < 2.6 * a)
        dx, dy = east[area] - x, north[area] - y
        d = np.hypot((dx * np.cos(angle) + dy * np.sin(angle)) / a, (dy * np.cos(angle) - dx * np.sin(angle)) / b)
        skirt = np.exp(-np.square((d - 1.07) / 0.47))
        height[area] += a * skirt * (0.108 + 0.063 * dx / a)
        shade[area] *= 1 - 0.69 * np.exp(-np.square(np.maximum(0, d - 0.79) / 0.42)) - 0.13 * skirt
    for _ in range(190):
        x, y = scatter.choice([-1, 1]) * scatter.uniform(3.63, 5.76), scatter.uniform(-24, 24)
        if (10 < y < 18 and x > 0) or (5.3 < y < 10 and x < 0) or min(abs(y), abs(abs(y) - 19.8)) < 0.83:
            continue
        area = (abs(east - x) < 0.82) & (abs(north - y) < 0.82)
        for _ in range(scatter.integers(3, 8)):
            size = scatter.uniform(0.039, 0.12)
            dx, dy = east[area] - x + scatter.uniform(-0.34, 0.34), north[area] - y + scatter.uniform(-0.31, 0.31)
            d = np.hypot(dx, dy * 1.35) / size
            height[area] += np.exp(-d * d) * size * scatter.uniform(0.37, 0.91)
            shade[area] *= 1 - 0.16 * np.exp(-np.square((d - 1.3) / 0.68))
    u, v = cabin(east, north)
    height = blend(0.62, height, smooth(4.18, 4.48, np.maximum(abs(u), abs(v))))
    assert np.all(height[(abs(u) < 4) & (abs(v) < 4)] == 0.62)
    assert np.all(height[(abs(east) <= 3) & (abs(north) <= 23)] < 0)
    spots = np.hypot(abs(east) - 4.45, np.minimum(abs(north), abs(abs(north) - 19.8)))
    assert np.max(height[spots < 0.5]) < 0.13
    faces = faces[height[faces].max(axis=1) > -0.018]
    a, b = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    slope = (height[b] - height[a]) / np.maximum(0.001, np.hypot(east[b] - east[a], north[b] - north[a]))
    cavity = np.bincount(a, slope, len(east)) / np.maximum(1, np.bincount(a, minlength=len(east)))
    shade *= np.clip(1 - 1.24 * cavity, 0.53, 1.09)
    shade *= blend(0.46, 1, smooth(-0.009, 0.067, height))
    groups = [[np.column_stack((east, north, height, shade))], []]
    triangles = [[faces], []]
    counts = [len(east), 0]
    for i, rock in enumerate(rocks):
        state = scatter.bit_generator.state
        for group in (1, 0):
            scatter.bit_generator.state = state
            verts, tris = stone(*rock, max(height[i], 0.0), group == 0)
            groups[group].append(verts)
            triangles[group].append(tris + counts[group])
            counts[group] += len(verts)
    for i, name in enumerate(('Wind blown snow', 'Granite shoals')):
        data = np.concatenate(groups[i])
        shade = data[:, 3:4]
        if i:
            tint = np.array([1.08, 1.13, 1.22])
            uv = data[:, :3] @ np.array([[0.52, 0.07], [0.13, -0.43], [0.18, 0.67]])
        else:
            tint = [0.91, 0.96, 1.0] - np.clip(1 - shade, 0, 1) * [0.23, 0.105, 0]
            uv = None
        yield surface(name, data[:, :3], shade * tint, np.concatenate(triangles[i]), not i, uv)


def peaks():
    angle, radial = np.meshgrid(np.linspace(0, np.pi * 2, 601), np.linspace(44, 144, 96))
    east, north = np.sin(angle) * radial, np.cos(angle) * radial
    warp = field(east, north, 21) * 4.7 + field(east, north, 8) * 1.6
    scale = np.clip(1 - np.abs(radial - 101 + warp * 1.65) / 51, 0, 1)
    slope = field(east + warp, north, 19)
    ridges = sum((1 - abs(field(east, north + warp, 13 / 2**octave))) * 0.48**octave for octave in range(5))
    height = scale * (8 + 17 * ridges + 10 * slope + 7 * np.sin(7 * angle - 1.6)) - 4
    opening = np.minimum(abs(angle - 0.29), abs(angle - 0.29 - 2 * np.pi))
    height *= 1 - 0.69 * np.exp(-np.square(opening / 0.236))
    fold = angle + 0.0031 * warp + 0.003 * field(east, north, 3.4)
    seam = field(96 * np.sin(fold), 96 * np.cos(fold), 2.7)
    split = field(east, north, 1.43)
    fluting = np.exp(-abs(seam + 0.26 * split) * 3.7)
    height += scale * (0.73 * fluting + 0.31 * split - 0.28)
    grade = np.hypot(*np.gradient(height))
    hollow = 0.5 * (np.roll(height, -1, axis=1) + np.roll(height, 1, axis=1)) - height
    ledge = grade - 0.44 * np.clip(hollow, -1, 1) - 0.63 * seam + 0.32 * split
    cover = smooth(2.06, 0.67, ledge - 0.36 * smooth(24, 37, height))
    granite_tint = np.array([0.098, 0.108, 0.13]) * np.clip(0.93 + 0.34 * split - 0.36 * fluting, 0.34, 1.32)[:, :, None]
    snow_tint = np.array([0.9, 0.96, 1.0]) * np.clip(1.04 - 0.13 * grade + 0.17 * slope, 0.48, 1)[:, :, None]
    colors = blend(granite_tint, snow_tint, cover[:, :, None])
    colors *= np.clip((height + 1) / 17, 0.1, 1)[:, :, None]
    uv = np.stack((fold * (10 / (2 * np.pi)), (radial + 0.12 * height) / 28), axis=-1).reshape(-1, 2)
    index = np.arange(east.size).reshape(east.shape)
    faces = np.stack((index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]), axis=-1).reshape(-1, 4)
    coordinates = np.stack((east, north, height), axis=-1).reshape(-1, 3)
    return surface('Alpine cirque', coordinates, colors.reshape(-1, 3), faces, uv=uv)


bpy.ops.object.select_all(action='DESELECT')
parts = list(snowfield())
rng = np.random.default_rng(9134)
rng.bit_generator.advance(6 * 512**2)
parts.append(peaks())
for part in parts:
    part.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.context.view_layer.update()
bpy.ops.export_scene.gltf(filepath=str(root / 'shore.glb'), export_format='GLB', use_selection=True, export_yup=True, export_tangents=True, export_animations=False, export_vertex_color='ACTIVE')
