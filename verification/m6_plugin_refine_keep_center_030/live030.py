"""Qualify the keep-center operation over ordinary stdio and native Blender."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

from baseline030 import ask, call, good, ordinary_medium
from run030 import (BASE, CASES, REPAIR, ROOT, SESSION, STD, arm, checked,
                    configure, need, now, pin, put, read, select)

ACCEPTED = ROOT / "intake/ACCEPTED_BASELINES.json"
VISUAL = ROOT / "visual_preregister_002/FROZEN.json"


def case_row(name, variant="positive"):
    published = read(ROOT / "intake" / (name + ".json"))
    selected = read(ACCEPTED)[name]["preview"]
    permit = {"permission_id": name + "-periphery",
              "extra_total_mm": 0.0 if variant == "zero_budget" else published["max_extra_total_mm"],
              "vertices": published["authorized_transition_native_vertices"],
              "selected_geometry_sha256": selected["evaluated_geometry_sha256"],
              "selected_shape_key_coordinate_sha256": selected["shape_key_coordinate_sha256"]}
    if variant == "missing_reference":
        return arm(published, measured=False, permission=permit)
    return arm(published, permission=permit, regional_visual=read(VISUAL)["cases"][name]["visual"])


def require_selected(active, name):
    accepted = read(ACCEPTED)[name]["preview"]
    need(all(active["preview"][k] == accepted[k] for k in
             ("base_geometry_sha256", "evaluated_geometry_sha256", "shape_key_coordinate_sha256")),
         "Actual editable draft differs from the independently accepted medium")


def native_save_receipt(saved):
    return {key: value for key, value in saved.items() if key != "next_actions"}


def reconcile_reopen(leaf):
    """Reconcile the original cold verification without resaving or rereading."""
    record = read(leaf/"RESULT.json")
    need(record["status"] == "failed" and "Independent product reopen did not verify saved artifact" in record["error"],
         "Only a consumed decoration-comparison failure can be reconciled")
    attempt = read(leaf/"VERIFICATION_FIRST.json")
    stage = read(leaf/"STAGE.json")
    draft = stage["preview"]
    spec = read(ROOT/"intake"/(record["case"]+".json"))
    reg = read(checked(spec["registration"]))
    proof = attempt["body"]
    native = native_save_receipt(stage["save_receipt"])
    need(not attempt["actual_tool_error"] and proof["status"]=="verified" and proof["saved"] and proof["verified"]
         and not proof["save_reapplied"] and not proof["verification_cache_hit"] and proof["save_receipt"]==native
         and record["gui_close"]["status"]=="pass", "Original cold verification or source ownership differs")
    reopened, process = (proof["verification"][name] for name in ("readback", "process"))
    need(process["pid"]==reopened["pid"]!=native["saved_host_pid"]==record["gui_close"]["pid"]
         and process["exit_code"]==0 and process["process_reaped"] and process["private_profile_removed"]
         and not process["forced"] and reopened["object"]==reg["object_name"] and reopened["layer"]==draft["layer"]
         and reopened["frame"]==reg["frame"] and reopened["units_m"]==reg["units_m"]
         and reopened["evaluated_point_count"]==stage["vertices"] and all(reopened["checks"].values())
         and reopened["evaluated_geometry_sha256"]==reopened["restored_geometry_sha256"]==draft["evaluated_geometry_sha256"]
         and reopened["base_geometry_sha256_from_zero_weight"]==draft["base_geometry_sha256"]
         and reopened["shape_key_coordinate_sha256"]==draft["shape_key_coordinate_sha256"]
         and pin(Path(stage["delivery"]["path"]))==stage["delivery"], "Original output geometry or cleanup differs")
    put(leaf/"PRODUCT_REOPEN.json", proof)
    put(leaf/"REOPEN_RECONCILIATION.json", {"status":"saved_verified", "raw_result":pin(leaf/"RESULT.json"),
         "same_attempt":pin(leaf/"VERIFICATION_FIRST.json"), "artifact":stage["delivery"],
         "product_reopen":pin(leaf/"PRODUCT_REOPEN.json"), "repeated_save_or_verification":False,
         "reason":"The tool presents a next_actions field separately from the persisted native save receipt."})


def scope_args(active):
    return {"scope_ref": active["scope"]["scope_ref"], "preview_ref": active["preview"]["preview_ref"]}


def photo(client, leaf, label, draft, view):
    value, wire = ask(client, leaf, label+"_WIRE", "view_preview",
                      preview_ref=draft["preview_ref"], view_set=view)
    need(not wire["isError"] and value["status"] == "preview_view", value.get("error", "No pictures"))
    result = STD.previous.publication(wire, leaf / label, draft["preview_ref"])
    need(value["base_geometry_sha256"] == draft["comparison_before_geometry_sha256"]
         and value["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"],
         "Image pair is not the selected-medium/current preview")
    put(leaf / (label+".json"), result)
    return result


def refused(pair, fragment):
    result, wire = pair
    need(wire["isError"] and fragment in result.get("error", ""), "Expected ordinary refusal: " + fragment)
    return result


def assert_retained(owner, leaf, reg, state, tag):
    need(BASE.probe(owner, leaf, tag, reg["object_name"]) == state
         and not list((leaf/"delivery").glob("*.blend")), tag + " changed the selected draft or saved a file")


def follow(client, leaf, label, value, key):
    action = value["next_actions"][key]
    need(action["arguments"]["session_id"] == SESSION, "Action escaped current session")
    return call(client, leaf, label, action["arguments"], tool=action["tool"])


def externally_edit(owner, leaf, reg):
    vertex = reg["source_vertices"][0]
    snippet = ("import bpy\n"
               f"o=bpy.context.scene.objects[{reg['object_name']!r}]\n"
               f"v=o.data.vertices[{vertex}]\n"
               "print(repr(float(v.co.x)))\n"
               "v.co.x += .000125\no.data.update()\nbpy.context.view_layer.update()")
    BASE.gui_qa(owner, "QA_EXTERNAL_EDIT", snippet, leaf)


def flow(client, leaf, owner, case, row, reg, variant):
    active = ordinary_medium(client, leaf, reg, goal=row["goal"])
    if variant != "missing_reference":
        require_selected(active, case)
    fixed = BASE.probe(owner, leaf, "EXACT_SELECTED_NATIVE", reg["object_name"])
    selected_args = scope_args(active)
    permit = row["permission"]["permission_id"]
    requested = {**selected_args, "permission_id": permit}
    if variant == "missing_reference":
        result = ask(client, leaf, "MISSING_REFERENCE_MEASURE", "measure_periphery", **requested)
        detail = result[0].get("periphery", {})
        need("preview_periphery" not in result[0].get("next_actions", {})
             and (result[1]["isError"] or detail.get("status") == "insufficient_evidence"),
             "A draft without a full approved corresponding reference was offered a regional write")
        preview = ask(client, leaf, "MISSING_REFERENCE_TRIAL", "preview_periphery", **requested)
        need(preview[1]["isError"] or preview[0]["status"] == "no_repair", "Missing-reference trial wrote")
        assert_retained(owner, leaf, reg, fixed, "MISSING_REFERENCE_RETAINED")
        return {"status":"missing_reference_preserved"}
    measured = good(ask(client, leaf, "PERIPHERY_MEASURE", "measure_periphery", **requested), "measured")
    forecast = measured["periphery"]
    assert_retained(owner, leaf, reg, fixed, "PERIPHERY_MEASURE_RETAINED")
    if variant == "zero_budget":
        need(forecast.get("reason") == "no_extra_regional_displacement_permission"
             and "preview_periphery" not in measured.get("next_actions", {}), "Zero allowance offered an edit")
        rv = good(ask(client, leaf, "ZERO_BUDGET_TRIAL", "preview_periphery", **requested), "no_repair")
        need(rv.get("wrote_shape_key") is False, "Zero additional dose trial wrote")
        assert_retained(owner, leaf, reg, fixed, "ZERO_BUDGET_RETAINED")
        return {"status":"zero_budget_preserved"}
    need(forecast["status"] == "proposed", forecast.get("reason", "No supported regional change"))
    action = measured["next_actions"]["preview_periphery"]["arguments"]
    need(action == {"session_id": SESSION, "op": "preview_periphery", **requested,
                    "completion": "supported_only"}, "Published write was not the explicit same-draft requested action")
    if variant == "external":
        externally_edit(owner, leaf, reg)
        changed = BASE.probe(owner, leaf, "EXTERNALLY_CHANGED_NATIVE", reg["object_name"])
        need(changed != fixed, "External test did not change the active native source")
        refused(follow(client, leaf, "BLOCK_STALE_EXTERNAL_ACTION", measured, "preview_periphery"), "external_edit")
        assert_retained(owner, leaf, reg, changed, "EXTERNAL_STATE_RETAINED")
        return {"status":"external_edit_preserved"}
    strict = good(ask(client, leaf, "STRICT_MEASURE", "measure_periphery", **requested, completion="full_only"), "measured")
    need("preview_periphery" not in strict.get("next_actions", {}), "Strict completion offered a partial write")
    strict_trial = good(ask(client, leaf, "STRICT_TRIAL", "preview_periphery",
                            **requested, completion="full_only"), "no_repair")
    need(strict_trial.get("wrote_shape_key") is False, "Strict full-only call applied a partial stroke")
    wrong = ask(client, leaf, "UNGRANTED_PERMISSION", "preview_periphery",
                **selected_args, permission_id="other-permission")
    need(wrong[1]["isError"] or wrong[0]["status"] == "no_repair", "Wrong permission selected a write")
    assert_retained(owner, leaf, reg, fixed, "DENIED_RELAXATIONS_RETAINED")
    old_review = good(ask(client, leaf, "SELECTED_REVIEW", "review",
                          preview_ref=selected_args["preview_ref"]), "reviewed")
    need(STD.face025.protection(old_review), "Previously accepted medium failed ordinary physical review")
    trial = follow(client, leaf, "EXPLICIT_PREVIEW", measured, "preview_periphery")
    if not trial[1]["isError"] and trial[0]["status"] == "no_repair":
        assert_retained(owner, leaf, reg, fixed, "REFUSED_TRIAL_RETAINED")
        return {"status":"refused_preserved","preview":trial[0]}
    draft = good(trial, "previewed")
    need(draft["shape_key_coordinate_sha256"] == forecast["projected_key_sha256"]
         and draft["comparison_before_geometry_sha256"] == active["preview"]["evaluated_geometry_sha256"]
         and draft["base_geometry_sha256"] == active["preview"]["base_geometry_sha256"]
         and draft["evaluated_geometry_sha256"] != draft["comparison_before_geometry_sha256"],
         "Actual key, cumulative base or preview provenance differs from the read-only offer")
    checked_draft = good(ask(client, leaf, "READ_REGIONAL_DRAFT", "measure_periphery",
                             scope_ref=selected_args["scope_ref"], preview_ref=draft["preview_ref"]), "measured")
    need(checked_draft["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"]
         and "preview_periphery" not in checked_draft.get("next_actions", {}),
         "Read of current regional draft measured other geometry or offered another stroke")
    reviewed = good(ask(client, leaf, "REGIONAL_PHYSICAL_REVIEW", "review", preview_ref=draft["preview_ref"]), "reviewed")
    refused(ask(client, leaf, "MISMATCHED_REVIEW", "commit",
                **BASE.commit_request(draft, old_review, "wrong-review-"+case)), "review_is_not_for_this_preview")
    if not STD.face025.protection(reviewed) or variant == "revert":
        if variant != "revert":
            refused(ask(client, leaf, "BLOCK_UNSAFE_SAVE", "commit",
                        **BASE.commit_request(draft, reviewed, "unsafe-"+case)), "required_checks")
        restored = good(ask(client, leaf, "REVERT_SELECTED", "revert", preview_ref=draft["preview_ref"]), "reverted")
        need(restored["restored_selected_preview_ref"] == selected_args["preview_ref"]
             and restored["evaluated_geometry_sha256"] == active["preview"]["evaluated_geometry_sha256"],
             "Revert did not restore the exact accepted preview")
        assert_retained(owner, leaf, reg, fixed, "RESTORE_NATIVE")
        return {"status":"reverted_verified" if variant=="revert" else "physical_refusal",
                "preview":draft,"review":reviewed,"restored":restored}
    views = {"complete":photo(client, leaf, "COMPLETE", draft, "complete")}
    visual_config = read(checked(row["regional_visual"]))
    if "closeup" in visual_config:
        views["closeup"] = photo(client, leaf, "CLOSEUP", draft, "closeup")
    repeated = photo(client, leaf, "REPEAT_VISUAL", draft, "closeup" if "closeup" in views else "complete")
    first = views.get("closeup", views["complete"])
    need({k:v["sha256"] for k,v in repeated["images"].items()} ==
         {k:v["sha256"] for k,v in first["images"].items()}, "Same draft repeat changed pixels")
    reviewed = good(ask(client, leaf, "REVIEW_AFTER_VIEW", "review", preview_ref=draft["preview_ref"]), "reviewed")
    offered = reviewed["next_actions"]["save_if_selected"]
    operation = offered["arguments"]["operation_id"]
    if case == "face":
        client.rpc("tools/call", {"name":offered["tool"],"arguments":offered["arguments"]}, discard=True)
        clock = read(client.folder/f"{client.sequence:03}_CLOCK.json")
        need(clock["client_response_deliberately_discarded"], "Lost save response was not exercised")
        put(leaf/"LOST_SAVE.json", {"action":offered,"clock":clock})
        saved = good(call(client, leaf, "SAME_SAVE_IDENTITY", offered["arguments"], offered["tool"]), "saved")
    else:
        saved = good(follow(client, leaf, "EXPLICIT_SAVE", reviewed, "save_if_selected"), "saved")
    file = pin(Path(saved["path"]))
    need(saved["saved_sha256"] == file["sha256"] and len(list((leaf/"delivery").glob("*.blend")))==1,
         "Verified save did not refer to exactly one owned file")
    return {**active, "status":"saved", "preview":draft,"review":reviewed,
            "before_preview":active["preview"], "measured_after":checked_draft, "views":views,
            "operation_id":operation, "save_receipt":native_save_receipt(saved), "delivery":file,
            "vertices":active["scope"]["vertex_count"]}


def experiment(out, case, variant, gui, support, source):
    started = now()
    leaf = out / (case if variant == "positive" else case+"_"+variant)
    record = {"case":case, "variant":variant, "status":"failed"}
    owner = None
    try:
        row = case_row(case, variant)
        owner = STD.boot(leaf, row, source, support, gui)
        reg = read(checked(row["registration"]))
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        cfg = configure(leaf, owner, row, source, support)
        with REPAIR.r1.client(leaf/"ordinary", cfg, source["identity"]) as client:
            put(leaf/"TOOLS.json", client.rpc("tools/list", {}))
            stage = flow(client, leaf, owner, case, row, reg, variant)
        put(leaf/"STAGE.json", stage)
        pid = owner.pid
        record["gui_close"] = REPAIR.r1.closed_owner(owner)
        owner = None
        need(record["gui_close"]["status"]=="pass", "Owned Blender did not shut down cleanly")
        record.update(status=stage["status"], stage=pin(leaf/"STAGE.json"))
        if stage["status"]=="saved":
            with REPAIR.r1.client(leaf/"ordinary_reopen", cfg, source["identity"]) as client:
                evidence = REPAIR.verify_after_close(client, leaf, stage, reg, pid)
            put(leaf/"PRODUCT_REOPEN.json", evidence)
            record.update(status="saved_verified", delivery=stage["delivery"], reopen=pin(leaf/"PRODUCT_REOPEN.json"))
    except Exception:
        record.update(status="failed", error=traceback.format_exc())
        print(record["error"], flush=True)
    finally:
        if owner is not None:
            try:
                record["gui_close"] = REPAIR.r1.closed_owner(owner)
            except Exception:
                record.update(status="cleanup_failed", cleanup_error=traceback.format_exc())
        leaf.mkdir(exist_ok=True)
        record["wall_ns"] = now()-started
        put(leaf/"RESULT.json", record)
        print(case, variant, record["status"], round(record["wall_ns"]/1e9, 3), flush=True)
    return record


def execute(generation, targets):
    source = select("B").product()
    root = ROOT/"engineering"/generation
    root.mkdir(exist_ok=False, parents=True)
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {case_row(k)["asset"]["sha256"]:k for k in CASES}
    support = gui.prepare()
    result = []
    for item in targets:
        case, _, variant = item.partition(":")
        row = experiment(root, case, variant or "positive", gui, support, source)
        result.append(row)
        if row.get("gui_close", {}).get("status")!="pass":
            break
    put(root/"RESULT.json", {"cases":result,"product":source["commit"],"accepted":pin(ACCEPTED),
                            "frozen_visual":pin(VISUAL)})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("targets", nargs="+", choices=(*CASES, "face:zero_budget", "face:missing_reference",
                                                "face:external", "face:revert"))
    args = cli.parse_args()
    execute(args.generation, args.targets)
