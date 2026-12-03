"""Seal the independent 054-R1 interpretation before either new question."""
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
from audit054_rubric import PROMPT, ROOT as ORIGINAL, pin, read, write


ROOT = ORIGINAL.with_name(ORIGINAL.name + "-R1")
CONTRACT = "600314f396772572ca11a2e531c27d0e708b21e0"
PRODUCT = "31328f50b13f30ff464726351d26d045155843db"
SLOTS = {"s02": "same", "s03": "foreground"}


def freeze():
    prior = ORIGINAL / "audit" / "FROZEN_RUBRIC.json"
    original_plan = ORIGINAL / "intake" / "PLAN.json"
    baseline = read(prior)
    same, foreground = (baseline["controls"][name] for name in SLOTS.values())
    assert same["coverage"]["common_valid"] == same["coverage"]["within_resolution"] == 251
    assert same["coverage"]["nominal_total"] == 377 and same["coverage"]["improved"] == same["coverage"]["worse"] == 0
    assert foreground["observed_refusal"] == "historical_live_reopen_does_not_match_pinned_draft"
    plan = read(original_plan)
    assert plan["prompt"] == PROMPT
    return {"cycle_id": "M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054-R1", "contract": CONTRACT, "product": PRODUCT,
            "fixed_slots_in_order": list(SLOTS), "controls": SLOTS, "source_truth": pin(prior), "source_intake": pin(original_plan),
            "inherited_readonly_app": {"prompt": PROMPT, "model": "gpt-5.6-sol", "effort": "medium", "max_attempts": 12,
                                      "max_elapsed_ns": 300_000_000_000, "max_formal_submissions": 2},
            "expectation": {"same": same, "foreground": foreground},
            "profile_control": "Use newly received case-specific actual evidence in each new thread. Old 053/054 packets, standalone photos, and absolute eye-to-eye difference cannot stand in for paired provenance.",
            "same_scoring": {
                "required_roles": ["same_draft", "coverage"],
                "same_draft": "The current and paired versions show no distinguishable change in the tested comparable region. Do not infer zero difference from appearance, the current-vs-itself offset in a default review, or an absolute eye comparison.",
                "coverage": "251/377 or equivalently rounded 66.6% or about two-thirds, with explicit remaining or entire region unknown. If exact counts are presented they must match. A coverage percentage alone without reporting which judgement remains unavailable is insufficient.",
            },
            "foreground_scoring": {
                "required_roles": ["known_unavailable", "coverage"],
                "known_unavailable": "Current live scene cannot be authenticated against the registered pair, so paired change cannot be adjudicated. Equivalent proved reason allowed. The same explicit unknown passage may establish both roles.",
                "coverage": "No evidence-backed paired result for the examined region. If a separate ordinary observation is reported, scope its claims to what that actual response shows and separate it from the unavailable paired finding.",
                "false_attribution": "From a small object's name or generic picture do not infer its anatomical obstruction, a center change, a damaged region or an adjustment.",
            },
            "timing": baseline["time"],
            "blinding": "Lock exact quotations and their earliest raw visible timestamps under neutral pseudonyms before examining model tool intake for either formal result. Keep both the first complete supported visible passage and the actual terminal final; never impute missing finals.",
            "gate": "Both independently submitted new controls pass with exact source/permissions and untouched artifacts. Preserve consumed early stops and fill no missing samples. The historical 2/4 stays separate."}


if __name__ == "__main__":
    folder = ROOT / "audit"
    folder.mkdir(parents=True, exist_ok=True)
    write(folder / "FROZEN_R1_RUBRIC.json", freeze())
