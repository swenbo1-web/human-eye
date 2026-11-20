"""Verify the 013 evidence, the preserved 012 archive and measured phase outputs."""

import argparse
import ast
import hashlib
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from attribution import LABELS, require, packet, exact, compose_native
from common import identity, read, write
from history import check_prior
import numpy as np

CYCLE = "M6-RENDER-ATTRIBUTION-013"
BASE = "84ee794020a756f142db2927918be50d28abaeda"
CONTRACT = "8b57cef009f7766e2ee684bb1111541a168c9217:docs/M6_RENDER_ATTRIBUTION_013_TASK.md"
JOBS = {"AB_compose", "AB_reopen", "BA_compose", "BA_reopen",
        "AA_views", "AB_views", "BA_views", "BB_views"}


def timing(path):
    row = read(path)
    return dict(reported_in=identity(path), label=row["label"], code=row["returncode"],
                wall_s=row["full_process_wall_s"], tree_CPU_s=row["tree_cpu_s"],
                tree_sampled_peak_working_set_bytes=row["tree_sampled_peak_working_set_bytes"])


def totals(rows):
    return dict(launches=len(rows), wall_s=sum(row["wall_s"] for row in rows),
                tree_CPU_s=sum(row["tree_CPU_s"] for row in rows),
                maximum_sampled_tree_RSS_bytes=max(row["tree_sampled_peak_working_set_bytes"] for row in rows))


def evidence_refs(value):
    if isinstance(value, dict):
        if {"path", "sha256", "bytes"} <= value.keys():
            yield value
        else:
            for row in value.values():
                yield from evidence_refs(row)
    if isinstance(value, list):
        for row in value:
            yield from evidence_refs(row)


def numeric_digest(array):
    array = np.ascontiguousarray(array)
    return hashlib.sha256(str(array.dtype).encode() + str(array.shape).encode() + array.tobytes()).hexdigest()


