"""Verify cycle 087 against captured RPCs, actual App inputs, source geometry and deliverables."""
import json
import subprocess
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_reviewed_draft_decision_086_review"))
import audit_086 as a
from audit_086 import G, digest, jsonl, record, verified

R = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087")
F, E = R/"consumer/formal_001", R/"engineering"
PLAN = HERE.parent/"m6_decision_argument_recovery_087/CASEBOOK.json"
P = record(PLAN)
IMP = "f178edd8ea14c894ee32cbef1f9112b96fd08251"
B = "569f81357e1c92fd18b3001d179c3bf8389e43af"
ROLES = ("closeup_before", "closeup_preview", "portrait_before", "portrait_preview")


def git(*args, **kw):
    return subprocess.check_output(["git", *args], cwd=HERE, **kw)


def custody():
    assert digest(PLAN) == "9dac4149f5c985f1f7ca5d5e6bfa7306e10f28f40cfc5876881e4fabb8c08644"
    evidence = json.loads(git("show", IMP + ":verification/m6_plugin_refine_decision_argument_recovery_087/EVIDENCE.json"))
    inv = record(verified(evidence["inventory"]))
    paths = set()
    for row in inv["files"]:
        p = verified(row).resolve()
        assert p == (R/row["relative"]).resolve() and p.is_relative_to(R) and p not in paths
        paths.add(p)
    assert len(paths) == inv["entries"] and sum(p.stat().st_size for p in paths) == inv["file_bytes"]
    d = R/"cleanup_087_receipts"
    cleanup = record(d/"CLEANUP_RESULT.json")
    removed = [r["file"] for r in jsonl(d/"ACTUAL_DELETIONS.jsonl")]
    gone = {(R/r["relative"]).resolve() for r in removed}
    assert len(gone) == len(removed) == cleanup["counts"]["removed_files"]
    assert all(p.is_relative_to(R) and not p.exists() and p not in paths for p in gone)
    size = sum(r["bytes"] for r in removed)
    assert size == cleanup["counts"]["removed_bytes"]
    reopened = {}
    for key in ("reopened","reopened_shared_read_only_links"):
        suffix = Counter()
        for row in cleanup[key]:
            p = Path(row["path"])
            assert digest(p) == row["receipt"]["sha256"]
            if p.suffix.lower() == ".png":
                with Image.open(p) as im:
                    im.load()
            suffix[p.suffix.lower()] += 1
        reopened[key] = dict(suffix)
    assert not cleanup["final_process_check"]["processes"] and not cleanup["final_process_check"]["listeners"]
    return dict(manifest_sha256=evidence["inventory"]["sha256"], entries=len(paths), bytes=inv["file_bytes"],
                removed_files=len(gone), removed_bytes=size, after_cleanup_files=reopened,
                ports_at_close=len(set(record(d/"PLAN.json")["cleanup"]["resource_release"]["ports"])))


def versions():
    out = {}
    for name in P["formal"]["order"]:
        s = F/name
        meta = record(verified(record(s/"RESULT.json")["candidate"]))["product"]
        rev = meta["commit"]
        assert rev == (P["stock"]["commit"] if name=="recovery_A" else B)
        if name!="wind_readonly_B":
            assert record(s/"m4_runtime/BINDING.json")["m4_source_sha256"] == P["m4_fixed"]["runtime_sha256"]
        if rev not in out:
            rows = meta["identity"]["source_files"]
            blobs = BytesIO(git("cat-file","--batch",input="".join(f"{rev}:{r['path']}\n" for r in rows).encode()))
            for row in rows:
                _, typ, length = blobs.readline().split()
                assert typ==b"blob" and a.sha(blobs.read(int(length)))==row["sha256"] and blobs.read(1)==b"\n"
            assert not blobs.read()
            out[rev] = dict(source_sha256=meta["identity"]["source_sha256"], files=len(rows))
        assert out[rev]["source_sha256"] == meta["identity"]["source_sha256"]
    return out


def app_operator_calls(slot):
    res = record(slot/"RESULT.json")
    tx = [r for r in jsonl(slot/"app_protocol/TX.jsonl") if r.get("method")=="mcpServer/tool/call"]
    ids = {r["id"] for r in tx}
    rx = {r["id"]:r["result"] for r in jsonl(slot/"app_protocol/RX.jsonl") if r.get("id") in ids and "result" in r}
    assert len(ids) == len(tx) == len(rx) == len(res["calls"])
    acts = []
    for file,t in zip(res["calls"],tx,strict=True):
        row = record(verified(file))
        assert row["arguments"]==t["params"]["arguments"] and row["reply"]==rx[t["id"]]
        acts.append(row)
    return acts


