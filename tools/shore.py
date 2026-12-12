import runpy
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
        uv = coordinates @ np.array([[0.86, -0.51], [0.51, 0.86], [.38,.48]]) / 2.13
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
    for step, width, length in [(2.5, 70, 70), (0.89, 20, 40), (0.38, 14, 34), (0.185, 10, 30), (0.108, 6, 26), (0.072, 11, 18)]:
        y, x = np.mgrid[-length:length:step, -width:width:step].reshape(2, -1)
        x += scatter.uniform(-0.22, 0.22, len(x)) * step
        y += scatter.uniform(-0.22, 0.22, len(y)) * step
        edge = np.maximum(abs(x), abs(y) - 20)
        u, v = cabin(x, y)
        walk = (abs(u) < 0.97) & (v > 3.8) & (v < 9.1)
        porch = (abs(u) < 3.35) & (v >= 2.85) & (v <= 4.2)
        fine = walk | porch | (np.hypot(x - 5.4, y - 13.9) < 2.84)
        spacing = np.select([fine, edge < 5.5, edge < 9, edge < 13, edge < 19], [0.072, 0.108, 0.185, 0.38, 0.89], 2.5)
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


# World-space companions to the lantern pools in LakeAssets::moonrise.
lamps = [(-5.2, -15.65), (5.4, -11.9), (-5.22, -2.9), (5.2, 4.1), (-5.38, 20.2), (5.2, 21.7)]


