"""Seal the current verification using real frames, independent ray checks and cold process timings."""
from hashlib import sha256
import importlib.util
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import ROOT,PREVIOUS,read

def import_custody():
    source=PREVIOUS/"review/admin/finalize_review.py"
    spec=importlib.util.spec_from_file_location("prior_review",source)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    records=module.records
    records.ROOT=records.last.ROOT=records.custody.ROOT=ROOT
    records.HERE=records.last.HERE=records.custody.HERE=HERE
    return records,module.input_check

PLAN="b3bb2820da6eb64222d17e8237665c14ae134b58843a4af763838c4e4d03dbb3"
BASE="fd94d4dc312badf09c7b22e8221f04365292df63"
PIN={"blind":"a545d95f8e1c8d6131b053e90edbfeb2d3fa3ca59c8890dfc2a36c96d7a227d4",
     "limits":"a3f9a81a8784f24a9c7cb7af9d76a86b1796ad6049a26d98e35ca8a55c976ef1"}
def sha(p):return sha256(p.read_bytes()).hexdigest()

def installations(records):
    versions={arm:records.custody.checked_build(folder/"preflight/INSTALL_CUSTODY.json") for arm,folder in (("A",PREVIOUS),("B",ROOT))}
    base,version=(versions[a]["commit"] for a in "AB")
    git=records.custody.git
    assert base==BASE and git("rev-parse",version+"^").decode().strip()==base
    assert git("diff","--name-only",base,version).decode().splitlines()==["human_eye_plugin/observation_focus.py"]
    return versions

def seeds(a,b):
    def local(p):
        st=read(p)["stages"].get("focus_view_direction_selection",{})
        return (st.get("rectangular_channel") or {}).get("localized_probe")
    x,y=local(a),local(b)
    if not x:
        assert not y
        return {}
    assert x["uniform_votes"]==y["uniform_votes"] and x["uniform_poses"]==y["uniform_poses"]
    assert set(x["candidates"])==set(y["candidates"])
    out={}
    for label,v in x["candidates"].items():
        w=y["candidates"][label]
        assert v["pose"]==w["pose"] and v["eligible_pixel_centres"]==w["eligible_pixel_centres"]
        p,t=v["samples"][:16],w["samples"][:16]
        assert p==t
        out[label]=len(p)
    return out

def compare_frames(left,right):
    assert len(left)==len(right)
    return [dict(A_pixels=a["selected_pixels"],B_pixels=b["selected_pixels"],same_png=a["png_sha256"]==b["png_sha256"],
              same_mask=a["target_mask_sha256"]==b["target_mask_sha256"],
              same_pose_direction=a["target_to_eye"]==b["target_to_eye"]) for a,b in zip(left,right)]

def evidence_contrast():
    import numpy as np
    from PIL import Image
    result={}
    for k in ("s82","s83","s84"):
        product=read(ROOT/"slots/B/cases"/k/"PRODUCER.json")
        f,=product["frames"];s=product["facts"]["focus"]["sample"]
        rc=tuple(s["sampled_pixel"][i] for i in ("row","column"))
        with Image.open(f["image_path"]) as image:rgb=np.asarray(image.convert("RGB"))
        with np.load(f["arrays_path"],allow_pickle=False) as arrays:
            assert np.array_equal(arrays["color"][...,:3],rgb)
            owner,tri=arrays["owners"],arrays["triangle_ids"]
            mask=(owner==owner[rc])&(tri==tri[rc])
            assert int(mask.sum())==s["selected_surface_pixels"]
            depth=arrays["depth"];edges=changed_rgb=changed_depth=0
            for a,b in ((np.s_[1:,:],np.s_[:-1,:]),(np.s_[:,1:],np.s_[:,:-1])):
                boundary=mask[a]^mask[b];edges+=int(boundary.sum())
                changed_rgb+=int((np.any(rgb[a]!=rgb[b],axis=-1)&boundary).sum())
                changed_depth+=int(((depth[a]!=depth[b])&boundary).sum())
        result[k]=dict(png_sha256=sha(Path(f["image_path"])),target_pixels=int(mask.sum()),
                       four_neighbour_boundary_edges=edges,edges_with_rgb_difference=changed_rgb,
                       edges_with_depth_difference=changed_depth)
    return result

def holdouts(name,where,reproduced,pin_check):
    idx=pin_check(where,reproduced,PIN[name]);truth=read(where/"TRUTH.json")
    dataset={arm:read(where/(arm+"_REVIEW.json")) for arm in ("A","B","CAL")}
    rays={arm:read(where/(arm+"_RAYS.json")) for arm in "AB"}
    counts={k:r["frames"][0]["selected_pixels"] for k,r in dataset["CAL"].items()}
    attained={arm:[k for k in counts if dataset[arm][k]["visible"]] for arm in "AB"}
    available=[k for k,n in counts.items() if n>=16];detail={}
    for k,n in counts.items():
        expected=truth[k].get("expected_count")
        if expected is not None:assert n==expected
        mask=truth[k].get("expected_pixel_mask_sha256")
        if mask:assert mask==dataset["CAL"][k]["frames"][0]["target_mask_sha256"]
        first=seeds(*(where/"holdout_runs"/arm/k/"PRODUCER.json" for arm in "AB"))
        detail[k]=dict(calibrated_pixels=n,design=truth[k].get("intervention",k),initial_addresses_per_view=first,
                       frame_comparison=compare_frames(*(dataset[s][k]["frames"] for s in "AB")),
                       A=rays["A"][k],B=rays["B"][k])
    return dict(pinned_input_sha256=PIN[name],size=len(idx),attainable_at_calibration=available,found=attained,
                missing_on_B=[k for k in available if k not in attained["B"]],cases=detail,
                software_frames=sum(len(r["frames"]) for v in dataset.values() for r in v.values()))

