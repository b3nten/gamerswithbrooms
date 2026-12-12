"""Write indexed GLB primitives from position/UV/RGBA quads."""

import json
import struct

import numpy as np


def house_faces(venue, data, triangles):
    """Keep entire intersecting triangles. The extra 0.6 m covers flags,
    the arena crowd, and the lanterns' sway. Larger
    excursions stay in the house primitive regardless of rest position.
    See house_only in client/src/lake.rs for the conservative camera limit.
    """
    xyz = data[triangles, :3]
    lo, hi = xyz.min(axis=1), xyz.max(axis=1)
    near = (
        (hi[:, 2] >= -24.6) & (lo[:, 2] <= -7.4) & (lo[:, 0] <= 13) & (hi[:, 0] >= -13)
    )
    mode = np.rint(data[triangles, 8] * 255) * (16 / 255)
    if venue == "alps":
        # Tree cards rotate toward the camera. The train and gondola stay
        # beyond the far end, moving parallel to the X axis.
        near |= (abs(mode - 4) < 0.5).any(axis=1)
    elif venue == "atlantis":
        # Match the overhead cutaway in atlantis/street.wesl. The roof,
        # animals and plankton cannot appear in the house camera. Keep
        # entire triangles where an arch crosses the three-metre plane.
        material = np.rint(mode)
        hidden = np.isin(material, (7, 8, 11)) | (
            (material < 4.5) & (xyz[:, :, 1] > 3)
        )
        near &= ~hidden.all(axis=1)
    elif venue == "kyoto":
        # Detached maple leaves drift over the path. Cranes remain beyond the shrine.
        near |= ((mode > 12.96) & (mode < 15)).any(axis=1)
    elif venue == "eclipse":
        near |= (abs(mode - 5) < 0.5).any(axis=1)  # Cinders
    assert near.any() and not near.all()
    return near


def export(
    path,
    vertices,
    indices,
    smooth_trim=False,
    smooth_ranges=(),
    compact=False,
    landscape=False,
):
    data = np.array(vertices, dtype="<f4")
    # Smooth adjacent loft sections while retaining hard edges on stamped trim.
    triangles = data[np.array(indices).reshape(-1, 6)[:, :3], :3]
    normals = np.cross(
        triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    )
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    normals = np.repeat(normals, 4, axis=0)
    if smooth_trim:
        smooth = data[:, 8] >= 5 / 8
        _, groups = np.unique(
            data[smooth][:, [0, 1, 2, 8]], axis=0, return_inverse=True
        )
        average = np.zeros((groups.max() + 1, 3))
        np.add.at(average, groups, normals[smooth])
        normals[smooth] = average[groups]
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    for start, stop in smooth_ranges:
        _, group = np.unique(data[start:stop, :3], axis=0, return_inverse=True)
        average = np.zeros((group.max() + 1, 3))
        np.add.at(average, group, normals[start:stop])
        average /= np.maximum(np.linalg.norm(average, axis=1, keepdims=True), 1e-9)
        normals[start:stop] = average[group]
    if compact:
        # Remove cap padding triangles and index shared vertices after baking.
        idx = np.asarray(indices).reshape(-1, 3)
        a, b, c = data[idx, :3].transpose(1, 0, 2)
        keep = np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-9
        idx = idx[keep].ravel()
        packed = np.hstack((data, normals))
        _, unique, indices = np.unique(
            packed[idx], axis=0, return_index=True, return_inverse=True
        )
        # np.unique sorts by position. Restore first-use order so nearby
        # triangles fetch adjacent attributes and gzip sees local patterns.
        order = unique.argsort()
        remap = np.empty_like(order)
        remap[order] = np.arange(len(order))
        indices = remap[indices.ravel()]
        unique = unique[order]
        data = data[idx[unique]]
        normals = normals[idx[unique]]
        print(len(data), "vertices,", len(indices) // 3, "triangles")
    if landscape:
        triangles = np.asarray(indices).reshape(-1, 3)
        near = house_faces(path.parent.name, data, triangles)
        for target, mask in ((path.with_name("house.glb"), near), (path, ~near)):
            # Split after smoothing so boundary vertices have identical normals.
            used, elements = np.unique(triangles[mask].ravel(), return_inverse=True)
            write_glb(
                target, data[used], normals[used], elements, small=len(used) < 65536
            )
        print("House", near.sum(), "outer", (~near).sum())
    else:
        write_glb(path, data, normals, indices)


def write_glb(path, vertices, normal, elements, small=False):
    binary = bytearray()
    views, accessors = [], []

    def add(array, kind, component=5126):
        views.append(
            {"buffer": 0, "byteOffset": len(binary), "byteLength": array.nbytes}
        )
        binary.extend(array.tobytes())
        accessors.append(
            {
                "bufferView": len(views) - 1,
                "componentType": component,
                "count": len(array),
                "type": kind,
            }
        )
        return len(views) - 1

    def primitive(vertices, normal, elements):
        attrs = {
            "POSITION": add(vertices[:, :3], "VEC3"),
            "TEXCOORD_0": add(vertices[:, 3:5], "VEC2"),
            "COLOR_0": add(np.rint(vertices[:, 5:] * 255).astype("u1"), "VEC4", 5121),
            "NORMAL": add(normal, "VEC3"),
        }
        accessors[attrs["COLOR_0"]]["normalized"] = True
        accessors[attrs["POSITION"]].update(
            min=vertices[:, :3].min(0).tolist(), max=vertices[:, :3].max(0).tolist()
        )
        index = add(
            np.asarray(elements, dtype="<u2" if small else "<u4"),
            "SCALAR",
            5123 if small else 5125,
        )
        binary.extend(bytes(-len(binary) % 4))
        return {"attributes": attrs, "indices": index}

    primitives = [primitive(vertices, normal, elements)]
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": primitives}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    header = json.dumps(doc).encode()
    header += b" " * (-len(header) % 4)
    with path.open("wb") as f:
        f.write(
            struct.pack(
                "<4sIIII",
                b"glTF",
                2,
                28 + len(header) + len(binary),
                len(header),
                0x4E4F534A,
            )
        )
        f.write(header)
        f.write(struct.pack("<I4s", len(binary), b"BIN\0"))
        f.write(binary)
