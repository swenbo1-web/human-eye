"""Reuse the ordinary 094 App, its real relay and the 100 original wire qualification."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import secrets
import subprocess
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path[:0] = [str(VERIFY / "m6_plugin_colour_surround_reference_100/consumer"), str(HERE.parent / "engineering")]
import app100 as old
import ordinary101 as ordinary
import carrier101


stock, audit = old.stock, old.audit
ROOT, CYCLE, CONSUMER = ordinary.ROOT, ordinary.CYCLE, ordinary.ROOT / "consumer"
PLAN = CONSUMER / "INPUT_FROZEN.json"
PLANNING = "b78e92bf0c46cf9c3b649015112346863144b60a"
PRODUCT = "144c8cc57dbdebe6d6ad38fcdd9634f6c7308291"
CONTRACT = "docs/M6_PLUGIN_COLOUR_PROTECTION_CHOICE_101_TASK.md"
need, pin, put, read, checked = stock.need, stock.pin, stock.put, stock.read, stock.checked


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def material():
    text = subprocess.check_output(["git", "show", f"{PLANNING}:{CONTRACT}"], cwd=HERE).decode("utf-8")
    suffix, = re.findall(r'^\s*“(请保持周围皮肤本身[^”]+)”\s*$', text, flags=re.M)
    source = read(ordinary.PUBLIC)["cases"]["texture"]
    roles = ("front", "oblique")
    photos = [source["views"][role]["file"] for role in roles]
    for photo in photos:
        stock.prior.png(photo)
    prompts, original = [], []
    for slot in ("s01", "s02"):
        leaf = ordinary.PRIOR_FORMAL / slot
        prompt, photo = pin(leaf / "turn_1/PROMPT.json"), pin(leaf / "ACTUAL_MODEL_USER_IMAGES.json")
        request = read(checked(prompt))
        need(request["model"] == "gpt-5.6-sol" and request["effort"] == "medium", "Changed model settings")
        need([row["sha256"] for row in read(checked(photo))["attachments"]] ==
             [row["sha256"] for row in photos], "Expected the actual 100 two-view originals")
        first, = request["input"]
        prompts.append(first["text"])
        original.append({"submitted": prompt, "actual_images": photo})
    prompts.append(prompts[0] + suffix)
    return dict(contract=CONTRACT, commit=PLANNING, task_utf8_sha256=digest(text), source=original,
                prompts=prompts, user_utf8_sha256=[digest(t) for t in prompts], photos=photos,
                model="gpt-5.6-sol", effort="medium", cap=18, seconds=480, trials=1,
                authorities=[sorted(stock.OPS), sorted(stock.OPS - {"commit"}), sorted(stock.OPS)],
                preflight_actions=["retain", "strict", "strict"])


def frozen():
    data = read(PLAN)
    need(data["manifest"] == material() and len(set(data["slots"])) == 3, "Changed registered input")
    return data


def lane(index, native, plan):
    slot = plan["slots"][index]
    raw = read(old.owned(native, ROOT / "engineering"))
    source = read(ordinary.PUBLIC)["cases"]["texture"]
    expected = "strict_pretrial_refusal" if index == 1 else "trial_saved_verified"
    need(raw["case"] == "texture" and raw["asset"] == source["blend"] and raw["status"] == expected
         and raw["source_unchanged"] and raw["owned_close"]["process_reaped"]
         and not raw["owned_close"]["released_port"]["any_listener"], "Native path did not qualify")
    need(read(checked(raw["product"]))["product"]["commit"] == PRODUCT, "Different candidate")
    request, failure, result, _ = stock.real_receipt(raw["assessment"])
    boxes = read(ordinary.PUBLIC)["boxes"]
    need(request["box"] == boxes["s02" if index == 1 else "s01"] and not failure and
         request["compare_surround_reference"] is True and not request.get("preserve_outside_photo_pixels")
         and result["protection_choice"]["selected"] is None, "Expected neutral ordinary measurement")
    return {"slot": slot, "case_key": "texture", "positive": True, "strict": index == 1,
            "preflight_step": plan["manifest"]["preflight_actions"][index],
            "gallery": raw["gallery"], "assessment": raw["assessment"], "native_receipt": native,
            "product": raw["product"], "configuration": raw["actual_config"], "asset": source["blend"],
            "object_name": source["object_name"], "photos": {k: source["views"][k]["file"] for k in ("front","oblique")},
            "native_preview": raw.get("preview"), "operations": plan["manifest"]["authorities"][index]}


def mount(item):
    actual = old.BASE_MOUNT(item)
    actual.update(session=f"appearance-{item['slot']}", operations=item["operations"])
    return actual


def decision(leaf, item, ask, owner, assessment):
    subject = item["object_name"]
    before = stock.texture(leaf, owner, subject, "BEFORE_APP_COLOUR_TRIAL")
    choice = assessment["protection_choice"]
    need(assessment["status"] == "appearance_assessed" and assessment.get("writes", 0) == 0 and
         not assessment["colour_edit_authorized"] and choice["selected"] is None and
         choice["trial_started"] is False and choice["conditions"]["material_and_improvement"]["met"]
         and not choice["conditions"]["exact_photo"]["met"], "Forecast unexpectedly preselected or changed")
    args, stop = [stock.action(assessment["next_requests"][key], stock.PREVIEW)
                  for key in ("try_colour", "check_strict")]
    need(args["protection"] == "material_and_improvement" and {**args, "protection":"exact_photo"} == stop
         and args["assessment_ref"] == assessment["assessment_ref"], "Protection commands refer to different drafts")
    if item["preflight_step"] == "strict":
        raw, refusal = ask("ACTUAL_EXACT_GUARD", stock.TOOL, stop)
        after = stock.texture(leaf, owner, subject, "AFTER_APP_EXACT_GUARD")
        need(refusal.get("status") == "colour_preview_refused"
             and refusal.get("reason") == "original_light_pixels_changed_outside_box"
             and before == after and not refusal.get("writes", 0), "Strict did not preserve the original")
        return {"strict": True, "result": refusal, "original_native":before, "after":after}
    raw, draft = ask("ACTUAL_COLOUR_TRIAL", stock.TOOL, args)
    _, old_error, old_draft, _ = stock.real_receipt(item["native_preview"])
    need(not raw.get("isError") and not old_error and draft["status"] == old_draft["status"] == "previewed",
         "No actual trial")
    trial = stock.texture(leaf, owner, subject, "ACTIVE_APP_COLOUR_TRIAL")
    need(trial["all_scene_state"] != before["all_scene_state"] and trial["materials"] != before["materials"]
         and trial["geometry_and_normals"] == before["geometry_and_normals"], "Unexpected native trial")
    scope = {"session_id": item["session"], "preview_ref": draft["preview_ref"]}
    raw, view = ask("ACTUAL_COLOUR_FOUR_IMAGES", stock.TOOL, {"op":"view_preview","view_set":"decision", **scope})
    need(not raw.get("isError") and view["preview_ref"] == draft["preview_ref"], "Another draft")
    files = {row["role"]: pin(Path(row["path"])) for row in view["originals_delivery"]["files"] if row["role"] in old.ROLES}
    arrived = stock.prior.images(raw)
    need(set(files) == old.ROLES and all(any(stock.prior.same_bytes(p, i) for i in arrived) for p in files.values()),
         "Missing real same-draft input")
    proposed = old.picture_proof(assessment)
    for role, equivalent in [("front","front"),("target_angle","oblique")]:
        need(stock.prior.same_bytes(files[role+"_preview"], proposed[equivalent+"_candidate"]),
             "Actual draft differs from the registered prediction")
    raw, review = ask("ACTUAL_COLOUR_REVIEW", stock.TOOL, {"op":"review", **scope})
    need(not raw.get("isError") and review["preview_ref"] == draft["preview_ref"], "Missing review")
    save = stock.action(review["next_requests"]["save"], "commit")
    raw, written = ask("ACTUAL_COLOUR_SAVE", stock.TOOL, save)
    need(not raw.get("isError"), "Actual App did not save")
    path, = (leaf / "delivery").glob("*.blend")
    proof = pin(path)
    raw, verification = ask("ACTUAL_COLOUR_VERIFY", stock.TOOL, {"op":"verify_delivery",
        "session_id":item["session"], "operation_id":save["operation_id"]})
    need(not raw.get("isError") and verification.get("verified") and pin(path) == proof,
         "Delivery not verified and immutable")
    return {"strict":False, "preview_ref":draft["preview_ref"], "original_native":before, "active_native":trial,
            "images":files, "operation_id":save["operation_id"], "save":proof, "verified":True}


def attest(leaf, item, result):
    lifecycle = result["preflight"]["ordinary_draft_lifecycle"]
    need(result["count_actual_turns"] == 0 and not result.get("submission_audit_failed")
         and result["texture_before"] == lifecycle["original_native"] and carrier101.same_geometry(result)
         and stock.prior.was_closed(leaf,result), "Zero-model App changed state before explicit protection")
    read_call = result["preflight"]["ordinary_readonly_replays"][-1]
    for proof in [*read_call["actual_links"].values(), *lifecycle.get("images",{}).values()]:
        stock.prior.png(proof)
    attempts = [audit.legacy.operation(leaf, r, r["wire_sent_ns"]) for r in audit.legacy.meters(leaf)]
    expect = [stock.ASSESS, stock.ASSESS, stock.PREVIEW]
    if not lifecycle["strict"]:
        expect += ["view_preview","review","commit","verify_delivery"]
    need([event["op"] for event in attempts] == expect, "Unexpected ordinary path")
    fs = read(leaf / "EFFECTIVE_READONLY.json")["sandbox"]
    need(fs == "read-only", "Different file sandbox")
    return {"app":pin(leaf / "RESULT.json"), "actual_business":attempts, "fs_sandbox":fs,
            "query_only":True, "editable_ops":item["operations"], "strict_selected":lifecycle["strict"],
            "forecast_links":read_call["actual_links"], "trial_links":lifecycle.get("images"),
            "delivery":lifecycle.get("save"), "wall_ns":result["wall_ns"], "closes":audit.legacy.actual_liveness(leaf,result)}


def main():
    cli = ArgumentParser()
    cli.add_argument("phase", choices=("freeze","preflight","formal"))
    cli.add_argument("index", nargs="?", type=int, choices=[1,2,3])
    cli.add_argument("--native", type=Path)
    cli.add_argument("--ready", type=Path)
    cli.add_argument("--go")
    cli.add_argument("--generation", default="p001")
    args = cli.parse_args()
    if args.phase == "freeze":
        CONSUMER.mkdir(parents=True, exist_ok=True)
        print(put(PLAN, {"manifest":material(), "slots":[secrets.token_hex(4) for _ in range(3)]}))
        return
    plan = frozen()
    index = args.index-1
    item = lane(index, pin(args.native), plan)
    formal = args.phase == "formal"
    ready = None
    approval = {"frozen":pin(PLAN), "native":item["native_receipt"]}
    need(re.fullmatch(r"m[0-9]+" if formal else r"p[0-9]+", args.generation), "Use a fresh owned generation")
    if formal:
        path = old.owned(pin(args.ready), CONSUMER)
        ready = read(path)
        evidence = pin(CONSUMER / "QUALIFICATION.json")
        need(evidence["sha256"] == args.go and read(checked(evidence))["verified"][index] == pin(path),
             "Missing independently authorized App evidence")
        need(not (CONSUMER / f"FORMAL_CLAIM_{item['slot']}.json").exists() and
             all((CONSUMER / f"FORMAL_CLAIM_{slot}.json").exists() for slot in plan["slots"][:index]),
             "Attempted another model submission or wrong order")
        verification = read(checked(evidence))
        attested = read(checked(verification["app_evidence"][index]))
        if index == 0:
            from qualify101 import revised_save
            need(revised_save(path.parent) == attested["actual_recheck"], "Real save check failed")
        else:
            need(ready["status"] == "client_preflight_pass", "Strict path did not qualify")
        need(attested["app"] == pin(path) and ready["candidate"] == item["product"]
             and ready["count_actual_turns"] == 0 and not ready.get("submission_audit_failed")
             and read(path.parent / "OWNED_INPUT.json")["cases"]["holdout"] == mount(item)
             and stock.prior.was_closed(path.parent, ready), "Different ordinary App qualification")
        approval.update(ready=pin(path), qualification=evidence)
    leaf = CONSUMER / args.generation / item["slot"]
    with patch.multiple(stock, ROOT=ROOT, CYCLE=CYCLE, CONSUMER=CONSUMER,
                        PROMPT=plan["manifest"]["prompts"][index], mount=mount, replay=old.replay,
                        carrier_execute=carrier101.execute, qualify_positive=decision, ROLES=old.ROLES):
        result = stock.execute(leaf, item, formal, ready, approval)
    if not formal and result["status"] == "client_preflight_pass":
        print(put(leaf / "APP_ZERO_MODEL_ATTESTATION.json", attest(leaf, item, result)), flush=True)
    return int(result["status"] != ("turns_completed" if formal else "client_preflight_pass"))


if __name__ == "__main__":
    raise SystemExit(main())
