"""Review the sealed 012 experiment. Needs NumPy, Pillow, and the adjacent 011 review."""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

import numpy as np

from intersections import analytic_control, common_scale, lattice, scan, stable_crossing_tail

previous = Path(__file__).resolve().parent.parent / "m6_plugin_reference_contour_011_review/recompute.py"
spec = importlib.util.spec_from_file_location("contour_images", previous)
images = importlib.util.module_from_spec(spec)
spec.loader.exec_module(images)
read = images.read


def verify_index(root):
    path = root / "RAW_INVENTORY.json"
    entries = read(path)["files"]
    assert len({row["relative"] for row in entries}) == len(entries)
    for row in entries:
        member = root / row["relative"]
        assert member.stat().st_size == row["bytes"] and images.digest(member) == row["sha256"], member
    return {"sha256": images.digest(path), "files": len(entries), "bytes": sum(v["bytes"] for v in entries)}


def original_contact_check(repo, before, preview, changed):
    """Second opinion using the frozen experiment's full extra-contact predicate on one offline endpoint."""
    files = ("verification/m6_refine_001/quality.py", "verification/m6_coupled_probe_001/evaluate.py",
             "human_eye_plugin/surface_geometry.py")
    commit = "43e8a77a67dcb5aee63720835f2931938a67697f"
    for file in files:
        blob = subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{file}"])
        assert blob == (repo/file).read_bytes()
    source = importlib.util.spec_from_file_location("archived_012_contact_predicate", repo/files[0])
    module = importlib.util.module_from_spec(source)
    source.loader.exec_module(module)
    result = module.self_intersection_delta(before["world"], preview, before["triangles"], before["triangles"],
                                            changed, before["polygon_ids"], before["polygon_ids"])
    return {"source_commit": commit, "status":result["status"], "complete":result["after"]["scan_complete"],
            "old_extra_pairs":result["original_extra_pair_count"], "new_state_extra_pairs":result["after_extra_pair_count"],
            "changed_relation_count":len(result["changed_relations"])}


