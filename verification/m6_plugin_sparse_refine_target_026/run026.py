"""Run the frozen sparse guide and its references via the editable product stdio."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import secrets
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_visible_change_025"))
import run025 as previous
import face025
from face_engineering024 import call

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026")
CONTRACT = "24d3591726119d31c8b4d7983d37d38f5df8f0ac:docs/M6_PLUGIN_SPARSE_REFINE_TARGET_026_TASK.md"
ARCHIVED_025 = ROOT.parent / "M6-PLUGIN-REFINE-VISIBLE-CHANGE-025"
SOURCE = ROOT / "candidate_recovery/src"
SERVICE = previous.service
OLD = previous.last
REPAIR = SERVICE.repair
BASE = SERVICE.BASE
SESSION = "local-refine-026"
need, now, put, read, pin, checked = OLD.need, OLD.now, OLD.put, OLD.read, OLD.pin, OLD.checked


def select():
    previous.ROOT, previous.SESSION = ROOT, SESSION
    previous.select_tree(SOURCE)
    return SERVICE


def configure(leaf, owner, row, source, support):
    settings = deepcopy(row)
    settings["session"] = SESSION
    if row["goal"] != "repair_measured":
        need("measurement" not in settings, "The non-reference lane may only receive public inputs")
    if row["goal"] == "repair_sparse":
        need("sparse_targets" in settings, "The read/edit scope must be armed with the public guide directory")
    config = OLD.config(leaf, owner, settings, source, support)
    data = read(config)
    local = data["local_refine"]
    local["visual"]["first_view_set"] = "visible_change"
    if row["goal"] == "repair_sparse":
        bank = row["sparse_targets"]
        local["sparse_targets"] = bank if "guides" in bank else read(checked(bank))
        need("measurement" not in local, "Sparse candidate received complete reference inputs")
    target = leaf / "LIVE_026.json"
    put(target, data)
    return target


def arm(row, goal):
    public = {k: row[k] for k in ("id", "asset", "registration", "visual")}
    public.update(goal=goal, limits={"strengths": ["moderate"], "attempts": 1})
    if goal == "repair_sparse":
        public["sparse_targets"] = row["sparse_targets"]
        if "target_id" in row:
            public["target_id"] = row["target_id"]
    if goal == "repair_measured":
        public["measurement"] = row["measurement"]
    return public


def boot(folder, row, source, support, gui):
    folder.mkdir(parents=True, exist_ok=False)
    checked(row["asset"])
    owner = gui.Owned(folder/"native", row["asset"], support,
                      {"cycle_id": ROOT.name, "status": "available", "token": secrets.token_hex(16)})
    return owner


def request(rpc, leaf, tag, op, **args):
    response, is_error = call(rpc, leaf, tag, op, **args)
    need(not is_error, f"{tag} returned {response.get('error', response.get('status'))}")
    return response


def ordinary_view(rpc, leaf, selected, tag, **kwargs):
    result, envelope = REPAIR.r1.raw_call(rpc, "view_preview", preview_ref=selected, **kwargs)
    if envelope.get("isError"):
        put(leaf/(tag+"_ERROR.json"), result)
        raise ValueError(f"Actual view rejected: {result.get('error')}")
    verified = previous.publication(envelope, leaf/tag, selected)
    put(leaf/(tag+".json"), verified)
    return verified


def stage(rpc, owner, leaf, row, reg, unchanged, expected):
    setup = OLD.scope(rpc, row, reg)
    put(leaf/"SCOPE.json", setup)
    bound = setup["bound"]
    scope = bound["scope_ref"]
    args = {"scope_ref": scope, "edit": row["goal"], "strength": "moderate"}
    measure_args = {"scope_ref": scope}
    if row["goal"] == "lift_dent":
        args["direction"] = "surface_outward"
    measure_op = "measure"
    if row["goal"] == "repair_sparse":
        measure_op = "measure_sparse"
        if "target_id" in row:
            args["target_id"] = measure_args["target_id"] = row["target_id"]
        if expected is None:
            _, stale = call(rpc, leaf, "WRONG_ACTIVE_REF_BEFORE", "measure_sparse", **measure_args,
                            preview_ref="local-refine-preview:other-saved-draft")
            need(stale, "Another draft identity measured the original")
    before = request(rpc, leaf, "BEFORE_READ", measure_op, **measure_args)
    result, is_error = call(rpc, leaf, "PREVIEW", "preview", **args)
    details = {"scope": bound, "before": before, "preview": result}
    if is_error or result["status"] != "previewed":
        preserved = BASE.probe(owner, leaf, "AFTER_STOP", reg["object_name"]) == unchanged
        need(preserved and not list((leaf/"delivery").glob("*.blend")), "Refused probe changed state")
        return {**details, "status": "kept_original", "preserved_exactly": preserved,
                "rejection_expected": not is_error and expected == result.get("reason")}
    selected = result["preview_ref"]
    need(result["base_geometry_sha256"] == bound["base_geometry_sha256"]
         and 0 < result["maximum_displacement_mm"] <= bound["strength_caps_mm"]["moderate"],
         "Wrong approved base or displacement")
    reading = request(rpc, leaf, "ACTIVE_READ", measure_op, **measure_args, preview_ref=selected)
    need(reading["evaluated_geometry_sha256"] == result["evaluated_geometry_sha256"],
         "Measured live draft differs from proposed geometry")
    if row["goal"] == "repair_sparse":
        _, stale = call(rpc, leaf, "WRONG_ACTIVE_REF_AFTER", "measure_sparse", **measure_args,
                        preview_ref="local-refine-preview:other-saved-draft")
        need(stale, "Another draft identity measured the current preview")
    review = request(rpc, leaf, "REVIEW", "review", preview_ref=selected)
    details.update(current=reading, review=review)
    safe = face025.protection(review)
    if not safe or expected is not None:
        if not safe:
            _, error = call(rpc, leaf, "DENIED_COMMIT", "commit",
                            **BASE.commit_request(result, review, "unsafe-026"))
            need(error, "Failed physical check accepted a commit")
        reverted = request(rpc, leaf, "REVERT", "revert", preview_ref=selected)
        need(reverted["base_evaluated_geometry_exact"]
             and BASE.probe(owner, leaf, "AFTER_REVERT", reg["object_name"]) == unchanged,
             "Protected restoration did not match source")
        return {**details, "status": "required_checks_refused" if not safe else "unexpected_change_reverted",
                "preserved_exactly": True}
    views = ordinary_view(rpc, leaf, selected, "FIRST_VIEW")
    need(views["body"]["evaluated_geometry_sha256"] == result["evaluated_geometry_sha256"],
         "First actual pixels were from another draft")
    complete = ordinary_view(rpc, leaf, selected, "COMPLETE_VIEW", view_set="complete")
    op = "engineering-026"
    saved = request(rpc, leaf, "SAVE", "commit", **BASE.commit_request(result, review, op))
    delivery = pin(Path(saved["path"]))
    need(saved["status"] == "saved" and saved["saved_sha256"] == delivery["sha256"],
         "Ordinary save did not bind actual files")
    return {**details, "status": "saved", "views": views, "full_views": complete,
            "operation_id": op, "vertices": bound["vertex_count"], "delivery": delivery, "save_receipt": saved}


def run_lane(row, parent, name, goal, source, gui, support, expected=None):
    leaf = parent/name
    t0 = now()
    owner = None
    record = {"lane": name, "goal": goal, "model_sessions": 0, "status": "failed"}
    row = arm(row, goal)
    try:
        owner = boot(leaf,row,source,support,gui)
        reg = read(checked(row["registration"]))
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        config = configure(leaf, owner, row, source, support)
        before = BASE.probe(owner, leaf, "NATIVE_ORIGINAL", reg["object_name"])
        with REPAIR.r1.client(leaf/"ordinary", config, source["identity"]) as rpc:
            put(leaf/"TOOLS.json", rpc.rpc("tools/list", {}))
            result = stage(rpc, owner, leaf, row, reg, before, expected)
        put(leaf/"STAGE.json", result)
        record["stage"] = pin(leaf/"STAGE.json")
        pid = owner.pid
        record["gui_close"] = REPAIR.r1.closed_owner(owner)
        owner = None
        if result["status"] == "saved":
            with REPAIR.r1.client(leaf/"ordinary_reopen", config, source["identity"]) as rpc:
                proof = REPAIR.verify_after_close(rpc, leaf, result, reg, pid)
            put(leaf/"PRODUCT_REOPEN.json", proof)
            record.update(status="saved_verified", reopen=pin(leaf/"PRODUCT_REOPEN.json"), delivery=result["delivery"])
        else:
            record["status"] = result["status"]
            record["rejection_expected"] = result.get("rejection_expected")
    except Exception:
        record["error"] = traceback.format_exc()
        print(record["error"], flush=True)
    finally:
        if owner is not None:
            try:
                record["gui_close"] = REPAIR.r1.closed_owner(owner)
            except Exception:
                record.update(status="cleanup_failed", cleanup_error=traceback.format_exc())
        record["wall_ns"] = now()-t0
        put(leaf/"RESULT.json", record)
        print(name, record["status"], round(record["wall_ns"]/1e9,3), flush=True)
    return record


def replay_args(row, parent, source, gui, support):
    """Replay the four 025 argument shapes on a separately bound equivalent live draft."""
    last = read(ARCHIVED_025/"runtime/formal_audit_001/AUDIT.json")["slots"][-1]
    historical = [c["arguments"] for c in last["audit"]["product_calls"] if c["error"]]
    need([a["op"] for a in historical] == ["view_preview", "preview", "preview", "preview"],
         "Archived source is not the exact four calls")
    leaf = parent/"argument_replay"
    row = arm(row, "repair_measured")
    row["limits"] = {"strengths": ["light", "moderate"], "attempts": 2}
    owner = None
    result = {"status": "failed", "checked": [], "model_sessions": 0}
    t0 = now()
    try:
        owner = boot(leaf,row,source,support,gui)
        reg = read(checked(row["registration"]))
        REPAIR.prepare_owner(owner, leaf, reg["object_name"])
        config = configure(leaf, owner, row, source, support)
        with REPAIR.r1.client(leaf/"ordinary", config, source["identity"]) as rpc:
            bound = OLD.scope(rpc,row,reg)["bound"]
            scope = bound["scope_ref"]
            direct = {"scope_ref": scope, "edit": "repair_measured"}
            light = request(rpc,leaf,"LIGHT","preview",**direct,strength="light")
            current = light["preview_ref"]
            original = BASE.probe(owner,leaf,"BEFORE_INVALID",reg["object_name"])
            verdict = request(rpc,leaf,"LIGHT_REVIEW","review",preview_ref=current)
            for index, archived in enumerate(historical,1):
                live = {**archived,"session_id":SESSION,"scope_ref":scope}
                if "preview_ref" in archived:
                    # Deliberate experimental rebinding of the archived request to the
                    # equivalently reproduced light state. The product only sees live tokens.
                    live["preview_ref"] = current
                if "review_ref" in archived:
                    live["review_ref"] = verdict["review_ref"]
                op = live.pop("op")
                rejected, is_error = call(rpc, leaf, f"BAD_{index}", op, **live)
                need(is_error and rejected["error"] == "local_refine_operation_arguments_invalid"
                     and rejected["writes"] == 0, "Historical malformed request was not a no-write refusal")
                follow = next(iter(rejected["next_requests"].values()))
                details = {"archived":archived,"live":{"op":op,**live},"next_request":follow}
                if "preview_ref" in follow:
                    need(follow["preview_ref"] == live["preview_ref"], "The response rewrote a draft identity")
                    body, err = call(rpc,leaf,f"NEXT_{index}",**follow)
                    need(not err and body["evaluated_geometry_sha256"]==light["evaluated_geometry_sha256"],
                         "Suggested current-draft read did not return the original light trial")
                    details["next_read"] = body["status"]
                result["checked"].append(details)
            need(BASE.probe(owner,leaf,"AFTER_INVALID",reg["object_name"]) == original
                 and not list((leaf/"delivery").glob("*.blend")), "Failed arguments altered the actual scene")
            stale, is_error = call(rpc,leaf,"STALE_BAD","view_preview", scope_ref=scope,
                                   preview_ref="local-refine-preview:archived-foreign-draft", view_set="detail")
            follow = stale["next_requests"]["view_draft"]
            need(is_error and follow["preview_ref"]=="local-refine-preview:archived-foreign-draft",
                 "Bad reply automatically relabelled an old draft")
            _, is_error = call(rpc,leaf,"STALE_FOLLOW",**follow)
            need(is_error, "A different preview should remain stale")
            request(rpc,leaf,"RESTORE","revert",preview_ref=current)
            for index, item in enumerate(result["checked"],1):
                if "next_read" not in item:
                    # Caller explicitly returned to the original before asking to measure it.
                    original_read, err = call(rpc,leaf,f"NEXT_{index}",**item["next_request"])
                    need(not err and original_read["evaluated_geometry_sha256"]==bound["base_geometry_sha256"],
                         "Suggested reference-origin read was not executable")
                    item["next_read"] = original_read["status"]
            fixed = request(rpc,leaf,"ACTUAL_NEXT","preview",**direct,strength="moderate")
            need(fixed["status"]=="previewed", "Proper next request did not make the original next trial")
            request(rpc,leaf,"FINAL_RESTORE","revert",preview_ref=fixed["preview_ref"])
            need(not list((leaf/"delivery").glob("*.blend")), "Replay exercise produced a delivery")
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failed", cleanup_error=traceback.format_exc())
        result["wall_ns"]=now()-t0
        put(leaf/"RESULT.json",result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "lane", "arguments"))
    parser.add_argument("--commit")
    parser.add_argument("--row", type=Path)
    parser.add_argument("--generation")
    parser.add_argument("--lane")
    parser.add_argument("--goal", choices=("repair_sparse", "repair_measured", "lift_dent"))
    parser.add_argument("--expected")
    parser.add_argument("--target-id")
    args = parser.parse_args()
    select()
    if args.mode == "export":
        SERVICE.stage_source(args.commit)
    else:
        source = SERVICE.product()
        row = read(args.row)
        if args.target_id is not None:
            row["target_id"] = args.target_id
        gui = BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]:row["id"]}
        support = gui.prepare()
        parent = ROOT/"engineering"/args.generation
        if args.mode == "arguments":
            replay_args(row, parent, source, gui, support)
        else:
            run_lane(row, parent, args.lane, args.goal, source, gui, support, args.expected)
