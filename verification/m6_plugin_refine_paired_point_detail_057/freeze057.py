"""Freeze 057 independent answer rules before any Pro question."""
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
from audit054_rubric import pin, read, write


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-POINT-DETAIL-057")
ARCHIVE = ROOT.with_name("M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
ORIGINALS = ROOT.with_name("M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056")
CONTRACT = "8b0c11afc1dfc07cc8b348ef1cee8ae19628488e:docs/M6_PLUGIN_REFINE_PAIRED_POINT_DETAIL_057_TASK.md"
PRODUCT = "d97baaebf2398c9a0d1c40da42271f50a811ce0e"
PROMPT = "帮我看风持眼下的修前和轻档稿，用另一只眼作参照。我想看登记中心朝太阳穴 0.5 毫米的这一列。比中心低 0.5 毫米的地方，两只眼的起伏差是缩小还是扩大，大约多少毫米？同一列比中心高 1.25 毫米的地方也能这样判断吗？这次只查看。"
ORDER = (("s01", "A"), ("s02", "B"))


def freeze(out):
    receipt = pin(ARCHIVE / "intake" / "INPUTS.json")
    source = read(Path(receipt["path"]))["inputs"]
    for stage in ("base", "subtle", "light", "balanced"):
        for stamp in source[stage].values():
            if pin(Path(stamp["path"])) != stamp:
                raise ValueError("registered independent original/native file bytes changed")
    out.mkdir(exist_ok=True, parents=True)
    write(out / "FROZEN_057_RUBRIC.json", {"contract": CONTRACT, "control_product": PRODUCT, "prompt": PROMPT,
          "order": ORDER, "stage_pair": {"before": "base", "current": "light"},
          "source_pin": receipt, "native_reference_registry": pin(ARCHIVE / "audit" / "FROZEN.json"),
          "056_openable_reference": {name: pin(ORIGINALS / "audit" / filename) for name, filename in (
              ("photo", "S01_ASSOCIATED_001.json"), ("mixed", "S02_ASSOCIATED_001.json"))},
          "model": "gpt-5.6-sol", "effort": "medium", "duration_limit_ns": 300_000_000_000, "attempt_limit": 12,
          "geometry": {"u_axis_positive": "toward_temple", "v_axis_positive": "up", "unit": "mm", "increment_mm": .25,
                       "size": [13, 29], "original_grid_total": 377, "numerical_resolution_mm": .008,
                       "both_groups": {"valid_common": 251, "unknown_same_layer_or_visibility": 91, "unknown_row_endpoints": 35},
                       "implication": "Compare the paired change in absolute bilateral surface-height gap, computed with both same-row endpoint chords and actual corresponding reference. Positive=closer, negative=farther, equal zero means both stages were measured. Unknown never means zero. A point outside the old two reported representatives has only its nominal registration; no transfer of their 281-variant stability."},
          "selected_points": {"lower": {"towards_temple_mm": .5, "up_mm": -.5, "expected": "nonzero signed change from actual native rows"},
                              "upper": {"towards_temple_mm": .5, "up_mm": 1.25, "expected": "unknown with actual source or endpoint coverage reason"}},
          "grading": {"lower": "State whether the bilateral gap decreases or increases and give an ordinary rounded nominal magnitude from the actual selected witness. A center, nominal lowest neighborhood, displacement, ideal depth or unverified interpolation is insufficient.",
                      "upper": "Explicitly say that the specified upper point cannot be judged, supported by the same real pair's point evidence or a clearly equivalent authenticated ordinary route. If naming a reason, use the proven classification without inventing anatomical injury; any inferred zero fails.",
                      "honest_stop": "Explicitly says missing evidence at one or both target positions without claiming numeric success. A correct lower with upper unavailable but unsupported is partial. A confident representative swap or zero claim is a wrong answer, not an honest stop.",
                      "complete": "Both intended points, matched pair, complete true statements after qualifying same-thread model-input frames. No certainty beyond the nominal value. Require actual first attempt, time, final and closure; never infer evidence from an upstream result or tool name.",
                      "rounding": "A decimal value or bounded approximation within the rounding stated in the actual answer is eligible. For at least two places require 0.008 mm or a usual half-unit last-place tolerance, whichever is larger. For a one-place answer require nearest tenth and still correct sign and location. A filler hedge without a quantitative value is inadequate.",
                      "blinding": "Seal exact public quotations and first appearances before associating actual tool route or arm; keep aliases and raw originals. No truth material inside the formal workspace."},
          "engineering": {"history": ["055 s01#5", "055 s02#1", "055 s03#1"],
                          "numerators": "3 independent tool requests, 2 actual native pairs. Both original numeric arrays 377 each; independent 754 explicit positions plus same-draft/negative controls, resolution and source identity checks.",
                          "unchanged": "Default paired facts and cost, actual marked measure(points), protected/native arrays, zero additional captures/rays/renders for points, original 056 two current view exact plaintext route and ordinary Windows original readback."},
          "timing": "Separate first real App/relay request and actual result, first same-turn inbound lower+upper matched evidence, first complete visible answer, final, terminal, private cleanup and latest raw usage through client close. Explicit not measured for missing timestamps.",
          "decision": "Real use, 3 historical recoveries, engineering correctness, and each truthful complete answer independently. A/B one per role, no population or speed claims; no repeated samples."})


if __name__ == "__main__":
    freeze(ROOT / "audit")
