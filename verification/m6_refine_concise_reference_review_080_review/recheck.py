"""Re-read the published 080 recordings. No change to Blender, the runner, or its data."""
from base64 import b64decode
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3

import numpy as np
from PIL import Image


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080")
FORMAL = ROOT / "consumer/formal_001"
FINAL = ROOT / "engineering/b02"
INVENTORY_SHA = "0ece730a7cca0ece0de31456a302c579d70e4e3c4f89859588589a12bf2c6d4d"
FIXTURE = ROOT.parent / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/INPUT.json"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def checked(entry):
    path = Path(entry["path"])
    assert sha(path) == entry["sha256"] and path.stat().st_size == entry["bytes"]
    return path


def capture(root, name):
    return read(root / (name + ".json"))


def tri_fraction(values, limit):
    low, mid, high = np.sort(values, axis=1).T
    fraction = (low > limit).astype(float)
    upper = (mid <= limit) & (limit < high)
    fraction[upper] = (high[upper]-limit)**2 / ((high[upper]-low[upper]) * (high[upper]-mid[upper]))
    lower = (low <= limit) & (limit < mid)
    fraction[lower] = 1 - (limit-low[lower])**2 / ((mid[lower]-low[lower]) * (high[lower]-low[lower]))
    return fraction


def patch_error(faces, healthy, before, draft, config, repeat_mm):
    x, y, z = healthy[faces].transpose(1,0,2)
    area = np.linalg.norm(np.cross(y-x,z-x), axis=1) / 2
    score = {"area_mm2":float(area.sum()), "scored_faces":len(faces)}
    for label, mesh in (("before",before),("draft",draft)):
        error = ((mesh-healthy) @ config["direction"])[faces]
        mids = (error + np.roll(error,1,axis=1)) / 2
        rms = np.sqrt(np.average((mids**2).mean(axis=1), weights=area))
        score[label] = {"rms_mm":float(rms),
                        "inward_above_repeat_mm2":float(area @ tri_fraction(-error,repeat_mm)),
                        "outward_above_repeat_mm2":float(area @ tri_fraction(error,repeat_mm))}
    return score


