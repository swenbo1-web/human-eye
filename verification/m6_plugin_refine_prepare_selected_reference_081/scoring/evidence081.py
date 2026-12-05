"""Evidence adapters for genuine 081 receipts and material-point selections."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_concise_reference_review_080/scoring"))
import wire080 as wire

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081")
ORDER = ("artec_B", "artec_A", "wind_B")
PREPARE = "prepare_reference_trial"
CONTROL_COMMIT = "71983bc4b390789764f0b6cec6998238b7896743"
wire.ROOT = ROOT
pin, read, save = wire.pin, wire.read, wire.save

import audit_app080 as app_basis
from score079 import Study, draft_score


def operation(request):
    return request.get("arguments",{}).get("op") or request.get("name")


def explicit_positions(args):
    if not isinstance(args,dict):
        return None
    for record in (args,args.get("selection"),args.get("point_selection"),args.get("selected_comparison")):
        if isinstance(record,dict) and all(isinstance(record.get(role),dict) and
                {"image_ref","pixel"} <= record[role].keys() for role in ("target","reference")):
            return {role:record[role] for role in ("target","reference")}
    return None


def point_echo(args,reply):
    """Preserve origin evidence even when the request names a server-issued selection."""
    for data in (args,reply,reply.get("selected_point"),reply.get("selected_points"),reply.get("selection")):
        if position := explicit_positions(data):
            return position
    return None


def checked_point(study, args, reply=None):
    pair = point_echo(args,reply or {})
    if pair is None:
        return {"provided_exact_points":False}
    mapped = {}
    for role,item in pair.items():
        ref = item["image_ref"]
        if ref not in study.refs or not isinstance(item["pixel"],list) or len(item["pixel"]) != 2:
            return {"provided_exact_points":True,"source_match":False,"arguments":pair}
        alias, view = study.refs[ref]
        result = study.sample(alias,view,item["pixel"])
        mapped[role] = {"source":alias,"view":view,"input":item,"independent":result}
    current, old = mapped["target"], mapped["reference"]
    lineage = current["source"] == "current" and old["source"] == "historical"
    mate = current["independent"].get("paired",{}).get(old["source"],{}).get("pixels",{}).get(old["view"])
    error = float(np.linalg.norm(np.asarray(mate)-old["input"]["pixel"])) if mate is not None else None
    predicted = current["independent"].get("paired",{}).get(old["source"],{}).get("world")
    earlier_world = old["independent"].get("selected_world")
    separation = (float(np.linalg.norm(np.asarray(predicted)-earlier_world)*study.source[old["source"]].unit_mm)
                  if predicted is not None and earlier_world is not None else None)
    same_face = (current["independent"].get("native_triangle") is not None and
                 current["independent"].get("native_triangle") == old["independent"].get("native_triangle"))
    return {"provided_exact_points":True,"source_match":lineage,"same_native_face":same_face,
            "registered_match_pixel_error":error,"point_separation_mm":separation,"repeat_mm":study.repeat,
            "matches_projected_pixel_within_one_hundredth":error is not None and error <= .01,
            "material_evidence_established":lineage and same_face and separation is not None and study.repeat is not None
                and separation <= study.repeat,
            "points":mapped}


def actions(value, op):
    if isinstance(value,dict):
        params = value.get("arguments")
        if isinstance(params,dict) and params.get("op") == op:
            yield params
        for child in value.values():
            yield from actions(child,op)
    elif isinstance(value,list):
        for child in value:
            yield from actions(child,op)


def request_identity(request):
    return json.dumps((request.get("name"),request.get("arguments")),ensure_ascii=False,sort_keys=True,separators=(",",":"))


def phase_timing(steps):
    """Count genuine per-step measurements without manufacturing an internal duration."""
    rows = []
    work = Counter()
    for step in steps:
        if not isinstance(step,dict):
            continue
        timing = step.get("wall_ns")
        if isinstance(timing,int) and timing >= 0:
            work["measured_phases"] += 1
            work["sum_reported_phase_wall_ns"] += timing
        rows.append({key:step[key] for key in step if key in {"name","stage","wall_ns","status","executed","host_wall_ns","source"}})
    return {"stages":rows,**work}
