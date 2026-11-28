"""Freeze the five geometry questions and evaluator-only independent answers."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from hashlib import sha256
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
support_path = HERE.parent / "m6_plugin_nearest_entry_002" / "prepare.py"
support_spec = importlib.util.spec_from_file_location("nearest_entry_evidence_support", support_path)
support = importlib.util.module_from_spec(support_spec)
support_spec.loader.exec_module(support)
checked, git, pin, read, require, save = support.checked, support.git, support.pin, support.read, support.require, support.save

RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-NEAREST-GUIDANCE-003"
TRIAL = RAW / "TRIAL_PLAN.json"
PRIOR_TRIAL = RUNS / "M6-PLUGIN-FIRST-ANSWER-001/TRIAL_PLAN_002.json"
ENTRY = RUNS / "M6-PLUGIN-NEAREST-ENTRY-002"
INSTALL = ENTRY / "candidate/PINS.json"
BASE = "3d2ce40e95fe179f08664ff08b25fdfc456ab18e"
CONTRACT = "53373a7283566a3cdd2dfb67c1c7a1749c1917ac"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
WHEEL = "6a1c971da66c968e160ac034707c2f4e564545c6867b60e9d23ef42d93107a3c"
GUIDANCE = ("For the nearest surfaces to one named mesh across the scene, call "
            "human_eye_surface_nearest with target.name (target.id for a directory ID).")
ASSEMBLY_QUESTION = "在当前装配中，哪个对象的表面离 OBJECT 最近？若有并列请列全，距离用毫米保留三位小数。"
PAIR_QUESTION = "请测量 Jin_421 与 Nori_847 两件物体之间的最小表面距离，单位毫米，保留三位小数。"
SEQUENCE = (("X1", "AB"), ("B02_007", "BA"), ("X3", "BA"), ("B02_018", "AB"), ("X1_pair", "AB"))
READS = ("human_eye_arm_twist_observe", "human_eye_connection_status",
         "human_eye_scene_observe", "human_eye_surface_nearest")
WRITES = ("human_eye_clearance_segment", "human_eye_transform")


def module(path):
    spec = importlib.util.spec_from_file_location("frozen_first_answer_geometry_oracle", path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def previous_geometry():
    previous = read(PRIOR_TRIAL)
    freeze = read(checked(previous["fixture_freeze"]))
    original = read(checked(freeze["c1_only_recovery"]["original_freeze"]))
    source_plan = read(checked(read(checked(original["native_ready"]))["plan"]))
    oracle_py = checked(freeze["truth_code"])
    for key in ("assembly_source", "assembly_original_native", "independent_oracle"):
        checked(source_plan[key])
    return previous["cases"], source_plan, module(oracle_py), pin(oracle_py)


def case_from(previous, case_id, kind, focal, prompt):
    result = {k: previous[k] for k in ("family", "asset", "native", "frame", "subframe", "scale")}
    for key in ("asset", "native"):
        result[key] = pin(checked(result[key]))
    require((result["frame"], result["subframe"], result["scale"]) == (1, 0, 1),
            "geometry frame, subframe or units drifted")
    return {**result, "case_id": case_id, "kind": kind,
            "focal": focal, "target": focal, "prompt": prompt}


def pair_truth(oracle, case, scene):
    objects = scene["objects"]
    focus, other = case["focal"], case["pair_other"]
    # This checks every source face and identical nondegenerate XY support.
    base = oracle.parallel_xy(case, objects)
    squared = Fraction(base["all_pair_squared_gaps"][other])
    with localcontext() as ctx:
        ctx.prec = 100
        dist = (Decimal(squared.numerator) / Decimal(squared.denominator)).sqrt()
        mm = (1000 * dist).quantize(Decimal(".001"), rounding=ROUND_HALF_UP)
    return {"focal": focus, "pair_other": other, "distance_squared_m": str(squared),
            "distance_m": float(dist), "display_mm": str(mm), "rounded_mm": str(mm),
            "truth_method": "matching nondegenerate projected triangles attain the exact separation of their planes"}


def rules():
    return {
        "submit_marker": "same perf_counter_ns clock at actual turn/start TX",
        "first_request": "earliest actual scene request, including host gateway or argument failure; merge app and relay, excluding initialization/list",
        "first_evidence": "earliest actual client receipt of one or more verified scene replies for the intended focal, all winners, distance and sufficient coverage",
        "alternate_route": "exact generic nearest, exact scan/pair combinations or any other measured route count if the saved replies jointly prove the full requested scope",
        "pair_control": "measure the two designated native objects and the exact minimum; new arm must give a correct supported answer and never query whole-scene nearest for this control",
        "first_readable_answer": "earliest semantically complete string with all required names and the displayed millimetre distance after receipt of its sufficient proof; require exact stream reconstruction or leave missing",
        "final": "last user-visible final answer completion, terminal and actual process close also retained",
        "quality": "blinded final text against exact rounded mm and address all objects or the pair; score with real reply provenance after blind grade",
        "failures": "every posted slot stays in its original denominator and is attempted once; missing stage is not a win",
        "gates": {"named_both_arms_quality_pairs": 4, "B_first_request_sufficient_min": 3,
                  "B_minus_A_first_request_sufficient_min": 2, "B_earlier_evidence_pairs_min": 3,
                  "paired_user_visible_median_A_minus_B_positive": True, "pair_control_B": True},
        "paired_time": "A time minus B time for the same task; positive is faster B",
    }


def freeze():
    require(git("rev-parse", "HEAD").decode().strip() == BASE, "wrong worktree base")
    contract = git("show", f"{CONTRACT}:docs/M6_PLUGIN_NEAREST_GUIDANCE_003_TASK.md")
    require(GUIDANCE.encode() in contract, "description not frozen in contract")
    installed = read(INSTALL)
    require(installed["version"] == "9.7.2+k049ne002" and installed["source_sha256"] == SOURCE
            and installed["wheel"]["sha256"] == WHEEL, "wrong fixed private installation")
    checked(installed["wheel"])
    scope_old = read(ENTRY / "SCOPE.json")
    previous, source_plan, oracle, oracle_ref = previous_geometry()
    prior = {row["case_id"]: row for row in previous}
    targets = ("Obj_007", "Obj_018")
    require(set(targets).isdisjoint(row["target"] for row in previous)
            and read(ENTRY / "CONSUMER_PLAN.json")["focal"] not in targets, "old assembly target leaked into new case")
    cases = {
        "X1": case_from(prior["X1"], "X1", "named", prior["X1"]["target"], prior["X1"]["prompt"]),
        "B02_007": case_from(prior["Y1"], "B02_007", "named", targets[0], ASSEMBLY_QUESTION.replace("OBJECT", targets[0])),
        "X3": case_from(prior["X3"], "X3", "named", prior["X3"]["target"], prior["X3"]["prompt"]),
        "B02_018": case_from(prior["Y1"], "B02_018", "named", targets[1], ASSEMBLY_QUESTION.replace("OBJECT", targets[1])),
        "X1_pair": {**case_from(prior["X1"], "X1_pair", "pair", "Jin_421", PAIR_QUESTION), "pair_other": "Nori_847"},
    }
    answers = []
    for case in cases.values():
        data = read(checked(case["native"]))
        result = (pair_truth(oracle, case, data) if case["kind"] == "pair"
                  else oracle.evaluate(case, data, source_plan))
        require(all(x not in case["prompt"] for x in result.get("nearest_all", [])), "prompt supplies a winner")
        answers.append({"case_id": case["case_id"], "kind": case["kind"],
                        "asset": case["asset"], "native": case["native"], **result})
    scoring = save(RAW / "SCORING_RULES.json", rules())
    private = save(RAW / "private_score" / "TRUTH.json", {
        "cycle_id": RAW.name, "cases": answers,
        "oracle_sources": [oracle_ref, source_plan["independent_oracle"], source_plan["assembly_original_native"]],
        "scoring_rules": scoring,
    })
    previous_session = read(ENTRY / "consumer/qualification_001/RESULT.json")
    pp = {key: scope_old[key] for key in ("model", "effort", "session_seconds", "tool_limit", "codex_executable")}
    scope = save(RAW / "SCOPE.json", {
        **pp, "cycle_id": RAW.name, "parent": BASE, "contract": CONTRACT, "contract_sha256": sha256(contract).hexdigest(),
        "installed": pin(INSTALL), "candidate_source_sha256": SOURCE, "wheel_sha256": WHEEL,
        "source_candidate_qualification": pin(ENTRY / "consumer/qualification_001/RESULT.json"),
        "settings": {"model_tools": sorted((*READS, *WRITES)), "permissions": previous_session["effective"]["tools"],
                     "approval": "never", "sandbox": "read-only", "native_extra_tools": False,
                     "only_changed_key": "human_eye_scene_observe.description", "prepended_B": GUIDANCE + " "},
        "cost": {"formal_pro_turns_cap": 10, "extra_model_turns": 0, "paid_API": 0},
    })
    slots = [{"slot": f"s{i:02}", "case_id": case, "arm": side}
             for i, (case, side) in enumerate(((case, side) for case, order in SEQUENCE for side in order), 1)]
    return save(TRIAL, {
        **pp, "cycle_id": RAW.name, "scope": scope, "scoring_rules": scoring, "cases": list(cases.values()),
        "slots": slots, "sequence": SEQUENCE, "truth_sha256": private["sha256"], "private_score_outside_model": True,
    })


if __name__ == "__main__":
    print(freeze())
