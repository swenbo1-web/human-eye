"""Independently verify 014 actual local regions from owned PNGs and native readback."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

import numpy as np

from score_freeze import verify  # bootstrap the pinned 013 modules
from fixture_freeze import read, pin
from fixture_score import checked, evaluate_witness
from fixture_truth import rgba
from score_engineering import source_digest

SIDES=("image_left","image_right")


def subject(native_ref,facts_ref):
    facts=read(checked(facts_ref))
    with np.load(checked(native_ref)) as base:
        arrays=dict(base)
    mesh=next(o for o in facts["objects"] if o["name"]==facts["body"])
    return arrays,source_digest(arrays,mesh["matrix"]),facts


def sha_pixels(a):
    return sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def compare_edges(mask, side, row, window):
    l,t,r,b=window
    cols=np.flatnonzero(mask[row,l:r])
    if not len(cols):
        return None
    if side=="image_left":
        return int(cols[0])+l if cols[0]>0 else None
    return int(cols[-1])+l+1 if cols[-1]<r-l-1 else None


def bound_px(row,witness,window):
    x,y=witness["pixel"]
    a,b,c,d=window
    return a<x<c and b<=y<d and int(y)==row


def evaluate_region(region, frames, native, truth):
    summary=region["summary"]
    side=summary["side"]
    box=summary["window"]
    l,t,r,b=box
    width,height=truth["camera"]["resolution"]
    assert side in SIDES and 0<=l<r<=width and 0<=t<b<=height and summary["unit"]=="px"
    requested=region["requested_row_indices"]
    counts=[summary[k] for k in ("requested_rows","source_owned_rows","comparable_rows","unknown_rows")]
    want,owned,measured,unknown=counts
    rows=region["rows"]
    skip=region["unbound_or_unverified_rows"]
    clipped=region["clipped_or_missing_edge_rows"]
    assert 0<measured<=owned<=want and len(requested)==want and measured==len(rows) and unknown==len(skip)+len(clipped)
    indices=[a["row"] for a in rows]
    covered=indices+skip+clipped
    assert len(covered)==len(set(covered)) and sorted(covered)==sorted(requested)
    masks={k:im[...,3]>=128 for k,im in frames.items()}
    active=next(reversed(masks))
    samples=[]
    all_source=np.ones(len(native["local"]),dtype=bool)  # Verify observed geometry, independent of which points can be edited.
    for row in rows:
        y=row["row"]
        assert t<=y<b and bound_px(y,row["witness"],box)
        verified=evaluate_witness(row["witness"],native,truth,all_source)
        assert verified["status"]=="pass"
        xs={k:compare_edges(mask,side,y,box) for k,mask in masks.items()}
        assert xs==row["x_px"] and None not in xs.values()
        assert abs(float(row["outline_x"])-xs[active])<=2.
        differences={k:v-xs["reference"] for k,v in xs.items() if k!="reference"}
        assert row["delta_px"]==differences
        samples.append(differences)
    delta=[abs(row[active]) for row in samples]
    assert summary["matching_rows"]==sum(v==0 for v in delta) and summary["max_abs_difference_px"]==max(delta)
    if "before" in masks:
        assert summary["before_max_abs_difference_px"]==max(abs(row["before"]) for row in samples)
    expected=("insufficient_local_visibility" if measured<.8*want else "measured_residual" if any(delta)
              else "matches_on_comparable_rows_only" if unknown else "matches_on_all_checked_rows")
    assert summary["finding"]==expected
    return dict(status="passed" if expected!="insufficient_local_visibility" else "insufficient",
            side=side, window=box, requested=want, source_owned=owned, measured=measured,
            unknown=unknown, max_abs_px=max(delta), finding=expected,
            before_max_abs_px=summary.get("before_max_abs_difference_px"), max_region_area_pixels=(r-l)*(b-t))


def verify_crop_set(call, frame_arrays, frame_hashes, windows):
    report=call["body"]["crops"]
    images=call["broker_image_metrics"]
    assert len(report)==len(images)==len(windows)*len(frame_arrays)
    seen=set()
    for item,img in zip(report,images,strict=True):
        side, role = item["side"],item["role"]
        assert side in windows and role in frame_arrays and (side,role) not in seen
        seen.add((side,role))
        assert item["source_image_sha256"]==frame_hashes[role]
        x0,y0,x1,y1=item["registered_pixel_window"]
        assert item["registered_pixel_window"]==windows[side]
        assert (img["width"],img["height"])==(x1-x0,y1-y0)
        assert img["rgba_sha256"]==sha_pixels(frame_arrays[role][y0:y1,x0:x1])
    return sum(row["bytes"] for row in images)


def initial_observation(owner, snapshot):
    possible=[]
    for entry in owner.glob("business/*/contour/BLENDER_RESULT.json"):
        state=entry.with_name("LOCAL_STATE.json")
        trace=entry.with_name("LOCAL_NORMAL.json")
        if state.is_file():
            possible.append((entry,state,trace))
    assert len(possible)==1
    created,state,trace=possible[0]
    observed=read(created)
    stamp=read(state)
    assert observed["source_sha256"]==snapshot.digest and stamp["camera"]==snapshot.facts["camera"]
    return observed,stamp,trace


def first_frames(owner, stamp):
    matched=[]
    for result in owner.glob("business/*/*/LOCAL_STATE.json"):
        if result.parent.name in ("render","local_render") and read(result)==stamp:
            matched.append(result.with_name("CURRENT.png"))
    return matched


def normalized_hash(owner):
    return pin(owner/"images/reference.png")["sha256"]


def normal_check(owner, packet, row, truth, snapshot):
    call=row["body"]
    observed,state,source=initial_observation(owner,snapshot)
    assert source.is_file() and observed["status"]=="no_change"
    trace=read(source)
    assert call["status"]=="no_change" and call["source"]["source_sha256"]==snapshot.digest==trace["source_sha256"]
    digest=call["version"]
    assert digest["scope"]=="initial_scene_snapshot" and digest["input_blend_sha256"]==snapshot.active_input
    assert digest["reference_sha256"]==normalized_hash(owner)
    assert digest["scene_version"]==canonical_version(state)
    hashes={p["source_image_sha256"] for p in call["crops"] if p["role"]=="current"}
    assert len(hashes)==1
    origins=[path for path in first_frames(owner,state) if pin(path)["sha256"] in hashes]
    assert origins
    files={"reference":owner/"images/reference.png","current":origins[0]}
    arrays={k:rgba(f) for k,f in files.items()}
    assert np.array_equal(arrays["reference"],rgba(checked(truth["reference"])))
    hashes={k:pin(f)["sha256"] for k,f in files.items()}
    got={}
    for region in call["local_regions"]:
        side=region["summary"]["side"]
        read_rows=trace["sides"][side]
        assert side not in got and read_rows["requested_rows"]==region["requested_row_indices"]
        traced={p["row"]:p for p in read_rows["rows"]}
        assert len(traced)==region["summary"]["source_owned_rows"]
        for item in region["rows"]:
            assert traced[item["row"]]["witness"]==item["witness"]
        got[side]=evaluate_region(region,arrays,snapshot.native,truth)
    assert set(got)==set(SIDES)
    size=verify_crop_set(row,arrays,hashes,{name:res["window"] for name,res in got.items()})
    assert all(x["status"]=="passed" for x in got.values())
    return dict(kind="normal",identity=call["evidence_ref"],source_version=digest,at_ns=row["at_ns"],
      call_item=row["item"], region_results=list(got.values()), exact_broker_crop_png_bytes=size,
      complete_matching_crops_in_app_archive=row["response_match"] in ("exact_content_blocks","exact_serialized_content"))


def canonical_version(stamp):
    # The transport records the order and bytes used by the actual native command.
    import json
    data=json.dumps(stamp,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf8")
    return sha256(data).hexdigest()[:24]


def current_check(owner, packet, row, truth, snapshot):
    call=row["body"]
    ver=call["version"]
    assert call["status"]=="current_recheck" and ver["scope"]=="confirmed_live_local_and_independent_saved_copy"
    state=read(owner/"COMMITTED.json")
    after=state["readback"]
    arrays, digest, facts=subject(after["geometry"],after["source_metadata"])
    assert facts["camera"]==truth["camera"] and after["input"]==state["saved"]
    saved=ver["saved_copy"]
    assert saved=={"blend_sha256":state["saved"]["sha256"],"source_sha256":digest,"front_sha256":after["front"]["sha256"]}
    assert ver["live_scene"]["input_blend_sha256"]==snapshot.active_input
    assert ver["live_scene"]["source_sha256"]==digest and ver["reference_sha256"]==normalized_hash(owner)
    found=[]
    for path in owner.glob("business/*/LOCAL_RECHECK.json"):
        body=read(path)
        if body["brief"]["evidence_ref"]==call["evidence_ref"]:
            found.append((path,body))
    assert len(found)==1
    path,proof=found[0]
    assert proof["brief"]==call
    check=read(path.parent/"local_recheck/BLENDER_RESULT.json")
    actual_stamp=read(Path(state["job"])/"LOCAL_STATE.json")
    assert check["status"]=="observed" and check["source_sha256"]==digest
    assert check["stamp"]==actual_stamp and actual_stamp["camera"]==truth["camera"]
    audited_job=checked(row["service_receipt"]).parent
    if audited_job!=path.parent:
        status=read(audited_job/"local_state/BLENDER_RESULT.json")
        assert status["status"]=="observed" and status["stamp"]==actual_stamp
    assert ver["live_scene"]["scene_version"]==canonical_version(actual_stamp)
    observed,old_stamp,_=initial_observation(owner,snapshot)
    assert ver["live_scene"]["source_uid"]==observed["source_uid"]
    prior_refs=[r["body"].get("evidence_ref") for r in packet["tool_activity"]["calls"]
                if r["at_ns"]<row["at_ns"] and r["body"].get("status")=="local_deviation"]
    assert ver["before_evidence_ref"] in prior_refs and call["evidence_ref"]!=ver["before_evidence_ref"]
    watched={k:checked(ref) for k,ref in proof["frames"].items()}
    assert set(watched)=={"reference","before","after"}
    assert watched["after"]==checked(after["front"]) and watched["before"] in first_frames(owner,old_stamp)
    actual_arrays={k:rgba(f) for k,f in watched.items()}
    assert np.array_equal(actual_arrays["reference"],rgba(checked(truth["reference"])))
    scored=evaluate_region(proof["region"],actual_arrays,arrays,truth)
    raw_rows={w["row"]:w for w in check["rows"]}
    assert len(raw_rows)==proof["region"]["summary"]["source_owned_rows"]
    assert call["recheck"]==proof["region"]["summary"] and scored["status"]=="passed"
    for item in proof["region"]["rows"]:
        assert raw_rows[item["row"]]["witness"]==item["witness"]
    detail=[]
    for next_call in packet["tool_activity"]["calls"]:
        if (isinstance(next_call["args"],dict) and next_call["args"].get("evidence_ref")==call["evidence_ref"]
                and next_call["verified_broker_response"] and next_call["body"].get("crops")):
            assert next_call["body"]["version"]==ver and next_call["body"]["recheck"]==call["recheck"]
            images=verify_crop_set(next_call,actual_arrays,{k:pin(f)["sha256"] for k,f in watched.items()},
                                   {scored["side"]:scored["window"]})
            detail.append(dict(item=next_call["item"],at_ns=next_call["at_ns"],native_verified_png_bytes=images))
    return dict(kind="post_apply",identity=call["evidence_ref"],source_version=ver,at_ns=row["at_ns"],
           call_item=row["item"], region_results=[scored], verification=pin(path), actual_optional_details=detail)


class Snapshot(NamedTuple):
    native: dict
    digest: str
    facts: dict
    active_input: str


def verify_rechecks(packet, truth):
    observed=packet.get("tool_activity") or {}
    target=truth["slots"][packet["fixture"]]
    cases=[]
    if not packet.get("attempt") or observed.get("status")!="replayed":
        return cases
    for row in observed["calls"]:
        call=row["body"]
        wanted=("normal" if row["direction"]=="normal_image_detail" and "local_regions" in call
                else "post_apply" if row["direction"]=="post_apply_current" and call.get("status")=="current_recheck" else None)
        if row["tool"]!="find_reference_contour" or not row["verified_broker_response"] or wanted is None:
            continue
        try:
            owner=checked(row["service_receipt"]).parents[2]
            need=read(checked(packet["attempt"]))["owned_input"]
            snapshot=Snapshot(*subject(target["fixture_native"],target["fixture_facts"]),need["sha256"])
            result=normal_check(owner,packet,row,truth,snapshot) if wanted=="normal" else current_check(owner,packet,row,truth,snapshot)
            cases.append(dict(status="pass",**result))
        except Exception:
            import traceback
            cases.append(dict(status="unqualified",kind=wanted,call_item=row["item"],at_ns=row["at_ns"],trace=traceback.format_exc()))
    return cases
