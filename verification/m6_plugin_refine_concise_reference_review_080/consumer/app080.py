"""Run true App qualifications and the three fixed 080 two-turn cells."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import re
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_regional_reference_check_079" / "consumer"))
import app079 as old
from qualify_arms079 import qualification_identity, verify_lane
import relay080 as relay
from replay080 import ROOT

A_COMMIT = "fe554235c10eeb1886dbb59dff4c514f9477d855"
ORDER = ("artec_A", "artec_B", "wind_B")
QUESTIONS = old.QUESTIONS
CAP, WINDOW_NS = relay.CAP, old.WINDOW_NS
TOOL, legacy = old.TOOL, old.legacy
need, pin, put, read, checked, cleaned = old.need, old.pin, old.put, old.read, old.checked, old.cleaned
BASELINE = ROOT / "product_079/PRODUCT.json"
GALLERY = ROOT / "fixture/GALLERY.json"


def ordinary_rows(selected):
    case = read(checked(selected["gallery"]))["cases"][selected["case"]]
    return [{"image_ref": view["image_ref"], "source": source, "role": role, "file": view["file"]}
            for source, entry in case["sources"].items() for role, view in entry["views"].items()]


def check_images(raw, body, refs, expected):
    images = [block for block in raw.get("content", ()) if block["type"] == "image"]
    rows = {row["image_ref"]: row for row in body["originals"]}
    need(set(rows) == refs and set(expected) == refs, "Compact packet omitted/wrongly named an original source")
    need(len(images) == len(expected), "Missing or duplicated actual original image")
    received = []
    for ref, source in expected.items():
        row = rows[ref]
        block = raw["content"][row["content_index"]]
        PNG = b64decode(block["data"], validate=True)
        external = checked(source["file"])
        link = row["original_link"]
        markdown = re.fullmatch(r"\[[^\]\n]+\]\(<?([^)<>\r\n]+)>?\)", link)
        delivery = Path(unquote(markdown.group(1) if markdown else link)).resolve(strict=True)
        need(block["type"] == "image" and block["mimeType"] == "image/png"
             and tuple(row["size"]) == (1440, 1440) and row["sha256"] == source["file"]["sha256"]
             and sha256(PNG).hexdigest() == row["sha256"] and PNG == external.read_bytes() and delivery == external.resolve() and
             row["source"] == source["source"] and row["role"] == source["role"],
             "Actual App original bytes, size or source do not match ordinary source catalogue")
        received.append({"image_ref": ref, "source": source["source"], "role": source["role"],
                         "content_index": row["content_index"], "file": source["file"], "png_bytes": len(PNG),
                         "original_link": row["original_link"]})
    text = sum(len(block["text"].encode("utf8")) for block in raw["content"] if block["type"] == "text")
    return {"body_bytes": text, "png_bytes": sum(row["png_bytes"] for row in received), "actual_images": received}


def preflight(leaf, ask, selected, smoke):
    need(not smoke, "080 reuses the actual unchanged two-turn test")
    case, arm, session = (selected[k] for k in ("case", "arm", "session"))
    rows = ordinary_rows(selected)
    boxes = old.boxes_from_gallery(rows, case)
    roles = {_view for _, _view, _ in old.BOXES[case]}
    originals = {row["image_ref"]: row for row in rows if row["role"] in roles}
    keys = {row["image_ref"]: row for row in rows}
    pick = read(old.previous.PREVIOUS / "OPERATOR_PICKS.json")[case]
    feature = "cheekward_slope" if case == "wind" else pick["feature"]
    request = legacy.request("compare_reference", session, **boxes, feature=feature,
                             preserve=["lower_lid", "contralateral_eye", "other_skin"])
    aliases = {side: {"source": keys[selection["image_ref"]]["source"],
                      "view": keys[selection["image_ref"]]["role"], "box": selection["box"]}
               for side, selection in boxes.items()}
    alias_request = legacy.request("compare_reference", session, **aliases, feature=feature)
    cold_by_alias = arm == "B" and case == "wind"
    cold_tag = "UNRECEIVED_SOURCE_VIEW_ALIASES" if cold_by_alias else "UNRECEIVED_EXACT_IMAGE_REFS"
    cold_raw, cold = ask(cold_tag, TOOL, alias_request if cold_by_alias else request)
    summary = {"cold_case": pin(leaf / (cold_tag + ".json"))}
    if arm == "A":
        need(cold_raw["isError"] and cold["error"] == "guided_reference_read_exact_original_images_first",
             "079 arm did not reproduce the real cold original requirement")
        views = old.prior.gallery_check(ask, session, pick)
        legacy.successful(ask("APP_FROZEN_BOXES", TOOL, request), "077→079 ordinary regional comparison")
    else:
        need(not cold_raw["isError"] and cold["status"] == "regional_reference_compared" and cold["writes"] == 0,
             "080 could not produce a read-only cold combined result")
        measure = check_images(cold_raw, cold, set(originals), originals)
        limit = read(ROOT / "consumer/PROMPT_AND_BODY_BUDGET.json")["cases"][case]["maximum_short_body_bytes"]
        summary["cold_exact_measurement"] = {**measure, "body_budget_bytes": limit,
                                             "within_body_budget": measure["body_bytes"] <= limit}
        alias_raw, alias = ask("APP_FROZEN_BOXES", TOOL, request if cold_by_alias else alias_request)
        need(not alias_raw["isError"] and alias["status"] == "regional_reference_compared" and alias["writes"] == 0 and
             not [part for part in alias_raw["content"] if part["type"] == "image"] and
             alias["target"] == cold["target"] and alias["reference"] == cold["reference"],
             "Current source/view aliases altered known measurements or silently duplicated already-delivered PNGs")
        retry_raw, retry = ask("EXPLICIT_ORIGINAL_REPEAT", TOOL, {**alias_request, "include_originals": True})
        summary["explicit_original_repeat"] = check_images(retry_raw, retry, set(originals), originals)
        detailed = legacy.successful(ask("EXPLICIT_POINTS", TOOL, {**request, "measurement_detail": "points"}),
                                     "explicit original regional detail")
        need(detailed["status"] == "regional_reference_compared" and detailed["writes"] == 0 and
             detailed["target"]["coverage"] == cold["target"]["coverage"] and
             detailed["reference"]["coverage"] == cold["reference"]["coverage"],
             "Explicit full point evidence changed the measured denominator")
        if case == "wind":
            need(cold["repair_direction"]["status"] == "unknown",
                 "Missing cross-version evidence incorrectly licensed a repair direction")
        views = old.prior.gallery_check(ask, session, pick)
    point = old.prior.test_relation(ask, session, views, pick)
    return {**summary, "point": point, "box_reply": pin(leaf / "APP_FROZEN_BOXES.json"),
            "gallery": [{k: row[k] for k in ("source", "role", "size", "sha256")} for row in views]}


def run_cell(leaf, slot, selected, phase, ready=None, plan=None):
    with patch.multiple(old, ROOT=ROOT, relay=relay, qualifications=preflight):
        return old.run_cell(leaf, slot, selected, phase, ready, plan)


def configurations(cand):
    gallery = pin(GALLERY)
    return {slot: old.lane(*slot.split("_"), BASELINE if slot.endswith("_A") else cand, gallery) for slot in ORDER}


def controller_sources():
    inherited = old.meter_pins()
    return {**inherited, "app080.py": pin(Path(__file__)), "relay080.py": pin(Path(relay.__file__))}


def verify_calibration():
    setup = read(ROOT / "consumer/counter_replay_002/SUMMARY.json")
    need(setup["status"] == "passed" and setup["display_change_only"]["sha256"] == pin(Path(relay.__file__))["sha256"]
         and set(setup["historical_cap_replay"]) == {"artec_A", "artec_B"},
         "Actual 079 eighteenth/nineteenth dispatch and cross-turn proof not qualified")
    for row in setup["historical_cap_replay"].values():
        checked(row)
    checked(setup["inherited_real_q2_no_new_turn"])
    return pin(ROOT / "consumer/counter_replay_002/SUMMARY.json")


def preflight_plan(out, args):
    candidate = read(args.candidate)["product"]["commit"]
    need(candidate != A_COMMIT and read(args.engineering)["status"] == "passed", "Exact final native candidate must qualify")
    works = configurations(args.candidate)
    plan = {"order": list(ORDER), "questions": QUESTIONS, "meter": controller_sources(),
            "budget": {"calls": CAP, "shared_ns": WINDOW_NS}, "engineering": pin(args.engineering),
            "replay_and_actual_q2": verify_calibration(), "cases": works}
    return plan, put(out / "PLAN.json", plan)


def summarize(out, plan, slots, identity, phase):
    reports = {k: read(checked(v)) for k, v in slots.items()}
    state = "client_preflight_pass" if phase == "preflight" else "turns_completed"
    passed = all(row["status"] == state for row in reports.values()) and set(reports) == set(ORDER)
    if phase == "preflight":
        passed = passed and identity is not None
    put(out / "SUMMARY.json", {"status": "passed" if passed else "partial_or_failed", "slots": slots, "plan": pin(plan),
                              "unlaunched": [slot for slot in ORDER if slot not in slots], "verified_common_app": identity,
                              "actual_turns": sum(row["count_actual_turns"] for row in reports.values())})
    return passed


def run(args):
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a new, single-component private generation")
    need(read(BASELINE)["product"]["commit"] == A_COMMIT, "Wrong fixed contemporaneous control")
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    if args.phase == "baseline":
        selected = old.lane("artec", "A", BASELINE, pin(GALLERY))
        report = run_cell(out / "artec_A", "artec_A", selected, "preflight")
        return report["status"] == "client_preflight_pass" and cleaned(out / "artec_A", report)
    if args.phase == "candidate_stage":
        need(read(args.candidate)["product"]["commit"] != A_COMMIT, "B stage got original control")
        works = configurations(args.candidate)
        staged = {}
        for slot in ("artec_B", "wind_B"):
            report = run_cell(out / slot, slot, works[slot], "preflight")
            staged[slot] = pin(out / slot / "RESULT.json")
            if not cleaned(out / slot, report):
                break
        passed = len(staged) == 2 and all(read(checked(row))["status"] == "client_preflight_pass" for row in staged.values())
        put(out / "STAGED.json", {"status": "passed" if passed else "partial_or_failed", "staged": staged,
                                 "candidate": pin(args.candidate), "unlaunched": [s for s in ORDER[1:] if s not in staged]})
        return passed
    if args.phase == "preflight":
        plan, plan_pin = preflight_plan(out, args)
        slots = {"artec_A": verify_lane(args.retained_A, plan["cases"]["artec_A"], "artec_A")}
        for slot, retained in (("artec_B", args.retained_B), ("wind_B", args.retained_wind)):
            if retained:
                slots[slot] = verify_lane(retained, plan["cases"][slot], slot)
                continue
            report = run_cell(out / slot, slot, plan["cases"][slot], "preflight", plan=plan_pin)
            slots[slot] = pin(out / slot / "RESULT.json")
            if not cleaned(out / slot, report):
                break
        reports = {slot: read(checked(row)) for slot, row in slots.items()}
        identity = None
        if set(reports) == set(ORDER) and all(r["status"] == "client_preflight_pass" for r in reports.values()):
            need(reports["artec_A"]["preflight"]["gallery"] == reports["artec_B"]["preflight"]["gallery"],
                 "Artec App originals differed across the first two arms")
            identity = qualification_identity(reports, slots)
        return summarize(out, out / "PLAN.json", slots, identity, args.phase)
    gate = read(args.preflight)
    plan = read(checked(gate["plan"]))
    visual = read(args.visual)
    need(visual["status"] == "passed" and visual["preflight"] == pin(args.preflight)
         and visual["current_candidate"] == plan["cases"]["wind_B"]["product"]
         and set(visual["cases"]) == {"artec_B", "wind_B"}
         and visual["same_image_bytes_current_app_to_historical_model"] is True
         and visual["current_080_inline_model_intake_proven"] is False
         and read(checked(visual["actual_failed_080_auxiliary_preserved"]))["status"] == "qualification_failed",
         "Exact 080 App carrier to earlier model original equivalence is required")
    need(args.approve and gate["status"] == "passed" and gate["actual_turns"] == 0 and
         plan["meter"] == controller_sources() and plan["order"] == list(ORDER) and
         plan["questions"] == {k: list(v) for k, v in QUESTIONS.items()} and
         plan["budget"] == {"calls": CAP, "shared_ns": WINDOW_NS} and plan["replay_and_actual_q2"] == verify_calibration()
         and read(checked(plan["engineering"]))["status"] == "passed",
         "Formal plan lacks qualified engineering, actual App, frozen wording or reproduced meter")
    need(not (ROOT / "consumer/FORMAL_CLAIM.json").exists(), "Formal sample was already admitted")
    put(ROOT / "consumer/FORMAL_CLAIM.json", {"preflight": pin(args.preflight), "plan": gate["plan"], "app_image_carrier_equivalence": pin(args.visual),
         "auxiliary_visual_failure": visual["actual_failed_080_auxiliary_preserved"],
         "generation": str(out)})
    plan_pin = put(out / "PLAN.json", plan)
    slots = {}
    for slot in ORDER:
        ready = read(checked(gate["slots"][slot]))
        need(ready["status"] == "client_preflight_pass" and ready["count_actual_turns"] == 0, "Actual App arm not qualified")
        report = run_cell(out / slot, slot, plan["cases"][slot], "formal", ready, plan_pin)
        slots[slot] = pin(out / slot / "RESULT.json")
        if not cleaned(out / slot, report):
            break
    return summarize(out, out / "PLAN.json", slots, None, args.phase)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("baseline", "candidate_stage", "preflight", "formal"))
    cli.add_argument("generation")
    for field in ("candidate", "engineering", "preflight", "retained-A", "retained-B", "retained-wind", "visual"):
        cli.add_argument("--" + field, type=Path)
    cli.add_argument("--approve", action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
