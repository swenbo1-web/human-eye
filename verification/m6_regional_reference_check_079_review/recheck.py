"""Independent review of frozen 079 images, native geometry, ordinary calls and cleanup."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079"
NATIVE = ROOT / "engineering/p04/B_artec"
FORMAL = ROOT / "consumer/formal_001"
INVENTORY = "74c712d26f5a5a703fa738a2f160a31206db9b4e8e608253d6116fa4e8fdf221"
CAL = runpy.run_path(str(HERE.parent / "m6_regional_reference_check_079_preflight/check_regions.py"))
CHECK = CAL["CHECK"]


def read(path):
    return json.loads(path.read_bytes())


def record_frame(location):
    with Path(location["path"]).open("rb") as stream:
        stream.seek(location["offset"])
        return json.loads(stream.readline())


def short_readback(body):
    result={k:body[k] for k in ("feature","feature_comparison","transfer","geometry_edit_authorized")}
    for role in ("target","reference"):
        end=body[role]
        history=end["same_location_history"]
        witnesses=[w for w in end["witnesses"] if w.get("comparison_code") in ("+","-","~")]
        result[role]={"selection":end["selection"],"source":end["source"],"coverage":end["coverage"],
                      "history_status":history["status"],"missing":history["correspondence_missing_reason"],
                      "signed_outward_mm_range":history["signed_outward_mm_range"],
                      "section":{k:end["section"].get(k) for k in ("status","covered","stations","value","unit")},
                      "observed_change_witness":next(({k:w.get(k) for k in ("pixel","mate_image_ref","mate_pixel","signed_outward_mm")}
                                                       for w in witnesses),None)}
    return result


def checked_entry(entry):
    return CHECK(Path(entry["path"]), entry["sha256"])


def check_regions():
    catalog = CAL["OLD"]["RUN"] / "gallery/GALLERY.json"
    prior = read(HERE.parent / "m6_regional_reference_check_079_preflight/CALIBRATION.json")
    sources = read(CHECK(catalog, prior["gallery_sha256"]))["cases"]["artec"]["sources"]
    views, slots, allowed = {}, {}, {}
    triangles = None
    for name, source in sources.items():
        assert source["rendered_meshes"] == [source["object_name"]] and source["units_m"] == 1.
        with np.load(checked_entry(source["native"]), allow_pickle=False) as mesh:
            if triangles is None:
                triangles = mesh["triangles"]
            else:
                assert np.array_equal(triangles, mesh["triangles"])
            xyz, slots[name], allowed[name] = mesh["world"], mesh["material_slots"], source["skin_material_slots"]
        for camera in ("front", "oblique"):
            views[name, camera] = CAL["ProjectedSurface"](xyz, triangles, source["views"][camera])
    def sample(x, y):
        return CAL["read_material"]([x, y], views, slots, allowed, triangles, np.array([0., 0., 1.]), 1000.)
    ordinary = read(NATIVE / "REPLAY_B_TWO_BOXES.json")["value"]
    checks = {}
    for role in ("target", "reference"):
        region = ordinary[role]
        x0, y0, x1, y1 = prior["regions"][role]["box_inclusive_px"]
        rows, values = [], []
        for y in np.linspace(y0, y1, 9):
            codes = []
            for x in np.linspace(x0, x1, 9):
                hit = sample(x, y)
                if hit is None:
                    codes.append("?")
                    continue
                signed = -hit[1]  # current minus historical
                values.append(signed)
                codes.append("-" if signed < -.021 else "+" if signed > .021 else "=")
            rows.append("".join(codes))
        assert rows == region["sample_grid"]["rows_top_to_bottom"]
        assert abs(max(abs(v) for v in values) - region["same_location_history"]["maximum_displacement_mm"]) < .00001
        checks[role] = {"attempted": 81, "paired": len(values), "unknown": 81-len(values),
                        "inward": sum(v < -.021 for v in values), "lowest_signed_mm": min(values)}
    checks["reported_formal_positions"] = {}
    for label, xy in (("B_changed", [1002.5, 563.75]), ("A_chosen", [996, 571]), ("A_named_concentration", [1000, 520])):
        hit = sample(*xy)
        checks["reported_formal_positions"][label] = None if hit is None else {
            "pixel": xy, "triangle": hit[0], "current_minus_historical_mm": -hit[1]}
    wind = read(ROOT / "engineering/p03/B_wind/WIND_LATERAL.json")["value"]
    checks["wind_paired"] = {r: wind[r]["coverage"]["paired_same_material_location"] for r in ("target","reference")}
    return checks


def area_above(linear_values, threshold):
    """Area fraction above a scalar threshold on each triangle, from similar triangles."""
    low, mid, high = np.sort(linear_values, axis=1).T
    fraction = np.zeros(len(low))
    fraction[low > threshold] = 1.
    cut = (low <= threshold) & (threshold < mid)
    fraction[cut] = 1. - (threshold-low[cut])**2 / ((mid[cut]-low[cut]) * (high[cut]-low[cut]))
    cut = (mid <= threshold) & (threshold < high)
    fraction[cut] = (high[cut]-threshold)**2 / ((high[cut]-mid[cut]) * (high[cut]-low[cut]))
    return fraction


def trial_geometry():
    old = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"
    fixture = read(old / "artec_input/INPUT.json")
    shape = fixture["expression_repair"]
    bind = read(old / "p/c02/continuous/CURRENT_BIND.json")["value"]
    with np.load(checked_entry(shape["references"][0]), allow_pickle=False) as z:
        good, faces = z["world_mm"], z["faces"]
    states = {}
    for state in ("BEFORE", "PREVIEW", "RESTORED"):
        with np.load(NATIVE / f"ACTUAL_NATIVE_{state}.npz", allow_pickle=False) as z:
            assert np.array_equal(faces,z["faces"])
            states[state] = z["world_mm"]
    before, after = states["BEFORE"], states["PREVIEW"]
    with np.load(checked_entry(read(checked_entry(fixture["input_details"]))["real_arrays"]), allow_pickle=False) as z:
        assert np.array_equal(before, z["current_mesh_xyz"] * 1000)
    assert np.array_equal(before, states["RESTORED"])
    changed = np.any(before != after, axis=1)
    dose = np.linalg.norm(after-before, axis=1)
    initial_damage = np.any(before != good, axis=1)
    licensed = np.isin(np.arange(len(before)), shape["licensed"])
    patch = initial_damage[faces].any(axis=1) & licensed[faces].all(axis=1) & ~np.isin(faces, bind["source_vertices"]).any(axis=1)
    surface = faces[patch]
    x,y,z = good[surface].transpose(1,0,2)
    area = np.linalg.norm(np.cross(y-x,z-x),axis=1)/2
    tol = fixture["metric"]["repeat_mm"]
    result = {}
    for label,mesh in (("before",before),("preview",after)):
        error = ((mesh-good) @ shape["direction"])[surface]
        edge_midpoint_errors = (error + np.roll(error,1,axis=1))/2
        rms = np.sqrt(np.average((edge_midpoint_errors**2).mean(axis=1),weights=area))
        result[label] = {"rms_mm": float(rms), "inward_excess_mm2": float(area @ area_above(-error,tol)),
                         "outward_excess_mm2": float(area @ area_above(error,tol))}
    protection = read(NATIVE / "EXPLICIT_CLEAR_SOURCE_BIND.json")["value"]["hard_protected_vertices"]
    result.update(scored_faces=len(surface), measured_area_mm2=float(area.sum()),
                  moved=int(changed.sum()), summed_displacement_mm=float(dose.sum()), peak_mm=float(dose.max()),
                  previously_normal_in_license=int((licensed & ~initial_damage).sum()),
                  moved_previously_normal=int((changed & ~initial_damage & licensed).sum()),
                  moved_outside_license=int((changed & ~licensed).sum()),
                  hard_protected_moves={role:int(changed[indices].sum()) for role,indices in protection.items()},
                  restored_exact=True)
    summary = read(NATIVE / "UNALTERED_524_FACES_SCORE.json")
    for role,key in (("before","before"),("preview","actual")):
        assert abs(result[role]["rms_mm"]-summary[key]["rms_mm"]) < 1e-9
        assert abs(result[role]["inward_excess_mm2"]-summary[key]["excess_inward_area_mm2"]) < 1e-8
    return result


def formal_slot(slot):
    root = FORMAL / slot
    turns = [read(root / f"turn_{i}/TURN.json") for i in (1,2)]
    turn_ids = [t["turn_id"] for t in turns]
    with (root / "app_protocol/TX.jsonl").open("rb") as stream:
        starts = [x for x in map(json.loads,stream) if x.get("method")=="turn/start"]
    assert len(starts) == 2 and turns[0]["status"] == turns[1]["status"] == "pass"
    with sqlite3.connect((root/"BUDGET.sqlite").resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        rows = db.execute("""SELECT ordinal,execution_id,wrapper_pid,request_id,admitted,wire_sent_ns,
                             wire_returned_ns,model_group_id FROM requests JOIN attempts_r1
                             ON sequence=relay_sequence ORDER BY ordinal""").fetchall()
    inputs,outputs = {},{}
    for process in (root/"service_wire").iterdir():
        pid = int(process.name)
        with (process/"IN.jsonl").open("rb") as stream:
            for row in map(json.loads,stream):
                if row.get("method") == "tools/call":
                    inputs[pid,str(row["id"])] = row["params"]
        with (process/"OUT.jsonl").open("rb") as stream:
            for row in map(json.loads,stream):
                key = pid,str(row.get("id"))
                if key in inputs:
                    outputs[key] = row
    by_turn = [{"returned":0,"denied":0} for _ in turns]
    errors,success,groups = Counter(),{},set()
    regional_text={}
    ordinary_excerpt=None
    duplicate_bytes=0
    request_diagnostics=[]
    for ordinal,exec_id,pid,req,admit,tx,rx,group in rows:
        key=pid,req
        meta=inputs[key]["_meta"]
        assert meta["callId"] == exec_id
        turn=turn_ids.index(meta["x-codex-turn-metadata"]["turn_id"])
        if not admit:
            assert tx is None and rx is None and key not in outputs
            by_turn[turn]["denied"]+=1
            continue
        assert key in outputs and tx <= rx
        by_turn[turn]["returned"]+=1
        args=inputs[key]["arguments"]
        out=outputs[key]["result"]
        if out["isError"]:
            body=json.loads(out["content"][0]["text"])
            reason=body.get("error") or body.get("reason") or "product_error"
            if not isinstance(reason,str):
                reason="product_error"
            errors[reason]+=1
            if reason=="guided_reference_read_exact_original_images_first":
                groups.add(group)
        elif args.get("op")=="compare_reference":
            body_text=out["content"][0]["text"]
            body=json.loads(body_text)
            if body.get("status")=="regional_reference_compared":
                signature=json.dumps(args,sort_keys=True)
                if signature in success:
                    duplicate_bytes+=len(body_text.encode())
                success[signature]=success.get(signature,0)+1
                regional_text[ordinal]=body_text
                request_diagnostics.append({"ordinal":ordinal,"bytes":len(body_text.encode()),
                    "both_roles_in_current_image":args["target"]["image_ref"]==args["reference"]["image_ref"],
                    "explicit_next_point":any("compare_these_points_if_selected" in v for v in body.get("next_actions",{}).values() if isinstance(v,dict))})
                if (slot,ordinal) in (("artec_B",13),("wind_B",6)) and ordinary_excerpt is None:
                    excerpt=short_readback(body)
                    ordinary_excerpt={"ordinal":ordinal,"full_reply_bytes":len(body_text.encode()),
                        "excerpt_bytes":len(json.dumps(excerpt,separators=(",",":"),ensure_ascii=False).encode()),
                        "scope":"offline field selection from one actual formal reply", "values":excerpt}
    assert len(inputs)==len(rows) and len(outputs)==sum(t["returned"] for t in by_turn)
    sig=[]
    for phase in ("BEFORE","AFTER"):
        raw=read(root/f"NATIVE_{phase}_APP.json")["response"]["result"]["result"]
        sig.append(json.loads(raw.split("SIGNATURE=",1)[1]))
    for name in ("state_sha256","shape_key_sha256","points_sha256"):
        assert sig[0][name]==sig[1][name]
    visible_exact=set()
    projections=[]
    if slot=="artec_B":
        measured={n:json.loads(text) for n,text in regional_text.items()}
        with (root/"app_protocol/RX.jsonl").open("rb") as stream:
            for frame in map(json.loads,stream):
                item=frame.get("params",{}).get("item",{})
                if frame.get("method")!="rawResponseItem/completed" or item.get("type")!="custom_tool_call_output":
                    continue
                for block in item.get("output",[]):
                    if not isinstance(block,dict) or block.get("type")!="input_text":
                        continue
                    raw=block["text"]
                    if "regional_reference_compared" not in raw:
                        continue
                    visible_exact.update(n for n,t in regional_text.items() if t in raw)
                    if not raw.startswith('{"name":'):
                        continue
                    view=json.loads(raw)
                    candidates=[n for n,reply in measured.items() if (
                        view["feature"]==reply["feature"]
                        and view["target_coverage"]==reply["target"]["coverage"]
                        and view["history"]==reply["target"]["same_location_history"]
                        and view["grid"]==reply["target"]["sample_grid"]
                        and view["reference_section"]==reply["reference"]["section"])]
                    assert candidates
                    projections.append({"designation":view["name"],"feature":view["feature"],"matching_ordinary_ordinals":candidates})
        assert len(visible_exact)==2 and len(projections)==4
    final_hashes=[hashlib.sha256((root/f"turn_{i}/FINAL.txt").read_bytes()).hexdigest() for i in (1,2)]
    snapshots=[]
    for blend in (root/"delivery").rglob("*.blend"):
        request=read(blend.parent/"RENDER_REQUEST.json")
        render=read(blend.parent/"RENDER_PROCESS.json")
        assert Path(request["snapshot_path"])==blend and render["reaped"] and render["exit_code"]==0
        CHECK(blend,render["snapshot_sha256"])
        snapshots.append(blend.relative_to(root).as_posix())
    return {"turns":by_turn,"actual_service_returns":len(outputs),"attempts":len(rows),"service_errors":dict(errors),
            "missing_original_request_groups":len(groups),"successful_regional_requests":sum(success.values()),
            "distinct_successful_regional_arguments":len(success),"repeated_success_reply_text_bytes":duplicate_bytes,
            "regional_reply_sizes":request_diagnostics,"Artec_B_model_input_exact_regional_ordinals":sorted(visible_exact),
            "Artec_B_model_input_selected_fields":projections,"formal_final_text_sha256":final_hashes,
            "ordinary_reply_excerpt":ordinary_excerpt,
            "private_render_snapshots":snapshots,"model_saved_blend_files":0,
            "terminal_inputs_outputs":turns[-1]["token_usage"][-1]["tokenUsage"]["total"],
            "native_unchanged":True,"wall_s":read(root/"RESULT.json")["wall_ns"]/1e9}


def smoke():
    receipt=read(ROOT/"consumer/q2_smoke_001/QUALIFIED_RECOVERED.json")["second_turn_exact_receipts"][0]
    req,reply,app=[record_frame(receipt[k]) for k in ("raw_service_in","raw_service_out","raw_app_receipt")]
    item=app["params"]["item"]
    assert req["id"]==reply["id"] and req["params"]["_meta"]["callId"]==item["id"]==receipt["execution_id"]
    assert req["params"]["_meta"]["x-codex-turn-metadata"]["turn_id"]==app["params"]["turnId"]==receipt["turn_id"]
    body=reply["result"]["content"][0]["text"].encode()
    assert body==item["result"]["content"][0]["text"].encode()
    return {"bytes":len(body),"sha256":hashlib.sha256(body).hexdigest(),"service_equals_app":True}


def storage():
    inventory=read(CHECK(ROOT/"RAW_INVENTORY.json",INVENTORY))
    seen=set()
    for row in inventory["files"]:
        path=(ROOT/row["relative"]).resolve()
        assert path.is_relative_to(ROOT) and path not in seen and path.stat().st_size==row["bytes"]
        CHECK(path,row["sha256"])
        seen.add(path)
    cleanup=ROOT/"cleanup_079_receipts"
    receipt=read(cleanup/"CLEANUP_RESULT.json")
    with (cleanup/"ACTUAL_DELETIONS.jsonl").open("rb") as stream:
        deleted=[r["file"] for r in map(json.loads,stream)]
    assert len({r["relative"] for r in deleted})==len(deleted) and all(not (ROOT/r["relative"]).exists() for r in deleted)
    counts=receipt["counts"]
    assert len(deleted)==counts["before"]["files"]-counts["after"]["files"]
    released=sum(r["bytes"] for r in deleted)
    assert released==counts["before"]["bytes"]-counts["after"]["bytes"]
    files=receipt["reopened"]+receipt["reopened_shared_read_only_links"]
    for f in files:
        with Image.open(CHECK(Path(f["path"]), f["receipt"]["sha256"])) as image:
            image.load()
            assert list(image.size)==f["dimensions"]
    comparison={}
    for key in ("before","preview"):
        path=next(Path(r["path"]) for r in files if Path(r["path"]).name.startswith("closeup-"+key+"-"))
        with Image.open(path) as image:
            comparison[key]=np.asarray(image.convert("RGB"),dtype=np.int16)
    delta=np.abs(comparison["before"]-comparison["preview"]).max(axis=2)
    ports={read(f)["port_ownership"]["port"] for f in ROOT.rglob("OWNERSHIP.json")}
    return {"inventory_sha256":INVENTORY,"verified_files":len(seen),"verified_bytes":sum(r["bytes"] for r in inventory["files"]),
            "removed_files":len(deleted),"removed_logical_bytes":released,"redecoded_local_and_shared":[len(receipt["reopened"]),len(receipt["reopened_shared_read_only_links"])],
            "closeup_changed_pixels_ge_4dn":int((delta>=4).sum()),"closeup_pixels":int(delta.size),
            "owned_ports":sorted(ports),"sealed_exit_report":receipt["final_process_check"]}


if __name__ == "__main__":
    formal={s:formal_slot(s) for s in ("artec_B","artec_A","wind_B")}
    print(json.dumps({"regions":check_regions(),"trial_geometry":trial_geometry(),"q2_smoke":smoke(),"formal":formal,
        "actual_formal_returns":sum(v["actual_service_returns"] for v in formal.values()),"storage":storage()},indent=2))
