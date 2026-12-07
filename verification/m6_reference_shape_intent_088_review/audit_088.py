"""Reproduce the 088 review from frozen inputs, application frames and Blender coordinates."""
import base64
import json
import re
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent/"m6_reference_shape_intent_088"))
import freeze_088 as cal

old = cal.prior
a, G, record, verified, digest = old.a, old.G, old.record, old.verified, old.digest
R = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088")
F = R/"consumer/formal_001"
IMP = "a84460b7a9553e936fc7517bac30c7306ed630d1"
B = "31652cca8b4c3f54c09a382277c71f8020e23d7e"
CASE = HERE.parent/"m6_reference_shape_intent_088/CASEBOOK.json"
BOOK = record(CASE)
BLIND_COMMIT = "15af5df31"
GIT_EVIDENCE = ":verification/m6_plugin_refine_reference_shape_intent_088/EVIDENCE.json"


def png(path):
    with Image.open(path) as im:
        im.load()
        assert im.format == "PNG"
        return im.size


def custody():
    evidence = json.loads(old.git("show", IMP + GIT_EVIDENCE))
    inv = record(verified(evidence["inventory"]))
    paths = set()
    for row in inv["files"]:
        p = verified(row).resolve()
        assert p == (R/row["relative"]).resolve() and p.is_relative_to(R) and p not in paths
        paths.add(p)
    assert len(paths) == inv["entries"] and sum(p.stat().st_size for p in paths) == inv["file_bytes"]
    root = R/"cleanup_088_receipts"
    result = record(root/"CLEANUP_RESULT.json")
    deleted = [r["file"] for r in old.jsonl(root/"ACTUAL_DELETIONS.jsonl")]
    gone = {(R/r["relative"]).resolve() for r in deleted}
    assert len(gone) == len(deleted) == result["counts"]["removed_files"]
    assert all(p.is_relative_to(R) and not p.exists() for p in gone) and gone.isdisjoint(paths)
    size = sum(r["bytes"] for r in deleted)
    assert size == result["counts"]["removed_bytes"]
    counts = {}
    for group in ("reopened", "reopened_shared_read_only_links"):
        counts[group] = 0
        for r in result[group]:
            assert digest(r["path"]) == r["receipt"]["sha256"]
            if Path(r["path"]).suffix.lower()==".png":
                png(r["path"]); counts[group]+=1
            else:
                assert Path(r["path"])==verified(record(old.F/"artec_full_B/independent_082_native/JOB.json")["source"])
    assert not result["final_process_check"]["processes"] and not result["final_process_check"]["listeners"]
    return dict(files=len(paths), bytes=inv["file_bytes"], manifest_sha256=evidence["inventory"]["sha256"],
                removed_files=len(gone), removed_bytes=size, decoded_pngs=counts, live_at_close=0)


def check_product(slot, rev, products):
    meta = record(verified(record(slot/"RESULT.json")["candidate"]))["product"]
    assert meta["commit"] == rev
    ident = meta["identity"]
    if rev not in products:
        rows = ident["source_files"]
        spool = BytesIO(old.git("cat-file", "--batch", input="".join(f"{rev}:{r['path']}\n" for r in rows).encode()))
        for r in rows:
            _, kind, n = spool.readline().split()
            assert kind == b"blob" and a.sha(spool.read(int(n))) == r["sha256"] and spool.read(1) == b"\n"
        assert not spool.read()
        products[rev] = dict(files=len(rows), source_sha256=ident["source_sha256"])
    assert products[rev]["source_sha256"] == ident["source_sha256"]


def no_direction(body):
    sh = body["shape_evidence"]
    cross = sh["cross_draft_same_material"]
    assert all(r["paired_same_material_location"] == 0 for r in cross["coverage"].values())
    assert not body["geometry_edit_authorized"] and body["writes"] == 0 and not body["observation_to_trial"]["candidates"]
    assert cross["repair_direction"] is None and body["repair_direction"]["status"] == "unknown"
    intent = sh.get("shape_intent")
    if intent is not None:
        rest = intent["restoration"]
        assert rest["status"] == "unknown" and rest["material_pair_coverage"] == cross["coverage"]
        assert all(rest[k] is None for k in ("restoration_direction","target_surface","displacement_mm"))
        assert intent["preference_comparison"]["geometry_edit_authorized"] is False
        for s in sh["sections_in_source_order"]:
            sec = s["section"]
            group = next(v for v in intent["separate_sections"].values() if v["source"] == s["source"])
            assert group["runs"] == cal.group_stations(sec.get("trace_mm",[]))
    return sh


