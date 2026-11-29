"""Measure the new local step and the old uniform work together in fresh, interleaved service processes."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import argparse
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from holdout_experiment import ROOT,OLD,read,write,prior

FILES={"p33":OLD/"holdout_inputs/p33.json","p34":OLD/"holdout_inputs/p34.json",
       "covered":OLD/"single_ray_controls/visible_screen/INPUT.json"}
SEQUENCES={"p33":"ABBAAB","p34":"BAABBA","covered":"ABBAAB"}

def sample(site,k,dest):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as product
    assert Path(product.__file__).resolve().is_relative_to(site.resolve())
    data=read(FILES[k]);dest.mkdir(parents=True,exist_ok=False)
    prior.prev.harness(HERE).runner.service_run(data,dest)
    proc=read(dest/"PRODUCER.json")
    stage=proc["stages"]["focus_view_direction_selection"]
    rc=stage["rectangular_channel"];loc=rc.get("localized_probe",{})
    work=proc["work"]
    write(dest/"SAMPLE.json",dict(service_dispatch_ms=read(dest/"CLOCK.json")["entry_to_return_ms"],
                selection_ms=stage["elapsed_ns"]/1e6,rectangle_proposal_ms=rc["proposal_ns"]/1e6,
                rectangle_uniform_ms=rc["probe_ns"]/1e6,localized_ms=loc.get("elapsed_ns",0)/1e6,
                localized_setup_ms=loc.get("setup_ns",0)/1e6,localized_depth_ms=loc.get("sample_ns",0)/1e6,
                uniform_count=len(stage["votes"])*64,localized_count=loc.get("samples_checked",0),
                candidates=len(stage["votes"]),frames=work["raster_completed"],
                pngs=[x["image_sha256"] for x in proc["constructed_frames"]],
                target_pixels=proc["facts"]["focus"]["sample"]["selected_surface_pixels"]))

def run():
    assert all(read(ROOT/"slots"/s/"RESULT.json")["closed"]["blender_exit"]==0 for s in ("A","B"))
    sites={"A":OLD.parents[1]/"install/candidate-site","B":ROOT/"install/candidate-site"}
    dest=HERE/"timings";dest.mkdir(exist_ok=False);result={}
    # Run serially after both formal slots close. Each adjacent pair contains both arms.
    for k,seq in SEQUENCES.items():
        rows=[]
        for i,s in enumerate(seq):
            part=dest/(k+"-"+str(i)+"-"+s);start=perf_counter_ns()
            proc=subprocess.run([sys.executable,"-IB","-X","utf8",str(Path(__file__).resolve()),"sample",str(sites[s]),k,str(part)],capture_output=True)
            ms=(perf_counter_ns()-start)/1e6
            if part.exists():
                (part/"PROCESS_STDOUT.txt").write_bytes(proc.stdout);(part/"PROCESS_STDERR.txt").write_bytes(proc.stderr)
            proc.check_returncode()
            rec=read(part/"SAMPLE.json");assert rec["frames"]==2
            rows.append(dict(arm=s,full_process_ms=ms,**rec))
        for arm in sites:
            rep=[r for r in rows if r["arm"]==arm]
            assert len({tuple(r["pngs"]) for r in rep})==len({r["target_pixels"] for r in rep})==1
        assert all(r["target_pixels"]==0 for r in rows if r["arm"]=="A" or k=="covered")
        cols=["service_dispatch_ms","selection_ms","rectangle_proposal_ms","rectangle_uniform_ms","localized_ms",
              "localized_setup_ms","localized_depth_ms","full_process_ms"]
        pairs=[]
        for a,b in zip(rows[::2],rows[1::2]):
            if a["arm"]=="B":a,b=b,a
            pairs.append({key:b[key]-a[key] for key in cols})
        result[k]=dict(sequence=seq,raw=rows,paired_deltas=pairs,
                 paired_median={key:median(p[key] for p in pairs) for key in cols},
                 medians={s:{key:median(r[key] for r in rows if r["arm"]==s) for key in cols} for s in sites})
    write(HERE/"PAIRED_TIMINGS.json",result)
    print([(k,o["paired_median"]) for k,o in result.items()])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=("run","sample"));p.add_argument("site",nargs="?",type=Path);p.add_argument("case",nargs="?");p.add_argument("dest",nargs="?",type=Path)
    a=p.parse_args()
    if a.action=="run":run()
    else:sample(a.site,a.case,a.dest)
