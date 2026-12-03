"""Run the 046 ordinary editable route using only the published fixture inputs."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys
from time import process_time_ns
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_joint_refine_target_027"))
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_ordinary_intent_039"))
import run027 as archive
import run039 as native

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046")
OLD_ROOT = archive.ROOT
BASELINE = "cd05c01ebf05628861e4f1c78097bf121c51d232"
CANDIDATE = "d33de781b20b94ce5464b1418da712696e062cfb"
BASELINE_DIR = ROOT.with_name("M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044") / "candidate/src"
CONTRACT = "914c849262ef1982af905c0d403315fe51fee979:docs/M6_PLUGIN_REFINE_TRANSITION_GUIDE_046_TASK.md"
CONTRACT_BLOB = "407b9093efb5319e3417041e028090e2cd6161f0"
SESSION = "local-refine-046"
FACE_PUBLIC = OLD_ROOT / "intake/face.json"
CORE_KEYS = ("id", "asset", "registration", "visual", "sparse_targets", "target_id")
tool = "human_eye_local_refine"
prior = archive.prior
BASE, REPAIR, SERVICE = archive.BASE, archive.REPAIR, archive.SERVICE
need, read, put, pin, checked, now = archive.need, archive.read, archive.put, archive.pin, archive.checked, archive.now


def select(source_dir):
    archive.ROOT, archive.CONTRACT, archive.SESSION = ROOT, CONTRACT, SESSION
    return archive.select(source_dir).product()


def public_only(row):
    """Select the only fields allowed into production fixture configuration."""
    selected = {name: row[name] for name in CORE_KEYS}
    for name in ("asset", "registration", "visual"):
        path = checked(selected[name])
        need("truth_private" not in {part.lower() for part in path.parts}, "A private fixture reached production")
    bank = selected["sparse_targets"]
    if "guides" not in bank:
        target = checked(bank)
        need("truth_private" not in {part.lower() for part in target.parts}, "A private target reached production")
        bank = read(target)
    guides = [guide for guide in bank["guides"] if guide["target_id"] == selected["target_id"]]
    need(len(guides) == 1 and 1 <= len(guides[0]["points"]) <= 3, "Wrong published sparse marker list")
    paths = ("id", "asset", "registration", "visual", "sparse_targets", "target_id")
    need(tuple(selected) == paths, "Runtime fixture projection changed")
    return selected


def digested_geometry(path):
    with np.load(path, allow_pickle=False) as values:
        return {name: values[name] for name in ("world", "local", "triangles", "matrix")}


def equality(left, right):
    return all(np.array_equal(left[name], right[name]) for name in left)


def product_call(rpc, leaf, tag, op, **args):
    return native.tool(rpc, leaf, tag, tool, {"session_id": SESSION, "op": op, **args})


def accepted(pair, status):
    body, wire = pair
    need(not wire["isError"] and body["status"] == status,
         f"Expected {status}: {body.get('error', body.get('reason', body.get('status')))}")
    return body


def same_draft(body, draft):
    return body.get("preview_ref") == draft["preview_ref"] and body["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"]


def checked_views(rpc, leaf, draft):
    packet = product_call(rpc, leaf, "COMPLETE_VIEW", "view_preview",
                          preview_ref=draft["preview_ref"], view_set="complete")
    accepted(packet, "preview_view")
    views = prior.previous.publication(packet[1], leaf / "photos", draft["preview_ref"])
    need(same_draft(views["body"], draft)
         and views["body"]["base_geometry_sha256"] == draft["base_geometry_sha256"],
         "Ordinary images do not bind the actual reviewed shape")
    need({"target_angle_before", "target_angle_preview", "portrait_before", "portrait_preview"} <= views["images"].keys(),
         "Ordinary view did not deliver matching local slant and portrait images")
    for role in ("target_angle", "portrait"):
        a, b = (views["images"][role + "_" + suffix] for suffix in ("before", "preview"))
        need(a["camera"] == b["camera"] and a["dimensions"] == b["dimensions"],
             "Ordinary camera changed across comparisons")
    return views


def check_native_trial(before, trial, config, draft, bound):
    old, after = (digested_geometry(path) for path in (before, trial))
    need(np.array_equal(old["triangles"], after["triangles"]) and np.array_equal(old["matrix"], after["matrix"]),
         "Native connectivity or world frame changed")
    brief = native.audit.motion(old, after, {"registration": config, "outward": config["view_direction_outward"]})
    delta = after["world"] - old["world"]
    lengths = np.linalg.norm(delta, axis=1) * config["units_m"] * 1000.0
    brief["sum_native_displacements_mm"] = float(lengths.sum())
    brief["preview_ok"] = (0 < brief["moved_vertices"] and not brief["protection_broken"]
                           and not brief["nonpositive_orientation_triangles"]
                           and not brief["degenerate_orientation_triangles"]
                           and not brief["nonpositive_outward_moved_vertices"]
                           and 0 < draft["maximum_displacement_mm"] <= bound["strength_caps_mm"]["moderate"])
    return brief


def finish_revert(rpc, leaf, owner, draft, registration, before, before_probe):
    result = accepted(product_call(rpc, leaf, "REVERT", "revert", preview_ref=draft["preview_ref"]), "reverted")
    after = native.capture_native(owner, leaf, "reverted", registration)
    need(result["base_evaluated_geometry_exact"] and
         equality(digested_geometry(before), digested_geometry(after)) and
         BASE.probe(owner, leaf, "REVERT_ORIGINAL_PROBE", registration["object_name"]) == before_probe
         and not list((leaf / "delivery").glob("*.blend*")), "Ordinary revert did not exactly restore the original")
    return {"receipt": result, "native": pin(after)}


def stage(rpc, leaf, owner, row, registration, before, before_probe, *,
          mode, audit, external_change=False):
    scope_info = prior.OLD.scope(rpc, row, registration)
    put(leaf / "SCOPE.json", scope_info)
    bound = scope_info["bound"]
    scope = bound["scope_ref"]
    targets = {"scope_ref": scope, "target_id": row["target_id"]}
    measure = accepted(product_call(rpc, leaf, "MEASURE_BEFORE", "measure_sparse", **targets), "measured")
    audit.update(scope=bound, before_target=measure)
    if external_change:
        script = ('import bpy\nbpy.context.scene["he_046_external_check"] = "changed outside the editor"\n'
                  'bpy.context.view_layer.update()\nprint("owned 046 external state changed")')
        need("owned 046 external state changed" in BASE.gui_qa(owner, "EXTERNAL_NATIVE_ONLY", script, leaf),
             "External change was not created")
    draft, wire = product_call(rpc, leaf, "PREVIEW", "preview", **targets, edit="repair_sparse", strength="moderate")
    audit["draft"] = draft
    capture = native.capture_native(owner, leaf, "trial", registration)
    audit["native_trial"] = pin(capture)
    if wire["isError"] or draft.get("status") != "previewed":
        need(equality(digested_geometry(before), digested_geometry(capture))
             and BASE.probe(owner, leaf, "AFTER_REFUSAL", registration["object_name"]) == before_probe
             and not list((leaf / "delivery").glob("*.blend*")), "Refusal changed native state or wrote a file")
        audit.update(status="refused_unchanged", actual_no_write=True)
        return
    audit["motion"] = check_native_trial(before, capture, registration, draft, bound)
    need(draft["base_geometry_sha256"] == bound["base_geometry_sha256"], "Trial left the registered base")
    if not audit["motion"]["preview_ok"] or mode == "refuse":
        audit["restoration"] = finish_revert(rpc, leaf, owner, draft, registration, before, before_probe)
        audit.update(status="unexpected_preview_reverted")
        return
    profile = accepted(product_call(rpc, leaf, "MEASURE_ACTIVE", "measure_sparse", **targets,
                                    preview_ref=draft["preview_ref"]), "measured")
    review = accepted(product_call(rpc, leaf, "REVIEW", "review", preview_ref=draft["preview_ref"]), "reviewed")
    audit.update(active_target=profile, review=review)
    need(profile["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"] and same_draft(review, draft),
         "Ordinary read/review was not for the trial")
    if not prior.face025.protection(review):
        audit["restoration"] = finish_revert(rpc, leaf, owner, draft, registration, before, before_probe)
        audit["status"] = "required_protection_refused_reverted"
        return
    audit["views"] = checked_views(rpc, leaf, draft)
    if mode == "revert":
        audit["restoration"] = finish_revert(rpc, leaf, owner, draft, registration, before, before_probe)
        audit["status"] = "reverted_exactly"
        return
    op = "selected-046"
    saved = accepted(product_call(rpc, leaf, "SAVE", "commit", **BASE.commit_request(draft, review, op)), "saved")
    proof = pin(Path(saved["path"]))
    path = checked(proof)
    need(path.parent.resolve() == (leaf / "delivery").resolve()
         and list(path.parent.glob("*.blend*")) == [path] and proof["sha256"] == saved["saved_sha256"]
         and saved["operation_id"] == op and same_draft(saved, draft),
         "Ordinary output does not identify the exact chosen copy")
    audit.update(status="saved", preview=draft, save_receipt=saved, delivery=proof,
                 operation_id=op, vertices=bound["vertex_count"])


def scope_config(leaf, owner, row, source, support, arm, guide):
    cfg = prior.configure(leaf, owner, row, source, support)
    if arm == "A":
        return cfg
    # The candidate contract can only add one public guide under its configured
    # top-level field. The runner cannot add healthy coordinates or measurements.
    need(arm == "B" and isinstance(guide, dict) and set(guide) == {"vertices", "faces"}
         and all(isinstance(guide[key], list) and all(type(index) is int for index in guide[key]) for key in guide),
         "Unknown candidate guide configuration")
    data = read(cfg)
    need("measurement" not in data["local_refine"], "Runtime received a complete reference")
    data["local_refine"]["transition_guide"] = guide
    target = leaf / "LIVE_046.json"
    put(target, data)
    return target


def cold(leaf, source, owner, row, registration, layer):
    info = {"owner": owner, "row": row, "registration": registration}
    native.cold_snapshot(leaf, source, info, layer, render=False)
    return cold_evidence(leaf, owner.pid)


def cold_evidence(leaf, owner_pid):
    process = read(leaf / "CLOSED.json")
    receipt = read(leaf / "NATIVE_REOPEN.json")
    arrays = leaf / "NATIVE.npz"
    expected_arrays = read(leaf / "NATIVE.json")["array_file"]
    need(pin(arrays) == expected_arrays and receipt["pid"] == process["pid"] != owner_pid
         and process["completed"] and process["exit_code"] == 0 and process["source_unchanged"],
         "Independent native process or original array proof changed")
    return {"receipt": pin(leaf / "NATIVE_REOPEN.json"), "arrays": pin(leaf / "NATIVE.npz"),
            "process": process, "geometry_sha256": native.audit.product_wire_geometry(receipt),
            "inspector_geometry_sha256": receipt["evaluated_geometry_sha256"],
            "key_exercise": receipt["key_exercise"]}, digested_geometry(arrays)


def native_reopened_pair(original, original_array, final, final_array, before, audit):
    wanted = audit["preview"]
    need(original["geometry_sha256"] == wanted["base_geometry_sha256"]
         and final["geometry_sha256"] == wanted["evaluated_geometry_sha256"]
         and equality(digested_geometry(before), original_array)
         and equality(digested_geometry(checked(audit["native_trial"])), final_array)
         and final["key_exercise"]["restored_geometry_exact"]
         and final["key_exercise"]["zero_weight_geometry_sha256"] == original["inspector_geometry_sha256"],
         "Fresh native arrays or toggle are not the original and chosen native states")


def compare_repeat(repeated, product):
    need(repeated["status"] == "verified" and repeated["verification_cache_hit"]
         and not repeated["save_reapplied"] and repeated["save_receipt"] == product["save_receipt"]
         and repeated["saved_file"] == product["saved_file"], "Same identity produced a new file or verification")


def reopen(leaf, cfg, source, owner, row, reg, audit, before):
    verify_begin = now()
    with REPAIR.r1.client(leaf / "ordinary_reopen", cfg, source["identity"]) as rpc:
        product = REPAIR.verify_after_close(rpc, leaf, audit, reg, owner.pid)
        repeated = REPAIR.r1.verify_result(rpc, leaf, "REPEATED_OPERATION_ID", audit["operation_id"])
        compare_repeat(repeated, product)
    put(leaf / "PRODUCT_REOPEN.json", product)
    product_ns = now() - verify_begin
    original, original_array = cold(leaf / "cold_base", row["asset"], owner, row, reg, None)
    final, final_array = cold(leaf / "cold_saved", audit["delivery"], owner, row, reg, audit["save_receipt"]["layer"])
    native_reopened_pair(original, original_array, final, final_array, before, audit)
    need(checked(audit["delivery"]).parent == (leaf / "delivery").resolve()
         and len(list((leaf / "delivery").glob("*.blend*"))) == 1,
         "Published file count or scope changed")
    return {"product": pin(leaf / "PRODUCT_REOPEN.json"), "original_native": original, "saved_native": final,
            "product_reopen_and_readback_ns": product_ns, "same_operation_repeat_reapplied": False}


def wire_cost(leaf):
    rows = [read(path) for path in sorted(leaf.glob("ordinary*/*_CLOCK.json"))]
    return {"ordinary_requests": len(rows), "client_round_trip_ns": sum(r["received_ns"] - r["start_ns"] for r in rows),
            "wire_tx_bytes": sum(r["tx_bytes"] for r in rows), "wire_rx_bytes": sum(r["rx_bytes"] for r in rows)}


def appearance_evidence(leaf, photos, registration):
    """Use only actual views and separately reopened evaluated normals."""
    from PIL import Image

    before_path = leaf / "cold_base/EVALUATED.npz"
    after_path = leaf / "cold_saved/EVALUATED.npz"
    with np.load(before_path, allow_pickle=False) as before, np.load(after_path, allow_pickle=False) as after:
        stable = ("native_triangles", "triangle_loops", "native_polygons", "triangle_material_slots",
                  "matrix_world", "authored_corner_normals")
        need(all(np.array_equal(before[key], after[key]) for key in stable),
             "Native material topology, pose or authored normals changed")
        moved = np.any(before["points"] != after["points"], axis=1)
        triangles = before["native_triangles"]
        loops = before["triangle_loops"]
        vertices = np.full(len(before["evaluated_corner_normals"]), -1, dtype=np.int64)
        vertices[loops.ravel()] = triangles.ravel()
        neighbors = np.unique(triangles[np.any(moved[triangles], axis=1)])
        fixed = (vertices >= 0) & ~moved[np.maximum(vertices, 0)]
        a, b = (x["evaluated_corner_normals"].astype(float) for x in (before, after))
        valid = (np.linalg.norm(a, axis=1) > 0) & (np.linalg.norm(b, axis=1) > 0)
        angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), np.einsum("ij,ij->i", a, b)))
        changed = np.any(a != b, axis=1)
        groups = {"fixed_adjacent_to_changed_face": fixed & np.isin(vertices, neighbors),
                  **{role: fixed & np.isin(vertices, indices)
                     for role, indices in registration["hard_regions"].items()}}
        normals = {name: {"native_corners": int(mask.sum()), "normal_coordinates_changed": int((mask & changed).sum()),
                          "unknown_zero_normal": int((mask & ~valid).sum()),
                          "peak_angle_degrees": float(angle[mask & valid].max(initial=0))}
                   for name, mask in groups.items()}
    images = {}
    for view in ("target_angle", "portrait"):
        old, new = (photos["images"][view + "_" + phase] for phase in ("before", "preview"))
        need(old["camera"] == new["camera"] and old["dimensions"] == new["dimensions"],
             "Independent image comparison would change the camera")
        with Image.open(checked(old["file"])) as first, Image.open(checked(new["file"])) as second:
            a, b = (np.asarray(im.convert("RGB"), dtype=np.int16) for im in (first, second))
            diff = np.abs(a - b).max(axis=2)
        images[view] = {"before": old["file"], "trial": new["file"], "dimensions": old["dimensions"],
                        "pixels_differing": int((diff > 0).sum()), "pixels_at_least_4_rgb_levels": int((diff >= 4).sum()),
                        "maximum_channel_difference": int(diff.max(initial=0))}
    return {"status": "measured", "ordinary_images": images, "evaluated_normals": normals,
            "independent_arrays": {"before": pin(before_path), "trial": pin(after_path)},
            "image_interpretation": "Same-camera image differences can include motion, shading and occlusion."}


def run_case(leaf, public, *, arm, source_dir, expected_commit, mode="save", guide=None, external_change=False):
    began, cpu = now(), process_time_ns()
    owner = None
    result = {"status": "fail", "arm": arm, "case": public["id"], "mode": mode, "model_sessions": 0}
    audit = {"status": "incomplete"}
    try:
        row = prior.arm(public_only(public), "repair_sparse")
        source = select(source_dir)
        need(source["commit"] == expected_commit, "Wrong actual isolated product")
        gui = BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]: row["id"]}
        gui_prepare = now()
        support = gui.prepare()
        owner = prior.boot(leaf, row, source, support, gui)
        result["gui_ready_ns"] = now() - gui_prepare
        result["product"] = source
        put(leaf / "PUBLIC_INPUT.json", {**row, "transition_guide": guide, "arm": arm})
        reg = read(checked(row["registration"]))
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        cfg = scope_config(leaf, owner, row, source, support, arm, guide)
        before_probe = BASE.probe(owner, leaf, "NATIVE_ORIGINAL", reg["object_name"])
        before = native.capture_native(owner, leaf, "before", reg)
        immediate = now()
        with REPAIR.r1.client(leaf / "ordinary", cfg, source["identity"]) as rpc:
            put(leaf / "TOOLS.json", rpc.rpc("tools/list", {}))
            stage(rpc, leaf, owner, row, reg, before, before_probe, mode=mode, audit=audit,
                  external_change=external_change)
        result["ordinary_window_ns"] = now() - immediate
        result["gui_close"] = REPAIR.r1.closed_owner(owner)
        need(result["gui_close"]["status"] == "pass", "Owned Blender closure uncertain")
        if audit["status"] == "saved":
            result["reopen"] = reopen(leaf, cfg, source, owner, row, reg, audit, before)
            appearance = leaf / "APPEARANCE.json"
            put(appearance, appearance_evidence(leaf, audit["views"], reg))
            result["appearance"] = pin(appearance)
            result.update(status="saved_verified", delivery=audit["delivery"])
        else:
            result["status"] = audit["status"]
        owner = None
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        if owner is not None and "gui_close" not in result:
            try:
                result["gui_close"] = REPAIR.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed", cleanup_error=traceback.format_exc())
        put(leaf / "STAGE.json", audit)
        result.update(stage=pin(leaf / "STAGE.json"), cost=wire_cost(leaf),
                      wall_ns=now() - began, controller_cpu_ns=process_time_ns() - cpu)
        put(leaf / "RESULT.json", result)
        print(leaf.name, result["status"], round(result["wall_ns"] / 1e9, 3), flush=True)
        if result.get("error"):
            print(result["error"], flush=True)
    return result


def experiment_directory(generation):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid private generation")
    d = ROOT / "engineering" / generation
    d.mkdir(parents=True, exist_ok=False)
    git = subprocess.check_output(["git", "rev-parse", CONTRACT], cwd=HERE.parents[1], text=True).strip()
    need(git == CONTRACT_BLOB, "Implementation contract changed")
    return d


def baseline(generation, mode):
    began = now()
    d = experiment_directory(generation)
    put(d / "PLAN.json", {"phase": "A Face 027 published baseline only", "contract": CONTRACT,
                         "contract_blob": CONTRACT_BLOB,
                         "public_input": pin(FACE_PUBLIC), "product_commit": BASELINE,
                         "runtime_receives_private_truth": False, "mode": mode, "models": 0, "runner": pin(Path(__file__))})
    result = run_case(d / "face", read(FACE_PUBLIC), arm="A", source_dir=BASELINE_DIR,
                      expected_commit=BASELINE, mode=mode)
    put(d / "RESULT.json", {"status": result["status"], "case": pin(d / "face/RESULT.json"),
                           "wall_ns": now() - began, "models": 0})
    return result["status"] in {"saved_verified", "reverted_exactly"}


def checked_public_package(source):
    frozen = read(source)
    row = public_only({**frozen, "id": frozen.get("id", "face_controlled_046"),
                       "target_id": frozen.get("target_id", "guide")})
    path = checked(frozen["transition_guide"])
    need("truth_private" not in {part.lower() for part in path.parts}, "A private guide reached the runtime")
    guide = read(path)
    need(set(guide) == {"vertices", "faces"}, "The published guide is not just native edge identifiers")
    return row, guide


def paired(generation, public_source, candidate_source):
    began = now()
    public, guide = checked_public_package(public_source)
    d = experiment_directory(generation)
    stages = {}
    put(d / "PLAN.json", {"phase": "controlled_guide_pair", "contract": CONTRACT, "contract_blob": CONTRACT_BLOB,
                         "runner": pin(Path(__file__)), "public_input": pin(public_source),
                         "shared_public_guide": read(public_source)["transition_guide"], "order": ["A", "B"],
                         "actual_control_positions_or_health_coordinates_given_to_product": False,
                         "products": {"A": BASELINE, "B": CANDIDATE}, "model_sessions": 0})
    for arm, product, src in (("A", BASELINE, BASELINE_DIR), ("B", CANDIDATE, candidate_source)):
        outcome = run_case(d / arm, public, arm=arm, source_dir=src, expected_commit=product, guide=guide)
        stages[arm] = {"status": outcome["status"], "result": pin(d / arm / "RESULT.json")}
        if outcome["status"] != "saved_verified":
            break
    complete = list(stages) == ["A", "B"] and all(item["status"] == "saved_verified" for item in stages.values())
    put(d / "RESULT.json", {"status": "both_saved_verified" if complete else "pair_incomplete",
                           "arms": stages, "wall_ns": now() - began, "models": 0})
    return complete


def control(generation, public_source, candidate_source, name):
    row, original_guide = checked_public_package(public_source)
    guide = {"vertices": [], "faces": []} if name == "missing_line" else original_guide
    mode = "revert" if name == "ordinary_revert" else "refuse"
    d = experiment_directory(generation)
    put(d / "PLAN.json", {"phase": "controlled_guide_safety", "control": name, "contract": CONTRACT,
                         "contract_blob": CONTRACT_BLOB, "runner": pin(Path(__file__)),
                         "public_input": pin(public_source), "guide": guide,
                         "candidate": CANDIDATE, "mode": mode, "model_sessions": 0})
    result = run_case(d / name, row, arm="B", source_dir=candidate_source,
                      expected_commit=CANDIDATE, mode=mode, guide=guide, external_change=name == "external_edit")
    expected = "reverted_exactly" if mode == "revert" else "refused_unchanged"
    put(d / "RESULT.json", {"status": "pass" if result["status"] == expected else "fail", "result": result,
                           "expected_ordinary_outcome": expected, "models": 0})
    return result["status"] == expected


def recheck_existing(leaf, output):
    """Resume post-close comparison from existing arrays, without a new run."""
    begin = now()
    audit = read(leaf / "STAGE.json")
    original_result = read(leaf / "RESULT.json")
    prior_close = original_result["gui_close"]
    need(audit["status"] == "saved" and prior_close["status"] == "pass"
         and prior_close["process_reaped"], "Ordinary original run or owner closure missing")
    product_path = leaf / "PRODUCT_REOPEN.json"
    product = read(product_path)
    repeated_path = leaf / "VERIFICATION_REPEATED_OPERATION_ID.json"
    repeated = read(repeated_path)
    # The adapter receipt can include the raw envelope alongside its text body.
    repeated = repeated.get("body", repeated)
    compare_repeat(repeated, product)
    need(product["status"] == "verified" and product["save_receipt"] == audit["save_receipt"]
         and checked(audit["delivery"]).parent == (leaf / "delivery").resolve()
         and len(list((leaf / "delivery").glob("*.blend*"))) == 1,
         "Product reopen did not establish the actual saved file")
    original, original_array = cold_evidence(leaf / "cold_base", prior_close["pid"])
    final, final_array = cold_evidence(leaf / "cold_saved", prior_close["pid"])
    native_reopened_pair(original, original_array, final, final_array, leaf / "NATIVE_BEFORE.npz", audit)
    put(output, {"status": "saved_verified", "initial_comparator_result": pin(leaf / "RESULT.json"),
                 "actual_stage": pin(leaf / "STAGE.json"), "product_reopen": pin(product_path),
                 "same_operation_readback": pin(repeated_path), "original_native": original, "saved_native": final,
                 "delivery": audit["delivery"], "motion": audit["motion"], "ordinary_cost": original_result["cost"],
                 "initial_full_wall_ns": original_result["wall_ns"], "offline_recheck_ns": now() - begin,
                 "new_blender_processes": 0, "new_model_calls": 0, "controller": pin(Path(__file__))})


def recheck_appearance(leaf, output):
    public = read(leaf / "PUBLIC_INPUT.json")
    stage = read(leaf / "STAGE.json")
    put(output, appearance_evidence(leaf, stage["views"], read(checked(public["registration"]))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("baseline", "baseline-revert", "recheck", "appearance", "paired", "control"))
    parser.add_argument("--generation")
    parser.add_argument("--leaf", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--public", type=Path)
    parser.add_argument("--candidate-source", type=Path)
    parser.add_argument("--control", choices=("missing_line", "external_edit", "ordinary_revert", "normal",
                                              "lighting_only", "occluded", "wrong_layer"))
    cli = parser.parse_args()
    if cli.stage in ("recheck", "appearance"):
        need(cli.leaf is not None and cli.output is not None, "Existing original and new proof destination required")
        if cli.stage == "recheck":
            recheck_existing(cli.leaf, cli.output)
        else:
            recheck_appearance(cli.leaf, cli.output)
    elif cli.stage in ("baseline", "baseline-revert"):
        need(cli.generation is not None, "An exclusive private generation is required")
        raise SystemExit(0 if baseline(cli.generation, "revert" if cli.stage == "baseline-revert" else "save") else 1)
    else:
        need(cli.generation is not None and cli.public is not None and cli.candidate_source is not None,
             "Exclusive generation, frozen public input and actual candidate required")
        if cli.stage == "paired":
            result = paired(cli.generation, cli.public, cli.candidate_source)
        else:
            need(cli.control is not None, "One fixed isolated control must be specified")
            result = control(cli.generation, cli.public, cli.candidate_source, cli.control)
        raise SystemExit(0 if result else 1)
