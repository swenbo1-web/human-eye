"""Score the ordinary repair photos against fixed-source and same-state evidence."""
from collections import Counter
import argparse
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from repair035 import CASES, FREEZE, ROOT, VIEWS, archive, checked, pin, read, rgb, write, need
from appearance035 import score_view


def exact_same_state(cases, leaf, expected):
    outputs={}
    detector=read(checked(cases["receipts"]["geometry_tool_result"]))["result"]["transition_detection"]
    photos=read(checked(cases["receipts"]["view"]))
    captured=read(leaf/"RESULT.json")
    start=perf_counter_ns()
    with np.load(checked(cases["native_original_medium_and_trial"]["accepted"]),allow_pickle=False) as before, \
         np.load(checked(cases["native_original_medium_and_trial"]["preview"]),allow_pickle=False) as after:
        vertices=len(before["evaluated"])
        moved=np.any(before["evaluated"].view(np.uint32)!=after["evaluated"].view(np.uint32),axis=1)
        allowed=np.isin(np.arange(vertices),cases["fixed_scope"])
        protected=np.isin(np.arange(vertices),[v for group in cases["hard_regions"].values() for v in group])
        need(not np.any(moved & (~allowed | protected)) and int(moved.sum())==detector["motion"]["moved_vertices"],
             "Ordinary geometry protection differs from native source")
        for role in VIEWS:
            source_pair=[cases["render_job"]["published"][role+"_"+state] for state in ("before","preview")]
            repeated=[captured["repeats"][label]["views"][role] for label in ("before","after")]
            quality=[archive.compare_png(a,b) for a,b in zip(source_pair,repeated,strict=True)]
            need(all(q["color_encoding_exact"] and p["camera"]==r["camera"]
                     for q,p,r in zip(quality,source_pair,repeated,strict=True)),
                 "Same-state retry has incompatible camera or color encoding")
            p=checked(captured["maps"][role]["map"])
            with np.load(p,allow_pickle=False) as nm:
                a,b=[checked(row["file"]) for row in source_pair]
                ar,br=[checked(row) for row in repeated]
                scored=score_view(a,b,nm,triangles=before["triangles"],moved=moved,writable=allowed,protected=protected,
                                  roi_faces=nm["roi_faces"],roi_mask=nm["roi_mask"],
                                  before_repeat_png=ar,after_repeat_png=br,condition="matched")
            detector_counts=scored["by_attribution"]
            legacy=scored["fixed_outside_replication"]
            compared=expected[role]
            scalar={"full_frame_rgb_delta_counts":scored["full_frame_rgb_delta_counts"]==compared["pixel_counts"],
                    "max_delta":scored["max_rgb_delta"]==compared["max_channel_delta"],
                    "fixed_outside_total":legacy["pixel_count"]==compared["counts"].get(
                         "fixed_face_all_vertices_outside_permitted_stroke",0),
                    "fixed_outside_group":legacy["largest_8_connected_group"]==compared["largest_8_connected_fixed_outside_group"],
                    "hard_face_total":detector_counts["fixed_face_all_vertices_hard_protected"]["full_frame_counts"]["4"]==
                                      compared["counts"].get("fixed_face_all_vertices_hard_protected",0)}
            scored.update(planning_034_replication=scalar, repeat_visual_quality=quality,
                          real_mapped_frame=pin(p),
                          actual_total_native_rays=captured["maps"][role]["actual_total_native_rays"])
            outputs[role]=scored
    keep=("status","center","motion","residual_counts","coordinate_checks","fixed_position_normals","thresholds_mm","binding")
    return {"three_views":outputs,"native_moved_points":int(moved.sum()),"protected_points":int(protected.sum()),
            "original_visual_reply":{"receipt":cases["receipts"]["view"],"wire_cost":photos["clock"],
                      "render_wall_ns":photos["result"]["work"]["wall_ns"],"published_before_or_after":6},
            "visible_geometric_reply":{"receipt":cases["receipts"]["geometry_tool_result"],
                      "points_represented":len(detector["points"]),"body":{k:detector[k] for k in keep if k in detector}},
            "capture_evidence":pin(leaf/"RESULT.json"),
            "independent_score_family_wall_ns":perf_counter_ns()-start}


def comparison(old):
    values=old["slots"]
    return dict(values) if isinstance(values,dict) else {row["slot"]:row for row in values}


def historical_negative(freeze):
    source=freeze["historical_zero_geometry"]
    histories=read(checked(source["audit"]))
    rows=histories["slots"]
    found={}
    for slot, controls in source["slots"].items():
        t0=perf_counter_ns()
        pr=[rgb(checked(controls[k])) for k in ("before","after")]
        delta=np.abs(pr[0].astype(np.int16)-pr[1]).max(axis=2)
        found[slot]={"pngs":controls,"png_repeat_bytes":controls["before"]["sha256"]==controls["after"]["sha256"],
                     "pixels":delta.size,"screening_counts":{str(t):int((delta>=t).sum()) for t in (1,2,4,8)},
                     "self_comparison_counts":dict.fromkeys(("1","2","4","8"),0),
                     "max_delta":int(delta.max()),"any_screened_pixel_at_four":bool((delta>=4).any()),
                     "decoded_and_compared_ns":perf_counter_ns()-t0}
    return {"source":source["audit"],"run":found,"role":"historical_same_geometry_negative",
            "not_used_to_calibrate_other_camera_noise":True}


def execute(capture,out):
    start=perf_counter_ns()
    frozen=read(FREEZE)
    expected=read(checked(frozen["planning_picture_counts"]))
    results={case:exact_same_state(frozen["families"][case],capture/case, expected[case]["views"]) for case in CASES}
    old=historical_negative(frozen)
    checked_screens=all(all(row["planning_034_replication"].values())
                        for case in results.values() for row in case["three_views"].values())
    reminders=[{"family":name,"view":role,"eligible_windows":row["local_rule"]["qualifying_windows"]}
               for name,case in results.items() for role,row in case["three_views"].items()
               if row["local_rule"]["qualifying_windows"]]
    out.mkdir(exist_ok=False,parents=True)
    write(out/"RESULT.json",{"actual_cases":results,"intake":pin(FREEZE),"captures":pin(capture/"RESULT.json"),
                         "screen_counts_reproduced":checked_screens,"accepted_real_034_reminders":reminders,
                         "real_025_negative":old,"model_sessions":0,"total_wall_ns":perf_counter_ns()-start})
    for name,case in results.items():
        for role,row in case["three_views"].items():
            print(name,role,row["status"],row["fixed_outside_replication"]["pixel_count"],
                  row["fixed_outside_replication"]["largest_8_connected_group"],
                  row["scope_and_coverage"]["roi_attributed_native_skin"],row["scope_and_coverage"]["roi_pixels"],
                  row["planning_034_replication"])
    print("Reminders from actual 034:",len(reminders),"legacy readings reproduced:",checked_screens,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path,default=ROOT/"captures/ordinary_001")
    p.add_argument("--output",type=Path,default=ROOT/"scoring/ordinary_001")
    options=p.parse_args()
    execute(options.capture,options.output)
