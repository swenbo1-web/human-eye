"""Seal the registered execution and final proposal inputs in chronological order."""

import argparse
import ast
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import BLENDER, PYTHON, identity, read, write
from engine import require
import numpy as np

CYCLE = "M6-RENDER-RESPONSE-008"
RUNTIME = ("engine.py", "response_worker.py", "weights.py", "solver.py", "evaluate_response.py",
           "freeze_response.py", "background.py", "blender_common.py", "blender_edit.py",
           "blender_read.py", "blender_render.py", "common.py", "evaluate.py",
           "quality.py", "score.py", "image_inputs.py", "run_measured.py")


def freeze_execution():
    if (HERE / "EXECUTION_FREEZE.json").exists():
        record = read("EXECUTION_FREEZE.json")
        for file in record["files"]:
            require(file)
        print("Execution plan and sources already frozen")
        return
    inputs = read("INPUTS.json")
    plan = read("PLAN.json")
    for value in inputs["initial"].values():
        require(value)
    for rows in inputs["images"].values():
        for row in rows:
            require(row)
    if plan["cycle_id"] != inputs["cycle_id"] or plan["fit_views"] != inputs["view_names"]:
        raise ValueError("registered plan and bound fit views differ")
    actual_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    if actual_head != plan["baseline_commit"]:
        raise ValueError("execution preregistration requires fixed starting commit")
    files, archives = [], []
    for name in RUNTIME:
        path = HERE / name
        ast.parse(path.read_bytes(), filename=name)
        archive = HERE / "private" / "frozen_sources" / name
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(path.read_bytes())
        files.append(identity(path))
        archives.append(identity(archive))
    prior = HERE.parent / "m6_calibration_transfer_007"
    external = (prior / "correspondence.py", prior / "localized_support.py", prior / "image_inputs.py",
                HERE.parent / "m6_shape_train_001/process_runner.py", HERE.parent / "m6_refine_001/quality.py")
    files += [identity(HERE / name) for name in ("CONTRACT.md", "PLAN.json", "INPUTS.json")]
    files += [identity(path) for path in external]
    write("EXECUTION_FREEZE.json", dict(cycle_id=CYCLE, status="preregistered_before_weights_probes_and_solve",
        frozen_epoch=time.time(), starting_commit=actual_head, files=files, archived_execution_sources=archives,
        runtime=dict(blender=identity(BLENDER),python=identity(PYTHON)),
        holdout_and_private_truth_opened=False, model_calls=0, training_calls=0))
    print(dict(runtime_sources=len(archives), total_bindings=len(files)))


def freeze_proposal():
    if (HERE / "PROPOSAL_FREEZE.json").exists():
        result = read("PROPOSAL_FREEZE.json")
        for key in ("payload","initial_packet","weights","solution","plan","inputs","probes","execution_freeze"):
            require(result[key])
        print("Exact proposal freeze already present")
        return
    freeze = read("EXECUTION_FREEZE.json")
    for row in freeze["files"]:
        require(row)
    inputs, solution, weights = read("INPUTS.json"), read("SOLUTION.json"), read("WEIGHTS.json")
    if solution["zero_control"]["status"] != "pass" or solution["holdout_and_private_target_read_by_solver"]:
        raise ValueError("proposal requires target-free solve and zero control")
    payload = require(solution["payload"])
    vector = np.asarray(solution["displacement_world"])
    with np.load(payload, allow_pickle=False) as sparse, np.load(require(weights["fields"]),allow_pickle=False) as field:
        ids = sparse["source_ids"]
        if vector.shape != (3,) or not np.array_equal(sparse["displacements_world"],field["weights"][ids,None]*vector):
            raise ValueError("proposal differs from w-times-one-shared-vector")
    write("PROPOSAL_FREEZE.json", dict(cycle_id=CYCLE,status="proposal_frozen",frozen_epoch=time.time(),
        payload=identity(payload),initial_packet=inputs["initial"]["packet"],weights=weights["fields"],
        displacement_vector_world=vector.tolist(), solution_status=solution["status"], rank=solution["rank"],
        solution=identity(HERE/"SOLUTION.json"),plan=identity(HERE/"PLAN.json"),inputs=identity(HERE/"INPUTS.json"),
        probes=identity(HERE/"PROBES.json"),execution_freeze=identity(HERE/"EXECUTION_FREEZE.json"),
        held_out_mode="No front PNG or private 3D target read by generator or proposal freeze.",
        unit=inputs["unit"],ell=inputs["ell"],actual_submission_points=len(ids)))
    print(dict(submitted_points=len(ids), rank=solution["rank"], vector=vector.tolist()))


def bind_holdout():
    path = HERE / "PROPOSAL_FREEZE.json"
    freeze = read(path)
    if freeze["status"] != "proposal_frozen":
        raise ValueError("holdout requires the final frozen proposal")
    for key in ("payload","initial_packet","weights","solution","plan","inputs","probes","execution_freeze"):
        require(freeze[key])
    if (HERE / "HOLDOUT_BINDING.json").exists():
        existing = read("HOLDOUT_BINDING.json")
        if existing["proposal_freeze"] != identity(path):
            raise ValueError("holdout reads bound to different final proposal")
        for name in ("normal","current"):
            require(existing[name])
        return
    prior = HERE.parent / "m6_calibration_transfer_007"
    old_images = read(prior / "IMAGE_BINDING.json")
    roles = {}
    for role in ("normal","current"):
        row = next(x for x in old_images["images"] if x["role"] == role+"_forearm_front")
        image_path = (prior / row["path"]).resolve()
        roles[role] = dict(row,path=str(image_path))
        require(roles[role])
    write("HOLDOUT_BINDING.json",dict(cycle_id=CYCLE,proposal_freeze=identity(path),bound_epoch=time.time(),
        **roles,scope="First access to held-out PNG bytes, after immutable proposal; final render/evaluation only."))
    print("Holdout identities now available to final evaluation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("execution","proposal","holdout"))
    {"execution":freeze_execution,"proposal":freeze_proposal,"holdout":bind_holdout}[parser.parse_args().action]()
