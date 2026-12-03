"""Run the second exact public-annotation framing from the same two sealed inputs."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
from time import perf_counter_ns

from open060 import ROOT,PUBLIC,BLENDER,pin,dump
from source060 import SOURCE,SOURCE_SHA,headers,selected_source
HERE=Path(__file__).resolve().parent


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True, choices=("narrow_001","narrow_002"))
    args=cli.parse_args()
    fixed=selected_source()
    scene=ROOT/"annotation_001/VISUAL.json"
    if pin(scene)["sha256"]!="781c2bd4ccf0c982b6c5cef632c58f0a5af1188f0367ab979f9518c8ef485c6c":
        raise ValueError("Tight public view differs from frozen approval")
    out=ROOT/"annotation_001"/args.generation
    out.mkdir(exist_ok=False)
    selected=headers()
    results={}
    for label in ("current","reference"):
        where=out/label
        where.mkdir()
        asset=Path(selected[label]["path"])
        genuine=pin(asset)
        copy=where/"source.blend"
        shutil.copyfile(asset,copy)
        job=where/"JOB.json"
        dump(job,{"source_sha256":genuine["sha256"],"visual":str(scene),"product":str(SOURCE),
                  "role":label,"subject":selected["subject_name"]})
        cmd=[str(BLENDER),"-b","--factory-startup","--disable-autoexec",str(copy),
             "--python-exit-code","1","--python",str(HERE/"render_tight060.py"),"--",str(job)]
        start=perf_counter_ns()
        with (where/"STDOUT.txt").open("xb") as stdout,(where/"STDERR.txt").open("xb") as stderr:
            with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,cwd=where,
                                  env={**os.environ,"BLENDER_USER_RESOURCES":str(where/"blender_profile")},
                                  creationflags=subprocess.CREATE_NO_WINDOW) as blender:
                dump(where/"SPAWN.json",{"pid":blender.pid,"command":cmd})
                try:
                    code=blender.wait(timeout=180)
                except subprocess.TimeoutExpired:
                    blender.kill()
                    code=blender.wait(timeout=10)
        safe=pin(asset)==genuine and pin(copy)["sha256"]==genuine["sha256"]
        results[label]={"status":"pass" if safe and code==0 else "failed","exit_code":code,"pid":blender.pid,
                        "source_unchanged":safe,"wall_ns":perf_counter_ns()-start,
                        "geometry":pin(where/"GEOMETRY.json") if (where/"GEOMETRY.json").exists() else None,
                        "images":pin(where/"CAMERAS.json") if (where/"CAMERAS.json").exists() else None}
        print(label,results[label]["status"],flush=True)
    ok=all(row["status"]=="pass" for row in results.values())
    dump(out/"RESULT.json",{"status":"pass" if ok else "failed","models":0,"source":fixed,
                          "visual":pin(scene),"native_source_sha":SOURCE_SHA,"assets":results})
    return ok


if __name__=="__main__":
    raise SystemExit(0 if main() else 1)

