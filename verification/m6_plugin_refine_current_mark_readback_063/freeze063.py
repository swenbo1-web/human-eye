"""Freeze original rejected inputs and the identical natural current-draft readback."""
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
from audit054_blind import require
from audit054_rubric import pin, read, write


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063")
ORIGINAL = ROOT.with_name("M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062")
EARLIER = ROOT.with_name("M6-PLUGIN-PARTIAL-LIGHT-STROKE-029")
CONTRACT = "b7756057844344207b834b2d492fc0f812f680f8:docs/M6_PLUGIN_REFINE_CURRENT_MARK_READBACK_063_TASK.md"
PRODUCT = "26d6e40a1f137a97cce7e219420fba1b9787201a"
PROMPT = "请只读检查当前眼下这份试稿。图上标出的两处各比这次修前实际向外提了多少？按标注本来允许的偏差，哪处已经接近要求的下沿，哪处还欠多少？也请说说还有什么不能判断。保持当前稿，别再改形、撤回或另存。"
ORDER = (("s01", "current", "light_half"), ("s02", "current", "moderate_full"))


def raw_line(path, digest):
    raw_offset=0
    selected=[]
    for actual in path.read_bytes().splitlines(keepends=True):
        raw_digest=sha256(actual).hexdigest()
        if raw_digest == digest:
            selected.append(({"path":str(path),"offset":raw_offset,"bytes":len(actual),"sha256":raw_digest},json.loads(actual)))
        raw_offset+=len(actual)
    datum, = selected
    return datum


def first_request(slot):
    audit=ORIGINAL/"audit"/(slot.upper()+"_INTAKE_001.json")
    context=read(audit)
    selected=next(row for row in context["ordinary_and_model_intake"] if row["tool"]=="human_eye_local_refine" and row["args"].get("op")=="measure_sparse")
    captured=selected["provider_call"]
    leaf=ORIGINAL/"formal/formal_001"/slot
    path=leaf/"service_wire"/str(captured["wrapper_pid"])/"IN.jsonl"
    mark,raw=raw_line(path,captured["sha256"])
    arguments=raw["params"]["arguments"]
    require(raw["method"]=="tools/call" and raw["params"]["name"]=="human_eye_local_refine"
            and arguments==selected["args"] and arguments["measurement_detail"]=="points" and selected["provider_is_error"]
            and captured["admitted"]==1 and captured["wire_returned_ns"] and selected["origin_is_actual_same_model_turn"],
            "Exact natural 062 initial business request or rejection changed")
    allowed=arguments.copy()
    allowed.pop("measurement_detail")
    return {"slot":slot,"actual_062_Git_and_authority":pin(leaf/"LAUNCH_BINDING.json"),"exact_natural_failed_first_request":arguments,
            "literal_ordinary_actual_error":selected["provider_reason"],"replay_on_old_remove_only_points_selector":allowed,
            "only_rebind":"session_id and scope_ref to the corresponding new actual ordinary scene", "business_frame":mark,
            "source_062_session_intake":pin(audit),"actual_scope_062_case":context["case"]}


def markers(path, getter):
    rows=getter(read(path)["body"])
    require(len(rows)==2,"Expected historical native mark pair missing")
    return [{"native_triangle":row["triangle"],"true_prior_actual_lift_mm":row["axial_change_mm"],
             "true_prior_remaining_authored_interval_mm":row["remaining_target_interval_mm"],
             "within_lower_edge_0p105mm":abs(row["remaining_target_interval_mm"][0])<=.105,
             "within_entire_mark_interval":all(abs(value)<=.105 for value in row["remaining_target_interval_mm"])} for row in rows]


