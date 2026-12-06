"""Independent 085 review from sealed scene arrays, paired tool messages, raw App frames and fresh Blender reads."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_cheekward_center_direction_084_review"))
import audit_084 as old
from recheck import digest, jsonl, model_stream, record, verified
from audit_083 import direct_calls, rpc_line

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OBSERVATION-TO-TRIAL-085")
FORMAL = ROOT / "consumer/formal_001"
PLAN = record(HERE.parent / "m6_observation_to_trial_085/CASEBOOK.json")
IMPLEMENTATION = "bc07818dc4ff0954d103bbad171f260419647a57"


def custody():
    evidence = json.loads(subprocess.check_output(["git", "show", IMPLEMENTATION +
        ":verification/m6_plugin_refine_observation_to_trial_085/EVIDENCE.json"], cwd=HERE))
    listing = record(verified(evidence["inventory"]))
    paths = {verified(row).resolve() for row in listing["files"]}
    assert paths == {(ROOT / row["relative"]).resolve() for row in listing["files"]}
    assert all(p.is_relative_to(ROOT) for p in paths) and len(paths) == listing["entries"] == len(listing["files"])
    assert sum(p.stat().st_size for p in paths) == listing["file_bytes"]
    directory = ROOT / "cleanup_085_receipts"
    audit = record(directory / "CLEANUP_RESULT.json")
    gone = [x["file"] for x in jsonl(directory / "ACTUAL_DELETIONS.jsonl")]
    gone_paths = {(ROOT / x["relative"]).resolve() for x in gone}
    assert len(gone_paths) == audit["counts"]["removed_files"] == len(gone)
    assert all(p.is_relative_to(ROOT) and not p.exists() for p in gone_paths)
    assert sum(x["bytes"] for x in gone) == audit["counts"]["removed_bytes"]
    pngs = {}
    for key in ("reopened", "reopened_shared_read_only_links"):
        rows = [r for r in audit[key] if Path(r["path"]).suffix.lower() == ".png"]
        for row in rows:
            assert digest(row["path"]) == row["receipt"]["sha256"]
            with Image.open(row["path"]) as photo:
                photo.load()
        pngs[key] = len(rows)
    assert not audit["final_process_check"]["processes"] and not audit["final_process_check"]["listeners"]
    return {"entries": len(paths), "bytes": listing["file_bytes"], "sha256": evidence["inventory"]["sha256"],
            "deleted": len(gone), "deleted_logical_bytes": audit["counts"]["removed_bytes"], "decoded_pngs": pngs,
            "ports_in_closure": len(set(record(directory / "PLAN.json")["cleanup"]["resource_release"]["ports"]))}


def versions():
    previous = old.FORMAL
    try:
        old.FORMAL = FORMAL
        return old.product_sources()
    finally:
        old.FORMAL = previous


def fresh(job, xyz, zero, faces):
    file = verified(job["source"])
    with TemporaryDirectory(prefix="human-eye-review-085-") as tmp:
        path = Path(tmp) / "read.json"
        path.write_text(json.dumps({k: job[k] for k in ["object","layer"]}), encoding="utf8")
        p = subprocess.run([str(old.recheck.BLENDER), "--background", "--factory-startup", "--disable-autoexec", str(file),
                            "--python-exit-code", "1", "--python", str(old.recheck.HERE / "read_blend.py"), "--", str(path)],
                           capture_output=True, encoding="utf8", errors="replace", timeout=90,
                           creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    ln, = [s for s in p.stdout.splitlines() if s.startswith("082_NATIVE ")]
    result = json.loads(ln.removeprefix("082_NATIVE "))
    for k, arr in (("world_mm", xyz), ("zero_mm", zero), ("restored_mm", xyz), ("faces", faces)):
        assert result["array_sha256"][k] == sha256(arr.tobytes()).hexdigest()
    verified(job["source"])
    return {"source": job["source"], **result}


def eng(orig, hist, faces, axis):
    aa, bb = ROOT / "engineering/a01/A_main", ROOT / "engineering/b02/B_main"
    read = old.ordinary
    first = read(bb, "ORIGINAL_REGION_6")["observation_to_trial"]["candidates"]
    later = read(bb, "SECOND_VERIFIED_BUT_DISTINCT_MATERIAL_CHOICE")["observation_to_trial"]["candidates"]
    prep = read(bb, "EXPLICIT_SELECTED_OBSERVATION_SHORT_PREPARATION")
    token = prep["selected_observation_ref"]
    assert any(c["next_request"]["arguments"].get("observation_ref") == token and c["target_triangle"] == 73271 for c in first)
    assert any(c["target_triangle"] == 73358 for c in later)
    assert token not in json.dumps(later)
    assert prep["writes"] == prep["moved_vertex_count"] == 0 and prep["trial_attempts_remaining"] == 1
    assert read(aa, "EXPLICIT_APPROVED_PREPARATION")["selection"]["target"]["triangle"] == prep["selection"]["target"]["triangle"] == 73271
    assert read(bb, "ACTUAL_ROLLBACK")["base_evaluated_geometry_exact"]
    negative = {}
    for tag in ("NO_DEFAULT_STRENGTH", "NO_MIXED_SHORT_AND_INLINE_SELECTION", "UNRELATED_SESSION_CANNOT_REUSE_SELECTION",
                "UNKNOWN_TOKEN_DOES_NOT_SELECT_LAST_CANDIDATE", "REJECT_SHORT_REF_AFTER_ACTUAL_FOREGROUND",
                "REFUSED_OLD_CHOICE_ON_ACTUALLY_TRANSFORMED_MESH", "PREPARATION_REFUSED_AFTER_ATTEMPT_SPENT"):
        b = read(bb, tag)
        assert b["status"] in ("error","rejected","unknown") and not b.get("moved_vertex_count",0)
        negative[tag] = b.get("error") or b.get("reason") or b["status"]
    with (np.load(aa / "ACTUAL_NATIVE_PREVIEW.npz") as a, np.load(bb / "ACTUAL_NATIVE_PREVIEW.npz") as b,
          np.load(bb / "ACTUAL_NATIVE_RESTORED.npz") as restored):
        assert np.array_equal(a["world_mm"], b["world_mm"]) and np.array_equal(b["faces"], faces)
        assert np.array_equal(restored["world_mm"], orig)
        scores = old.score_engineering(orig, hist, a["world_mm"], faces, axis)
        j = record(aa / "native_evaluation/JOB.json")
        cold = fresh({"source":j["source"],"object":j["object_name"],"layer":j["editable_key"]}, a["world_mm"], orig, faces)
    return {"reselected_old_face":73271, "later_alternative":73358,"zero_prep":True,"precise_revert":True,
            "score":scores,"negative_receipts":negative,"fresh_engineering_file":cold,
            "review":old.lock_checks(read(bb,"ACTUAL_PROTECTION_AND_REVIEW"))}


def qualified():
    result = {}
    for name, reference in record(ROOT / "consumer/app_gate_001/SUMMARY.json")["slots"].items():
        directory = verified(reference).parent
        z = record(verified(reference))
        assert z["count_actual_turns"] == 0 and not z["turns"]
        if name == "wind_B":
            result[name] = {"model_turns":0,"status":z["status"]}
            continue
        chain = z["actual_operator_chain"]
        raw = record(directory / "PHASE_AND_BUDGET.json")["operator"]
        actions = []
        for call in raw:
            p = call["provider"]
            wire = directory / "service_wire" / str(p["wrapper_pid"])
            req = json.loads(rpc_line(wire/"IN.jsonl",p["request_id"]))["params"]
            reply = json.loads(rpc_line(wire/"OUT.jsonl",p["request_id"]))["result"]
            assert req["arguments"] == call["arguments"] and reply["content"] and p["admitted"]
            actions.append(req["arguments"].get("op",req["name"]))
        assert actions[-6:] == ["prepare_reference_trial","preview","view_preview","review","commit","verify_delivery"]
        assert chain["observed_selection_triangle"] == 73271 and chain["all_prior_observations_zero_native_change"]
        for k in ("real_q1_refusal","confirmed_first_selection","preparation","preview","decision_view","review","actual_save","ordinary_verification"):
            verified(chain[k])
        n = len(record(directory/"INTERNAL_M4_BUSINESS.json")["nested_calls"])
        assert n + len(actions) == 18
        photos = chain["four_actual_app_inline_images"]
        inline = record(verified(chain["decision_view"]))["reply"]["content"]
        for photo in photos.values():
            assert sha256(b64decode(inline[photo["content_index"]]["data"],validate=True)).hexdigest() == photo["actual_app_sha256"] == photo["sha256"]
        result[name] = {"first_phase_including_m4":len(actions)-6+n,"second_phase":actions[-6:], "four_hashes":{k:v["sha256"] for k,v in photos.items()}}
    assert result["artec_A"]["four_hashes"] == result["artec_B"]["four_hashes"]
    return result


def m4(slot, calls, frames, nested, mesh, view, start):
    points = []
    for c in [row for row in calls if row["op"] == "reinspect_reference_point"]:
        b = c["body"]
        assert b["writes"] == 0 and not b["geometry_edit_authorized"] and b["historical_relation"] == "not_measured"
        assert b["current_address"] == c["args"]["target"] == b["requested_original"]
        hit = old.first_hit(mesh, view, np.array(b["current_address"]["pixel"]))
        group = [n for n in nested if n["parent"] == c["ordinal"]]
        assert [n["mode"] for n in group] == ["native_appearance","registered_frame_pick","registered_frame_pick"]
        for i,n in enumerate(group):
            directory = slot / "inside_m4" / str(n["wrapper_pid"])
            tx = rpc_line(directory/"STOCK_TX.jsonl",n["request_id"]); rx = rpc_line(directory/"STOCK_RX.jsonl",n["request_id"])
            assert sha256(tx).hexdigest() == n["request_sha256"] and sha256(rx).hexdigest() == n["reply_sha256"]
            data = json.loads(rx)["result"]["content"]; response = json.loads(data[0]["text"])
            if i < 2:
                cap = b["observer_front" if i == 0 else "oblique"]
                ray = old.sample(mesh, response["facts"]["native_appearance"]["camera"], view, np.array(hit["world_m"]), None)
                assert ray["continuous_ray"]["triangle"] == hit["triangle"] == b["original"]["triangle"]
                assert ray["continuous_ray"]["distance_from_original_mm"] < .002
                raster = ray["stock_pixel_center"]["triangle"]
                assert raster == cap["raster_observation"]["source_triangle_index"]
                if i == 1:
                    key = sha256(b64decode(next(v["data"] for v in data if v["type"]=="image"),validate=True)).hexdigest()
                    assert key == b["oblique"]["original_png"]["sha256"] == digest(verified(b["oblique"]["original_png"]))
            else:
                assert response["hit"]["source_triangle_index"] == raster
        f = next(f for f in frames if key in f["images"] and f["turn"] == c["turn"] and f["at_ns"] >= c["provider"]["wire_returned_ns"])
        points.append({"pixel":b["current_address"]["pixel"],"current_face":hit["triangle"],"raster_face":raster,"png":key,
                       "in_model_s":(f["at_ns"]-start)/1e9,"nested":len(group)})
    assert sum(p["nested"] for p in points) == len(nested)
    return points


def natural(slot, sources, meshes, axis):
    is_wind = slot.name == "wind_B"
    questions = PLAN["formal"]["wind_questions" if is_wind else "artec_questions"]
    turns = [record(slot / f"turn_{i}/TURN.json") for i in range(1,len(questions)+1)]
    window = record(slot/"MODEL_WINDOW.json"); start=window["begin_ns"]; end=window["absolute_deadline_ns"]
    sec = lambda t: round((t-start)/1e9,6)
    assert sec(end)==480
    calls = direct_calls(slot); frames = model_stream(slot)
    for i,(turn,expect) in enumerate(zip(turns,questions,strict=True),1):
        p = record(slot / f"turn_{i}/PROMPT.json")
        assert expect == p["input"][0]["text"] and p["threadId"] == window["thread_id"]
        assert turn["status"] == ("pass" if i==1 else "fail")
        if not is_wind and i==1:
            assert any(f["role"]=="user" and f["turn"]==turn["turn_id"] and f["images"]==[PLAN["formal"]["first_original_artec"]] for f in frames)
    nested = [] if is_wind else record(slot/"INTERNAL_M4_BUSINESS.json")["nested_calls"]
    points = m4(slot,calls,frames,nested,meshes[0],sources[0]["views"]["front"],start)
    stages=[]; remaining=18
    for c in calls:
        assert c["provider"]["admitted"]
        remaining -= 1+sum(n["parent"]==c["ordinal"] for n in nested)
        stages.append({"op":c["op"],"q":1 if c["turn"]==turns[0]["turn_id"] else 2, "time_s":sec(c["provider"]["wire_returned_ns"]),
                       "remaining":remaining,"outcome":c["body"].get("error") or c["body"].get("status")})
    assert 0<=remaining<=18
    out={"turns":[t["status"] for t in turns],"calls":stages, "m4":points,"formal_business":len(calls)+len(nested),
         "window_with_cleanup_s":record(slot/"RESULT.json")["wall_ns"]/1e9}
    usage=[e["params"]["tokenUsage"]["total"] for e in jsonl(slot/"app_protocol/RX.jsonl") if e.get("method")=="thread/tokenUsage/updated"]
    out["last_visible_usage"]=usage[-1]
    if is_wind:
        b=calls[-1]["body"]; o=b["observation_to_trial"]
        assert o["state"]=="observe_or_retain" and not o["candidates"] and b["writes"]==0 and b["repair_direction"]["status"]=="unknown"
        out["coverage"]={k:b[k]["coverage"] for k in ("target","reference")}
        for cv in out["coverage"].values(): assert cv["paired_same_material_location"]==0 and cv["attempted"]==81
        out["section_stations"]=[b[k]["section"]["covered"] for k in ("target","reference")]
        sig=lambda t:record(slot/("NATIVE_"+t+"_APP.json"))["response"]["result"]["result"]
        assert sig("BEFORE")==sig("AFTER")
        words=(slot/"turn_1/FINAL.txt").read_text(encoding="utf8");assert any(f["role"]=="assistant" and f["text"].strip()==words.strip() for f in frames)
        links=re.findall(r"\]\(<?(/?D:/[^)>]+)>?\)",words)
        with_images=[p for p in links if p.endswith(".png")]
        assert len(with_images)==2
        for p in with_images:
            with Image.open(p.lstrip("/")) as im: im.load()
        assert "放缓" in words and "没有可靠" in words
        out.update(cross_version_direction_supported=False, model_recommended_flattening=True, links=with_images, geometry_unchanged=True)
        return out
    prep,preview,show=[next(c for c in calls if c["op"]==op) for op in ("prepare_reference_trial","preview","view_preview")]
    q2=turns[1]["turn_id"]
    assert prep["turn"]==preview["turn"]==show["turn"]==q2 and prep["body"]["writes"]==prep["body"]["moved_vertex_count"]==0
    assert prep["body"]["next_actions"]["preview"]["arguments"]==preview["args"] and preview["body"]["preview_ref"]==show["args"]["preview_ref"]
    target=prep["body"]["selection"]["target"]; view=show["body"]
    assert target["triangle"]==view["decision_evidence"]["native_triangle"]
    if slot.name=="artec_B":
        short=prep["args"]["observation_ref"]
        region=next(c for c in calls if c["op"]=="compare_reference" and short in json.dumps(c["body"].get("observation_to_trial",{})))
        assert prep["body"]["selected_observation_ref"]==short
        selected=next(x for x in region["body"]["observation_to_trial"]["candidates"] if x["next_request"]["arguments"]["observation_ref"]==short)
        assert region["turn"]==q2 and selected["target_triangle"]==target["triangle"] and selected["selection"]["target"]["pixel"]==target["pixel"]
        assert any(short in f["text"] and f["turn"]==q2 and region["provider"]["wire_returned_ns"]<=f["at_ns"]<prep["provider"]["wire_sent_ns"] for f in frames)
        out["short_ref_issued_in_q"]=2
    assert prep["args"]["strength"]==preview["args"]["strength"]=="moderate"
    shot=[]; byrole={}; sz={}
    for ph in view["images"]:
        data=b64decode(show["wire"]["content"][ph["content_index"]]["data"],validate=True)
        h=sha256(data).hexdigest();assert h==ph["sha256"] and len(data)==ph["bytes"] and ph["preview_ref"]==show["args"]["preview_ref"]
        assert ph["evaluated_geometry_sha256"]==view["base_geometry_sha256" if ph["state"]=="before" else "evaluated_geometry_sha256"]
        with Image.open(BytesIO(data)) as im: im.load(); assert im.size==(1440,1440)
        shot.append(h); byrole[ph["role"]]=h; sz[h]=len(data)
    frame=next(f for f in frames if f["turn"]==q2 and f["images"]==shot and f["at_ns"]>=show["provider"]["wire_returned_ns"])
    assert all(label in byrole for label in ("closeup_before","closeup_preview","portrait_before","portrait_preview"))
    assert all(byrole["front_"+z]==byrole["portrait_"+z] for z in ("before","preview"))
    out["photos"]={"in_model_s":sec(frame["at_ns"]),"blocks":len(shot),"unique":len(set(shot)),"roles":byrole,"duplicate_png_bytes":sum(sz[h] for h in shot)-sum(sz.values()),
                   "remaining_business":next(st["remaining"] for st in stages if st["op"]=="view_preview"),"remaining_seconds":round((end-frame["at_ns"])/1e9,3)}
    stage=next(f for f in frames if f["role"]=="assistant" and f["turn"]==q2 and f["at_ns"]>frame["at_ns"])
    out["first_post_photo_message_complete_s"]=sec(stage["at_ns"])
    pr=record(slot/"PHASE_AND_BUDGET.json")["operator"]; assert len(pr)==1
    post=pr[0]["provider"]; ret=json.loads(rpc_line(slot/"service_wire"/str(post["wrapper_pid"])/"OUT.jsonl",post["request_id"]))["result"]
    postbody=json.loads(ret["content"][0]["text"])
    assert ret["isError"] and postbody["writes"]==0 and "deadline" in postbody["detail"] and post["decided_ns"]>end
    out["operator_after_deadline"]={"attempt":pr[0]["arguments"]["op"],"product_result":False,"wrapper_detail":postbody["detail"]}
    job=record(slot/"independent_082_native/JOB.json"); jfile=verified(job["source"]); saved=list((slot/"delivery").glob("*.blend"))
    q=slot.name=="artec_A"
    if q:
        commit=next(c for c in calls if c["op"]=="commit");review=next(c for c in calls if c["op"]=="review")
        assert jfile==Path(commit["body"]["path"]) and saved==[jfile] and commit["body"]["saved_sha256"]==digest(jfile)
        assert commit["args"]["review_ref"]==review["body"]["review_ref"]
        out["ordinary_safety_checks"]=old.lock_checks(review["body"])
        ack=next(f for f in frames if f["turn"]==q2 and commit["body"]["saved_sha256"] in f["text"] and f["at_ns"]>=commit["provider"]["wire_returned_ns"])
        out["saved_receipt_in_model_s"]=sec(ack["at_ns"])
    else:
        assert not saved and jfile.name=="render_snapshot.blend" and not any(c["op"] in ("review","commit","revert") for c in calls)
    assert not any(c["op"]=="verify_delivery" for c in calls)
    raw=meshes[0]["world"]*1000; healthy=meshes[1]["world"]*1000; faces=meshes[0]["triangles"]
    with np.load(slot/"independent_082_native/NATIVE.npz") as npz:
        xyz=npz["world_mm"];assert np.array_equal(raw,npz["zero_mm"]) and np.array_equal(faces,npz["faces"])
        cold=fresh(job,xyz,raw,faces)
        native=old.first_hit(meshes[0],sources[0]["views"]["front"],np.array(target["pixel"]))
        assert native["triangle"]==target["triangle"]
        ids=faces[native["triangle"]]; weights=np.array(native["barycentric"])
        motion=float(weights@(xyz-raw)[ids]@axis); rem=float(weights@(healthy-xyz)[ids]@axis)
        assert abs(motion-view["decision_evidence"]["center_outward_motion_mm"])<.0002
        scores=old.score_engineering(raw,healthy,xyz,faces,axis)
        folds=old.fold_changes(raw,xyz,faces)
    out.update(point=target["pixel"],face=target["triangle"],before_center_gap_mm=motion+rem,center_lift_mm=motion,remaining_center_gap_mm=rem,
               score=scores,folds=folds,fresh_blender=cold,model_file=q,model_verify=False,explicit_rollback=False)
    return out


if __name__=="__main__":
    archive=record(old.recheck.GALLERY)["cases"]["artec"]["sources"]; sources=[archive[x] for x in ("current","historical")]
    fixed=record(old.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"];axis=np.array(fixed["direction"])
    out={"implementation":IMPLEMENTATION,"custody":custody(),"products":versions(),"qualification":qualified()}
    with np.load(verified(sources[0]["native"])) as a,np.load(verified(sources[1]["native"])) as b:
        out["engineering"]=eng(a["world"]*1000,b["world"]*1000,a["triangles"],axis)
        out["formal"]={name:natural(FORMAL/name,sources,(a,b),axis) for name in PLAN["formal"]["slot_order"]}
    (HERE/"RESULT.json").write_bytes((json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())
