"""Register and execute one blinded local-reference review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BLENDER, HERE, PYTHON, identity, measure, read
from engine import artifact
from fit import public_model_spec
from localize import LOCALIZER
from pixel_band import build_pixel_band, public_spec as band_spec
from study_io import (ARCHIVED_PUBLIC, BASE, CYCLE, OLD, PRIVATE, SHARED, fresh, prepare,
                      require)
from update_math import public_spec as response_spec

PLANNER = "8c8c14a5b1da7caa04c9694078b3226f8b7710a8"
ARCHIVE_MANIFEST_SHA = "3c522067880e142b4ed4abc2a1674d326f01a390b00b4062d3d563d5f58c1501"
RULES = HERE / "PLAN.json"
ORDER = PRIVATE / "ASSIGNMENT.json"
SOURCE_CODE = (
    "background.py", "blender_common.py", "blender_edit.py", "blender_read.py", "blender_render.py",
    "common.py", "correspondence.py", "engine.py", "fast_png.py", "fit.py", "image_inputs.py", "localize.py",
    "pixel_band.py", "png_neutral.py", "presentation.py", "probe_worker.py", "quality.py",
    "run_route.py", "study.py", "study_io.py",
    "update_math.py",
)
ARCHIVED_REUSE = ("background.py", "blender_common.py", "blender_edit.py", "blender_read.py",
    "blender_render.py", "common.py", "correspondence.py", "engine.py", "fast_png.py", "fit.py", "image_inputs.py",
    "png_neutral.py", "quality.py")


def start_guard():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE).decode().strip()
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=HERE).decode().strip()
    if head != BASE or branch != "codex/m6-model-selection-001":
        raise ValueError("wrong_016_branch_or_base")


def register(timings):
    with measure(timings, "one_time_registration_and_environment_binding"):
        start_guard()
        archive = OLD / "MANIFEST.json"
        archive_identity = identity(archive)
        if archive_identity["sha256"] != ARCHIVE_MANIFEST_SHA:
            raise ValueError("wrong_015_artifact_index")
        original = {item["path"]: item for item in read(archive)["files"]}
        bound = {key: original[rel] for key, rel in ARCHIVED_PUBLIC.items()}
        for name in ARCHIVED_REUSE:
            source = subprocess.check_output(["git", "show",
                BASE + ":verification/m6_constrained_repair_015/" + name], cwd=HERE)
            copied = (HERE / name).read_bytes()
            if copied.replace(b"\r\n", b"\n") != source.replace(b"\r\n", b"\n"):
                raise ValueError("copied_archived_worker_changed_" + name)
        random = secrets.SystemRandom()
        mapping = ["geometry", "response"]
        random.shuffle(mapping)
        order = mapping.copy()
        random.shuffle(order)
        ids = {method: secrets.token_hex(6) for method in mapping}
        assignment = dict(cycle_id=CYCLE, nonce=secrets.token_hex(32),
            presentation=dict(zip(("1", "2"), mapping, strict=True)), execution_order=order, run_ids=ids)
        fresh(ORDER, assignment)
        rules = dict(cycle_id=CYCLE, base_commit=BASE, planning_commit=PLANNER,
            locked_unix=time.time(), source_from_015=archive_identity, public_sources=bound,
            authoring_note="015 public source, damage, cameras and reference views are previously developed hot assets.",
            study_code=[identity(HERE / name) for name in SOURCE_CODE],
            process_monitor=identity(HERE.parent / "m6_shape_train_001/process_runner.py"),
            original_copies=list(ARCHIVED_REUSE), public_locator=LOCALIZER, geometry=public_model_spec(),
            shared_geometry_angle_weight=1.0, update=response_spec(), local_pixel_band=band_spec(),
            assignment_sha256=identity(ORDER)["sha256"], independent_random_display_and_order=True,
            committed_before_binding_study_input=True, public_render_program="015 Blender Workbench, two fixed 640x640 RGB cameras",
            run_exactly_one_geometry_rerun_per_method=True, maximum_new_rendered_frames=16,
            presentation=dict(order=["reference", "before", "1", "2"], local_scale=3),
            environment=dict(platform=platform.platform(), Python=sys.version, python_path=str(PYTHON),
                blender=artifact(BLENDER), numerical_threads=1, Blender_threads=1,
                OS_page_cache="warm asset and sequential shared host; OS cache not flushed or controlled"),
            timing=dict(shared="One source bind and preparation, record study registration separately",
                candidate="before fresh Python process launch through both final neutral frames after actual save and independent reopen",
                packaging_and_technical_checks="nonoverlapping separate measurements"),
            resource_counts=dict(training=0, new_model_sessions=0, paid_API=0, deployments=0))
        fresh(RULES, rules)
    return rules, assignment


def check_registration(rules, assignment):
    if (identity(ORDER)["sha256"] != rules["assignment_sha256"]
            or any(identity(HERE / source["path"]) != source for source in rules["study_code"])
            or assignment["cycle_id"] != CYCLE):
        raise ValueError("frozen_plan_bytes_changed")


def execute_routes(rules, assignment, extra):
    check_registration(rules, assignment)
    results = {}
    shared = artifact(SHARED / "INPUT.json")
    for method in assignment["execution_order"]:
        output = PRIVATE / "runs" / assignment["run_ids"][method]
        with measure(extra, "route_intake_and_handoff"):
            output.mkdir(parents=True, exist_ok=False)
            config = output / "INPUT.json"
            fresh(config, dict(route=method, shared=shared))
        command = [str(PYTHON), "-I", "-B", "-X", "utf8", str(HERE / "run_route.py"), "--config", str(config)]
        with (output / "process.log").open("xb") as log:
            started, wall_epoch = time.perf_counter(), time.time()
            run = subprocess.run(command, cwd=HERE, stdout=log, stderr=subprocess.STDOUT, check=False)
            wall_s = time.perf_counter() - started
        with measure(extra, "route_intake_and_handoff"):
            endpoint = output / "FINAL.json"
            record = dict(command=command, start_epoch=wall_epoch, wall_s=wall_s, returncode=run.returncode,
                          log=artifact(output / "process.log"),
                          endpoint=artifact(endpoint) if endpoint.exists() else None)
            fresh(output / "WALL.json", record)
            results[method] = record
    fresh(PRIVATE / "EXECUTED.json", dict(cycle_id=CYCLE, results=results, extra=extra))
    print(json.dumps(dict(cycle_id=CYCLE, candidate_processes=len(results),
            final_records=sum(result["endpoint"] is not None for result in results.values()))))


def run():
    timings, extra = {}, {}
    rules, assignment = register(extra)
    start = time.perf_counter()
    prepare(rules["public_sources"], timings, build_pixel_band, measure)
    shared_cost = time.perf_counter() - start
    fresh(PRIVATE / "PREPARED.json", dict(cycle_id=CYCLE, shared_wall_s=shared_cost, timings=timings,
        source=artifact(SHARED / "INPUT.json")))
    execute_routes(rules, assignment, extra)


if __name__ == "__main__":
    run()

