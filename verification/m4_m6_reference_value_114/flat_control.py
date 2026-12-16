"""Check the unknown / no downstream call path in a private, analytic scene."""
from pathlib import Path
import subprocess
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import HERE, load, pin, save, require, check_install


def run(root, blender, install):
    path=root/"pilot"/"flat_complete"
    path.mkdir()
    v=np.array([[-.061,-.058,0.],[.064,-.058,0.],[.064,.066,0.],[-.061,.066,0.]],"<f4")
    f=np.array([[0,1,2],[0,2,3]],"<i4")
    mesh=path/"plane.npz"
    np.savez_compressed(mesh,vertices=v,triangles=f)
    leaf=path/"current"
    plan=save(path/"PLAN.json",dict(site=str(check_install(install)),
              inputs=[dict(mesh=pin(mesh),folder=str(leaf))]))
    log=path/"BLENDER.log"
    with log.open("xb") as out:
        start=time.perf_counter()
        proc=subprocess.Popen([str(blender),"--background","--factory-startup","--disable-autoexec",
                       "-t","2","--python-exit-code","1","--python",str(HERE/"register.py"),
                       "--",plan["path"]],stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,cwd=path,
                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            proc.wait(timeout=120)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    close=save(path/"CLOSED.json",dict(log=pin(log),binary=pin(blender),pid=proc.pid,returncode=proc.returncode,
               seconds=time.perf_counter()-start))
    require(proc.returncode==0, "control registration")
    q=save(path/"INPUT.json",dict(binary=pin(blender),out=str(path/"run"),
            current=dict(source=pin(leaf/"SOURCE.json"),capture=pin(leaf/"CAPTURE.json"),closed=close),
            templates=load(root/"pilot/P1/PLAN.json")["templates"],
            installation=pin(install),policy="compact_relief"))
    subprocess.run([sys.executable,"-IB",str(HERE/"run_one.py"),q["path"],q["sha256"]],check=True)
    receipt=load(path/"run/RESULT.json")
    require(receipt["calls"]==[2,0] and receipt["status"]==receipt["m4"]=="unknown",
            "flat surface must not issue a point")
    print("No current-point dispatch on a plane")


if __name__=="__main__":
    run(Path(sys.argv[1]),sys.argv[2],sys.argv[3])
