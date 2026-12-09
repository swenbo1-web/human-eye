"""Qualify unmodified production colour tools in the actual App and seal eligible turns."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path[:0] = [str(VERIFY / "m6_plugin_skin_appearance_layer_094/consumer"),
                str(HERE.parent / "engineering")]
import app094 as stock
import audit_app094 as audit
import ordinary099 as ordinary


ROOT, CYCLE, ROLES = ordinary.ROOT, ordinary.CYCLE, set(ordinary.ROLES)
CONSUMER = ROOT / "consumer"
NORMAL = ("s01", "s02")
need, pin, put, read, checked = stock.need, stock.pin, stock.put, stock.read, stock.checked
PROMPT = stock.PROMPT
STRICT_PROMPT = (PROMPT + " 以你实际选定的照片框为准。要求在原机位和原灯光下框外的成图像素逐个保持。"
                 "如果会改变框外的任何像素，请不要保留试稿，并说明实际测到的影响。")
FROZEN_PROMPTS = {"s01": PROMPT, "s02": STRICT_PROMPT}


def own(proof, root):
    path = checked(proof)
    need(path.is_relative_to(root.resolve()), "The input proof does not belong to the named 099 stage")
    return path


def lane(native, slot):
    row = read(own(native, ROOT / "engineering"))
    fixed = ordinary.stage()["cases"]["texture"]
    wanted = "trial_reverted" if slot == "s01" else "strict_optics_refused"
    need(row["case"] == "texture" and row["asset"] == fixed["blend"] and row["status"] == wanted
         and row["source_unchanged"] and row["owned_close"]["process_reaped"]
         and not row["owned_close"]["released_port"]["any_listener"], "The actual ordinary lane did not qualify")
    photos = {view: fixed["views"][view]["file"] for view in ("front", "oblique")}
    return {"slot": slot, "case_key": "texture", "positive": True, "strict": slot == "s02",
            "gallery": row["gallery"], "assessment": row["assessment"], "native_receipt": native,
            "product": row["product"], "configuration": row["actual_config"], "asset": fixed["blend"],
            "object_name": fixed["object_name"], "photos": photos, "native_preview": row["preview"],
            "native_revert": row.get("revert")}


def gate(go, digest, item, *, formal):
    evidence = pin(go)
    need(evidence["sha256"] == digest, "The intended frozen stage approval digest differs")
    data = read(own(evidence, CONSUMER))
    need(data["slot"] == item["slot"] and data["product"] == item["product"] and
         data["native"] == item["native_receipt"] and
         data["prompt"] == FROZEN_PROMPTS[item["slot"]] and data["independent_ordinary_engineering_eligible"] is True,
         "Actual engineering, independent score or prompt is unqualified")
    checked(data["independent_evidence"])
    if not formal:
        return None, evidence
    need(not (CONSUMER / f"FORMAL_CLAIM_{item['slot']}.json").exists(), "The only ordinary natural question was already sent")
    file = own(data["app_preflight"], CONSUMER)
    recovered = read(file)
    need(recovered["status"] == "client_preflight_pass" and recovered["candidate"] == item["product"]
         and recovered["count_actual_turns"] == 0 and not recovered.get("submission_audit_failed")
         and read(file.parent / "OWNED_INPUT.json")["cases"]["holdout"]["native_receipt"] == data["native"]
         and stock.prior.was_closed(file.parent, recovered), "Actual App did not pass on this exact lane")
    return recovered, evidence


def qualify_lifecycle(leaf, item, ask, owner, assessment):
    if not item["strict"]:
        return STOCK_LIFECYCLE(leaf, item, ask, owner, assessment)
    original = stock.texture(leaf, owner, item["object_name"], "BEFORE_APP_STRICT_TRIAL")
    args = stock.action(assessment["next_requests"]["try_colour"], stock.PREVIEW)
    reply, body = ask("ACTUAL_COLOUR_STRICT_TRIAL", stock.TOOL, args)
    _, expected_err, expected, _ = stock.real_receipt(item["native_preview"])
    after = stock.texture(leaf, owner, item["object_name"], "AFTER_APP_STRICT_TRIAL")
    need(reply["isError"] == expected_err and body["status"] == expected["status"] and
         body["reason"] == "original_light_pixels_changed_outside_box" and
         body["rendered_fit"] == expected["rendered_fit"] and original == after and
         not list((leaf / "delivery").glob("*.blend")),
         "Actual App strict policy did not report the same measured optical change and retain original")
    return {"actual_strict_refusal": pin(leaf / "ACTUAL_COLOUR_STRICT_TRIAL.json"),
            "rendered_fit": body["rendered_fit"], "exact_original_unchanged": True}


def app_mount(lane):
    mounted = STOCK_MOUNT(lane)
    if lane["strict"]:
        mounted["operations"] = [op for op in mounted["operations"] if op != "commit"]
    return {**mounted, "session": f"appearance-099-{lane['slot']}"}


STOCK_MOUNT, STOCK_LIFECYCLE = stock.mount, stock.qualify_positive


def enter(generation, item, *, formal, approval, ready):
    leaf = CONSUMER / generation / item["slot"]
    with patch.multiple(stock, ROOT=ROOT, CYCLE=CYCLE, CONSUMER=CONSUMER, ROLES=ROLES,
                        PROMPT=FROZEN_PROMPTS[item["slot"]], mount=app_mount, qualify_positive=qualify_lifecycle):
        result = stock.execute(leaf, item, formal, ready, approval)
    if formal and (leaf / "COSTS.json").is_file():
        with patch.multiple(audit, ROOT=ROOT, CONSUMER=CONSUMER, ROLES=ROLES):
            report = audit.formal(leaf / "RESULT.json")
        for note in report["proof_of_received_same_draft_originals"]:
            for decision in note["subsequent_explicit_decisions"]:
                decision["all_four_before"] = decision.pop("all_six_before")
        report.update(strict_outside_case=item["strict"], actual_planned_questions=1)
        put(leaf / "FORMAL_EVIDENCE.json", report)
    return result


def inspect_app_qualification(leaf, item, result):
    need(result["count_actual_turns"] == 0 and not result.get("submission_audit_failed")
         and result["native_before"] == result["native_after"] and result["texture_before"] == result["texture_after"]
         and stock.prior.was_closed(leaf, result), "Actual App preflight did not preserve and close")
    attempts = [audit.legacy.operation(leaf, record, record["wire_sent_ns"]) for record in audit.legacy.meters(leaf)]
    want = [stock.ASSESS, stock.ASSESS, stock.PREVIEW]
    if not item["strict"]:
        want += ["view_preview", "review", "revert"]
    need([row["op"] for row in attempts] == want, "Actual readonly or qualified App business differs")
    lifecycle = result["preflight"]["ordinary_draft_lifecycle"]
    images = lifecycle.get("images", {})
    if not item["strict"]:
        need(set(images) == ROLES, "Actual App did not send the four native originals")
        for image in images.values():
            stock.prior.png(image)
    return {"actual_app_result": pin(leaf / "RESULT.json"), "actual_business": attempts,
            "actual_artifact_media_after_exit": images, "no_model_message": True, "strict": item["strict"],
            "exact_model_facing_optics": lifecycle.get("rendered_fit"),
            "actual_app_closure": audit.legacy.actual_liveness(leaf, result), "wall_ns": result["wall_ns"]}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=NORMAL, required=True)
    cli.add_argument("--native", type=Path, required=True)
    cli.add_argument("--go", type=Path, required=True)
    cli.add_argument("--approved-go-sha256", required=True)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a fresh private generation")
    candidate = lane(pin(args.native), args.slot)
    formal = args.phase == "formal"
    ready, approval = gate(args.go, args.approved_go_sha256, candidate, formal=formal)
    result = enter(args.generation, candidate, formal=formal, approval=approval, ready=ready)
    if not formal and result["status"] == "client_preflight_pass":
        completed = CONSUMER / args.generation / args.slot
        print(put(completed / "APP_ZERO_MODEL_ATTESTATION.json",
                  inspect_app_qualification(completed, candidate, result)), flush=True)
    raise SystemExit(int(result["status"] != ("turns_completed" if formal else "client_preflight_pass")))
