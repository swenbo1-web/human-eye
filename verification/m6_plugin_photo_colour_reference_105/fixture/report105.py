"""Join physically separate evidence *after* both product locks. No plugin or Blender runs here."""
import sys
import json
import numpy as np
from pathlib import Path
from collections import Counter
from time import perf_counter
from context105 import FIX, ROOT, read, save, pin, exact, delta, VIEW
from score105 import checked_vault, atlas

def check():
    start=perf_counter()
    frozen={}
    signed={}
    for name,expected in (("B_LOCK","3c5a02a31cc1e89f3bc50f89b2c3cb8c9b553b2c7adbc9047523826e8119dbc0"),
                          ("TEST_LOCK","c788d8cbc903b362241dbe562fb637e16d0c1dce2edba889bb22dc2da50dfa1f")):
        file=ROOT/(name+".json")
        signed[name]=pin(file)
        assert signed[name]["sha256"]==expected
        block=read(file)
        assert block["product"]=="47467a3e5fae2702d3c175e4c47f76ad36527012"
        for rel,source in block["sha256"].items():
            assert pin(ROOT/rel)["sha256"]==source
        for subject,payload in block["outputs"].items():
            for stage,item in (payload.items() if "first" in payload else [("final",payload)]):
                prefix="F" if stage=="first" else "D"
                proof=FIX/(prefix+"_"+subject+"_001")/"DIAGNOSTIC.json"
                data=read(proof)
                assert pin(ROOT/item["forecast"])==data["ordinary"]["original"]
                assert item["sha256"]==data["ordinary"]["original"]["sha256"]
                assert item["initial"]==data["ordinary"]["initial"]
                receipt=read(exact(data["ordinary"]["original"]))["value"]["footprint"]
                assert sorted(z["texel_top_left"] for z in receipt["proposed"])==sorted(item["proposed"])
                assert sorted(z["texel_top_left"] for z in receipt["retained"] if z['reason']=='photo_regression_support')==sorted(item["exclusion"])
                assert data["ordinary_save_or_trial_readback"]==(subject=="artec" and stage=="final")
                assert data["both_views_improved_no_increase"]==item["ticket"]
                frozen[prefix+"_"+subject]=dict(receipt=pin(proof),delivery=data["ordinary_save_or_trial_readback"],
                    requested=item["initial"],protected=Counter(z["reason"] for z in receipt["retained"]),
                    actual_or_hypothetical=len(item["proposed"]),atlas={k:v for k,v in data["atlas"].items() if k!="all_values"},
                    original={v:data["images"][v]["original"]["readback"]["whole"] for v in VIEW},
                    outside=data['selected_frame_outside_changes'],passes_numeric=data["numerical_and_projection_conditions"])
    ref=read(FIX/"D_holdout_001/OUTPUT/NATIVE_SUPPORT.json")
    allowed={tuple(z["xy_bottom"]) for z in ref["authority"] if not z["issues"]}
    truth,clean,_=checked_vault('holdout')
    actions=np.asarray([row for row in ref["ordered_proposals"] if tuple(row[:2]) in allowed],np.int32)
    projected=atlas(truth,clean,delta(truth,actions)[0],actions)
    eligible={"locations":len(actions),"disqualified":Counter(i for z in ref['authority'] for i in z['issues']),
        "hindsight_only_private_atlas":{k:v for k,v in projected.items() if k!="all_values"}}
    unchanged={}
    for path in sorted((ROOT/"engineering").rglob("NATIVE_BEFORE.json")):
        directory=path.parent
        seen=read(path)["response"]
        same=[pin(s) for s in directory.glob("*.json") if s.name in (
            "NATIVE_AFTER_FORECAST.json","NATIVE_STOPPED.json","NATIVE_RESTORED.json","AFTER_ACTUAL_REVERT.json")
            and read(s)["response"]==seen]
        unchanged[directory.relative_to(ROOT).as_posix()]=dict(start=pin(path),equal=same)
    for case,tag in (("healthy","healthy"),("light","light"),("contradiction","contradiction"),("single","single"),
                     ("untrusted","texture"),("permission","texture"),("strict","texture"),("stale","texture"),
                     ("revert","texture"),("shared","shared"),("foreground","foreground"),("visibility_extra","foreground")):
        directory,=list((ROOT/"engineering"/("b_"+case+"_001")).glob("*/NATIVE_BEFORE.json"))
        key=directory.parent.relative_to(ROOT).as_posix()
        assert len(unchanged[key]["equal"])>=2,key
        if case in ("healthy","light","contradiction","single","untrusted","permission"):
            value=read(directory.with_name("FORECAST.json"))["value"]
            if "footprint" in value:
                assert value["footprint"]["proposed_texels"]==0 and not value["footprint"].get("proposed")
            else:
                assert value["reason"] in ("photo_context_or_native_layers_differ","no_trusted_photo_or_explicit_restoration_intent")
    contrasts={}
    for side,case in (("shared","shared"),("extra","visibility_extra"),("foreground","foreground")):
        path=FIX/"PLATE_001/OUTPUT"/(side+".json")
        value=read(path)
        actual,=list((ROOT/"engineering"/("b_"+case+"_001")).glob("*/FORECAST.json"))
        results=read(actual)["value"]["footprint"]
        affected=sorted(q["texel_top_left"] for q in results["retained"] if q["reason"]=="foreground_inside_texel_footprint")
        assert affected==value["blocked_linear"]
        assert not {tuple(q["texel_top_left"]) for q in results["proposed"]}.intersection(map(tuple,affected))
        contrasts[side]=dict(measured=pin(path),ordinary=pin(actual),blocked=affected,proposed=len(results["proposed"]),
                             both_views={k:(v["tested"],len(v["hits_other_at_centre"]),len(v["blocking_fragments"])) for k,v in value["views"]["Linear"].items()})
    for label in ('R_artec','S_shared'):
        plate=FIX/(label+"_001/DIAGNOSTIC.json")
        data=read(plate)
        assert data["ordinary_save_or_trial_readback"]
        assert all(frozen["D_artec"]["atlas"][k]==v for k,v in data["atlas"].items() if k!="all_values")
        contrasts[label]=dict(cold=pin(plate),matches_saved_atlas=True)
    other=FIX/"S_shared_001/OUTPUT/EXTRA.json"
    row=read(other)
    assert row["prior"]==row["current"] and row["photos"]["packed_shared_original_rgb_unchanged"]
    contrasts["shared_user"]=pin(other)
    workers=[read(p) for p in FIX.glob("*/PROCESS.json")]
    totals=dict(count=len(workers),seconds=sum(p["wall_s"] for p in workers),
                cpu_seconds=sum(p['peaks']['worker_cpu_ns'] for p in workers)/1e9,
                peak_working_set_bytes=max(p['peaks']['peak_working_set_bytes'] for p in workers))
    assert all(p["reaped"] and p['exit_code']==0 for p in workers)
    print(eligible['locations'],eligible["disqualified"],projected["before_l1"],projected["after_l1"],totals)
    return dict(signed=signed,physical_and_simulated=frozen,holdout_before_photo_exclusions=eligible,
                unchanged_native_responses=unchanged,extra_controls=contrasts,worker_costs=totals,
                reporting_s=perf_counter()-start,script=pin(Path(__file__)))


if __name__=="__main__":
    out=check()
    if '--verify' in sys.argv:
        prior=read(FIX/"INDEPENDENT.json")
        restored=json.loads(json.dumps(out,allow_nan=False))
        assert all(prior[k]==v for k,v in restored.items() if k not in ('reporting_s','script'))
    else:
        save(FIX/"INDEPENDENT.json",out)
