"""Exercise the same registered 090 geometry through an actual ordinary App."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_local_surface_correspondence_089" / "consumer"))
import app089 as previous

CONTRACT = "d570fb59dd21dae03f702e411065c672804d5de4"
OBJECT = "verification/m6_subdivided_skin_visibility_090/CASEBOOK.json"
RAW = subprocess.check_output(["git", "show", f"{CONTRACT}:{OBJECT}"], cwd=HERE)
BOOK = json.loads(RAW)
CYCLE = "M6-PLUGIN-SUBDIVIDED-SKIN-VERTEX-VISIBILITY-090"
ROOT = previous.ROOT.parent / CYCLE
BASELINE_COMMIT = BOOK["ordinary_baseline_product"]
PROMPTS = previous.PROMPTS
ORDER, STORAGE = previous.ORDER, previous.STORAGE
SPECIMENS = ("dev", "holdout", "wind", "plane")
EDITABLE = {"dev", "holdout"}
BRIDGE = {**previous.BRIDGE, "cycle_id": CYCLE}
TOOL, STAGES = previous.TOOL, previous.prior.previous
need, pin, read, put, checked = previous.need, previous.pin, previous.read, previous.put, previous.checked
was_closed = previous.was_closed


def frozen_lane(specimen, arm, product, pair):
    with patch.multiple(previous, BOOK={**previous.BOOK, "accepted_geometry_baseline": BASELINE_COMMIT},
                        TRUSTED_GEOMETRY=EDITABLE):
        lane = previous.intake(specimen, arm, product, checked(pair["gallery"]),
                               checked(pair["history_solver"]) if pair.get("history_solver") else None,
                               pair.get("observation"))
    return {**lane, "continuity": specimen in EDITABLE, "casebook_sha256": sha256(RAW).hexdigest()}


def configure(leaf, owner, support, source, identity, lane):
    from ordinary089 import configure as authentic
    import ordinary089

    with patch.object(ordinary089, "ROOT", ROOT):
        config, session = authentic(
            leaf, owner, source, identity, lane["gallery"], lane["case"], "B" if lane["continuity"] else lane["arm"],
            history=lane["history"], continuity=lane["continuity"], plane_observation=lane["plane_observation"])
    need(session == lane["session"], "Actual App and native source registration differ")
    configured = read(config)["local_refine"]
    if lane["continuity"]:
        need(configured["trial_limits"] == {"attempts": 1, "strengths": ["moderate"]} and
             configured["expression_repair"]["same_side_history"]["material_continuity"] == previous.CONTINUITY,
             "090 actual ordinary fixture changed one medium stroke or source continuity")
    else:
        need("expression_repair" not in configured, "Readonly fixture acquired physical stroke registration")
    return config


def actual_call(ask, leaf, label, arguments):
    stamp = perf_counter_ns()
    reply, body = ask(label, TOOL, arguments)
    return reply, body, {"ordinary": pin(leaf / (label + ".json")), "app_roundtrip_ns": perf_counter_ns() - stamp,
                        "actual_text_utf8_bytes": len(reply["content"][0]["text"].encode("utf-8"))}


def draft_lifecycle(leaf, ask, owner, product, subject, lane, preparation_record, authorization):
    source = read(checked(preparation_record))
    args = source["request"]
    need(args["op"] == "prepare_reference_trial" and args["session_id"] == lane["session"] and
         args.get("strength") == "moderate" and lane["specimen"] in EDITABLE,
         "The actual engineering prepare did not use the frozen measured point and its single medium license")
    before = previous.old.host.proof(owner, product, subject, leaf, "BEFORE_APP_ACTUAL_PREPARE")
    raw, body, preparation = actual_call(ask, leaf, "APP_ACTUAL_MATCHED_PREPARE", args)
    expected = source["value"]
    need(body["status"] == expected["status"] and body.get("reason") == expected.get("reason")
         and body.get("failed_stage") == expected.get("failed_stage"),
         "Actual App did not reproduce the physical preparation or its actual refusal")
    prepared = not raw["isError"] and body["status"] == "prepared"
    after = previous.old.host.proof(owner, product, subject, leaf, "AFTER_APP_ACTUAL_PREPARE")
    need(before == after and body.get("writes", 0) == 0 and body.get("active_preview_ref") is None,
         "Read/prepare changed the actual scoped draft")
    if prepared:
        need(body["trial_attempts_remaining"] == 1, "Preparation consumed the only trial")
    stage = {"actual_preparation": preparation, "source_ordinary_preparation": preparation_record,
             "prepare_status": body["status"], "prepare_only": authorization is None, "initial_native_signature": before,
             "reason": body.get("reason") or body.get("error"),
             "material_vertex_visibility": (body.get("material_vertex_visibility") or
                                            (body.get("assessment") or {}).get("material_vertex_visibility")),
             "preparation_native_work": body.get("preparation")}
    if authorization is None:
        return stage
    proof = read(checked(authorization))
    need(proof["specimen"] == lane["specimen"] and proof["product"] == lane["product"] and
         proof["native_physical_trial_eligible"] is True and proof["actual_axial_rms_gain_mm"] > .021 and prepared,
         "No new App stroke without an independently accepted same-fixture physical result")
    action = STAGES.read_action(body["next_actions"]["preview"], "preview")
    reply, draft, new_trial = actual_call(ask, leaf, "APP_ACTUAL_MODERATE_PREVIEW", action)
    need(not reply["isError"] and draft["status"] == "previewed", "Actually licensed ordinary App stroke was refused")
    live = previous.old.host.proof(owner, product, subject, leaf, "APP_ACTIVE_PREVIEW_NATIVE")
    need(live["points_sha256"] != before["points_sha256"] and live["shape_key_sha256"] != before["shape_key_sha256"]
         and live["base_raw_sha256"] == before["base_raw_sha256"], "App stroke has no positive independent native change")
    slot = {"session_id": lane["session"], "preview_ref": draft["preview_ref"]}
    reply, view, photos_call = actual_call(ask, leaf, "APP_ACTUAL_DECISION_ORIGINALS",
                                          {"op": "view_preview", "view_set": "decision", **slot})
    need(not reply["isError"], "Ordinary App did not receive the active draft's true photographs")
    photos = STAGES.open_four_photos(reply, view, draft)
    need(all(item["published"] for item in photos.values()), "Four ordinary viewed originals are required")
    reply, review, safety = actual_call(ask, leaf, "APP_ACTUAL_REQUIRED_REVIEW", {"op": "review", **slot})
    need(not reply["isError"] and review["status"] == "reviewed" and review["checks"]["status"] == "pass",
         "Ordinary required protection review did not pass")
    revert_request = STAGES.read_action(view["reviewed_draft"]["choices"]["revert_and_verify"], "decide_preview")
    need(revert_request["decision"] == "revert" and revert_request["preview_ref"] == draft["preview_ref"],
         "Returned App withdrawal action belongs to another draft")
    reply, reverted, revert_call = actual_call(ask, leaf, "APP_ACTUAL_EXACT_REVERT", revert_request)
    restored = previous.old.host.proof(owner, product, subject, leaf, "APP_REVERTED_NATIVE")
    need(not reply["isError"] and reverted["status"] == "reverted" and reverted["current_state"]["exact"]
         and reverted["current_state"]["trial_attempts_used"] == 1
         and restored == before and not list((leaf / "delivery").glob("*.blend")), "Ordinary App did not precisely withdraw the only trial")
    return {**stage, "trial_authorization": authorization, "actual_preview": new_trial, "actual_native_preview": live,
            "actual_view": photos_call, "four_actual_originals": photos, "actual_review": safety, "actual_revert": revert_call,
            "restored_native_signature": restored}


def execute(leaf, slot, lane, phase, ready=None, plan=None, preparation=None, authorization=None):
    recipe = {}
    shared_observation = previous.qualify

    def configure_owned(target, owner, support, product, identity, current_lane):
        recipe.update(owner=owner, product=product, subject=current_lane["registration"]["object_name"])
        return configure(target, owner, support, product, identity, current_lane)

    def qualify(target, current_lane, ask):
        observed = shared_observation(target, current_lane, ask)
        if preparation:
            observed["same_fixture_matched_point"] = draft_lifecycle(
                target, ask, **recipe, lane=current_lane, preparation_record=preparation, authorization=authorization)
        return observed

    with patch.multiple(previous, ROOT=ROOT, BRIDGE=BRIDGE, configure=configure_owned, qualify=qualify):
        return previous.execute(leaf, slot, lane, phase, ready, plan)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--arm", choices=("A", "B"), required=True)
    cli.add_argument("--specimen", choices=SPECIMENS, required=True)
    cli.add_argument("--product", type=Path, required=True)
    cli.add_argument("--pairs", type=Path, required=True)
    cli.add_argument("--prepare", type=Path)
    cli.add_argument("--qualified-trial", type=Path)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation) and (not args.qualified_trial or args.prepare),
         "Keep the App positive trial bound to its frozen evidence generation")
    registry = read(args.pairs)
    lane = frozen_lane(args.specimen, args.arm, args.product, registry.get("pairs", registry)[args.specimen])
    leaf = ROOT / "consumer" / args.generation / args.specimen
    output = execute(leaf, args.specimen, lane, "preflight", preparation=pin(args.prepare) if args.prepare else None,
                     authorization=pin(args.qualified_trial) if args.qualified_trial else None)
    raise SystemExit(0 if output["status"] == "client_preflight_pass" and was_closed(leaf, output) else 1)
