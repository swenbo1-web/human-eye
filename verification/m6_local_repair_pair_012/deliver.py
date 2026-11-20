"""Verify the 012 evidence graph and index the committed and local artifacts."""

import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write

CYCLE = "M6-LOCAL-REPAIR-PAIR-012"
BASE = "65c214404ac291d603e2da61cfcd8132c5dd54a8"
CONTRACT = "460002775e4bd5f17e63d1a22f4a3cceae663fb9:docs/M6_LOCAL_REPAIR_PAIR_012_TASK.md"
JOBS = {"normal_build", "normal_reopen", "normal_reference_views", "damage_once", "damage_reopen",
        "initial_views", "A_edit", "A_reopen", "A_views", "B_edit", "B_reopen", "B_views"}


def require(value):
    p = (HERE / value["path"]).resolve()
    if not p.is_relative_to(HERE):
        raise ValueError("evidence_outside_current_study")
    current = identity(p)
    if any(value[k] != current[k] for k in ("sha256", "bytes")):
        raise ValueError("changed_study_evidence_" + p.name)
    return p


def references(data):
    if isinstance(data, dict):
        if {"path", "bytes", "sha256"} <= data.keys():
            yield data
        else:
            for value in data.values():
                yield from references(value)
    if isinstance(data, list):
        for value in data:
            yield from references(value)


def timing(p):
    row = read(p)
    return dict(artifact=identity(p), label=row["label"], returncode=row["returncode"],
                wall_s=row["full_process_wall_s"], tree_CPU_s=row["tree_cpu_s"],
                tree_sampled_peak_working_set_bytes=row["tree_sampled_peak_working_set_bytes"])


def aggregate(rows):
    return dict(launches=len(rows), wall_s=sum(row["wall_s"] for row in rows),
                tree_CPU_s=sum(row["tree_CPU_s"] for row in rows),
                tree_sampled_peak_working_set_bytes=max(row["tree_sampled_peak_working_set_bytes"] for row in rows))


