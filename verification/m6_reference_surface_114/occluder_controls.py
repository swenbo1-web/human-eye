"""Additional synthetic pair construction in a fresh private background process."""
from pathlib import Path
from types import ModuleType
import json
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))


def blocked(spec):
    from development_controls import surface
    points,faces=surface(spec)
    n=len(points)
    x,y,z=.00583,-.00334,.001*spec["plane_mm"]
    w=.00004
    points.extend([(x-w,y-w,z),(x+w,y-w,z),(x,y+w,z)])
    faces.append((n,n+1,n+2))
    return points,faces


def inside(output):
    from development_controls import fixture
    from hashlib import sha256
    plan=json.loads((output/"PLAN.json").read_bytes())
    install=json.loads(fixture.verified(plan["installation"]).read_bytes())
    site=Path(install["installation"])
    for row in install["members"]:
        fixture.need(sha256((site/row["path"]).read_bytes()).hexdigest()==row["sha256"],"changed_installation")
    module=ModuleType("m6_registration")
    module.__path__=[str(site/"human_eye_plugin")]
    sys.modules["m6_registration"]=module
    from m6_registration import local_refine_native,local_refine_visual
    fixture.generate=blocked
    for label,spec in plan["inputs"].items():
        fixture.need(label in ("front_deeper","front_carrier","rear_deeper","rear_carrier"),"label")
        fixture.acquire(output/label,spec,local_refine_native,local_refine_visual)
    print("Independent occlusion controls registered")


def launch(output,binary,deployment):
    import subprocess
    import time
    from stage_development import checked,index_closed,need,pin,put
    output.mkdir(exist_ok=False)
    package=json.loads(deployment.read_bytes())
    checked(package["installation"])
    inputs={where+"_"+shape:dict(plane_mm=depth,height_mm=h) for where,depth in (("front",6),("rear",-6))
            for shape,h in (("deeper",-2),("carrier",0))}
    plan=dict(inputs=inputs,blender=pin(binary),installation=package["installation"],
              script=pin(Path(__file__)),source=pin(HERE/"development_controls.py"))
    put(output/"PLAN.json",plan)
    cmd=[str(binary),"--background","--factory-startup","--disable-autoexec","--threads","3",
         "--python-exit-code","17","--python",str(Path(__file__).resolve()),"--",str(output)]
    start=time.perf_counter_ns()
    log=output/"OUTPUT.log"
    with log.open("xb") as f:
        process=subprocess.Popen(cmd,cwd=output,stdout=f,stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            process.wait(timeout=180)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=30)
    put(output/"CLOSED.json",dict(pid=process.pid,command=cmd,elapsed_ns=time.perf_counter_ns()-start,
                                 binary=plan["blender"],returncode=process.returncode,log=pin(log)))
    need(process.returncode==0,"capture_failed")
    index_closed(output,output)


if __name__=="__main__":
    if "--" in sys.argv:
        inside(Path(sys.argv[sys.argv.index("--")+1]))
    else:
        launch(*(Path(x).resolve() for x in sys.argv[1:]))
