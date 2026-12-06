"""Independent review of 086 from raw RPC, App input frames, original scans and fresh Blender processes."""
import base64
import hashlib
import json
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_observation_to_trial_085_review"))
import audit_085 as prior
from audit_083 import direct_calls, rpc_line
from recheck import digest, jsonl, model_stream, record, verified

G = prior.old
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086")
F = ROOT / "consumer/formal_001"
P = record(HERE.parent / "m6_reviewed_draft_decision_086/CASEBOOK.json")
IMP = "9a4e1d7b45f2bbb4061199a908b1ebc490837f6e"
REQUIRED = P["requested_picture_roles"]
SLOTS = P["formal"]["slot_order"]
sha = lambda data: hashlib.sha256(data).hexdigest()
sec = lambda ns: round(ns / 1e9, 6)


def custody():
    idx = json.loads(subprocess.check_output(["git", "show", IMP +
        ":verification/m6_plugin_refine_reviewed_draft_decision_086/EVIDENCE.json"], cwd=HERE))
    listing = record(verified(idx["inventory"]))
    paths = {verified(row).resolve() for row in listing["files"]}
    assert paths == {(ROOT / row["relative"]).resolve() for row in listing["files"]}
    assert all(p.is_relative_to(ROOT) for p in paths) and len(paths) == listing["entries"] == len(listing["files"])
    assert sum(p.stat().st_size for p in paths) == listing["file_bytes"]
    directory = ROOT / "cleanup_086_receipts"
    audit = record(directory / "CLEANUP_RESULT.json")
    gone = [x["file"] for x in jsonl(directory / "ACTUAL_DELETIONS.jsonl")]
    removed = {(ROOT / row["relative"]).resolve() for row in gone}
    assert len(removed) == len(gone) == audit["counts"]["removed_files"]
    assert all(p.is_relative_to(ROOT) and not p.exists() for p in removed)
    nbytes = sum(x["bytes"] for x in gone)
    assert nbytes == audit["counts"]["removed_bytes"]
    results = {}
    for key in ("reopened", "reopened_shared_read_only_links"):
        count = 0
        for row in audit[key]:
            p = Path(row["path"])
            if p.suffix.lower() == ".png":
                assert digest(p) == row["receipt"]["sha256"]
                with Image.open(p) as im:
                    im.load()
                count += 1
        results[key] = count
    assert not audit["final_process_check"]["processes"] and not audit["final_process_check"]["listeners"]
    return dict(files=len(paths), bytes=listing["file_bytes"], inventory_sha256=idx["inventory"]["sha256"],
                removed_files=len(gone), removed_logical_bytes=nbytes, decoded_pngs=results,
                ports_at_close=len(set(record(directory/"PLAN.json")["cleanup"]["resource_release"]["ports"])))


def versions():
    arms = {}
    for name in SLOTS:
        meta = record(verified(record(F/name/"RESULT.json")["candidate"]))["product"]
        commit = meta["commit"]
        expected = "24fcc89953320ff64fdc2288500b39983284df9f" if name=="prepared_A" else "bcf6abc0360972b949574ecc69249d5f4e737985"
        assert commit == expected
        if commit in arms:
            assert arms[commit]["hash"] == meta["identity"]["source_sha256"]
            continue
        rows = meta["identity"]["source_files"]
        blob = BytesIO(subprocess.check_output(["git","cat-file","--batch"], cwd=HERE,
                       input="".join(f"{commit}:{x['path']}\n" for x in rows).encode()))
        for x in rows:
            _, typ, size = blob.readline().split()
            assert typ == b"blob" and sha(blob.read(int(size))) == x["sha256"] and blob.read(1) == b"\n"
        assert not blob.read()
        arms[commit] = {"hash":meta["identity"]["source_sha256"], "blobs":len(rows)}
    return arms


