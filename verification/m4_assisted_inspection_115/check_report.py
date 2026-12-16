"""Recount the released cases without Blender, private files or any plugin."""
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import sys
from zipfile import ZipFile


def verify(ok, where):
    if not ok:
        raise ValueError(where)


def read(folder, name):
    return json.loads((folder/name).read_bytes())


def recount(folder):
    package = read(folder, "DELIVERY.json")
    for name in ("RESULT.json", "NUMBERS.json", "PLAN.md", "OPPORTUNITY.json", "M6_NUMERIC_AUDIT.json"):
        verify(sha256((folder/name).read_bytes()).hexdigest() == package["analysis"][name], name)
    numbers = read(folder, "NUMBERS.json")
    score = read(folder, "RESULT.json")
    verify(score["inputs"] == [package[k] for k in ("method", "selection_seal", "center_seal")], "seals")
    verify(set(numbers) == set(score["cases"]) == {f"V{i}" for i in range(1,9)}, "cohort")
    result = {}
    for arm in ("v2", "live"):
        keys = ("primary", "any", "adjacent", "adjacent_distinct", "control_reads", "changes", "measured")
        counts = dict.fromkeys(keys, 0)
        calls = [0,0]
        for name, case in score["cases"].items():
            report, record = numbers[name][arm], case[arm]
            verify(report["schema"] == "m6.surface_numbers.v1" and report["health"] == "unknown"
                   and report["reference"] is report["estimate"] is None
                   and report["geometry_edit_authorized"] is report["trial_authorized"] is False
                   and report["read_only"] is True and report["writes"] == 0, name)
            peak = case["peak_mm"]
            measured = report["current"] is not None
            counts["measured"] += measured
            counts["changes"] += peak != 0
            counts["control_reads"] += peak == 0 and measured
            verify(record["calls"] == [2, 10 if measured else 0] and record["measured"] == measured, name)
            calls = [x+y for x,y in zip(calls, record["calls"], strict=True)]
            if not measured:
                verify(report["status"] == "unknown" and not any(record[key] for key in keys[:4]), name)
                continue
            cur = report["current"]
            rows = cur["stations"]
            verify(len(rows) == 5 and cur["primary_index"] == 2 and report["status"] == "measured"
                   and cur["image_axis"] == "x" and report["chord_is_target"] is False
                   and rows[2]["pixel"] == record["primary_pixel"]
                   and rows[2]["minus_chord_mm"] == record["chord_mm"], name)
            for i, r in enumerate(rows):
                x, y = r["pixel"]
                verify(r["index"] == i and y == rows[2]["pixel"][1]
                       and (i == 0 or x > rows[i-1]["pixel"][0]), name)
                t = (x-rows[0]["pixel"][0]) / (rows[-1]["pixel"][0]-rows[0]["pixel"][0])
                chord = (1-t)*rows[0]["depth_mm"] + t*rows[-1]["depth_mm"]
                verify(isclose(r["minus_chord_mm"], r["depth_mm"]-chord, abs_tol=2.e-9)
                       and isclose(r["offset_mm"], (x-rows[2]["pixel"][0])*cur["mm_per_px"], abs_tol=2.e-9)
                       and 0 <= r["native_gap_mm"] <= cur["match_limit_mm"], name)
            ok = [d*peak > 0 and abs(d) >= abs(peak)/2 and abs(d) > .008 for d in record["signed_delta_mm"]]
            verify(len(ok) == 5 and ok == record["meets"], name)
            pairs = [i for i in range(4) if ok[i] and ok[i+1]]
            subset = [i for i in pairs if rows[i]["triangle"] != rows[i+1]["triangle"]]
            flags = [ok[2], any(ok), bool(pairs), bool(subset)]
            for key, flag in zip(keys[:4], flags, strict=True):
                verify(record[key] == flag, name)
                counts[key] += flag
        counts["calls"] = calls
        verify(all(score["summary"][arm][key] == value for key,value in counts.items()), arm)
        result[arm] = counts
    opportunities = read(folder, "OPPORTUNITY.json")
    eligible = [row["eligible_positions"] for row in opportunities["cases"].values()]
    verify(opportunities["source_sha256"] == package["analysis"]["RESULT.json"]
           and set(opportunities["cases"]) == {n for n,c in score["cases"].items() if c["peak_mm"]}
           and [sum(col) for col in zip(*eligible, strict=True)] == opportunities["opportunities"]
           and [sum(v>0 for v in col) for col in zip(*eligible, strict=True)] == opportunities["upper_bounds"],
           "opportunity")
    refs = read(folder, "M6_NUMERIC_AUDIT.json")
    verify(refs["no_target_estimate"] is None and refs["primary_index"] == 2
           and refs["writes"] == 0 and refs["authorized"] is False, "authority")
    for label, sign in (("toward", 1), ("away", -1)):
        line = refs["different_targets"][label]
        delta = line["estimated_depth_change_mm"]
        initial = line["primary_minus_target_mm"]
        verify(sign*initial > 0 > sign*delta and line["anchor_index"] != refs["primary_index"]
               and isclose(initial+delta, line["remaining_mm"], abs_tol=2.e-9)
               and abs(line["remaining_mm"]) < abs(initial), label)
    return result


def verify_archive(folder, path):
    bundle = read(folder, "DELIVERY.json")["bundle"]
    verify(sha256(path.read_bytes()).hexdigest() == bundle["sha256"], "archive")
    with ZipFile(path) as z:
        data = z.read("KIT.json")
        verify(sha256(data).hexdigest() == bundle["kit_sha256"], "kit")
        meta = json.loads(data)
        verify(meta["source_sha256"] == bundle["source_sha256"] and meta["installed"] == bundle["sources"]
               and meta["files"][meta["wheel"]] == bundle["wheel_sha256"]
               and sorted(z.namelist()) == sorted(["KIT.json", *meta["files"]]), "manifest")
        for name, digest in meta["files"].items():
            verify(sha256(z.read(name)).hexdigest() == digest, name)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    verify(len(sys.argv) in (1,2), "usage: check_report.py [archive.zip]")
    counts = recount(here)
    if len(sys.argv) == 2:
        verify_archive(here, Path(sys.argv[1]))
    print(json.dumps(counts, sort_keys=True))
