"""Freeze-aware owner harness. No gallery selection, editing or remote operation."""
from pathlib import Path
import json
import os
import sys
import time

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from deliver import deliver
from isolate import run as isolate
from stage import stage, verified, need, pin, save
from verify import audit


def method_check(method, expected):
    need(pin(method)["sha256"] == expected, "wrong_method")
    frozen=json.loads(method.read_bytes())
    for item in [*frozen["methods"],*frozen["product"],frozen["install"],frozen["contract"],
                 frozen["blender"],frozen["python"]]:
        verified(item)
    need(pin(Path(__file__)) in frozen["methods"], "unbound_runner")
    install=json.loads(verified(frozen["install"]).read_bytes())
    verified(install["wheel"])
    site=Path(install["installation"])
    for row in install["members"]:
        need(pin(site/row["path"])["sha256"]==row["sha256"],"installation_drift")
    return frozen,site


def run(root, method, expected, release, release_hash):
    frozen,site=method_check(method,expected)
    need(pin(release)["sha256"] == release_hash, "release_changed")
    approved=json.loads(release.read_bytes())
    cases=list(approved["pairs"])
    need(cases==frozen["cases"] and approved["method_sha256"]==expected, "scope")
    experiment=root / frozen["phase"]
    experiment.mkdir(parents=True,exist_ok=False)
    before=time.perf_counter()
    save(experiment/"START.json",dict(pid=os.getpid(), release=pin(release), method=pin(method)))
    for name in cases:
        source=approved["pairs"][name]
        need(source["sha256"]==pin(source["path"])["sha256"], "wrong_pair")
        stage(root,name,Path(source["path"]),source["sha256"])
    isolate(root,cases,experiment/"capture",Path(frozen["blender"]["path"]))
    results={}
    for name in cases:
        here=root/name
        registration=pin(here/"REGISTRATION.json")
        try:
            deliver(root,pin(method),site,name,approved["pairs"][name]["sha256"],registration["sha256"])
        except ValueError as err:
            save(here/"REJECTION.json",dict(reason=str(err),registration=registration,
                                              method=pin(method),writes=0,geometry_edit_authorized=False))
            raise
        result=audit(here/"SEAL.json")
        results[name]=dict(independent=save(here/"INDEPENDENT.json",result),
                           seal=pin(here/"SEAL.json"),observed=result["observed"])
        raw=json.loads(verified(json.loads(verified(registration).read_bytes())["input"]).read_bytes())
        verified(raw["pair"])
        for end in raw["sources"].values():
            for ref in (end["source"],end["native"],*(v["file"] for v in end["views"].values())):
                verified(ref)
    method_check(method,expected)
    need(pin(release)["sha256"] == release_hash,"release_changed")
    print(json.dumps(save(experiment/"FINISHED.json",dict(method=pin(method),cases=results,
               release=pin(release),elapsed_s=time.perf_counter()-before,
               frontend="owner_local_python",writes=0,geometry_edit_authorized=False))))


if __name__=="__main__":
    root,method,sha,release,sha_release=sys.argv[1:]
    run(Path(root), Path(method), sha, Path(release), sha_release)