def study():
    out={}
    for k in ("proposed","calibrated"):
        data=read(HERE/("HIT_FACE_STUDY_"+k.upper()+".json"))
        out[k]={}
        for mode in ("one_update","iterative"):
            cases={key:{field:val for field,val in v[mode].items() if field not in ("batches",)} for key,v in data.items()}
            out[k][mode]=dict(cases=cases,reached_single_camera=[n for n,s in cases.items() if s["threshold_at"] is not None],
                              max_rays=max(s["probes"] for s in cases.values()),max_face_visits=max(s["face_visits"] for s in cases.values()))
    return out

def public_fields(arm):
    from live_verification import read_pair
    from json import loads
    slot=ROOT/"slots"/arm;count=0
    for line in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        tx,rx=read_pair(slot,loads(line))
        if tx.get("method")!="tools/call":continue
        for part in rx["result"]["content"]:
            if part["type"]!="text":continue
            txt=part["text"]
            for private in ("localized_probe","seed_samples","overlap_xy_px_exact","excluded_spans"):
                assert ('"'+private+'"') not in txt
            count+=1
    return count

def summarize(seal):
    records,check=import_custody();versions=installations(records)
    assert sha(ROOT/"preflight/ADMIN_PLAN.md")==PLAN
    formal=read(ROOT/"postflight/FORMAL_AUDIT.json");assert formal["passed"]
    services={a:records.close_and_directory(a) for a in "AB"}
    assert services["A"][0]==services["B"][0] and len(services["A"][0])==5
    live={arm:read(HERE/(arm+"_LIVE.json")) for arm in "AB"}
    for s in "AB":
        assert public_fields(s)==live[s]["business"]==8
        assert services[s][1]["exchange_count"]==live[s]["exchanges"]==10
    comparisons={}
    for k in live["A"]["cases"]:
        first=seeds(*(ROOT/"slots"/s/"cases"/k/"PRODUCER.json" for s in "AB"))
        frames=compare_frames(*(live[s]["cases"][k]["constructed"] for s in "AB"))
        comparisons[k]=dict(initial_addresses_per_view=first,frames=frames)
    diag={n:holdouts(n,d,e,check) for n,d,e in (("blind",HERE,ROOT/"review/regenerated"),
                  ("limits",HERE/"limits",ROOT/"review/regenerated/limits"))}
    cross_view={}
    for s in "AB":
        case=diag["blind"]["cases"]["a02"][s]
        hits=[v["confirmed"] for v in case["per_camera"].values()]
        assert max(hits)<16<=sum(hits) and case["selected"] is None
        cross_view[s]=hits
    paired=read(HERE/"PAIRED_TIMINGS.json")
    extra=sum(v["software_frames"] for v in diag.values())+sum(s["frames"] for v in paired.values() for s in v["raw"])
    negative=read(HERE/"NEGATIVE_CONTROLS.json")
    assert len(negative)==17 and all(r["failure"]=="AssertionError" for r in negative)
    result=dict(experiment=ROOT.name,plan_sha256=PLAN,versions=versions,production_files=["human_eye_plugin/observation_focus.py"],
                official_grade_sha256=sha(ROOT/"postflight/FORMAL_AUDIT.json"),formal=live,formal_comparisons=comparisons,
                foreground_boundary_contrast=evidence_contrast(),
                same_public_tools=[t["name"] for t in services["A"][0]],closed_public_business={s:8 for s in "AB"},
                separate_view_threshold_control=cross_view,
                independent_cases=diag,paired_software_timing=paired,exploratory_one_view_study=study(),negative_controls=negative,
                extra_independent_software_frames=extra,extra_live_Blender=0,model_calls=0,
                notes=["Injected geometric examples are related controlled variants. Calibration has a fixed known camera and is a separate full raster per scene.",
                       "The diagnostic with repeated direct surface hits chooses one of the existing views before spending its simulation budget. Its rates do not describe the installed multi-camera service.",
                       "Per-stage clocks overlap. Separate real Blender and cold software timings; cost on other hosts and tasks is unmeasured."])
    if seal:
        result["original_archive"],result["independent_archive"]=records.last.supplement()
        records.last.write(HERE/"INDEPENDENT_METRICS.json",result)
    print({s:v["found"] for s,v in diag.items()}, "private extra software frames",extra, result.get("independent_archive"))

if __name__=="__main__":summarize("--seal" in sys.argv)
