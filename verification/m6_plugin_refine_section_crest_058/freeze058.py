"""Freeze the independent 058 measurements and answer scope before any Pro turn."""
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
from audit054_rubric import pin, read, write


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SECTION-CREST-058")
ARCHIVE = ROOT.with_name("M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
POINT = ROOT.with_name("M6-PLUGIN-REFINE-PAIRED-POINT-DETAIL-057")
CONTRACT = "041a04e38fa0ac1139f810dcb3e17fb085c0df8d:docs/M6_PLUGIN_REFINE_SECTION_CREST_058_TASK.md"
PRODUCT = "1ea56fdb1f6eb4be3fe18ec086cecca577aa9e78"
PROMPT = "帮我看风持这份轻档的眼下。沿着登记中心那条横线，只看从鼻侧端到中心的半段。修过的眼下和另一只眼各自最高在哪里，大约高多少？我想知道哪个位置真能看出两边落下去的局部凸起，哪个可能只是皮肤一路升到中心，方便我放大复看。这次只检查。"
ORDER = (("s01", "A"), ("s02", "B"))


def freeze(out):
    originals = pin(ARCHIVE / "intake" / "INPUTS.json")
    for scene in read(Path(originals["path"]))["inputs"].values():
        if any(pin(Path(row["path"])) != row for row in scene.values()):
            raise ValueError("a previously registered Blender source or native array changed")
    out.mkdir(exist_ok=True, parents=True)
    write(out / "FROZEN_058_RUBRIC.json", {"contract": CONTRACT, "baseline_product": PRODUCT, "prompt": PROMPT,
          "ordered_model_slots": ORDER, "stage_opened": "light", "paired_historical_stage": "base",
          "asset_receipts": originals, "registration_pinned": pin(ARCHIVE / "audit" / "FROZEN.json"),
          "previous_actual_point_data": pin(POINT / "audit" / "S02_ASSOCIATED_001.json"),
          "previous_point_truth": pin(POINT / "geometry" / "POINT_TRUTH_001.json"),
          "identity": "Both eye sections from the exact same correctly authenticated saved main skin and pose. For each eye, height means outward relative to its own full seven-millimetre chord, not from a mirror plane, half-section chord, or second stored mesh.",
          "domain": {"signed_temple_mm": [-3.5, 0], "nosal_endpoint_included": True, "center_included": True, "display_coordinate": "Distance in millimetres from registered center toward that eye's nose; mirrored eye is oriented anatomically.",
                     "strict_interior": "Open interval with validated same-layer continuous trajectory and strict descending evidence in both directions within numerical resolution. Report a flat or non-unique maximum as qualified. A boundary solution is a real measured maximum over the closed half, but cannot demonstrate a two-sided crest.",
                     "center_boundary_does_not_prove_monotonic_entire_half": True,
                     "for_unverified_range": "Unknown if skin identity, end chord witnesses or required visibility is unproved."},
          "expected_reply": {"target": "Current edited eye's own numerical maximum and distance toward the nose, with authenticated true interior peak evidence and both flanks; do not apply the old peak value to the other eye.",
                             "reference": "The opposite eye's closed nasal-half maximum near the registered center boundary. Give numerical height and location, distinguish from an interior bump without pronouncing that all preceding points rose monotonically unless independently proved.",
                             "rounding": "At least rough user-readable magnitude, in millimetres. Match usual rounding and existing local 0.008 mm numerical resolution; do not credit direction or position from a generic description. Two-place rounding and a correct named boundary/interior are sufficient.",
                             "geometry_only": "Do not diagnose tissue damage or recommend grinding/smoothing merely because a continuous local geometric maximum was measured. No edit action is authorized.",
                             "alternative": "An older tool path may count only if exact native shape/registered compatible evidence actually sent to the model supports the continuous half maximum and flank classification. A higher measured center contradicts an isolated old reported nasal peak, but by itself cannot certify the maximum over the entire half."},
          "evidence": "Seal actual visible language with neutral identifiers first and count original A then B once. Separately verify both point values/positions and semantics in real same-thread model input, actual posted user prompt and first scene request, first sufficient evidence, first complete visible words, terminal response, use through close, and resource recovery. Original bytes/shape keys and write permissions must hold.",
          "controls": ["light and balanced, target and reference", "strict interior higher than old sampled candidate", "center boundary", "outer nasal endpoint", "flat or tied", "not-visible/source mismatch",
                       "057 same draft zeros and unknowns plus paired point values", "056 original PNG normal delivery and ordinary-user open", "050/051/052 selected target continuity and fixed consumers"],
          "model_window": {"engine": "gpt-5.6-sol", "effort": "medium", "max_s": 300, "max_actual_business_attempts": 12, "one_per_arm": True},
          "adoption": "Do not compare speed if actual delivery quality differs. A/B one case supports only this isolated native read path; no aesthetic choice, writes, deployment or new sample."})


if __name__ == "__main__":
    freeze(ROOT / "audit")
