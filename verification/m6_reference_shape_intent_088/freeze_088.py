"""Freeze the actual 087 input evidence and an independent source-by-source geometric calibration."""
import argparse
import hashlib
import json
import runpy
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_decision_argument_recovery_087_review"))
import audit_087 as prior

geometry = runpy.run_path(str(HERE.parent / "m6_regional_reference_check_079_preflight/check_regions.py"))
project, Surface = geometry["PROJECT"], geometry["ProjectedSurface"]
record, verified = prior.record, prior.verified
sha = lambda data: hashlib.sha256(data).hexdigest()
ID = "M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088"
PRODUCT = "569f81357e1c92fd18b3001d179c3bf8389e43af"
PAIR_EPS_MM = .008  # 087 point re-identification tolerance, not a threshold for aesthetic difference.


def actual_wire(slot, call, frames):
    pr = call["provider"]
    rp = slot/"service_wire"/str(pr["wrapper_pid"])
    data = {d.lower()+"_sha256":sha(prior.a.rpc_line(rp/(d+".jsonl"),pr["request_id"])) for d in ("IN","OUT")}
    text = call["wire"]["content"][0]["text"]
    frame = next(f for f in frames if f["turn"]==call["turn"] and f["at_ns"]>=pr["wire_returned_ns"]
                 and prior.a.includes_wire_text(f,text))
    return {"ordinal":call["ordinal"],"rpc_id":pr["request_id"],"service_subdir":pr["wrapper_pid"],
            **data,"returned_text_bytes":len(text.encode("utf8")),"model_frame_byte_offset":frame["offset"],
            "model_received_at_ns":frame["at_ns"],"model_received_images":frame["images"]}


class ArchivedSurface:
    def __init__(self, source):
        assert source["rendered_meshes"]==[source["object_name"]]
        self.scale=source["units_m"]*1000
        with np.load(verified(source["native"]),allow_pickle=False) as z:
            self.xyz=z["world"].astype(np.float64)
            self.tri,self.poly,self.slots=z["triangles"],z["polygons"],z["material_slots"]
        self.allowed=source["skin_material_slots"]
        self.views={}
        for role in ("front","oblique"):
            meta=source["views"][role]
            verified(meta["file"])
            self.views[role]=Surface(self.xyz,self.tri,meta)

    def hit(self, role, xy):
        cam=self.views[role]
        mate=self.views["front" if role=="oblique" else "oblique"]
        first=cam.first(np.asarray(xy))
        if first is None:
            return None
        row,bary=first; points=self.xyz[self.tri[row]]
        if self.allowed is not None and self.slots[row] not in self.allowed:
            return None
        n=np.cross(points[1]-points[0],points[2]-points[0]); length=np.linalg.norm(n)
        if length==0 or min(n@v.camera_direction for v in (cam,mate))<=.15*length:
            return None
        at=bary@points
        other=mate.first(project(at,mate.view)[0])
        if other is None or self.poly[other[0]]!=self.poly[row]:
            return None
        if np.linalg.norm(other[1]@self.xyz[self.tri[other[0]]]-at)*self.scale>PAIR_EPS_MM:
            return None
        return int(row),at

    def section(self, xy, axis):
        anchor=self.hit("oblique",xy)
        if anchor is None:
            return None
        face,pos=anchor; front=self.views["front"]; cam=np.array(front.view["world_camera"])
        lateral=axis=="screen_right"
        along=cam[:3,0] if lateral else -cam[:3,1]
        stations=np.arange(-3.5 if lateral else 0.,3.51,.5)
        rows=[]
        for station in stations:
            px=project(pos+along*station/self.scale,front.view)[0]
            hit=self.hit("front",px)
            h=None if hit is None else float((hit[1]-pos)@front.camera_direction*self.scale)
            rows.append([float(station),h,None if hit is None else hit[0]])
        return {"anchor_face":face,"rows":rows}