def trail(east, north, height, shade):
    """Combine the entire shore's winter understory and fixtures in two draws."""
    gen = np.random.default_rng(487)
    rand = gen.uniform
    oak = (0.33, 0.136, 0.042)
    iron = (0.067, 0.049, 0.034)
    gilt = (0.68, 0.36, 0.12)
    snow = (0.91, 0.97, 1.0)
    points, colors, faces = [[], []], [[], []], [[], []]

    def stem(a, b, radius, tip, color, n=5, lit=0):
        a, b = np.array(a), np.array(b)
        axis = b.astype(float) - a
        axis /= np.linalg.norm(axis)
        u = np.cross(axis, (1, 0, 0) if abs(axis[0]) < .9 else (0, 1, 0))
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        theta = np.arange(n)[:, None] * np.pi * 2 / n
        ring = np.cos(theta)*u + np.sin(theta)*v
        first = len(points[lit])
        points[lit].extend(a + radius*ring)
        points[lit].extend(b + tip*ring)
        colors[lit].extend(np.array(color) * (1. if lit else .68) for _ in range(n))
        colors[lit].extend([color] * n)
        for k in range(n):
            p, q = first + (k-1)%n, first + k
            faces[lit].append((p, q, q+n, p+n))
        if radius > .025:
            for k in range(1,n-1):
                faces[lit].append((first, first+k+1, first+k))
                faces[lit].append((first+n,first+n+k,first+n+k+1))

    # Tapered cedar posts, stepped brass vents, crossed glazing bars and a cap of frost.
    for x,y in lamps:
        near = (abs(east-x)<.85) & (abs(north-y)<.85)
        shade[near] *= 1 - .76*np.exp(-((east[near]-x)**2 + (north[near]-y)**2)/.058)
        for z, top, r, end, color, n in [
            (-.14, 1.09, .115, .093, oak, 8),
            (.29, .34, .123, .123, iron, 8),
            (.96, .99, .11, .11, iron, 8),
            (1.055, 1.105, .116, .232, iron, 8),
            (1.105, 1.14, .232, .214, gilt, 8),
            (1.138, 1.175, .213, .202, iron, 8),
            (1.49, 1.53, .207, .256, gilt, 8),
            (1.53, 1.69, .27, .073, iron, 8),
            (1.57, 1.706, .247, .071, snow, 8),
            (1.68, 1.747, .075, .045, gilt, 8),
        ]:
            stem((x,y,z),(x,y,top),r,end,color,n)
        stem((x,y,1.165),(x,y,1.505),.157,.182,(1.,.84,.42),8,1)
        for k in range(8):
            theta = k*np.pi/4
            u, v = np.cos(theta), np.sin(theta)
            # Capped rivets and hammered bands on the lower guard.
            stem((x+.16*u,y+.16*v,1.13),(x+.236*u,y+.236*v,1.13),.013,.012,iron,4)
            stem((x+.177*u,y+.177*v,1.17),(x+.193*np.cos(theta+.7854),y+.193*np.sin(theta+.7854),1.475),.007,.007,iron,3)
            stem((x+.075*u,y+.075*v,.11),(x+.067*u,y+.067*v,1.04),.021,.017,oak,4)
        for k in range(8):
            t = k*np.pi/4
            u,v = np.cos(t), np.sin(t)
            stem((x+.172*u,y+.172*v,1.15),(x+.197*u,y+.197*v,1.51),.016,.013,iron,4)
            for z, h in [(1.22,.18),(1.439,.199)]:
                stem((x+h*u,y+h*v,z),(x+h*np.cos(t+.7854),y+h*np.sin(t+.7854),z),.008,.008,iron,3)

    # String of small filament bulbs tucked just below the hand-hewn gable.
    for side in (-1,1):
        last = None
        for k in range(25):
            u = side*k*.149
            z = .62 + 5.56 - .735*abs(u) - .38 - .108*abs(np.sin(u*2.18))
            x, y = -10.9+u*cos+3.28*sin, 11.5+u*sin-3.28*cos
            tip = (x,y,z)
            if last is not None:
                stem(last,tip,.012,.012,iron,3)
                stem(tip,(x,y,z-.052),.019,.023,iron,4)
                stem((x,y,z-.052),(x,y,z-.133),.039,.032,(1.,.76,.4),5,1)
            last = tip

    # Ragged clusters of frozen reeds and shrubby willows. Sample the exact
    # terrain and bias the roots into the drifts to avoid floating blades.
    for _ in range(118):
        x, y = gen.choice((-1,1))*rand(4.68,9.28), rand(-26,26)
        if (9 < y < 18 and x>0) or max(map(abs, cabin(x,y))) < 5.28:
            continue
        if min(abs(y), abs(abs(y)-19.8)) < .88 and abs(x)<5.48:
            continue
        near = (abs(east-x)<.92) & (abs(north-y)<.92)
        dx,dy = east[near]-x, north[near]-y
        if not len(dx):
            continue
        shade[near] *= 1-.44*np.exp(-(dx**2+dy**2)/.14)
        z = height[near][(dx*dx+dy*dy).argmin()]-.074
        size = rand(.25,.77)
        for k in range(12):
            t = k*2.4
            vec = np.array([np.cos(t), np.sin(t),0.])
            across = np.array([-np.sin(t),np.cos(t),0.])
            a = np.array([x,y,z]) + rand(.03,.24)*vec
            b = a + vec*rand(.04,.29) + [0,0,rand(.4,1.1)*size]
            tip = b + .146*vec - [.024,0,rand(.02,.18)]
            color = np.array([.63,.37,.16])*rand(.49,1.22)
            if k%4:
                width = across*rand(.012,.026)
                i = len(points[0])
                mid = a*.43 + b*.57 - vec*.063
                points[0].extend((a-width,a+width,mid+width,mid-width,
                                  b+width*.52,b-width*.52,tip))
                colors[0].extend((color*.33,color*.36,color*.85,color,
                                  snow if k%3 == 1 else color,color,snow))
                faces[0].extend(((i,i+1,i+2,i+3),(i+3,i+2,i+4,i+5),(i+5,i+4,i+6)))
            else:
                stem(a,b,.014,.006,color,3)
                if k == 4 or size < .46:
                    stem(b,b+[0,0,.117],.022,.013,oak,4)
                    stem(b+[0,0,.096],b+[0,0,.14],.022,.01,snow,4)
                else:
                    # Alternating red-brown shoots, tipped with snow.
                    for j in range(4):
                        start = a + (b-a)*(.43+.14*j)
                        end = start + vec*.099 + (-1)**j*across*.082 + [0,0,.093]
                        stem(start,end,.009,.003,oak,3)
                        stem(end,end+[0,0,.036],.015,.007,snow,3)

    for i,title in enumerate(('Trail and winter reeds','Hearth glass')):
        mesh = bpy.data.meshes.new(title)
        mesh.from_pydata(points[i], [], faces[i], shade_flat=False)
        mesh.update()
        obj = bpy.data.objects.new(title,mesh)
        bpy.context.scene.collection.objects.link(obj)
        finish = material(title)
        if i:
            shader = finish.node_tree.nodes.get('Principled BSDF')
            # A tiny one-dimensional gradient simulates frosted glass. Keep
            # the bulbs bright and grade the lamp lenses between their bands.
            uv = mesh.uv_layers.new(name='Diffuser')
            z = np.asarray(points[i])[:,2]
            level = np.where(z > 2., .5, np.clip((z-1.16)/.35, .01, .99))
            uv.data.foreach_set('uv', np.array([(.5,level[corner.vertex_index])
                                                for corner in mesh.loops],dtype='f').ravel())
            heat = np.exp(-np.square(np.linspace(-1.72,1.72,32)))[:,None]
            curve = np.stack((.8+.2*heat,.37+.5*heat,.07+.58*heat,np.ones_like(heat)),axis=-1)
            glow = finish.node_tree.nodes.new('ShaderNodeTexImage')
            glow.image = texture('Frosted panes',curve,False)
            finish.node_tree.links.new(glow.outputs[0],shader.inputs['Emission Color'])
            shader.inputs['Emission Strength'].default_value = 5.
        mesh.materials.append(finish)
        channels = mesh.color_attributes.new(name='Occlusion',type='BYTE_COLOR',domain='POINT')
        rgba = np.column_stack((np.asarray(colors[i]),np.ones(len(colors[i]))))
        channels.data.foreach_set('color',rgba.astype('f').ravel())
        yield obj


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
    yield from trail(east, north, height, shade)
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


