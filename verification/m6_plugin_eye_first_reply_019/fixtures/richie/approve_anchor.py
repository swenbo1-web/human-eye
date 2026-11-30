"""Check an alternative physical cheek anchor on the unchanged approved Richie only."""

from collections import Counter
import json
from pathlib import Path
import sys

import bpy

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from native_richie import audited_arrays, pin, rays

sys.path.insert(0,str(HERE.parents[2]/"m6_plugin_fengchi_native_refine_016"))
from native016 import components

root=Path(sys.argv[sys.argv.index("--")+1]).resolve()
truth=json.loads((root/"private"/"TRUTH_002.json").read_bytes())
ref_pin=truth["output_geometry"]["reference"]
assert ref_pin==pin(bpy.data.filepath)
ref_receipt=json.loads(Path(truth["processes"]["reference"]["readback"]["path"]).read_bytes())["result"]
shot=ref_receipt["views"]["front"]
x,y=shot["center"]
scene=bpy.context.scene
cam=scene.objects["View 01"]
assert cam.name==scene.camera.name
subject=scene.objects["Subject"]
arr=audited_arrays(subject)
groups=components(arr["triangles"],len(arr["world"]))
counts=Counter(groups)
samples=rays(scene,cam,shot["pixels"],arr)
public_points=[[x+dx,y+dy] for dy in (52,54,58,60,62) for dx in (0,8,-8,16,-16,21,-21)]
anchor_rows=rays(scene,cam,public_points,arr)
dominant_patch=Counter(groups[w["source_triangle"]] for w in samples if w["status"]=="first_visible_subject")
patch_id=dominant_patch.most_common(1)[0][0]
c=next(w for w in anchor_rows if w["status"]=="first_visible_subject"
       and min(w["barycentric"])>=.065 and w["normal_facing"]>=.45 and groups[w["source_triangle"]]==patch_id)
a=dict(pixel=c["pixel"],reference={k:c[k] for k in ("source_triangle","source_polygon","source_vertices",
          "source_corner_loops","point_world","barycentric")})
out=root/"private"/"APPROVED_ANCHOR_001.json"
with out.open("x",encoding="utf8") as fp:
    json.dump(dict(reference=ref_pin,anchor=a,reference_camera=shot["camera"],evidence=c,approved_front=shot["png"],
                   main_groups=counts.most_common(10),patch_counts=dominant_patch.most_common(10),
                   registered_anchor_selection=public_points),fp,indent=2,default=lambda a: int(a))
print(a)
