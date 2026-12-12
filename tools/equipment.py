import json
import struct
import zlib
from math import cos, sin, pi, tau, exp, hypot, radians
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector


assets = Path(__file__).resolve().parents[1] / 'assets'
assets.mkdir(exist_ok=True)


def png(name, pixels, palette=None):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    h, w = pixels.shape[:2]
    pixels = np.clip(np.rint(pixels), 0, 255).astype(np.uint8)
    header = struct.pack('>2I5B', w, h, 8, 3 if palette is not None else 2, 0, 0, 0)
    data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
    if palette is not None:
        data += chunk(b'PLTE', np.clip(palette, 0, 255).astype(np.uint8).tobytes())
    scanlines = b''.join(b'\0' + row.tobytes() for row in pixels[::-1])
    data += chunk(b'IDAT', zlib.compress(scanlines, 9)) + chunk(b'IEND', b'')
    with TemporaryDirectory() as folder:
        path = Path(folder) / (name + '.png')
        path.write_bytes(data)
        image = bpy.data.images.load(str(path))
        image.pack()
        return image


def material(name, roughness, metal=0, color=None, finish=None, normal=None):
    mat = bpy.data.materials.new(name)
    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    surface = nodes.get('Principled BSDF').inputs
    surface['Base Color'].default_value = (1, 1, 1, 1)
    surface['Metallic'].default_value = metal
    surface['Roughness'].default_value = roughness

    def sample(image, data=True):
        node = nodes.new('ShaderNodeTexImage')
        node.image = image
        if data:
            image.colorspace_settings.name = 'Non-Color'
        return node.outputs['Color']

    if color:
        link(sample(color, False), surface['Base Color'])
    if finish:
        split = nodes.new('ShaderNodeSeparateColor')
        link(sample(finish), split.inputs[0])
        link(split.outputs['Green'], surface['Roughness'])
        link(split.outputs['Blue'], surface['Metallic'])
    if normal:
        bump = nodes.new('ShaderNodeNormalMap')
        link(sample(normal), bump.inputs['Color'])
        link(bump.outputs[0], surface['Normal'])
    if name == 'Contact':
        surface['Alpha'].default_value = .84
        mat.surface_render_method = 'BLENDED'
    return mat


def rgb(c):
    if isinstance(c, tuple):
        return c
    if isinstance(c, str):
        return tuple(bytes.fromhex(c)) + (255,)
    return (c, c, c, 255)


def tint(c, factor):
    r, g, b, a = rgb(c)
    return (r * factor, g * factor, b * factor, a)


def distances(profile):
    return np.cumsum([0] + [hypot(a[0]-b[0], a[1]-b[1]) for a, b in zip(profile, profile[1:])])


