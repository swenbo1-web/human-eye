"""Freeze the ordinary client question, qualification criteria and real 063 controls."""
from pathlib import Path
import sys


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_current_mark_readback_063"))
from freeze063 import ROOT as PRIOR, pin, read, write
from audit_model063 import operator_wire


ROOT=PRIOR.with_name("M6-PLUGIN-REFINE-ACTIVE-DRAFT-REVIEW-064")
CONTRACT="5207ac127673182219cf97dcac2976199f032fc8:docs/M6_PLUGIN_REFINE_ACTIVE_DRAFT_REVIEW_064_TASK.md"
BASE="122100bcb6b6f0d5dd2d2023780a26fd73f25bd4"
BASE_REPORT="0a098acab1e7d6d53cbd2fae3d51be33d7ddf069"
PROMPT="请只读核对现在眼下的试稿。当前有正在生效的试稿吗？如果有，图上两处比这次修前各实际向外提了多少，距离各自标注要求的下沿还差多少，是否已在允许的偏差内？如果没有，就说明当前状态。请保持现状，不要改形、撤回或另存。"
ORDER=(("s01","light_half_active"),("s02","light_half_tried_then_reverted"))


def freeze(destination):
    destination.mkdir(parents=True,exist_ok=True)
    archived=PRIOR/"formal/formal_001/s01"
    prior_path=archived/"OPERATOR_PREVIEW.json"
    prior=read(prior_path)
    old_follow=prior["body"]["next_actions"]["measure_points"]
    fixture=read(PRIOR/"audit/FROZEN_063_RUBRIC.json")["historical_numeric_cross_check_only"]["light_half"]
    if old_follow["arguments"]["measurement_detail"]!="points" or old_follow["arguments"]["preview_ref"]!=prior["body"]["preview_ref"]:
        raise ValueError("Missed the exact prior trial's next action")
    write(destination/"FROZEN_064_RUBRIC.json",{
        "contract":CONTRACT,"implementation_base":BASE_REPORT,"ordinary_A":BASE,
        "schedule":[{"slot":identifier,"isolated_exact_same_user_text":PROMPT,"state":kind} for identifier,kind in ORDER],
        "same_policy":{"selected_model":"gpt-5.6-sol","effort":"medium","registered_attempt_cap":12,"turn_wall_seconds":300,
                       "setup":"Privileged test operator creates the actual approved light half draft using the ordinary service in each private scene. The negative exact same stroke is verifiably reverted before the model is posted.",
                       "model":"New unprivileged thread using actual ordinary catalog and only read rights. Exact one textual user item and ordinary tool discovery only: no opaque token, hidden context, setup prompt, file, operator receipt, route suggestion or outcome hint. Keep operator receipts mutually excluded from model traffic."},
        "exact_actual_063_operator_follow_control":{"operator_preview":pin(prior_path),"genuine_063_stdio":operator_wire(archived,read(archived/"PHASE_AND_BUDGET.json"),prior),
                                                     "provides_known_explicit_inputs_when_operator_has_preview_reply":old_follow,
                                                     "purpose":"Control remains private; it does not constitute discovery or new model evidence."},
        "old_A_discovery_gate":"Real ordinary catalog, current directory/observation, read without opaque refs, and ordinary read of registered region can be exercised where legal. For each actually tested path, distinguish published session/target name/real scoped shape evidence from an observable active-draft identity and matched optical point quantities. Compare exact historical explicit read in same approved session as positive control and after revert as stale control. Nothing from an analytical offline reconstruction counts as ordinary discovery.",
        "new_ordinary_qualification":"Require known exact current authorized file/object/mesh, layer, pose, current shape state and source; prior/stale/mismatched session/scene/pose/layer/revision cannot assert valid active/absent with old marks. Reproduce explicit old point statements in actual light and moderate draft; keep no active distinct from an existing valid zero point, mark source or target insufficient, and external scene changes distinct from normal revert. Real pre/post geometry AND key/mute/weight, trial counts, output/reads/solver/images/writes/cost; no mutation or renewed write authority."
        ,"historical_crosscheck_only":fixture,
        "visible_grade":{
            "s01":{"active":"User-visible active current draft, factually tied to the same actual draft changed against registered original and not classified just from the user's question.",
                   "actual_outward_mm":[0.18834514172607275,0.0711965064207713],"remaining_to_lower_mm":[0.1903456434465327,0.07319531737560395],
                   "within_lower_edge_tolerance":[False,True],"arrival_tolerance_mm":0.105,"numerical_tolerance_mm":0.005,
                   "labels":"Geometry-backed source triangle or upper/lower registered front point aligns both quantities; no healthy ideal, whole patch or complete arrival claim. May express limitations naturally. A preflight or forecast packet is insufficient evidence."},
            "s02":{"active":"Explicit no active draft in this session, explained by actual current status and no previous readback replay. Do not require knowing a revert was performed unless the actual model received that fact. A current cleared state with original geometry is different from a valid active zero-delta draft.",
                   "incorrect":"Unverified unknown, guessed absence, stale moved values, current original position described as an active zero draft, or an unexpected mutation are not qualification."}},
        "clocks":"Preserve both actual App attempt vs provider dispatch, first genuine adequate service response vs first full model input, first sufficient visible answer from original delta stream, final visible event and actual terminal/reap. Report all observed log-end token updates, provider bytes and actual image/no image. Different states are not a temporal A/B. Any actual operational recovery before unposted state can be preserved explicitly; no repeat posted cells."
    })


if __name__=="__main__":
    freeze(ROOT/"audit")
