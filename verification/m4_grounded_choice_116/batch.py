"""Local owner of the two-stage matched experiment. One disposable worker per item."""
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
FIX = HERE.parent/"m4_m6_current_point_113"
sys.path.insert(0, str(FIX))
from reader import put, check, pin, need


def read(pin_data):
    return json.loads(check(pin_data))


def before(root):
    kit = root/"joint-r1"
    files = [HERE/n for n in ("PLAN.md", "factory.py", "inspect_one.py", "batch.py")]
    files += [HERE.parent/"m4_assisted_inspection_115"/n for n in ("run_one.py","make_cases.py","score.py")]
    files += [FIX/n for n in ("make_sources.py", "kit_acceptance.py", "joint_fixture.py",
                               "joint_acceptance.py", "check_kit_run.py", "check_acceptance.py",
                               "profile_intervals.py", "audit.py", "optics.py")]
    files += [kit/"PACKAGE.json",kit/"INSTALL_PIN.json",kit/"installed"/"INSTALL.json",kit/"kit"/"KIT.json"]
    need(not (root/"study").exists(), "prior_generation")
    data = dict(version="be1325bc008b6abcec579e61816f9a548622bf83",
                method=[pin(f) for f in files], arms=["agent","matched"],
                owner="same assistant, one selection per item", input_limit=40, changes=30,
                prompt_only=True, old_labels=False, real_geometry_edits=False)
    return put(root/"PROTOCOL.json", data)


def freeze(root):
    home = root/"study"
    protocol = pin(root/"PROTOCOL.json")
    plan = read(protocol)
    for entry in plan["method"]:
        check(entry)
    manifest = pin(home/"inputs"/"CASES.json")
    rows = read(manifest)
    need(len(rows)==plan["input_limit"] and sorted(rows)==["P%02d"%i for i in range(1,41)], "cohort")
    generation = read(read(rows["P01"]["closed"])["generation"])
    check(generation["draw"])
    for item in rows.values():
        src = read(item["source"])
        for k in ("source", "native"):
            check(src[k])
        for role in ("front","oblique"):
            check(src["views"][role]["file"])
        need(all(read(item["capture"])["matches"].values()), "missing_capture")
    for name in plan["arms"]:
        (home/name).mkdir()
    return put(home/"FROZEN.json", dict(protocol=protocol, cases=manifest,
               draw_commitment=generation["draw"]["sha256"], order=sorted(rows)))


def amendment(root):
    study = root/"study"
    old = pin(study/"FROZEN.json")
    state = read(old)
    plan = read(state["protocol"])
    original = {}
    for i, item in enumerate(plan["method"]):
        f = Path(item["path"])
        if f.parent==HERE and f.name in ("inspect_one.py","batch.py"):
            saved = study/("original-"+f.name)
            need(pin(saved)["sha256"]==item["sha256"],"missing_original")
            original[f.name] = pin(saved)
            plan["method"][i] = pin(f)
        else:
            check(item)
    before_raw = check(original["inspect_one.py"])
    one = b"choice = joint._decode(answer.read_bytes())"
    need(before_raw.count(one)==1 and before_raw.replace(one,one+
         b" if structured else json.loads(answer.read_bytes())") == (HERE/"inspect_one.py").read_bytes(),
         "changed_selector")
    prior = study/"agent"
    need(not (prior/"P03.log").exists() and read(pin(prior/"P01.done"))["code"]==0 and
         read(pin(prior/"P02.done"))["code"]==1, "changed_prefix")
    early = prior/"P02"
    w = early/"cold"
    need(read(pin(w/"AFTER.json"))==dict(read(pin(w/"BEFORE.json")),requests=2)
         and read(pin(w/"BLENDER_CLOSED.json"))["exit_code"]==0 and
         not (w/"workspace"/"m4_actual"/"RPC_02.json").exists() and
         b"not_an_object" in (prior/"P02.log").read_bytes(), "unconfirmed_first_exit")
    answer = pin(early/"interaction"/"ANSWER.json")
    need(type(read(answer)) is str and read(pin(early/"interaction"/"OFFER.json"))["schema"] is None,
         "expected_plain_response")
    # Preserve the applied denominator. Only its pre-existing intent goes to the other arm.
    derived = put(study/"PLAIN_INTENT.json", dict(choice=read(answer)))
    plan.update(original=original, previous=old, retained_failure="P02", original_answer=answer,
                control_only=derived, changed="experiment channel parses its JSON string envelope")
    state["protocol"]=put(root/"PROTOCOL_REVISION.json",plan)
    return put(study/"FROZEN_REVISION.json",state)


def verify(root, expected):
    h = pin(root/"study"/("FROZEN_REVISION.json" if (root/"study"/"FROZEN_REVISION.json").exists()
                        else "FROZEN.json"))
    need(h["sha256"]==expected, "method_changed")
    state = read(h)
    for file in read(state["protocol"])["method"]:
        check(file)
    check(state["cases"])
    return state


def issue(root, expected, arm, first, last, prior):
    plan = verify(root, expected)
    home = root/"study"
    cases = plan["cases"]
    need(arm in ("agent","matched") and 1<=first<=last<=len(plan["order"]), "invalid_batch")
    extra = []
    if arm=="matched":
        lock = pin(home/"AGENT_LOCK.json")
        need(lock["sha256"]==prior and read(lock)["frozen"]==expected,"wrong_answers")
        extra=["--pinned",lock["path"],"--digest",prior]
    for name in plan["order"][first-1:last]:
        out = home/arm/name
        log = out.with_suffix(".log")
        need(not out.exists() and not log.exists(), "already_launched")
        cmd = [sys.executable,"-IB","-X","utf8",str(HERE/"inspect_one.py"),str(root/"joint-r1"),
               cases["path"],cases["sha256"],name,arm,str(out),*extra]
        t0 = time.perf_counter()
        with log.open("xb") as stream:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
        elapsed = time.perf_counter()-t0
        put(out.with_suffix(".done"),dict(arm=arm,case=name,code=proc.returncode,
                                         log=pin(log),elapsed_s=elapsed))
        print(name, proc.returncode, flush=True)
        need(proc.returncode==0, "inspect_first_failure")


def seal(root, expected, arm):
    plan = verify(root, expected)
    home = root/"study"
    records, answers = {}, {}
    for name in plan["order"]:
        out = home/arm/name
        terminal = json.loads(out.with_suffix(".done").read_bytes())
        check(terminal["log"])
        protocol = read(plan["protocol"])
        failure = arm=="agent" and name==protocol.get("retained_failure")
        need(terminal["code"]==int(failure), "original_refusal")
        row = {p.relative_to(out).as_posix():pin(p) for p in out.rglob("*") if p.is_file()}
        answers[name] = protocol["control_only"] if failure else row["interaction/HOST.json"]
        records[name] = row
    raw = put(home/(arm.upper()+"_RAW.json"), records)
    return put(home/(arm.upper()+"_LOCK.json"), dict(frozen=expected, answers=answers, records=raw))


if __name__=="__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode, "use_python_-IB")
    root = Path(sys.argv[1]).resolve(strict=True)
    mode = sys.argv[2]
    if mode == "before":
        print(json.dumps(before(root)))
    elif mode == "freeze":
        print(json.dumps(freeze(root)))
    elif mode == "amend":
        print(json.dumps(amendment(root)))
    elif mode == "issue":
        issue(root, sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]),
              None if len(sys.argv)==7 else sys.argv[7])
    elif mode == "seal":
        print(json.dumps(seal(root,sys.argv[3],sys.argv[4])))
    else:
        raise ValueError("no_operation")