def inspect_engineering():
    pairs = {}
    normalise = lambda d: {k:v for k,v in d.items() if k not in ("decision_ref","preview_ref")}
    for old in P["historical_requests_engineering_only"].values():
        face = old["previous_face"]
        old_calls=a.direct_calls(a.F/old["previous_slot"])
        prior_bad,= [c for c in old_calls if c["args"]==old["error_request"]]
        assert prior_bad["body"]==old["error_reply"] and prior_bad["wire"]["isError"]
        pair = {}
        hashes = []
        for arm,version in (("A","a01"),("B","b02")):
            folder = E/version/f"{arm}_{face}"
            get = lambda n:G.ordinary(folder,n)
            err = get("EXACT_OLD_WRONG_RETAIN")
            raw = record(folder/"EXACT_OLD_WRONG_RETAIN.json")
            args = raw["request"]
            assert normalise(args)==normalise(old["error_request"])
            assert err["execution_status"]=="not_executed" and not err["host_mutation_started"] and not err["executed"]
            sig = lambda tag: record(folder/(tag+".json"))["response"]["result"]["result"]
            assert sig("ACTUAL_ACTIVE_DRAFT")==sig("NATIVE_AFTER_ACTUAL_ERROR_SAME_DRAFT")
            if arm=="B":
                before = sig("NATIVE_ATTEMPTS_ACTIVE_AND_COMMITS_BEFORE_ERROR")
                assert before==sig("NATIVE_ATTEMPTS_ACTIVE_AND_COMMITS_AFTER_ERROR")
                state = json.loads(before.split("=",1)[1])
                assert state["active"]==args["preview_ref"] and state["used"]==1 and not state["native_commits"]
            images,roles,links = a.ordinary_media(folder)
            assert all(roles[r]==old["required_originals"][r] and r in links for r in ROLES)
            with np.load(folder/"ACTUAL_NATIVE_PREVIEW.npz") as mesh:
                hashes.append((a.sha(mesh["world_mm"].tobytes()),a.sha(mesh["faces"].tobytes()),images))
            good = get("ACTUAL_RETAIN_AND_VERIFY")
            asked = record(folder/"ACTUAL_RETAIN_AND_VERIFY.json")["request"]
            assert asked=={k:v for k,v in args.items() if k!="delivery"}
            assert good["status"]=="verified" and digest(good["save_receipt"]["path"])==good["saved_file"]["sha256"]
            assert all(good["verification"]["readback"]["checks"].values())
            guide = err.get("decision_argument_recovery")
            if arm=="B":
                assert guide["native_read_requests"]==1 and guide["next_request"]["arguments"]==asked
                view = get("SAME_DRAFT_NEUTRAL_ORIGINALS")
                assert guide["next_request"] == view["reviewed_draft"]["choices"]["retain_and_verify"]
                retry, alt = get("IDENTICAL_OPERATION_AFTER_LOST_REPLY"), get("LEGACY_VERIFY_BY_SAME_OPERATION_ID")
                assert retry["decision_stages"]["native_host_requests"]==0 and retry["verification_cache_hit"]
                assert good["operation_id"]==retry["operation_id"] and good["saved_file"]==retry["saved_file"]
                assert alt["verified"] and get("OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE")["decision_argument_recovery"]["status"]=="unavailable"
            else:
                assert not guide
            pair[arm] = dict(error_rpc=raw["rpc_id"], error_text_bytes=raw["text_utf8_bytes"],
                             validation_s=a.sec(guide["native_read_wall_ns"]) if guide else None,
                             same_draft_separate_save=True)
        assert hashes[0]==hashes[1]
        pair["extra_bytes"] = pair["B"]["error_text_bytes"]-pair["A"]["error_text_bytes"]
        pair["matching_preview_sha256"]=hashes[0][0]
        pairs[str(face)]=pair
    negatives = {}
    for grp,tags in {
        "B_safety":("NO_EXPLICIT_CHOICE","NONSTRING_DECISION_REFERENCE","WRONG_DELIVERY","WRONG_SESSION","OTHER_EXTRA_FIELD",
                    "REAL_MISSING_PORTRAIT_BEFORE","REAL_MIXED_DRAFT_DECISION_REF","REAL_MIXED_DRAFT_PREVIEW_REF",
                    "REVERT_WITH_SAVE_FIELD","ACTUAL_PINNED_INPUT_BYTES_CHANGED","MALFORMED_RETAIN_ON_ACTUALLY_REVERTED_DRAFT"),
        "B_external":("ACTUAL_NO_RECOVERY_AFTER_GEOMETRY_CHANGED",),
        "B_wind":("WIND_READONLY_WRONG_SAVE",)}.items():
        for tag in tags:
            b=G.ordinary(E/"c01"/grp,tag)
            guide=b.get("decision_argument_recovery",{})
            assert b["execution_status"]=="not_executed" and not b["host_mutation_started"] and not guide.get("next_request")
            negatives[tag] = guide.get("reason") or b["error"]
    gate = record(R/"consumer/app_gate_001/SUMMARY.json")
    lanes={}
    for n,e in gate["slots"].items():
        slot = verified(e).parent
        assert record(slot/"RESULT.json")["count_actual_turns"]==0
        lanes[n]=len(app_operator_calls(slot))
    return dict(pairs=pairs, rejected_controls=negatives, zero_model_app_calls=lanes)


