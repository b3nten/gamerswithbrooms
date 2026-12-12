import sys
from pathlib import Path

import bpy

source = Path(bpy.data.filepath)
if source.name not in ('rock.blend', 'broom.blend') or not source.is_file():
    raise RuntimeError('Open rock.blend or broom.blend before exporting')
if '--' in sys.argv and sys.argv[sys.argv.index('--') + 1:]:
    raise ValueError('The project name determines the export; no arguments are needed')

name = source.stem
group = bpy.context.scene.collection.children.get(name)
if not group or not any(obj.type == 'MESH' for obj in group.all_objects):
    raise RuntimeError(f'Expected a {name} collection containing meshes')
assets = Path(__file__).resolve().parents[1] / 'assets'
assets.mkdir(exist_ok=True)
materials = {slot.material for obj in group.all_objects for slot in obj.material_slots if slot.material}
previews = []
try:
    for mat in materials:
        tree = mat.node_tree
        if not tree:
            continue
        for node in tree.nodes:
            if node.label != 'Preview handle tint' or not node.outputs[0].links:
                continue
            original = node.inputs[1]
            target = node.outputs[0].links[0].to_socket
            previews.append((tree, node, target))
            tree.links.remove(node.outputs[0].links[0])
            if original.links:
                tree.links.new(original.links[0].from_socket, target)
    bpy.ops.export_scene.gltf(
        filepath=str(assets / f'{name}.glb'), export_format='GLB', collection=name,
        export_yup=True, export_apply=True, export_animations=False,
        export_texcoords=True, export_tangents=True, export_vertex_color='ACTIVE',
    )
finally:
    for tree, node, target in previews:
        tree.links.new(node.outputs[0], target)
