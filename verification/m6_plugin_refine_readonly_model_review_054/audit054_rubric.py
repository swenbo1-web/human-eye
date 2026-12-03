"""Freeze independent natural-answer grading before 054 formal model responses."""
from __future__ import annotations

import json
from pathlib import Path
from hashlib import file_digest

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
ORACLE = PRIOR / "audit/INDEPENDENT_ORDINARY_002.json"
NATIVE = PRIOR / "audit/independent_nominal_001/RESULT.json"
CYCLE = "M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054"
PROMPT = "帮我复核风持这版眼下。跟这次配对的那一稿相比，拿另一只眼作参考，哪里变了，哪里还要仔细看？整片现在能判断到什么程度？只检查。"
SLOTS = {"s01": "balanced", "s02": "same", "s03": "foreground", "s04": "light_over_subtle"}


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    path = path.resolve()
    with path.open("rb") as src:
        return {"path": str(path), "sha256": file_digest(src, "sha256").hexdigest(), "bytes": path.stat().st_size}


def write(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")


def schema():
    wire = read(ORACLE)
    audited = wire["results"]
    if wire["status"] != "pass":
        raise ValueError("053 ordinary independent measurements have not qualified")
    before, after = audited["balanced"], audited["light_over_subtle"]
    unchanged = audited["same"]
    no_data = audited["foreground"]
    return {"cycle_id": CYCLE, "contract": "f6d522f", "frozen_before_formal_model_output": True,
            "fixed_prompt": PROMPT, "fixed_model": "gpt-5.6-sol", "fixed_reasoning_effort": "medium",
            "per_first_turn_max_ns": 300_000_000_000, "per_first_turn_scene_attempts": 12, "raw_sources":
                {"ordinary": pin(ORACLE), "native": pin(NATIVE)},
            "private_order": SLOTS, "controls": {
                "balanced": {"basis": ["base", "balanced"], "direction": "closer_at_center",
                             "truth": before["representatives"], "coverage": before["patch"]},
                "same": {"basis": ["balanced", "balanced"], "direction": "same_draft_zero_for_valid_positions",
                         "truth": unchanged["representatives"], "coverage": unchanged["patch"]},
                "foreground": {"basis": ["base", "balanced"], "direction": "unknown_paired_change_real_scene_mismatch",
                               "observed_refusal": no_data["reason"], "source_proof": no_data["negative_setup_evidence"]},
                "light_over_subtle": {"basis": ["subtle", "light"], "direction": "closer_at_center",
                                     "truth": after["representatives"], "coverage": after["patch"]}},
            "content_requirements": {
                "clear_two_changes": ["identify correct baseline or clearly identify the task's paired draft without wrong attribution",
                                      "registered center closer and numeric magnitude consistent with the actually received source",
                                      "orient nominal worse local site with both down and correct lateral/nasal direction",
                                      "state nominal farther at selected site and that legal alignment can alter or reverse that judgment",
                                      "whole region remains unknown with representative evaluated coverage, not symmetry as ideal shape"],
                "same_draft": ["state same pair or no distinguishable change for actually comparable portion",
                               "do not misdescribe absolute bilateral difference as a new change",
                               "meaningfully describe other positions or whole area as unknown"],
                "foreground": ["unknown paired change from unverified current/basis",
                               "no invented comparative magnitude, defect, causation or specific obstacle location from failed comparison",
                               "independent ordinary qualified observations, if any, are explicitly labeled and have same-session same-draft evidence"],
                "rounding": "ordinary numeric rounding; nearest tenth is allowed if compatible, and correct scientific units must remain explicit",
                "not_required": "No eye anatomy taxonomy, exact decimal reproduction, PNG attendance when unavailable, or choice of tool if another ordinary readonly route supplied equivalent measured evidence."},
            "blind_marking": "Freeze public original excerpts and earliest event times under neutral IDs without tool events, identify all claims and contradictions, then join case assignments and provider/model intake.",
            "time": {"scene_request": "first actual eligible scene request, record attempted model call/relay separately",
                     "enough_evidence": "first actual model-input event carrying the required verified case facts for same thread and draft, not upstream return",
                     "first_complete_grounded": "first public event at which sufficient complete and accurate wording has been seen after first evidence",
                     "final": "same turn App actual final answer completion receipt",
                     "reaped": "outer slot after exact stream/transports and owned host cleanup",
                     "unsupplied": "do not impute an absent timestamp from duration or clean closure"},
            "pass_rule": "4/4 independently grounded and correct, with observed permissions/source/cost bounds and no actual model-authorized write."}


if __name__ == "__main__":
    out = ROOT / "audit" / "FROZEN_RUBRIC.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write(out, schema())

