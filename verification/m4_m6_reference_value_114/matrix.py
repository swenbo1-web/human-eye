"""Freeze the anonymous dispatch list, then run each installed arm once."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import permutations
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import BOX, HERE, P113, load, save, sha, pin, checked, require, check_install


POLICY = {"A":"chord", "B":"compact_relief", "C":"horizontal_center"}
MODULES = ["commission_current.py","joint.py","reader.py","owner_session.py","joint_acceptance.py",
           "joint_fixture.py","kit_acceptance.py","setup_owner.py"]


def freeze(root, exe, r3):
    path = root/"formal"
    preset = pin(path/"REGISTERED.json")
    current = load(preset)
    plan = pin(path/"PLAN.json")
    order = load(plan)["cases"]
    require(sorted(current)==order and len(order)==80, "matrix size")
    binary = pin(exe)
    require(binary["sha256"]==load(load(plan)["design"])["binary"]["sha256"],"blender")
    install = {"A":pin(r3),"B":pin(root/"release/INSTALL.json")}
    install["C"]=install["B"]
    for a in ("A","B"):
        check_install(install[a])
        checked(load(install[a])["wheel"])
    require(load(install["A"])["source_sha256"]=="fe14c83072bee90c683c14ba8bf1dc4e1283437684e22ab8b4e01fb3b7ad23b7"
            and load(install["B"])["source_sha256"]=="1e6bf1f8c35fc38cb0221ed4a1bf1194e4133b7f3d676ed3aa079c46b31dcaea",
            "wrong runtime")
    templates={}
    for arm, test in zip("ABC",("P2","P1","P3")):
        sample=root/"pilot"/test
        example=load(sample/"PLAN.json")
        require(load(example["owner"])["installation"]==install[arm] and
                load(sample/"RESULT.json")["status"]=="confirmed_current_point","pilot")
        templates[arm]=example["templates"]
        for row in templates[arm]:
            checked(row["pin"])
    schedules=list(permutations("ABC"))
    path.joinpath("queue").mkdir()
    path.joinpath("runs").mkdir()
    tasks={}
    for i, key in enumerate(order):
        record=current[key]
        src=load(record["source"])
        for field in ("source","native"):
            checked(src[field])
        for view in src["views"].values():
            checked(view["file"])
        for arm in schedules[i%len(schedules)]:
            name=key+"-"+arm
            tasks[name] = save(path/"queue"/(name+".json"),
                dict(current=record,out=str(path/"runs"/name),binary=binary,
                     installation=install[arm],policy=POLICY[arm],templates=templates[arm]))
    files=[pin(HERE/name) for name in ["PLAN.md","matrix.py","run_one.py","lab.py"]]
    files += [pin(P113/name) for name in MODULES]
    lock=save(path/"FREEZE.json", dict(protocol=files, setup=plan, inputs=preset,
        python=pin(sys.executable),binary=binary,box=BOX,policies=POLICY,tasks=tasks,
        dispatch=list(tasks),no_historical_input=True))
    print(lock,flush=True)


def execute(job):
    target = checked(job)
    root = target.parent.parent
    name = target.stem
    log = root/"queue"/(name+".log")
    epoch = time.time_ns()
    env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    with log.open("xb") as output:
        proc = subprocess.Popen([sys.executable,"-IB",str(HERE/"run_one.py"),str(target),job["sha256"]],
                    stdin=subprocess.DEVNULL, stdout=output,stderr=subprocess.STDOUT,
                    cwd=target.parent,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        # The owned Blender, live service and reader each use their own hard deadlines.
        rc=proc.wait()
    leaf = root/"runs"/name
    result=leaf/"RESULT.json"
    failure=leaf/"FAILURE.json"
    summary=save(root/"queue"/(name+".done.json"),dict(job=job,pid=proc.pid,returncode=rc,
            started_ns=epoch,ended_ns=time.time_ns(),log=pin(log),
            result=pin(result) if result.exists() else None, failure=pin(failure) if failure.exists() else None))
    return name, rc, summary


def dispatch(root, signature, workers):
    path=root/"formal"
    freeze=pin(path/"FREEZE.json")
    require(freeze["sha256"]==signature and 1<=workers<=4, "unrecognized freeze or width")
    spec=load(freeze)
    for record in spec["protocol"]+[spec["setup"],spec["python"],spec["binary"],spec["inputs"]]:
        checked(record)
    require(len(spec["dispatch"])==len(spec["tasks"])==240 and
            set(spec["dispatch"])==set(spec["tasks"]),"incomplete queue")
    require(all(pin(checked(x))==x for x in spec["tasks"].values()),"bad receipt")
    # Never load the evaluator, labels or latent site parameters here.
    pending=[]
    finished={}
    for name in spec["dispatch"]:
        done=path/"queue"/(name+".done.json")
        if done.is_file():
            require(load(done)["job"]==spec["tasks"][name],"different dispatch")
            finished[name]=pin(done)
        else:
            require(not (path/"runs"/name).exists() and
                    not (path/"queue"/(name+".log")).exists(),"already reserved")
            pending.append(spec["tasks"][name])
    now=time.monotonic()
    failed=[]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures=[executor.submit(execute,j) for j in pending]
        for f in as_completed(futures):
            name,rc,receipt=f.result()
            finished[name]=receipt
            if rc:
                failed.append(name)
            if rc or len(finished)%12==0:
                print(len(finished),"of",len(spec["tasks"]),"s",round(time.monotonic()-now,1),
                      "driver failures",len(failed),name if rc else "",flush=True)
    print(save(path/"RUN_FINISHED.json",dict(freeze=freeze,jobs=finished,
          failed=[name for name,d in finished.items() if load(d)["returncode"]!=0])),flush=True)


if __name__=="__main__":
    root=Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2]=="freeze":
        freeze(root,sys.argv[3],sys.argv[4])
    else:
        dispatch(root,sys.argv[2],int(sys.argv[3]))
