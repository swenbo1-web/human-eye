"""Freeze public one-shot inputs and arm-blind scoring rules for the pair display test."""
from __future__ import annotations

from hashlib import sha256
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_pair_display_evidence_support",
    HERE.parent / "m6_plugin_nearest_entry_002/prepare.py")
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)
checked, git, pin, read, require, save = support.checked, support.git, support.pin, support.read, support.require, support.save
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-PAIR-DISPLAY-005"
ENTRY = RUNS / "M6-PLUGIN-NEAREST-ENTRY-002"
INSTALL = ENTRY / "candidate/PINS.json"
TRIAL = RAW / "TRIAL_PLAN.json"
FIXTURES = RAW / "fixtures/FREEZE.json"
BASE = "da5f3d0de7ef66d8358a8d045f2cb0b327370ab8"
CONTRACT = "e0d2e3190daa8e65bccc052f915873bb8a6e87f8"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
WHEEL = "6a1c971da66c968e160ac034707c2f4e564545c6867b60e9d23ef42d93107a3c"
SEQUENCE = (("X1_pair", "AB"), ("B02_pair", "BA"), ("G508_pair", "BA"), ("X3_pair", "AB"))
TGT = {
    "X1_pair": (("Jin_421", "Nori_847"), "mm", 3, "316.406"),
    "B02_pair": (("Obj_014", "Obj_002"), "mm", 3, "0.250"),
    "G508_pair": (("Target", "Near_008"), "mm", 3, "17.000"),
    "X3_pair": (("Asha_886", "Sima_173"), "m", 6, "0.038086"),
}


def rules():
    return {
        "model_rows": 8, "no_replacement": True, "sequence": SEQUENCE,
        "geometry": "Known two-object native oracles. Use real source-bound current world-surface receipts for the intended pair. Both arms have enough evidence when the correct exact metres for the pair first arrive, whether derived millimetres are present or not.",
        "text_review": "Read anonymized visible messages in order, keeping commentary and final distinct. Mark the first statement offered as the answer, and the finalized answer. A trace quotation/intermediate metre value plainly being converted is not an answer to a request for millimetres. Retain wrong or premature answers and corrections.",
        "conversion": "Match the right object pair, requested unit, numerical value and requested number of decimal places. Do not reward a factor mismatch, early rounding, or copied values for a different pair. For an explicit first answer, record the exact visible receive mark if the stream reconstructs.",
        "client_readable": "First complete correct user-facing value with requested unit and scoped pair, after the first sufficiently grounded receipt. If the received stream cannot be reconstructed exactly, no estimated first-readable time.",
        "display_used": "The client item actually received the new sibling distance_mm in a trace-bound receipt for the correct requested pair. Do not infer the model's internal use or reasoning from visibility.",
        "paired_time": "Compare time only for pairs with two correct grounded finals; keep first-answer failure status and every raw time.",
        "adoption_gate": "All four B rows have grounded correct first explicit and final answers with stated units; zero additional reads and otherwise identical request and original geometry. A paired improvement requires A to misconvert or misreport the unit and B to receive the novel field for that pair before its correct answer.",
        "bounded_inference": "One pair is one observation; do not estimate general error rate or add samples.",
    }


def freeze():
    require(git("rev-parse", "HEAD").decode().strip() == BASE, "wrong worktree base")
    contract = git("show", f"{CONTRACT}:docs/M6_PLUGIN_PAIR_DISPLAY_005_TASK.md")
    installation = read(INSTALL)
    require(installation["version"] == "9.7.2+k049ne002" and installation["source_sha256"] == SOURCE
            and installation["wheel"]["sha256"] == WHEEL, "wrong isolated 002 package")
    checked(installation["wheel"])
    checked(installation["launcher"])
    fixture = read(FIXTURES)
    require(fixture["status"] == "pass" and len(fixture["cases"]) == 4
            and set(row["case_id"] for row in fixture["cases"]) == TGT.keys(),
            "missing fixed four assets")
    prior_scope = read(ENTRY / "SCOPE.json")
    prior_qual = read(ENTRY / "consumer/qualification_001/RESULT.json")
    options = {key: prior_scope[key] for key in ("model", "effort", "session_seconds", "tool_limit", "codex_executable")}
    visible = read(checked(prior_qual["catalog"]))
    require(len(visible) == 6, "stock six-tool catalogue changed")
    answers, cases = [], []
    originals = {row["case_id"]: row for row in fixture["cases"]}
    oracle = {row["case_id"]: row for row in read(checked(fixture["truth"]))["cases"]}
    for case_id, order in SEQUENCE:
        row = originals[case_id]
        pair, unit, digits, value = TGT[case_id]
        truth = oracle[case_id]
        require(row["objects"] == list(pair) and truth["objects"] == list(pair)
                and (truth["display_unit"], truth["decimals"], truth["display_value"]) == (unit, digits, value),
                "fixed limit, target pair or independent value changed")
        for k in ("asset", "native"):
            checked(row[k])
        cases.append({k: row[k] for k in ("case_id", "prompt", "asset", "native", "objects")}
                     | {"kind": "pair", "focal": pair[0], "pair_other": pair[1], "unit": unit, "decimals": digits})
        answers.append({"case_id": case_id, "objects": list(pair), **truth})
    score = save(RAW / "SCORING_RULES.json", rules())
    private = save(RAW / "private_score/TRUTH.json", {"cases": answers, "fixture": pin(FIXTURES), "scope": score})
    scope = save(RAW / "SCOPE.json", {
        **options, "cycle_id": RAW.name, "base": BASE, "contract": CONTRACT, "contract_sha256": sha256(contract).hexdigest(),
        "installed": pin(INSTALL), "candidate_source_sha256": SOURCE, "wheel_sha256": WHEEL,
        "stock_catalog": prior_qual["catalog"], "model_sessions_cap": 8, "paid_API": 0,
        "settings": {"model_tools": sorted(visible), "permissions": prior_qual["effective"]["tools"],
                     "approval": "never", "sandbox": "read-only", "native_extra_tools": False,
                     "only_changed_key": "facts.surface_proximity.value.distance_mm"},
    })
    slots = [{"slot": f"s{i:02}", "case_id": name, "arm": side}
             for i, (name, side) in enumerate(((name, side) for name, order in SEQUENCE for side in order), 1)]
    return save(TRIAL, {**options, "cycle_id": RAW.name, "scope": scope, "scoring_rules": score,
                       "cases": cases, "slots": slots, "sequence": SEQUENCE,
                       "truth_sha256": private["sha256"], "private_score_outside_model": True})


if __name__ == "__main__":
    print(freeze())
