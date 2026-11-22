"""Verify V1 receipts and build a compact, auditable evidence index."""
import hashlib
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from experiment_plan import BASE, CONTRACT, CYCLE, HERE, PRIVATE, WORKLOAD_ORDER, fresh, np, read
from input_binding import load_inputs


def pin(path):
    path = Path(path)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(path=path.relative_to(HERE).as_posix(), bytes=path.stat().st_size, sha256=digest)


def check_ref(ref):
    observed = pin(ref["path"])
    if any(observed[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("receipt changed: " + observed["path"])
    return observed


def compact_trial(trial):
    counters = trial["counts"]
    return dict(wall_s=trial["wall_s"], cache_and_refit_wall_s=trial["cache_and_refit_wall_s"],
        traversal_wall_s=trial["traversal_wall_s"], classify_and_assemble_wall_s=trial["classify_and_assemble_wall_s"],
        updated_nodes=[version["refit_updated_nodes"] for version in counters["refit"]["by_version"]],
        counters=counters["totals"], cache=trial["cache"], memory=trial["memory"],
        scheduler=counters.get("scheduler", counters["route"]))


def dirty_overlap(masks):
    rows = len(masks)
    if rows < 2:
        return dict(intersection=None, union=None, jaccard=None)
    both = int(masks.all(axis=0).sum())
    either = int(masks.any(axis=0).sum())
    return dict(intersection=both, union=either, jaccard=both / either if either else None)


def timing_metrics(packet, expected_order):
    rows = packet["per_branch"]
    order = [[row["mode"] for row in rows if row["paired_repeat"] == count]
             for count in range(1, len(expected_order)+1)]
    if order != expected_order or len(packet["paired"]) != len(expected_order):
        raise ValueError("timing order or denominator mismatch")
    routes = {}
    for mode in ("B", "C"):
        selected = [compact_trial(row) for row in rows if row["mode"] == mode]
        fields = ("wall_s", "cache_and_refit_wall_s", "traversal_wall_s", "classify_and_assemble_wall_s")
        # Counts are integer deterministic in every run of a frozen route.
        stable = {key: selected[0][key] for key in ("updated_nodes", "counters", "cache", "scheduler")}
        if any(any(row[key] != expected for key, expected in stable.items()) for row in selected):
            raise ValueError("frozen route work counts changed")
        routes[mode] = dict(stable, median_s={key:statistics.median(row[key] for row in selected) for key in fields})
    return dict(matched_pairs=packet["paired"], median_fraction_saving=packet["median_fraction_saving"],
        routes=routes, shared_prep_s={key:packet[key] for key in ("baseline_complete_wall_s",
            "tree_preparation_wall_s", "marked_shared_preparation_wall_s")},
        baseline_broad_pairs=packet["baseline_broad_pairs"], memory_before_trials=packet["memory_before_trials"],
        scope=packet["scope"])


def main(correct_tag="v1", timing_tag="v1"):
    gate_path = PRIVATE/"correctness"/correct_tag/"GATE.json"
    measured_path = PRIVATE/"timings"/timing_tag/"RECEIPT.json"
    gate, measured = read(gate_path), read(measured_path)
    if not (gate["all_workloads_have_equal_complete_ABC"] and gate["verified_nonzero_spot"]
            and gate["zero_control"] and gate["named_witness_matches_stable"] == 1003):
        raise ValueError("final correctness gate incomplete")
    if tuple(measured["results"]) != WORKLOAD_ORDER:
        raise ValueError("benchmark omitted a frozen workload")
    inputs = load_inputs(verify_sources=True)
    outcomes, counts = {}, {}
    for name, info in gate["workloads"].items():
        ref = info["correctness_receipt"]
        checked = check_ref(ref)
        packet = read(HERE/checked["path"])
        if packet["scope"] != info["scope"]:
            raise ValueError("correctness scope changed")
        if name in inputs["finch"] or name == "spot":
            case = inputs["spot"] if name == "spot" else inputs["finch"][name]
            masks = case["dirty_faces"][1:]
            domains = case["domains"]
        elif name.startswith("single_"):
            masks = inputs["finch"][name[7:]]["dirty_faces"][1:2]
            domains = inputs["finch"][name[7:]]["domains"]
        elif name.startswith("zero_"):
            case = inputs["finch"][name[5:]]
            masks = case["dirty_faces"][:1]
            domains = case["domains"]
        else:
            with np.load(PRIVATE/"synthetic"/(name+".npz"), allow_pickle=False) as data:
                geo = data["vertices"].view(np.uint64)
                changed = np.any(geo[1:] != geo[0], axis=2)
                masks = np.any(changed[:,data["faces"]], axis=2)
            domains = None
        outcomes[name] = dict(info["scope"], receipt=checked, verdict=info["verdict"]["verdict"],
            classified_transitions=[row["counts"] for row in packet["summary"]],
            complete_stable_scope=[row["complete_stable_scope"] for row in packet["summary"]],
            named_witness_matches=info["independent_named_witness_matches"],
            native_dirty_face_counts=masks.sum(axis=1).tolist(), support_overlap=dirty_overlap(masks),
            changed_vertices=packet["original_geometry_changes"], preparation_s=packet["preparation"],
            one_correctness_run={mode:compact_trial(row) for mode,row in packet["costs"].items()},
            archived_domains=domains)
        del packet
    plan = read(PRIVATE/"PLAN.json")
    for name, ref in measured["results"].items():
        checked = check_ref(ref)
        row = read(HERE/checked["path"])
        if check_ref(row["identity_gate"]) != pin(gate_path) or row["scope"] != gate["workloads"][name]["scope"]:
            raise ValueError("timing drifted from prerequired correctness scope")
        counts[name] = dict(receipt=checked, **timing_metrics(row, plan["order"][name]))
    memory = {}
    for mode in ("A","B","C"):
        path = PRIVATE/"timings"/("arm_ram_"+mode)/"arms_up.json"
        row = read(path)
        trial, = row["per_branch"]
        if trial["mode"] != mode or check_ref(row["identity_gate"]) != pin(gate_path):
            raise ValueError("peak memory receipt mismatch")
        memory[mode] = dict(receipt=pin(path), before=row["memory_before_trials"], after=trial["memory"],
            measured_run_s=trial["wall_s"])
    processes = {}
    for path in sorted((PRIVATE/"processes").glob("*/PROCESS.json")):
        row = read(path)
        processes[path.parent.name] = dict(receipt=pin(path), **{k:row[k] for k in ("wall_s","returncode")})
    binding = PRIVATE/"inputs/INPUT_BINDING.json"
    named = PRIVATE/"inputs/NAMED_WITNESS_RECHECK.json"
    prep = {}
    for label, path in (("binding", binding), ("witnesses", named)):
        row = read(path)
        if label == "binding":
            row = row["work"]
        prep[label] = {key:value for key,value in row.items() if key in
            ("wall_s","CPU_s","binding_wall_s","binding_CPU_s","named_pair_count","exact_pair_calls")}
    index = dict(cycle_id=CYCLE, implementation_base=BASE, contract=CONTRACT,
        plan=pin(PRIVATE/"PLAN.json"), frozen_inputs=pin(binding),
        independent_named_witness_receipt=pin(named), executable_freeze=pin(PRIVATE/"EXECUTION_FREEZE.json"),
        correctness_gate=pin(gate_path), timing_receipt=pin(measured_path),
        controls=dict(spot_nonzero_complete=True, zero_change_maps_unchanged=True,
            independently_verified_archived_witness_pairs=gate["named_witness_archive_records"],
            named_pairs_in_common_scope=gate["named_witness_matches_stable"]),
        input_preparation=prep, cold_verification_and_input_read_s=dict(correctness=gate["archive_input_load_wall_s"],
            benchmark=measured["archive_input_load_wall_s"]), process_receipts=processes,
        correctness=outcomes, timing=counts, isolated_arms_up_process_memory=memory)
    print(fresh(HERE/"INDEX.json", index)["sha256"])


if __name__ == "__main__":
    main(*sys.argv[1:])
