"""Freeze 009 sources, generation inputs, and the four-case assessment boundary."""

import argparse
import ast
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import BLENDER, PYTHON, read, write
from transfer_binding import CASE_IDS, all_sealed, bound, bound_absolute, case_directory


def sources():
    path = HERE / "SOURCE_FREEZE.json"
    if path.exists():
        for row in read(path)["files"]:
            bound(row)
        return
    plan = read("PLAN.json")
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    if actual != plan["baseline_commit"]:
        raise ValueError("preregistration_requires_fixed_batch_parent")
    regressions = [HERE/name for name in ("ZERO_CAT_PREFLIGHT.json", "ALGORITHM_PREFLIGHT.json")]
    for result in regressions:
        record = read(result)
        if record["status"] != "pass":
            raise ValueError("008_compatibility_regression_is_required_before_new_cases")
    archive = HERE / "private/frozen_sources"
    archive.mkdir(parents=True,exist_ok=True)
    names = ("assets_prepare.py", "blender_build.py", "common.py", "background.py", "blender_common.py",
             "blender_edit.py", "blender_read.py", "blender_render.py", "evaluate.py", "quality.py", "run_measured.py",
             "image_inputs.py", "fast_png.py", "response_worker.py", "engine.py", "weights.py", "solver.py",
             "score.py", "evaluate_transfer.py", "transfer_binding.py", "freeze_transfer.py", "run_case.py")
    files, archives = [], []
    for name in names:
        source = HERE/name
        data = source.read_bytes()
        ast.parse(data,filename=name)
        out = archive/name
        out.write_bytes(data)
        files.append(bound_absolute(source)); archives.append(bound_absolute(out))
    prior = HERE.parent
    common_dependencies = [prior/"m6_calibration_transfer_007"/name for name in ("correspondence.py","localized_support.py","image_inputs.py")]
    common_dependencies += [prior/"m6_refine_001/quality.py",prior/"m6_shape_train_001/process_runner.py",prior/"m6_perception_data_001/data_io.py"]
    pil = Path("C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages/PIL")
    common_dependencies += [pil/name for name in ("__init__.py","Image.py","PngImagePlugin.py","_imaging.cp312-win_amd64.pyd")]
    files += [bound_absolute(HERE/name) for name in ("PLAN.json","CONTRACT.md","PRIOR_REVIEW.md")]
    files += [bound_absolute(path) for path in regressions + common_dependencies]
    write(path,dict(cycle_id=plan["cycle_id"],status="sources_frozen_after_cat_regressions_before_new_preparation",
        start_commit=actual,frozen_epoch=time.time(),files=files,archived=archives,case_ids=list(CASE_IDS),
        runtime=dict(blender=bound_absolute(BLENDER),python=bound_absolute(PYTHON)),new_model_consumers=0))
    print("Common files and cases frozen before new asset preparation")


def inputs():
    path = HERE / "EXECUTION_FREEZE.json"
    if path.exists():
        record = read(path)
        for row in record["cases"]:
            bound(row["inputs"])
        return
    source = read("SOURCE_FREEZE.json")
    for row in source["files"]:
        bound(row)
    rows = []
    for case in CASE_IDS:
        directory = case_directory(case)
        meta = read(HERE/"private/preparation"/case/"PREPARED.json")
        input_path = bound(meta["input_binding"])
        if input_path != directory/"INPUTS.json":
            raise ValueError("case_preparation_paths_disagree")
        inputs_record = read(input_path)
        if inputs_record["case_id"] != case or inputs_record["view_names"] != ["forearm_side","forearm_45"]:
            raise ValueError("case_oblique_binding_invalid")
        for value in inputs_record["initial"].values():
            bound(value)
        for key, views in inputs_record["images"].items():
            if [item["role"] for item in views] != [key+"_forearm_side",key+"_forearm_45"]:
                raise ValueError("heldout_image_or_unexpected_order_in_generation_input")
            for item in views:
                bound(item)
        spec = read(bound(inputs_record["initial"]["spec"]))
        if spec["ell"] != inputs_record["ell"] or spec["max_operation_displacement_m"] != spec["ell"] or spec["max_cumulative_displacement_m"] != spec["ell"]:
            raise ValueError("unexpected_case_relative_scale_or_budget")
        if bound(inputs_record["original"]) != bound(inputs_record["initial"]["blend"]):
            raise ValueError("only_current_asset_is_allowed_as_worker_sentinel")
        rows.append(dict(case_id=case,inputs=meta["input_binding"],preparation=bound_absolute(HERE/"private/preparation"/case/"PREPARED.json"),
            evaluation_binding=meta["evaluation_binding"],ell=inputs_record["ell"],unit=inputs_record["unit"],domains=inputs_record["domains"]))
    write(path,dict(cycle_id=source["cycle_id"],status="all_four_inputs_frozen_before_proposal_generation",frozen_epoch=time.time(),files=source["files"],
        source_freeze=bound_absolute(HERE/"SOURCE_FREEZE.json"),cases=rows,scope="Evaluation identities copied as opaque preparation descriptors. Assessment manifests or holdout bytes are not opened here."))
    print("All four generation inputs frozen")


