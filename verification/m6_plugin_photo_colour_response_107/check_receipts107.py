"""Compare already-scored camera readbacks with the unmodified service and original files.

This checks identity and accounting only. The pre-declared scores are taken from
the locked independent scorer. Never run it to select a candidate or an input.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent/"fixture"))
from context107 import ROOT, exact, read, rgb, pin


def digest(p):
    return sha256(rgb(exact(p)).tobytes()).hexdigest()


def check_view(photo, entries, rendered, service, view, first_on_holdout):
    evidence=service[view]
    triple=evidence["rgb_sha256"]
    predicted=rendered[view]["original"]
    ordinary=evidence["regions"]["whole"]
    native=predicted["readback"]["whole"]
    assert digest(photo[view])==triple["source"]==digest(predicted["versions"]["off"])
    assert digest(photo["history_"+view])==triple["registered_reference"]
    assert digest(predicted["versions"]["on"])==triple["candidate"]
    # In the unseen run the first dose is bound by its original hash only.
    if not first_on_holdout:
        for role,value in triple.items():
            assert digest(entries[view+"_"+role]) == value
    assert ordinary["changed_pixels"]==native["changed"]
    assert ordinary["max_error_increase_dn"]==native["max_error_growth_dn"]
    assert ordinary["remaining_off_reference"]==native["remaining"]
    assert evidence["regressions_xy"]==[r["pixel_top"] for r in native["all_failures"]]
    if view=="front":
        outside=predicted["readback"]["outside"]
        assert outside["changed"]==evidence["regions"]["outside_box"]["changed_pixels"]
    return dict(source_png=photo[view]["sha256"],historical_png=photo["history_"+view]["sha256"],
                independent_on_png=predicted["versions"]["on"]["sha256"],rgb=triple,
                rgb_unchanged_between_prediction_and_independent_render=True,whole=native,
                direct_outside_if_selected=rendered[view]["base_only"]["readback"].get("outside") if view=="front" else None,
                zero_bounce_outside_if_selected=rendered[view]["zero_bounce"]["readback"].get("outside") if view=="front" else None)


def audit(case,version,locked):
    slot=exact(locked["forecast"]).parent
    service=read(slot/"FORECAST.json")["value"]
    summary=service["surround_reference"]
    first_on_holdout=False
    section=summary["uniform_half"]["initial_views"] if first_on_holdout else summary["views"]
    inputs={r["role"]:r for r in read(slot/"GALLERY.json")["value"]["originals_delivery"]["files"]}
    resulting={r["role"]:r for r in summary["originals_delivery"]["files"]}
    which,=(p for p in (ROOT/"fixture").glob("*/DIAGNOSTIC.json") if
            Path(read(p)["ordinary"]["original"]["path"])==slot/"FORECAST.json"
            and not read(exact(read(p)["backing"]))["reconstruct_full_step"])
    d=read(which)
    m=read(which.parent/"OUTPUT/MEASURED.json")
    assert d["actual_case"]==case and d["native_candidates"]==d["authorized"]==locked["count"]
    assert m["on_off_on_verified"] and m["geometry_keys_and_other_users_unchanged"]
    is_file=m["role"]=="actual_native_cold_open"
    if is_file:
        assert case not in ("lee","holdout")
        assert exact(m["delivery"])==Path(read(slot/"VERIFY.json")["value"]["user_delivery"]["links"]["editable_blend"])
    assert is_file == d["ordinary_save_or_trial_readback"]
    assert bool(service.get("assessment_ref")) == is_file
    assert d["both_views_improved_no_increase"] == is_file
    if not is_file:
        assert read(slot/"RESULT.json")["action_count"]==0 and not (slot/"PREVIEW.json").exists()
    for role,row in section.items():
        count=d["images"][role]["original"]["readback"]["whole"]["regression_counts_rgb"]
        if version=="B":
            assert count==row["regression_counts_rgb"]
        assert len(row["regressions_xy"])==len(d["images"][role]["original"]["readback"]["whole"]["all_failures"])
    assert d["outside_direct_and_zero_bounce_unchanged"]
    photos={v:check_view(inputs,resulting,d["images"],section,v,first_on_holdout) for v in ("front","oblique")}
    edges=read(which.parent/"OUTPUT/GRADIENT.json")["partition"]
    totals=d["neighbour_totals"]
    for k in ("all_edges","before","after","increased","decreased"):
        assert totals[k]==sum(row[k] for row in edges.values())
    seam=read(exact(d["seam_evidence"]))
    cross=[s for e in seam["edges"] if e["assignment_border"] for s in e["samples"]]
    assert len(cross)==5*seam["counts"]["assignment_border"]
    clock=read(slot/"production/004_CLOCK.json")
    scan=service["footprint"].get("dense_scan")
    costs=dict(coverage_test_count=service["footprint"]["candidate_cell_face_tests"],
               photo_init_s=service["photo_estimate"]["estimate_ns"]/1e9,
               propagation_s=service["footprint"]["coherent_support"]["propagation_ns"]/1e9,
               native_visibility_s=scan["native_visibility_ns"]/1e9 if scan else None,
               forecast_wall_s=(clock["received_ns"]-clock["start_ns"])/1e9,
               slot_wall_s=read(slot/"RESULT.json")["wall_ns"]/1e9,
               forecast_group_peak_MiB=read(slot/"FORECAST_MEMORY.json")["sampled_group_peak_bytes"]/1048576)
    costs["scorer_s"]=d["elapsed_s"]
    costs["render_calls"]=summary["renders_completed"] + summary.get("uniform_half",{}).get("initial_renders",0)
    return dict(scored=pin(which),conditions=d["numerical_and_projection_conditions"],locked=locked["forecast"],role=m["role"],images=photos,
                edges=edges,global_edges=totals,costs=costs,material_edges=seam["counts"],
                max_sampled_border_l1=max((s["after_l1"] for s in cross),default=None),
                colour={k:v for k,v in d["atlas"].items() if k!="all_values"})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--record",action="store_true")
    args=parser.parse_args()
    cases=[(k,"B",v) for k,v in read(ROOT/"B_LOCK.json")["outputs"].items()]
    cases.extend(("fresh",arm,v) for arm,v in read(ROOT/"TEST_LOCK.json")["outputs"].items())
    doc={}
    for name,arm,locked in cases:
        record=doc[f"{arm}_{name}"]=audit(name,arm,locked)
        print(name,arm,record["role"],record["conditions"],record["global_edges"]["after"],record["max_sampled_border_l1"])
    target=ROOT/"intake"/"CHECK_RECEIPTS.json"
    if args.record:
        with target.open("x",encoding="utf8") as f:
            json.dump(doc,f,allow_nan=False,indent=2,sort_keys=True)
    if target.exists():
        assert read(target)==doc
        print(pin(target))


if __name__=="__main__":
    main()
