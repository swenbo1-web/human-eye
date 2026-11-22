"""Verify 022 archive links and recompute the matched timing result from raw receipts."""

import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys


COMMIT = "be7d62f1aa46ab27cd25b059d60badb9bdbc4ff1"
BASE = "f8197111a991da97b94e1275f42a344ca06f0222"
REAL = ("neutral", "arms_up", "reach_forward")


def read(path):
    return json.loads(path.read_bytes())


def references(item):
    if isinstance(item, dict):
        if {"path", "bytes", "sha256"} <= item.keys():
            yield item
        else:
            for value in item.values():
                yield from references(value)
    elif isinstance(item, list):
        for value in item:
            yield from references(value)


def main(delivery):
    root = delivery.parent.parent

    def git(*args):
        return subprocess.check_output(("git", "-C", str(root), *args))

    assert git("rev-parse", COMMIT + "^").decode().strip() == BASE
    names = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    assert len(names) == 11
    for name in names:
        assert (root / name).is_relative_to(delivery)
        assert (root / name).read_bytes() == git("cat-file", "blob", f"{COMMIT}:{name}")

    verified = {}

    def verify(ref):
        path = (delivery / ref["path"]).resolve(strict=True)
        identity = (ref["bytes"], ref["sha256"])
        if path in verified:
            assert verified[path] == identity
        else:
            assert path.stat().st_size == identity[0], path
            with path.open("rb") as handle:
                assert hashlib.file_digest(handle, "sha256").hexdigest() == identity[1], path
            verified[path] = identity
        return path

    index = read(delivery / "INDEX.json")
    freeze = read(verify(index["executable_freeze"]))
    gate = read(verify(index["correctness_gate"]))
    times = read(verify(index["timing_receipt"]))
    witness = read(verify(index["independent_named_witness_receipt"]))
    inputs = read(verify(index["frozen_inputs"]))
    for record in (index, freeze, gate, times, witness, inputs):
        for ref in references(record):
            verify(ref)

    assert len(gate["workloads"]) == 8 and gate["all_workloads_have_equal_complete_ABC"]
    assert gate["verified_nonzero_spot"] and gate["zero_control"]
    assert len(witness["records"]) == witness["named_pair_count"] == 1010
    stable_witnesses = sum(p["in_common_three_way_stable"] for p in witness["records"])
    assert stable_witnesses == gate["named_witness_matches_stable"] == 1003
    for name, result in gate["workloads"].items():
        shape = result["scope"]
        assert result["ABC_complete_known_maps_identical"], name
        assert shape["stable_pair_domain_size"] + shape["outside_unknown_count"] == shape["total_pair_domain_size"]

    timings = {}
    for name, desc in times["results"].items():
        raw = read(verify(desc))
        runs = raw["per_branch"]
        orders = raw["frozen_order"]
        assert len(runs) == 8 and len(orders) == 4
        slower, savings, work = 0, [], []
        traversal = {"B": [], "C": []}
        for order_index, order in enumerate(orders):
            pair = runs[2 * order_index:2 * order_index + 2]
            assert [run["mode"] for run in pair] == order
            by_mode = {r["mode"]: r for r in pair}
            b, c = by_mode["B"], by_mode["C"]
            value = (b["wall_s"] - c["wall_s"]) / b["wall_s"]
            assert abs(value - raw["paired"][order_index]["fraction_saving"]) < 1e-14
            savings.append(value)
            slower += int(value < 0)
            for k, row in zip(("B", "C"), (b, c)):
                traversal[k].append(row["traversal_wall_s"])
            bt, ct = (r["counts"]["totals"] for r in (b, c))
            for metric in ("primitive_box_tests", "broad_pairs"):
                assert bt[metric] == ct[metric], (metric, name)
            work.append(ct["node_box_tests"] + ct["envelope_tests"] - bt["node_box_tests"])
        assert abs(median(savings) - raw["median_fraction_saving"]) < 1e-14
        assert len(set(work)) == 1
        timings[name] = {"paired_C_minus_B_pct": -100 * median(savings), "C_slower_count": slower,
                         "pairs": len(savings), "median_traversal_s": {k: median(v) for k, v in traversal.items()},
                         "extra_node_box_and_envelope_tests_per_C": work[0]}

    print(json.dumps({"commit": COMMIT, "verified_git_blobs": len(names), "verified_files": len(verified),
                      "verified_bytes": sum(n for n, _ in verified.values()),
                      "workload_domains": {k: v["scope"] for k, v in gate["workloads"].items()},
                      "archived_named_pairs": len(witness["records"]), "named_within_stable_scope": stable_witnesses,
                      "real_pose_C_slower_count": sum(timings[k]["C_slower_count"] for k in REAL),
                      "timings": timings}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
