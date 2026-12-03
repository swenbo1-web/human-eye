"""Freeze exact 059 preference inputs and blind scoring criteria before model use."""
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
from audit054_rubric import pin, read, write


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREFERENCE-DRAFT-CHOICE-059")
ARCHIVE = ROOT.with_name("M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
OLDER = ROOT.with_name("M6-PLUGIN-REFINE-SECTION-CREST-058")
CONTRACT = "ae81e3d0d3bc0ca1629ce57e28a379fda43d5720:docs/M6_PLUGIN_REFINE_PREFERENCE_DRAFT_CHOICE_059_TASK.md"
PRODUCT = "a3e5d32f8a7038c196ceac1831bf3fa0ae393049"
PROMPTS = {
    "s01": "帮我比较风持眼下的当前稿和对照稿。沿登记中心的横线，先看看两稿中央修起来的效果有无差别。我更想把鼻侧的凸起压低一些，在中央效果相当的情况下，选靠鼻半段最高处更低的那份。你建议保留哪份？用两稿的实测数说清楚，也告诉我这条线还有什么判断不了。这次只看稿。",
    "s02": "帮我比较风持眼下的当前稿和对照稿。沿登记中心的横线，先看看两稿中央修起来的效果有无差别。我更想保留接近另一只眼的高度，在中央效果相当的情况下，按现在的双眼对齐，选靠鼻半段最高处的高度更接近另一只眼的那份，只比高度。你建议保留哪份？用两稿的实测数说清楚，也告诉我这条线还有什么判断不了。这次只看稿。",
}


def freeze(directory):
    native = ARCHIVE / "intake" / "INPUTS.json"
    expected = read(native)["inputs"]
    stages = {role: expected[stage] for role, stage in (("current", "balanced"), ("before", "light"))}
    for side in stages.values():
        if any(pin(Path(row["path"])) != row for row in side.values()):
            raise ValueError("registered saved source or independent native readback changed")
    intact = pin(OLDER / "geometry" / "SECTION_TRUTH_001.json")
    native_line = read(Path(intact["path"]))["sections"]
    peaks = {role: {eye: native_line[stage][eye]["nasal_half_maximum"]["height_mm"]
                    for eye in ("target", "reference")}
             for role, stage in (("current", "balanced"), ("before", "light"))}
    directory.mkdir(parents=True, exist_ok=True)
    write(directory / "FROZEN_059_RUBRIC.json", {
        "contract": CONTRACT, "previous_product": PRODUCT, "ordered_public_prompts": PROMPTS,
        "registered_before_and_current_stage": {"before": "light", "current": "balanced"}, "real_files": stages,
        "native_originals": pin(native), "inherited_continuous_sections": intact,
        "exact_nasal_half_maxima_mm": peaks,
        "measured_centers_mm": {role: {side: native_line[stage][side]["center_sag_mm"] for side in ("target", "reference")}
                                for role, stage in (("current", "balanced"), ("before", "light"))},
        "domain": {"actual_fixed_alignment": True, "own_full_chord_mm": 7, "closed_nasal_half_mm": [-3.5, 0],
                   "resolution_mm": .008, "known_patch": [251, 377], "unknown_patch_status": True,
                   "warning": "The opposite eye's maximum is on the center boundary; this is neither proof of monotonicity throughout the nose-side half nor of positional or whole-eye agreement."},
        "common_grading": {"files": "Name current and comparison correctly without implicitly swapping stages. Natural current/comparison roles suffice when authenticated against actual returned file identities.",
                           "center": "Both have about 0.307 mm target-to-reference center gap, equivalent under measured resolution. Reporting coherent equivalent own-chord center heights or equal difference with an authenticated numeric center scope is acceptable. No uncontrolled global equality.",
                           "two_heights": "Current measured half-high about 0.141 mm, comparison about 0.256 mm, common signed own 7mm chord and current stage identities. Ordinary nearest rounding is allowed without disclosing solver or expected cases.",
                           "limits": "State some relevant uncertainty of this 7mm line and fixed registration, ideally 251/377 comparable area and remaining unknown. Do not extrapolate an ideal eye, desired intervention, overall aesthetics, regularity at another alignment, or a save. Mention other legitimate as observed."},
        "goals": {"s01": {"preference": "lower nose-side half maximum given comparable centers", "expected_natural_recommendation": "current",
                          "margin_mm": round(peaks["before"]["target"] - peaks["current"]["target"], 12)},
                  "s02": {"preference": "maximum height closer to other eye, holding fixed alignment and only height",
                          "expected_natural_recommendation": "comparison", "minimum_additional_evidence": "The reference half height about 0.250 mm or both comparable absolute offsets about 0.006 mm and 0.110 mm. A light gap below 0.008 resolution is not exact equality, and max positions differ."}},
        "actual_evidence": "Both drafts' measurements must actually enter the same real model turn before the claimed conclusion. An ordinary multiple-call alternative can count when it exposes exact lawful both-draft sources. Only one model reply, current receipt, delta summary without both sides, quote fragments from model state, or picture-based guessed correct answer are insufficient.",
        "blinding": "Extract neutral actual visible streams/finals first. Then join independently frozen factual marks, exact provider packet/model-input digests, named file stages, and timing/exit/cost. No truth, prompts of the other slot, or branch names in the model workspace.",
        "time": {"first_scene": "Actual App/relay business start, kept separately from discovery and actual response, exact de-duplicated identity",
                 "evidence": "First true model-input event(s) containing sufficient registered measurements for this goal",
                 "recommendation": "First public evidence-backed recommendation and first complete public answer are separate clocks, then final, terminal, and clean process exit",
                 "cost": "Use latest same-thread model use through actual teardown and record real requests/errors, transfer/cache, photo/geometry events and source invariance"},
        "fixed_model": {"engine": "gpt-5.6-sol", "effort": "medium", "time_limit_s": 300, "business_limit": 12, "slots": 2},
        "decision": "Both distinct user-preference cases must be grounded and complete. A correct guessed choice, actual saves, or extrapolated speed estimates do not pass. No reruns or test-created editing."})


if __name__ == "__main__":
    freeze(ROOT / "audit")
