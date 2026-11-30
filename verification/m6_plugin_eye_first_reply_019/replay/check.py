"""Compare the 019 presenter against original 018 transport, facts and PNGs."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns, process_time_ns

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"observe")]
from archived import OUTPUT, archived_frame_roles, business_sections, emit, identity, read, retransmittable, stamp, write
from presentation import Presenter

EXTRAS={"decision_evidence","image_delivery","observation_snapshot","image_delivery_note"}
MODES={"A":(False,False),"summary_only":(True,False),"dedupe_only":(False,True),"B":(True,True)}


def secure_body(body):
    text=emit(body).lower()
    for element in (b":\\\\",b":/",b"file://",b"hidden_truth",b"generator_label",b"truth_path"):
        assert element not in text


def pin_png(block):
    assert block["type"]=="image" and block["mimeType"]=="image/png"
    data=b64decode(block["data"],validate=True)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    return sha256(data).hexdigest(),data


def check_facts(original,new):
    if original["status"]!="organized_observation":
        assert "decision_evidence" not in new
        return None
    interpreted=new["decision_evidence"]
    atoms={a["evidence"]:a for a in original["sections"]}
    s=atoms["surface"]["facts"]
    n=atoms["normals"]["facts"]
    shape=interpreted["main_skin_position"]
    assert shape["evidence_ref"]==atoms["surface"]["evidence_ref"] and shape["unit"]=="m"
    assert "farther" in shape["positive"].lower()
    pairs=s["paired_visible_main_surface_pixels"]
    assert shape["compared"]==pairs and shape["registered"]==s["sampled_registered_pixels"]
    assert shape["median"]==s["median_current_minus_reference_view_depth_m"]
    assert shape["min_max"]==s["min_max_current_minus_reference_view_depth_m"]
    author=interpreted["authoring_vs_derived_direction"]
    authored=n["same_native_corner_authored_checks"]
    changed=n["pixels_with_different_authored_corner_values"]
    assert author["evidence_ref"]==atoms["normals"]["evidence_ref"] and author["paired_pixels"]==pairs
    assert author["authored_corners_checked_pixels"]==authored and author["authored_delta_pixels"]==changed
    assert author["median_geometric_face_delta_deg"]==n["median_face_orientation_angle_delta_deg"]
    assert author["median_shading_delta_deg"]==n["median_evaluated_shading_angle_delta_deg"]
    assert "face direction" in author["meaning"].lower() and "authored" in author["meaning"].lower()
    expected=("independent_authored_corner_values_differ" if changed else
              "no_authored_difference_on_checked_corners" if authored else "authored_corner_difference_unresolved")
    assert author["authored_status"]==expected and 0<=changed<=authored<=pairs
    withheld=[]
    frames=defaultdict(dict)
    for part in ("appearance","lighting"):
        entry=atoms[part]
        for row in entry["facts"]["frames"]:
            frames[row["surface"]][row["lighting"]]=(row["median_display_luma_0_to_1"],entry["evidence_ref"])
        if entry["facts"]["approved_reference_withheld"]:
            withheld.append(entry["evidence_ref"])
    relevant={name:variants for name,variants in frames.items() if set(variants)=={"current","reference"}}
    lighting=interpreted["lighting_on_fixed_surface"]
    assert len(lighting)==len(relevant)
    for row in lighting:
        a,ar=relevant[row["same_surface"]]["current"]
        b,br=relevant[row["same_surface"]]["reference"]
        assert row["current_lighting_luma"]==a and row["reference_lighting_luma"]==b and row["evidence_refs"]==[ar,br]
        assert row["reference_lighting_minus_current_lighting"]==(b-a if a is not None and b is not None else None)
    missed=interpreted["unresolved"]
    miss=shape["registered"]-pairs
    assert missed["not_paired"]==miss and missed["why"]==s["unknown_counts_by_reason"]
    assert sum(missed["why"].values())==miss and missed["withheld_reference_refs"]==withheld
    if pairs==0:
        assert shape["median"] is None and shape["min_max"] is None and authored==changed==0
    median_depth=s["median_current_minus_reference_view_depth_m"]
    return {"source_depth_and_range_exact":True,"independent_authoring":bool(changed),
            "only_derived_shading_explainable_by_geometry":
                bool(authored and changed==0 and n["median_face_orientation_angle_delta_deg"]),
            "signed_depth_mm":median_depth*1000 if median_depth is not None else None,
            "both_signed_depth_and_authored_change_present":bool(median_depth and abs(median_depth)>1e-7 and changed),
            "paired":pairs,"unknown":miss,"source_withheld_reference_scopes":len(withheld),
            "compared_light_roles":len(lighting)}


class ReturnedImages:
    """Reconstruct using only this consumer's received bytes, never presenter internals."""
    def __init__(self):
        self.by_snapshot=defaultdict(dict)
        self.references={}
        self.scope_epochs={}
        self.snapshot_cameras={}
        self.active=None

    def prove(self,original,new,images,sent,args,state,camera):
        if not business_sections(original):
            assert new==original and sent==images
            return []
        observed=new["observation_snapshot"]
        key=observed["id"]
        detail=original["status"]=="snapshot_detail"
        assert observed["scope"]==("archived_reference_snapshot" if detail else "fresh_observation")
        if detail:
            assert key==self.references[original["evidence_ref"]]
            assert observed["camera"]==self.snapshot_cameras[key]
        else:
            assert observed["camera"]==camera
            if state!=self.active:
                assert key not in self.scope_epochs.values()
                self.active=state
                self.scope_epochs[state]=key
                self.snapshot_cameras[key]=deepcopy(camera)
            assert self.scope_epochs[state]==key
            for section in business_sections(original):
                self.references[section["evidence_ref"]]=key
        roles=archived_frame_roles(original) if images else []
        mapping=new.get("image_delivery",[])
        assert len(mapping)==len(roles)
        flat=[pin_png(x) for x in sent]
        active=self.by_snapshot[key]
        original_set_before=set(active)
        in_reply={}
        proofs=[]
        for role,wire,entry in zip(roles,images,mapping,strict=True):
            assert entry["evidence_ref"]==role["evidence_ref"]
            assert entry["surface"]==role["geometry"] and entry["lighting"]==role["lighting"]
            assert entry["crop_xyxy"]==role["crop_xyxy"]
            expected,data=pin_png(wire)
            assert (entry["png_sha256"],entry["png_bytes"])==(expected,len(data))
            delivery=entry["delivery"]
            index=entry["attachment_index"]
            if detail and args.get("include_images") is True:
                assert delivery=="attached"
            elif expected in in_reply:
                assert delivery=="same_reply"
            elif expected in original_set_before:
                assert delivery=="earlier_reply"
            else:
                assert delivery=="attached"
            if delivery=="attached":
                assert isinstance(index,int) and 0<=index<len(flat) and index not in in_reply.values()
                in_reply[expected]=index
                restored=flat[index][1]
                active[expected]=restored
            elif delivery=="same_reply":
                assert index==in_reply[expected]
                restored=flat[index][1]
            else:
                assert delivery=="earlier_reply" and index is None and expected not in in_reply
                restored=active[expected]
            assert data==restored
            proofs.append({"role":role,"digest":expected,"bytes":len(data),"delivery":delivery})
        if not images:
            assert not sent
        else:
            assert sum(p["delivery"]=="attached" for p in proofs)==len(sent)
        return proofs


