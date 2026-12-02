"""Run the 033 visibility comparison through ordinary Blender and production stdio."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "m6_plugin_refine_center_transition_032"))
import live032 as live
import run032 as previous

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-POINT-VISIBILITY-033")
SESSION = "local-refine-033"
CONTRACT = "ecfdb26d16ea6745dff6467100363bcacddd1c3b:docs/M6_PLUGIN_REFINE_POINT_VISIBILITY_033_TASK.md"
BASELINE = "b66d91e217a0b4c2081c934308b857fd175e81c3"
BASE, REPAIR, STD = previous.BASE, previous.REPAIR, previous.STD
checked, need, now, pin, put, read = previous.checked, previous.need, previous.now, previous.pin, previous.put, previous.read
SIDE = {"A": "original", "B": "candidate"}


def select(arm, candidate="candidate"):
    previous.ROOT, previous.SESSION, previous.CONTRACT = ROOT, SESSION, CONTRACT
    previous.SOURCE, previous.ORIGINAL = ROOT/candidate/"src", ROOT/"original/src"
    live.SESSION = live.last.SESSION = SESSION
    return previous.select(arm)


def bind(client, leaf, reg):
    current = live.baseline.public_capture(client, reg)
    put(leaf/"SOURCE_REGION.json", current)
    request = {**BASE.scope_request(current["region_ref"], reg), "goal": "repair_measured"}
    return current, live.ask(client, leaf, "BOUND", "bind", **request)


def choose(client, leaf, owner, row, reg, active, draft, review):
    if review["checks"]["status"] != "pass":
        return None
    op = row["case"] + "-open-033"
    waiting = live.ok(live.ask(client, leaf, "COMMIT_WITHOUT_PHOTOS", "commit",
                              preview_ref=draft["preview_ref"], review_ref=review["review_ref"],
                              operation_id=op, delivery="save_copy_and_reopen"), "awaiting_visual_review")
    need(waiting["saved"] is False, "An unreviewed trial reached delivery")
    live.last.proof_no_write(leaf)
    views = live.look(client, leaf, draft, row)
    review = live.ok(live.ask(client, leaf, "SAME_DRAFT_AFTER_PHOTOS", "review",
                             preview_ref=draft["preview_ref"]), "reviewed")
    native = BASE.probe(owner, leaf, "REAL_PREVIEW_BEFORE_SAVE", reg["object_name"])
    response = live.ok(live.ask(client, leaf, "SELECTED_AND_SAVED", "commit",
                                preview_ref=draft["preview_ref"], review_ref=review["review_ref"],
                                operation_id=op, delivery="save_copy_and_reopen"), "saved")
    need(BASE.probe(owner, leaf, "LIVE_AFTER_SAVE", reg["object_name"]) == native, "Save changed live draft")
    return {"status": "saved", "source_medium": active["preview"], "preview": draft,
            "review": review, "views": views, "save": response, "operation_id": op}


def flow(client, leaf, owner, row, reg, fixture, variant, arm):
    import fixtures033

    if variant in {"external", "wrong_layer", "no_reference", "occluded"}:
        return live.flow(client, leaf, owner, row, reg)

    def ray(mark, *, all_points=False):
        code = fixtures033.witness_code(fixture)
        if all_points:
            ids = row["center_permission"]["inspection_vertices"]
            code += f"ids={ids!r}\n" + """
all_rays = {}
for v in ids:
    native = sorted(set(int(p) for p in polygons[np.any(faces == v, axis=1)]))
    all_rays[v] = first(world[v],native)