def pictures(envelope, view):
    lookup, rows = {}, []
    for r in view["images"]:
        data = base64.b64decode(envelope["content"][r["content_index"]]["data"], validate=True)
        h = sha(data)
        assert h == r["sha256"] and len(data) == r["bytes"]
        with Image.open(BytesIO(data)) as pic:
            pic.load()
            assert pic.size == (1440,1440)
        assert r["preview_ref"] == view["preview_ref"]
        assert r["evaluated_geometry_sha256"] == view["base_geometry_sha256" if r["state"] == "before" else "evaluated_geometry_sha256"]
        rows.append(h)
        lookup[r["role"]] = h
    linked = {}
    for r in view["originals_delivery"]["files"]:
        assert r["markdown_link"] and digest(r["path"]) == lookup[r["role"]] == r["sha256"]
        linked[r["role"]] = Path(r["path"]).as_posix()
    return rows, lookup, linked


def ordinary_media(folder):
    tag = "SAME_DRAFT_NEUTRAL_ORIGINALS"
    v = G.ordinary(folder, tag)
    rid = record(folder/(tag+".json"))["rpc_id"]
    env = json.loads(rpc_line(folder/"stdio/RX.jsonl",rid))["result"]
    return pictures(env, v)


def engine():
    e = ROOT/"engineering"
    lanes = [e/name for name in ("a01/A_save","a02/A_revert","b02/B_save","b05/B_revert")]
    common = None
    for i, d in enumerate(lanes):
        media, _, links = ordinary_media(d)
        assert [r for r in REQUIRED if r not in links] == (["portrait_before"] if i<2 else [])
        assert "target_angle_preview" in links
        with np.load(d/"ACTUAL_NATIVE_PREVIEW.npz") as geo:
            pair = [media, sha(geo["world_mm"].tobytes()), sha(geo["faces"].tobytes())]
        assert common is None or common == pair
        common = pair
    with np.load(lanes[3]/"ACTUAL_NATIVE_RESTORED.npz") as a, np.load(lanes[3]/"ACTUAL_NATIVE_BEFORE.npz") as b:
        assert np.array_equal(a["world_mm"], b["world_mm"]) and np.array_equal(a["faces"],b["faces"])
    back = G.ordinary(lanes[3],"ACTUAL_REVERT_AND_VERIFY")
    assert back["base_evaluated_geometry_exact"] and back["current_state"]["exact"] and not back["current_state"]["preview_ref"]
    assert back["current_state"]["trial_attempts_used"] == 1
    keep = G.ordinary(lanes[2],"ACTUAL_RETAIN_AND_VERIFY")
    retry = G.ordinary(lanes[2],"IDENTICAL_OPERATION_AFTER_LOST_REPLY")
    assert keep["status"] == retry["status"] == "verified" and keep["saved_file"] == retry["saved_file"]
    assert keep["operation_id"] == retry["operation_id"] and not retry["decision_stages"]["native_host_requests"] and retry["verification_cache_hit"]
    assert keep["decision_stages"]["native_host_requests"] == 1 and all(keep["verification"]["readback"]["checks"].values())
    fault_dir=e/"b03/B_reopen_failed"
    fault, again=[G.ordinary(fault_dir,t) for t in ("ACTUAL_FAILED_INDEPENDENT_REOPEN","FAILED_REOPEN_SAME_OPERATION_NEVER_WRITES_AGAIN")]
    subst = record(fault_dir/"ACTUAL_DISK_SUBSTITUTION_AFTER_OWNED_COMMIT.json")
    assert verified(subst["substituted_truncated_file"]).stat().st_size==128
    verified(subst["quarantined_original"])
    assert fault["save_receipt"]["saved_sha256"] == subst["before"]["sha256"] == subst["quarantined_original"]["sha256"]
    assert fault["status"] == again["status"] == "verification_failed" and fault["disk_copy_published"] and not fault["verified"]
    assert again["decision_stages"]["native_host_requests"] == 0
    fails={}
    for d,t in [(lanes[3],"NO_RETAIN_BEFORE_REQUIRED_IMAGES"),(lanes[3],"ACTUAL_FULL_FACE_ORIGINAL_MISSING_AFTER_VIEW"),
                (lanes[3],"DECISION_REFERENCE_CANNOT_REVERT_OTHER_DRAFT"),(lanes[3],"DISCARDED_DRAFT_REFERENCE_CANNOT_BE_USED_AGAIN"),
                (e/"b03/B_revert","ACTUAL_DECISION_REFUSED_WITH_EXTERNAL_CHANGE"),(e/"b03/B_wind","READ_ONLY_WINDFILE_NO_DECISION_ACTION")]:
        f=G.ordinary(d,t)
        assert f["status"] in ("error","rejected","unknown")
        fails[t]=f.get("error", f.get("reason"))
    gate=record(ROOT/"consumer/app_gate_001/SUMMARY.json")
    qualified={}
    for name,entry in gate["slots"].items():
        root=verified(entry).parent
        res=record(root/"RESULT.json")
        assert res["count_actual_turns"]==0
        acts=[record(verified(a)) for a in res["calls"]]
        tx=[v for v in jsonl(root/"app_protocol/TX.jsonl") if v.get("method")=="mcpServer/tool/call"]
        ids={v["id"] for v in tx}
        rx={v["id"]:v["result"] for v in jsonl(root/"app_protocol/RX.jsonl") if v.get("id") in ids and "result" in v}
        assert len(acts)==len(tx)==len(rx)
        for a,t in zip(acts,tx,strict=True):
            assert a["arguments"]==t["params"]["arguments"] and a["reply"]==rx[t["id"]]
        if name in ("prepared_B","candidate_revert"):
            d=acts[-1]
            assert d["arguments"]["op"]=="decide_preview"
            assert [v["arguments"]["op"] for v in acts[3:-1]]==["view_preview"]*4
            assert acts[-2]["arguments"]["view_set"]=="decision"
            outcome=json.loads(d["reply"]["content"][0]["text"])["status"]
            assert outcome==("verified" if name=="prepared_B" else "reverted")
        else:
            outcome=json.loads(acts[-1]["reply"]["content"][0]["text"])["status"]
        qualified[name]=dict(operators=len(acts),last=outcome,model_calls=0)
        if name in ("prepared_B","candidate_revert"):
            qualified[name]["engineering_allowance_remaining_after_view"]=6-len(acts[3:-1])
    return {"same_ordered_eight_pngs":common[0], "same_preview":common[1], "same_topology":common[2],
            "ordinary_keep_wall_s":sec(record(lanes[2]/"ACTUAL_RETAIN_AND_VERIFY.json")["wall_ns"]),
            "ordinary_keep_stages":keep["decision_stages"], "reverted":back["current_state"], "retry_rewrites":0,
            "fault":{"status":fault["status"],"disk_copy_published":fault["disk_copy_published"],
                     "legacy_saved":fault["saved"],"retry_rewrites":0,"preserved_corrupt_bytes":128},
            "ordinary_refusals":fails, "app_qualification":qualified}


