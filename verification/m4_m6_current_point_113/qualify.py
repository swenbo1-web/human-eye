"""Qualify a second installation against sealed 113 sources without redrawing."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reader import check, need, pin, put


def bind(case, target, installation):
    original = json.loads((case/"PLAN.json").read_bytes())
    release = json.loads(check(original["binding"]))
    install = json.loads(check(installation))
    need(check(release["reader"]) == (HERE/"reader.py").read_bytes(), "different_owner")
    check(release["registration"])
    folder = target/"owner"
    folder.mkdir(parents=True)
    shutil.copyfile(HERE/"reader.py", folder/"reader.py")
    updated = put(folder/"BINDING.json", dict(release, installation=installation, reader=pin(folder/"reader.py")))
    config = dict(original, binding=updated, site=install["installation"])
    return put(target/"PLAN.json", config)


def verify(root, dest):
    installation = pin(dest/"package"/"INSTALL.json")
    check(json.loads(check(installation))["wheel"])
    cases = {"dev": root}
    cases.update({k: root/"K"/k for k in ("K1", "K2", "K3")})
    lock = {}
    for key, case in cases.items():
        ref = pin(case/"live"/"primary"/"SEAL.json")
        check(json.loads(check(ref))["observation"])
        lock[key] = dict(plan=bind(case, dest/key, installation), previous=ref)
    put(dest/"RECHECK_LOCK.json", dict(installation=installation, tests=lock,
        sources=[pin(HERE/f) for f in ("qualify.py", "live.py", "controls.py")]))
    output = {}
    for key, item in lock.items():
        wd = dest/key
        answer = subprocess.run([sys.executable, "-IB", str(HERE/"live.py"), item["plan"]["path"],
                                 str(wd/"live")], capture_output=True, cwd=wd, timeout=120)
        put(wd/"EXIT.json", dict(code=answer.returncode, stdout=answer.stdout.decode("utf8", "replace"),
                                stderr=answer.stderr.decode("utf8", "replace")))
        need(answer.returncode == 0, "owner_exit_"+key)
        row = json.loads(answer.stdout)
        closed = json.loads(check(row["closed"]))
        need(closed["returncode"] == 0 and not closed["forced"], "not_closed_"+key)
        obs = row["result"]["observation"]
        prior = json.loads(check(item["previous"]))["observation"]
        need(check(obs) == check(prior), "unexpected_evidence_change_"+key)
        output[key] = dict(status=row["result"]["status"], same_observation_bytes=True,
                           observation=obs, wire=row["wire"], closed=row["closed"])
        print(key, output[key]["status"], "matched", flush=True)
    put(dest/"COMPARISON.json", output)


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