def verify(owned):
    started = time.perf_counter()
    plan, frame, prep, payloads, sealed, assessment = (
        read(name) for name in ("PLAN.json", "FRAME_FREEZE.json", "PREPARED.json", "PAYLOADS_FREEZE.json",
                                "SEALED_PAIR.json", "ASSESSMENT.json"))
    jobs = HERE / "private/jobs"
    process = HERE / "private/processes"
    records = [timing(p) for p in sorted(process.glob("b_*.json"))]
    phases = [timing(p) for p in sorted((HERE / "private/measured").glob("*.json"))]
    costs = dict(cycle_id=CYCLE, phases=phases, phase_totals=aggregate(phases), Blender=records,
        Blender_totals=aggregate(records), render_views=8, sparse_writes=3, independent_reopens=4,
        timing_overlap="Blender workers are nested in preparation and pair sealing. Do not add their summed wall/CPU to outer phases.",
        local_acquisition=dict(shell_wall_s=4.2661197, scope="Author zip HTTPS download, file hash and archive listing in one shell. CPU/RSS not instrumented."),
        no_model_sessions=0, no_training=0, no_paid_API=0, no_deployment=0,
        unmeasured={"root_agent_usage": None, "host_GPU_resources": None, "whole_task_CPU_and_RSS": None})
    for doc in (plan, frame, prep, payloads, sealed, assessment, read("private/truth/PREPARATION.json")):
        for ref in references(doc):
            require(ref)
    for p in HERE.glob("*.py"):
        ast.parse(p.read_bytes(), filename=p.name)
    for row in read("WORKER_SOURCES.json")["inherited"]:
        p = (HERE / row["path"]).resolve()
        if identity(p)["sha256"] != row["local_sha256"]:
            raise ValueError("shared_worker_dependency_changed_" + p.name)
    with ZipFile(require(plan["archive"])) as archive:
        preserved_source = archive.read("spot/spot_triangulated.obj") == require(plan["source"]).read_bytes()
    expected = subprocess.check_output(["git", "show", CONTRACT], cwd=HERE.parents[1])
    candidate_jobs = {label: read(jobs / (label + "_edit") / "job.json") for label in ("A", "B")}
    initial = require(sealed["sources"]["initial"]["blend"])
    before = read(jobs / "damage_once" / "job.json")
    private = read(require(sealed["private_truth_descriptor"]))
    pair_jobs_bound = all(Path(item["current_blend"]) == Path(item["source_original"]) == initial
                          and item["allowed_ids_path"] == str(require(sealed["public_packet"]))
                          and item["edit_payload"] == str(require(sealed["candidates"][label]["payload"]))
                          for label, item in candidate_jobs.items())
    checks = dict(
        fixed_contract=(HERE / "CONTRACT.md").read_bytes() == expected,
        timeline=0 < plan["epoch"] < frame["epoch"] < prep["epoch"] < payloads["epoch"] < sealed["epoch"]
            <= assessment["private_truth_opened_epoch"],
        authored_source_stable=preserved_source,
        all_plan_and_result_hashes_stable=True,
        code_and_dependencies_stable=True,
        exactly_one_damaged_write=before["current_blend"] == str(require(private["blend"]))
            and before["output_blend"] == str(initial),
        each_candidate_uses_same_damaged_save_and_only_its_own_payload=pair_jobs_bound,
        all_workers_once_and_successful={p.name for p in jobs.iterdir()} == JOBS and len(records) == len(JOBS)
            and all(row["returncode"] == 0 for row in records),
        expected_outer_runs={row["label"] for row in phases} == {"register_001", "prepare_001", "seal_001", "assess_001"}
            and all(row["returncode"] == 0 for row in phases),
        public_rank_recovers_before_private_score=assessment["image_winner"] == sealed["ranking"]["winner"]
            and assessment["ranking"] == sealed["ranking"],
        complete_fixed_image_denominator=sealed["ranking"]["total_sample_count"] == 2457600
            and sum(len(value) for value in sealed["ranking"]["per_view"].values()) == 6,
        comparable_result_class_consistent=(assessment["usable_pair"] == all(assessment["contrast_checks"].values())
            and (assessment["status"] == "contrast_not_formed") != assessment["usable_pair"]),
        no_owned_process_left=owned == 0,
    )
    if not all(checks.values()):
        raise ValueError("failed_delivery_checks_" + str([k for k, value in checks.items() if not value]))
    write("COSTS.json", costs)
    write("DELIVERY.json", dict(cycle_id=CYCLE, baseline=BASE, status="pass", verified=len(checks), checks=checks,
        stage_classification=assessment["status"], fixed_pair_denominator=1,
        source=plan["source"], plan=identity(HERE / "PLAN.json"), seal=identity(HERE / "SEALED_PAIR.json"),
        assessment=identity(HERE / "ASSESSMENT.json"), local_scope="Private receipts and originals are bound in this worktree.",
        verification_wall_s=time.perf_counter() - started))
    print(dict(status="pass", checks=len(checks), costs=costs["phase_totals"],
               Blender=costs["Blender_totals"], outcome=assessment["status"]))


def manifest():
    paths = [p for p in sorted(HERE.rglob("*"))
             if p.is_file() and p.name not in {"MANIFEST.json", "HANDOFF.json"}]
    files = [identity(p) for p in paths]
    report = (HERE / "REPORT.md").read_text(encoding="utf-8")
    for link in re.findall(r"\]\(([^)\n]+)\)", report):
        if not link.startswith("https://") and link != "MANIFEST.json" and not (HERE / link).is_file():
            raise ValueError("broken_report_link_" + link)
    write("MANIFEST.json", dict(cycle_id=CYCLE, files=files, file_count=len(files), bytes=sum(r["bytes"] for r in files)))
    print(dict(file_count=len(files), bytes=sum(r["bytes"] for r in files)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("verify", "manifest"))
    parser.add_argument("--owned", type=int, default=0)
    args = parser.parse_args()
    if args.phase == "verify":
        verify(args.owned)
    else:
        manifest()
