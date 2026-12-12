"""Run python3 tools/stone_lod.py after regenerating rock.glb with equipment.py.

Keep selected rings and columns of each loft. The game supplies the original
materials, so the distance mesh needs only geometry and vertex attributes.
"""

import copy
import itertools
import json
import struct
from pathlib import Path

assets = Path(__file__).resolve().parents[1] / "assets"

# Per connected loft in export order: source segments, target segments,
# retained profile rows. Keep matching columns on both sides of paint seams.
profiles = {
    "Granite": [(96, 24, [0, 4, 7, 9, 11, 13, 15, 16, 18, 20, 22, 24, 26, 28, 29])],
    "Stripe": [(80, 20, [0, 1, 2, 4]), (32, 12, [0, 1]), (32, 12, [0, 1])],
    "Handle": [
        (80, 20, [0, 2, 3, 6, 8, 10, 13, 16, 19, 21, 23]),  # cap
        (32, 12, [0, 3, 5, 7, 9, 11, 15, 20, 25, 30, 35, 40, 43]),
        (32, 12, [0, 1]),
        (32, 12, [0, 2, 4, 5, 7]),
    ],
    "Steel": [(24, 8, [0, 2, 6, 7]), (6, 6, [0, 1, 3])],
    "Contact": [(48, 24, [0, 2, 3, 4, 5, 6])],
}


# High-density overhead cameras resolve the polished shoulder and cap.
# Refine their rings and retain both sides of every groove. The screw
# and soft contact shadow remain subpixel at this size.
medium = {
    "Granite": [(96, 48, [0, 4, 7, 9, 11, 13, 15, 16, 17, *range(18, 30)])],
    "Stripe": [(80, 40, [0, 1, 2, 3, 4]), (32, 16, [0, 1]), (32, 16, [0, 1])],
    "Handle": [
        (80, 40, [*range(11), 12, 14, 16, 18, 20, 22, 23]),
        (
            32,
            16,
            [
                0,
                2,
                3,
                5,
                7,
                9,
                11,
                15,
                18,
                20,
                23,
                25,
                28,
                30,
                33,
                35,
                38,
                *range(40, 44),
            ],
        ),
        (32, 16, [0, 1]),
        (32, 16, [0, 2, 4, 5, 7]),
    ],
}


def components(indices):
    neighbors = {}
    for a, b, c in struct.iter_unpack("<3H", indices):
        for v in (a, b, c):
            neighbors.setdefault(v, set()).update((a, b, c))
    while neighbors:
        group = set()
        visit = {min(neighbors)}
        while visit:
            v = visit.pop()
            group.add(v)
            visit.update(neighbors.pop(v) - group)
        yield group


def loft(group, uv, segments, count, keep):
    # Poles omit the first U sample at either end.
    rings = {}
    for index in group:
        u, v = uv[index]
        rings.setdefault(v, {})[round(u * segments)] = index
    rows = [rings[v] for v in sorted(rings, reverse=True)]
    assert keep[0] == 0 and keep[-1] == len(rows) - 1
    columns = [round(i * segments / count) for i in range(count + 1)]
    for j, k in itertools.pairwise(keep):
        lower, upper = rows[j], rows[k]
        for a, b in itertools.pairwise(columns):
            if 0 in lower:
                yield lower[a], lower[b], upper[b]
            if 0 in upper:
                yield lower[a if 0 in lower else b], upper[b], upper[a]


def main():
    source = (assets / "rock.glb").read_bytes()
    (size,) = struct.unpack_from("<I", source, 12)
    gltf = json.loads(source[20 : 20 + size])
    binary = memoryview(source)[28 + size :]
    original = gltf.pop("accessors")
    gltf["accessors"] = []
    views = gltf.pop("bufferViews")
    gltf["bufferViews"] = []
    result = bytearray()

    def read(index):
        accessor = original[index]
        view = views[accessor["bufferView"]]
        assert "byteStride" not in view and not accessor.get("byteOffset")
        start = view.get("byteOffset", 0)
        return binary[start : start + view["byteLength"]]

    def write(index, data, count):
        accessor = dict(
            original[index], count=count, bufferView=len(gltf["bufferViews"])
        )
        gltf["accessors"].append(accessor)
        gltf["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(result), "byteLength": len(data)}
        )
        result.extend(data)
        result.extend(bytes(-len(result) % 4))
        return len(gltf["accessors"]) - 1

    for key in ("textures", "samplers", "images"):
        del gltf[key]
    gltf["materials"][0] = {"name": "Granite"}
    gltf["asset"]["generator"] = "tools/stone_lod.py"
    primitives = gltf["meshes"][0]["primitives"]
    source_parts = primitives.copy()
    primitives.clear()
    assert len(source_parts) == len(profiles)
    # Keep both tiers in the same labelled mesh for a single browser load.
    for name, specs in itertools.chain(profiles.items(), medium.items()):
        i = list(profiles).index(name)
        part = copy.deepcopy(source_parts[i])
        primitives.append(part)
        assert part["material"] == i and gltf["materials"][i]["name"] == name
        attrs = part["attributes"]
        uv = list(struct.iter_unpack("<2f", read(attrs["TEXCOORD_0"])))
        indices = part["indices"]
        assert original[indices]["componentType"] == 5123
        groups = list(components(read(indices)))
        assert len(groups) == len(specs)
        faces = [
            face
            for group, spec in zip(groups, specs)
            for face in loft(group, uv, *spec)
        ]
        used = sorted({v for face in faces for v in face})
        remap = {v: j for j, v in enumerate(used)}
        triangles = b"".join(
            struct.pack("<3H", *(remap[v] for v in face)) for face in faces
        )
        part["indices"] = write(indices, triangles, len(faces) * 3)

        # Copy all attributes verbatim, including split normals and tangents.
        for attr, index in attrs.items():
            raw = read(index)
            stride = len(raw) // len(uv)
            data = b"".join(raw[v * stride : (v + 1) * stride] for v in used)
            if attr == "POSITION":
                points = list(struct.iter_unpack("<3f", data))
                bounds = original[index]
                for key, op in [("min", min), ("max", max)]:
                    assert list(map(op, zip(*points))) == bounds[key], name
            attrs[attr] = write(index, data, len(used))
        print(i, name, len(faces), "triangles")

    gltf["buffers"] = [{"byteLength": len(result)}]
    meta = json.dumps(gltf, separators=(",", ":")).encode()
    meta += b" " * (-len(meta) % 4)
    header = struct.pack(
        "<4sIII4s", b"glTF", 2, 28 + len(meta) + len(result), len(meta), b"JSON"
    )
    (assets / "rock_lod.glb").write_bytes(
        header + meta + struct.pack("<I4s", len(result), b"BIN\0") + result
    )


if __name__ == "__main__":
    main()