def original_links(text):
    return [Path(s.lstrip("/")).as_posix() for s in re.findall(r"\]\(<?(/?[A-Za-z]:/[^<>\r\n)]+)>?\)",text)]


def includes_wire_text(frame, raw):
    text=frame["text"]
    if raw in text:
        return True
    try:
        blocks=json.loads(text.split("Output:",1)[-1].strip())
    except (ValueError,TypeError):
        return False
    return isinstance(blocks,list) and any(isinstance(b,dict) and b.get("text")==raw for b in blocks)


def analyze_slot(slot, sources, meshes, axis):
    name=slot.name
    pre=name.startswith("prepared_")
    wind=name=="wind_B"
    case=P["formal"]
    qs=([case["prepared_question"]] if pre else case["end_to_end_and_wind"]["wind_questions" if wind else "artec_questions"])
    w=record(slot/"MODEL_WINDOW.json")
    start=w["begin_ns"]; deadline=w["absolute_deadline_ns"]; ts=lambda t:sec(t-start)
    assert ts(deadline)==(240 if pre else 480)
    ids=[]; turns=[]; final=""
    traffic=[v for v in jsonl(slot/"app_protocol/TX.jsonl") if v.get("method")=="turn/start"]
    assert len(traffic)==len(qs)
    for no,question in enumerate(qs,1):
        d=slot/f"turn_{no}"; tr=record(d/"TURN.json"); ids.append(tr["turn_id"]); pp=record(d/"PROMPT.json")
        assert pp["threadId"]==w["thread_id"] and pp["input"][0]["text"]==question
        sent=[v for v in traffic if v.get("method")=="turn/start" and v["params"]["input"][0].get("text")==question]
        assert len(sent)==1
        inputs=sent[0]["params"]["input"]
        assert sent[0]["params"]["threadId"]==w["thread_id"] and sent[0]["params"]["effort"]=="medium"
        if pre:
            assert len(inputs)==2 and inputs[1]["text"]=="preview_ref: "+record(slot/"PREPARED_DRAFT_HANDOFF.json")["preview_ref"]
        elif not wind and no==1:
            assert len(inputs)==2 and inputs[1]["type"]=="localImage" and digest(inputs[1]["path"])==case["end_to_end_and_wind"]["first_original_artec"]
        else:
            assert len(inputs)==1
        turns.append(tr["status"])
        if no==len(qs) and tr["status"]=="pass":
            final=(d/"FINAL.txt").read_text("utf8")
            assert tr["terminal"] is not None and tr["turn_terminal_ns"]<=deadline
    cs=direct_calls(slot); frames=model_stream(slot); endturn=ids[-1]
    if len(qs)==2:
        assert any(f["role"]=="user" and f["turn"]==ids[0] and f["images"]==[case["end_to_end_and_wind"]["first_original_artec"]] for f in frames)
    if pre:
        setup=record(slot/"PREPARED_DRAFT_HANDOFF.json")
        assert setup["operator_prepared_only"] and setup["setup_business"]==3 and setup["new_trials_in_formal"]==0
    nested=record(slot/"INTERNAL_M4_BUSINESS.json")["nested_calls"]; assert not nested
    assert all(start<=c["provider"]["wire_sent_ns"]<=c["provider"]["wire_returned_ns"]<=deadline for c in cs)
    assert len(cs)<=(6 if pre else 18)
    if not wind:
        assert record(slot/"m4_runtime/BINDING.json")["m4_source_sha256"]==P["unchanged_m4"]["runtime_sha256"]
    usage=[x["params"]["tokenUsage"]["total"] for x in jsonl(slot/"app_protocol/RX.jsonl") if x.get("method")=="thread/tokenUsage/updated"][-1]
    out={"turns":turns,"calls":len(cs),"m4_calls":len(nested),"native_setup_calls_outside_window":3 if pre else 0,
         "window_s":ts(deadline),"wall_with_setup_and_exit_s":sec(record(slot/"RESULT.json")["wall_ns"]),
         "stages":[{"op":c["op"],"send_s":ts(c["provider"]["wire_sent_ns"]),"return_s":ts(c["provider"]["wire_returned_ns"]),
                    "status":c["body"].get("error") or c["body"].get("status")} for c in cs],
         "last_visible_usage":usage}
    if final:
        completed=next(f for f in frames if f["role"]=="assistant" and f["turn"]==endturn and f["text"].strip()==final.strip())
        assert completed["at_ns"]<=deadline
        out["final_raw_item_s"]=ts(completed["at_ns"])
    links=original_links(final)
    out["links_in_final"]=links
    if wind:
        c=cs[-1]; b=c["body"]; shape=b["shape_evidence"]; o=b["observation_to_trial"]
        assert b["writes"]==0 and not b["geometry_edit_authorized"] and not o["candidates"] and b["repair_direction"]["status"]=="unknown"
        assert b["feature_comparison"]["target_minus_reference"] is None
        assert all(b[k]["coverage"]["paired_same_material_location"]==0 and b[k]["coverage"]["attempted"]==81 for k in ("target","reference"))
        sections=shape["sections_in_source_order"]
        assert [(s["source"],s["section"]["covered"],s["section"]["stations"]) for s in sections]==[("current",4,8),("historical",8,8)]
        assert any("cross_draft_same_material" in f["text"] and "No proven cross-version" in f["text"] for f in frames if f["turn"]==endturn and f["at_ns"]>=c["provider"]["wire_returned_ns"])
        assert "削弱" in final and "内收" in final and "没有可验证" in final
        assert set(links)=={Path(s["original_link"]).as_posix() for s in sections}
        seen={h for f in frames if f["turn"]==endturn for h in f["images"]}
        for path in links:
            assert digest(path) in seen
            with Image.open(path) as im: im.load()
        sig=lambda when:record(slot/f"NATIVE_{when}_APP.json")["response"]["result"]["result"]
        assert sig("BEFORE")==sig("AFTER")
        out.update(cross_version_pairs=[0,81], single_draft_coverage=[4,8],station_count_each=8,
                   tool_direction=b["repair_direction"],model_suggested_inward=True,geometry_and_keys_unchanged=True)
        return out
    v=next(c for c in cs if c["op"]=="view_preview" and not c["wire"]["isError"])
    block_hashes, roles, published=pictures(v["wire"],v["body"])
    assert len(block_hashes)==8 and len(set(block_hashes))==6
    selected=set(roles[r] for r in REQUIRED)
    received=next(f for f in frames if f["turn"]==endturn and selected.issubset(f["images"]) and f["at_ns"]>=v["provider"]["wire_returned_ns"])
    c=next(c for c in cs if c["body"].get("status")=="verified")
    ok=c["body"]; saved=ok["save_receipt"]
    assert ok["saved"] and ok["verified"] and ok["saved_file_unchanged"] and digest(saved["path"])==ok["saved_file"]["sha256"]
    rd=ok["verification"]["readback"];proc=ok["verification"]["process"]
    assert proc["exit_code"]==0 and proc["process_reaped"] and rd["pid"]==proc["pid"]!=saved["saved_host_pid"] and all(rd["checks"].values())
    ack=next(f for f in frames if f["turn"]==endturn and f["at_ns"]>=c["provider"]["wire_returned_ns"]
             and includes_wire_text(f,c["wire"]["content"][0]["text"]))
    assert ack["at_ns"]<=deadline
    # All three files must be the actual model-selected file, never a render snapshot.
    cold_job=record(slot/"independent_082_native/JOB.json")
    assert verified(cold_job["source"])==Path(saved["path"])
    with np.load(slot/"independent_082_native/NATIVE.npz") as ar:
        xyz=ar["world_mm"]; orig=meshes[0]["world"]*1000; hist=meshes[1]["world"]*1000; faces=meshes[0]["triangles"]
        assert np.array_equal(ar["zero_mm"],orig) and np.array_equal(ar["faces"],faces)
        cold=prior.fresh(cold_job,xyz,orig,faces)
        if pre:
            prep=record(slot/"OPERATOR_SETUP_EXPLICIT_PREPARE.json")["body"]
        else:
            prep=next(x["body"] for x in cs if x["op"]=="prepare_reference_trial")
        pt=prep["selection"]["target"]; hit=G.first_hit(meshes[0],sources[0]["views"]["front"],np.array(pt["pixel"]))
        assert pt["triangle"]==hit["triangle"]==v["body"]["decision_evidence"]["native_triangle"]
        vxs=faces[hit["triangle"]]; bw=np.array(hit["barycentric"])
        motion=float(bw@(xyz-orig)[vxs]@axis); remain=float(bw@(hist-xyz)[vxs]@axis)
        assert abs(motion-v["body"]["decision_evidence"]["center_outward_motion_mm"])<.0002
        score=G.score_engineering(orig,hist,xyz,faces,axis)
        safety=G.lock_checks(ok.get("review") or next(x["body"] for x in cs if x["op"]=="review"))
        folds=G.fold_changes(orig,xyz,faces)
    missing=[role for role in REQUIRED if role not in published]
    if name=="prepared_A":
        assert missing==["portrait_before"] and not links
    else:
        assert not missing
        bad,good=[x for x in cs if x["op"]=="decide_preview"]
        assert bad["wire"]["isError"] and not bad["body"]["host_mutation_started"] and good==c
        assert bad["args"]["delivery"]=="save_copy_and_reopen" and {k:v for k,v in bad["args"].items() if k!="delivery"}==good["args"]
        assert good["args"]["decision"]=="retain" and ok["decision_stages"]["native_host_requests"]==1
        assert good["args"]==v["body"]["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
        assert good["args"]["decision_ref"] in received["text"] and "retain_and_verify" in received["text"]
        reject_raw=next(f for f in frames if f["turn"]==endturn and f["at_ns"]>=bad["provider"]["wire_returned_ns"] and bad["body"]["error"] in f["text"])
        assert reject_raw["at_ns"]<good["provider"]["wire_sent_ns"]
        out["retry"]={"only_extra_field":{"delivery":bad["args"]["delivery"]},"reject_rpc":bad["provider"]["request_id"],
                      "successful_rpc":good["provider"]["request_id"],"error_input_s":ts(reject_raw["at_ns"]),
                      "successful_send_s":ts(good["provider"]["wire_sent_ns"]),
                      "correct_request_already_in_photo_response":True,"error_supplied_next_actions":bool(bad["body"].get("next_actions")),
                      "s_between_error_input_and_correct_request":sec(good["provider"]["wire_sent_ns"]-reject_raw["at_ns"])}
    if name=="prepared_B":
        assert set(links)=={published[r] for r in REQUIRED}|{Path(saved["path"]).as_posix()} and len(links)==5
    else:
        assert not final
    out.update(first_full_photo_input_s=ts(received["at_ns"]),blocks_in_photo_input=len(received["images"]),
               required_hashes={r:roles[r] for r in REQUIRED},published=published,missing_original_roles=missing,
               ordinary_verified_input_s=ts(ack["at_ns"]),seconds_left_after_verified_input=sec(deadline-ack["at_ns"]),
               saved_model_file=cold_job["source"], ordinary_cold_pid=proc["pid"],fresh_blender=cold,
               point=pt["pixel"], face=pt["triangle"],center_outward_mm=motion,remaining_history_gap_mm=remain,
               score=score,safety=safety,adjacent_folds=folds)
    return out


def main():
    out={"implementation":IMP,"custody":custody(),"runtime_products":versions(),"engineering":engine()}
    gallery=record(G.recheck.GALLERY)["cases"]["artec"]["sources"]
    sources=[gallery[k] for k in ("current","historical")]
    axis=np.array(record(G.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["direction"])
    with np.load(verified(sources[0]["native"])) as a,np.load(verified(sources[1]["native"])) as b:
        out["formal"]={n:analyze_slot(F/n,sources,(a,b),axis) for n in SLOTS}
    aa,bb=(out["formal"][n] for n in SLOTS[:2])
    assert aa["required_hashes"]==bb["required_hashes"] and aa["fresh_blender"]["array_sha256"]==bb["fresh_blender"]["array_sha256"]
    assert [out["formal"][n]["calls"] for n in SLOTS]==[5,3,11,4]
    (HERE/"RESULT.json").write_bytes((json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode())
    print("086 independent checks complete")


if __name__=="__main__":
    main()