def app_body(event):
    path=Path(event["source"]["app"]["path"])
    record=event["source"]["app_raw_frame"]
    with path.open("rb") as source:
        source.seek(record["offset"])
        chunk=source.read(record["bytes"])
    assert sha256(chunk).hexdigest()==record["sha256"]
    return chunk


def service_bytes(reply, body, outgoing):
    frame=deepcopy(reply)
    content=[{"type":"text","text":emit(body).decode("utf8")},*outgoing]
    frame["result"]["content"]=content
    return emit(frame)+b"\n",content


def rebuilt_app_bytes(original_app,content):
    parsed=json.loads(original_app)
    envelope=parsed["params"]["item"]["result"]
    old=envelope["content"]
    # Preserve original App key order rather than provider key order. Its
    # typed blocks carry the exact same PNGs but serialize fields differently.
    first=old[0].copy()
    first["text"]=content[0]["text"]
    envelope["content"]=[first,*[next(block for block in old[1:] if block==value) for value in content[1:]]]
    return emit(parsed)+b"\n"


def kind(body):
    return {"organized_observation":"group","observation":"atom","snapshot_detail":"detail",
            "observation_unavailable":"reject"}[body["status"]]


def run_history(source,out):
    frozen=read(source)
    out.mkdir(parents=True,exist_ok=False)
    totals={mode:Counter() for mode in MODES}
    times={mode:[] for mode in MODES}
    cases=[]
    classifications=Counter()
    source_imgs=0
    source_bytes=0
    seed=None
    for slot_pin in frozen["slots"]:
        case=read(identity(slot_pin))
        state=case["scope"]["state"]
        camera=case["scope"]["camera"]
        projectors={mode:Presenter(summary=spec[0],dedupe=spec[1]) for mode,spec in MODES.items()}
        clients={name:ReturnedImages() for name in ("dedupe_only","B")}
        snapshots=out/case["slot"]
        snapshots.mkdir()
        archives={}
        missing_ascii_equivalent=0
        event_records=[]
        for label in MODES:
            archives[label]=(snapshots/f"{label}.jsonl").open("xb")
        try:
            for stage in case["events"]:
                original,payload,rx=retransmittable(stage,None)
                raw_app=app_body(stage)
                original_app=json.loads(raw_app)["params"]["item"]["result"]["content"]
                assert original_app==payload["content"]
                wire=json.loads(rx)
                images=payload["content"][1:]
                event_kind=kind(original)
                sum_bytes=sum(len(pin_png(pic)[1]) for pic in images)
                source_imgs+=len(images)
                source_bytes+=sum_bytes
                if seed is None and event_kind=="group" and len(images)==4 and len({pin_png(x)[0] for x in images})<4:
                    seed=(case,stage,original,images)
                first={"sequence":stage["sequence"],"original":stage["source"],"as_run_018_arm":case["as_run_arm"],
                       "source_behavior":event_kind,"original_app_frame_bytes":len(raw_app),
                       "original_relay_roundtrip_ns":stage["original_relay_roundtrip_ns"],
                       "original_client_wait_ns":stage["original_tool_wait_ns"],
                       "original_pngs":len(images),"original_png_bytes":sum_bytes,"A":None,"B":None}
                for mode,(summarizes,deduplicates) in MODES.items():
                    start,cpu=perf_counter_ns(),process_time_ns()
                    new,outgoing=projectors[mode].apply(deepcopy(original),list(images),stage["args"],
                                                      None if event_kind=="detail" else state,camera)
                    after=perf_counter_ns()
                    reply,content=service_bytes(wire,new,outgoing)
                    rebuilt=rebuilt_app_bytes(raw_app,content)
                    perf={"adapter_wall_ns":after-start,"encode_both_envelopes_ns":perf_counter_ns()-after,
                          "adapter_and_encode_cpu_ns":process_time_ns()-cpu}
                    # Equality of A permits meaningful synthetic re-encoding of the corresponding B App envelope.
                    if mode=="A":
                        assert reply==rx
                        if rebuilt!=raw_app:
                            missing_ascii_equivalent+=1
                    if mode=="A" or event_kind=="reject":
                        assert new==original and outgoing==images
                        if event_kind=="reject":
                            assert reply==rx
                    else:
                        assert {k:v for k,v in new.items() if k not in EXTRAS}==original
                    secure_body(new)
                    facts=check_facts(original,new) if summarizes else None
                    proofs=clients[mode].prove(original,new,images,outgoing,stage["args"],state,camera) if deduplicates else []
                    if mode=="B" and facts:
                        for category in ("independent_authoring","only_derived_shading_explainable_by_geometry",
                                         "both_signed_depth_and_authored_change_present"):
                            classifications[category]+=int(facts[category])
                        classifications["summary_group_calls"]+=1
                        classifications["fully_unobserved_group_calls"]+=int(facts["paired"]==0)
                    output=archives[mode]
                    offset=output.tell()
                    output.write(reply)
                    delta={"text_bytes":len(content[0]["text"].encode("utf8")),"pngs":len(outgoing),
                           "png_bytes":sum(len(pin_png(pic)[1]) for pic in outgoing),"service_wire_bytes":len(reply),
                           "serialized_app_projection_bytes":len(rebuilt),"modeled_app_projection_bytes_are_offline":True,
                           "artifact_offset":offset,"artifact_sha256":sha256(reply).hexdigest(),**perf}
                    if proofs:
                        delta["original_role_reconstruction"]=proofs
                    if facts:
                        delta["truth_free_numeric_check"]=facts
                    first[mode]=delta
                    counter=totals[mode]
                    for key in ("text_bytes","pngs","png_bytes","service_wire_bytes","serialized_app_projection_bytes"):
                        counter[key]+=delta[key]
                    counter["replies"]+=1
                    assert not perf["adapter_wall_ns"]<0
                    times[mode].append(perf["adapter_wall_ns"])
                    for proof in proofs:
                        counter[proof["delivery"]]+=1
                    if mode=="B" and proofs:
                        assert [p["digest"] for p in proofs]==[r["raw_crop"]["sha256"] for r in stage["images"]]
                event_records.append(first)
        finally:
            for handle in archives.values():
                handle.close()
        leaf=snapshots/"EVENTS.json"
        write(leaf,{"slot":case["slot"],"original":slot_pin,"events":event_records,
                    "original_app_projection_exact_repack_failures":missing_ascii_equivalent,
                    "mode_archives":{k:stamp(snapshots/f"{k}.jsonl") for k in MODES}})
        cases.append(stamp(leaf))
    assert (source_imgs,source_bytes)==(frozen["counts"]["app_pngs"],frozen["counts"]["app_png_decoded_bytes"])
    assert totals["A"]["pngs"]==source_imgs and sum(totals["B"][k] for k in ("attached","same_reply","earlier_reply"))==source_imgs
    assert seed
    assert all(read(Path(row["path"]))["original_app_projection_exact_repack_failures"]==0 for row in cases)
    return {"slots":cases,"native_legacy_unchanged":frozen["counts"],
            "mode_totals":{k:dict(c) for k,c in totals.items()},
            "adapter_cost_ns":{"median":{k:median(v) for k,v in times.items()},"total":{k:sum(v) for k,v in times.items()}},
            "summary_categories":dict(classifications)},seed