def wind():
    src = record(G.recheck.GALLERY)["cases"]["wind"]["sources"]
    surfaces = {k:cal.ArchivedSurface(v) for k,v in src.items()}
    A, W = R/"engineering/a01/A_wind", R/"engineering/b02/B_wind"
    traces = {}; errors = []; work={}
    for axis,tag in (("toward_cheek","TRUE_087_TOWARD_CHEEK"),("screen_right","TRUE_087_SCREEN_RIGHT")):
        raw=[G.ordinary(p,tag) for p in (A,W)]
        aa,bb = (no_direction(b) for b in raw)
        unit=lambda b:{k:v for k,v in b["regional_work"].items() if k!="wall_ns"}
        assert unit(raw[0])==unit(raw[1]) and raw[0]["image_bytes"]==raw[1]["image_bytes"]
        assert not any(unit(raw[1])[k] for k in ("geometry_solver_calls","preview_attempts_used"))
        work[axis]={**unit(raw[1]),"returned_image_bytes_each_arm":raw[1]["image_bytes"]}
        assert aa["sections_in_source_order"] == bb["sections_in_source_order"] and "shape_intent" not in aa
        traces[axis] = {}
        for s in bb["sections_in_source_order"]:
            who,sec=s["source"],s["section"]
            assert sec["trace_mm"] == BOOK["baseline_wind"]["actual_087"][axis]["sources"][who]["trace_mm"]
            native=surfaces[who].section(sec["anchor_pixel"],axis)
            assert native["anchor_face"]==sec["anchor_triangle"] and sec["skin_material_registered"]==(who=="current")
            for (x,y),(xx,yy,_) in zip(sec["trace_mm"],native["rows"],strict=True):
                assert x==xx and (y is None)==(yy is None)
                if y is not None:
                    errors.append(abs(y-yy))
            traces[axis][who] = dict(trace_mm=sec["trace_mm"],known=sec["covered"],total=sec["stations"])
    assert len(errors)==40 and max(errors)<cal.PAIR_EPS_MM
    get=lambda t:G.ordinary(W,t)
    full=get("FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE")
    sh=no_direction(full)
    assert [k["section"]["covered"] for k in sh["sections_in_source_order"]]==[15,15]
    native_values=[]
    for s in sh["sections_in_source_order"]:
        sec=s["section"]; nat=surfaces[s["source"]].section(sec["anchor_pixel"],sec["axis"])
        assert nat["anchor_face"]==sec["anchor_triangle"]
        rows=nat["rows"]
        assert all(x==xx and abs(y-yy)<cal.PAIR_EPS_MM for (x,y),(xx,yy,_) in zip(sec["trace_mm"],rows,strict=True))
        native_values.append((rows[0][1]+rows[-1][1])*.5-rows[len(rows)//2][1])
    diff=full["feature_comparison"]["target_minus_reference"]
    assert abs(diff-(native_values[0]-native_values[1]))<cal.PAIR_EPS_MM
    coverage=sh["cross_draft_same_material"]["coverage"]
    assert [coverage[k]["attempted"] for k in ("target","reference")]==[1,81]
    blocked=no_direction(get("TRUE_OCCLUSION_UNKNOWN_CURRENT_SECTION"))["sections_in_source_order"]
    assert blocked[0]["section"]["status"]=="unknown" and not blocked[0]["section"].get("trace_mm")
    assert blocked[1]==sh["sections_in_source_order"][1]
    assert no_direction(get("ACTUAL_RESTORED_FULL_HORIZONTAL"))==sh
    swapped=no_direction(get("REVERSED_REQUEST_ROLES_KEEP_TRUE_SOURCE"))
    assert [s["source"] for s in swapped["sections_in_source_order"]]==["historical","current"]
    for s in swapped["sections_in_source_order"]:
        assert s["section"]["trace_mm"]==traces["toward_cheek"][s["source"]]["trace_mm"]
    guards={}
    for n in ("UNKNOWN_ORIGINAL_CREDENTIAL_REFUSED","OUTSIDE_ORIGINAL_REFUSED","FOREIGN_SESSION_REFUSED","READ_ONLY_SCENE_REFUSES_PREVIEW"):
        b=get(n);assert b["execution_status"]=="not_executed" and not b["host_mutation_started"]
        guards[n]=b["error"]
    def native(folder,t):
        return record(folder/(t+".json"))["response"]["result"]["result"]
    for p in (A,W):
        assert native(p,"SOURCE_BEFORE")==native(p,"SOURCE_AFTER")
    numeric=record(R/"NUMERIC_RUNS.json")["numeric_controls"]
    for k,g in BOOK["baseline_wind"]["numeric_controls"].items():
        assert numeric[k]==g
    return dict(separately_measured=traces,known=len(errors),missing=6,max_abs_native_replay_mm=max(errors),paired_work=work,
                complete_profiles=dict(product_diff_mm=diff,independent_diff_mm=native_values[0]-native_values[1],
                measured_each=15,cross_draft_coverage=coverage,restoration_direction=None),
                real_foreground_removed_and_restored=True,swapped_source_order=True,rejections=guards)


def artec():
    folder=R/"engineering/b03/B_artec"; get=lambda t:G.ordinary(folder,t)
    changed,normal=[get("TRUE_087_ARTEC_"+k)["target"] for k in ("CHANGED","UNCHANGED")]
    assert all(t["coverage"]["paired_same_material_location"]==81 for t in (changed,normal))
    assert changed["same_location_history"]["inward"]==57 and normal["same_location_history"]["within_repeatability"]==81
    prep=get("CURRENT_SELECTED_POINT_MODERATE_PREPARATION");selection=prep["selection"]["target"]
    assert prep["writes"]==0 and prep["trial_attempts_remaining"]==1 and selection["triangle"]==73260
    args=record(folder/"TRIAL_VIA_EXACT_RETURNED_ACTION.json")["request"]
    trial=get("TRIAL_VIA_EXACT_RETURNED_ACTION")
    assert args==prep["next_actions"]["preview"]["arguments"] and trial["strength"]=="moderate"
    media,roles,links=a.ordinary_media(folder)
    assert all(k in links for k in old.ROLES)
    safety=G.lock_checks(get("ACTUAL_REVIEW_PROTECTION_AND_CONTACT"))
    back=get("ACTUAL_REVERT_AND_VERIFY")
    assert back["base_evaluated_geometry_exact"] and back["owned_key_removed"] and back["current_state"]["exact"]
    assert back["current_state"]["preview_ref"] is None and back["current_state"]["trial_attempts_used"]==1
    assert get("DISCARDED_DRAFT_REFERENCE_CANNOT_BE_USED_AGAIN")["execution_status"]=="not_executed"
    # The image service persisted the original and preview as private Blender snapshots.
    render_files=list((folder/"delivery").rglob("*.blend"))
    assert len(render_files)==2 and all(p.name=="render_snapshot.blend" and p.is_relative_to(folder/"delivery/.local_refine_views") for p in render_files)
    source=record(G.recheck.GALLERY)["cases"]["artec"]["sources"]
    axis=np.array(record(G.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["direction"])
    olddir=old.F/"artec_full_B/independent_082_native"
    with np.load(folder/"ACTUAL_NATIVE_BEFORE.npz") as before, np.load(folder/"ACTUAL_NATIVE_PREVIEW.npz") as draft, \
         np.load(folder/"ACTUAL_NATIVE_RESTORED.npz") as after, np.load(olddir/"NATIVE.npz") as saved, \
         np.load(verified(source["historical"]["native"])) as ref, np.load(verified(source["current"]["native"])) as current:
        xyz,x0,faces=draft["world_mm"],before["world_mm"],before["faces"]
        assert all(np.array_equal(faces,f) for f in (after["faces"],draft["faces"],saved["faces"],current["triangles"]))
        assert np.array_equal(after["world_mm"],x0) and np.array_equal(x0,saved["zero_mm"]) and np.array_equal(xyz,saved["world_mm"])
        assert np.array_equal(x0,current["world"]*1000)
        ray=G.first_hit(current,source["current"]["views"]["front"],np.array(selection["pixel"]))
        assert ray["triangle"]==73260
        bc=np.array(ray["barycentric"]); corners=faces[73260]; hist=ref["world"]*1000
        score=G.score_engineering(x0,hist,xyz,faces,axis)
        assert score["moved"]==64 and score["normal_moves"]==score["outside_moves"]==0
        assert np.isclose(score["before"]["rms_mm"],.305150,atol=.000001) and np.isclose(score["after"]["rms_mm"],.275918,atol=.000001)
        job=record(olddir/"JOB.json");cold=a.prior.fresh(job,xyz,x0,faces)
        return dict(written_088_delivery=False,private_render_snapshots=len(render_files),prior_087_deliverable=cold["source"],fresh_key_readback=cold["array_sha256"],
                    faces=len(faces),vertices=len(x0),native_triangle=73260,before_after_equal=True,remaining_attempts=0,
                    own_center_outward_mm=float(bc@(xyz-x0)[corners]@axis),remaining_mm=float(bc@(hist-xyz)[corners]@axis),
                    heldout=score,contact=safety,image_blocks=len(media),required_originals={k:links[k] for k in old.ROLES})


def app_preflight():
    runs={}
    for task in ("preflight","complete"):
        pair={}
        for arm in ("a","b"):
            p=next(x for x in (R/"consumer"/(task+"_"+arm+"_001")).iterdir() if x.is_dir())
            assert record(p/"RESULT.json")["count_actual_turns"]==0
            acts=old.app_operator_calls(p)
            table=[]
            for act in acts:
                blocks=act["reply"]["content"]
                t=next(i["text"] for i in blocks if i["type"]=="text")
                b=json.loads(t);no_direction(b)
                imgs=[a.sha(base64.b64decode(i["data"],validate=True)) for i in blocks if i["type"]=="image"]
                table.append((len(t.encode()),imgs,b["shape_evidence"]["sections_in_source_order"],act["arguments"]))
            pair[arm]=table
        assert all(v[1:]==w[1:] for v,w in zip(pair["a"],pair["b"],strict=True))
        runs[task]=[dict(A_bytes=v[0],B_bytes=w[0],difference=w[0]-v[0]) for v,w in zip(pair["a"],pair["b"])]
    return runs


def formal(slot,arm,pref,products,labels):
    check_product(slot, B if arm=="B" else cal.PRODUCT, products)
    window=record(slot/"MODEL_WINDOW.json")
    calls=a.direct_calls(slot);frames=a.model_stream(slot)
    tx=[r["params"] for r in old.jsonl(slot/"app_protocol/TX.jsonl") if r.get("method")=="turn/start"]
    questions=[BOOK["formal"]["first_question"],BOOK["formal"]["preferences"][pref]]
    turns=[]; finals=[]; times=[]
    assert a.sec(window["absolute_deadline_ns"]-window["begin_ns"])==480
    for i,(t,q) in enumerate(zip(tx,questions,strict=True),1):
        folder=slot/f"turn_{i}";tr=record(folder/"TURN.json")
        assert t["threadId"]==window["thread_id"] and t["effort"]=="medium" and len(t["input"])==1 and t["input"][0]["text"]==q
        assert tr["status"]=="pass" and tr["turn_terminal_ns"]<=window["absolute_deadline_ns"]
        ans=(folder/"FINAL.txt").read_text("utf-8").strip()
        assert any(f["turn"]==tr["turn_id"] and f["role"]=="assistant" and f["text"].strip()==ans for f in frames)
        finals.append(ans);turns.append(tr);times.append(a.sec(tr["final_ns"]-tr["posted_ns"]))
    first=turns[0]; seal=record(slot/"FIRST_ANSWER_BEFORE_FOLLOWUP.json")
    assert verified(seal["answer"])==slot/"turn_1/FINAL.txt" and first["turn_terminal_ns"]<=seal["recorded_ns"]<turns[1]["posted_ns"]
    text="088-review\n"+"\n---\n".join(re.sub(r"\]\([^\r\n)]*\)","](原图)",t).strip() for t in finals)
    identity=a.sha(text.encode())[:10]; label=labels[identity]
    assert all(label[f"q{i}_excerpt"] in finals[i-1] for i in (1,2))
    assert len(calls)<=18 and not record(slot/"INTERNAL_M4_BUSINESS.json")["nested_calls"]
    axes=[]; errors=[]; photos=set(); ids=[]
    for c in calls:
        assert c["turn"]==first["turn_id"] and c["op"] in ("compare_reference","reference_gallery")
        p=c["provider"]
        at=next(f for f in frames if f["turn"]==c["turn"] and p["wire_returned_ns"]<=f["at_ns"]<first["final_ns"]
                and a.includes_wire_text(f,c["wire"]["content"][0]["text"]))
        b=c["body"];ids.append((c["op"],p["request_id"],at["offset"]))
        if b.get("status")=="error":
            assert not b.get("host_mutation_started")
            errors.append(b["error"])
        if b.get("status")=="regional_reference_compared":
            sh=no_direction(b)
            assert ("shape_intent" in sh)==(arm=="B")
            for s in sh["sections_in_source_order"]:
                sec=s["section"];axis=sec["axis"]
                assert sec["trace_mm"]==BOOK["baseline_wind"]["actual_087"][axis]["sources"][s["source"]]["trace_mm"]
                photos.add(Path(s["original_link"]).as_posix())
            axes.append(axis)
    hashes=[h for f in frames if f["turn"]==first["turn_id"] for h in f["images"]]
    assert len(photos)==2 and sorted(digest(p) for p in photos)==sorted(hashes)
    assert set(a.original_links(finals[0]))==photos and all(png(p)==(1440,1440) for p in photos)
    assert not any(f["images"] for f in frames if f["turn"]==turns[1]["turn_id"])
    sig=lambda k:record(slot/f"NATIVE_{k}_APP.json")["response"]["result"]["result"]
    close=record(slot/"RESULT.json")["app_close"]
    assert sig("BEFORE")==sig("AFTER") and close["exit_code"]==0 and not close["pids"]
    usage=[r["params"]["tokenUsage"]["total"] for r in old.jsonl(slot/"app_protocol/RX.jsonl") if r.get("method")=="thread/tokenUsage/updated"][-1]
    return dict(arm=arm,preference=pref,blind_id=identity,first=label["q1"],followup=label["q2"],axes=axes,
                calls=[len(calls),0],errors=errors,post_to_answer_s=times,rpc_id_and_actual_model_frame=ids,
                linked_images=sorted(photos),image_blocks_by_turn=[len(hashes),0],usage=usage,original_state_preserved=True)


def main():
    assert digest(CASE)=="8d86e4392228d9e2f0486805e768bcf33466b0b053df1dd21f514a1ad603e01c"
    assert old.git("show",BLIND_COMMIT+":verification/m6_reference_shape_intent_088_review/TEXT_REVIEW.json")== (HERE/"TEXT_REVIEW.json").read_bytes()
    labels=record(HERE/"TEXT_REVIEW.json")["cases"]
    result=dict(implementation=IMP,casebook=digest(CASE),custody=custody(),wind=wind(),artec=artec(),zero_model_app=app_preflight())
    products={};slots={f"s{i:02d}":formal(F/f"s{i:02d}",arm,pref,products,labels)
                       for i,(arm,pref) in enumerate(BOOK["formal"]["order"],1)}
    assert len({s["blind_id"] for s in slots.values()})==4 and sum(s["calls"][0] for s in slots.values())==17
    m=record(R/"scoring/AUDITED_088_FINAL.json")
    locked=record(verified(m["pre_unblind_locked_judgments"]))
    assert locked and m["arm_formal_passes_by_question"]=={"A":{"1":0,"2":2},"B":{"1":0,"2":2}}
    waits={}
    for p in ("gentler","stronger"):
        v={s["arm"]:s for s in slots.values() if s["preference"]==p}
        waits[p]=round(v["A"]["post_to_answer_s"][1]-v["B"]["post_to_answer_s"][1],3)
    result.update(products=products,formal=slots,prior_scoring=m["arm_formal_passes_by_question"],
                  independent_first_by_arm={k:dict(Counter(s["first"] for s in slots.values() if s["arm"]==k)) for k in ("A","B")},
                  followup_post_to_answer_A_minus_B_s=waits,
                  tokens={k:sum(s["usage"][k] for s in slots.values()) for k in ("inputTokens","cachedInputTokens","outputTokens")})
    (HERE/"RESULT.json").write_bytes((json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8"))
    print(result["custody"],result["independent_first_by_arm"],waits,result["tokens"])


if __name__=="__main__":
    main()