def native():
    g = FINAL / "B_artec"
    linear = np.array([[0.,1.,3.],[0.,1.,1.]])
    assert np.allclose(tri_fraction(linear,.5),[11/12,.75])
    assert np.allclose(tri_fraction(linear,2.),[1/6,0.])
    fixture = read(FIXTURE)
    config = fixture["expression_repair"]
    with np.load(checked(config["references"][0]), allow_pickle=False) as clean:
        healthy, faces = clean["world_mm"], clean["faces"]
    states = {}
    for key in ("BEFORE", "PREVIEW", "RESTORED"):
        with np.load(g / f"ACTUAL_NATIVE_{key}.npz", allow_pickle=False) as z:
            assert np.array_equal(faces, z["faces"])
            states[key] = z["world_mm"]
    before, draft = states["BEFORE"], states["PREVIEW"]
    assert np.array_equal(before, states["RESTORED"])
    old = ROOT.parent / "M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079/engineering/p04/B_artec"
    for role, mesh in states.items():
        with np.load(old / f"ACTUAL_NATIVE_{role}.npz", allow_pickle=False) as prior:
            assert np.array_equal(prior["world_mm"], mesh) and np.array_equal(prior["faces"], faces)
    delivery = read(ROOT / "ENGINEERING.json")["native_save"]
    cold = delivery["independent_native"]
    checked(cold["source"])
    assert cold["pid"] != delivery["verify_delivery"]["save_receipt"]["saved_host_pid"]
    assert cold["keys"]["toggle_restored_exact"]
    with np.load(checked(cold["native"]), allow_pickle=False) as z:
        assert np.array_equal(z["faces"], faces) and np.array_equal(z["world"] * 1000, draft)
        assert np.array_equal(z["off_world"] * 1000, before)
    bind = capture(g, "BIND_SELECTED_CURRENT_SCOPE")["value"]
    licensed = np.isin(np.arange(len(before)), config["licensed"])
    damaged = np.any(before != healthy, axis=1)
    original = capture(FIXTURE.parent.parent / "p/c02/continuous", "CURRENT_BIND")["value"]
    eligible = licensed[faces].all(axis=1) & damaged[faces].any(axis=1)
    frozen = eligible & ~np.isin(faces,original["source_vertices"]).any(axis=1)
    local = eligible & ~np.isin(faces,bind["source_vertices"]).any(axis=1)
    score = patch_error(faces[frozen], healthy, before, draft, config, fixture["metric"]["repeat_mm"])
    expected = capture(g,"UNALTERED_524_FACES_SCORE")
    for name,key in (("before","before"),("draft","actual")):
        assert abs(score[name]["rms_mm"] - expected[key]["rms_mm"]) < 1e-9
        assert abs(score[name]["inward_above_repeat_mm2"] - expected[key]["excess_inward_area_mm2"]) < 1e-8
    score["current_anchor_excluded_secondary"] = patch_error(faces[local], healthy, before, draft, config, fixture["metric"]["repeat_mm"])
    score["anchors"] = {"frozen_face":original["source_triangle"], "current_face":bind["source_triangle"],
                        "faces_shared_between_scores":int((frozen & local).sum())}
    move = np.any(draft != before, axis=1)
    length = np.linalg.norm(draft-before, axis=1)
    review = capture(g, "ACTUAL_PROTECTION_AND_REVIEW")["value"]["checks"]
    contact = review["contact_and_face_orientation"]
    assert contact["contacts"]["completed"] and contact["contacts"]["new_penetration_count"] == 0
    assert contact["flips"]["fail_count"] == contact["flips"]["unknown_count"] == 0
    assert contact["contacts"]["new_boundary_touch_count"] == contact["contacts"]["unknown_pair_count"] == 0
    score.update(moved=int(move.sum()), dose_mm=float(length.sum()), peak_mm=float(length.max()),
                 healthy_in_scope=int((licensed & ~damaged).sum()), moved_healthy=int((move & licensed & ~damaged).sum()),
                 moved_outside=int((move & ~licensed).sum()), restored_exact=True, equals_079=True, saved_cold_matches=True,
                 protected_moved={k:int(move[indices].sum()) for k,indices in bind["hard_protected_vertices"].items()},
                 checked_changed_faces=contact["flips"]["checked"], new_contact_or_flips=0,
                 fixed_position_changed_corner_normals=review["unchanged_position_changed_corner_normals"],
                 fixed_position_normal_peak_deg=review["max_evaluated_normal_delta_deg_on_fixed_positions"])
    return score


def wire_dict(path):
    with path.open("rb") as fp:
        return {row["id"]:row for row in map(json.loads,fp) if "id" in row}


