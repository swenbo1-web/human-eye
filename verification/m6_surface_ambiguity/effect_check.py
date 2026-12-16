"""Rebuild the offline note from both original 116 evidence folders.

Use only the new analytic outputs produced by host_lab.py and off_axis.py.
No raw study is passed to an assistant. This driver starts no model or host.
"""
import json
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from host_audit import inspect_slot, load
from host_lab import save
from integer_surface import need
from effect_note import explain
from patch_check import check


def read(directory):
    runs = load(directory/"RUN.json")
    plan = load(directory/"plans"/"LOCK.json")
    return {k: inspect_slot(directory/"slots"/k, plan["jobs"], runs, k)[1]
            for k in plan["order"]}


def run(lab, off, dest):
    before = perf_counter()
    source = read(off)
    prior = read(lab)
    need(len(source) == len(prior) == 7)
    recheck = perf_counter()-before
    record = {}
    first = source["first"]
    for label, a, b in (
            ("interior", first, source["second"]),
            ("reverse", source["second"], first),
            ("distant", first, source["distant"]),
            ("self", first, first),
            ("different_footprint", prior["toward"], prior["milder"]),
            ("unrelated_current", first, prior["away"]),
            *((k, first, source[k]) for k in ("skip","current","wrong_current","stale_scope"))):
        start = perf_counter()
        note, details = explain(a, b)
        elapsed = perf_counter()-start
        encoded = json.dumps(note, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        need(not any(w in encoded.lower() for w in ("path", "sha256", "token", "ticket",
                                                  "session", "origin_xy", "barycentric")))
        need(note["read_only"] is True and note["writes"] == 0 and note["target"] is None and
             not note["edit_authorized"] and not note["trial_authorized"])
        record[label] = dict(note=note, length_bytes=len(encoded), numerical_seconds=elapsed)
        if label in ("interior","reverse"):
            need(note["status"] == "supported_difference" and details is not None)
            need(note["stations_and_projections_equal"] and not note["reference_identity_equal"])
            need(details["role"] == "display_only" and details["face"] == 3782)
        else:
            expected = "equal_local_axial_effect" if label in ("distant","self") else "unknown"
            need(note["status"] == expected and details is None)
    region = check()
    proof = region["tests"][0]
    left = record["interior"]["note"]
    right = record["reverse"]["note"]
    need(left == dict(right, estimated_changes_mm=right["estimated_changes_mm"][::-1]))
    need(left["square_side_px"] == proof["closed_side_px"] and
         left["minimum_separation_mm"] == proof["strict_gap_lower_mm"] and
         left["covered_faces"] == proof["covered_faces"])
    need(not record["distant"]["note"]["reference_identity_equal"])
    need(record["self"]["note"]["reference_identity_equal"])
    need(first[4]["report"]["vertices"] == source["second"][4]["report"]["vertices"])
    need(all(source[k][4]["candidate"]["fraction"] == 1. for k in ("first","second","distant")))
    result = dict(study="offline_post_hoc", measurements_added=0, recheck_seconds=recheck,
                  pairs=record, independent=region)
    verified = save(dest, result)
    print(json.dumps(dict(sha256=verified["sha256"], positive=record["interior"],
                          states={k:v["note"]["status"] for k,v in record.items()}), indent=2))


if __name__ == "__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
