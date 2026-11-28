"""Trace the original loop triangles into a private C1-only source re-encode."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

import bpy

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("retained_native_fixture", HERE / "native.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def mesh_encoding():
    return {
        obj.name: {
            "vertices": len(obj.data.vertices), "polygons": len(obj.data.polygons), "loops": len(obj.data.loops),
            "polygon_loop_counts": sorted(set(poly.loop_total for poly in obj.data.polygons)),
            "polygons_by_native_vertex_row": [list(poly.vertices) for poly in obj.data.polygons],
        }
        for obj in sorted(bpy.context.scene.objects, key=lambda row: row.name) if obj.type == "MESH"
    }


def write(path, payload):
    with path.open("x", encoding="utf8") as out:
        json.dump(payload, out, indent=2, allow_nan=False)
        out.write("\n")


def triangulate(plan, root):
    fixture.open_source(plan["old_c1_asset"]["path"])
    original = mesh_encoding()
    write(root / "ENCODING_BEFORE.json", original)
    for obj in bpy.context.scene.objects:
        mesh = obj.data
        if (obj.type != "MESH" or obj.modifiers or obj.parent or mesh.users != 1 or mesh.materials
                or mesh.shape_keys or mesh.color_attributes or mesh.uv_layers or obj.keys()):
            raise ValueError("C1-only safe geometric surface does not match the simple frozen source")
        if original[obj.name]["polygon_loop_counts"] != [4]:
            raise ValueError("unexpected polygon type in original C1")
        mesh.calc_loop_triangles()
        vertices = [tuple(row.co) for row in mesh.vertices]
        triangles = [tuple(row.vertices) for row in mesh.loop_triangles]
        mesh.clear_geometry()
        mesh.from_pydata(vertices, [], triangles)
        mesh.update()
    fixture.save_scene(root / "assets/C1.blend")


def prove_native(plan, root):
    new = root / "assets/C1.blend"
    fixture.readback(new, root / "native/C1.json")
    write(root / "ENCODING_AFTER.json", mesh_encoding())
    compatible = {}
    for tag, frozen in {"C1": str(new), **{k:v["path"] for k,v in plan["other_assets"].items()}}.items():
        fixture.open_source(frozen)
        good = {}
        for obj in bpy.context.scene.objects:
            if obj.type != "MESH" or obj.modifiers:
                raise ValueError("fixture lacks plain native triangle geometry")
            data = obj.data
            counts = sorted(set(poly.loop_total for poly in data.polygons))
            if len(data.vertices) < 3 or len(data.polygons) == 0 or counts != [3] or len(data.loops) != 3 * len(data.polygons):
                raise ValueError(f"049 native triangle shape mismatch {tag} {obj.name}")
            good[obj.name] = {"vertices": len(data.vertices), "polygons": len(data.polygons),
                              "loops": len(data.loops), "polygon_loop_counts": counts}
        compatible[tag] = good
    write(root / "NATIVE_TRIANGLE_FORMAL_SOURCES.json", compatible)


if __name__ == "__main__":
    stage, path = sys.argv[sys.argv.index("--") + 1:]
    ref = Path(path).resolve(strict=True)
    workload = json.loads(ref.read_bytes())
    if stage == "generate":
        triangulate(workload, ref.parent)
    elif stage == "reopen":
        prove_native(workload, ref.parent)
    else:
        raise ValueError("C1 recovery stage")
