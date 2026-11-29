"""Independently verify 018's published Git delta and its private local inventory."""

import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
COMMIT = "856f1c11cb53988786fdf6763abdd174ca0ae24f"
PARENT = "a3a0e94bee6dd532105198c088ea4419791b708c"
PREFIX = "verification/m6_plugin_eye_cause_018/"
INVENTORY_SHA256 = "7beedf2ab860df00657db7b9ddcbe042472d5f0ee03eab57945bd79f90838e48"


def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args])


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    assert git("rev-parse", f"{COMMIT}^").decode().strip() == PARENT
    changes = git("diff", "--name-status", PARENT, COMMIT).decode().splitlines()
    committed_bytes = 0
    for record in changes:
        status, name = record.split("\t")
        assert status == "A" and name.startswith(PREFIX), record
        blob = git("show", f"{COMMIT}:{name}")
        assert (REPO / name).read_bytes() == blob, name
        committed_bytes += len(blob)
    manifest = ROOT / "RAW_INVENTORY.json"
    assert file_hash(manifest) == INVENTORY_SHA256
    index = json.loads(manifest.read_bytes())
    verified = set()
    byte_count = 0
    for item in index["files"]:
        path = (ROOT / item["relative"]).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path == Path(item["path"]).resolve()
        assert path not in verified and path.stat().st_size == item["bytes"], path
        assert file_hash(path) == item["sha256"], path
        verified.add(path)
        byte_count += item["bytes"]
    assert len(verified) == index["entries"] == 8038
    assert byte_count == index["file_bytes"] == 1361329991
    extra = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.resolve() not in verified)
    result = {
        "author_commit": COMMIT, "author_parent": PARENT,
        "committed_files": len(changes), "committed_bytes": committed_bytes,
        "inventory_sha256": INVENTORY_SHA256, "files": len(verified), "bytes": byte_count,
        "outside_inventory_at_review": extra,
    }
    path = Path(__file__).with_name("DELIVERY_CHECK.json")
    path.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
