"""Verify a real editable preview, revoke, save and independently measure its delivery."""
from __future__ import annotations

import argparse
from base64 import b64decode
from pathlib import Path
import secrets
import traceback

import run023 as run


def call(client, folder, tag, op, **args):
    t0 = run.now()
    result, envelope = run.repair.r1.raw_call(client, op, **args)
    run.put(folder/f"{tag}.json", {"business":result, "client_error":envelope["isError"], "wall_ns":run.now()-t0})
    if op == "view_preview" and not envelope["isError"]:
        for row in result["images"]:
            frame = envelope["content"][row["content_index"]]
            raw = b64decode(frame["data"], validate=True)
            path = folder/f"{tag}_{row['role']}.png"
            with path.open("xb") as out:
                out.write(raw)
            run.need(run.pin(path)["sha256"] == row["sha256"], "Preview client PNG differs from authentic draft")
    return result, envelope["isError"]


def execute(generation):
    out = run.ROOT/"runtime"/generation
    out.mkdir(parents=True, exist_ok=False)
    begin = run.now()
    result, owner = {"status":"fail", "start_ns":begin, "model_sessions":0}, None
    try:
        plan = run.read(run.ROOT/"intake/FINAL_MEASUREMENT_PLAN.json")
        row, = [x for x in plan["rows"] if x["id"] == "face_s61_samepose"]
        row["visual"] = run.read(run.ROOT/"intake/ARCHIVED_INPUTS.json")["underfill"]["visual"]
        reg = run.read(run.repair.checked(row["registration"]))
        source = run.product()
        result["product"] = source["commit"]
        gui = run.BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]:row["id"]}
        support = gui.prepare()
        owner = gui.Owned(out/"native", row["asset"], support,
            {"cycle_id":run.ROOT.name,"status":"available","token":secrets.token_hex(16)})
        run.repair.prepare_owner(owner, out, reg["object_name"])
        initial = run.BASE.probe(owner, out, "ORIGINAL_PROBE", reg["object_name"])
        cfg = run.make_config(out, owner, row, source, support)
        with run.repair.r1.client(out/"ordinary", cfg, source["identity"]) as rpc:
            region = run.BASE.observe(rpc, reg)
            data = run.BASE.scope_request(region,reg)
            bound = run.BASE.edit(rpc, "bind", **data)
            scope = bound["scope_ref"]
            dry, error = call(rpc, out, "BASELINE", "measure", scope_ref=scope, measurement_detail="points")
            run.need(not error and dry["status"]=="measured", "Baseline measure failed")
            p1 = run.BASE.preview(rpc, bound, "light")
            light, error = call(rpc, out, "LIGHT", "measure", scope_ref=scope, preview_ref=p1["preview_ref"],
                                measurement_detail="points")
            run.need(not error and light["status"]=="measured", "Preview measure failed")
            shown, error = call(rpc,out,"LIGHT_VIEW","view_preview",preview_ref=p1["preview_ref"],view_set="complete")
            run.need(not error and len(shown["images"])==6, "Editable live full-face comparison failed")
            p2 = run.BASE.preview(rpc, bound, "subtle")
            run.BASE.bad(rpc,out,"EXPIRED_VIEW","view_preview","preview_reference_expired",preview_ref=p1["preview_ref"])
            stale, denied = call(rpc,out,"EXPIRED_MEASURE","measure",scope_ref=scope,preview_ref=p1["preview_ref"])
            run.need(denied and "preview_reference_expired" in str(stale), "Expired draft could still be measured")
            less, error = call(rpc,out,"SUBTLE","measure",scope_ref=scope,preview_ref=p2["preview_ref"],
                               measurement_detail="points")
            run.need(not error and less["status"]=="measured"
                     and dry["target_depth_mm"] > less["target_depth_mm"] > light["target_depth_mm"],
                     "Same-root reduction changed signed depth in the wrong order")
            reverted = run.BASE.edit(rpc,"revert",preview_ref=p2["preview_ref"])
            run.put(out/"REVERT.json",reverted)
            run.need(reverted["base_evaluated_geometry_exact"]
                     and run.BASE.probe(owner,out,"REVERTED_PROBE",reg["object_name"])==initial, "Revert changed original")
            final = run.BASE.preview(rpc, bound, "light")
            proof, error = call(rpc,out,"SELECTED_MEASURE","measure",scope_ref=scope,preview_ref=final["preview_ref"],
                                measurement_detail="points")
            run.need(not error and proof["status"]=="measured" and proof["target_depth_mm"]==light["target_depth_mm"],
                     "Recreated same stroke did not reproduce original preview measurement")
            review = run.BASE.edit(rpc,"review",preview_ref=final["preview_ref"])
            run.put(out/"REVIEW.json",review)
            run.need(review["checks"]["status"]=="pass", "Physical preservation gate does not allow a save")
            chosen = "measure-023-light"
            request = run.BASE.commit_request(final,review,chosen)
            saved = run.BASE.edit(rpc,"commit",**request)
            run.put(out/"SAVE.json",saved)
            artifact = run.pin(Path(saved["path"]))
            run.need(artifact["sha256"]==saved["saved_sha256"],"Saved copy digest differs")
        closing_pid = owner.pid
        result["owner_close"] = run.repair.r1.closed_owner(owner)
        owner = None
        with run.repair.r1.client(out/"ordinary_reopened",cfg,source["identity"]) as client:
            verified = run.repair.verify_after_close(client,out,{"operation_id":chosen,"save_receipt":saved,
                "preview":final,"delivery":artifact,"vertices":bound["vertex_count"]},reg,closing_pid)
            reading, error = call(client,out,"REOPENED_MEASURE","measure",operation_id=chosen)
            run.need(not error and reading["status"]=="measured" and reading["target_depth_mm"]==proof["target_depth_mm"],
                     "Independent operation-id readback did not match exact saved preview")
            compare = ("statistics","reference","coverage","coverage_points")
            run.need(all(reading[key]==proof[key] for key in compare), "Current preview and reopened reference rows differ")
        result.update(status="pass", source=row["asset"], delivery=artifact, signed_mm={
            "baseline":dry["target_depth_mm"],"light":light["target_depth_mm"],"subtle":less["target_depth_mm"],
            "reopened":reading["target_depth_mm"]}, reopen_pid=verified["verification"]["process"]["pid"])
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], flush=True)
    finally:
        if owner is not None:
            try:
                result["owner_close"] = run.repair.r1.closed_owner(owner)
            except Exception:
                result["cleanup_error"] = traceback.format_exc()
        result["end_ns"] = run.now()
        run.put(out/"RESULT.json",result)
    print(result["status"], (result["end_ns"]-begin)/1e9, flush=True)


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("generation")
    args=cli.parse_args()
    run.SOURCE=run.ROOT/"candidate_004"/"src"
    run.connect_helpers()
    execute(args.generation)
