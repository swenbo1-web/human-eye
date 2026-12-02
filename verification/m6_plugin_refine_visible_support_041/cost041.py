"""Recompute per-case ordinary transport, native proof and cleanup costs."""
from __future__ import annotations

import argparse
from pathlib import Path

import run041 as run

ROOT=run.ROOT


def body(leaf, name):
    path=leaf/(name+".json")
    return run.read(path)["body"] if path.is_file() else {}


def case_cost(leaf):
    case=run.read(leaf/"CASE.json")
    sampled=run.cost.work(leaf)
    publication=body(leaf,"FULL_PNG")
    normal_review=body(leaf,"ORDINARY_REVIEW")
    draft=body(leaf,"EXPLICIT_PARTIAL_PREVIEW") or body(leaf,"STRICT_CLEAR_PREVIEW")
    detailed=body(leaf,"SAME_DRAFT_FACE_EVIDENCE").get("visible_support")
    before_view=draft.get("visual_before") or {}
    endpoint=draft.get("deformation_visibility") or {}
    reopened=leaf/"cold_scene/CLOSED.json"
    proof=(normal_review.get("checks") or {}).get("contact_and_face_orientation")
    current={"status":case["status"],"case":case["case"],"dose":case["strength"],"scene":case["mode"],
             "owned_window_wall_ns":case["wall_ns"],"ordinary":sampled,
             "geometry_stage":{"expanded_support":detailed,"endpoint_receipt":endpoint},
             "ordinary_contact_check":None if proof is None else {key:proof.get(key) for key in (
                 "status","wall_ns","scope","changed_vertex_count","changed_face_count","contacts","flips")},
             "before_render_receipt":before_view,"official_png_render":publication.get("work"),
             "official_png_encoded_bytes":sum(x.get("bytes",0) for x in publication.get("images",[])),
             "delivery_verification_receipt":(run.pin(leaf/"INDEPENDENT_REOPEN.json")
                                              if (leaf/"INDEPENDENT_REOPEN.json").is_file() else None),
             "fresh_native_reopen":run.read(reopened) if reopened.is_file() else None,
             "owner_shutdown":run.read(leaf/"OWNER_EXIT.json")}
    return current


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    opts=parser.parse_args()
    grouped=ROOT/"engineering/candidate_001"
    cases={}
    for leaf in sorted(grouped.iterdir()):
        if leaf.is_dir() and (leaf/"CASE.json").is_file():
            cases[leaf.name]=case_cost(leaf)
    baseline={}
    for case in run.setup.SAMPLES:
        arm="A" if case in run.CLEAR+run.FOREIGN else "original"
        archived=run.setup.archived_case(case,arm)
        baseline[case]={"arm":arm,"ordinary":run.cost.work(archived),
                        "wall_clock":run.pin(archived/"CASE.json")}
    run.put(opts.output,{"candidate":cases,"case_aligned_prior":baseline,
                         "other_pose_or_animation":False,"formal_model_sessions":0,
                         "cost_scope":"separate owned ordinary case windows, no throughput or speed claim"})
    print("cases",len(cases),"archived",len(baseline))


if __name__=="__main__":
    main()
