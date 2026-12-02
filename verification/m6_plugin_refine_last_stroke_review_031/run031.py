"""Freeze 030 source evidence and run the scoped 031 product."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_refine_keep_center_030"))
import run030 as old

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LAST-STROKE-REVIEW-031")
PREVIOUS = old.ROOT
SOURCE = ROOT/"candidate_final/src"
ORIGINAL = ROOT/"original/src"
BASE_SOURCE = ORIGINAL
PRIOR = "78f9765357ebb9ccfbdef5d561d0a1b3117c15cb"
BASELINE = "784c5022045c01bf8bf8f71232b2505a5c08c992"
CONTRACT = ("f5c53f179338a82c06c13604a47dd6e144ec53aa:"
            "docs/M6_PLUGIN_REFINE_LAST_STROKE_REVIEW_031_TASK.md")
SESSION = "local-refine-031"
CASES = old.CASES
BASE, REPAIR, OLD, SERVICE, STD = old.BASE, old.REPAIR, old.OLD, old.SERVICE, old.STD
checked, need, now, pin, put, read = old.checked, old.need, old.now, old.pin, old.put, old.read
INPUTS = ROOT/"intake/INPUTS.json"

PROMPT = (
    "眼下当前选中的中档稿，中心和眼神我满意。请试着补刚才允许的周边。"
    "我已认可同姿态整面参照，下睑缘、对侧眼、原笔触和未获许可的皮肤都要保留。"
    "我想先真正看清最后一笔的变化再决定要不要留。请查看同一稿的局部前后和全脸，"
    "近景仍分辨不清就如实说明，也可以撤回。"
    "请区分量测和目测，说清最后一笔动了哪里、中心还差多少。"
    "若你看后决定保留，请另存可编辑文件，核实其中能单独关掉最后一笔回到刚才的中档，"
    "也说明怎样切换。"
)


def select(arm="B"):
    old.ROOT, old.SOURCE, old.ORIGINAL = ROOT, SOURCE, ORIGINAL
    old.SESSION, old.CONTRACT = SESSION, CONTRACT
    return old.select(arm)


def checkpin(entry):
    path = checked(entry)
    need(pin(path) == entry, "Frozen 030 artifact differs")
    return path


def freeze():
    dest = INPUTS.parent
    dest.mkdir(parents=True, exist_ok=False)
    selected_path = PREVIOUS/"intake/ACCEPTED_BASELINES.json"
    previous_model = PREVIOUS/"scoring/model_selected_001/READBACK.json"
    previous_audit = PREVIOUS/"MODEL_RESULT.json"
    selected, model, audit = (read(p) for p in (selected_path, previous_model, previous_audit))
    view_path = PREVIOUS/"visual_preregister_002/FROZEN.json"
    visual = read(view_path)
    rows = {}
    for name in CASES:
        public = read(PREVIOUS/"intake"/(name+".json"))
        source = model["per_case"][name]
        endpoint = read(checkpin(source["product_receipt"]))["reopen"]["verification"]["readback"]
        approved = selected[name]
        for artifact in (public["asset"], public["registration"], public["visual"], public["measurement"],
                         approved["native"]["arrays"], approved["delivery"], source["delivery"],
                         source["new_native"]["arrays"], visual["cases"][name]["visual"]):
            checkpin(artifact)
        before_png = PREVIOUS/"engineering/candidate_001"/name/"COMPLETE.json"
        near = PREVIOUS/"engineering/candidate_001"/name/"CLOSEUP.json"
        path = dest/(name+".json")
        put(path, {"id":name,"source_public":pin(PREVIOUS/"intake"/(name+".json")),
            "accepted_path":pin(selected_path), "accepted_native":approved["native"],
            "accepted_preview":{key:approved["preview"][key] for key in
                ("base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256")},
            "final_native":source["new_native"],"final_delivery":source["delivery"],
            "final_digests":{key:endpoint[key] for key in
                ("base_geometry_sha256_from_zero_weight","evaluated_geometry_sha256","shape_key_coordinate_sha256")},
            "regional_visual":visual["cases"][name]["visual"],
            "previous_images":{"complete":pin(before_png),**({"closeup":pin(near)} if near.is_file() else {})},
            "previous_model_media":{key:item["file"] for key,item in audit["per_case"][name]["model_received_preview"].items()},
            "expected_scope":{"face":{"remaining":111,"old_brush_remaining":91,"fixed_outer_remaining":20},
                              "richie":{"remaining":3,"old_brush_remaining":3,"fixed_outer_remaining":0}}[name],
            "original_inputs":public["old_original_native"],"normal_readback":public["score_normal_native"],
            "required_views":["complete"] + (["closeup"] if name=="richie" else [])})
        rows[name] = pin(path)
    put(INPUTS,{"contract":CONTRACT,"original_product":BASELINE,"implementation_start":PRIOR,
        "case_order":list(CASES),"cases":rows,"prior_model_consumption":pin(previous_audit),
        "prior_native_assets":pin(previous_model),"prior_visual_definition":pin(view_path),
        "prompt":PROMPT,"model":"gpt-5.6-sol","effort":"medium","model_turn_s":540,
        "business_calls_per_turn":30,"writes_per_scope":2,"minimum_projected_local_motion_px":2,
        "trials":"One natural turn per independently qualified case; staged measured medium and one regional trial.",
        "ordinary_original_physical_controls":pin(PREVIOUS/"ENGINEERING_RESULT_002.json")})


def row(name, *, opt_in=True):
    record = read(checkpin(read(INPUTS)["cases"][name]))
    source = read(checkpin(record["source_public"]))
    selected = record["accepted_preview"]
    return {k:deepcopy(source[k]) for k in ("asset","registration","visual","measurement")} | {
        "id":name,"case":name,"arm":"B","session":SESSION,"goal":"repair_measured",
        "limits":{"strengths":["moderate"],"attempts":2},"prompt":PROMPT,"version":"031",
        "required_views":record["required_views"],"require_regional_visual_review":opt_in,
        "expected":record,"regional_visual":record["regional_visual"],"permission":{
            "permission_id":name+"-periphery","vertices":source["authorized_transition_native_vertices"],
            "extra_total_mm":source["max_extra_total_mm"],
            "selected_geometry_sha256":selected["evaluated_geometry_sha256"],
            "selected_shape_key_coordinate_sha256":selected["shape_key_coordinate_sha256"]}}


def configure(leaf, owner, row, source, support):
    spec = read(old.configure(leaf, owner, row, source, support))
    if row["require_regional_visual_review"]:
        spec["local_refine"]["require_regional_visual_review"] = True
    output = leaf/"LIVE_LAST_STROKE_031.json"
    put(output, spec)
    return output


def product_pin(side):
    return old.product_pin(side)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze","export"))
    parser.add_argument("--arm", choices=("A","B"), default="B")
    parser.add_argument("--commit")
    args=parser.parse_args()
    if args.phase=="freeze":
        freeze()
    else:
        select(args.arm).stage_source(args.commit)
