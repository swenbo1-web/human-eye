"""Read the two real assets in fresh isolated Blender processes."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import CREATE_NO_WINDOW, DEVNULL, STDOUT, Popen, TimeoutExpired, check_output
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import os
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_surface_reconstruction_066"))
from fixture066 import BLENDER,BLENDER_SHA,need,pin,put,read

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture").resolve()
CONTRACT="30e4af042d178bb262590800eb201377715b9957"
SOURCE_FILE="verification/m6_continuous_surface_074_review/HOLDOUT_SOURCES.json"


def launch(path,script,job,deadline=150):
    path.mkdir(parents=True,exist_ok=False)
    binary=pin(BLENDER)
    need(binary["sha256"]==BLENDER_SHA,"Pinned Blender changed")
    conf=path/"JOB.json"
    put(conf,job)
    args=[binary["path"],"-b","--factory-startup","--disable-autoexec","-t","3","--python-exit-code","37",
          "--python",str(HERE/script),"--",str(conf)]
    began=perf_counter_ns()
    with TemporaryDirectory(prefix="private-",dir=path) as home:
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","PYTHON"))}
        for key in ("APPDATA","LOCALAPPDATA","BLENDER_USER_RESOURCES","TEMP","TMP"):
            leaf=Path(home)/key.lower()
            leaf.mkdir()
            env[key]=str(leaf)
        with (path/"BLENDER.log").open("xb") as log:
            process=Popen(args,cwd=path,env=env,creationflags=CREATE_NO_WINDOW,stdin=DEVNULL,stdout=log,stderr=STDOUT)
            forced=False
            try:
                process.wait(timeout=deadline)
            except TimeoutExpired:
                forced=True
                process.kill()
                process.wait(timeout=7)
    result=put(path/"PROCESS.json",{"wall_ns":perf_counter_ns()-began,"rc":process.returncode,
               "pid":process.pid,"forced":forced,"binary":binary,"argv":args,
               "profile_removed":not Path(home).exists(),"source_unchanged":pin(job["source"]["path"])==job["source"]})
    return result


def pinned_source():
    import json
    return json.loads(check_output(["git","-C",str(REPO),"show",CONTRACT+":"+SOURCE_FILE]))


def initial(generation):
    sources=pinned_source()
    intake=ROOT/"private_operator"/generation
    slots={}
    for kind in ("artec","lee_perry_smith"):
        row=sources[kind]
        ref=pin(row["asset_path"])
        need(ref["sha256"]==row["asset_sha256"],"Unmatched original source")
        slots[kind]={"kind":kind,"source":ref,
                     "attribution":pin(row["local_attribution"]),"license":row["included_terms"]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(launch,intake/k,"inspect075.py",v) for k,v in slots.items()]
        records = [job.result() for job in jobs]
    for name,record in zip(slots,records):
        print(name,record,flush=True)


def build(generation,intake_generation):
    sources=pinned_source()
    sealed=ROOT/"private_operator"/generation
    for kind in ("artec","lee_perry_smith"):
        row=sources[kind]
        source=pin(row["asset_path"])
        need(source["sha256"]==row["asset_sha256"],"Original source pin failed")
        intake=pin(ROOT/"private_operator"/intake_generation/kind/"INTAKE.json")
        job={"kind":kind,"source":source,"intake":intake,"attribution":pin(row["local_attribution"]),
             "release":str(ROOT/"runner_input"/generation/kind),
             "scoring_pending":str(ROOT/"private_score"/generation/kind)}
        print(kind,launch(sealed/kind,"build075.py",job,deadline=150),flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("generation")
    p.add_argument("--build-on")
    a=p.parse_args()
    if a.build_on:
        build(a.generation,a.build_on)
    else:
        initial(a.generation)
