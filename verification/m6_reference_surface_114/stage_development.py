"""Reproducibly stage current-only inputs without using a live Blender session."""
from pathlib import Path
import json
import subprocess
import sys
import time
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_m6_current_point_113"))
from kit_acceptance import checked, need, pin, put


def main(output, binary, release, public):
    output.mkdir(exist_ok=False)
    package = json.loads(release.read_bytes())
    program = HERE/"development_controls.py"
    command = [str(binary),"--background","--factory-startup","--disable-autoexec","--threads","3",
               "--python-exit-code","17","--python",str(program),"--",str(output)]
    names = dict(neutral=dict(source=pin(public)), carrier=dict(height_mm=0),
                 deeper=dict(height_mm=-2), higher=dict(height_mm=2))
    checked(package["installation"])
    plan = dict(blender=pin(binary),make=pin(program),installation=package["installation"],inputs=names,
                region=[144,144,496,496],current_only=True,observations_per_input=1)
    put(output/"PLAN.json",plan)
    log = output/"OUTPUT.log"
    start = time.perf_counter_ns()
    with log.open("xb") as f:
        p = subprocess.Popen(command,cwd=output,stdout=f,stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            p.wait(timeout=180)
        except subprocess.TimeoutExpired:
            p.terminate()
            p.wait(timeout=30)
    put(output/"CLOSED.json",dict(pid=p.pid,returncode=p.returncode,command=command,
                 binary=plan["blender"],log=pin(log),elapsed_ns=time.perf_counter_ns()-start))
    need(p.returncode==0 and b"Blender quit" in log.read_bytes(),"not_closed")
    index_closed(output, output)


def index_closed(output, dest):
    """Recover an index from the recorded Blender exit without recapturing geometry."""
    plan = json.loads((output/"PLAN.json").read_bytes())
    closed = pin(output/"CLOSED.json")
    end = json.loads(checked(closed))
    need(end["returncode"]==0 and end["binary"]==plan["blender"]
         and b"Blender quit" in checked(end["log"]), "not_closed")
    names = plan["inputs"]
    results = {}
    for key in names:
        folder = output/key
        source = json.loads((folder/"SOURCE.json").read_bytes())
        capture = pin(folder/"CAPTURE.json")
        need(json.loads(checked(capture))["pid"]==end["pid"],"source_pid")
        files = dict(source=source["source"],native=source["native"],
                     views={k:v["file"] for k,v in source["views"].items()})
        target = dest/key/"CURRENT.json"
        target.parent.mkdir(exist_ok=True)
        put(target,dict(schema="m4.current_registration.v1",current=source,
                        files=files,capture=capture,closed=closed))
        results[key] = pin(target)
    put(dest/"INDEX.json",results)
    print(json.dumps({k:v["sha256"] for k,v in results.items()}))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"use python -IB")
    main(*[Path(f).resolve() for f in sys.argv[1:]])
