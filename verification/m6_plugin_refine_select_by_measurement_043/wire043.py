"""Verify first-draft media in the actual App model context before sending turn two."""
from __future__ import annotations

from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_ordinary_intent_039"))
import wire039 as previous
import score043

STOCK = previous.previous
WANTED = {"target_angle_preview", "portrait_preview"}


def relevant(call, posted_ns, terminal_ns):
    return (call.get("begin") is not None and call.get("end") is not None
            and posted_ns <= call["begin"]["at_ns"] <= call["end"]["at_ns"] <= terminal_ns)


def first_turn_gate(leaf, *, turn_path, budget_record, active_draft):
    """Use App raw response-item events, matched to one ordinary provider call."""
    failure = {"eligible": False, "reasons": [], "draft_ref": None, "images": {}}
    if active_draft is None or active_draft.get("strength") != "subtle":
        return {**failure, "reasons": ["native_subtle_draft_not_proven"]}
    failure["draft_ref"] = active_draft["preview_ref"]
    try:
        return _check(Path(leaf), Path(turn_path), budget_record, active_draft, failure)
    except (OSError, KeyError, ValueError, RuntimeError, AssertionError, TypeError):
        return {**failure, "reasons": ["actual_app_media_proof_unavailable"], "detail": traceback.format_exc()}


def _check(leaf, turn_path, budget, active, record):
    turn = STOCK.READ(turn_path)
    if turn["status"] != "pass" or turn["terminal"]["status"] != "completed":
        return {**record, "reasons": ["first_turn_incomplete"]}
    prompt = STOCK.READ(turn_path.with_name("PROMPT.json"))
    opened = {"opened": {"thread_id": prompt["threadId"]}}
    posted, terminal = turn["posted_ns"], turn["turn_terminal_ns"]
    approved = {("current_scene", tool) for tool in ("human_eye_scene_observe", "human_eye_local_refine")}
    packets = STOCK.wire_rows(leaf, budget, approved)
    services = {packet["ordinary_pid"] for packet in packets if packet["clock"]["wire_sent_ns"] is not None}
    if len(services) != 1:
        return {**record, "reasons": ["one_actual_ordinary_service_not_established"], "services": sorted(services)}
    calls, orphans, frames, requests, notices = STOCK.read_app(leaf, opened, turn, packets)
    if orphans:
        return {**record, "reasons": ["unmatched_first_turn_ordinary_business"], "orphan_count": len(orphans)}
    calls = [call for call in calls if relevant(call, posted, terminal)]
    frames = [frame for frame in frames if posted <= frame["clock"]["at_ns"] <= terminal]
    pictures = leaf / "FIRST_MODEL_PNG"
    pictures.mkdir(exist_ok=False)
    evidence = previous.reconcile(calls, frames, posted, pictures)
    oracle = score043.load_oracle()
    if active["evaluated_geometry_sha256"] != oracle["geometry"]["subtle"]:
        return {**record, "reasons": ["native_subtle_digest_differs_from_registered_stroke"]}
    state = {"preview_ref": active["preview_ref"], "stage": "subtle"}
    images = {}
    for call in evidence:
        for image in score043.qualified_pictures(call, state, oracle):
            if image["role"] in WANTED and image["at_ns"] <= turn["final_ns"]:
                images.setdefault(image["role"], image)
    return {**record, "eligible": images.keys() == WANTED, "images": images,
            "reasons": sorted("actual_model_context_missing_" + role for role in WANTED - images.keys()),
            "thread_id": opened["opened"]["thread_id"], "turn_id": turn["turn_id"],
            "ordinary_pid": next(iter(services)), "ordinary_business_attempts": len(packets),
            "actual_model_tool_call_outputs": len(frames), "actual_model_tool_calls": len(requests),
            "terminal_ns": terminal, "final_ns": turn["final_ns"]}