def picture_difference(links):
    out={}
    for kind in ("closeup","portrait"):
        pix=[]
        for state in ("before","preview"):
            with Image.open(links[f"{kind}_{state}"]) as p:
                pix.append(np.array(p.convert("RGB"),dtype=np.int16))
        delta=np.abs(pix[0]-pix[1]).max(axis=2)
        out[kind]=dict(pixels=int(delta.size),changed=int(np.count_nonzero(delta)),
                       at_least_4_of_255=int((delta>=4).sum()),max_channel=int(delta.max()))
    return out


def check_wind(slot,calls,frames,turns,finals):
    sealed=record(slot/"FIRST_ANSWER_BEFORE_FOLLOWUP.json")
    assert verified(sealed["answer"])==slot/"turn_1/FINAL.txt"
    assert turns[0]["turn_terminal_ns"]<=sealed["recorded_ns"]<turns[1]["posted_ns"]
    assert all(c["turn"]==turns[0]["turn_id"] for c in calls)
    table={}; photos=set()
    for c in [v for v in calls if v["body"].get("status")=="regional_reference_compared"]:
        b=c["body"]
        assert b["writes"]==0 and not b["geometry_edit_authorized"] and not b["observation_to_trial"]["candidates"]
        assert b["repair_direction"]["status"]=="unknown" and b["feature_comparison"]["target_minus_reference"] is None
        assert all(b[k]["coverage"]["paired_same_material_location"]==0 and b[k]["coverage"]["attempted"]==81 for k in ("target","reference"))
        s=b["shape_evidence"]["sections_in_source_order"]
        assert [i["source"] for i in s]==["current","historical"]
        received=next(f for f in frames if f["turn"]==c["turn"] and f["at_ns"]>=c["provider"]["wire_returned_ns"]
                      and "cross_draft_same_material" in f["text"] and all(i["section"]["axis"] in f["text"] for i in s))
        for i in s:
            trace=i["section"]["trace_mm"]
            assert sum(v is not None for _,v in trace)==i["section"]["covered"]
            assert str(next(abs(v) for _,v in trace if v)).rstrip("0") in received["text"]
            table.setdefault(i["section"]["axis"],{})[i["source"]]=trace
            photos.add(Path(i["original_link"]).as_posix())
    cc=table["toward_cheek"]["current"]
    assert [k for k,v in cc if v is not None]==[0.,0.5,1.,1.5] and [k for k,v in cc if v is None]==[2.,2.5,3.,3.5]
    assert cc[3][1]==1.513809 and all(v is not None for _,v in table["toward_cheek"]["historical"])
    assert [sum(v is not None for _,v in table["screen_right"][key]) for key in ("current","historical")]==[13,15]
    assert "优先削弱" in finals[0] and "缓和" in finals[0] and "后半段只有 4/8" in finals[1]
    assert set(a.original_links(finals[0]))==photos
    sensed={h for f in frames if f["turn"]==turns[0]["turn_id"] for h in f["images"]}
    for p in photos:
        assert digest(p) in sensed
        with Image.open(p) as im:
            im.load()
            assert im.size==(1440,1440)
    sig=lambda side:record(slot/f"NATIVE_{side}_APP.json")["response"]["result"]["result"]
    assert sig("BEFORE")==sig("AFTER")
    return dict(cross_draft_matches=0, attempted=81, measured_separately=table, immutable_scene=True,
                q1_original_links=sorted(photos), q1_direction_supported=False,
                q2_explicit_styling_preference_only=True, q2_new_scene_calls=0,
                q2_reported_second_half="4/8",actual_second_half_valid_of_four=0)


