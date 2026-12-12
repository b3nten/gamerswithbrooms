"""Give Bevy separate bounds for the long meshes spanning the lake and Ares Basin.

Run after Blender computes vertex occlusion, normals and UV tangents. Each
primitive copies the original packed vertex records, including at shared
edges. The scene nodes, materials and embedded images remain shared.
"""

import json
import struct

import numpy as np


def sections(name, triangles):
    # glTF uses +Z towards the hack. Leave the rear strip behind both
    # delivery cameras, including their near planes. On the ground, keep
    # one cut just outside the standard overhead view to limit draw calls.
    x, _, z = triangles.transpose(2, 0, 1)
    # The angled delivery view and its mirror can still intersect a tall
    # box behind the hack. Allow for the full height at 0.268 rad pitch.
    rear_cut = {"Alpine cirque": 37, "Wind blown snow": 27}.get(name, 23)
    rear = z.min(axis=1) > rear_cut
    if name in {"Ochre escarpment", "Alpine cirque"}:
        # Separate the two side walls so their combined bounds don't span
        # the sheet. The distant ridge stays intact across the horizon.
        side = z.min(axis=1) > -25
        return np.select([rear, side & (x.max(axis=1) < 0), side], [3, 2, 1], 0)
    middle = z.min(axis=1) > -7
    if name == "Wind blown snow":
        return np.select([rear, middle, z.max(axis=1) < -25], [3, 2, 1], 0)
    if name in {"Basin floor", "Basalt scree", "Trail and winter reeds"}:
        return middle
    return np.zeros(len(triangles))


def partition(path):
    raw = path.read_bytes()
    end = 20 + int.from_bytes(raw[12:16], "little")
    doc = json.loads(raw[20:end])
    source = memoryview(raw)[end + 8 :]
    views, accessors = doc["bufferViews"], doc["accessors"]
    result = bytearray()
    doc["bufferViews"], doc["accessors"] = [], []

    def read(index):
        view = views[index]
        start = view.get("byteOffset", 0)
        return source[start : start + view["byteLength"]]

    def write(index, data):
        result.extend(bytes(-len(result) % 4))
        view = dict(views[index], byteOffset=len(result), byteLength=len(data))
        doc["bufferViews"].append(view)
        result.extend(data)
        return len(doc["bufferViews"]) - 1

    def array(index, dtype):
        a = accessors[index]
        assert not a.get("byteOffset") and "byteStride" not in views[a["bufferView"]]
        return np.frombuffer(read(a["bufferView"]), dtype).reshape(a["count"], -1)

    def store(index, data, **bounds):
        a = accessors[index]
        view = write(a["bufferView"], data.tobytes())
        doc["accessors"].append(dict(a, bufferView=view, count=len(data), **bounds))
        return len(doc["accessors"]) - 1

    for mesh in doc["meshes"]:
        (part,) = mesh["primitives"]
        attrs = part["attributes"]
        positions = array(attrs["POSITION"], "<f4")
        index = part["indices"]
        assert accessors[index]["componentType"] == 5123
        faces = array(index, "<u2").reshape(-1, 3)
        groups = sections(mesh["name"], positions[faces])
        mesh["primitives"] = []
        for group in np.unique(groups):
            original = faces[groups == group].ravel()
            used, local = np.unique(original, return_inverse=True)
            assert len(used) < 65536
            assert np.array_equal(used[local], original)
            attributes = {}
            for key, attr in attrs.items():
                bounds = {}
                if key == "POSITION":
                    xyz = positions[used]
                    bounds = {"min": xyz.min(0).tolist(), "max": xyz.max(0).tolist()}
                attributes[key] = store(attr, array(attr, "u1")[used], **bounds)
            indices = store(index, local.astype("<u2"))
            mesh["primitives"].append(
                dict(part, attributes=attributes, indices=indices)
            )

    for image in doc["images"]:
        view = image["bufferView"]
        image["bufferView"] = write(view, read(view))
    doc["buffers"] = [{"byteLength": len(result)}]
    result.extend(bytes(-len(result) % 4))
    meta = json.dumps(doc, separators=(",", ":")).encode()
    meta += b" " * (-len(meta) % 4)
    header = struct.pack(
        "<4sIII4s", b"glTF", 2, 28 + len(meta) + len(result), len(meta), b"JSON"
    )
    path.write_bytes(
        header + meta + struct.pack("<I4s", len(result), b"BIN\0") + result
    )
