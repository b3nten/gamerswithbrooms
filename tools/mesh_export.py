"""Write a single indexed GLB primitive from position/UV/RGBA quads."""

import json
import struct

import numpy as np


def export(
    path,
    vertices,
    indices,
    smooth_trim=False,
    smooth_ranges=(),
    compact=False,
    projected_uvs=False,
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
        data = data[idx[unique]]
        normals = normals[idx[unique]]
        print(len(data), "vertices,", len(indices) // 3, "triangles")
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

    attrs = {
        "POSITION": add(data[:, :3], "VEC3"),
        "TEXCOORD_0": add(data[:, 3:5], "VEC2"),
        "COLOR_0": add(np.rint(data[:, 5:] * 255).astype("u1"), "VEC4", 5121),
    }
    accessors[attrs["COLOR_0"]]["normalized"] = True
    attrs["NORMAL"] = add(normals, "VEC3")
    if projected_uvs:
        # Match the dominant-axis UV projection in desert.py. The tangent
        # frame transforms relief in the same direction across adjacent faces.
        axis = np.argmax(abs(normals), axis=1)
        u = np.eye(3, dtype="f")[np.where(axis == 0, 2, 0)]
        v = np.eye(3, dtype="f")[np.where(axis == 1, 2, 1)]
        tangent = u - normals * (u * normals).sum(1, keepdims=True)
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-9)
        sign = np.where((np.cross(normals, tangent) * v).sum(1) < 0, -1, 1)
        attrs["TANGENT"] = add(np.column_stack((tangent, sign)).astype("<f4"), "VEC4")

    accessors[0].update(
        min=data[:, :3].min(0).tolist(), max=data[:, :3].max(0).tolist()
    )
    primitive = {
        "attributes": attrs,
        "indices": add(np.array(indices, dtype="<u4"), "SCALAR", 5125),
    }
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [primitive]}],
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
