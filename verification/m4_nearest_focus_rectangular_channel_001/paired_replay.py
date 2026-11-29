"""Time six paired full service replays of the same cold geometry after the live Blender processes have closed."""
from hashlib import sha256
from pathlib import Path
from statistics import median
import argparse
import json
import subprocess
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREV=ROOT.parent/"M4-NEAREST-FOCUS-STRAIGHT-CREASE-001"
sys.path.insert(0,str(HERE))
from channel_holdouts import prev
def read(p):return json.loads(p.read_bytes())
def dump(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False)+"\n",encoding="utf8")

def one(site,dest):
    source=PREV/"review/admin/holdout_inputs/h13.json"
    assert sha256(source.read_bytes()).hexdigest()=="74c287b24acb91093c49d118739e712af2b6396807c354abec4e1f78e374528f"
    data=read(source);dest.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.observation_focus as installed
    assert Path(installed.__file__).resolve().is_relative_to(site)
    harvest=prev.harness(HERE)
    harvest.runner.service_run(data,dest)
    producer=read(dest/"PRODUCER.json")
    stage=producer["stages"]["focus_view_direction_selection"]
    rect=stage.get("rectangular_channel",{})
    parsed=json.loads(read(dest/"RESPONSE.json")["result"]["content"][0]["text"])
    frames=producer["constructed_frames"]
    assert parsed["facts"]["focus"]==producer["facts"]["focus"] and len(frames)==producer["work"]["raster_attempts"]==2
    observed=parsed["facts"]["focus"]["sample"]["selected_surface_pixels"]
    pack=dict(pixels=observed,selection=stage["chosen_candidate"],frame_sha256=[x["image_sha256"] for x in frames],
              record_bytes=(dest/"PRODUCER.json").stat().st_size,
              selection_ms=stage["elapsed_ns"]/1e6,proposal_ms=rect.get("proposal_ns",0)/1e6,probe_ms=rect.get("probe_ns",0)/1e6,
              total_ms=read(dest/"CLOCK.json")["entry_to_return_ms"],rasters=len(frames))
    dump(dest/"SAMPLE.json",pack)

def run():
    paths={"A":PREV/"install/candidate-site","B":ROOT/"install/candidate-site"}
    assert all(read(ROOT/"slots"/a/"RESULT.json")["closed"]["blender_exit"]==0 for a in paths)
    sequence="ABBABAABABBA"
    dest=HERE/"timing";dest.mkdir(exist_ok=False)
    rows=[]
    for i,arm in enumerate(sequence):
        folder=dest/f"{i+1:02d}-{arm}"
        start=perf_counter_ns()
        job=subprocess.run([sys.executable,"-IB","-X","utf8",__file__,"one",str(paths[arm]),str(folder)],capture_output=True)
        if folder.exists():
            (folder/"process.stdout").write_bytes(job.stdout);(folder/"process.stderr").write_bytes(job.stderr)
        job.check_returncode()
        row=read(folder/"SAMPLE.json")
        assert (row["pixels"]>=16)==(arm=="B")
        rows.append(dict(arm=arm,isolated_process_ms=(perf_counter_ns()-start)/1e6,**row))
    keys=("total_ms","selection_ms","proposal_ms","probe_ms","isolated_process_ms")
    arms={a:[r for r in rows if r["arm"]==a] for a in paths}
    assert len({tuple(row["frame_sha256"]) for row in arms["A"]})==len({tuple(row["frame_sha256"]) for row in arms["B"]})==1
    paired=[]
    for a,b in zip(rows[::2],rows[1::2]):
        if a["arm"]=="B":a,b=b,a
        assert a["arm"]=="A" and b["arm"]=="B"
        paired.append({k:b[k]-a[k] for k in keys})
    result=dict(sequence=sequence,pairs=len(paired),raw=rows,additional_software_rasters=sum(r["rasters"] for r in rows),
                medians={a:{k:median(r[k] for r in batch) for k in keys} for a,batch in arms.items()},
                paired_B_minus_A_median={k:median(r[k] for r in paired) for k in keys},paired_B_minus_A=paired,
                timing_scope="Full cold public MCP dispatch in a fresh Python process over sealed host geometry. Includes renderer and verification producer serialization to disk. Process duration is separate.")
    dump(HERE/"PAIRED_REPLAY.json",result)
    print(result["medians"],result["paired_B_minus_A_median"])
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action",choices=("run","one"))
    p.add_argument("site",nargs="?",type=Path);p.add_argument("dest",nargs="?",type=Path);a=p.parse_args()
    if a.action=="run":run()
    else:one(a.site,a.dest)
