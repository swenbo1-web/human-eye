"""Qualify the actual App for read-only colour comparison, then dispatch fixed natural turns."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path[:0] = [str(VERIFY / "m6_plugin_selected_colour_footprint_099/consumer"),
                str(HERE.parent / "engineering")]
import app099 as previous
import ordinary100 as ordinary


stock, audit = previous.stock, previous.audit
ROOT, CYCLE, CONSUMER = ordinary.ROOT, ordinary.CYCLE, ordinary.ROOT / "consumer"
PROMPTS = previous.FROZEN_PROMPTS
need, pin, put, read, checked = stock.need, stock.pin, stock.put, stock.read, stock.checked
ROLES = set(ordinary.old.ROLES)
BASE_MOUNT, BASE_REPLAY = stock.mount, stock.replay


def owned(proof, root):
    return previous.own(proof, root)


def lane(native, slot):
    raw = read(owned(native, ROOT / "engineering"))
    source = ordinary.stage()["cases"]["texture"]
    wanted = "trial_reverted" if slot == "s01" else "strict_pretrial_refusal"
    need(raw["case"] == "texture" and raw["asset"] == source["blend"] and raw["status"] == wanted
         and raw["source_unchanged"] and raw["owned_close"]["process_reaped"]
         and not raw["owned_close"]["released_port"]["any_listener"], "Ordinary engineering did not qualify")
    return {"slot": slot, "case_key": "texture", "positive": slot == "s01", "strict": slot == "s02",
            "gallery": raw["gallery"], "assessment": raw["assessment"], "native_receipt": native,
            "product": raw["product"], "configuration": raw["actual_config"], "asset": source["blend"],
            "object_name": source["object_name"], "photos": {view: source["views"][view]["file"]
                                                              for view in ("front", "oblique")},
            "native_preview": raw.get("preview"), "native_revert": raw.get("revert")}


def mount(item):
    actual = BASE_MOUNT(item)
    actual["session"] = f"appearance-100-{item['slot']}"
    if item["strict"]:
        actual["operations"] = [op for op in actual["operations"] if op != "commit"]
    return actual


def comparison_report(reply):
    return reply["surround_reference"]


def picture_proof(body):
    report = comparison_report(body)
    items = report["originals_delivery"]["files"]
    return {row["role"]: pin(row["path"]) for row in items}


def equivalent_views(a, b):
    return all(comparison_report(a)["views"][role]["regions"] == comparison_report(b)["views"][role]["regions"]
               for role in ("front", "oblique"))


def replay(leaf, lane, ask, key, tag, gallery=None):
    value, receipt = BASE_REPLAY(leaf, lane, ask, key, tag, gallery)
    if key == "assessment":
        _, _, prior, media = stock.real_receipt(lane["assessment"])
        need(equivalent_views(value, prior) and len(media) == len(receipt["media"]) == 3,
             "Actual App did not reproduce the ordinary six-part colour forecast")
        views = picture_proof(value)
        matched = picture_proof(prior)
        need(set(views) == set(matched) and len(views) == 6
             and all(views[role]["sha256"] == matched[role]["sha256"] for role in views),
             "Actual App delivered different native comparison pictures")
        for item in views.values():
            stock.prior.png(item)
        receipt["actual_links"] = views
    return value, receipt


def gate(file, awaited, recognized, formal):
    approval = pin(file)
    need(approval["sha256"] == awaited, "Authorization digest differs")
    evidence = read(owned(approval, CONSUMER))
    need(evidence["slot"] == recognized["slot"] and evidence["product"] == recognized["product"] and
         evidence["native"] == recognized["native_receipt"] and evidence["prompt"] == PROMPTS[recognized["slot"]]
         and evidence["independent_ordinary_engineering_eligible"] is True,
         "Frozen ordinary route not actually eligible")
    checked(evidence["independent_evidence"])
    if not formal:
        return None, approval
    need(not (CONSUMER / f"FORMAL_CLAIM_{recognized['slot']}.json").exists(),
         "The only natural turn already reached the actual send boundary")
    path = owned(evidence["app_preflight"], CONSUMER)
    prior = read(path)
    need(prior["status"] == "client_preflight_pass" and prior["candidate"] == recognized["product"]
         and prior["count_actual_turns"] == 0 and not prior.get("submission_audit_failed")
         and read(path.parent / "OWNED_INPUT.json")["cases"]["holdout"] == mount(recognized)
         and stock.prior.was_closed(path.parent, prior), "Actual App did not qualify this exact lane")
    return prior, approval


def check_app(leaf, item, result):
    need(result["count_actual_turns"] == 0 and not result.get("submission_audit_failed")
         and result["native_before"] == result["native_after"] and result["texture_before"] == result["texture_after"]
         and stock.prior.was_closed(leaf, result), "Actual App preflight changed state, model count or owned closure")
    plain = result["preflight"]["ordinary_readonly_replays"][-1]
    for png in plain["actual_links"].values():
        stock.prior.png(png)
    attempts = [audit.legacy.operation(leaf, record, record["wire_sent_ns"]) for record in audit.legacy.meters(leaf)]
    expect = [stock.ASSESS, stock.ASSESS]
    if not item["strict"]:
        expect += [stock.PREVIEW, "view_preview", "review", "revert"]
    need([event["op"] for event in attempts] == expect, "Actual operation path differs from fixed preflight")
    return {"actual_app_result": pin(leaf / "RESULT.json"), "actual_business": attempts,
            "forecast_originals_open_after_exit": plain["actual_links"],
            "no_model": True, "strict": item["strict"], "wall_ns": result["wall_ns"],
            "closes": audit.legacy.actual_liveness(leaf, result)}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=("s01", "s02"), required=True)
    cli.add_argument("--native", type=Path, required=True)
    cli.add_argument("--go", type=Path, required=True)
    cli.add_argument("--approved-go-sha256", required=True)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a fresh private App generation")
    item = lane(pin(args.native), args.slot)
    formal = args.phase == "formal"
    ready, permit = gate(args.go, args.approved_go_sha256, item, formal)
    leaf = CONSUMER / args.generation / args.slot
    with patch.multiple(stock, ROOT=ROOT, CYCLE=CYCLE, CONSUMER=CONSUMER, PROMPT=PROMPTS[args.slot],
                        mount=mount, replay=replay, ROLES=ROLES):
        result = stock.execute(leaf, item, formal, ready, permit)
    if not formal and result["status"] == "client_preflight_pass":
        print(put(leaf / "APP_ZERO_MODEL_ATTESTATION.json", check_app(leaf, item, result)), flush=True)
    raise SystemExit(int(result["status"] != ("turns_completed" if formal else "client_preflight_pass")))
