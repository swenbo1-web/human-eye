"""Check the 023 delivery and independently replay its paired statistics and witness recurrence."""

import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys


COMMIT = "726ba09589a635ed8fb984d72d4b7ebe8fce6aa2"
BASE = "be7d62f1aa46ab27cd25b059d60badb9bdbc4ff1"


def read(path):
    return json.loads(path.read_bytes())


def references(obj):
    if isinstance(obj, dict):
        if {"path", "bytes", "sha256"} <= obj.keys():
            yield obj
        else:
            for value in obj.values():
                yield from references(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from references(value)


def recurrence(reference):
    original = {tuple(pair) for pair, contact in reference["baseline"] if contact["extra_intersection"]}
    results = []
    for i in range(4):
        current = {tuple(sorted((int(k[0]), tuple(k[1])) for k in contact["pair_native_keys"]))
                   for pair, contact in reference["results"][str(i)]
                   if contact["proper_transverse_crossing"] and tuple(pair) not in original}
        results.append(current)
    first = min(results[0])
    return {"new_proper_pairs_per_sample": [len(rows) for rows in results],
            "proper_pairs_common_to_all_samples": len(set.intersection(*results)),
            "first_sample_smallest_native_pair": first,
            "first_sample_pair_reappears": [first in rows for rows in results]}


def replay_timings(raw, expected_fingerprints):
    modes = ("B", "P", "I")
    trials = raw["route_trials"]
    assert len(trials) == 9
    groups = []
    counts = set()
    for i, order in enumerate(raw["order"]):
        group = trials[i * 3:i * 3 + 3]
        assert [trial["mode"] for trial in group] == order
        assert all(trial["fingerprints"] == expected_fingerprints for trial in group)
        routes = {trial["mode"]: trial for trial in group}
        b, p, inherited = [routes[mode]["accounted_wall_s"] for mode in modes]
        time_p = (b - p) / b
        time_i = (p - inherited) / p
        assert abs(time_p - raw["paired"][i]["P_vs_B_fraction_saving"]) < 1e-14
        assert abs(time_i - raw["paired"][i]["I_vs_P_fraction_saving"]) < 1e-14
        exact = tuple(routes[mode]["exact_predicate_calls"] for mode in modes)
        assert exact[1] == exact[2]
        assert len({r["cache_misses"] for r in routes.values()}) == 1
        counts.add(exact)
        groups.append((time_p, time_i))
    assert len(counts) == 1
    assert abs(median(values[1] for values in groups) - raw["median_I_vs_P_fraction_saving"]) < 1e-14
    return {"exact_calls_B_P_I": next(iter(counts)),
            "median_pct_P_saving_vs_B": 100 * median(values[0] for values in groups),
            "median_pct_I_saving_vs_P": 100 * median(values[1] for values in groups),
            "P_faster_pairs_vs_B": sum(values[0] > 0 for values in groups),
            "I_slower_pairs_vs_P": sum(values[1] < 0 for values in groups)}


def main(delivery):
    root = delivery.parent.parent

    def git(*args):
        return subprocess.check_output(("git", "-C", str(root), *args))

    assert git("rev-parse", f"{COMMIT}^").decode().strip() == BASE
    names = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    assert len(names) == 10
    for name in names:
        assert (root / name).is_relative_to(delivery)
        assert (root / name).read_bytes() == git("cat-file", "blob", f"{COMMIT}:{name}")

    verified = {}

    def verify(ref):
        path = (delivery / ref["path"]).resolve(strict=True)
        identity = (ref["bytes"], ref["sha256"])
        if path not in verified:
            assert path.stat().st_size == identity[0], path
            with path.open("rb") as handle:
                assert hashlib.file_digest(handle, "sha256").hexdigest() == identity[1], path
            verified[path] = identity
        assert verified[path] == identity
        return path

    index = read(delivery / "INDEX.json")
    gate = read(verify(index["parameter"]["correctness"]))
    times = read(verify(index["parameter"]["raw_timings"]))
    frozen = read(verify(index["parameter"]["frozen"]))
    endpoint_gate = read(verify(index["endpoint_result"]))
    assert endpoint_gate["gate"] and endpoint_gate["equivalent"]
    assert gate["all_A_B_P_I_complete_stable_maps_equal"]
    assert frozen["actual_candidate_arrays_frozen_before_any_phase_two_proof"]
    for record in (index, gate, times, frozen, endpoint_gate):
        for ref in references(record):
            verify(ref)

    results = {}
    for pose, desc in gate["workloads"].items():
        timing = read(verify(times["workloads"][pose]))
        receipt = read(verify(desc["receipt"]))
        expected = desc["expected_fingerprints"]
        assert receipt["expected_fingerprints"] == expected
        geometric = read(verify(receipt["reference"]))
        results[pose] = {**replay_timings(timing, expected), **recurrence(geometric), "scope": desc["scope"]}

    print(json.dumps({"commit": COMMIT, "verified_git_blobs": len(names), "verified_files": len(verified),
                      "verified_bytes": sum(n for n, _ in verified.values()), "results": results}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
