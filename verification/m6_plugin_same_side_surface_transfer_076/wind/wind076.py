"""Pin the author's Wind archive and construct an independent, non-production Blender reference."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_local_profile_037"))
from native037 import BLENDER, _run_blender, load, receipt, write

RUNS=Path("D:/HumanEye/runs")
RAW=RUNS/"M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"/"wind"
OLD=Path("D:/codex data/2026-09-22/fps-blender-models")
W075=RUNS/"M6-PLUGIN-HELD-OUT-SKIN-TARGET-075"/"wind"
PLAN="6c1e8fc9df9e7fa014f7ed76d2a20fd4db6ade8c"


def freeze():
    start=perf_counter_ns()
    RAW.mkdir(parents=True,exist_ok=False)
    bound=load(W075/"FROZEN.json")
    sources={"historical_mesh_original":receipt(OLD/"work/mesh_uv_original.json","71cc3f39784b4e559fe38bedd97005b8e55f98421ef796424eef366e9d39b54b"),
             "directed_v18_lineage":receipt(OLD/"work/eye_symmetry_v18_topology.json","1b133d102ac17ad82c2523bd571ab48f7a5a4e7902c80df73c711253358322aa"),
             "author_v18_model_log":receipt(OLD/"work/模型优化备忘_v18_archive.md"),
             "contemporaneous_display":{name:receipt(OLD/"outputs"/name) for name in
                    ("brow_profile_v17_front.png","brow_profile_v17_side.png","eye_symmetry_v18_front.png",
                     "eye_symmetry_v18_right.png","v21_eye_skin_repair_front.png","v21_eye_skin_repair_side.png")},
             "frames":bound["cases"],"camera":bound["frame_camera"],"baseline_geometry_readback":bound["registration"],
             "landmarks":bound["landmarks"],"075_hv_localization":receipt(W075/"reading_001/before/READINGS.json"),
             "075_native_receipt":receipt(W075/"reading_001/RAY_RECHECK.json")}
    for stage,file in bound["cases"].items():
        if receipt(file["path"])!=file: raise ValueError(f"Archived {stage} changed")
    write(RAW/"FROZEN.json",{"planning":PLAN,"sources":sources,"proof_floor":{
       "verified same side common skin required":True,"maximum_reread_mm":.008,"section_span_mm":7,
       "source_corners_and_eye_rims_are_preserved":True,"chart_compute": "use registered current center, screen right +Y and up +Z; no legacy central truth from V22",
       "primary_anchor": "V18 original outer ring points with direct native lineage, medial and lateral sectors both within same cohort",
       "held_anchor": "every fifth original outer-ring point (starting at fifth), anatomical lower-rim and same-source original outer cheek nodes separately",
       "sensitivity": "fixed ±0.344 mm per axis registration stress, least-squares affine displacement from outer cheek/outer ring, different eligible edge subsets, historical alternative quad diagonal",
       "write_policy": "old lacks face material IDs, topology changed around eye; provenance/visible same skin and shape must pass independently before any prototype can contemplate a write"},
       "own_scripts":{"driver":receipt(__file__),"native":receipt(HERE/"native076.py")},"freeze_wall_ns":perf_counter_ns()-start})


def construct(generation):
    bound=load(RAW/"FROZEN.json")
    output=RAW/generation
    output.mkdir(exist_ok=False)
    sources=bound["sources"]
    _run_blender(BLENDER,{"source":sources["frames"]["before"],"historical":sources["historical_mesh_original"],
       "lineage":sources["directed_v18_lineage"],"registration":sources["baseline_geometry_readback"],"camera":sources["camera"]},
       output,75,worker=HERE/"native076.py",required_result="SOURCES.json")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("freeze","construct"))
    cli.add_argument("--generation",default="construct_001")
    args=cli.parse_args()
    freeze() if args.action=="freeze" else construct(args.generation)
