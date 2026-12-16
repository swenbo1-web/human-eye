"""Locked three-arm protocol. No action injection: transport releases labels, never coordinates."""
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
FIX = HERE.parent/"m4_m6_current_point_113"
sys.path.insert(0, str(FIX))
from reader import check, need, pin, put

ARMS = ("agent", "v2", "designated")


def opened(record):
    return json.loads(check(record))


def lock(root):
    kit = root/"package"
    files = [HERE/k for k in ("PLAN.md","make_pairs.py","run_case.py","trial.py","audit.py")]
    files.extend(FIX/k for k in ("make_sources.py","kit_acceptance.py","joint_fixture.py",
                 "joint_acceptance.py","check_kit_run.py","check_acceptance.py","reader.py","audit.py",
                 "profile_intervals.py","optics.py"))
    files.extend(HERE.parent/"m4_assisted_inspection_115"/k for k in ("make_cases.py","run_one.py","score.py"))
    files.extend(HERE.parent/"m4_grounded_choice_116"/k for k in ("factory.py","inspect_one.py","score_study.py"))
    files.extend(kit/k for k in ("PACKAGE.json","INSTALL_PIN.json","installed/INSTALL.json",
                                 "kit/KIT.json","HumanEye-116-prepared.zip"))
    pkg = opened(pin(kit/"PACKAGE.json"))
    info = opened(opened(pin(kit/"INSTALL_PIN.json")))
    build = pin(kit/"build/INSTALL.json")
    source = opened(build)
    need(source["source_sha256"] == info["source_sha256"] and
         source["wheel"]["sha256"] == info["wheel"]["sha256"], "different_build")
    need(info["kit_sha256"] == pkg["kit_sha256"] == pin(kit/"kit/KIT.json")["sha256"]
         and pkg["sha256"] == pin(files[-1])["sha256"] and info["installed"]==272, "wrong_install")
    need(not (root/"study").exists(), "already_created")
    return put(root/"PROTOCOL.json",dict(arms=ARMS, runtime=source["commit"],
                 methods=[pin(p) for p in files]+[build], order_size=40, group_size=4, utc=time.time()))


def groups(mapping):
    # No scores, location, sign or amplitude. Avoid two pictures of the same
    # original in one simultaneous question group.
    queues = defaultdict(list)
    for name, family in sorted(mapping.items()):
        queues[family].append(name)
    need(len(queues)==10 and all(len(v)==4 for v in queues.values()), "cohort")
    rounds = []
    for k in range(4):
        rounds.extend(v[k] for v in queues.values())
    return [rounds[i:i+4] for i in range(0,len(rounds),4)]


def verify(root, sha):
    p = pin(root/"PROTOCOL.json")
    need(p["sha256"]==sha, "different_protocol")
    for r in opened(p)["methods"]:
        check(r)
    return p


def freeze(root, protocol_sha):
    protocol = verify(root, protocol_sha)
    study = root/"study"
    cases = pin(study/"CURRENT.json")
    pairs = pin(study/"DESIGNATIONS.json")
    mapping = pin(study/"OWNER_MAP.json")
    listing = opened(cases)
    assigned = opened(pairs)
    plan = opened(mapping)
    need(sorted(listing)==sorted(plan)==sorted(assigned)==["P%02d"%i for i in range(1,41)], "missing_case")
    generation = opened(opened(listing["P01"]["closed"])["generation"])
    check(generation["draw"])
    for name, record in listing.items():
        meta = opened(assigned[name]["registration"])
        info = opened(meta["input"])
        check(info["pair"])
        need(info["pair"]["sha256"] == assigned[name]["provenance"] and info["case"]==name
             and info["sources"]["current"]==opened(record["source"]) and
             meta["capture"]["current"]==record["capture"],"identity")
        for kind, source in info["sources"].items():
            need(all(opened(meta["capture"][kind])["matches"].values()), "failed_capture")
            for key in ("source","native"):
                check(source[key])
            for k in ("front","oblique"):
                check(source["views"][k]["file"])
    for arm in ARMS:
        (study/arm).mkdir()
    return put(study/"FROZEN.json",dict(protocol=protocol,cases=cases,pairs=pairs,mapping=mapping,
               groups=groups(plan),draw_sha256=generation["draw"]["sha256"],utc=time.time()))


def frozen(root, key):
    record = pin(root/"study/FROZEN.json")
    need(record["sha256"] == key, "different_study")
    plan = opened(record)
    verify(root, plan["protocol"]["sha256"])
    check(plan["cases"])
    check(plan["pairs"])
    check(plan["mapping"])
    return plan


def trial(root, key, arm):
    study = root/"study"
    plan = frozen(root,key)
    path = study/arm
    records = {}
    order = [n for group in plan["groups"] for n in group]
    prior = None
    if arm != ARMS[0]:
        prior = pin(study/(ARMS[ARMS.index(arm)-1].upper()+"_LOCK.json"))
        need(opened(prior)["frozen"]==key, "no_prior")
    batches = plan["groups"] if arm=="agent" else [[n] for n in order]
    put(path/"START.json", dict(arm=arm,prior=prior,utc=time.time(),frozen=key))
    for names in batches:
        workers = {}
        for name in names:
            out = path/name
            command = [sys.executable, "-IB", "-X", "utf8", str(HERE/"run_case.py"), str(root/"package"),
                       plan["cases"]["path"],plan["cases"]["sha256"],name,arm,str(out)]
            if arm=="agent":
                command.append("--queue")
            elif arm=="designated":
                command += ["--designations",plan["pairs"]["path"],"--digest",plan["pairs"]["sha256"]]
            start = time.perf_counter()
            with (path/(name+".log")).open("xb") as f:
                worker = subprocess.Popen(command,cwd=path,stdout=f,stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            workers[name] = (worker,start)
        for name,(worker,start) in workers.items():
            out = path/name
            if arm=="agent":
                directory = out/"interaction"
                while worker.poll() is None and not (directory/"DECIDED.json").exists():
                    need(time.perf_counter()-start<800, "no_preparation_or_exit")
                    time.sleep(.1)
                if worker.poll() is None:
                    (directory/"TURN").touch(exist_ok=False)
            rc = worker.wait(timeout=180)
            elapsed = time.perf_counter()-start
            closed = out/"cold/BLENDER_CLOSED.json"
            if (out/"cold/BLENDER.log").exists():
                state = opened(pin(closed))
                need(state["exit_code"]==0 and not state["forced"], "check_process_exit")
            files = [pin(p) for p in sorted(out.rglob("*")) if p.is_file()]
            records[name] = put(path/(name+".done"),dict(code=rc,elapsed_s=elapsed,pid=worker.pid,
                               log=pin(path/(name+".log")),files=files))
            print(arm,name,"worker",rc,round(elapsed,2),flush=True)
    frozen(root,key)
    for item in records.values():
        record = opened(item)
        check(record["log"])
        for f in record["files"]:
            check(f)
    return put(study/(arm.upper()+"_LOCK.json"),dict(frozen=key,arm=arm,prior=prior,
                utc=time.time(),records=records))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"isolated_python")
    home = Path(sys.argv[1]).resolve(strict=True)
    mode = sys.argv[2]
    if mode in ARMS:
        result = trial(home, sys.argv[3], mode)
    elif mode == "lock":
        result = lock(home)
    elif mode == "freeze":
        result = freeze(home,sys.argv[3])
    else:
        raise ValueError("unknown_action")
    print(json.dumps(result))