def alpine_finish(obj):
    """Bake layered chutes of snow clinging to the ledges into a tile.

    The crags are backlit. A very faint emission texture preserves cool
    indirect skylight in the recesses without a second directional light.
    """
    y,x = np.indices((512,1024)) / np.array([512,1024])[:,None,None]
    weather = np.random.default_rng(901)

    def streak(u,v,w,h):
        cells = weather.uniform(-1,1,(h,w))
        i,j = np.floor(u*w).astype(int),np.floor(v*h).astype(int)
        du,dv = u*w-i,v*h-j
        return sum(cells[(j+b)%h,(i+a)%w] * abs(1-a-du) * abs(1-b-dv)
                   for a in (0,1) for b in (0,1))

    fold = x + .016*streak(x,y,7,4) + .004*streak(x,y,25,17) + .001*streak(x,y,122,94)
    ledge = y + .09*streak(x,y,6,3) + .017*streak(x,y,40,21) + .004*streak(x,y,213,180)
    fine = streak(fold,ledge,321,124)
    chutes = streak(fold,y,31,5) + .48*streak(fold,y,89,14) + .27*streak(fold,y,162,31)
    cracks = np.exp(-abs(chutes)*9)
    shelves = streak(x,ledge,20,57) + .63*streak(x,ledge,55,156)
    snow = smooth(-.26,.19,chutes + .42*shelves + .37*fine)
    tone = np.clip(.21 + .68*snow + .12*fine + .082*shelves - .16*cracks, .02, 1)
    tone = np.rint(tone*33)/33
    shader = obj.active_material.node_tree.nodes.get('Principled BSDF')
    nodes = obj.active_material.node_tree
    stone = nodes.nodes.new('ShaderNodeTexImage')
    stone.image = texture('Cirque chutes',np.stack((tone,tone,tone,np.ones_like(tone)),axis=-1),False)
    nodes.links.new(stone.outputs[0],shader.inputs['Base Color'])
    glow = nodes.nodes.new('ShaderNodeTexImage')
    glow.image = texture('Diffuse moonlight',np.stack((tone*.23,tone*.32,tone*.44,np.ones_like(tone)),axis=-1),False)
    nodes.links.new(glow.outputs[0],shader.inputs['Emission Color'])
    shader.inputs['Emission Strength'].default_value = .42


def peaks():
    angle, radial = np.meshgrid(np.linspace(0, np.pi * 2, 565), np.linspace(44, 144, 58))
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
    height = .61*height + .195*(np.roll(height,1,1) + np.roll(height,-1,1))
    height += scale * (0.66 * fluting + 0.43 * split - 0.28)
    grade = np.hypot(*np.gradient(height, 1.67, 1.07))
    hollow = 0.5 * (np.roll(height, -1, axis=1) + np.roll(height, 1, axis=1)) - height
    ledge = grade - 0.44 * np.clip(hollow, -1, 1) - 0.63 * seam + 0.32 * split
    cover = smooth(2.06, 0.67, ledge - 0.36 * smooth(24, 37, height))
    granite_tint = np.array([0.098, 0.108, 0.13]) * np.clip(0.93 + 0.34 * split - 0.36 * fluting, 0.34, 1.32)[:, :, None]
    snow_tint = np.array([0.9, 0.96, 1.0]) * np.clip(1.04 - 0.13 * grade + 0.17 * slope, 0.48, 1)[:, :, None]
    colors = blend(granite_tint, snow_tint, cover[:, :, None])
    colors *= np.clip((height + 1) / 17, 0.1, 1)[:, :, None]
    uv = np.stack((fold * (9 / (2 * np.pi)), (height + 0.47 * radial) / 34), axis=-1).reshape(-1, 2)
    index = np.arange(east.size).reshape(east.shape)
    faces = np.stack((index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]), axis=-1).reshape(-1, 4)
    coordinates = np.stack((east, north, height), axis=-1).reshape(-1, 3)
    obj = surface('Alpine cirque', coordinates, colors.reshape(-1, 3), faces, uv=uv)
    alpine_finish(obj)
    return obj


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
runpy.run_path(str(Path(__file__).with_name('terrain_sections.py')))['partition'](root / 'shore.glb')
