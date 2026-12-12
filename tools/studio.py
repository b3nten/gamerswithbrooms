import sys
from math import radians
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

root = Path(__file__).resolve().parents[1]
assets = root / 'assets'
source = root / 'blender'
previews = source / 'previews'
red = (.872, .009, .023, 1)
blue = (.006, .114, .913, 1)


def camera_at(location, look, lens):
    camera = bpy.context.scene.camera
    camera.location = location
    camera.rotation_euler = (Vector(look) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = lens
    camera.data.clip_start = .005


def light(name, location, watts, radius, color, look):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = watts
    data.shape = 'DISK'
    data.size = radius
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(look) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def start():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 6
    scene.cycles.max_bounces = 3
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 900, 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'JPEG'
    scene.render.image_settings.quality = 91
    scene.world = bpy.data.worlds.new('Polar sky')
    scene.world.color = (.38, .5, .7)
    scene.camera = bpy.data.objects.new('Review camera', bpy.data.cameras.new('Review lens'))
    scene.collection.objects.link(scene.camera)
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    return scene


def tint_material(mat, tint):
    tree = mat.node_tree
    shader = next(node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED')
    base = shader.inputs['Base Color']
    mix = tree.nodes.new('ShaderNodeMixRGB')
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 1
    mix.inputs[2].default_value = tint
    mix.label = 'Preview handle tint'
    mix.location = (shader.location.x - 250, shader.location.y + 200)
    if base.links:
        tree.links.new(base.links[0].from_socket, mix.inputs[1])
    else:
        mix.inputs[1].default_value = base.default_value
    tree.links.new(mix.outputs[0], base)


def load(name, tint):
    path = assets / f'{name}.glb'
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=True)
    meshes = [obj for obj in bpy.context.selected_objects if obj.type == 'MESH']
    if not meshes:
        raise RuntimeError(f'No meshes in {path}')
    group = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    for obj in meshes:
        for collection in list(obj.users_collection):
            collection.objects.unlink(obj)
        group.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    materials = {mat for obj in meshes for mat in obj.data.materials if mat}
    for mat in materials:
        if mat.name.split('.')[0] in ('Handle', 'Lacquer'):
            tint_material(mat, tint)
    return group


def equipment():
    scene = start()
    scene.cycles.samples = 16
    scene.render.resolution_x, scene.render.resolution_y = 1080, 630
    bpy.ops.mesh.primitive_plane_add(size=12)
    floor = bpy.data.materials.new('Studio floor')
    surface = floor.node_tree.nodes.get('Principled BSDF').inputs
    surface['Base Color'].default_value = (.55, .7, .85, 1)
    surface['Roughness'].default_value = .32
    bpy.context.object.data.materials.append(floor)
    for name, tint, position, yaw in [
        ('rock', red, (-.17, -.08, 0), -12),
        ('rock', blue, (.068, .142, 0), 19),
        ('broom', red, (.271, -.062, 0), -52),
    ]:
        group = load(name, tint)
        rotation = Quaternion((0, 0, 1), radians(yaw))
        origin = Vector(position)
        if name == 'broom':
            rotation @= Quaternion((0, 1, 0), radians(-84))
            origin -= rotation @ Vector((-.135, 0, .008))
        pose = Matrix.Translation(origin) @ rotation.to_matrix().to_4x4()
        for obj in group.objects:
            obj.matrix_world = pose @ obj.matrix_world
            for mat in obj.data.materials:
                if mat and mat.name.startswith('Contact'):
                    shader = next(node for node in mat.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
                    alpha = shader.inputs['Alpha']
                    for link in list(alpha.links):
                        mat.node_tree.links.remove(link)
                    alpha.default_value = 0
    camera_at((.31, -1.28, .55), (0, 0, .153), 57)
    light('Key', (-.44, -.58, .87), 17, .68, (1, .91, .83), (0, 0, .09))
    light('Edge', (.4, .45, .6), 20, .5, (.68, .83, 1), (0, 0, .09))
    scene.render.filepath = str(previews / 'equipment.jpg')
    bpy.ops.render.render(write_still=True)


def product(name):
    scene = start()
    group = load(name, red)
    for obj in list(group.objects):
        if len(obj.material_slots) > 1:
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.separate(type='MATERIAL')
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
    for obj in group.objects:
        if obj.active_material:
            obj.name = obj.active_material.name
    if name == 'rock':
        camera_at((.34, -.72, .305), (0, 0, .091), 63)
        light('Silk', (-.36, -.32, .62), 8, .55, (1, .89, .76), (0, 0, .05))
        light('Rim', (.3, .35, .32), 9, .25, (.62, .84, 1), (0, 0, .05))
    else:
        bpy.context.view_layer.update()
        bounds = [obj.matrix_world @ Vector(corner) for obj in group.objects for corner in obj.bound_box]
        center = Vector((min(axis) + max(axis)) / 2 for axis in zip(*bounds))
        radius = max((pos - center).length for pos in bounds)
        camera_at(center + Vector((1.45, -2.8, .65)) * radius, center, 49)
        scene.render.resolution_x, scene.render.resolution_y = 800, 900
        light('Strip', (-1, -1, 2), 95, 1, (1, .94, .83), center)
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            area.spaces.active.region_3d.view_perspective = 'CAMERA'
            area.spaces.active.shading.color_type = 'TEXTURE'
    bpy.ops.file.pack_all()
    scene.render.filepath = f'//previews/{name}.jpg'
    bpy.ops.wm.save_as_mainfile(filepath=str(source / f'{name}.blend'), compress=True)
    bpy.ops.render.render(write_still=True)
    if name == 'broom':
        scene.render.resolution_x, scene.render.resolution_y = 900, 540
        camera_at((.22, -.49, .31), (0, 0, .048), 62)
        scene.render.filepath = '//previews/broom-head.jpg'
        bpy.ops.render.render(write_still=True)


targets = ('rock', 'broom', 'equipment')
requested = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else targets
if not requested or not set(requested).issubset(targets):
    raise ValueError('Choose rock, broom or equipment')
previews.mkdir(parents=True, exist_ok=True)
for item in requested:
    if item == 'equipment':
        equipment()
    else:
        product(item)