def proposal(case_id, failure_label):
    directory = case_directory(case_id)
    path = directory/"PROPOSAL_FREEZE.json"
    if path.exists():
        record=read(path)
        if record["status"] == "proposal_frozen":
            bound(record["payload"])
        return
    if (HERE/"ALL_PROPOSALS_FREEZE.json").exists():
        raise ValueError("case_status_already_sealed")
    source = read(directory/"INPUTS.json")
    if failure_label:
        receipt=HERE/"private/measured"/(failure_label+".json")
        attempt=read(receipt)
        if attempt.get("returncode") == 0 or str(directory).casefold() not in str(attempt.get("command")).casefold() and case_id not in str(attempt.get("command")):
            raise ValueError("generation_failure_requires_this_case_failed_attempt")
        write(path,dict(cycle_id=source["cycle_id"],case_id=case_id,status="generation_failed",frozen_epoch=time.time(),failure=bound_absolute(receipt),
            scope="Case remains in contract denominator. No substitute payload or outcome retry after disclosure."))
        return
    from evaluate_transfer import sparse_field
    from evaluate import packet
    solution=read(directory/"SOLUTION.json")
    fields=read(directory/"WEIGHTS.json")["fields"]
    if solution["zero_control"]["status"]!="pass" or solution["holdout_and_private_target_read_by_solver"]:
        raise ValueError("target_free_solve_and_zero_control_required")
    frozen=dict(cycle_id=source["cycle_id"],case_id=case_id,status="proposal_frozen",frozen_epoch=time.time(),
        payload=solution["payload"],weights=fields,initial_packet=source["initial"]["packet"],
        solution=bound_absolute(directory/"SOLUTION.json"),probes=bound_absolute(directory/"PROBES.json"),
        inputs=bound_absolute(directory/"INPUTS.json"),plan=bound_absolute(HERE/"PLAN.json"),
        displacement_vector_world=solution["displacement_world"],rank=solution["rank"],solution_status=solution["status"],
        unit=source["unit"],ell=source["ell"])
    submitted, _, _ = sparse_field(packet(bound(frozen["initial_packet"])), packet(bound(fields)), packet(bound(frozen["payload"])), frozen)
    frozen["actual_submission_points"]=len(submitted)
    write(path,frozen)
    print(dict(case=case_id,status=frozen["solution_status"],rank=frozen["rank"],submitted=len(submitted)))


def seal():
    path=HERE/"ALL_PROPOSALS_FREEZE.json"
    if path.exists():
        all_sealed()
        return
    generation=read("EXECUTION_FREEZE.json")
    planned={row["case_id"]:row for row in read("PLAN.json")["cases"]}
    result=[]
    for meta in generation["cases"]:
        case=meta["case_id"]
        stage=case_directory(case)/"PROPOSAL_FREEZE.json"
        item=read(stage)
        if item["case_id"]!=case or item["status"] not in ("proposal_frozen","generation_failed"):
            raise ValueError("each_fixed_case_requires_a_frozen_outcome")
        if item["status"]=="proposal_frozen":
            for key in ("payload","weights","initial_packet","inputs","probes","solution"):
                bound(item[key])
        result.append(dict(case_id=case,condition=planned[case]["condition"],status=item["status"],proposal=bound_absolute(stage),
            evaluation_binding=meta["evaluation_binding"]))
    write(path,dict(cycle_id=generation["cycle_id"],status="all_cases_frozen",frozen_epoch=time.time(),cases=result,
        scope="All fixed proposal/failure records precede any generation-engine held-out render or independent assessment input opening."))
    all_sealed()
    print("Four-case assessment boundary established")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("sources","inputs","proposal","seal"))
    parser.add_argument("--case")
    parser.add_argument("--failure-label")
    args=parser.parse_args()
    if args.phase=="proposal":
        proposal(args.case,args.failure_label)
    else:
        {"sources":sources,"inputs":inputs,"seal":seal}[args.phase]()
