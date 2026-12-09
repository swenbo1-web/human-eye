"""Cold native recomputation of 095. Uses the ordinary replies only after independent pair enumeration."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "m6_posed_garment_contact_095"))
from geometry import contacts
from qualify_source import registered_source, coords

RUN = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095")
READ = RUN / "fixture/release_001/PUBLIC.json"
SOURCES = json.loads(READ.read_bytes())["cases"]
SOURCES["foreground"] = json.loads((RUN / "fixture/foreground_002/PUBLIC.json").read_bytes())["case"]


def digest(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def evaluated(scene, mesh, frame):
    scene.frame_set(int(frame), subframe=float(frame)-int(frame))
    bpy.context.view_layer.update()
    obj = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    obj.data.calc_loop_triangles()
    indices = np.empty(3*len(obj.data.loop_triangles), np.int32)
    obj.data.loop_triangles.foreach_get("vertices", indices)
    return coords(obj), indices.reshape(-1, 3)


def check_witness(points, triangles, w):
    error = 0.
    for side in ("sleeve", "arm"):
        item = w[side]
        ids = triangles[item["polygon"]]
        assert ids.tolist() == item["vertices"]
        weights = np.array(item["barycentric"])
        assert np.min(weights) > 0 and abs(weights.sum()-1) < 2e-12
        estimate = weights @ points[ids]
        error = max(error, np.linalg.norm(estimate-np.array(item["point_world_m"]))*1000)
    proof = w["edge_proof"]
    owner = proof["edge_owner"]
    other = "sleeve" if owner == "arm" else "arm"
    edge = points[triangles[w[owner]["polygon"]]][proof["edge_corner_indices"]]
    face = points[triangles[w[other]["polygon"]]]
    n = np.cross(face[1]-face[0], face[2]-face[0])
    signed = (edge-face[0]) @ n/np.linalg.norm(n) * 1000
    reported = np.array(proof["endpoint_plane_mm"])
    assert signed[0]*signed[1] < 0 and np.max(np.abs(signed-reported)) < 2e-5
    t = signed[0]/(signed[0]-signed[1])
    assert abs(t-proof["edge_parameter"]) < 5e-6
    actual = (1-t)*edge[0]+t*edge[1]
    error = max(error,np.linalg.norm(actual-np.array(proof["target_barycentric"])@face)*1000)
    assert error < 2e-5
    return float(error)


def process(case, reference_sets):
    spec = SOURCES[case]
    source = spec["blend"]
    assert digest(source["path"]) == source["sha256"]
    bpy.ops.wm.open_mainfile(filepath=source["path"])
    scene = bpy.context.scene
    mesh = scene.objects[spec["object_name"]]
    reg = spec["registration"]
    assert digest(reg["path"]) == reg["sha256"]
    with np.load(reg["path"], allow_pickle=False) as data:
        sleeve, arm = data["sleeve_polygons"], data["arm_polygons"]
    if len(sleeve) > 1:
        assert all(np.array_equal(np.sort(a), np.sort(b)) for a, b in zip((sleeve, arm), reference_sets))
    packet = json.loads((RUN / f"engineering/b_003/{case}/ACTUAL_FULL_POSE_CONTACT.json").read_bytes())
    assert not packet["is_error"] and packet["value"]["source"]["source_file_sha256"] == source["sha256"]
    rows = []
    for sample in packet["value"]["samples"]:
        frame = sample["frame"]
        world, tris = evaluated(scene, mesh, frame)
        crossings, gap = contacts(world, tris, sleeve, arm)
        witnesses = [w for w in sample["witnesses"] if w["relation"] == "transverse_crossing"]
        assert sorted((w["sleeve"]["polygon"],w["arm"]["polygon"]) for w in witnesses) == crossings
        assert len(crossings) == sample["crossing_pairs"]
        max_error = max((check_witness(world, tris, w) for w in witnesses), default=0.)
        reported = sample["clearance"]
        if reported["status"] == "above_near_threshold":
            assert gap > reported["strictly_greater_than_mm"]
        else:
            assert abs(gap - reported["distance_mm"]) < 1e-8
        assert sample["boundary_touch_pairs"] == int(case == "touch")
        front = []
        if case == "foreground" and witnesses:
            cam = np.array(spec["views"]["front"]["world_camera"])
            for w in witnesses:
                target = np.array(w["sleeve"]["point_world_m"])
                axis = cam[:3,2]
                start = target + axis * ((cam[:3,3]-target)@axis)
                hit, loc, _, face, obj, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(start),Vector(-axis))
                assert hit and obj.name == "Foreground"
                front.append(dict(polygon=face, leading_mm=float((np.array(loc)-target)@axis*1000)))
        rows.append(dict(frame=frame,crossings=crossings,minimum_mm=gap,checked_witness_max_error_mm=max_error,
                         boundary_contacts=sample["boundary_touch_pairs"],actual_front_hits=front))
    assert digest(source["path"]) == source["sha256"]
    return dict(source=source, rows=rows)


if __name__ == "__main__":
    *_, sleeve, arm, provenance, _ = registered_source()
    results = {case:process(case,(sleeve,arm)) for case in ("original","midpose","touch","gap","foreground")}
    assert sum(len(v["rows"]) for v in results.values()) == 23
    assert len(results["foreground"]["rows"][1]["actual_front_hits"]) == 7
    (HERE/"COLD.json").write_text(json.dumps(results, indent=2)+"\n",encoding="utf-8",newline="\n")