def geometry(root, repo):
    stage = root / "engineering/development/attempt_001"
    scoring = root / "engineering/development/independent_score_001"
    truth = read(Path(read(scoring/"RESULT.json")["truth"]["path"]))
    allowed = np.load(truth["domain"]["path"])["permitted"]
    reference = images.alpha(Path(truth["reference"]["path"]))
    rows = np.asarray(truth["visible_deviation_rows"])
    side, clip = truth["plotting_side_column"], truth["evaluation_clip"]
    target = images.outer_pixels(reference, rows, clip, side)
    normal = next(slot for slot in truth["slots"].values() if not slot["changed"] and not slot["clutter"])
    with np.load(normal["fixture_native"]["path"]) as src:
        healthy = dict(src)
    report, prior_damage = {}, None
    for name, slot in truth["slots"].items():
        case = read(stage/name/"CASE.json")
        info = read(stage/name/"analyze/ANALYSIS.json")
        item = {"action": info["status"], "wall_s": case["complete_ns"]/1e9}
        report[name] = item
        if slot["occlusion"]:
            assert not case.get("after") and not (stage/name/"analyze/result.blend").exists()
            continue
        with np.load(case["before"]["geometry"]["path"]) as src, np.load(case["after"]["geometry"]["path"]) as dst:
            before, after = dict(src), dict(dst)
        for key in ("edges", "loops", "polys", "triangles", "polygon_ids"):
            np.testing.assert_array_equal(before[key], after[key])
        changed = np.flatnonzero((before["local"].view(np.uint32) != after["local"].view(np.uint32)).any(axis=1))
        item.update(moved=len(changed), outside=int((~allowed[changed]).sum()))
        if not slot["changed"]:
            assert not len(changed)
            continue
        image0, image1 = (images.alpha(Path(case[k]["front"]["path"])) for k in ("before", "after"))
        item["render_l1_before_after_px"] = [int(abs(images.outer_pixels(mask, rows, clip, side)-target).sum())
                                              for mask in (image0, image1)]
        direct = images.witness_vertices(before, info["focus"])
        item["source_witnesses"] = len(info["focus"]["witnesses"])
        item["unique_witness_vertices"] = len(direct)
        x0,y0,x1,y1 = info["focus"]["window"]
        points = np.asarray(truth["deviation_points_xy"])
        item["located_rows"] = int(((points[:,0]>=x0)&(points[:,0]<x1)&(points[:,1]>=y0)&(points[:,1]<y1)).sum())
        item["max_move_mm"] = float(np.linalg.norm(after["world"]-before["world"],axis=1).max()*1000)
        if prior_damage is not None:
            pairs, old_before, old_after = prior_damage
            for key in ("local", "world", "triangles", "polygon_ids"):
                np.testing.assert_array_equal(old_before[key], before[key])
                np.testing.assert_array_equal(old_after[key], after[key])
            item["same_geometry_as_first_damaged_case"] = True
        else:
            meshes = (healthy, before, after)
            scale = common_scale([m["world"] for m in meshes])
            scans = [scan(m["world"], m["triangles"], changed, scale) for m in meshes]
            pairs = scans[-1][0]
            assert not scans[0][0] and not scans[1][0]
            report["independent_scans"] = dict(zip(("healthy", "before", "after"), [s[1] for s in scans]))
            moved_faces = np.isin(after["triangles"], changed).any(axis=1)
            counts = [int(moved_faces[i])+int(moved_faces[j]) for i,j in pairs]
            report["crossing_pairs"] = {"pairs": pairs, "one_face_moved": counts.count(1), "both_moved": counts.count(2)}
            assert np.array_equal(before["world"][:,[0,2]], after["world"][:,[0,2]])
            start, end = (lattice(m["world"], scale) for m in (before,after))
            tails = []
            for i, j in pairs:
                ia, ib = after["triangles"][[i,j]]
                t = stable_crossing_tail(start, end, ia, ib)
                if t is not None:
                    tails.append((t, i, j))
            t,i,j = min(tails)
            camera = read(Path(case["before"]["source_metadata"]["path"]))["camera"]
            interpolated = before["world"] + float(t)*(after["world"]-before["world"])
            edge = target + int(side == 1)
            l1 = [float(abs(images.projected_contour(w, before["triangles"], camera, rows, side)-edge).sum())
                  for w in (before["world"], interpolated, after["world"])]
            report["scaled_old_motion_diagnostic"] = {
                "tested_final_crossings": len(pairs), "positive_area_projection_with_tail": len(tails),
                "example_pair": [i,j], "crosses_for_all_scales_strictly_above": str(t),
                "threshold_percent": float(t*100), "projected_l1_at_zero_threshold_one": l1,
                "projected_reduction_at_threshold": 1-l1[1]/l1[0], "new_blender_output": False}
            # One interior diagnostic. Choose the largest 1/8 grid point strictly below this contact.
            # Selection uses only the observed current and preview surfaces, not image scores or private labels.
            sample = ((8*t.numerator-1)//t.denominator)/8
            preview = before["world"] + sample*(after["world"]-before["world"])
            _, discrete_scan = scan(preview, before["triangles"], changed, common_scale([preview]))
            projected = images.projected_contour(preview, before["triangles"], camera, rows, side)
            loss = float(abs(projected-edge).sum())
            report["one_interior_endpoint"] = {
                "scale": sample, "projected_l1_px": loss, "projected_reduction": 1-loss/l1[0],
                "proper_crossing_scan": discrete_scan, "original_contact_check": original_contact_check(repo, before, preview, changed),
                "native_save_or_new_render": False}
            prior_damage = (pairs, before, after)
        source_pairs = read(scoring/f"{name}.json")["geometry"]["contact_proof"]["after"]["intersections"]
        assert sorted(tuple(p["pair"]) for p in source_pairs if p["relation"]=="transverse_crossing") == pairs
    receipts = [read(p) for p in stage.glob("*/*/PROCESS.json")]
    assert all(p["reaped"] and p["exit_code"]==0 for p in receipts)
    report.update(processes_exited=len(receipts), wall_s=read(stage/"RESULT.json")["complete_ns"]/1e9)
    return report


def preflights(root):
    findings = {}
    for run in ("preflight_005", "preflight_006"):
        for arm in ("A", "B"):
            path = root / "runtime"/run/arm
            tx,rx = ([json.loads(line) for line in (path/"app_protocol"/name).read_text("utf-8").splitlines()]
                     for name in ("TX.jsonl","RX.jsonl"))
            listing, = [f for f in tx if f["method"]=="mcpServerStatus/list"]
            reply, = [f for f in rx if f.get("id")==listing["id"]]
            service, = [s for s in reply["result"]["data"] if s["name"]=="current_scene"]
            call, = [f for f in tx if f["method"]=="mcpServer/tool/call"]
            response, = [f for f in rx if f.get("id")==call["id"]]
            actual = read(path/"RESULT.json")
            assert call["params"]["tool"]=="blender_scene" and not response["result"]["isError"]
            visible = json.loads(response["result"]["content"][0]["text"])
            assert visible["camera"]["width"]==1000
            assert read(Path(actual["live_read"]["native_rx"]["path"]))["result"]["executed"]
            assert actual["gui_close"]["process_reaped"] and actual["gui_close"]["released_port"]
            assert not [f for f in tx if f["method"]=="turn/start"]
            findings[run+"_"+arm] = {"tool_count":len(service["tools"]), "read":call["params"]["tool"],
                                     "model_turns":0, "gui_exit":actual["gui_close"]["exit_code"]}
    return findings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("implementation", type=Path)
    args = parser.parse_args()
    analytic_control()
    print(json.dumps({"index":verify_index(args.run), "geometry":geometry(args.run, args.implementation),
                      "client":preflights(args.run)}, indent=2))


if __name__=="__main__":
    main()
