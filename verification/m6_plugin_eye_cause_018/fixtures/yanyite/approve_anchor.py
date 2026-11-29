"""Qualify a public cheek anchor from the approved reference and its native first hits."""

from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_yanyite import audited_arrays, mesh_body, native_rays

START = sys.argv.index("--")
root = Path(sys.argv[START + 1]).resolve()
out = root / "private" / "APPROVED_CHEEK_NATIVE.json"
published = json.loads((root / "public" / "PUBLIC.json").read_bytes())["slots"][0]
normal = published["reference"]
source = Path(bpy.data.filepath)
assert source.resolve() == Path(normal["path"]).resolve()
assert sha256(source.read_bytes()).hexdigest() == normal["sha256"]
scene = bpy.context.scene
assert scene.camera.name == published["camera"]["name"]

obj = mesh_body()
arrays = audited_arrays(obj)
# All these pixels fall on the visible lower cheek in the approved image.
pixels = [[440, 410], [439, 410], [440, 411], [441, 411]]
rays = native_rays(scene, scene.camera, arrays, pixels)
chosen = next(row for row in rays if row["status"] == "visible_same_native_character"
              and min(row["barycentrics"]) >= 0.05 and row["geometry_normal"][0] >= .65)
triangle = chosen["triangle"]
tri_vertices = arrays["triangles"]
by_vertex = defaultdict(set)
for i, vs in enumerate(tri_vertices):
    for v in vs:
        by_vertex[v].add(i)
seen = {triangle}
queue = [triangle]
for i in queue:
    for v in tri_vertices[i]:
        new = by_vertex[v] - seen
        seen.update(new)
        queue.extend(new)
expected = dict(source_triangle=triangle, source_polygon=chosen["polygon"],
                source_vertices=chosen["vertices"], source_corner_loops=arrays["triangle_loops"][triangle].tolist(),
                barycentric=chosen["barycentrics"], point_world=chosen["point_world"])
with out.open("x", encoding="utf-8", newline="\n") as fh:
    json.dump(dict(anchor=dict(pixel=chosen["pixel"], reference=expected),
                   subject_name=obj.name, approved_reference=normal,
                   geometry_normal=chosen["geometry_normal"], source_vertices_world=arrays["world"][chosen["vertices"]].tolist(),
                   first_hit=chosen, candidate_rays=rays, reference_vertex_connected_triangles=len(seen),
                   camera=published["camera"], pid=os.getpid()), fh, ensure_ascii=False, indent=2)
    fh.write("\n")