def group_stations(trace):
    """Summarize measured stations, never interpolate a gap or infer continuous curvature."""
    groups=[]
    if not trace:
        return groups
    ends=iter(trace); x0,y0=next(ends); xs=[x0]; ys=[y0]
    def group():
        measured=ys[0] is not None
        result={"measured":measured,"stations":len(xs),"first_offset_mm":xs[0],"last_offset_mm":xs[-1]}
        if measured:
            # These extrema belong to samples, not the unmeasured continuous patch.
            for name,fn in (("lowest_sample",min),("highest_sample",max)):
                y=fn(ys)
                result[name]={"first_offset_mm":xs[ys.index(y)],"outward_mm":y,"ties":ys.count(y)}
        if measured and len(xs)>1:
            result["outward_change_between_sampled_ends_mm"]=round(ys[-1]-ys[0],6)
            result["secant_mm_per_mm"]=round((ys[-1]-ys[0])/(xs[-1]-xs[0]),6)
        return result
    for x,y in ends:
        if x<=xs[-1]:
            raise ValueError("Offsets must be in increasing order")
        if (y is None)!=(ys[-1] is None):
            groups.append(group());xs=[];ys=[]
        xs.append(x);ys.append(y)
    return [*groups,group()]


def comparison_control(surfaces, calls):
    body=calls["toward_cheek"]["body"]
    ca,old=(k["section"]["anchor_pixel"] for k in body["shape_evidence"]["sections_in_source_order"])
    box=body["target"]["selection"]["box"]
    # Survey both existing axes in the ORIGINAL box. Select on support and distance alone.
    # The first engineering probe (cheekward only) found zero complete current lines; retain this denominator.
    grid=[(float(x),float(y)) for y in np.linspace(box["y1"],box["y2"],9) for x in np.linspace(box["x1"],box["x2"],9)]
    grid.sort(key=lambda p:((p[0]-ca[0])**2+(p[1]-ca[1])**2,p[1],p[0]))
    survey={}; chosen=None
    for axis in ("toward_cheek","screen_right"):
        previous=surfaces["historical"].section(old,axis)
        assert all(q[1] is not None for q in previous["rows"])
        checks=[(rank,pt,surfaces["current"].section(pt,axis)) for rank,pt in enumerate(grid,1)]
        visible=[(rank,pt,r) for rank,pt,r in checks if r is not None]
        complete=[(rank,pt,r) for rank,pt,r in visible if all(v[1] is not None for v in r["rows"])]
        survey[axis]={"inspected":len(grid),"eligible_anchors":len(visible),"all_own_stations_verified":len(complete)}
        if complete and chosen is None:
            rank,point,fresh=complete[0]
            arg=calls[axis]["args"]
            def feature(rows):
                x,l,_=rows[0]; y,r,_=rows[-1]
                if axis=="toward_cheek": return (r-l)/(y-x)
                return (l+r)*.5-rows[len(rows)//2][1]
            val,old_val=feature(fresh["rows"]),feature(previous["rows"])
            chosen={"axis":axis,"grid_rank":rank,
                    "request":{**arg,"target":{"image_ref":arg["target"]["image_ref"],"pixel":list(point)}},
                    "source_checks":{"current":fresh,"historical":previous},"current_own_feature":val,
                    "historical_own_feature":old_val,"descriptive_difference":val-old_val,
                    "unit":"mm" if axis=="screen_right" else "mm/mm","current_samples_in_region":1,"archive_samples_in_region":81}
    assert survey["toward_cheek"]=={"inspected":81,"eligible_anchors":37,"all_own_stations_verified":0}
    assert survey["screen_right"]=={"inspected":81,"eligible_anchors":37,"all_own_stations_verified":12} and chosen["axis"]=="screen_right"
    return {"status":"offline_geometry_only_confirm_through_ordinary_interface",
            "selection_rule":"cheekward then horizontal, nearest complete station to original box center, then y,x",
            "survey":survey,**chosen,"same_material_mapping":False,"restoration_target":None}


def freeze():
    reviewfile=HERE.parent/"m6_decision_argument_recovery_087_review/RESULT.json"
    review=record(reviewfile); case=prior.P["formal"]; wind=prior.F/"wind_readonly_B"; artec=prior.F/"artec_full_B"
    assert review["implementation"]==prior.IMP and PRODUCT in review["products"]
    gallery_file=prior.G.recheck.GALLERY
    inventory=record(geometry["CHECK"](gallery_file.parents[1]/"RAW_INVENTORY.json",geometry["OLD"]["INVENTORY_SHA"]))
    row=next(r for r in inventory["files"] if r["relative"].replace("\\","/")=="gallery/GALLERY.json")
    assert verified(row).resolve()==gallery_file.resolve()
    src=record(gallery_file)["cases"]["wind"]["sources"]
    surfaces={k:ArchivedSurface(v) for k,v in src.items()}
    assert surfaces["current"].allowed is not None and surfaces["historical"].allowed is None
    assert len(surfaces["current"].xyz)!=len(surfaces["historical"].xyz)
    calls=prior.a.direct_calls(wind); frames=prior.a.model_stream(wind); byaxis={}; evidence={}
    for c in calls:
        b=c["body"]
        if b.get("status")!="regional_reference_compared":
            continue
        sh=b["shape_evidence"]; cross=sh["cross_draft_same_material"]
        assert cross["reason"]=="ordered_native_surface_differs_no_material_map" and cross["repair_direction"] is None
        assert not b["geometry_edit_authorized"] and not b["observation_to_trial"]["candidates"]
        assert all(x["paired_same_material_location"]==0 and x["attempted"]==81 for x in cross["coverage"].values())
        one={};errs=[]
        for s in sh["sections_in_source_order"]:
            name,sec=s["source"],s["section"]; axis=sec["axis"]
            other=surfaces[name].section(sec["anchor_pixel"],axis)
            assert other and other["anchor_face"]==sec["anchor_triangle"]
            for (x,z),(xo,zo,_) in zip(sec["trace_mm"],other["rows"],strict=True):
                assert x==xo and (z is None)==(zo is None)
                if z is not None: errs.append(abs(z-zo))
            assert sec["skin_material_registered"]==(surfaces[name].allowed is not None)
            one[name]={"source_sha256":s["source_sha256"],"image_ref":s["image_ref"],"anchor_pixel":sec["anchor_pixel"],
                       "anchor_face":sec["anchor_triangle"],"skin_material_registered":sec["skin_material_registered"],
                       "trace_mm":sec["trace_mm"],"missing_reasons":sec.get("missing_station_reasons",{}),
                       "same_source_groups":group_stations(sec["trace_mm"]),"independent_source_triangles":[t[2] for t in other["rows"]]}
        assert max(errs)<=PAIR_EPS_MM
        byaxis[axis]=c
        evidence[axis]={"request":c["args"],"wire":actual_wire(wind,c,frames),"sources":one,"cross_draft":cross,
                        "originals":{s["source"]:s["original_link"] for s in sh["sections_in_source_order"]},
                        "max_abs_native_replay_delta_mm":round(max(errs),8)}
    assert set(byaxis)=={"screen_right","toward_cheek"}
    assert [x["stations"] for x in evidence["toward_cheek"]["sources"]["current"]["same_source_groups"]]==[4,4]
    # A missing interior or isolated station cannot become a continuous or slope estimate.
    controls={"interior_gap":[[0,0.],[.5,None],[1.,.7],[1.5,.6]],"isolated":[[0,None],[.5,.4],[1.,None]],
              "no_samples":[[0,None],[.5,None]],"declining":[[0,0.],[.5,-.4],[1.,-.5]]}
    grouped={k:group_stations(tr) for k,tr in controls.items()}
    assert [g["stations"] for g in grouped["interior_gap"]]==[1,1,2]
    assert evidence["toward_cheek"]["sources"]["historical"]["same_source_groups"][0]["lowest_sample"]["first_offset_mm"]==1.5
    assert evidence["screen_right"]["sources"]["current"]["same_source_groups"][0]["lowest_sample"]["first_offset_mm"]==1.5
    assert all("secant_mm_per_mm" not in g for g in grouped["isolated"]+grouped["no_samples"])
    assert grouped["declining"][0]["secant_mm_per_mm"]==-.5
    sealed=record(wind/"FIRST_ANSWER_BEFORE_FOLLOWUP.json")
    turns=[record(wind/f"turn_{i}/TURN.json") for i in (1,2)]
    assert verified(sealed["answer"])==wind/"turn_1/FINAL.txt"
    assert turns[0]["turn_terminal_ns"]<=sealed["recorded_ns"]<turns[1]["posted_ns"]
    answers=[(wind/f"turn_{i}/FINAL.txt").read_bytes() for i in (1,2)]
    assert "优先削弱" in answers[0].decode("utf8") and "后半段只有 4/8" in answers[1].decode("utf8")
    ac=prior.a.direct_calls(artec); afr=prior.a.model_stream(artec); positive={}
    for idx,key in ((0,"changed"),(2,"unchanged")):
        req=ac[idx]; val=req["body"]; hist=val["target"]["same_location_history"]
        assert val["target"]["coverage"]["paired_same_material_location"]==81
        # The actual complete ordinary response must have arrived in the model turn.
        at=next(f for f in afr if f["turn"]==req["turn"] and f["at_ns"]>=req["provider"]["wire_returned_ns"]
                and prior.a.includes_wire_text(f,req["wire"]["content"][0]["text"]))
        positive[key]={"request":req["args"],"paired":81,"inward":hist["inward"],"within_repeatability":hist["within_repeatability"],
                       "maximum_displacement_mm":hist["maximum_displacement_mm"],"wire":actual_wire(artec,req,[at])}
    assert positive["changed"]["inward"]==57 and positive["unchanged"]["within_repeatability"]==81
    sel=review["formal"]["artec_full_B"]
    positive["existing_trial"]={k:sel[k] for k in ("selected_face","selected_pixel","trial_strength","center_outward_mm","center_remaining_mm","unmarked")}
    # Only the question texts and ordinary catalogue go to model sessions.
    return {"cycle_id":ID,"implementation_base":prior.IMP,"baseline_product":PRODUCT,"stock_sources":review["products"][PRODUCT],
            "planning_review_sha256":sha(reviewfile.read_bytes()),"m4_fixed":prior.P["m4_fixed"],
            "baseline_wind":{"actual_087":evidence,"first_answer_sha256":sha(answers[0]),"preference_answer_sha256":sha(answers[1]),
                "geometry_inputs":{n:{"native":s["native"],"vertices":len(surfaces[n].xyz),"triangles":len(surfaces[n].tri)} for n,s in src.items()},
                "single_source_station_checks":46,"maximum_point_reidentification_error_allowed_mm":PAIR_EPS_MM,
                "complete_independent_profiles_control":comparison_control(surfaces,byaxis),"numeric_controls":grouped},
            "artec_operator_positive_and_normal":positive,
            "formal":{"model":case["model"],"shared_limits_per_session":{k:case["wind"][k] for k in ("seconds_shared","calls_shared","new_strokes")},
                      "first_question":case["wind"]["questions"][0],
                      "preferences":{"gentler":case["wind"]["questions"][1],"stronger":case["wind"]["questions"][1].replace("起段略平缓","起段转折更鲜明")},
                      "order":[["A","gentler"],["B","gentler"],["B","stronger"],["A","stronger"]],
                      "trial_scope":"wind read-only; no new attributed artist authorization; each Q1 sealed before Q2",
                      "natural_sessions":4,"distinct_assets_in_natural_test":1,"natural_messages_max":8,"new_strokes":0}}


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--check",action="store_true")
    data=(json.dumps(freeze(),indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode()
    dest=HERE/"CASEBOOK.json"
    if cli.parse_args().check:
        if dest.read_bytes().replace(b"\r\n",b"\n")!=data:
            raise SystemExit("088 casebook differs from the frozen inputs")
    else:
        dest.write_bytes(data)
    print(sha(data))
