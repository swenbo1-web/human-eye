"""Extract App permissions exclusively from exact finished native save/reopen proofs."""
from argparse import ArgumentParser
from pathlib import Path

from app090 import EDITABLE, checked, need, pin, put, read


def certify(report_path, product_path, output_path):
    result = read(report_path)
    product = pin(product_path)
    need(result["status"] == "completed" and result["arm"] == "B" and result["case"] in EDITABLE and
         result["product"] == product and result["mode"] == "save" and result["source_unchanged"]
         and result["closed"]["process_reaped"] and not result["closed"]["released_port"]["any_listener"],
         "Exact B engineering save owner or source did not close successfully")
    trial = result["trial"]
    physical = trial["actual_524_measurement"]
    review = read(checked(trial["actual_ordinary_review"]))["value"]["checks"]
    independent = trial["independent_native"]
    verify = trial["ordinary_followup"]
    need(trial["meets_effect_and_protection_gate"] is True and physical["axial_gain_mm"] > .021 and
         physical["frozen_unmarked_faces"] == 524 and physical["current_residual_tangent_unchanged"] is True and
         physical["normal_licensed_moved"] == physical["unlicensed_moved"] == 0 and
         not any(physical["hard_protected_moved"].values()) and physical["folds"]["status"] == "passed" and
         review["status"] == review["contact_and_face_orientation"]["status"] == "pass" and
         verify["status"] == "verified" and verify["verification"]["process"]["process_reaped"] and
         independent["keys"]["toggle_restored_exact"] and
         independent["pid"] not in {result["closed"]["pid"], verify["verification"]["process"]["pid"]},
         "Actual exact candidate did not establish the positive effect, safety and two cold results")
    for record in (trial["preparation"], trial["actual_preview"], trial["delivery"],
                   trial["independent_native_process"], trial["original_compound"]):
        checked(record)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return put(output_path, {"specimen": result["case"], "product": product, "native_save_result": pin(report_path),
                             "same_point_preparation": trial["preparation"], "native_saved_copy": trial["delivery"],
                             "native_physical_trial_eligible": True, "actual_axial_rms_gain_mm": physical["axial_gain_mm"]})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for parameter in ("report", "product", "output"):
        cli.add_argument(parameter, type=Path)
    args = cli.parse_args()
    print(certify(args.report, args.product, args.output))
