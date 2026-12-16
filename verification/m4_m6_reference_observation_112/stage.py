"""Owner-side staging. Only byte-pinned, explicitly assigned paired inputs."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

SIDES = ("current", "historical")
KEYS = ("source", "native", "object_name", "frame", "units_m", "geometry_sha256",
        "appearance_sha256", "rendered_meshes", "skin_material_slots")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(path):
    path = Path(path).resolve(strict=True)
    return dict(path=str(path), bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def verified(record):
    path = Path(record["path"])
    need(pin(path) == record, "registration_mismatch")
    return path


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
    return pin(path)


def stage(root, name, supplied_pair, sha):
    need(re.fullmatch("[A-Za-z0-9_-]{1,32}", name), "case")
    owner = pin(supplied_pair)
    need(owner["sha256"] == sha, "owner_pin")
    src = json.loads(supplied_pair.read_bytes())["cases"]["registered"]["sources"]
    need(set(src) == set(SIDES), "pair_sides")
    vault = root / "private"
    vault.mkdir(parents=True, exist_ok=True)

    def copy(record, suffix):
        original = verified(record)
        need(original.suffix.lower() == suffix, "input_type")
        dest = vault / (record["sha256"] + suffix)
        if not dest.exists():
            with dest.open("xb") as out:
                out.write(original.read_bytes())
            dest.chmod(stat.S_IREAD)
        snap = pin(dest)
        need(snap == dict(record, path=str(dest.resolve())), "copy_bytes")
        return snap

    sources, files = {}, {}
    for side in SIDES:
        s = src[side]
        views = {v: s["views"][v] for v in ("front", "oblique")}
        sources[side] = dict({k: s[k] for k in KEYS}, views=views)
        files[side] = dict(source=copy(s["source"], ".blend"), native=copy(s["native"], ".npz"),
                           views={v: copy(t["file"], ".png") for v, t in views.items()})
    need(owner == pin(supplied_pair), "pair_changed")
    return save(root / name / "INPUT.json", dict(case=name, pair=owner, sources=sources, files=files))


if __name__ == "__main__":
    print(json.dumps(stage(Path(sys.argv[1]).resolve(), sys.argv[2],
                           Path(sys.argv[3]).resolve(), sys.argv[4])))