print("POINTS_033="+json.dumps(all_rays,ensure_ascii=False,allow_nan=False))
"""
        receipt = BASE.gui_qa(owner, mark, code, leaf)
        value = fixtures033.decode(receipt)
        if all_points:
            value["inspection_rays"] = fixtures033.decode(receipt, prefix="POINTS_033=")
        put(leaf/(mark+"_DECODED.json"), value)

    if variant != "open":
        BASE.gui_qa(owner, "INSTALL_FROZEN_FOREGROUND", fixtures033.setup_code(fixture), leaf)
    ray("BEFORE_ORDINARY_BIND")
    current, bound = bind(client, leaf, reg)
    if bound[1]["isError"]:
        return {"status": "bind_refused", "bind": bound[0]}
    scope = live.ok(bound, "bound")
    conditions = {"scope_ref": scope["scope_ref"]}
    original = live.ok(live.ask(client, leaf, "ORIGINAL_MEASURE", "measure",
                                **conditions, measurement_detail="points"), "measured")
    staged = live.ask(client, leaf, "SELECTED_MEDIUM", "preview", **conditions,
                      edit="repair_measured", strength="moderate")
    if staged[1]["isError"] or staged[0].get("status") != "previewed":
        return {"status": "medium_refused", "medium": staged[0]}
    medium = staged[0]
    need(all(medium[key] == value for key, value in row["expected"]["medium"].items()),
         "The actual ordinary medium differs from the frozen accepted stage")
    selected = live.ok(live.ask(client, leaf, "SELECTED_MEDIUM_MEASURE", "measure", **conditions,
                                preview_ref=medium["preview_ref"], measurement_detail="points"), "measured")
    need(selected["evaluated_geometry_sha256"] == medium["evaluated_geometry_sha256"],
         "The ordinary read did not measure the frozen medium preview")
    active = {"source_region": current, "scope": scope, "original_measure": original, "preview": medium}
    ray("ACTUAL_SELECTED_MEDIUM_RAY", all_points=True)
    baseline = BASE.probe(owner, leaf, "SELECTED_MEDIUM_NATIVE", reg["object_name"])
    baseline_arrays = live.snapshot_control(owner, leaf, reg, "SELECTED_MEDIUM_ARRAYS")
    if variant == "open" and arm == "B" and row["case"] == "face":
        strict = live.measure(client, leaf, active, row, "every_inner_half", "STRICT_READ")
        need("preview_transition" not in strict.get("next_actions", {}), "Strict impossible control proposed a write")
        refusal = live.ok(live.ask(client, leaf, "STRICT_WRITE", "preview_transition",
                                    **live.parameters(active, row), completion="every_inner_half"), "no_repair")
        need(refusal["wrote_shape_key"] is False, "Strict impossible control wrote")
    result = live.ask(client, leaf, "TRANSITION_READ", "measure_transition", **live.parameters(active, row),
                      completion="center_and_transition")
    live.prior.assert_retained(owner, leaf, reg, baseline, "READ_ONLY_RETAINED")
    if result[1]["isError"]:
        return {"status": "measurement_refused", "measure": result[0], "before": baseline_arrays}
    measured = live.ok(result, "measured")
    returned = live.ask(client, leaf, "ACTUAL_TRANSITION_PREVIEW", "preview_transition",
                        **live.parameters(active, row), completion="center_and_transition")
    if returned[1]["isError"] or returned[0].get("status") != "previewed":
        live.prior.assert_retained(owner, leaf, reg, baseline, "PREVIEW_REFUSAL_RETAINED")
        retained = live.ask(client, leaf, "READ_RETAINED_MEDIUM", "review",
                            preview_ref=medium["preview_ref"], detection_detail="points")
        return {"status": "preview_refused_preserved", "measure": measured, "preview": returned[0],
                "retained_review": retained[0], "before": baseline_arrays}
    draft = live.ok(returned, "previewed")
    trial = BASE.probe(owner, leaf, "ACTUAL_TRIAL_NATIVE", reg["object_name"])
    trial_arrays = live.snapshot_control(owner, leaf, reg, "ACTUAL_TRIAL_ARRAYS")
    ray("ACTUAL_TRIAL_RAY", all_points=True)
    review = live.ok(live.ask(client, leaf, "READ_DETECTION_POINTS", "review", preview_ref=draft["preview_ref"],
                              detection_detail="points"), "reviewed")
    live.prior.assert_retained(owner, leaf, reg, trial, "POINT_READ_NATIVE_RETAINED")
    stage = {"status": "previewed", "source_medium": medium, "measure": measured, "preview": draft,
             "review": review, "before": baseline_arrays, "after": trial_arrays}
    if variant == "open" and arm == "B":
        saved = choose(client, leaf, owner, row, reg, active, draft, review)
        if saved is not None:
            stage.update(saved)
    if stage["status"] != "saved":
        if review["checks"]["status"] != "pass":
            blocked = live.ask(client, leaf, "UNSAFE_SAVE", "commit", preview_ref=draft["preview_ref"],
                               review_ref=review["review_ref"], operation_id="rejected-033",
                               delivery="save_copy_and_reopen")
            need(blocked[1]["isError"], "Unsafe trial was accepted by the ordinary save route")
        stage["revert"] = live.ok(live.ask(client, leaf, "RESTORE_SELECTED_MEDIUM", "revert",
                                           preview_ref=draft["preview_ref"]), "reverted")
        live.prior.assert_retained(owner, leaf, reg, baseline, "AFTER_REVERT_RETAINED")
        live.prior.refused(live.ask(client, leaf, "OLD_TRIAL_STALE", "review",
                                  preview_ref=draft["preview_ref"]), "preview_reference_expired")
        live.last.proof_no_write(leaf)
        stage["status"] = "previewed_reverted"
    return stage


def run_case(root, family, variant, arm, source, gui, support):
    import fixtures033

    leaf = root/(family+"_"+variant)
    row = previous.row(family, variant if variant in {"external", "wrong_layer", "no_reference", "occluded"} else "positive")
    reg = read(checked(row["registration"]))
    fixture = None if row["variant"] != "positive" else fixtures033.plan()[family][variant]
    t0 = now()
    owner = None
    result = {"family": family, "case": variant, "arm": arm, "status": "failed"}
    try:
        owner = STD.boot(leaf, row, source, support, gui)
        pid = owner.pid
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        cfg = previous.configure(leaf, owner, row, source, support)
        put(leaf/"FROZEN_CFG.json", {"source": source, "settings": pin(cfg), "fixture": fixture})
        with REPAIR.r1.client(leaf/"ordinary", cfg, source["identity"]) as client:
            put(leaf/"TOOLS.json", client.rpc("tools/list", {}))
            stage = flow(client, leaf, owner, row, reg, fixture, variant, arm)
        if stage["status"] != "saved":
            live.last.proof_no_write(leaf)
        put(leaf/"STAGE.json", stage)
        result["gui_close"] = REPAIR.r1.closed_owner(owner)
        owner = None
        need(result["gui_close"]["status"] == "pass", "Owned GUI did not close")
        result.update(status=stage["status"], stage=pin(leaf/"STAGE.json"))
        if stage["status"] == "saved":
            with REPAIR.r1.client(leaf/"independent_product_reopen", cfg, source["identity"]) as client:
                reopened = live.last.verify(client, leaf, stage, pid, family, variant)
            result.update(status="saved_verified", reopen=reopened, delivery=pin(Path(stage["save"]["path"])))
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
        print(result["error"], flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"] = REPAIR.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed", cleanup_error=traceback.format_exc())
        leaf.mkdir(parents=True, exist_ok=True)
        result["wall_ns"] = now()-t0
        put(leaf/"RESULT.json", result)
        print(arm, family, variant, result["status"], round(result["wall_ns"]/1e9, 3), flush=True)
    return result


def execute(arm, generation, cases, source_directory="candidate"):
    source = select(arm, source_directory).product()
    root = ROOT/"engineering"/generation
    root.mkdir(parents=True, exist_ok=False)
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {previous.row(name)["asset"]["sha256"]: name for name in previous.CASES}
    support = gui.prepare()
    results = []
    for token in cases:
        family, variant = token.split(":", 1)
        result = run_case(root, family, variant, arm, source, gui, support)
        results.append(result)
        if result.get("gui_close", {}).get("status") != "pass":
            break
    put(root/"RESULT.json", {"product": previous.product_pin(arm), "cases": results, "model_sessions": 0})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "execute"))
    parser.add_argument("arm", choices=tuple(SIDE))
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--generation")
    parser.add_argument("--commit")
    parser.add_argument("--source-directory", default="candidate", choices=("candidate", "candidate_final"))
    options = parser.parse_args()
    if options.mode == "export":
        commit = options.commit or BASELINE
        select(options.arm, options.source_directory).stage_source(commit)
    else:
        execute(options.arm, options.generation, options.cases, options.source_directory)
