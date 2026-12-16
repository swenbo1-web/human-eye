"""An extra geometry-only stress test. No reconstruction of an actor or texture.

Local accessor coordinates are used; each axis and its opposite are distinct
test directions. No image, animation, shader or script is decoded from a file.
"""
from collections import Counter
import hashlib
from pathlib import Path
import struct
import sys
import json
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import independent as audit
from surface import (Chart, solve, vertices, separated, check_limits, maximize,
                     directional_caps, bounds, witness)
from path_bound import rational_path, line


def geometry(path, spec):
    blob = path.read_bytes()
    if len(blob) != spec["bytes"] or hashlib.sha256(blob).hexdigest() != spec["sha"]:
        raise ValueError("unverified scan")
    magic, version, length, count, tag = struct.unpack_from("<4sIII4s", blob)
    assert (magic, version, length, tag) == (b"glTF", 2, len(blob), b"JSON")
    doc = json.loads(blob[20:20+count])
    assert blob[24+count:28+count] == b"BIN\0"
    assert len(doc["meshes"]) == len(doc["meshes"][0]["primitives"]) == 1
    p = doc["meshes"][0]["primitives"][0]
    assert p.get("mode", 4) == 4

    def read(idx, kind, components):
        a = doc["accessors"][idx]
        b = doc["bufferViews"][a["bufferView"]]
        assert a["type"] == kind and "byteStride" not in b and b["buffer"] == 0
        dtype = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        off = 28 + count + a.get("byteOffset", 0) + b.get("byteOffset", 0)
        return np.frombuffer(blob, dtype=dtype, count=a["count"]*components, offset=off).reshape(-1, 3)
    xyz = read(p["attributes"]["POSITION"], "VEC3", 3).astype(float)*1000
    f = read(p["indices"], "SCALAR", 1).astype(int)
    assert np.isfinite(xyz).all() and f.min() >= 0 and f.max() < len(xyz)
    return xyz, f


def connected_patch(xyz, f, repeats, axis, sign, rings=5):
    # Rotate the chart to look along a signed local axis without flipping the winding.
    pos = xyz[:, [(axis+1) % 3, (axis+2) % 3, axis]] * np.array([sign, 1, sign])
    root = int(np.argmax(pos[:, 2]))
    corners = np.zeros(len(pos), bool)
    corners[root] = True
    for _ in range(rings):
        touched = np.flatnonzero(corners[f].any(axis=1))
        corners[f[touched].ravel()] = True
    ids, inverse = np.unique(f[touched].ravel(), return_inverse=True)
    patch = inverse.reshape(-1, 3)
    co = pos[ids]-pos[root]
    # Freeze open edges, seam copies and one complete exterior ring. No reindex weld.
    count = Counter(tuple(sorted((int(a), int(b)))) for tri in patch
                    for a, b in zip(tri, np.roll(tri, 1)))
    boundary = {i for edge, n in count.items() if n == 1 for i in edge}
    if not boundary:
        raise ValueError("no boundary")
    free = np.array([k not in boundary and not repeats[i] for k, i in enumerate(ids)])
    if not free[np.searchsorted(ids, root)]:
        raise ValueError("extreme on seam or open boundary")
    ch = Chart(co[:, :2], patch, free)
    # This is local per-material geometry. No first-layer claim in the complete scene.
    return ch, co[:, 2], ids, touched


def stress(xyz, f, repeats, axis, sign):
    ch, old, ids, touched = connected_patch(xyz, f, repeats, axis, sign)
    d = np.linalg.norm(ch.xy, axis=1)
    radius = float(np.percentile(d, 68))
    # One synthetic depression with a small opposite perimeter on the measured shape.
    raw = np.minimum(.28, .17*radius)*np.maximum(0., 1.-(d/radius)**2)**2
    mask = (raw > .009) & ch.free
    # All vertices outside this analytic motion mask are fixed, regardless of sign.
    r = np.where(mask, raw, -.0075)
    ch = Chart(ch.xy, ch.faces, mask)
    if not mask.any():
        raise ValueError("no interior")
    z = old-r
    q = bounds(ch, [r])
    b0 = maximize(ch, separated(vertices(ch, q, 1)), strict=False)
    b1 = solve(ch, [r], direction=1)
    caps = directional_caps(ch, q, 1, 0.)
    b2 = line(ch, z, caps)
    b3 = line(ch, z, directional_caps(ch, q, 1, .002))
    v = np.column_stack((ch.xy, old))[ch.faces]
    area = np.linalg.norm(np.cross(v[:, 1]-v[:, 0], v[:, 2]-v[:, 0]), axis=1)*.5
    results = {}
    for key, b in (("vertex", b0), ("strict", b1), ("strict_ray", b2), ("slack_002_ray", b3)):
        if key in ("vertex", "strict"):
            check_limits(ch, b)
        g = audit.score(ch.faces, area, r, b)
        observed = audit.path_check(ch, z, b)
        gap, harm = witness(ch, q, b)
        assert abs(g["harm_mm"]-harm) < 1e-9 and abs(g["outside_mm"]-gap) < 1e-9
        if key != "vertex":
            assert max(gap, harm) < (1e-9 if key != "slack_002_ray" else .002+1e-9)
        assert observed["added_deg"] < 8.+1e-7 and observed["fixed_moves"] == 0
        assert observed["peak_mm"] <= ch.peak+1e-9 and observed["total_mm"] <= ch.total+1e-9
        ok, n = rational_path(ch.xy, ch.faces, z, z+b)
        results[key] = dict(**g, **observed, path_verified=ok, edge_pairs=n)
    return dict(status="read", vertices=len(ch.xy), faces=len(ch.faces),
                index_hash=hashlib.sha256(touched.astype("<i8").tobytes()).hexdigest(),
                area=float(area.sum()), radius=radius, affected=int(mask.sum()),
                strict_gain_choice="strict" if results["strict"]["mae_gain_mm"]
                >= results["strict_ray"]["mae_gain_mm"] else "strict_ray", results=results)


def run(folder):
    report = {}
    for spec in json.loads((HERE/"sources.json").read_bytes()):
        name = spec["name"]
        xyz, f = geometry(folder/(name+".glb"), spec)
        _, group, sizes = np.unique(xyz, axis=0, return_inverse=True, return_counts=True)
        repeats = sizes[group.reshape(-1)] > 1
        rows = {}
        for axis in range(3):
            for sign in (1, -1):
                key = ("+" if sign > 0 else "-")+"XYZ"[axis]
                try:
                    rows[key] = stress(xyz, f, repeats, axis, sign)
                except ValueError as exc:
                    rows[key] = dict(status="rejected", reason=str(exc))
        report[name] = dict(vertices=len(xyz), faces=len(f), repeated=int(repeats.sum()), axes=rows)
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2, allow_nan=False))
