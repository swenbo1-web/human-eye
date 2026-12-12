"""Rejoin 101 service photos to independent native data by restored texels and actual pixels."""
import argparse
from hashlib import sha256
from time import perf_counter
import numpy as np

from oracle101 import app, cold, arithmetic, B, ROOT, PREV, FIX, pin, read, exact, rgb, region, save

VIEWS = ("front","oblique")
PHASES = (("source","off"), ("candidate","on"), ("registered_reference","registered_reference"))


def assessments(scope):
    if scope == "engineering":
        for trial in sorted((ROOT / scope).glob("*/*/FORECAST.json")):
            yield trial.parent, {"source":pin(trial)}, read(trial)["value"]
    else:
        for path in sorted((ROOT / scope).glob("**/RESULT.json")):
            if not (path.parent / "service_wire").exists():
                continue
            for row in app.responses(path.parent):
                if "surround_reference" in row["body"]:
                    yield path.parent, {key:value for key,value in row.items() if key!="body"}, row["body"]


def exposed_photos(slot, reply):
    reported = reply["surround_reference"]
    names = reported["originals_delivery"]["files"]
    assert len(names) == 6
    photos, files = {}, []
    for view in VIEWS:
        photos[view] = {}
        for state, _ in PHASES:
            image, witness = cold.evidence(names, view + "_" + state, slot)
            photos[view][state] = image
            files.append(witness)
            assert sha256(image.tobytes()).hexdigest() == reported["views"][view]["rgb_sha256"][state]
    return photos, files


def match_native(slot, reply, pictures):
    # No prediction-only candidate is counted as a real Blender trial.
    paths = sorted(FIX.glob("*/OUTPUT/NATIVE.json"))
    paths.append(PREV / "fixture/native_B_half_003/OUTPUT/NATIVE.json")
    native_target = {(x, 1023-y) for q in reply["footprint"]["proposed"]
                     for x,y in [q["texel_top_left"]]}
    for receipt in paths:
        native = read(receipt)
        material = native["physical_restoration"]
        if native_target != set(map(tuple, material["actually_restored_every_authorized_owner"])):
            continue
        if native["case"] != ("texture" if slot.is_relative_to(ROOT / "consumer") else slot.name):
            continue
        package = native["original_photographs"]
        if not all(np.array_equal(pictures[view][state], rgb(exact(package[phase][view]["file"])))
                   for view in VIEWS for state, phase in PHASES):
            continue
        assert material["proven_boundary_violation_count"] == 0 and native["on_off_on_pixels_exact"]
        diagnostics = {}
        main = reply["surround_reference"]["selected_photo_role"]
        for key in ("zero_bounces", "base_only"):
            if main not in package[key+"_on"]:
                continue
            a, b = [rgb(exact(package[key+"_"+state][main]["file"])) for state in ("off","on")]
            mask = cold.masks(a.shape[:2], reply["selection"]["box"], True)["outside_box"]
            diagnostics[key] = int(np.count_nonzero(np.any(a!=b, axis=2) & mask))
        return {"cold_replay_pixels_match":pin(receipt), "diagnostic_pixels_outside":diagnostics,
                "common_physical_texels":len(native_target)}
    return {"cold_replay_pixels_match":None, "reason":"No identical restored texel set and registered two-camera render"}


def check(scope, code):
    results = []
    cache = {}
    for slot, evidence, body in assessments(scope):
        report = body["surround_reference"]
        row = {"scope":scope, "slot":str(slot.relative_to(ROOT)), "evidence":evidence,
               "status":report["status"], "explicit_strict_or_already_locked":body.get("strict_photo_constraint")}
        results.append(row)
        if report["status"] != "measured":
            row["reason"] = report.get("reason")
            continue
        assert body["writes"] == 0
        main = report["selected_photo_role"]
        photos, files = exposed_photos(slot, body)
        material = report["material"]
        assert not material["live_material_writes"]
        key = (tuple(x["sha256"] for x in files), str(body["footprint"]["proposed"]),
               str(sorted(body["selection"]["box"].items())), main, material["proposed_texels"])
        if key not in cache:
            stats = {}
            for view, materials in photos.items():
                v = [materials[state] for state, _ in PHASES]
                masks = cold.masks(v[0].shape[:2], body["selection"]["box"], main==view)
                stats[view] = {name:{"pixels" if k=="region_pixels" else k:q for k,q in region(*v,m)[0].items()}
                               for name,m in masks.items()}
            cache[key] = stats, match_native(slot, body, photos)
        stats, replay = cache[key]
        for view, readings in stats.items():
            assert readings == report["views"][view]["regions"]
        choice = code.protection_options(report, main)
        selection = body.get("protection_choice", {})
        if selection.get("conditions"):
            assert choice == selection["conditions"]
            assert selection["original_lighting_outside_box"] == stats[main]["outside_box"]
            assert selection["both_whole_views"] == {view:stats[view]["whole"] for view in VIEWS}
        row.update({"native":replay,"camera":main,"box":body["selection"]["box"],
                    "wire_photos":files,"actual_material":material,"signed_pixels":stats,
                    "predicted_effect_not_permission":choice,
                    "assessment_choice":selection.get("selected"),"delivery_method":"ordinary service"})
    assert results
    return results


def cold_evidence():
    results = []
    for src in sorted(FIX.glob("*/COLD_CHECK.json")):
        row = read(src)
        native = read(exact(row["cold_geometry_and_pixel_proof"]))
        worker = read(exact(row["renderer_lifecycle"]))
        state = native["physical_restoration"]
        proof = state["all_native_except_permitted_material_assignments"]
        assert all(proof.values()) and state["old_shape_keys_exact"]
        assert state["non_target_objects_and_other_channels_exact"] and state["packed_seed_closest_clip_unchanged"]
        assert not state["proven_boundary_violation_count"]
        assert worker["reaped"] and worker["background_profile_removed"] and not worker["exit_code"]
        assert cold.stamp(row["active_or_saved_file"]) == cold.stamp(native["actual_readback_source"])
        exact(row["actual_ordinary_result"])
        main = native["selected_view"]
        outside = row["camera_readback"][main]["cold_recomputed_deviations"]["outside_box"]["readback"]
        results.append({"cold":pin(src), "role":row["ordinary_role"], "reopened":row["active_or_saved_file"],
                        "actual_box":read(exact(native["readback_job"]))["box"],
                        "outside":outside, "native_changed":row["native_changed"], "native_preserved":proof,
                        "protected_faces":state["protected_native_face_count"],
                        "diagnostic_outside":row["zero_bounce_and_base_only_outside"],
                        "process_wall_s":worker["wall_s"],"scoring_wall_s":row["independent_image_score_wall_s"]})
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("scope", choices=("consumer","engineering"))
    cli.add_argument("round")
    cli.add_argument("--revision", default=B)
    args = cli.parse_args()
    start = perf_counter()
    code, product = arithmetic.candidate(args.revision)
    rows = check(args.scope, code)
    target = FIX / ("LINKED_" + args.scope + "_" + args.round + ".json")
    save(target, {"product":product, "source":"Service evidence only. Model receipt and explicit action scored separately.",
                  "assessments":rows, "cold_readbacks":cold_evidence(), "wall_s":perf_counter()-start})
    print(pin(target),len(rows),sum(bool(q.get("native",{}).get("cold_replay_pixels_match")) for q in rows))
