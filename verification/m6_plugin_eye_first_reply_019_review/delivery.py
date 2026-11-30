"""Check the actual 019 delivery against the fixed local Git and file identities."""

import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019")
IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "0fc457269c0d2fc1667906b598997f69cbe94b71"
PARENT = "856f1c11cb53988786fdf6763abdd174ca0ae24f"
PREFIX = "verification/m6_plugin_eye_first_reply_019/"
MANIFEST = "ce5b16352e662f4f47f6d7bcbbe9e3fe0ab5c0240f949f82bcedcebbf500b399"


def git(*args):
    return subprocess.check_output(["git", "-C", str(IMPL), *args])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    assert git("rev-parse", COMMIT+"^").decode().strip() == PARENT
    git_bytes = 0
    files = git("diff", "--name-status", PARENT, COMMIT).decode().splitlines()
    for item in files:
        kind, name = item.split("\t")
        assert kind == "A" and name.startswith(PREFIX)
        blob = git("cat-file", "blob", COMMIT + ":" + name)
        assert blob == (IMPL / name).read_bytes(), name
        git_bytes += len(blob)
    raw = ROOT / "RAW_INVENTORY.json"
    assert digest(raw) == MANIFEST
    index = json.loads(raw.read_bytes())
    members, size = set(), 0
    for item in index["files"]:
        path = (ROOT / item["relative"]).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path == Path(item["path"]).resolve()
        assert path not in members and path.stat().st_size == item["bytes"]
        assert digest(path) == item["sha256"], item["relative"]
        members.add(path)
        size += item["bytes"]
    assert (len(members), size) == (index["entries"], index["file_bytes"]) == (8776, 2034857285)
    extra = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.resolve() not in members)
    result = {"commit": COMMIT, "parent": PARENT, "git_files": len(files), "git_bytes": git_bytes,
              "inventory_sha256": MANIFEST, "raw_files": len(members), "raw_bytes": size, "outside_inventory": extra}
    print(json.dumps(result))
    Path(__file__).with_name("DELIVERY.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()
