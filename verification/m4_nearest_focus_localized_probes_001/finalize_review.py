"""Verify package custody, gate identity and private archives, then collect comparable results."""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLDER=ROOT.parent/"M4-NEAREST-FOCUS-PARTIAL-SOURCE-001"
BASELINE="8353ea93754c6c9b38816bcb8ee625a27a2de665"
PLAN="b7af401719a3f6ef2c865e0f1d1c4f121df81ce3194a5ecbf19515bc784bb674"
PINNED=("7a8a80485e6397fafcf34e87027eb79e03e7c182686579a2efb7db8b82802ae1","5358e9d218480c7b45e3d34dec5fd69ebb7f57e2be4d2d44fb1391157d30efdb")
spec=importlib.util.spec_from_file_location("review_custody",ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin/independent_summary.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
records=module.custody
records.ROOT=records.last.ROOT=records.custody.ROOT=ROOT
records.HERE=records.last.HERE=records.custody.HERE=HERE
read=lambda path:json.loads(path.read_bytes())
digest=lambda path:sha256(path.read_bytes()).hexdigest()

def input_check(where,other,expected):
    left=where/"holdout_inputs";right=other/"holdout_inputs"
    assert digest(left/"INDEX.json")==expected and (left/"INDEX.json").read_bytes()==(right/"INDEX.json").read_bytes()
    assert (where/"TRUTH.json").read_bytes()==(other/"TRUTH.json").read_bytes()
    pins=read(left/"INDEX.json")
    for k,s in pins.items():
        p=left/(k+".json")
        assert digest(p)==s["sha256"] and p.read_bytes()==(right/p.name).read_bytes()
    return pins

def compare_site():
    versions={arm:records.custody.checked_build(root/"preflight/INSTALL_CUSTODY.json") for arm,root in (("A",OLDER),("B",ROOT))}
    base,cand=versions["A"]["commit"],versions["B"]["commit"]
    assert base==BASELINE and records.custody.git("rev-parse",cand+"^").decode().strip()==base
    files=records.custody.git("diff","--name-only",base,cand).decode().splitlines()
    assert set(files)=={"human_eye_plugin/observation_focus.py","human_eye_plugin/attention_raster.py","human_eye_plugin/live_spatial_mcp.py"}
    return versions,files

def check_public_bodies(arm):
    # Verify both actual layers of the MCP reply before trusting the private per-ray record.
    import sys
    sys.path.insert(0,str(HERE))
    from live_verification import read_pair
    slot=ROOT/"slots"/arm; inspected=0
    for line in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        rec=json.loads(line);tx,rx=read_pair(slot,rec)
        if tx.get("method")!="tools/call":continue
        for block in rx["result"]["content"]:
            if block.get("type")!="text":continue
            body=json.loads(block["text"])
            for key in ("stages","generation_stages"):
                rect=(body.get(key,{}).get("focus_view_direction_selection",{}).get("rectangular_channel") or {})
                assert "localized_probe" not in rect
            inspected+=1
    assert inspected==9
    return inspected

def frame_pairs(a,b):
    out={}
    for k,p in a.items():
        other=b[k]
        assert len(p["frames"])==len(other["frames"])
        out[k]=[{"same_png":u["png_sha256"]==v["png_sha256"],"same_target_mask":u["target_mask_sha256"]==v["target_mask_sha256"],
                 "same_direction":u["target_to_eye"]==v["target_to_eye"],"A_pixels":u["selected_pixels"],"B_pixels":v["selected_pixels"]}
                 for u,v in zip(p["frames"],other["frames"])]
    return out

def collect(seal):
    versions,files=compare_site()
    assert digest(ROOT/"preflight/ADMIN_PLAN.md")==PLAN
    proof=ROOT/"postflight/FORMAL_AUDIT.json"
    formal_audit=read(proof)
    assert formal_audit["passed"]
    tools={};closed={};live={}
    for arm in versions:
        tools[arm],closed[arm]=records.close_and_directory(arm)
        live[arm]=read(HERE/(arm+"_LIVE.json"))
        assert closed[arm]["exchange_count"]==live[arm]["exchange_count"]
    assert tools["A"]==tools["B"] and len(tools["A"])==5
    public_bodies={arm:check_public_bodies(arm) for arm in versions}
    checks={}
    for n,(where,other,pin) in enumerate(((HERE,ROOT/"review/regenerated",PINNED[0]),
                               (HERE/"threshold",ROOT/"review/regenerated/threshold",PINNED[1]))):
        idx=input_check(where,other,pin)
        dataset={}
        for arm in ("A","B","CAL"):
            dataset[arm]=read(where/(arm+"_REVIEW.json"))
            if arm!="CAL":
                grid=read(where/(arm+"_PROBE_VERIFICATION.json"))
                for k,v in dataset[arm].items():v["probe_review"]=grid[k]
        calibrated={k:v["frames"][-1]["selected_pixels"] for k,v in dataset["CAL"].items()}
        attainable=[k for k,v in calibrated.items() if v>=16]
        checks[("blind","threshold")[n]]=dict(input_hash=pin,input_count=len(idx),calibrated_target_pixels=calibrated,
                calibrated_attainable=attainable,attained={s:[k for k in attainable if dataset[s][k]["visible"]] for s in versions},
                service_results=dataset)
    timings=read(HERE/"PAIRED_TIMINGS.json")
    extra_renders=sum(r["frames"] for v in timings.values() for r in v["raw"])
    for p in checks.values():
        for arm in ("A","B","CAL"):
            extra_renders+=sum(len(row["frames"]) for row in p["service_results"][arm].values())
    negative=read(HERE/"NEGATIVE_CONTROLS.json")
    assert len(negative)==11 and all(r["exception"] in ("AssertionError","ValueError") for r in negative)
    cross_camera=read(HERE/"CROSS_CAMERA_CONTROL.json")
    assert max(cross_camera["legitimate_distinct_per_camera"])<16<=sum(cross_camera["legitimate_distinct_per_camera"])
    assert cross_camera["original_third_camera_hits"]==16
    fback={k:read(HERE/("FEEDBACK_"+k.upper()+".json")) for k in ("calibrated","candidate")}
    for cases in fback.values():
        for case in cases.values():
            for method in ("evenly_spread","foreground_feedback"):
                case[method].pop("points")  # Per-ray addresses are kept in the private local supplement.
    result=dict(project=ROOT.name,task_plan_sha256=PLAN,installations=versions,changed=files,tool_count=len(tools["A"]),
                official_score_sha256=digest(proof),closed=closed,formal=live,actual_public_bodies_without_private_trace=public_bodies,
                frame_pairs=frame_pairs(live["A"]["cases"],live["B"]["cases"]),holdouts=checks,
                paired_process_times=timings,additional_foreground_study=fback,negative_controls=negative,across_camera_negative=cross_camera,
                extra_completed_software_renders=extra_renders,model_calls=0,
                scope_notes=["The twelve held-out captures include related controlled variants. A moved source row and mesh/display ordering are counted as a separate invariance control.",
                 "The four threshold apertures are separate stressed fixed-camera controls. The host factory can pass only current geometry plus display to the installed service. The independent calibration is never a public camera instruction.",
                 "The foreground refinement is an independent bounded fixed-camera projection and ray study. It has no new full-frame construction, no installed product code, and no live timing claim."])
    if seal:
        result["original_archive"],result["independent_archive"]=records.last.supplement()
        records.last.write(HERE/"INDEPENDENT_METRICS.json",result)
    print(json.dumps(dict(status="pass",products=versions,holdout={k:[v["calibrated_attainable"],v["attained"]] for k,v in checks.items()},
                 closed=closed,extra_renders=extra_renders,original=result.get("original_archive"),supplement=result.get("independent_archive"))))

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--seal",action="store_true");collect(cli.parse_args().seal)
