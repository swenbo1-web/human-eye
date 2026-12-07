"""Freeze the independent physical prerequisites before the one formal task."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091").resolve()
CANDIDATE = "aaa07d3dc734b15d62c7b54e36535ebbd838224f"


def read_and_pin(path):
    exact = path.resolve(strict=True)
    if not exact.is_file() or not exact.is_relative_to(ROOT):
        raise ValueError(f"Expected concrete 091 evidence: {path}")
    actual = exact.read_bytes()
    return json.loads(actual), {"path": str(exact), "sha256": sha256(actual).hexdigest(), "bytes": len(actual)}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--ordinary", type=Path, default=ROOT / "ENGINEERING_091.json")
    cli.add_argument("--full-strength", type=Path, required=True)
    cli.add_argument("--cold-render", type=Path, required=True)
    args = cli.parse_args()
    inputs = {"ordinary": args.ordinary, "full_strength": args.full_strength, "cold_render": args.cold_render,
              "main": ROOT / "scoring/main_B_NATIVE_091.json",
              "held_out": ROOT / "scoring/second_B_NATIVE_091.json",
              "main_comparison": ROOT / "scoring/main_A_B_091.json",
              "held_out_comparison": ROOT / "scoring/second_A_B_091.json",
              "fallback": ROOT / "scoring/fallback_A_B_091.json"}
    value, pins = {}, {}
    for key, path in inputs.items():
        value[key], pins[key] = read_and_pin(path)
    attempts = value["ordinary"]
    cold = value["cold_render"]
    pictures = {key: photo for group in cold["role_processes"].values()
                for key, photo in group["actual_pictures"].items()}
    expected_roles = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}
    yes = (attempts["status"] == "ordinary_registered_pair_and_safety_passed"
           and value["full_strength"]["pass"] is True
           and value["fallback"]["same_native_draft"] is True
           and set(pictures) == expected_roles
           and all(p["byte_identical_to_original"] and p["pixel_identical_to_original"]
                   and p["same_source_geometry_and_camera"] for p in pictures.values()))
    for case in ("main", "held_out"):
        actual, compared = value[case], value[case + "_comparison"]
        yes = (yes and actual["product_commit"] == CANDIDATE and actual["passes_effect_gate"]
               and actual["passes_native_protections"] and actual["physical"]["axial_gain_mm"] > .021
               and compared["candidate_scene_trial_gain_over_source_pass"]
               and compared["net_axial_rms_gain_mm"] > 0.)
    state = {"status": "passed" if yes else "failed", "candidate_commit": CANDIDATE,
             "natural_eligible": bool(yes), "maximum_model_questions": int(yes), "receipts": pins}
    with (ROOT / "NATIVE_QUALIFICATION.json").open("x", encoding="utf-8") as out:
        json.dump(state, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(state["status"], flush=True)
    return int(not yes)


if __name__ == "__main__":
    raise SystemExit(main())
