"""Verify the implementation, source bindings and native-file inventory for 020."""

import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020")
IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
SHA = "90c7ba007a77b3f0950fcdfcfe1b2dcdc00da14d"
PARENT = "0fc457269c0d2fc1667906b598997f69cbe94b71"
PREFIX = "verification/m6_plugin_eye_summary_order_020/"
INVENTORY = "a62e8ce850402689be814e47bd08c99b621bee9e0dbd369b862673d725861895"


def git(*args):
    return subprocess.check_output(["git", "-C", str(IMPL), *args])


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    assert git("rev-parse", SHA+"^").decode().strip() == PARENT
    changed = git("diff", "--name-status", PARENT, SHA).decode().splitlines()
    size = 0
    for line in changed:
        status, name = line.split("\t")
        assert status == "A" and name.startswith(PREFIX)
        data = git("cat-file", "blob", SHA+":"+name)
        assert data == (IMPL/name).read_bytes()
        size += len(data)
    index_path = ROOT/"RAW_INVENTORY.json"
    assert digest(index_path) == INVENTORY
    inventory = json.loads(index_path.read_bytes())
    verified = {}
    for v in inventory["files"]:
        path = (ROOT/v["relative"]).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path == Path(v["path"]).resolve() and path not in verified
        assert path.stat().st_size == v["bytes"] and digest(path) == v["sha256"]
        verified[path] = v["bytes"]
    assert (len(verified), sum(verified.values())) == (inventory["entries"], inventory["file_bytes"])
    plan = json.loads((ROOT/"runtime/FORMAL_PLAN.json").read_bytes())
    pins = {k: plan["006"][k] for k in ("activation", "binding", "entry", "python")}
    for v in pins.values():
        assert Path(v["path"]).stat().st_size == v["bytes"] and digest(Path(v["path"])) == v["sha256"]
    extra = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.resolve() not in verified]
    outcome = {"implementation": SHA, "parent": PARENT, "git_files": len(changed), "git_bytes": size,
               "inventory_sha256": INVENTORY, "raw_files": len(verified), "raw_bytes": sum(verified.values()),
               "outside_inventory": sorted(extra), "runtime_pins_verified": list(pins)}
    (HERE/"DELIVERY.json").write_bytes((json.dumps(outcome, indent=2)+"\n").encode())
    print(json.dumps(outcome))


if __name__ == "__main__":
    main()