def engineering():
    summary = {}
    for case, folder, cap in (("artec","B_artec",6956),("wind","B_wind",4089)):
        g = FINAL / folder
        evidence = capture(g,"COLD_REF_ALIASES")
        raw = wire_dict(g/"stdio/RX.jsonl")[evidence["rpc_id"]]["result"]["content"]
        body = json.loads(raw[0]["text"])
        assert not body["geometry_edit_authorized"] and body["writes"] == 0
        assert body == evidence["value"] and len(raw) == 3 and len(raw[0]["text"].encode()) <= cap
        sizes = []
        for entry in body["originals"]:
            data = b64decode(raw[entry["content_index"]]["data"],validate=True)
            assert data == Path(entry["original_link"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == entry["sha256"] and entry["size"] == [1440,1440]
            sizes.append(len(data))
        summary[case] = {"text_utf8":len(raw[0]["text"].encode()),"cap":cap,"png_bytes":sum(sizes),
                         "roles":{role:body[role]["coverage"] for role in ("target","reference")},
                         "repair_direction":body["repair_direction"]}
    g = FINAL / "B_artec"
    cold = capture(g,"COLD_REF_ALIASES")
    warm = capture(g,"WARM_REF_IDS")
    fresh = capture(g,"SAME_SOURCE_EXPLICIT_ORIGINALS")
    assert warm["image_count"]==0 and fresh["images"]==cold["images"]
    assert warm["value"]["target"]["coverage"] == cold["value"]["target"]["coverage"]
    errors = {}
    for name in ("WRONG_SESSION","BAD_VIEW","ACTIVE_ORIGINALS_EXPIRED","COLD_REQUEST_AFTER_FRAME_CHANGED","PRE_BIND_POINT_CREDENTIAL_REFUSED"):
        answer=capture(g,name)
        assert answer["is_error"] and not answer["image_count"]
        errors[name]=answer["value"]["error"]
    fault=capture(ROOT,"PUBLICATION_FAULT_CONTROL")
    assert not fault["point_relation_on_failed_encode"] and not fault["image_publication_on_failed_encode"]
    summary["controls"]={"cold_warm_geometry_equal":True,"explicit_reissue_same_bytes":True,"ordinary_refusals":errors,
                         "encoder_fault_without_image_or_relation_publication":True}
    names = ["EXPLICIT_POINT_SELECTION","LOCATE_SELECTED_CURRENT_MATERIAL","ORDINARY_SOURCE_PERMISSION",
             "BIND_SELECTED_CURRENT_SCOPE","RECOMPARE_AFTER_BIND_SAME_POINTS","ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE",
             "TRIAL_VIA_EXACT_RETURNED_ACTION","SAME_DRAFT_NEUTRAL_ORIGINALS","ACTUAL_PROTECTION_AND_REVIEW","ACTUAL_ROLLBACK"]
    g = FINAL / "B_artec"
    tx, rx = (wire_dict(g/f"stdio/{side}.jsonl") for side in ("TX","RX"))
    steps = [capture(g,n) for n in names]
    for s in steps:
        assert tx[s["rpc_id"]]["params"]["arguments"] == s["request"] and not s["is_error"]
        assert json.loads(rx[s["rpc_id"]]["result"]["content"][0]["text"]) == s["value"]
    select,locate,observe,bind,reconfirm,assess,preview,photos,review,revert = steps
    assert select["request"] == reconfirm["request"] and select["value"]["relation_ref"] != reconfirm["value"]["relation_ref"]
    assert select["value"]["next_actions"]["locate"]["arguments"]["relation_ref"] == locate["request"]["relation_ref"]
    assert bind["value"]["next_actions"]["recompare_selected_points"]["arguments"] == reconfirm["request"]
    assert assess["request"]["relation_ref"] == reconfirm["value"]["relation_ref"]
    assert capture(g,"PRE_BIND_POINT_CREDENTIAL_REFUSED")["is_error"]
    assert assess["value"]["trial_readiness"]["moved_vertex_count"] == 0 and assess["value"]["trial_readiness"]["can_start_reversible_preview"]
    assert assess["value"]["next_actions"]["preview"]["arguments"] == preview["request"]
    preview_id=preview["value"]["preview_ref"]
    assert all(s["request"]["preview_ref"] == preview_id for s in (photos,review,revert))
    assert {im["role"] for im in photos["value"]["images"]} >= {"closeup_before","closeup_preview","portrait_before","portrait_preview"}
    assert all(im["preview_ref"] == preview_id for im in photos["value"]["images"])
    summary["explicit_point_to_revert"] = {"rpc_ids":[s["rpc_id"] for s in steps],"stages":names,
          "preparation_business_calls":6,"first_geometry_change_at_stage":7,
          "different_relation_after_binding":True,"old_relation_refused":True,
          "source_triangle":bind["value"]["source_triangle"],"visible_photos":len(photos["value"]["images"])}
    return summary


def wire(slot):
    with sqlite3.connect((slot/"BUDGET.sqlite").resolve().as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        ledger = db.execute("""SELECT ordinal, execution_id, wrapper_pid, request_id, admitted, wire_sent_ns, wire_returned_ns
                               FROM requests JOIN attempts_r1 ON sequence=relay_sequence ORDER BY ordinal""").fetchall()
    incoming, outgoing = {}, {}
    for proc in (slot/"service_wire").iterdir():
        pid = int(proc.name)
        for i, row in wire_dict(proc/"IN.jsonl").items():
            if row.get("method") == "tools/call":
                incoming[pid,str(i)] = row["params"]
        for i, row in wire_dict(proc/"OUT.jsonl").items():
            if (pid,str(i)) in incoming:
                outgoing[pid,str(i)] = row["result"]
    assert len(incoming) == len(ledger) and len(outgoing) == sum(row[4] for row in ledger)
    calls = []
    for ordinal, execution, pid, request, admitted, sent, returned in ledger:
        key = pid,request
        params = incoming[key]
        assert params["_meta"]["callId"] == execution
        args = params["arguments"]
        row = {"n":ordinal, "turn_id":params["_meta"]["x-codex-turn-metadata"]["turn_id"],
               "tool":params["name"], "args":args, "operation":args.get("op",params["name"]), "returned":returned,
               "images":[], "status":"budget_blocked_before_service", "body":{}, "text":""}
        if admitted:
            result = outgoing[key]
            text = result["content"][0]["text"]
            body = json.loads(text)
            assert sent <= returned
            row.update(body=body,text=text, error=result["isError"],status=body.get("status"))
            for block in result["content"]:
                if block["type"] == "image":
                    row["images"].append(hashlib.sha256(b64decode(block["data"],validate=True)).hexdigest())
        else:
            assert ordinal == 19 and key not in outgoing and returned is None and sent is None
        calls.append(row)
    return calls


def formal(slot_name):
    root = FORMAL / slot_name
    turns = [capture(root/f"turn_{n}","TURN") for n in (1,2)]
    ids = [t["turn_id"] for t in turns]
    assert len(set(ids)) == 2 and all(t["status"] == "pass" for t in turns)
    starts = [r for r in map(json.loads,(root/"app_protocol/TX.jsonl").read_bytes().splitlines()) if r.get("method")=="turn/start"]
    prompts = [capture(root/f"turn_{n}","PROMPT")["input"][0]["text"] for n in (1,2)]
    assert len(starts) == 2 and [r["params"]["input"][0]["text"] for r in starts]==prompts
    calls = wire(root)
    assert all(r["turn_id"] in ids for r in calls)
    region = [r for r in calls if r["status"] == "regional_reference_compared"]
    raw_times = {t["offset"]:t["at_ns"] for t in map(json.loads,(root/"app_protocol/RX_TIMES.jsonl").read_bytes().splitlines())}
    images, seen, usage = [], {}, {}
    first_body_by_role = {}
    slots_needed = ("current","historical")
    gallery = ROOT.parent / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery"
    character,view = ("wind","oblique") if slot_name=="wind_B" else ("artec","front")
    originals = {sha(gallery/character/source/(view+".png")) for source in slots_needed}
    with (root/"app_protocol/RX.jsonl").open("rb") as fp:
        while True:
            pos = fp.tell()
            line = fp.readline()
            if not line:
                break
            frame = json.loads(line)
            params = frame.get("params",{})
            method = frame.get("method")
            if method=="thread/tokenUsage/updated" and params.get("turnId") in ids:
                usage[params["turnId"]]=params["tokenUsage"]["total"]
            item=params.get("item",{})
            if method!="rawResponseItem/completed" or item.get("type")!="custom_tool_call_output":
                continue
            turn = params.get("turnId")
            assert turn in ids
            at = raw_times[pos]
            for block in item.get("output",[]):
                if not isinstance(block, dict):
                    continue
                if block["type"] == "input_image":
                    prefix, coded = block["image_url"].split(",",1)
                    assert prefix == "data:image/png;base64"
                    image_sha = hashlib.sha256(b64decode(coded,validate=True)).hexdigest()
                    assert any(r["returned"] and r["returned"]<=at and image_sha in r["images"] for r in calls)
                    images.append((at,image_sha))
                if block["type"] == "input_text" and "regional_reference_compared" in block["text"]:
                    for r in region:
                        if r["turn_id"]!=turn or r["returned"]>at or r["text"] not in block["text"]:
                            continue
                        seen.setdefault(r["n"],at)
                        for role in ("target","reference"):
                            end=r["body"][role]
                            box=end["selection"]["box"]
                            first_body_by_role.setdefault((box["x1"],box["y1"]),at)
    assert set(usage)==set(ids)
    timings = {h:min(t for t,digest in images if digest==h) for h in originals}
    assert len(first_body_by_role)==2
    start=turns[0]["posted_ns"]
    as_sec=lambda t:round((t-start)/1e9,3)
    before = capture(root,"NATIVE_BEFORE_APP")["response"]["result"]["result"].split("SIGNATURE=",1)[1]
    after = capture(root,"NATIVE_AFTER_APP")["response"]["result"]["result"].split("SIGNATURE=",1)[1]
    sig_before, sig_after = json.loads(before), json.loads(after)
    assert all(sig_before[k]==sig_after[k] for k in ("points_sha256","shape_key_sha256","state_sha256"))
    saved_files = []
    for blend in (root/"delivery").rglob("*.blend"):
        request_file = blend.parent/"RENDER_REQUEST.json"
        if request_file.exists() and Path(read(request_file)["snapshot_path"]) == blend:
            render = capture(blend.parent,"RENDER_PROCESS")
            assert sha(blend) == render["snapshot_sha256"] and render["exit_code"]==0
        else:
            saved_files.append(blend)
    draft_images = {digest for r in calls if r["operation"]=="view_preview" and r["body"].get("preview_ref")
                    for digest in r["images"]}
    links = {}
    for n in (1,2):
        final = (root/f"turn_{n}/FINAL.txt").read_text(encoding="utf8")
        links[n] = [Path(path).as_posix() for path in re.findall(r"\]\(([^)\n]+\.png)\)",final,re.IGNORECASE)]
        for path in links[n]:
            assert sha(Path(path)) in {digest for _,digest in images}
            with Image.open(path) as im:
                im.load()
    brief=[]
    for r in calls:
        entry={"ordinal":r["n"],"question":ids.index(r["turn_id"])+1,"operation":r["operation"],
               "feature":r["args"].get("feature"),"status":r["status"]}
        b=r["body"]
        if r["status"]=="error":
            entry["error"]=b.get("error")
        for k in ("relation_phase","source_triangle"):
            if k in b:
                entry[k]=b[k]
        if "trial_readiness" in b:
            entry["assessment_basis"]=b["trial_readiness"].get("reference_basis")
            entry["preview_available"]=b["trial_readiness"]["can_start_reversible_preview"]
        brief.append(entry)
    if slot_name=="artec_B":
        first_bound, after_bound = calls[12],calls[17]
        assert first_bound["args"]==after_bound["args"] and first_bound["body"]["relation_ref"]!=after_bound["body"]["relation_ref"]
        assert calls[18]["args"]["relation_ref"]==after_bound["body"]["relation_ref"] and not calls[18]["returned"]
        assert "edit" in calls[15]["args"] and calls[15]["status"]=="error"
        assert "edit" not in calls[16]["args"] and calls[16]["status"]=="bound"
    if slot_name=="artec_A":
        assert calls[17]["body"]["trial_readiness"]["reference_basis"]=="registered_scope_history"
        assert calls[-1]["operation"]=="preview" and not calls[-1]["returned"]
    if slot_name=="wind_B":
        for r in region:
            assert r["body"]["repair_direction"]["status"]=="unknown"
            assert all(r["body"][k]["coverage"]["paired_same_material_location"]==0 for k in ("target","reference"))
    else:
        assert calls[-1]["n"] == 19 and calls[-1]["returned"] is None
    result=capture(root,"RESULT")
    assert result["app_close"]["exit_code"]==0 and not result["app_close"]["forced"]
    return {"prompt_sha256":[hashlib.sha256(t.encode()).hexdigest() for t in prompts],"turns":len(starts),
            "returned_by_turn":[sum(bool(r["returned"]) for r in calls if r["turn_id"]==t) for t in ids],
            "attempts":len(calls),"model_png_blocks":len(images),"model_png_unique":len({h for _,h in images}),
            "model_draft_png":sum(h in draft_images for _,h in images),"model_deliveries":len(saved_files),"final_png_links":links,
            "model_first_sufficient_two_regions_s":as_sec(max(first_body_by_role.values())),
            "model_original_pair_s":as_sec(max(timings.values())),
            "q1_exact_regional_ordinary_replies_in_model":sorted(seen),
            "original_pair_sha256":sorted(originals),"source_mesh_and_keys_unchanged":True,
            "calls":brief,"usage":usage[ids[-1]],"wall_s":round(result["wall_ns"]/1e9,3)}


def storage():
    index=ROOT/"RAW_INVENTORY.json"
    assert sha(index)==INVENTORY_SHA
    manifest=read(index)
    for row in manifest["files"]:
        path=ROOT/row["relative"]
        assert path==Path(row["path"]) and path.is_file()
        assert path.stat().st_size==row["bytes"] and sha(path)==row["sha256"]
    assert sum(r["bytes"] for r in manifest["files"])==manifest["file_bytes"]
    receipts=ROOT/"cleanup_080_receipts"
    closed=capture(receipts,"CLEANUP_RESULT")
    with (receipts/"ACTUAL_DELETIONS.jsonl").open("rb") as fp:
        deleted=[r["file"] for r in map(json.loads,fp)]
    assert len({r["relative"] for r in deleted})==len(deleted)
    assert all((ROOT/r["relative"]).resolve().is_relative_to(ROOT) and not (ROOT/r["relative"]).exists() for r in deleted)
    counts=closed["counts"]
    assert counts["before"]["files"]-counts["after"]["files"]==counts["removed_files"]==len(deleted)
    assert counts["before"]["bytes"]-counts["after"]["bytes"]==counts["removed_bytes"]==sum(r["bytes"] for r in deleted)
    decoded=Counter()
    blends=[]
    for group in ("reopened","reopened_shared_read_only_links"):
        for x in closed[group]:
            p=Path(x["path"])
            assert sha(p)==x["receipt"]["sha256"]
            if p.suffix==".png":
                with Image.open(p) as img:
                    img.load()
                    assert list(img.size)==x["dimensions"]
                decoded[group]+=1
            else:
                assert p.suffix==".blend" and x["code"]==0 and Path(x["result"]["source"])==p
                assert sha(ROOT/x["log"]["relative"])==x["log"]["sha256"]
                blends.append({"file":p.name,"receipt_pid":x["new_pid"],"sha256":sha(p)})
    assert not closed["final_process_check"]["processes"] and not closed["final_process_check"]["listeners"]
    return {"inventory_sha256":INVENTORY_SHA,"entries":len(manifest["files"]),"bytes":manifest["file_bytes"],
            "checked_deleted_paths":len(deleted),"removed_bytes":counts["removed_bytes"],"decoded_png":dict(decoded),
            "cold_blender_receipts":blends}


def preparation_check():
    g = FINAL / "B_artec"
    evidence = [capture(g,n) for n in ("EXPLICIT_POINT_SELECTION","LOCATE_SELECTED_CURRENT_MATERIAL",
                "ORDINARY_SOURCE_PERMISSION","BIND_SELECTED_CURRENT_SCOPE","RECOMPARE_AFTER_BIND_SAME_POINTS",
                "ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE")]
    point,locate,permission,bind,pair,assess = evidence
    slot = wire(FORMAL/"artec_B")
    assert slot[12]["args"]==point["request"] and slot[17]["args"]==pair["request"]
    assert slot[16]["args"]["goal"]==bind["request"]["goal"] and slot[16]["args"]["layer"]==bind["request"]["layer"]
    assert sorted(slot[16]["args"]["protect"])==sorted(bind["request"]["protect"])
    assert slot[18]["args"]["strength"]==assess["request"]["strength"]
    assert not slot[18]["returned"] and slot[17]["body"]["relation_ref"]!=pair["value"]["relation_ref"]
    assert permission["value"]["next_actions"]["bind_reconstruct_eye"]["arguments"] == bind["request"]
    assert pair["value"]["next_actions"]["assess"]["arguments"] == assess["request"]
    assert bind["value"]["scope_ref"]==assess["request"]["scope_ref"] and assess["value"]["writes"]==0
    readiness = assess["value"]["trial_readiness"]
    estimate = assess["value"]["surface_estimate"]
    offline = {"target":point["request"]["target"], "reference":point["request"]["reference"],
               "preserve":point["request"]["preserve"],"feature":point["request"]["feature"],
               "stage":"ready_for_separate_preview","goal":bind["request"]["goal"],"layer":bind["request"]["layer"],
               "current_native_face":bind["value"]["source_triangle"],"strength":assess["request"]["strength"],
               "actual_geometry_changes":readiness["moved_vertex_count"],"trial_attempts_remaining":readiness["trial_attempts_remaining"],
               "reference_basis":readiness["reference_basis"],
               "planned_peak_mm":estimate["planned_peak_mm"],"planned_total_mm":estimate["planned_total_mm"],
               "preview_if_selected":assess["value"]["next_actions"]["preview"]}
    assert offline["reference_basis"]=="selected_comparison" and offline["actual_geometry_changes"]==0
    assert not capture(FINAL/"B_wind","COLD_REF_ALIASES")["value"]["next_actions"]
    return {"formal_B_exact_point_matches_engineering":True,"formal_B_strength_source":"denied ordinal 19, no business result",
            "model_and_engineering_credentials_are_distinct":True,"ordinary_preparation_roundtrips":len(evidence),
            "sum_ordinary_preparation_RTT_s":round(sum(e["wall_ns"] for e in evidence)/1e9,3),
            "sum_ordinary_preparation_text_utf8":sum(e["text_utf8_bytes"] for e in evidence),
            "offline_compact_receipt_utf8":len(json.dumps(offline,ensure_ascii=False,separators=(",",":")).encode()),
            "offline_receipt":offline,
            "projected_model_requests_if_preparation_is_one":{"including_preparation_review_and_revert":5,
                        "including_preparation_review_save_and_verify":6},
            "scope":"Offline feasibility using unchanged separate native checks. Neither a combined product, a measured speedup, nor a new model run."}



def main():
    out={"storage":storage(),"engineering":engineering(),"native":native()}
    out["preparation_feasibility"]=preparation_check()
    out["formal"]={name:formal(name) for name in ("artec_A","artec_B","wind_B")}
    cal=read(Path(__file__).resolve().parent.parent/"m6_refine_concise_reference_review_080_preflight/CHECK.json")
    for name, result in out["formal"].items():
        assert result["prompt_sha256"]==cal[name.split("_")[0]]["question_text_sha256"]
        assert all(c["status"] not in ("previewed","saved","reverted") for c in result["calls"])
    out["separate_image_canary"] = {k:v for k,v in capture(ROOT/"consumer/visual_qualification_002","FAILURE_AUDIT").items()
                                    if k in ("status","first_break","actual_model_received_png_count","formal_slots_consumed")}
    print(json.dumps(out,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
