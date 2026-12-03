"""Trace the model's first Wind box against the actual skin and the registered edit scope."""

from collections import Counter
import hashlib
import json
from pathlib import Path

import bpy
from mathutils import Matrix
import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067")


def load(p):
    return json.loads(p.read_bytes())


def main():
    scene = bpy.context.scene
    job = load(ROOT/"vision/rasters/near_001/s01/JOB.json")
    with Path(bpy.data.filepath).open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==job["sha256"]
    obj = scene.objects[job["object"]]
    if obj.mode!="OBJECT":
        assert bpy.context.view_layer.objects.active==obj
        bpy.ops.object.mode_set(mode="OBJECT")
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    mesh = ev.data
    reg = load(ROOT.parent/"M6-PLUGIN-DENT-REPAIR-022/fixture_wind/REGISTRATION.json")
    permitted = set(reg["transition_vertices"])
    lid = set(reg["hard_regions"]["lower_lid"])
    assert len(mesh.vertices)==28318 and not permitted.intersection(lid)
    classes = {}
    for poly in mesh.polygons:
        corners = set(poly.vertices)
        if mesh.materials[poly.material_index].name not in job["skin_materials"]:
            continue
        if corners & permitted:
            classes[poly.index] = "skin_polygon_with_some_transition_corner"
        elif corners <= lid:
            classes[poly.index] = "skin_polygon_all_corners_in_lid_protection"
        else:
            classes[poly.index] = "other_skin_without_transition_corner"
    rendered = load(ROOT/"vision/rasters/near_001/s01/RENDER.json")
    optics = rendered["views"]["front"]
    matrix = Matrix(optics["matrix"])
    xaxis,yaxis,zaxis = (matrix.to_3x3().col[i].copy() for i in range(3))
    origin = matrix.translation
    direction = -zaxis.normalized()
    scale,size = optics["scale"],job["size"]
    result = load(ROOT/"vision/private_score/ACTUAL_067.json")["cases"]["s01"]
    evidence = result["second"]["matched_native_text"][0]["native_points"][0]
    xy = evidence["front_xy"]
    sight = origin+(xy[0]-.5)*scale*xaxis+(.5-xy[1])*scale*yaxis
    hit,loc,_,face,owner,_ = scene.ray_cast(deps,sight,direction,distance=20)
    assert hit and owner.original==obj and face==evidence["first_front"]["polygon"]
    assert np.linalg.norm(np.asarray(loc)-evidence["source"]["world"])*1000<.002
    mesh.calc_loop_triangles()
    tri = mesh.loop_triangles[evidence["source"]["native_triangle"]]
    corners = list(tri.vertices)
    assert tri.polygon_index==face and set(corners)<=lid and not set(corners).intersection(permitted)
    box = load(ROOT/"vision/private_score/ACTUAL_067.json")["cases"]["s01"]["first"]["boxes"][0]["px"]
    old_skin = np.load(ROOT/"vision/score_skin/fixed_001/s01.npy")
    counts = Counter()
    mismatch = 0
    for y in range(box[1],box[3]):
        row = origin+(0.5-(y+.5)/size)*scale*yaxis
        for x in range(box[0],box[2]):
            start = row+((x+.5)/size-0.5)*scale*xaxis
            hit,_,_,face,owner,_ = scene.ray_cast(deps,start,direction,distance=20)
            group = classes.get(face) if hit and owner.original==obj else None
            mismatch += bool(group is not None)!=bool(old_skin[y,x])
            counts[group or "other_geometric_first_hit_or_background"] += 1
    return {"file_sha256":job["sha256"],"actual_front_png_sha256":rendered["images"]["front"]["sha256"],
            "verified_sample":{"xy":xy,"triangle":tri.index,"vertices":corners,"all_three_in_lid_protection":True,
                               "distance_to_registered_50570_anchor_mm":float(np.linalg.norm(np.asarray(loc)-reg["point_world"])*reg["units_m"]*1000)},
            "pixel_box_left_top_right_bottom":box,
            "pixel_centers_cast":sum(counts.values()),"counts":dict(counts),
            "pixel_skin_identity_disagreements_with_archived_mask":mismatch,
            "classification":"first geometric intersection at pixel center, native polygon corners; possible movement is an upper bound; no defect labels or transparency inference"}


print("M6_SCOPE_PIXELS="+json.dumps(main(),allow_nan=False))
