"""Only decode positions and triangle indices in six named Smithsonian GLBs.

Uses the Draco ABI included in the pinned Windows Blender distribution. The
local path is the operator's Blender installation, never a path from a scene.
Other environments can supply the exact positions and indices separately.
"""
import ctypes as c
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import numpy as np

from obtain import check, entries


def require(truth, message):
    if not truth:
        raise ValueError(message)


def bridge(blender):
    home = blender.resolve(strict=True).parent
    file = home/"5.2/scripts/addons_core/io_scene_gltf2/bf_intern_draco_bridge.dll"
    shared = home/"blender.shared"
    for source, pin in ((file, "d10bce697e7c424d222b3b6846a18d7eb98f9850f336550a3d99e102bf28d913"),
                        (shared/"draco.dll", "8ecf7e9e42497e6c4223ddb33aaa042d506c543ea954e50637dbad3186412b3c")):
        require(sha256(source.read_bytes()).hexdigest() == pin, "unexpected decoder")
    with os.add_dll_directory(str(shared)):
        dll = c.CDLL(str(file))
    P, U, S, B = c.c_void_p, c.c_uint32, c.c_size_t, c.c_bool
    sig = {"Create": (P,), "Release": (None, P), "Decode": (B, P, P, S),
           "GetVertexCount": (U, P), "GetIndexCount": (U, P),
           "ReadAttribute": (B, P, U, S, c.c_char_p), "ReadIndices": (B, P, S),
           "GetAttributeByteLength": (S, P, U), "GetIndicesByteLength": (S, P),
           "CopyAttribute": (None, P, U, P), "CopyIndices": (None, P, P)}
    for name, (result, *params) in sig.items():
        fn = getattr(dll, "decoder"+name)
        fn.argtypes, fn.restype = params, result
    return dll


def parse(buf):
    magic, ver, size, n, fmt = struct.unpack_from("<4sIII4s", buf)
    require((magic, ver, size, fmt) == (b"glTF", 2, len(buf), b"JSON") and n < 150000, "GLB")
    meta = json.loads(buf[20:20+n])
    size, tag = struct.unpack_from("<I4s", buf, 20+n)
    require(tag == b"BIN\0" and size + 28+n == len(buf), "binary segment")
    mesh, = meta["meshes"]
    job, = mesh["primitives"]
    require(job.get("mode", 4) == 4, "triangles")
    part = job["extensions"]["KHR_draco_mesh_compression"]
    view = meta["bufferViews"][part["bufferView"]]
    begin, count = view.get("byteOffset", 0), view["byteLength"]
    require(view["buffer"] == 0 and 0 <= begin < begin+count <= size, "binary range")
    pos, index = (meta["accessors"][k] for k in (job["attributes"]["POSITION"], job["indices"]))
    require(pos["componentType"] == 5126 and pos["type"] == "VEC3" and index["type"] == "SCALAR",
            "unsupported components")
    require(3 <= pos["count"] < 160000 and 3 <= index["count"] <= 480000 and index["count"] % 3 == 0,
            "unexpected mesh size")
    return buf[28+n+begin:28+n+begin+count], pos, index, part["attributes"]["POSITION"]


def get_mesh(root, name, dll):
    row = entries()[name]
    payload, coord, index, tag = parse(check((root/(name+".glb")).read_bytes(), row))
    handle = dll.decoderCreate()
    require(handle, "no decoder")
    try:
        require(dll.decoderDecode(handle, payload, len(payload)), "geometry decode")
        n, m = dll.decoderGetVertexCount(handle), dll.decoderGetIndexCount(handle)
        # One public file's position accessor undercounts the decoded Draco
        # stream by one. Allocate by native stream count, and pin that exact
        # exception. No vertex is dropped, welded, or added by this reader.
        sizes = (coord["count"], index["count"], n, m)
        extra = name == "lincoln_volk" and sizes == (70476, 299832, 70477, 299832)
        require((n, m) == sizes[:2] or extra, "count mismatch")
        spec = index["componentType"]
        indices = np.empty((m//3, 3), dtype={5125:"<u4", 5123:"<u2"}[spec])
        xyz = np.empty((n, 3), dtype="<f4")
        require(dll.decoderReadIndices(handle, spec) and
                dll.decoderGetIndicesByteLength(handle) == indices.nbytes, "index representation")
        dll.decoderCopyIndices(handle, indices.ctypes.data)
        require(dll.decoderReadAttribute(handle, tag, 5126, b"VEC3") and
                dll.decoderGetAttributeByteLength(handle, tag) == xyz.nbytes, "position representation")
        dll.decoderCopyAttribute(handle, tag, xyz.ctypes.data)
    finally:
        dll.decoderRelease(handle)
    require(np.max(indices) < n and np.isfinite(xyz).all() and
            np.max(np.abs(xyz)) < 1e6, "invalid coordinates")
    return xyz, indices.astype("<i4")


def summary(xyz, faces):
    p, q, r = xyz[faces].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(q-p, r-p), axis=1)
    edges = np.linalg.norm(q-p, axis=1)
    return dict(positions=len(xyz), triangles=len(faces),
                sha256=sha256(xyz.tobytes()+faces.tobytes()).hexdigest(),
                distinct_positions=len(np.unique(xyz, axis=0)),
                degenerate=int((area == 0).sum()), span=np.ptp(xyz, axis=0).tolist(),
                median_edge=float(np.median(edges)))


if __name__ == '__main__':
    import sys
    lib = bridge(Path(sys.argv[1]))
    print(json.dumps({name: summary(*get_mesh(Path(sys.argv[2]), name, lib))
                      for name in entries()}, indent=2, allow_nan=False))
