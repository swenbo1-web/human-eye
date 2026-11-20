"""Bind common case paths and guard the held-out evaluation boundary."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read

CASE_IDS = ("horse_damage", "horse_normal", "face_damage", "face_normal")


def case_directory(case_id):
    if case_id not in CASE_IDS:
        raise ValueError("case_not_in_fixed_four_case_contract")
    return HERE / "private/cases" / case_id


def bound(row):
    path = (HERE / row["path"]).resolve()
    actual = identity(path)
    if actual["sha256"] != row["sha256"] or actual["bytes"] != row["bytes"]:
        raise ValueError("bound_artifact_changed_" + str(path))
    return path


def bound_absolute(path):
    path = (HERE / path).resolve()
    return dict(identity(path), path=str(path))


def all_sealed():
    seal = read("ALL_PROPOSALS_FREEZE.json")
    if seal["status"] != "all_cases_frozen" or tuple(row["case_id"] for row in seal["cases"]) != CASE_IDS:
        raise ValueError("all_four_cases_must_be_frozen_in_contract_order")
    for row in seal["cases"]:
        freeze = read(bound(row["proposal"]))
        if freeze["case_id"] != row["case_id"] or freeze["status"] != row["status"] or freeze["frozen_epoch"] > seal["frozen_epoch"]:
            raise ValueError("all_case_freeze_entry_changed")
        if row["status"] == "proposal_frozen":
            for key in ("payload", "weights", "solution", "probes", "initial_packet", "inputs"):
                bound(freeze[key])
        elif row["status"] != "generation_failed":
            raise ValueError("unknown_all_case_seal_status")
    return seal


def postfreeze_binding(case_id):
    seal = all_sealed()
    row = next(entry for entry in seal["cases"] if entry["case_id"] == case_id)
    if row["status"] != "proposal_frozen":
        raise ValueError("frozen_generation_failure_no_valid_final_payload")
    freeze = read(bound(row["proposal"]))
    assessment = read(bound(row["evaluation_binding"]))
    if assessment["case_id"] != case_id:
        raise ValueError("assessment_bound_to_another_case")
    return freeze, assessment