def control_receipt(seed,out):
    case,event,original,images=seed
    camera=case["scope"]["camera"]
    key=case["scope"]["state"]
    owner=Presenter()
    client=ReturnedImages()
    records=[]
    serial=0
    def apply(label,probe,blocks,args,scope,observer=owner,receipt_client=client,camera_=camera):
        nonlocal serial
        serial+=1
        rendered,sent=observer.apply(deepcopy(probe),list(blocks),args,scope,camera_)
        proof=receipt_client.prove(probe,rendered,blocks,sent,args,scope,camera_)
        path=out/f"CONTROL_{serial:02d}.json"
        write(path,{"label":label,"arguments":args,"actual_body":rendered,"actual_typed_png":sent})
        records.append({"label":label,"artifact":stamp(path),"sent":len(sent),"png_bytes":sum(len(pin_png(p)[1]) for p in sent),
                        "proof":proof,"snapshot":rendered["observation_snapshot"]})
        return rendered,sent
    def retoken(purpose):
        valued=deepcopy(original)
        for row in valued["sections"]:
            row["evidence_ref"]=f'{row["evidence_ref"]}-{purpose}'
        return valued
    intent=event["args"]["intent"]
    blank=retoken("image-disabled")
    apply("explicit_no_images_does_not_mark_download",blank,[],{"intent":intent,"include_images":False},key)
    cold,_=apply("first_demand_real_images",original,images,{"intent":intent},key)
    hit,_=apply("same_state_reuses_bytes",retoken("same-state"),images,{"intent":intent},key)
    assert cold["observation_snapshot"]["id"]==hit["observation_snapshot"]["id"]
    source_section=next(row for row in original["sections"] if row["evidence"]=="appearance")
    restore={"status":"snapshot_detail",**source_section,"visible_source_samples":None}
    selectors=archived_frame_roles(original)
    direct=[block for role,block in zip(selectors,images,strict=True) if role["evidence"]=="appearance"]
    assert direct
    for change in ("scene", "edit_revision", "reference"):
        other=sha256(f"{key}:{change}".encode()).hexdigest()
        moved,_=apply(f"{change}_invalidates_same_digest",retoken(change),images,{"intent":intent},other)
        assert moved["observation_snapshot"]["id"]!=cold["observation_snapshot"]["id"]
        old,sent=apply(f"old_archive_explicit_reread_after_{change}",restore,direct,
                       {"evidence_ref":restore["evidence_ref"],"include_images":True},None)
        assert old["observation_snapshot"]["id"]==cold["observation_snapshot"]["id"] and sent==direct
    camera_changed=deepcopy(camera)
    camera_changed["matrix_world"][0][3]+=.001
    alternate=sha256(emit(camera_changed)).hexdigest()
    moved,_=apply("registered_camera_change_invalidates_same_digest",retoken("camera"),images,
                 {"intent":intent},alternate,camera_=camera_changed)
    assert moved["observation_snapshot"]["camera"]==camera_changed
    old,sent=apply("archived_reread_keeps_original_camera",restore,direct,
                   {"evidence_ref":restore["evidence_ref"],"include_images":True},None,camera_=camera_changed)
    assert old["observation_snapshot"]["camera"]==camera and sent==direct
    other=Presenter()
    based=ReturnedImages()
    isolated,_=apply("new_session_never_reuses_old_bytes",retoken("new-session"),images,{"intent":intent},key,other,based)
    assert isolated["observation_snapshot"]["id"]!=cold["observation_snapshot"]["id"]
    rejected=False
    try:
        other.apply(restore,direct,{"evidence_ref":restore["evidence_ref"],"include_images":True},None,camera)
    except KeyError:
        rejected=True
    assert rejected
    assert records[0]["sent"]==records[2]["sent"]==0
    assert records[1]["sent"]==records[-1]["sent"]>0
    return {"source_control":{"slot":case["slot"],"authentic_sequence":event["sequence"],
                              "body":event["source"]["public_body"],"image_refs":event["images"]},
            "tests":records,"isolated_session_old_ref_denied":rejected}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=OUTPUT/"source_001"/"RESULT.json")
    parser.add_argument("--out",type=Path,default=OUTPUT/"candidate_001")
    options=parser.parse_args()
    start=perf_counter_ns()
    result,seed=run_history(options.source,options.out)
    result["scope_controls"]=control_receipt(seed,options.out)
    result.update(status="pass",original=stamp(options.source),presentation=stamp(HERE.parent/"observe"/"presentation.py"),
                  audit_source=stamp(__file__ if isinstance(__file__,Path) else Path(__file__)),
                  measurements_scope="Actual 018 archive receipts and local 019 serialization only. No new product-client, Blender or model runs.",
                  whole_replay_wall_ns=perf_counter_ns()-start)
    write(options.out/"RESULT.json",result)
    print(stamp(options.out/"RESULT.json"))


if __name__=="__main__":
    main()
