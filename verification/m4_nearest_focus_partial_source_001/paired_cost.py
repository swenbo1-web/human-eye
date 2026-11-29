"""Time three alternating cold dispatch pairs per positive case using byte-identical source captures."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import argparse
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from subpatch_diagnostics import PRIOR,prior,read,write

def one(site,key,dest):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as prod
    assert Path(prod.__file__).resolve().is_relative_to(site.resolve())
    data=read(PRIOR/"holdout_inputs"/(key+".json"))
    dest.mkdir(parents=True,exist_ok=False)
    prior.prev.harness(HERE).runner.service_run(data,dest)
    p=read(dest/"PRODUCER.json")
    stage=p["stages"]["focus_view_direction_selection"]
    rect=stage.get("rectangular_channel",{})
    facts=p["facts"]["focus"]
    write(dest/"SAMPLE.json",dict(pixels=facts["sample"]["selected_surface_pixels"],
        images=[f["image_sha256"] for f in p["constructed_frames"]],views=stage["chosen_candidate"],
        raster=p["work"]["raster_completed"],ms=read(dest/"CLOCK.json")["entry_to_return_ms"],
        selection=stage["elapsed_ns"]/1.e6,rect_propose=rect.get("proposal_ns",0)/1.e6,
        rect_probe=rect.get("probe_ns",0)/1.e6,
        file_bytes=(dest/"PRODUCER.json").stat().st_size))

def run():
    assert all(read(ROOT/"slots"/arm/"RESULT.json")["closed"]["blender_exit"]==0 for arm in ("A","B"))
    sites={"A":PRIOR.parents[1]/"install/candidate-site","B":ROOT/"install/candidate-site"}
    dest=HERE/"timing";dest.mkdir(exist_ok=False)
    output={}
    for key,sequence in (("r17","ABBAAB"),("r20","BAABBA")):
        rows=[]
        for i,arm in enumerate(sequence):
            folder=dest/(key+f"-{i+1}-{arm}");beg=perf_counter_ns()
            proc=subprocess.run([sys.executable,"-IB","-X","utf8",__file__,"one",str(sites[arm]),key,str(folder)],capture_output=True)
            if folder.exists():
                (folder/"PROCESS.stdout").write_bytes(proc.stdout);(folder/"PROCESS.stderr").write_bytes(proc.stderr)
            proc.check_returncode()
            entry=read(folder/"SAMPLE.json");assert entry["raster"]==2
            assert (entry["pixels"]>=16)==(arm=="B")
            rows.append(dict(arm=arm,process_ms=(perf_counter_ns()-beg)/1e6,**entry))
        assert all(len({tuple(v["images"]) for v in rows if v["arm"]==a})==1 for a in sites)
        measures=("ms","selection","rect_propose","rect_probe","process_ms")
        paired=[]
        for a,b in zip(rows[::2],rows[1::2]):
            if a["arm"]=="B":a,b=b,a
            paired.append({n:b[n]-a[n] for n in measures})
        output[key]=dict(sequence=sequence,rows=rows,paired_B_minus_A_ms=paired,
            medians={a:{n:median(r[n] for r in rows if r["arm"]==a) for n in measures} for a in sites},
            paired_median_ms={n:median(r[n] for r in paired) for n in measures})
    write(HERE/"PAIRED_TIMING.json",output)
    print([(k,v["paired_median_ms"]) for k,v in output.items()])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("command",choices=("run","one"))
    cli.add_argument("site",nargs="?",type=Path);cli.add_argument("key",nargs="?");cli.add_argument("dest",nargs="?",type=Path)
    a=cli.parse_args()
    if a.command=="run":run()
    else:one(a.site,a.key,a.dest)