class Model:
    def __init__(self, name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.name = name
        self.points = []
        self.faces = []
        self.slots = []
        self.uv = []
        self.colors = []
        material('Contact', 1)

    def loft(self, mat, profile, n, section, repeat=1, v=None, u=None):
        if v is None:
            v = np.linspace(0, 1, len(profile))
        for k, (shape, h, shade, *override) in enumerate(profile):
            rim = []
            for i in range(n + 1):
                angle = tau * (i % n) / n
                if i == n or (i and not shape):
                    index = rim[0][0]
                else:
                    index = len(self.points)
                    self.points.append(section(shape, h, angle))
                color = shade(angle) if callable(shade) else shade
                rim.append((index, (repeat * (u[i] if u is not None else i/n), v[k]), rgb(color)))
            if k:
                for i in range(n):
                    corners = [prev[i], prev[i+1], rim[i+1], rim[i]]
                    if corners[2][0] == corners[3][0]:
                        corners.pop()
                    if corners[0][0] == corners[1][0]:
                        corners.pop(0)
                    self.faces.append(tuple(p[0] for p in corners))
                    self.slots.append(override[0] if override else mat)
                    self.uv.extend(p[1] for p in corners)
                    self.colors.extend(p[2] for p in corners)
            prev = rim

    def turn(self, mat, profile, n=32, center=(0, 0, 0), axis=(0, 0, 1), repeat=1, v=None):
        z = Vector(axis).normalized()
        x = Vector((0, 1, 0)).cross(z).normalized() if abs(z.y) < .99 else Vector((1, 0, 0))
        y = z.cross(x)
        origin = Vector(center)

        def section(r, h, a):
            return origin + x * (r*cos(a)) + y * (r*sin(a)) + z*h

        self.loft(mat, profile, n, section, repeat, v)

    def plate(self, mat, profile, center=(0, 0), repeat=1, v=None, planar_scale=None):
        def section(shape, h, a):
            if not shape:
                return (*center, h)
            w, d, r = shape
            i = round(a * 32/tau)
            angle = (i // 8 + (i % 8)/7) * pi/2
            return (center[0] + ((w-r) if i < 8 or i >= 24 else (r-w)) + r*cos(angle),
                    center[1] + ((d-r) if i < 16 else (r-d)) + r*sin(angle), h)

        shape = next(r for r, _, *_ in profile if r)
        uv = distances([section(shape, 0, i*tau/32) for i in range(33)])
        first = len(self.faces)
        self.loft(mat, profile, 32, section, repeat, v, uv / uv[-1])
        if planar_scale:
            mapping = [(self.points[index][0]/planar_scale, self.points[index][1]/planar_scale)
                       for face in self.faces[first:] for index in face]
            self.uv[-len(mapping):] = mapping

    def export(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(np.array(self.points)*.001, [], self.faces, shade_flat=False)
        assert not mesh.validate(verbose=True)
        for name in dict.fromkeys(self.slots):
            mesh.materials.append(bpy.data.materials[name])
        mesh.polygons.foreach_set('material_index', np.array([mesh.materials.find(m) for m in self.slots], dtype=np.int32))
        uv = mesh.uv_layers.new(name='Finish')
        uv.uv.foreach_set('vector', np.array(self.uv, dtype=np.float32).ravel())
        colors = mesh.color_attributes.new(name='Pigment', type='BYTE_COLOR', domain='CORNER')
        colors.data.foreach_set('color_srgb', (np.array(self.colors, dtype=np.float32)/255).ravel())
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.collection.objects.link(obj)
        with TemporaryDirectory() as folder:
            path = Path(folder) / (self.name + '.glb')
            bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', export_yup=True,
                export_animations=False, export_vertex_color='ACTIVE', export_tangents=True)
            raw = path.read_bytes()
        verify(self.name, raw)
        (assets / path.name).write_bytes(raw)


def verify(name, raw):
    magic, version, size, length = struct.unpack_from('<4sIII', raw)
    assert (magic, version, size) == (b'glTF', 2, len(raw))
    doc = json.loads(raw[20:20+length])
    assert len(doc['nodes']) == 1 and not {'matrix', 'translation', 'rotation', 'scale'} & doc['nodes'][0].keys()
    assert not doc.get('extensionsUsed')
    materials = {m['name']: m for m in doc['materials']}
    assert materials['Contact']['alphaMode'] == 'BLEND'
    assert all(i['mimeType'] == 'image/png' and 'bufferView' in i for i in doc['images'])
    prim = doc['meshes'][0]['primitives']
    assert all({'NORMAL', 'TANGENT', 'COLOR_0', 'TEXCOORD_0'} <= p['attributes'].keys() for p in prim)

    def read(index):
        accessor = doc['accessors'][index]
        view = doc['bufferViews'][accessor['bufferView']]
        offset = 28 + length + view.get('byteOffset', 0) + accessor.get('byteOffset', 0)
        dtype = {5123: '<u2', 5125: '<u4', 5126: '<f4'}[accessor['componentType']]
        width = {'VEC3': 3, 'VEC4': 4, 'SCALAR': 1}[accessor['type']]
        return np.frombuffer(raw, dtype, width*accessor['count'], offset).reshape(-1, width)

    for p in prim:
        attr = p['attributes']
        normals = read(attr['NORMAL'])
        tangents = read(attr['TANGENT'])[:, :3]
        assert np.allclose(np.linalg.norm(normals, axis=1), 1, atol=.0001)
        assert np.allclose(np.linalg.norm(tangents, axis=1), 1, atol=.001)
        indices = read(p['indices']).reshape(-1, 3)
        a, b, c = read(attr['POSITION'])[indices].transpose((1, 0, 2))
        face = np.cross(b-a, c-a)
        assert np.all(np.einsum('ij,ikj->ik', face, normals[indices]) > 0)
    positions = [doc['accessors'][p['attributes']['POSITION']] for p in prim]
    low = np.min([p['min'] for p in positions], axis=0)
    high = np.max([p['max'] for p in positions], axis=0)
    if name == 'rock':
        assert np.allclose([low, high], [[-.145, 0, -.145], [.145, .195, .145]])
        paint = materials['Handle']['pbrMetallicRoughness']
        assert paint.get('baseColorFactor', [1]*4) == [1]*4 and 'baseColorTexture' not in paint
    else:
        assert low[1] == 0 and 1.15 < high[1] < 1.25
        assert {'Lacquer', 'Nylon', 'Casing', 'Steel'} <= materials.keys()
        pad = next(part for part in prim if doc['materials'][part['material']]['name'] == 'Nylon')
        points = read(pad['attributes']['POSITION'])
        assert np.allclose(points[points[:, 0].argmin(), :2], [-.135, .008])
    triangles = sum(doc['accessors'][p['indices']]['count']//3 for p in prim)
    print(name, size, 'bytes', triangles, 'triangles', list(materials), low, high)
    assert size < 1_000_000


def normal_map(name, height, strength):
    dx = np.roll(height, 1, 1) - np.roll(height, -1, 1)
    dy = np.roll(height, 1, 0) - np.roll(height, -1, 0)
    n = np.stack([dx*strength, dy*strength, np.ones_like(height)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return png(name, 127.5 + n*127.5)


def granite(profile):
    rng = np.random.default_rng(1874)
    v = np.cumsum([0, *np.minimum(22, np.diff(distances(profile)))])
    v = (v + 2)/(v[-1]+4)
    y, x = np.mgrid[:256, :1024]
    u, t = (x+.5)/1024, (y+.5)/256

    def noise(cols, rows):
        grid = rng.normal(size=(rows+1, cols))
        i, j = (u*cols).astype(int), (t*rows).astype(int)
        a, b = u*cols-i, t*rows-j
        a, b = a*a*(3-2*a), b*b*(3-2*b)
        k = (i+1) % cols
        return ((1-a)*grid[j, i] + a*grid[j, k])*(1-b) + ((1-a)*grid[j+1, i] + a*grid[j+1, k])*b

    dust = rng.normal(size=t.shape)
    patch = noise(19, 6)
    vein = noise(59, 16)
    grit = noise(420, 112)
    sx = u + .0018*noise(92, 30) + .0006*grit + .00022*dust
    sy = t + .006*noise(85, 22) + .0025*noise(352, 96) + .0008*dust

    def crystals(cols, rows):
        centers = rng.uniform(.06, .94, size=(rows, cols, 2))
        values = rng.uniform(size=(rows, cols))
        i, j = np.floor(sx*cols).astype(int), np.floor(sy*rows).astype(int)
        nearest = np.full(t.shape, np.inf)
        result = np.zeros_like(t)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                a, b = (i+di) % cols, (j+dj) % rows
                dx = (sx*cols-i-di)-centers[b, a, 0]
                dy = (sy*rows-j-dj)-centers[b, a, 1]
                d = dx*dx + dy*dy
                result = np.where(d < nearest, values[b, a], result)
                nearest = np.minimum(nearest, d)
        return result

    coarse = crystals(236, 65)
    fine = crystals(440, 124)
    grain = coarse*.70 + fine*.30 + vein*.055 + grit*.056 + patch*.047
    value = np.interp(grain, [0, .23, .34, .41, .61, .73, .87, 1], [16, 30, 44, 56, 77, 98, 132, 184])
    value += 10*dust + 7*grit + 5*patch
    value += np.where(fine > .965, 75, np.where(fine < .07, -39, 0))
    z = np.interp(t, v, [p[1] for p in profile])
    band = np.clip(np.minimum(z-47, 72-z)*1.5+.5+.1*grit, 0, 1)
    wear = noise(56, 236)*6 + noise(6, 201)*4
    value = value*(1-.35*band) + band*(101 + 8*dust + wear)
    value += 10*np.exp(-((z-72.5)/.8)**2) - 9*np.exp(-((z-46.5)/.8)**2)
    warm = (fine > .925) & (grain > .54) & (band < .5)
    indices = np.where(warm, 224+np.clip((value-80)/5, 0, 31), np.clip(value, 5, 223))
    gray = np.arange(224)
    feldspar = 80 + 5*np.arange(32)
    palette = np.vstack((np.stack([gray*.95, gray+4, gray*1.02+11], axis=1),
                         np.stack([feldspar*1.07, feldspar, feldspar*.86], axis=1)))
    albedo = png('Ailsa granite', indices, palette)

    def reduce(a):
        return a.reshape(128, 2, 512, 2).mean(axis=(1, 3))

    rough = reduce(53 + grain*20 + grit*6 + band*(103 + 9*dust + wear))
    packed = np.stack([np.full_like(rough, 255), rough, np.zeros_like(rough)], axis=2)
    finish = png('Honed striking band', packed)
    normal = normal_map('Mineral facets', reduce(grain + .13*dust + .4*band*dust), .086)
    material('Granite', .26, color=albedo, finish=finish, normal=normal)
    return v


def steel(c):
    return lambda a: tint(c, .8 + .16*cos(3*a-.5) + .1*sin(6*a) + .08*sin(10*a))


def socket(model, center, axis, r):
    def fastener(profile, n):
        model.turn('Steel', [(a*r, b*r, c) for a, b, c in profile], n, center, axis)

    fastener([(1, 0, '212938'), (1, .13, '415061'), (.93, .2, steel('fbffff')),
              (.80, .22, 'bfcddd'), (.76, .25, '313945'), (.7, .27, steel('f8ffff')),
              (.64, .36, 'edf6ff'), (0, .36, '94a3b7')], 24)
    fastener([(.39, .345, 'c7d8e9'), (.37, .37, 'f1f9ff'), (.30, .37, '344056'), (0, .37, '080e18')], 6)


def grip(model):
    angle = radians(29)
    ax = Vector((cos(angle), sin(angle), 0))
    side = Vector((-sin(angle), cos(angle), 0))
    up = Vector((0, 0, 1))

    def section(shape, x, a):
        if not shape:
            return ax*x + up*125.6
        height, width, depth, tilt = shape
        slope = radians(tilt)
        return ax*x + up*height + side*(width*cos(a)) + (up*sin(slope) - ax*cos(slope))*(depth*sin(a))

    def enamel(value):
        return lambda a: value*(.86+.14*sin(a))

    profile = [((88, 24, 24, 0), -57, 116), ((92, 23, 23, 0), -57, 145),
               ((93.5, 21.6, 22, 0), -58, 168), ((96.5, 20, 20.2, 2), -60, 195),
               ((102, 18.6, 18.6, 5), -62, 199), ((107, 17.8, 17.6, 12), -63, 210),
               ((111, 17.4, 17, 22), -63, enamel(225)), ((115, 17, 16, 34), -61, enamel(239)),
               ((119.4, 16.8, 14.9, 46), -58, enamel(246)), ((123, 16.6, 14.2, 59), -54, enamel(250)),
               ((125, 16.1, 13.4, 73), -49, enamel(255)), ((126, 15.6, 12.7, 84), -44, enamel(255))]
    for x in range(-39, 47, 3):
        finger = .55*cos(tau*(x+4)/21)
        arch = 1-(x/58)**2
        profile.append(((126.6+1.75*arch-finger, 15.6-1.9*arch, 12.35-.7*arch+finger, 90), x, enamel(255)))
    for x, z, w, d, shade, mat in [
        (49, 126.6, 15.4, 12, 252, 'Handle'), (53, 126.1, 15.8, 12.3, 250, 'Handle'),
        (55, 125.8, 16, 12.55, 255, 'Handle'), (57, 125.6, 16.2, 12.7, 255, 'Stripe'),
        (60, 125.35, 16.5, 13, 255, 'Handle'), (67, 125.1, 17.1, 13.3, 255, 'Stripe'),
        (71, 125.2, 17.4, 13.55, 252, 'Handle'), (75, 125.4, 17.4, 13.55, 255, 'Handle'),
        (78, 125.6, 16.6, 13.1, 255, 'Handle'), (81, 125.6, 14.6, 11.8, 246, 'Handle'),
        (83, 125.6, 11, 9, 233, 'Handle'), (84, 125.6, 6.5, 5.3, 223, 'Handle'),
        (84.4, 125.6, 0, 0, 218, 'Handle')]:
        profile.append(((z, w, d, 90) if w else 0, x, enamel(shade), mat))
    def raised(shape, along, angle):
        point = section(shape, along, angle)
        rise = min(1, max(0, (point.z-91)/35))
        point.z += 44 + 11*rise
        point.x += 5*rise*ax.x
        point.y += 5*rise*ax.y
        return point

    model.loft('Handle', profile, 32, raised)


def stone():
    model = Model('rock')
    material('Handle', .19)
    material('Stripe', .27)
    material('Steel', .235, .68)
    body = [(0, 4, 63), (57, 2.3, 65), (61, .4, 75), (62.4, 0, 110), (67, 0, 118),
            (69, .35, 66), (88, 2, 74), (106, 5, 98), (118, 9, 121), (128, 14, 149),
            (134, 19, 171), (138, 24, 193), (141, 30, 213), (143.2, 38, 223),
            (144.6, 45, 230), (145, 48, 237), (145, 71, 255), (144.8, 74, 248),
            (143.8, 82, 239), (142.2, 89, 244), (140, 95, 251), (137, 100.5, 253),
            (133, 105.4, 255), (128, 109.8, 255), (122.5, 113.2, 253), (116, 116.1, 246),
            (109, 118.1, 223), (103, 119, 176), (99, 119.2, 116), (0, 119.2, 80)]
    model.turn('Granite', body, 96, v=granite(body))
    model.turn('Stripe', [(104, 118.5, '050c19'), (104.5, 119.8, '0d1422'), (104, 120.8, '344052'),
                          (102, 121.3, '101829'), (99, 121.4, '0e1422')], 80)

    def occlusion(r):
        def shade(a):
            x, y = r*cos(a-radians(29)), r*sin(a-radians(29))
            stem = exp(-((x+58)**2 + y**2)/830)
            under = exp(-((x-7)/76)**6-(y/22)**2)
            return 250 - 110*stem - 53*under - 70*exp(-(r/16)**2)
        return shade

    cap = [(103, 120, 124), (105, 121.2, 193), (105.5, 122.6, 227), (104.7, 124, 252),
           (103.4, 124.8, 242), (102.7, 125.1, 190), (101.6, 125.6, 235),
           (98, 128.2, 255), (94, 130.6, 250), (89, 132.4, 255), (84, 133.5, 246)]
    cap += [(r, 133.6+2.2*(1-(r/84)**2), occlusion(r)) for r in range(80, 9, -7)]
    cap += [(8, 135.45, 130), (0, 135.45, 95)]
    model.turn('Handle', cap, 80)
    socket(model, (0, 0, 135.25), (0, 0, 1), 9.5)
    grip(model)
    shadow = [(r, .05, (12, 24, 45, alpha)) for r, alpha in [(0, 249), (95, 246), (113, 201),
              (125, 156), (134, 74), (140, 22), (145, 0)]]
    model.turn('Contact', shadow[::-1], 48)
    model.export()


def textiles():
    y, x = np.mgrid[:128, :128]
    warp, weft = np.cos(x*tau/8), np.cos(y*tau/8)
    over = np.cos(y*tau/16)*np.cos(x*tau/16) > 0
    thread = np.where(over, warp, weft)
    fiber = np.random.default_rng(412).normal(size=x.shape)
    height = thread*.45 + .21*(warp+weft) + fiber*.11
    colors = png('Ballistic nylon', np.repeat((214 + 29*height + 11*fiber)[..., None], 3, axis=2))
    material('Nylon', .77, color=colors, normal=normal_map('Basket weave', height, .29))


def carbon():
    rows, cols = np.mgrid[:128, :128]
    twill = (cols//4 + rows//4) % 4 < 2
    bundle = np.where(twill, cols, rows)
    fibers = 242 + 6*np.cos(tau*(bundle+.5)/4) + np.where(twill, 5, -5)
    albedo = png('Satin twill', np.repeat(fibers[..., None], 3, axis=2))
    material('Lacquer', .245, .12, color=albedo)


def brush_head(model):
    shadow = [(0, .05, (5, 18, 34, 230))]
    for radius, alpha in [(0, 226), (9, 113), (15, 24), (21, 0)]:
        shadow.append(((124+radius, 33+radius, 31+radius), .05, (5, 18, 34, alpha)))
    model.plate('Contact', shadow[::-1])
    pad = [(0, 0, 'ffcd24'), ((114, 25, 24), 0, 'ffdb32'), ((127, 36, 33), .5, 'ffd522'),
           ((132, 39, 37), 2, 'ffb810'), ((134.5, 41, 39), 5, 'ffcb17'),
           ((135, 41.5, 40), 8, 'ffde35'), ((134.6, 41, 40), 10, 'ffb611'),
           ((133.5, 40.6, 39), 11, 'd4760a'), ((132, 39, 38), 12, 'a95404')]
    model.plate('Nylon', pad, planar_scale=24)
    cover = [((132, 39, 38), 10.4, 121), ((134, 41, 40), 11, 166),
             ((134.7, 41.5, 40), 12.4, 226), ((134.4, 41.3, 40), 14, 244),
             ((133.2, 40.8, 39), 16, 255), ((130, 39.7, 38), 18.8, 255),
             ((125, 38, 37), 21.5, 254), ((118, 36.7, 35), 23.7, 249),
             ((107, 34.5, 33), 25.2, 245), ((94, 33, 32), 26.2, 233),
             ((78, 31, 30), 26.7, 194), ((70, 28, 27), 27, 146), (0, 27, 102)]
    model.plate('Lacquer', cover, repeat=8, v=np.linspace(0, .62, len(cover)))
    for side in (-1, 1):
        model.plate('Casing', [((58, 7, 6), 21, '66778c'), ((60, 7, 6), 26, 'acbbcc'),
                    ((59, 6.8, 6), 30, 'e5f3fe'), ((57, 6, 5), 33, 'ffffff'),
                    ((55, 4, 3), 34, 'edfaff'), (0, 34, 'c7d7e9')], (0, side*31))
    model.plate('Casing', [((78, 27, 26), 24, '5d7187'), ((80, 29, 28), 26.5, '99afc5'),
                ((80.4, 29.8, 28), 29, 'cedfec'), ((79.8, 29.4, 28), 32, 'ebf9ff'),
                ((78, 28, 27), 34.4, 'f6fcff'), ((75, 26, 25), 35.8, 'ffffff'),
                ((74, 25, 24), 36.2, 'abb9c9'), ((73, 24, 23), 36.6, '182335'),
                ((69, 22, 21), 37, '233143'), ((32, 21, 20), 37.2, '111927'), (0, 37.2, '071020')])
    for side in (-1, 1):
        socket(model, (side*57, 0, 36.6), (0, 0, 1), 5.4)
    model.turn('Casing', [(29, 36, '0c1827'), (27, 38, '435366'), (25, 39, 'ebf6ff'),
               (23, 39.3, 'd3e5f5'), (21, 39.5, '7a90a5'), (18, 39.6, '22334a'), (0, 39.6, '020f1a')], 48)
    pivot = (0, 0, 48)
    model.turn('Casing', [(0, -17, '94aabd'), (12, -17, 'd3e6ed'), (15, -16, 'f5fcff'),
               (17, -13, 'f4fbff'), (17, 13, 'f4fbff'), (15, 16, 'f5fcff'),
               (12, 17, 'd3e6ed'), (0, 17, '94aabd')], 40, pivot, (0, 1, 0))
    for side in (-1, 1):
        socket(model, (0, side*16.9, 48), (0, side, 0), 7.5)


def shaft(model):
    rake = radians(41)
    axis = Vector((sin(rake), 0, cos(rake)))
    start = Vector((0, 0, 48))
    sleeve = [(13, 6, '869ab5'), (13, 18, 'f5fcff'), (12.5, 29, 'e2eff9'),
              (13, 34, 'a1b7d1'), (16, 35, 'bdcede'), (17.5, 37, 'f5fbff'),
              (17.7, 40, 'ffffff'), (17, 42, 'e9f0ff'), (15, 43, 'a3b7cf'),
              (14.8, 46, 'eaf3ff'), (14.4, 69, 'ffffff'), (14, 71, 'a3b5c2'),
              (14, 73, '253144'), (13, 74, '111b29')]
    model.turn('Casing', sleeve, 40, start, axis)
    socket(model, start + 57*axis + Vector((0, -14, 0)), (0, -1, 0), 3.8)
    bands = [(70, 154), (80, 224), (90, 255), (258, 250), (290, 221),
             (296, 255, 'Casing'), (304, 255), (322, 255, 'Casing'), (465, 248),
             (495, 252), (511, 243, 'Casing'), (520, 255), (526, 255, 'Casing'),
             (548, 255), (590, 249, 'Casing'), (953, 255, 'Casing'), (996, 255),
             (1018, 255, 'Casing'), (1024, 255), (1033, 252, 'Casing'), (1049, 255),
             (1240, 242), (1253, 251, 'Casing'), (1262, 255), (1267, 255, 'Casing'),
             (1473, 255), (1496, 182)]
    profile = [(12.6+3.3*height/1500, height, shade, *slot) for height, shade, *slot in bands]

    def swept(radius, height, angle):
        flare = min(1, (height-70)/100, (1496-height)/100)
        along = height + flare*(21*cos(angle)+12*sin(2*angle))
        radial = Vector((axis.z*cos(angle), sin(angle), -axis.x*cos(angle)))
        return start + axis*along + radial*radius

    model.loft('Lacquer', profile, 40, swept, v=[height/90 for _, height, *_ in profile])
    cap = [(15.6, 1488, '122033'), (16, 1490, '41526a'), (16.5, 1492, 'a6bdce'),
           (16.8, 1495, 'e3f7ff'), (16.8, 1507, 'ffffff'), (16.5, 1510, 'e7f0ff'),
           (15.4, 1512, 'becddd'), (13, 1513, 'f2fbff'), (10, 1513.4, 'b6cadd'),
           (9, 1513.7, '708499'), (7, 1514, 'a8c0da'), (0, 1514.2, 'dfedfa')]
    model.turn('Casing', cap, 40, start, axis)


def broom():
    model = Model('broom')
    material('Casing', .32)
    material('Steel', .24, .68)
    textiles()
    carbon()
    brush_head(model)
    shaft(model)
    model.export()


stone()
broom()
