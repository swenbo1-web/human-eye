"""Recompute the small certificate index from immutable comparison receipts."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import exact_certificate as exact


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--repo-result", type=Path)
    opt = parser.parse_args()
    opt.output.mkdir(parents=True, exist_ok=False)
    root = compare.RAW/"certificate"
    result = dict(schema="m6-pair-parallel-045-independent-certificate-index-v1", status="pass",
                  numerical_pass=True, production_equivalence=False,
                  selected_original_mode="B3_TARGET_MEMO_AXIS",
                  source_commit="4e67b42ff5833451c846a15abd4bd8488e8df019",
                  source_manifest=compare.artifact(compare.RAW/"m3_fixed_source/SOURCE.json"),
                  F_source_sha256=compare.F_SOURCE, product_launches=0, GUI_launches=0,
                  actual_original_calls=0, actual_research_residual_calls=0, independent_proofs=0,
                  controls=compare.artifact(root/"controls_002/RESULT.json"), families={})
    for family in ("G508", "D48"):
        folder = root/family/"attempt_001"
        full = json.loads((folder/"FULL_REFERENCE.json").read_text(encoding="utf-8"))
        research = json.loads((folder/"B3.json").read_text(encoding="utf-8"))
        top = json.loads((folder/"RESULT.json").read_text(encoding="utf-8"))
        if top["status"] != "pass" or not all(r["work_equals_actual_feed"] for r in full["rows"]):
            raise ValueError("original result/work parity failed")
        global_min = exact.key_fraction(full["exact_best_key"])
        for proof in research["audit"]["proofs"]:
            lower, upper, true = [Q(*proof[k]) for k in ("lower_squared", "incumbent_upper_squared", "captured_exact_pair_squared")]
            if not true >= lower > upper >= global_min:
                raise ValueError("true pair >= independent bound > actual upper >= final best failed")
        proof_stages = [s for r in research["rows"] for s in r["proof_stages"]]
        sums = dict(preparation_ns=research["preparation_ns"], proof_ns=research["proof_wall_ns"],
                    actual_residual_solve_ns=research["solver_wall_ns"])
        sums["other_loop_ns"] = research["total_wall_ns"]-sum(sums.values())
        if sums["other_loop_ns"] < 0:
            raise ValueError("nested timing double-count")
        row = dict(feed=top["feed"], raw=[compare.artifact(folder/name) for name in ("RESULT.json","FULL_REFERENCE.json","B3.json")],
            exact_champion_and_ties_equal=research["audit"]["exact_champion_equal"],
            original_pairs=full["measured_pairs"], research_measured=research["measured_pairs"],
            research_strictly_excluded=research["excluded_pairs"], strict_same_coverage_necessary_pairs=full["measured_pairs"],
            all_original_results_and_work_equal_actual_feed=True,
            all_research_residual_results_and_work_equal_actual_feed=all(r.get("work_equals_actual_feed",True) for r in research["rows"]),
            full_pair_coverage_equal=research["audit"]["full_pair_coverage_equal"],
            reference=dict(total_ns=full["total_wall_ns"], actual_solve_ns=full["solver_wall_ns"],
                max_single_pair_ns=max(r["solver_wall_ns"] for r in full["rows"])),
            research=dict(total_ns=research["total_wall_ns"], non_overlapping_costs=sums,
                proof_kinds={kind:sum(r.get("proof",{}).get("proof_kind")==kind for r in research["rows"]) for kind in ("pretree_root_aabb","pretree_root_axis")},
                proof_checks={kind:sum(s["kind"]==kind for s in proof_stages) for kind in ("aabb","axis")},
                proof_reported_work_units=sum(s["result"]["work"].get("preproof_work_units",0) for s in proof_stages),
                target_interval_memo_hits=sum(s["result"]["work"].get("preproof_target_memo_hits",0) for s in proof_stages),
                residuals=[dict(ordinal=r["ordinal"],task_id=r["task_id"],object_id=r["right"]["object_id"],name=r["right"]["name"],
                    solve_ns=r["solver_wall_ns"],native_path=r["measured_result"]["work"].get("solver_path"),
                    work_units=r["measured_result"]["work"].get("work_units"),narrow=r["measured_result"]["work"].get("narrow_phase_pairs"))
                    for r in research["rows"] if r["disposition"]=="measured"]),
            exact_independent_certificate_count=len(research["audit"]["proofs"]),
            all_true_pairs_greater_than_legal_upper_greater_equal_final_best=True,
            qualified_production_comparator=False)
        result["families"][family]=row
        result["actual_original_calls"]+=full["measured_pairs"]
        result["actual_research_residual_calls"]+=research["measured_pairs"]
        result["independent_proofs"]+=len(research["audit"]["proofs"])
    result["limitations"]=[
        "One descriptive full-reference then B3 run per family, in one process; no formal speed gate.",
        "Actual captured cold nearest order and geometry only; scan, warm, local and alternate families not replayed here.",
        "Exact helper copied verbatim, while capture adapter and ordinary F residuals replace the old045 full batch runtime.",
        "Original F per-pair Work is unchanged; extra preproof uses separate045 counters and an offline30s callback, not original live admission/credit settlement.",
        "All54 certificates prove farther than a legal incumbent; none provides the excluded pair's full distance/witness/status.",
        "Original production coverage remains G50811 and D4847; no champion-only result is relabelled as all distances."]
    result["sources"]=[compare.artifact(Path(__file__)),compare.artifact(compare.HERE/"compare.py"),
                        compare.artifact(compare.HERE/"exact_certificate.py"),compare.artifact(compare.HERE/"test_certificate.py")]
    compare.save(opt.output/"RESULT.json",result)
    if opt.repo_result:
        compare.save(opt.repo_result,result)
    print(json.dumps({k:result[k] for k in ("status","actual_original_calls","actual_research_residual_calls","independent_proofs")}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
