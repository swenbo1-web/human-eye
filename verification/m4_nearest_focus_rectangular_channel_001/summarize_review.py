"""Consolidate real slot, source-plane, image-plane, placement and runtime evidence."""
from hashlib import sha256
from pathlib import Path
import argparse
import importlib.util
import json
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=ROOT.parent/"M4-NEAREST-FOCUS-STRAIGHT-CREASE-001"
spec=importlib.util.spec_from_file_location("batch_summary",
    ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin/independent_summary.py")
common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
common.HERE,common.ROOT=HERE,ROOT
custody=common.custody
custody.ROOT=custody.last.ROOT=custody.custody.ROOT=ROOT
custody.HERE=custody.last.HERE=custody.custody.HERE=HERE
read=common.read
def sha(p):return sha256(p.read_bytes()).hexdigest()
def main(seal):
    builds={a:custody.custody.checked_build(r/"preflight/INSTALL_CUSTODY.json") for a,r in (("A",OLD),("B",ROOT))}
    a,b=[builds[k]["commit"] for k in ("A","B")]
    assert a=="a5419f246062bab8f0bc5b4babc3e8e65423c225"
    assert custody.custody.git("rev-parse",b+"^").decode().strip()==a
    changed=custody.custody.git("diff","--name-only",a,b).decode().splitlines()
    assert changed==["human_eye_plugin/observation_focus.py"]
    source_keys={"h13":OLD/"review/admin/holdout_inputs/h13.json",
                "v71":OLD/"review/admin/critical_section/holdout_inputs/v71.json","v72":OLD/"review/admin/critical_section/holdout_inputs/v72.json"}
    pins={}
    for name,p in source_keys.items():
        q=ROOT/"preflight/fixture/sealed_holdout"/(name+".json")
        assert p.read_bytes()==q.read_bytes()
        pins[name]=sha(q)
    one=HERE/"holdout_inputs";two=ROOT/"review/independent_reconstruction/holdout_inputs"
    assert (one/"INDEX.json").read_bytes()==(two/"INDEX.json").read_bytes()
    assert sha(one/"INDEX.json")=="89ef0b5476e34fb125fe81e80c14e3f3778bab09880cb33d5942618b9bf046b7"
    assert (HERE/"EXACT_RAY_WINDOWS.json").read_bytes()==(two.parent/"EXACT_RAY_WINDOWS.json").read_bytes()
    for name,row in read(one/"INDEX.json").items():
        original=one/(name+".json")
        assert original.read_bytes()==(two/original.name).read_bytes() and sha(original)==row["sha256"]
    formal=common.formal()
    suites={k:common.holdouts(where) for k,where in (("prespecified_geometry",HERE),
            ("additional_other_object",HERE/"additional_occluder"),("layer_budget_boundary",HERE/"layer_limit"))}
    fields={a:read(HERE/("PIXEL_FIELD_"+a+".json")) for a in ("A","B","CAL","live")}
    counts={a:{"frames":len(rows),"mismatched_pixels":sum(x["predicted_only"]+x["observed_only"] for x in rows.values())} for a,rows in fields.items()}
    cer=read(HERE/"CERTIFICATE_RECHECK.json")
    notes=read(HERE/"MESH_ONLY_RAYS.json")
    loc={a:read(HERE/("V71_PLACEMENT_"+a+".json")) for a in ("A","B")}
    timing=read(HERE/"PAIRED_REPLAY.json")
    rawset={k:sum(g["rasters"].values()) for k,g in suites.items()}
    rawset.update(mesh_proposed=sum(v.get("extra_rasters",0) for v in notes.values()),
                  placement=sum(v["new_frames"] for group in loc.values() for v in group.values()),
                  paired_replay=timing["additional_software_rasters"],
                  rendered_contrast_replays=read(HERE/"FRAME_CONTRAST.json")["additional_software_rasters"])
    out=dict(batch=ROOT.name,installations=builds,product_files=changed,plan_sha256=sha(ROOT/"preflight/ADMIN_PLAN.md"),
             dispatch_sha256=sha(ROOT/"preflight/DISPATCH.json"),formal_input_file_sha256=pins,formal=formal,holdouts=suites,
             predeclared_input_sha256=sha(one/"INDEX.json"),analytical_source_windows=read(HERE/"EXACT_RAY_WINDOWS.json"),
             mesh_only_proposal=notes,sparse_votes_at_proposed_camera=read(HERE/"MESH_VIEW_SPARSE_VOTES.json"),placement=loc,pixel_field=counts,product_certificates=cer,paired_offline_cost=timing,
             image_boundaries=read(HERE/"FRAME_CONTRAST.json"),where_contrast_appears=read(HERE/"CONTOUR_IDENTITY.json"),
             independent_extra_software_rasters=rawset,additional_owned_Blender_from_review=0,model_calls=0)
    live_stages={}
    for arm in ("A","B"):
        folder=ROOT/"slots"/arm/"cases/h13"
        stages=read(folder/"PRODUCER.json")["stages"]
        measured=read(folder/"WORK.json")["raster_calls"]
        live_stages[arm]={"elapsed_stage_ms":{k:v["elapsed_ns"]/1e6 for k,v in stages.items()
                          if isinstance(v,dict) and "elapsed_ns" in v},
                          "individual_raster_ms":[(r["closed_ns"]-r["started_ns"])/1e6 for r in measured]}
    out["h13_recorded_stages"]=live_stages
    grade=ROOT/"postflight/FORMAL_AUDIT.json"
    assert read(grade)["passed"]
    out["implementation_audit"]={"passed":True,"sha256":sha(grade)}
    unit=read(ROOT/"preflight/rectangular_channel_product_controls/UNIT_CHECKS.json")
    assert unit["passed"] and unit["legacy"]["passed"]
    out["preflight_controls"]={k:unit[k] for k in ("legacy","directed_checks","software_control_total","retained_frame_pose_sets")}
    assert read(ROOT/"preflight/GRADER_CALIBRATION_FINAL.json")["passed"]
    if seal:
        out["implementation_archive"],out["review_archive"]=custody.last.supplement()
        custody.last.write(HERE/"INDEPENDENT_METRICS.json",out)
    print(json.dumps(dict(live=formal["counts"],scores={k:[v["two_frame_hits"],v["negative_unknown"]] for k,v in suites.items()},
        pixel_field=counts,extra_rasters=rawset,paired_delta=timing["paired_B_minus_A_median"],supplement=out.get("review_archive")),indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--seal",action="store_true");main(p.parse_args().seal)
