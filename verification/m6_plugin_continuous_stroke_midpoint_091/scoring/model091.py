"""Score the sole formal model draft from its closed native Blender file."""
from argparse import ArgumentParser
import json
from pathlib import Path

from score091 import PRIVATE, ROOT, arrays, assert_that, checked, measure, pin, read, save
import natural_cold090 as native


def actual(audit, out):
    native.ROOT=ROOT
    native.evaluate(audit,out)
    scoring=read(out)
    if scoring["status"]!="actual_model_retained_file_cold_reopened":
        return {"native_formal_proof":pin(out),"status":"no_final_saved_file_to_score",'area_gain':'unknown_from_retained_file'}
    root=read(audit)["slots"]["holdout"]
    draft=scoring["actual_preview"]
    matched=[row["reply"] for row in root["ordinary_attempted_preview_protocol"] if row["operation"]=="preview" and
             row["reply"].get("preview_ref")==draft]
    proposal,=matched
    stroke=proposal["surface_estimate"]["continuous_stroke"]
    selected=scoring["model_selected_actual_same_material"]
    assert_that(selected["same_original_material_proven"] and selected["explicit_model_strength"]=="moderate",
                "The model-retained draft is not authenticated at its actual chosen material point")
    endpoint=selected["two_ordinary_native_endpoints"]["current"]["address"]
    before,after,faces=arrays(checked(scoring["native_arrays"]),("zero_mm","world_mm","faces"))
    metrics,_,_=measure(before,after,faces,endpoint)
    safe=scoring["model_direction_independent_score"]
    return {"native_formal_proof":pin(out),"status":scoring["status"],"actual_chosen_folds":stroke,
            "area_gain_passes_strict_gate":metrics["axial_gain_mm"]>.021,"true_native_shape_metrics":metrics,
            "independent_vertex_permission_moves":safe["protected_moves"],"actual_decisions_after_same_draft":root["actual_decisions_after_received_same_draft"],
            "camera_scope_only":"Recompute from the actually persisted geometry and its shipped shape-key off state."}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("formal_audit",type=Path)
    args=cli.parse_args()
    assert_that(args.formal_audit.resolve(strict=True).is_relative_to(ROOT/"consumer"),"Only current formal evidence")
    native_result=PRIVATE/"ACTUAL_MODEL_NATIVE_091.json"
    path=PRIVATE/"ACTUAL_MODEL_EFFECT_091.json"
    save(path,actual(args.formal_audit,native_result))
    print(json.dumps(pin(path)))