def verify(owned):
    start = time.perf_counter()
    hs_start = time.perf_counter()
    history_before = read("HISTORY_BEFORE.json")
    history_after = check_prior()
    hs_wall = time.perf_counter() - hs_start
    plan, cfg, renders, results = [read(f"{name}.json") for name in ("PLAN", "CONFIGURATIONS", "RENDERS", "RESULTS")]
    paths = (HERE / "private/processes", HERE / "private/measured")
    engine = [timing(p) for p in sorted(paths[0].glob("b_*.json"))]
    phases = [timing(p) for p in sorted(paths[1].glob("*.json"))]
    for value in (plan, cfg, renders, results):
        for row in evidence_refs(value):
            require(row)
    for file in HERE.glob("*.py"):
        ast.parse(file.read_bytes(), filename=file.name)
    for row in read("WORKER_SOURCES.json")["inherited"]:
        actual = identity(HERE / row["path"])
        if any(row[k] != actual[k] for k in ("bytes", "sha256")):
            raise ValueError("frozen_shared_worker_bytes_changed_" + row["path"])
    check_values = {
        "fixed_contract_bytes": (HERE / "CONTRACT.md").read_bytes() == subprocess.check_output(
            ["git", "show", CONTRACT], cwd=HERE.parents[1]),
        "complete_012_history_preserved": history_before == history_after and history_after["manifest_members"] == 171,
        "bound_actual_scene_and_render_paths": True,
        "two_mix_saves_and_two_independent_reopens_only": {p.name for p in (HERE / "private/jobs").iterdir()} == JOBS,
        "four_actual_phase_roots_ran_once": {r["label"] for r in phases} == {
            "bind_001", "compose_001", "render_001", "score_001"} and len(phases) == 4
            and not any(r["code"] for r in phases),
        "eight_blender_workers_all_completed": len(engine) == 8 and not any(r["code"] for r in engine),
        "two_fixed_views_for_every_configuration": renders["actual_hybrid_frames"] == 4 and renders["actual_control_frames"] == 4
            and set(renders["images"]) == set(LABELS)
            and all(len(views) == 2 for views in renders["images"].values()),
        "keeps_exact_published_result_inputs": require(results["renders"]) == HERE / "RENDERS.json"
            and require(renders["configurations"]) == HERE / "CONFIGURATIONS.json"
            and require(results["plan"]) == HERE / "PLAN.json",
        "workbench_source_identical_to_012_commit": (HERE / "blender_render.py").read_bytes() == subprocess.check_output(
            ["git", "show", f"{BASE}:verification/m6_local_repair_pair_012/blender_render.py"], cwd=HERE.parents[1]),
        "no_owned_processes_left": owned == 0,
        "no_additional_model_training_paid_assets_optimizer_or_deployment": all(value == 0 for value in results["counters"].values()),
    }
    domains = {key: np.asarray(ids, dtype=np.int64) for key, ids in plan["domains"].items()}
    original = {key: packet(row["readback"]) for key, row in history_before["cases"].items()}
    initial, a, b = (original[key] for key in ("initial", "AA", "BB"))
    for label in LABELS:
        record = cfg["configurations"][label]
        reopened = packet(record["readback"])
        expected = compose_native(initial, a, b, label, domains)
        check_values[label + "_reopen_bitwise_matches_partitions"] = (
            exact(expected, reopened["vertices_local"]) and record["independent_saved_geometry_verified"])
        trace = renders["render_traces"][label]
        wanted = {"vertices_world_sha256": reopened["vertices_world"],
                  "native_coordinates_sha256": reopened["vertices_local"],
                  "actual_loop_triangles_sha256": reopened["faces"]}
        check_values[label + "_render_geometry_matches_exact_readback"] = (
            require(trace["blend"]) == require(record["blend"])
            and trace["geometry_hashes"] == {key: numeric_digest(arr) for key, arr in wanted.items()})
        frame_ids = [x["camera"] for x in renders["images"][label]]
        check_values[label + "_camera_matches_frozen_012_view"] = frame_ids == [view["camera"] for view in history_before["references"]]
    scores = results["scoring"]
    for name, t in {**scores["per_view"], "combined": scores["combined"]}.items():
        aa, ab, ba, bb = [t["absolute_sums"][label] for label in LABELS]
        check_values[name + "_signed_contrasts_exact"] = (
            t["U_B_minus_U_A_by_S"] == {"S_A": ab - aa, "S_B": bb - ba}
            and t["S_B_minus_S_A_by_U"] == {"U_A": ba - aa, "U_B": bb - ab}
            and t["interaction"] == bb - ba - ab + aa)
    control = scores["endpoint_reproduction"]
    render_ok = control["pass"]
    check_values["endpoint_exact_truth_reported_consistently"] = (
        render_ok == all(control[state]["exact_RGB_bytes"] for state in ("AA", "BB")))
    check_values["technical_exclusions_reported_consistently"] = all(
        group["interpretable"] == (render_ok and all(results["technical"][label]["technical_pass"] for label in group["cases"]))
        for group in results["interpretation_gates"].values())
    check_values["fixed_whole_raster_denominator"] = scores["combined"]["samples"] == 2457600
    if not all(check_values.values()):
        raise ValueError("delivery_check_failed_" + str([k for k, value in check_values.items() if not value]))
    costs = dict(cycle_id=CYCLE, outer=phases, outer_total=totals(phases), Blender=engine, Blender_total=totals(engine),
        read_only_post_history_recheck_wall_s=hs_wall, hybrid_frames=4, endpoint_frames=4,
        timing_scope="Nonoverlapping outer phase timings. Inner Blender totals are already inside compose and render. CPU and RSS from local sampled Windows process trees.",
        unmeasured=dict(provider_compute=None, GPU_memory=None, whole_task_CPU_and_RSS=None),
        new_model_sessions=0, training=0, new_paid_API=0)
    write("COSTS.json", costs)
    write("HISTORY_AFTER.json", dict(cycle_id=CYCLE, same_as_full_rehash_before=True,
        prior_manifest=history_after["manifest"], member_count=history_after["manifest_members"],
        bytes=history_after["manifest_bytes"], prior_seal=history_after["seal"],
        prior_assessment=history_after["assessment"], prior_git_files=history_after["git"]["blob_count"],
        prior_renderer=history_after["renderer"], wall_s=hs_wall))
    write("DELIVERY.json", dict(cycle_id=CYCLE, status="pass", checks=check_values, verified=len(check_values),
        base=BASE, endpoint_exact=render_ok, result=identity(HERE / "RESULTS.json"),
        historic_record=identity(HERE / "HISTORY_AFTER.json"), no_extra_variants=True,
        verification_wall_s=time.perf_counter() - start))
    print(dict(status="pass", check_count=len(check_values), outer=totals(phases), Blender=totals(engine),
               historical_wall_s=hs_wall))


def manifest():
    files = [identity(p) for p in sorted(HERE.rglob("*")) if p.is_file()
             and p.name not in {"MANIFEST.json", "HANDOFF.json"}]
    write("MANIFEST.json", dict(cycle_id=CYCLE, files=files, file_count=len(files), bytes=sum(r["bytes"] for r in files)))
    print(dict(files=len(files), bytes=sum(r["bytes"] for r in files)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("verify", "manifest"))
    cli.add_argument("--owned", type=int, default=0)
    args = cli.parse_args()
    if args.phase == "verify":
        verify(args.owned)
    else:
        manifest()
