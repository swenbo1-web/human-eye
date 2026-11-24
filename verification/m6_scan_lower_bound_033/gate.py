"""Bind the implementation, inputs and offline qualification before timing."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
CYCLE = "M6-SCAN-LOWER-BOUND-033"
PRODUCT = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"


def ref(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    path = Path(path).resolve()
    assert path.is_relative_to(PRIVATE.resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as output:
        json.dump(value, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write("\n")


def passed(doc):
    return str(doc.get("status", "")).lower() in ("pass", "passed") or doc.get("passed") is True


def freeze(output):
    paths = {name: HERE / name for name in ("PROTOCOL.json", "D.patch", "build.py", "driver.py",
                                            "inputs.py", "inputs.json", "runtime_entry.py", "audit_used.py", "proof_profile.py", "packet_preflight.py", "gate.py")}
    shared = {str(path.relative_to(HERE.parent)): path for path in (
        HERE.parent / "m6_bounded_surface_scan_027" / "driver.py",
        HERE.parent / "m6_bvh_entry_qualification_024" / "entry.py",
        HERE.parent / "m6_bvh_witness_projection_029" / "oracle.py",
    )}
    packet = PRIVATE / "PACKET_PREFLIGHT.json"
    assert passed(read(packet)) and read(packet)["input_manifest"] == ref(paths["inputs.json"])
    paths["packet_preflight_receipt"] = packet
    markers = {arm: ref(PRIVATE / "runtime" / arm / "BUILD.json") for arm in "ABD"}
    for arm, marker in markers.items():
        build = read(marker["path"])
        assert (build["arm"], build["baseline_commit"]) == (arm, PRODUCT)
        assert len(build["files"]) == 147
        for row in build["files"]:
            assert ref(row["path"]) == {key: row[key] for key in ("sha256", "path", "bytes")}
        if arm == "D":
            assert ref(paths["D.patch"]) == build["patch"]
    write(output, {"cycle_id": CYCLE, "status": "frozen", "sources": {name: ref(path) for name, path in
                   (paths | shared).items()}, "builds": markers,
                   "C_runtime": "identical B source", "Blender": 0})


def bundle(args):
    frozen = read(args.freeze)
    assert frozen["status"] == "frozen" and frozen["cycle_id"] == CYCLE
    for row in (*frozen["sources"].values(), *frozen["builds"].values()):
        assert ref(row["path"]) == row
    members = {"frozen_replay": ref(args.freeze), "science": ref(args.science),
               "controls": ref(args.controls), "independent_bounds": ref(args.independent)}
    checks = {key: passed(read(value["path"])) for key, value in members.items() if key != "frozen_replay"}
    status = "pass" if all(checks.values()) else "fail"
    value = {"cycle_id": CYCLE, "status": status, "passed": status == "pass",
             "refs": members, "source_freeze": members["frozen_replay"], "source_builds": frozen["builds"], "quality": checks, "Blender": 0}
    write(args.output, value)
    return int(status != "pass")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    source = sub.add_parser("freeze")
    source.add_argument("output", type=Path)
    result = sub.add_parser("bundle")
    result.add_argument("output", type=Path)
    for name in ("freeze", "science", "controls", "independent"):
        result.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "freeze":
        freeze(args.output)
    else:
        raise SystemExit(bundle(args))
