"""Collect three independently ordered cold service pairs, per scene, after the live slots close."""
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import ROOT,PRIOR,PREVIOUS,read,write
import paired_foreground

FILES={"a12":PRIOR/"holdout_inputs/a12.json","owner_limit":PRIOR/"limits/holdout_inputs/owner_limit.json",
       "t04":HERE/"holdout_inputs/t04.json","t13":HERE/"holdout_inputs/t13.json"}
ORDERS={"a12":"ABBAAB","owner_limit":"BAABBA","t04":"ABBAAB","t13":"BAABBA"}

def series():
    assert all(read(ROOT/"slots"/arm/"RESULT.json")["closed"]["blender_exit"]==0 for arm in "AB")
    sites={"A":PREVIOUS/"install/candidate-site","B":ROOT/"install/candidate-site"}
    folder=HERE/"paired";folder.mkdir(exist_ok=False)
    result={}
    for name,order in ORDERS.items():
        rows=[]
        for i,arm in enumerate(order):
            dest=folder/(name+"-"+str(i)+"-"+arm)
            ns=perf_counter_ns()
            cp=subprocess.run([sys.executable,"-IB","-X","utf8",str(Path(__file__).resolve()),name,str(sites[arm]),str(dest)],capture_output=True)
            spent=(perf_counter_ns()-ns)/1e6
            if dest.is_dir():
                (dest/"STDOUT.txt").write_bytes(cp.stdout);(dest/"STDERR.txt").write_bytes(cp.stderr)
            cp.check_returncode()
            row=read(dest/"SAMPLE.json");row["ms"]["process"]=spent
            assert 0<=row["extra"]<=64 and row["frames"]<=2
            rows.append(dict(arm=arm,**row))
        diffs=[]
        for a,b in zip(rows[::2],rows[1::2]):
            if a["arm"]=="B":a,b=b,a
            assert (a["arm"],b["arm"])==("A","B")
            diffs.append({metric:b["ms"][metric]-a["ms"][metric] for metric in a["ms"]})
        assert all(len({tuple(r["PNGs"]) for r in rows if r["arm"]==s})==1 for s in "AB")
        result[name]=dict(order=order,rows=rows,differences=diffs,
            paired_median_ms={k:median(r[k] for r in diffs) for k in diffs[0]})
    write(HERE/"INTERLEAVED_COSTS.json",result)
    print([(k,round(q["paired_median_ms"]["dispatch"],2)) for k,q in result.items()])

if __name__=="__main__":
    if len(sys.argv)==1:series()
    else:
        name,site,dest=sys.argv[1:];paired_foreground.FILES=FILES
        value=paired_foreground.sample(Path(site),name,Path(dest));write(Path(dest)/"SAMPLE.json",value)
