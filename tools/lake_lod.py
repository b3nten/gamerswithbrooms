"""Bake one texture-free glTF mesh for the distant Lake props.

Run with Python 3.10+, NumPy and a C++ compiler. Set MESHOPT_SRC to an
upstream meshoptimizer src directory or use the copy vendored by Cargo's
meshopt 0.6.2. The simplifier runs offline only.
"""

import ctypes as ct
import json
import os
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

LAKE = Path(__file__).resolve().parents[1] / "assets" / "lake"
PROPS = ("flask", "skis", "sled", "bench", "logs", "firepit", "spotlight")


def meshoptimizer(directory):
    source = os.environ.get("MESHOPT_SRC")
    if not source:
        cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
        source = next(cargo.glob("registry/src/*/meshopt-0.6.2/vendor/src"), None)
    if not source:
        raise RuntimeError("Set MESHOPT_SRC to the meshoptimizer src directory.")
    library = Path(directory) / "meshopt.so"
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-std=c++11",
            "-O2",
            "-shared",
            "-fPIC",
            Path(source) / "simplifier.cpp",
            Path(source) / "allocator.cpp",
            "-o",
            library,
        ],
        check=True,
    )
    simplify = ct.CDLL(str(library)).meshopt_simplifyWithAttributes
    ptr, size = ct.c_void_p, ct.c_size_t
    simplify.argtypes = [
        ptr,
        ptr,
        size,
        ptr,
        size,
        size,
        ptr,
        size,
        ptr,
        size,
        ptr,
        size,
        ct.c_float,
        ct.c_uint,
        ptr,
    ]
    simplify.restype = size
    return simplify


def read_glb(name):
    source = (LAKE / f"{name}.glb").read_bytes()
    (length,) = struct.unpack_from("<I", source, 12)
    doc = json.loads(source[20 : 20 + length])
    buf = memoryview(source)[28 + length :]
    assert len(doc["meshes"]) == 1

    def read(i):
        accessor = doc["accessors"][i]
        view = doc["bufferViews"][accessor["bufferView"]]
        assert "byteStride" not in view
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        dtype = {5123: "<u2", 5126: "<f4"}[accessor["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor["type"]]
        count = accessor["count"]
        return np.frombuffer(buf, dtype, count * width, start).reshape(count, width)

    return doc, read


def reduce_prop(name, simplify):
    doc, read = read_glb(name)
    (primitive,) = doc["meshes"][0]["primitives"]
    attrs = {key: read(i) for key, i in primitive["attributes"].items()}
    indices = read(primitive["indices"]).astype(np.uint32).ravel()
    result = np.empty_like(indices)
    positions = attrs["POSITION"]
    # Evaluate collapses in position, normal, UV and vertex-colour space.
    # Keep tangent frames paired with their original UVs by selecting only
    # source vertices. A disconnected rivet can be culled at long range.
    metric = np.column_stack(
        (attrs["NORMAL"], attrs["TEXCOORD_0"], attrs["COLOR_0"] / 65535)
    ).astype("f")
    weights = np.array([0.036] * 3 + [0.14] * 2 + [0.08] * 4, dtype="f")
    # The cut wood uses many small UV islands around a common log.
    # Prioritize the outer silhouette over variation within each split.
    if name == "logs":
        weights *= 0.18
    error = ct.c_float()
    prune = 1 << 3
    # Preserve silhouettes at each axis extremum, especially feet in snow.
    locked = np.zeros(len(positions), dtype=np.uint8)
    locked[positions.argmin(0)] = 1
    locked[positions.argmax(0)] = 1
    # The cut ends of the log pile and the pit rim need more samples.
    fraction = 0.298 if name in ("logs", "firepit") else 0.245
    target = round(len(indices) / 3 * fraction) * 3
    count = simplify(
        result.ctypes.data,
        indices.ctypes.data,
        len(indices),
        positions.ctypes.data,
        len(positions),
        positions.strides[0],
        metric.ctypes.data,
        metric.strides[0],
        weights.ctypes.data,
        len(weights),
        locked.ctypes.data,
        target,
        0.04,
        prune,
        ct.byref(error),
    )
    used, remap = np.unique(result[:count], return_inverse=True)
    assert count > 0 and count % 3 == 0 and len(used) < 65536
    print(
        f"{name}: {len(indices) // 3} -> {count // 3} tris ({count / len(indices):.1%}), error {error.value:.3%}"
    )
    return {key: arr[used] for key, arr in attrs.items()}, remap.astype("<u2").reshape(
        -1, 1
    )


def bake(simplify):
    primitives, accessors, views = [], [], []
    data = bytearray()

    def add(array):
        width = array.shape[1]
        acc = {
            "componentType": 5126 if array.dtype.kind == "f" else 5123,
            "count": len(array),
            "bufferView": len(views),
            "type": "SCALAR" if width == 1 else f"VEC{width}",
        }
        if width == 4 and array.dtype.kind == "u":
            acc["normalized"] = True
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": array.nbytes})
        accessors.append(acc)
        data.extend(array.tobytes())
        data.extend(bytes(-len(data) % 4))
        return len(accessors) - 1

    for i, name in enumerate(PROPS):
        attrs, indices = reduce_prop(name, simplify)
        attributes = {key: add(arr) for key, arr in attrs.items()}
        positions = attrs["POSITION"]
        accessors[attributes["POSITION"]].update(
            min=positions.min(0).tolist(), max=positions.max(0).tolist()
        )
        primitives.append(
            {"attributes": attributes, "indices": add(indices), "material": i}
        )
    doc = {
        "asset": {"version": "2.0", "generator": "tools/lake_lod.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"name": "Lake props", "primitives": primitives}],
        "materials": [{"name": name} for name in PROPS],
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    (LAKE / "props_lod.glb").write_bytes(
        struct.pack(
            "<4sIII4s", b"glTF", 2, 28 + len(header) + len(data), len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


def verify():
    """Read back the packed asset and check it against the source meshes."""
    doc, read = read_glb("props_lod")
    assert not ({"textures", "images", "samplers"} & doc.keys())
    primitives = doc["meshes"][0]["primitives"]
    total = original = 0
    for index, (name, part) in enumerate(zip(PROPS, primitives, strict=True)):
        assert part["material"] == index and doc["materials"][index]["name"] == name
        source, src = read_glb(name)
        (original_part,) = source["meshes"][0]["primitives"]
        assert original_part["attributes"].keys() == part["attributes"].keys()
        points = read(part["attributes"]["POSITION"])
        before = src(original_part["attributes"]["POSITION"])
        assert np.array_equal(points.min(0), before.min(0)), name
        assert np.array_equal(points.max(0), before.max(0)), name
        for accessor in part["attributes"].values():
            array = read(accessor)
            assert len(array) == len(points) and np.isfinite(array).all(), name
        indices = read(part["indices"]).reshape(-1, 3)
        assert indices.max() < len(points)
        a, b, c = points[indices].transpose(1, 0, 2)
        assert np.all(np.linalg.norm(np.cross(b - a, c - a), axis=1) > 0), name
        original += len(src(original_part["indices"])) // 3
        total += len(indices)
    print(f"Total {total} / {original} triangles ({total / original:.1%})")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        bake(meshoptimizer(directory))
    verify()
