"""Cold Blender read, toggle both ordinary 074 geometry deliveries and the model-selected file."""
import hashlib
import json
from pathlib import Path

import bpy
import numpy as np


HERE = Path(__file__).resolve().parent
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074")
LAST = RUN.parent / "M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073"
SCENE = LAST / "geometry/fixture_001/public/CURRENT.json"
SCORER = LAST / "geometry/fixture_001/private_score/SCORE_ONLY.npz"


def file_sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def coords(obj):
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    local = np.empty(len(mesh.vertices)*3, dtype=np.float32)
    mesh.vertices.foreach_get("co", local)
    matrix = np.asarray(obj.matrix_world, dtype=float)
    return (local.reshape(-1, 3).astype(float) @ matrix[:3,:3].T + matrix[:3,3]) * 1000


def angles(points, faces, pairs):
    tri = points[faces]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    a, b = cross[pairs].transpose(1, 0, 2)
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), (a*b).sum(axis=1)))


def assess(before, after, faces, target, damaged, off_mark, allowed, axis, center):
    delta = after - before
    moved = np.any(delta != 0, axis=1)
    directed_depth = (target-after) @ axis
    off = faces[damaged[faces].any(axis=1) & off_mark[faces].all(axis=1)]
    t = target[off]
    areas = np.linalg.norm(np.cross(t[:,1]-t[:,0], t[:,2]-t[:,0]), axis=1) / 2
    values = directed_depth[off]
    squared = (np.sum(values,axis=1)**2 + np.sum(values**2, axis=1))/12
    face_edges = np.sort(faces[:, [[0,1], [1,2], [2,0]]], axis=2)
    touched = {tuple(e) for e in face_edges[moved[faces].any(axis=1)].reshape(-1,2)}
    owners = {e: [] for e in touched}
    for i, three in enumerate(face_edges):
        for edge in three:
            rows = owners.get(tuple(edge))
            if rows is not None:
                rows.append(i)
    assert all(len(spec) == 2 for spec in owners.values())
    pairs = np.asarray(list(owners.values()), dtype=int)
    increases = angles(after,faces,pairs) - angles(before,faces,pairs)
    magnitude = np.linalg.norm(delta,axis=1)
    center_sites = np.argsort(np.linalg.norm(target-center,axis=1),kind="stable")[:4]
    return {"material_points": len(after), "native_faces": len(faces),
            "total_mm": float(magnitude.sum()), "peak_mm": float(magnitude.max()),
            "center_residual_mm": float(directed_depth[center_sites].mean()),
            "unmarked_faces": len(off), "unmarked_rms_mm": float(np.sqrt(np.average(squared,weights=areas))),
            "shared_edges_tested": len(owners), "over_8_deg_new": int((increases>8).sum()),
            "largest_increase_deg": float(increases.max()), "outside_moves": int(np.sum(moved & ~allowed)),
            "healthy_above_repeat": int(np.sum((magnitude>.003) & ~damaged)),
            "healthy_peak_mm": float(magnitude[~damaged].max())}


def main():
    original = json.loads(SCENE.read_bytes())
    with np.load(SCORER) as z:
        target, faces = z["healthy_world"]*1000, z["faces"]
        damaged, off_mark, allowed = z["nominal_inward_mm"]>0, z["unmarked"], z["permitted"]
        center = z["center_world_m"]*1000
    bpy.ops.wm.open_mainfile(filepath=original["asset"]["path"], load_ui=False, use_scripts=False)
    before = coords(bpy.data.objects[original["object_name"]])
    with np.load(LAST / "geometry/current_native_001/NATIVE.npz") as record:
        assert np.array_equal(before,record["world_mm"]) and np.array_equal(faces,record["faces"])
    old_run = LAST / "ordinary_geometry/live_001/smile/local_geometry"
    axis = np.asarray(json.loads((old_run/"BIND.json").read_bytes())["value"]["outward_world"])
    with np.load(old_run/"ACTUAL_NATIVE_PREVIEW.npz") as old:
        scores = {"073_reverted_stroke": assess(before,old["world_mm"],faces,target,damaged,off_mark,allowed,axis,center)}
    basic = RUN / "ordinary_geometry/live_004/smile"
    sources = {"ordinary_equal_sum": (basic/"continuous_total", "continuous_total"),
               "ordinary_equal_peak": (basic/"continuous_peak", "continuous_peak"),
               "model_selected": (RUN/"consumer/geometry/app_formal_001/s01", "continuous_total")}
    for key, (source, column) in sources.items():
        path, = (source/"delivery").glob("*.blend")
        stamp = file_sha(path)
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
        obj = bpy.data.objects[original["object_name"]]
        key_block = obj.data.shape_keys.key_blocks["Human Eye · Local Lift"]
        assert key_block.value == 1.
        after = coords(obj)
        with np.load(basic/column/"ACTUAL_NATIVE_PREVIEW.npz") as preview:
            assert np.array_equal(after,preview["world_mm"]) and np.array_equal(faces,preview["faces"])
        key_block.value = 0.
        bpy.context.view_layer.update()
        assert np.array_equal(coords(obj),before)
        key_block.value = 1.
        bpy.context.view_layer.update()
        assert np.array_equal(coords(obj),after) and file_sha(path)==stamp
        scores[key] = assess(before,after,faces,target,damaged,off_mark,allowed,axis,center)
        scores[key].update(file=str(path), file_sha256=stamp, original_and_restore_bit_exact=True)
    for key,expected in (("073_reverted_stroke",5), ("ordinary_equal_sum",0), ("ordinary_equal_peak",0), ("model_selected",0)):
        assert scores[key]["over_8_deg_new"] == expected and scores[key]["outside_moves"] == 0
    for key, name in [("ordinary_equal_sum","actual_B_total"), ("ordinary_equal_peak","actual_B_peak")]:
        sealed = json.loads((RUN/"verify"/name/"SCORE.json").read_bytes())
        assert abs(scores[key]["unmarked_rms_mm"] - sealed["after_unmarked_depth"]["rms_mm"]) < 1e-9
        assert abs(scores[key]["center_residual_mm"] + sealed["center"]["after_mean_signed_mm"]) < 1e-9
    out = {"blender": bpy.app.version_string, "input_sha256": original["asset"]["sha256"], "scores":scores}
    (HERE/"NATIVE_REOPEN.json").write_text(json.dumps(out,indent=2)+"\n", encoding="utf8", newline="\n")
    print("NATIVE_REOPEN_OK",[(name, row["unmarked_rms_mm"]) for name,row in scores.items()])


if __name__ == "__main__":
    main()
