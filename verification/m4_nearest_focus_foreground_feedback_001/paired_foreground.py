"""Interleave independent cold service workloads and retain raw segments, work counts, and image hashes."""
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import ROOT,PREVIOUS,OLD,read,write
from holdout_experiment import prior

FILES={"s82":OLD/"threshold/holdout_inputs/s82.json","s81":OLD/"threshold/holdout_inputs/s81.json",
       "a05":HERE/"holdout_inputs/a05.json","a07":HERE/"holdout_inputs/a07.json"}
ORDERS={"s82":"ABBAAB","s81":"BAABBA","a05":"BAABBA","a07":"ABBAAB"}

def sample(site,case,folder):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as focus
    assert Path(focus.__file__).resolve().is_relative_to(site.resolve())
    folder.mkdir(parents=True,exist_ok=False)
    prior.prev.harness(HERE).runner.service_run(read(FILES[case]),folder)
    d=read(folder/"PRODUCER.json");st=d["stages"];direction=st["focus_view_direction_selection"]
    rect=direction["rectangular_channel"];loc=rect["localized_probe"];fb=loc.get("foreground_feedback",{})
    w=d["work"]
    times=dict(dispatch=read(folder/"CLOCK.json")["entry_to_return_ms"],select=direction["elapsed_ns"]/1e6,
               uniform_rect_depth=rect["probe_ns"]/1e6,rect_proposal=rect["proposal_ns"]/1e6,
               local_prepare=loc["setup_ns"]/1e6,local_depth=loc["sample_ns"]/1e6,local_total=loc["elapsed_ns"]/1e6,
               feedback_total=fb.get("elapsed_ns",0)/1e6,feedback_prepare=fb.get("prepare_ns",0)/1e6,
               feedback_depth=fb.get("probe_ns",0)/1e6,render_publish=sum(v["elapsed_ns"]/1e6 for k,v in st.items() if k.startswith("render_and_publish_")))
    return dict(ms=times,uniform=w["focus_view_probe_samples"],extra=w["focus_localized_probe_samples"],
                ruled_faces=fb.get("certified_faces",0),feedback_samples=fb.get("feedback_samples",0),
                frames=w["raster_completed"],published_target_pixels=d["facts"]["focus"]["sample"]["selected_surface_pixels"],
                PNGs=[f["image_sha256"] for f in d["constructed_frames"]])

def run():
    assert all(read(ROOT/"slots"/s/"RESULT.json")["closed"]["blender_exit"]==0 for s in "AB")
    sites={"A":PREVIOUS/"install/candidate-site","B":ROOT/"install/candidate-site"}
    root=HERE/"paired";root.mkdir(exist_ok=False);out={}
    for case,sequence in ORDERS.items():
        samples=[]
        for i,arm in enumerate(sequence):
            dest=root/(case+"-"+str(i)+"-"+arm)
            start=perf_counter_ns()
            proc=subprocess.run([sys.executable,"-IB","-X","utf8",str(Path(__file__).resolve()),"sample",
                                 str(sites[arm]),case,str(dest)],capture_output=True)
            elapsed=(perf_counter_ns()-start)/1e6
            if dest.is_dir():
                (dest/"STDOUT.txt").write_bytes(proc.stdout);(dest/"STDERR.txt").write_bytes(proc.stderr)
            proc.check_returncode()
            record=read(dest/"SAMPLE.json");record["ms"]["process"]=elapsed
            assert record["frames"]==2 and 0<=record["extra"]<=64
            samples.append(dict(arm=arm,**record))
        for arm in sites:
            rep=[s for s in samples if s["arm"]==arm]
            assert len({tuple(s["PNGs"]) for s in rep})==len({s["published_target_pixels"] for s in rep})==1
        delta=[]
        for s,t in zip(samples[::2],samples[1::2]):
            a,b=(s,t) if s["arm"]=="A" else (t,s)
            assert (a["arm"],b["arm"])==("A","B")
            delta.append({k:b["ms"][k]-a["ms"][k] for k in a["ms"]})
        out[case]=dict(order=sequence,raw=samples,differences=delta,
                 median_paired_delta_ms={k:median(p[k] for p in delta) for k in delta[0]})
    write(HERE/"PAIRED_TIMINGS.json",out)
    print([(k,round(v["median_paired_delta_ms"]["dispatch"],3),round(v["median_paired_delta_ms"]["feedback_total"],3)) for k,v in out.items()])

if __name__=="__main__":
    if sys.argv[1]=="sample":
        path=Path(sys.argv[4]);record=sample(Path(sys.argv[2]),sys.argv[3],path);write(path/"SAMPLE.json",record)
    else:run()
