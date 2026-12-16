"""Read back the text bundle and, optionally, an owner's private inventory.

Run on a trusted checkout. No network, unpickling, Blender or live credentials.
The branch commit authenticates EVIDENCE.json only to the same degree that the
local Git source is trusted. Results are reproducibility checks, not signatures.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import json


HERE = Path(__file__).resolve().parent


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def member(root, name):
    p = Path(name)
    require(p.parts and not p.anchor and ".." not in p.parts and
            p.as_posix() == name and ":" not in name and "\\" not in name, "bad member")
    # Do not follow an unexpected symbolic link, mount point or junction.
    q = root
    for part in p.parts:
        q /= part
        require(not q.is_symlink() and not q.is_junction(), "linked member")
    require(q.resolve(strict=True).is_relative_to(root) and q.is_file(), "bad member")
    return q


def checked(root, entries):
    seen = set()
    size = 0
    for row in entries:
        name = row["file"]
        require(name not in seen, "duplicate entry")
        seen.add(name)
        f = member(root, name)
        require(f.stat().st_size == row["bytes"], "length mismatch: "+name)
        with f.open("rb") as stream:
            h = sha256()
            while chunk := stream.read(1 << 20):
                h.update(chunk)
        require(h.hexdigest() == row["sha256"], "digest mismatch: "+name)
        size += row["bytes"]
    return {"files": len(seen), "bytes": size}


def verify(raw=None):
    index = json.loads(member(HERE, "EVIDENCE.json").read_bytes())
    study = checked(HERE, index["bundle"])
    require(study == index["bundle_total"], "bundle summary")
    result = {"research": study, "raw": None, "triggered_host": False}
    if raw is not None:
        base = raw.resolve(strict=True)
        expected = index["inventory"]
        require(base.is_dir() and base.name == expected["run"], "wrong private directory")
        blob = member(base, "RAW_INVENTORY.json").read_bytes()
        require(sha256(blob).hexdigest() == expected["sha256"], "inventory hash")
        rows = json.loads(blob)
        require(rows["run"] == expected["run"], "mismatched run")
        total = checked(base, rows["files"])
        require(total == expected["total"] == rows["total"], "inventory summary")
        result["raw"] = total
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--raw", type=Path)
    print(json.dumps(verify(cli.parse_args().raw)))
