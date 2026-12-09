"""Cold read the control poses and verify the ordinary near gap's tied witnesses."""
from fractions import Fraction
from pathlib import Path
import json
import sys
import time
import os

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage096 import pin, save, mesh_rows, arrays


def dot(a, b):
    return sum(x*y for x, y in zip(a,b,strict=True))


def subtract(a, b):
    return [x-y for x,y in zip(a,b,strict=True)]


def cross(a, b):
    return [a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3] for i in range(3)]


def project_gap(point, tri):
    a, b, c = tri
    edge1, edge2 = subtract(b, a), subtract(c, a)
    normal = cross(edge1, edge2)
    offset = dot(subtract(point, a), normal)
    squared = dot(normal, normal)
    on_face = [p - n * offset / squared for p, n in zip(point, normal, strict=True)]
    v = subtract(on_face, a)
    aa, ab, bb = dot(edge1, edge1), dot(edge1, edge2), dot(edge2, edge2)
    av, bv = dot(edge1, v), dot(edge2, v)
    second = (bb * av - ab * bv) / (aa * bb - ab * ab)
    third = (aa * bv - ab * av) / (aa * bb - ab * ab)
    bary = [1 - second - third, second, third]
    assert min(bary) > 0
    return offset ** 2 / squared, bary, on_face


def open_control(entry, frame):
    begin = time.perf_counter()
    path = Path(entry["blend"]["path"])
    assert pin(path) == entry["blend"]
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {"FINISHED"}
    scene = bpy.context.scene
    actual = float(scene.frame_current_final)
    assert actual == frame
    actor = scene.objects[entry["objects"]["sleeve"]].evaluated_get(bpy.context.evaluated_depsgraph_get())
    local, affine = arrays(actor)
    topo, _ = mesh_rows(actor.data)
    row = {"asset": pin(path), "native_frame": actual, "evaluated_vertex_count": len(local),
           "native_triangles": len(topo), "wall_s": time.perf_counter() - begin}
    return row, local, [[Fraction(float(value)) for value in values] for values in affine[:3]], topo


def verify(manifest, raw):
    cases = json.loads(manifest.read_bytes())["cases"]
    b = raw / "engineering/b_near_001/near/NEAR_CURRENT.json"
    rpc = json.loads(b.read_bytes())["value"]
    witness = rpc["samples"][0]["witnesses"][0]
    authored, local, matrix, tris = open_control(cases["near"], 49.34375)
    survey = json.loads((raw / "fixture/QUALIFY_001.json").read_bytes())["near"]["observations"]
    x = int(survey["minimum_sleeve_triangle"])
    y = int(witness["sleeve"]["triangle"])
    z = int(witness["arm"]["triangle"])
    assert z == survey["minimum_arm_triangle"]
    reported_vertex = witness["sleeve"]["vertices"][witness["sleeve"]["barycentric"].index(1.)]
    common_vertices = sorted(set(map(int, tris[x])) & set(map(int, tris[y])))
    assert reported_vertex in common_vertices

    def exact_world(i):
        vector = [Fraction(float(value)) for value in local[i]] + [Fraction(1)]
        return [dot(row, vector) for row in matrix]

    actual_squared, actual_bary, actual_arm = project_gap(exact_world(reported_vertex),
                                                        [exact_world(i) for i in tris[z]])
    expected_exact = Fraction(rpc["samples"][0]["clearance"]["squared_distance_m2_exact"])
    assert actual_squared == expected_exact
    reverse, *_ = open_control(cases["reverse_near"], 49.65625)
    original, *_ = open_control(cases["midpose"], cases["midpose"]["initial_frame"])
    return {"near": authored, "reverse_near": reverse, "original_midpose": original,
            "tie": {"independent_sleeve_tri": x, "ordinary_sleeve_tri": y, "arm_tri": z,
                    "common_vertices": common_vertices, "witness_shared_vertex": reported_vertex,
                    "squared_metres_exact": str(actual_squared), "arm_barycentric": [str(v) for v in actual_bary],
                    "arm_world_m": list(map(float, actual_arm)), "ordinary_rpc": pin(b),
                    "conclusion": "Both source sleeve triangles contain the same native closest vertex. Exact independent fractional distance to the arm triangle equals the ordinary receipt."},
            "pid": os.getpid(), "blender_version": bpy.app.version_string}


if __name__ == "__main__":
    manifest, raw, output = [Path(item) for item in sys.argv[sys.argv.index("--") + 1:]]
    save(output, verify(manifest, raw))