def formal(name,sources,meshes,axis):
    slot=F/name
    recovery=name.startswith("recovery"); wind=name.startswith("wind")
    qs=([P["formal"]["recovery"]["question"]] if recovery else P["formal"]["wind" if wind else "artec"]["questions"])
    window=record(slot/"MODEL_WINDOW.json")
    t0,deadline=window["begin_ns"],window["absolute_deadline_ns"]
    assert a.sec(deadline-t0)==(240 if recovery else 480)
    traffic=[x["params"] for x in jsonl(slot/"app_protocol/TX.jsonl") if x.get("method")=="turn/start"]
    frames=a.model_stream(slot); calls=a.direct_calls(slot); nested=record(slot/"INTERNAL_M4_BUSINESS.json")["nested_calls"]
    assert len(calls)+len(nested)<=(6 if recovery else 18)
    assert all(t0<=c["provider"]["wire_sent_ns"]<=c["provider"]["wire_returned_ns"]<=deadline for c in calls)
    turns=[]; finals=[]; clocks=[]
    for i,(tx,q) in enumerate(zip(traffic,qs,strict=True),1):
        d=slot/f"turn_{i}"; tr=record(d/"TURN.json"); final=(d/"FINAL.txt").read_text(encoding="utf8")
        assert tx["threadId"]==window["thread_id"] and tx["effort"]=="medium" and tx["input"][0]["text"]==q
        assert tr["status"]=="pass" and tr["turn_terminal_ns"]<=deadline
        ax=next(f for f in frames if f["turn"]==tr["turn_id"] and f["role"]=="assistant" and f["text"].strip()==final.strip())
        assert ax["at_ns"]<=deadline and abs(ax["at_ns"]-tr["final_ns"])<50_000_000
        turns.append(tr); finals.append(final)
        clocks.append(dict(question_s=a.sec(tr["posted_ns"]-t0),final_s=a.sec(tr["final_ns"]-t0),
                           from_question_s=a.sec(tr["final_ns"]-tr["posted_ns"])))
    first=turns[0]["posted_ns"]
    ts=lambda t:a.sec(t-first)
    usage=[r["params"]["tokenUsage"]["total"] for r in jsonl(slot/"app_protocol/RX.jsonl") if r.get("method")=="thread/tokenUsage/updated"][-1]
    out=dict(turns=clocks,final_from_first_question_s=ts(turns[-1]["final_ns"]),calls=len(calls),nested_m4=len(nested),
             operations=[c["op"] for c in calls], usage=usage, whole_private_window_s=a.sec(record(slot/"RESULT.json")["wall_ns"]))
    if wind:
        assert len(traffic)==2 and all(len(x["input"])==1 for x in traffic) and not nested
        return {**out,**check_wind(slot,calls,frames,turns,finals)}
    if recovery:
        assert not nested
        operators=app_operator_calls(slot)
        vo=record(slot/"OPERATOR_ACTUAL_SAME_DRAFT_DECISION_VIEW.json")
        ro=record(slot/"OPERATOR_ACTUAL_REJECTED_RETAIN_REQUEST.json")
        for original,real in ((vo,operators[-2]),(ro,operators[-1])):
            assert original["request"]==real["arguments"] and original["reply"]==real["reply"]
        view=vo["body"]; media,roles,links=a.pictures(vo["reply"],view)
        inputs=traffic[0]["input"]; hand=json.loads(inputs[1]["text"])
        assert hand["issued_actions"]==view["reviewed_draft"]["choices"] and hand["attempted_request"]["arguments"]==ro["request"]
        assert hand["rejection"]==ro["reply"] and ro["body"]["execution_status"]=="not_executed"
        assert sorted(digest(x["path"]) for x in inputs[2:])==sorted(roles[k] for k in ROLES)
        pic=next(f for f in frames if f["role"]=="user" and inputs[1]["text"] in f["text"]
                 and sorted(f["images"])==sorted(roles[k] for k in ROLES))
        prep=record(slot/"OPERATOR_SETUP_EXPLICIT_PREPARE.json")["body"]
        assert len(operators)==5 and pic["at_ns"]<calls[0]["provider"]["wire_sent_ns"]
        if name=="recovery_B":
            assert len(calls)==1 and ro["body"]["decision_argument_recovery"]["next_request"]["arguments"]==calls[0]["args"]
            assert hand["issued_actions"]["retain_and_verify"]["arguments"]==calls[0]["args"]
            error_when=pic["at_ns"]
        else:
            assert len(calls)==3 and calls[1]["args"]==ro["request"] and calls[1]["wire"]["isError"]
            error_when=next(f["at_ns"] for f in frames if f["at_ns"]>=calls[1]["provider"]["wire_returned_ns"] and
                            calls[1]["body"]["error"] in f["text"])
            assert calls[-1]["args"]==hand["issued_actions"]["retain_and_verify"]["arguments"]
        out.update(operator_calls_before_question=len(operators),operator_error_in_input_s=ts(pic["at_ns"]),
                   model_repeated_delivery=(name=="recovery_A"),error_input_to_correct_request_s=a.sec(calls[-1]["provider"]["wire_sent_ns"]-error_when))
    else:
        init=P["formal"]["artec"]["initial_png"]
        assert len(traffic[0]["input"])==2 and len(traffic[1]["input"])==1 and digest(traffic[0]["input"][1]["path"])==init
        assert any(f["role"]=="user" and f["turn"]==turns[0]["turn_id"] and f["images"]==[init] for f in frames)
        assert out["operations"]==["compare_reference","reinspect_reference_point","compare_reference","prepare_reference_trial","preview","view_preview","decide_preview"]
        assert [c["turn"] for c in calls]==[turns[0]["turn_id"]]*3+[turns[1]["turn_id"]]*4 and not any(c["wire"]["isError"] for c in calls)
        assert all(c["body"]["writes"]==0 for c in calls[:3])
        obs=calls[0]["body"]["observation_to_trial"]["candidates"]
        assert calls[3]["args"]["observation_ref"] in [o["next_request"]["arguments"]["observation_ref"] for o in obs]
        inspect=a.prior.m4(slot,calls,frames,nested,meshes[0],sources[0]["views"]["front"],first)
        assert len(inspect)==1 and len(nested)==3
        preselection=next(f for f in frames if f["role"]=="assistant" and f["turn"]==turns[0]["turn_id"] and
                          f["at_ns"]<calls[0]["provider"]["wire_sent_ns"] and ("右" in f["text"] and "左" in f["text"]))
        s1,s2=[c["body"]["target"]["same_location_history"] for c in (calls[0],calls[2])]
        assert s1["inward"]==57 and s2["within_repeatability"]==81 and s2["maximum_displacement_mm"]==0
        prep=calls[3]["body"]; v=calls[-2]; view=v["body"]
        media,roles,links=a.pictures(v["wire"],view)
        pic=next(f for f in frames if f["at_ns"]>=v["provider"]["wire_returned_ns"] and f["images"]==media)
        out.update(preference_before_measure_s=ts(preselection["at_ns"]),m4_current_comparison=inspect,
                   first_box_inward_out_of_81=s1["inward"],other_box_all_81_unchanged=True,
                   trial_strength=calls[3]["args"]["strength"],natural_error_recovery_exercised=False,
                   picture_change=picture_difference(links))
    c=calls[-1]; ok=c["body"]; receipt=ok["save_receipt"]
    assert c["args"]==view["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
    assert ok["verified"] and ok["saved_file_unchanged"] and ok["decision_stages"]["native_host_requests"]==1
    assert all(ok["verification"]["readback"]["checks"].values())
    proc=ok["verification"]["process"]
    assert proc["process_reaped"] and proc["exit_code"]==0 and proc["pid"]==ok["verification"]["readback"]["pid"]!=receipt["saved_host_pid"]
    ack=next(f for f in frames if f["at_ns"]>=c["provider"]["wire_returned_ns"] and a.includes_wire_text(f,c["wire"]["content"][0]["text"]))
    assert ack["turn"]==turns[-1]["turn_id"] and ack["at_ns"]<turns[-1]["final_ns"]
    job=record(slot/"independent_082_native/JOB.json")
    assert verified(job["source"])==Path(receipt["path"])
    assert all(Path(p).is_file() for p in a.original_links(finals[-1]))
    needed={links[k] for k in ROLES}|{Path(receipt["path"]).as_posix()}
    assert needed.issubset(a.original_links(finals[-1]))
    assert set(a.original_links(finals[-1])).issubset(set(links.values())|needed)
    pt=prep["selection"]["target"]; faces=meshes[0]["triangles"]; x0=meshes[0]["world"]*1000; xh=meshes[1]["world"]*1000
    ray=G.first_hit(meshes[0],sources[0]["views"]["front"],np.array(pt["pixel"]))
    assert pt["triangle"]==ray["triangle"]==view["decision_evidence"]["native_triangle"]
    with np.load(slot/"independent_082_native/NATIVE.npz") as geo:
        xyz=geo["world_mm"]
        assert np.array_equal(geo["faces"],faces) and np.array_equal(geo["zero_mm"],x0)
        cold=a.prior.fresh(job,xyz,x0,faces)
        weights=np.array(ray["barycentric"]); corners=faces[ray["triangle"]]
        outward=float(weights@(xyz-x0)[corners]@axis); remain=float(weights@(xh-xyz)[corners]@axis)
        assert abs(outward-view["decision_evidence"]["center_outward_motion_mm"])<.0002
        score=G.score_engineering(x0,xh,xyz,faces,axis)
        folds=G.fold_changes(x0,xyz,faces); locks=G.lock_checks(ok["review"])
    out.update(four_actual_picture_input_s=ts(pic["at_ns"]),correct_request_s=ts(c["provider"]["wire_sent_ns"]),
               verified_into_model_s=ts(ack["at_ns"]),verified_to_final_s=a.sec(turns[-1]["final_ns"]-ack["at_ns"]),
               actual_originals={k:links[k] for k in ROLES},all_final_links=a.original_links(finals[-1]),
               fresh_blender=cold, selected_face=pt["triangle"],selected_pixel=pt["pixel"], center_outward_mm=outward,
               center_remaining_mm=remain,unmarked=score,contact=locks,adjacent_edges=folds)
    if not recovery:
        # Inspect the outgoing public final stream only. No private model reasoning is used.
        last=turns[-1]["terminal"]["items"]
        finalid=next(r["id"] for r in last if r.get("type")=="agentMessage" and r.get("text","").strip()==finals[-1].strip())
        deltas=[]
        for msg,t in zip(jsonl(slot/"app_protocol/RX.jsonl"),jsonl(slot/"app_protocol/RX_TIMES.jsonl"),strict=True):
            p=msg.get("params",{})
            if msg.get("method")=="item/agentMessage/delta" and p["itemId"]==finalid:
                deltas.append((t["at_ns"],p["delta"]))
        assert "".join(text for _,text in deltas).strip()==finals[-1].strip()
        assert all(v["provider"]["wire_sent_ns"]<ack["at_ns"] for v in calls)
        out.update(ack_to_first_final_character_s=a.sec(deltas[0][0]-ack["at_ns"]),
                   first_character_to_final_s=a.sec(turns[-1]["final_ns"]-deltas[0][0]),scene_calls_after_ack=0)
    return out


def main():
    review={"implementation":IMP,"casebook":digest(PLAN),"custody":custody(),"products":versions(),"engineering":inspect_engineering()}
    gallery=record(G.recheck.GALLERY)["cases"]["artec"]["sources"]
    sources=[gallery[k] for k in ("current","historical")]
    axis=np.array(record(G.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["direction"])
    with np.load(verified(sources[0]["native"])) as m0,np.load(verified(sources[1]["native"])) as m1:
        slots={name:formal(name,sources,(m0,m1),axis) for name in P["formal"]["order"]}
    A,Bs=slots["recovery_A"],slots["recovery_B"]
    assert A["fresh_blender"]["array_sha256"]==Bs["fresh_blender"]["array_sha256"]
    assert all(digest(A["actual_originals"][k])==digest(Bs["actual_originals"][k]) for k in ROLES)
    review.update(formal=slots, recovery_pair_difference_s=round(A["final_from_first_question_s"]-Bs["final_from_first_question_s"],6),
                  formal_scene_calls_including_m4=sum(s["calls"]+s["nested_m4"] for s in slots.values()),
                  formal_tokens={k:sum(s["usage"][k] for s in slots.values()) for k in ("inputTokens","cachedInputTokens","outputTokens")})
    (HERE/"RESULT.json").write_bytes((json.dumps(review,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())
    print("087 verified",review["recovery_pair_difference_s"],review["formal_tokens"])


if __name__=="__main__":
    main()
