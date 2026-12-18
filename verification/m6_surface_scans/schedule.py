"""Separate source lock, measurements and scoring. Never choose replacement sites."""
import sys
import platform
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import (HERE, AMB, GEN, HARNESS, HOST, ROOT, BASE, need, ensure_isolated, verify, read,
                   loaded, pin, save, sources_lock, verify_sources)
import lab


def lock_inputs(parent,dest):
    import numpy as np
    inputs = pin(parent/"specimens"/"SITES.json")
    data = loaded(inputs)
    seed = loaded(data["plan"])
    verify_sources(seed["files"])
    labels = ["G%d%d"%(i,j) for i in range(1,7) for j in range(1,4)]
    need(sorted(data["sites"])==labels)
    for k in labels:
        verify(data["sites"][k]["data"])
    for p in seed["sources"].values():
        verify(p)
    runtime = pin(parent/"runtime"/"DEPLOY.json")
    dep = loaded(runtime)
    verify(dep["installation"])
    verify(dep["package"])
    verify(dep["blender"])
    files = list(HERE.glob("*.py"))+[HERE/"PLAN.md",HERE/"COMPARE.md",HERE/"sources.json"]
    files += [AMB/x for x in ("precision_advice.py","host_lab.py","compare_estimates.py")]
    files += [GEN/"generate.py",HOST/"live.py",HOST/"build_kit.py"]
    files += list(HARNESS.glob("*.py"))
    dest.mkdir()
    method = sources_lock(files)
    failures = lab.python(dest,"test_windows",HERE/"test_windows.py")
    need(failures["returncode"]==0)
    verify_sources(method)
    return save(dest/"LOCK.json",dict(files=method, inputs=inputs, deployment=runtime, base=BASE,
             python=platform.python_version(), numpy=np.__version__, order=labels, tests=failures,
             protocol=dict(pairs=["split","smooth"], blind_model_calls=0, half_width_px=2,
                           centre_retention=.5, primary="independent", strict_threshold_mm=.021,
                           same_sign="additional", reissue=["A","B"], reissue_pair="split",
                           reissue_tier=2), sealed_ns=time.time_ns()))


def record(folder,seal):
    lock = pin(folder/"LOCK.json")
    need(lock["sha256"]==seal)
    plan = loaded(lock)
    verify_sources(plan["files"])
    data = loaded(plan["inputs"])
    results = {}
    start = time.perf_counter()
    for key in plan["order"]:
        results[key] = lab.block(folder,key,plan["deployment"],data["sites"][key]["data"])
    verify_sources(plan["files"])
    return save(folder/"MEASURED.json",dict(deployment=plan["deployment"],lock=lock,cases=results,
                                             measured_s=time.perf_counter()-start))


def evaluate(folder,seal,version):
    lock = pin(folder/"MEASURED.json")
    need(lock["sha256"]==seal)
    table = loaded(lock)
    plan = loaded(table["lock"])
    verify_sources(plan["files"])
    need(list(table["cases"])==plan["order"])
    import intake
    result = intake.score(folder,folder/version,table)
    verify_sources(plan["files"])
    return result


if __name__=="__main__":
    ensure_isolated()
    mode,folder,*args = sys.argv[1:]
    folder = Path(folder).resolve()
    if mode=="lock":
        print(lock_inputs(folder.parent,folder))
    elif mode=="capture":
        print(record(folder,*args))
    elif mode=="evaluate":
        print(evaluate(folder,*args))
    else:
        raise ValueError(mode)