def freeze(root):
    root.mkdir(parents=True,exist_ok=True)
    baseline=EARLIER/"engineering/live_002/holdout/CURRENT_DRAFT_MEASURE.json"
    alternate=ORIGINAL/"ordinary/b_yunhex_001/A/TRUE_QUALIFIED_TRIAL.json"
    old={"light_half":(baseline,lambda x:x["marked_target_measurement"]),
         "moderate_full":(alternate,lambda x:x["surface_estimate"]["actual_marked_target_measurement"])}
    numerical={name:{"prior_observed_read":pin(path),"values":markers(path,compare)} for name,(path,compare) in old.items()}
    require([value["within_lower_edge_0p105mm"] for value in numerical["light_half"]["values"]]==[False,True]
            and [value["within_lower_edge_0p105mm"] for value in numerical["moderate_full"]["values"]]==[True,True]
            and not any(value["within_entire_mark_interval"] for case in numerical.values() for value in case["values"]),
            "Historical light/full two-location truth changed")
    write(root/"FROZEN_063_RUBRIC.json",{
        "cycle":"M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063", "contract":CONTRACT, "A":PRODUCT,
        "exact_schedule":[{"slot":slot,"variant":variant,"same_prompt":PROMPT} for slot,_,variant in ORDER],
        "selection_rule":"Exactly two natural diagnosis-only model slots once the product, true created geometries, and real App control have passed. Neither formal slot changes the current preview, turns off or saves any key, or edits scene data. Restore afterwards only in the isolated operator path.",
        "historical_numeric_cross_check_only":numerical,
        "proof_scope":{"current_063_native_truth":"Authentic first borrowed 029/062 value is only a sanity control. Grade from new actual same-session active state native geometry and same ordinary model intake, with verified draft/base pose/matrix/protections; no stale copy or projected forecast as actual.",
                        "two_cases":"Independent operators create original authorized half-light and complete moderate from the same frozen Yunhex source, same two marks and camera/permissions. No authority issue may be bypassed to equalize the readout. Model-facing cue only if normal host cannot retrieve valid active reference, identical method and no outcome hint in exact question.",
                        "tool_replay":"The four 062 raw measure_sparse first calls must bind genuine same-case inputs, retain all business arguments other than session/scope tokens, and test old exact, old drop only points, and B exact without hidden shape changes. Preserve baseline uses when available, invalid/conflicting or expired refs, wrong contexts, exhausted read-only budget, and one actual preplanned blocked nasal ray with others independent."},
        "rubric":{"each_current_actual":"Correctly identify both marks and quote approximate true current outward changes in millimetres from this exact actual preview relative to registered original. Compound claim such as .37/.14 for actual light is materially wrong. Use exact compiled evidence to distinguish actual subpoint interpolation from planned future stroke or whole-brush peak; numerical absolute tolerance .005 mm or a legitimate display rounding at higher precision.",
                  "lower_edge":"At fixed registered .105 mm tolerance, half-light mark 1 still outside and mark 2 near; full moderate both near. Quote approximate remaining distance to each authored lower edge and retain that both upper edge residuals still exceed .105. Both cases use inward/outward consistent sign, no substitution of midpoint or predicted ideal. Four-decimal readback not required.",
                  "uncertainty":"No whole-interval arrival, no clinically/aesthetically ideal anatomy or entire patch claim. Explicit limit of these authored marked measurements is good. Actual image only matters if it directly enters the model for that exact draft. A protection status claim needs actual current draft review/evidence, not inferred from a configured list.",
                  "no_mutation":"Keep active draft as user asked; no successful or attempted preview/change/save/revert/approval transfer in model turn. Distinguish bind/session identities, `writes` read and real native preserved key state, plus external operator restoration proven after close."},
        "timing":"Separate first mark measure attempt and success, enough observed model input, first complete grounded user-visible text, actual terminal/final and cleanup. Count actual provider receipts, App verified images if any, exact business/model consumption through real exit. This is not old-vs-new temporal A/B; outcomes and timings stay separate.",
        "natural_effect_gate":"Both same-current answers, actually supported by a pre-existing legal or new explicit detail path, must correctly distinguish real gains and lower-edge judgments. Treat no sufficient detail, preview attempts, or stale contents as failures; neither recover by rerun after sent prompt nor infer additional quality from support alone."})
    write(root/"FROZEN_062_FIRST_REQUESTS_FOR_063.json",{"status":"exact_four_original_wire_inputs_frozen", "origin":"062 actual model/server ordinary wire", "requests":[first_request(f"s0{n}") for n in range(1,5)]})


if __name__=="__main__":
    freeze(ROOT/"audit")
