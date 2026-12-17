"""Prepare a locked, counterbalanced study. Serial cold hosts, bounded pre-host question queue."""
from collections import defaultdict
import json
from pathlib import Path
from random import SystemRandom
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/"m4_prepared_intent_116"
sys.path.insert(0, str(PREV))
from trial import check, need, opened, pin, put, FIX


def protocol(root):
    kit = root/"package"
    files = [HERE/k for k in ("PLAN.md","one_view.py","measure.py","paired.py","scoring.py")]
    files.extend(PREV/k for k in ("make_pairs.py","run_case.py","trial.py","audit.py"))
    files.extend(FIX/k for k in ("make_sources.py","kit_acceptance.py","joint_fixture.py",
                  "joint_acceptance.py","check_kit_run.py","check_acceptance.py","reader.py",
                  "audit.py","profile_intervals.py","optics.py"))
    for folder, names in (("m4_assisted_inspection_115", ["make_cases.py","run_one.py","score.py"]),
                          ("m4_grounded_choice_116", ["factory.py","inspect_one.py","score_study.py"])):
        files.extend(HERE.parent/folder/k for k in names)
    files.extend(kit/k for k in ("PACKAGE.json","INSTALL_PIN.json","installed/INSTALL.json",
                 "kit/KIT.json","build/INSTALL.json","VERIFIED.json"))
    info = opened(pin(kit/"VERIFIED.json"))
    archive = pin(kit/"HumanEye-117-context-r1.zip")
    install = opened(opened(pin(kit/"INSTALL_PIN.json")))
    need(info["sha256"] == archive["sha256"] and install["installed"]==info["sources"]==273
         and install["source_sha256"]==info["source_sha256"]
         and install["kit_sha256"]==info["kit_sha256"]==pin(kit/"kit/KIT.json")["sha256"],
         "installation")
    need(not (root/"study").exists(), "already_generated")
    return put(root/"PROTOCOL.json",dict(utc=time.time(), n=40, runtime=info["commit"],
        methods=[pin(p) for p in files]+[archive], arms=["full","region"]))


def load(path, key):
    rec = pin(path)
    need(rec["sha256"]==key, "not_locked")
    data = opened(rec)
    for field in data["methods"]:
        check(field)
    return data


def schedule(root,key):
    plan = load(root/"PROTOCOL.json",key)
    study=root/"study"
    src=pin(study/"CURRENT.json")
    owners=pin(study/"OWNER_MAP.json")
    pool=defaultdict(list)
    rng = SystemRandom()
    for who, family in opened(owners).items():
        pool[family].append(who)
    need(len(pool)==10 and all(len(g)==4 for g in pool.values())
         and set(opened(owners))==set(opened(src)), "cohort")
    labels = {}
    for group in pool.values():
        rng.shuffle(group)
        for i, k in enumerate(group):
            labels[k]=int(i>=2)
    batches = []
    for phase in range(2):
        order=list(pool.values())
        rng.shuffle(order)
        for g in order:
            rng.shuffle(g)
        names=[g[i] for i in range(4) for g in order]
        for k in range(0,40,4):
            group=names[k:k+4]
            rng.shuffle(group)
            batches.append([dict(key=p, preview=plan["arms"][labels[p]^phase]) for p in group])
    # Blind the display sequence separately. Do not expose names, scores or reference poses.
    for n,entry in enumerate(e for group in batches for e in group):
        entry["q"]="Q%03d"%(n+1)
    (root/"windows").mkdir()
    return put(root/"SCHEDULE.json",dict(batches=batches,current=src,
            methods=plan["methods"]+[pin(root/"PROTOCOL.json"),src,owners,
            pin(study/"inputs/CASES.json"),pin(study/"inputs/EVALUATOR_ONLY.json")]))


def run(root,key):
    study = load(root/"SCHEDULE.json",key)
    windows=root/"windows"
    need(not any(windows.iterdir()),"nonempty_study")
    active = {}
    register = []
    def start(entry):
        label=entry["q"]
        folder=windows/label
        cmd=[sys.executable,"-IB","-X","utf8",str(HERE/"one_view.py"),str(root/"package"),
             study["current"]["path"],study["current"]["sha256"],entry["key"],entry["preview"],str(folder)]
        with (windows/(label+".log")).open("xb") as log:
            proc=subprocess.Popen(cmd,stderr=subprocess.STDOUT,stdout=log,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        active[label]=proc

    def finish(label):
        proc=active.pop(label)
        folder=windows/label
        response=folder/"interaction"
        while proc.poll() is None and not (response/"DECIDED.json").is_file():
            time.sleep(.1)
        if proc.poll() is None:
            (response/"TURN").touch(exist_ok=False)
        # The existing runner owns its host, deadlines and cleanup.
        code=proc.wait()
        checks=[pin(v) for v in sorted(folder.rglob("*")) if v.is_file()]
        register.append(put(windows/(label+".done"),dict(code=code,utc=time.time(),files=checks,
                    log=pin(windows/(label+".log")))))

    batches=study["batches"]
    for i, group in enumerate(batches):
        if i==0:
            for entry in group:
                start(entry)
        if i+1<len(batches):
            for entry in batches[i+1]:
                start(entry)
        for entry in group:
            finish(entry["q"])
        print(i+1, len(register), flush=True)
    load(root/"SCHEDULE.json",key)
    return put(root/"LOCKED.json",dict(utc=time.time(),schedule=key,methods=register))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode,"isolation")
    action, path, *args = sys.argv[1:]
    mode={"lock":protocol,"schedule":schedule,"run":run}[action]
    print(json.dumps(mode(Path(path).resolve(strict=True),*args)))
