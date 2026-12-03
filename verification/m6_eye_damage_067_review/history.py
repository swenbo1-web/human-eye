"""Compare the measured V21 patch with real project revisions that might supply a reference."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np


HERE = Path(__file__).resolve().parent
BASE = Path("D:/HumanEye/runs")
OLD = BASE / "M6-PLUGIN-DENT-REPAIR-022/fixture_wind"
ASSETS = Path("D:/codex data/2026-09-22/fps-blender-models")
RUN = BASE / "M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067"
SOURCE = {"bench_v21": OLD / "before.blend", "project_v21": ASSETS / "outputs/character_orbit_seam_v21.blend",
          "user_stretch_recovery":ASSETS / "work/user_stretch_20260930_recovery.blend",
          "refined_v22":ASSETS / "outputs/character_orbit_refined_v22.blend",
          "symmetry_v23":ASSETS / "outputs/character_orbit_symmetry_v23.blend",
          "skin_repair_file":ASSETS / "outputs/character_v21_eye_skin_repair.blend",
          "skin_repair_previous_save":ASSETS / "outputs/character_v21_eye_skin_repair.blend1",
          "rig_source_snapshot":ASSETS / "work/fengchi_rig/source_snapshot.blend",
          "september23_snapshot":ASSETS / "work/scene_before_resume_20260923_211851.blend"}


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def angle_between(a, b):
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b)),a @ b)))


def probe(stage, reference, reg, result):
    same = all(np.array_equal(stage[k],reference[k]) for k in ("starts","ends","corners"))
    result["same_ordered_native_polygons_and_loops"] = same
    if not same or len(stage["xyz"]) != len(reference["xyz"]):
        return
    matrix = reference["matrix"]
    delta = (stage["xyz"].astype(float)-reference["xyz"]) @ matrix[:3,:3].T * float(reg["units_m"])*1000
    moved = np.any(delta != 0,axis=1)
    result["same_object_matrix"] = bool(np.array_equal(matrix,stage["matrix"]))
    result["same_polygon_material_slot_indices"] = bool(np.array_equal(stage["slots"],reference["slots"]))
    result["same_evaluated_corner_normals"] = bool(np.array_equal(stage["normal"],reference["normal"]))
    eligible = np.isin(np.arange(len(moved)),reg["transition_vertices"])
    result.update(all_moved=int(moved.sum()), in_022_transition_moved=int(moved[eligible].sum()),
                  hard_region_moved={k:int(moved[v].sum()) for k,v in reg["hard_regions"].items()})
    unique = np.flatnonzero(moved & eligible)
    result["largest_already_registered_point_offset_mm"] = float(np.linalg.norm(delta[unique],axis=1).max(initial=0))
    records = read(RUN / "vision/private_score/ACTUAL_067.json")["cases"]["s01"]["independent_actual_model_points"]
    nominated = list(records.values())[0][0]["actual_native_source"]
    result["material_points"] = {}
    for key, ix, weights in (("original_50570",reg["source_triangle"],reg["barycentric"]),
                             ("model_first_49682",nominated["native_triangle"],nominated["barycentric"])):
        vertices = reference["triangle"][ix]
        loops = reference["triangle_loops"][ix]
        poly = reference["polygon"][ix]
        same_face = ((stage["triangle"] == vertices).all(axis=1)) & (stage["polygon"] == poly)
        d = np.asarray(weights) @ delta[vertices]
        before, after = (np.asarray(weights) @ row["normal"][loops].astype(float) for row in (reference,stage))
        a,b = (row["xyz"][vertices].astype(float) for row in (reference,stage))
        geom_a,geom_b = (np.cross(x[1]-x[0],x[2]-x[0]) for x in (a,b))
        one_ring = reference["triangle"][np.isin(reference["triangle"],vertices).any(axis=1)]
        result["material_points"][key] = {"same_ordered_triangle_in_polygon":bool(same_face.sum()==1),
              "base_polygon":int(poly),"barycentric_displacement_world_mm_in_v21_axes":d.tolist(),
              "displacement_front_mm":float(d @ np.asarray(reg["view_direction_outward"])),
              "triangle_corners_moved":int(moved[vertices].sum()),
              "one_ring_moved_vertices":int(moved[np.unique(one_ring)].sum()),
              "triangle_geometric_normal_change_deg":angle_between(geom_a,geom_b),
              "local_interpolated_shading_normal_change_deg":angle_between(before,after)}


def main():
    reg = read(OLD / "REGISTRATION.json")
    results = {}
    with tempfile.TemporaryDirectory(prefix="m6-donor-") as tmp:
        folder = Path(tmp)
        for key,p in SOURCE.items():
            copy = folder / "read.blend"
            output = folder / f"{key}.npz"
            before = digest(p)
            shutil.copyfile(p,copy)
            assert digest(copy)==before
            args = ["D:/Tools/blender5.2/blender.exe","-b","--factory-startup","--disable-autoexec",str(copy),
                    "--python-exit-code","1","--python",str(HERE/"read_history.py"),"--",str(output)]
            proc = subprocess.run(args,cwd=tmp,check=True,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW,
                                  env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","BLENDER_USER_RESOURCES":tmp})
            result, = [json.loads(s.split(b"=",1)[1]) for s in proc.stdout.splitlines() if s.startswith(b"M6_067_HISTORY=")]
            assert digest(p)==digest(copy)==before
            result.update(file=str(p),file_sha256=before,exit=proc.returncode)
            results[key]=result
            if not result["qualified_object"]:
                continue
            with np.load(output) as stage,np.load(folder/"bench_v21.npz") as ref:
                if key=="bench_v21":
                    with np.load(RUN/"independent/score_001/wind_base/NATIVE.npz") as check:
                        assert np.array_equal(ref["triangle"],check["faces"]) and np.array_equal(ref["xyz"],check["points"])
                probe(stage,ref,reg,result)
    return results


if __name__=="__main__":
    print(json.dumps(main(),indent=2,allow_nan=False))
