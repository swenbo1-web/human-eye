"""Run skin appearance through ordinary App with the fixed private allowance."""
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
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_restoration_reference_choice_092/consumer"))
sys.path.insert(0, str(HERE.parent / "engineering"))
import app092 as prior
from carrier094 import execute as carrier_execute
from relay094 import ASSESS, OPS, PREVIEW, local_args


CYCLE = "M6-PLUGIN-SKIN-APPEARANCE-LAYER-094"
ROOT = prior.ROOT.with_name(CYCLE)
CONSUMER = ROOT / "consumer"
PROMPT = (HERE / "PROMPT.txt").read_text(encoding="utf-8").rstrip("\n")
PLANNING = "247395b9e"
SOURCE_PATH = "verification/m6_skin_appearance_layer_094/SOURCE.json"
SOURCE = sha256(subprocess.check_output(["git", "show", f"{PLANNING}:{SOURCE_PATH}"], cwd=HERE)).hexdigest()
TOOL = prior.inherited.TOOL
ROLES = {"front_before", "front_preview", "target_angle_before", "target_angle_preview",
         "portrait_before", "portrait_preview"}
need, pin, put, read, checked = prior.need, prior.pin, prior.put, prior.read, prior.checked
SLOTS = {"s01": {"texture"}, "s02": {"normals", "light"}}


def owned(path, parent=CONSUMER):
    actual = Path(path).resolve(strict=True)
    need(actual.is_file() and actual.is_relative_to(parent.resolve(strict=True)), "Evidence escapes the owned 094 scope")
    return actual


def load_lanes(path):
    value = read(owned(path))
    need(value["planning_source_sha256"] == SOURCE and value["prompt"] == PROMPT, "The frozen 094 source or prompt changed")
    need(set(value["lanes"]) <= SLOTS.keys(), "Unexpected or duplicate formal lane")
    for slot, lane in value["lanes"].items():
        need(lane["case_key"] in SLOTS[slot] and lane["slot"] == slot and lane["positive"] == (slot == "s01"),
             "The real case differs from the predefined positive or confusion control")
        for item in ("asset", "product", "configuration", "native_receipt", "gallery", "assessment"):
            checked(lane[item])
        for photo in lane["photos"].values():
            prior.png(photo)
        for item in ("native_preview", "native_revert"):
            if lane.get(item):
                checked(lane[item])
    return value


def mount(lane):
    return {**lane, "case": "artec", "specimen": "holdout", "arm": "B", "editable": True,
            "operator_m4": False, "new_strokes": 1, "reviewed_draft_decision": False,
            "session": f"appearance-094-{lane['slot']}", "continuation_actions": False,
            "observation_to_trial": False, "reinspection": False, "cap": 18, "window_ns": 480_000_000_000,
            "operations": sorted(OPS), "registration": {"object_name": lane["object_name"]}}


def texture(leaf, owner, subject, label):
    from native_state094 import capture, without_appearance

    frame = capture(owner, leaf, label, subject)
    keys = frame["meshes"][subject]
    native = without_appearance(frame)
    return {"all_scene_state": sha256(json.dumps(frame, sort_keys=True).encode()).hexdigest(),
            "geometry_and_normals": sha256(json.dumps(native, sort_keys=True).encode()).hexdigest(),
            "materials": keys["materials"]}


def real_receipt(path):
    data = read(checked(path))
    if "value" in data:
        return data["request"], data["is_error"], data["value"], data["images"]
    raw = data["reply"]
    return data["request"], raw.get("isError", False), data["body"], prior.images(raw)


def replay(leaf, lane, ask, key, tag, gallery=None):
    request, error, body, images = real_receipt(lane[key])
    request = {**request, "session_id": lane["session"]}
    if gallery is not None:
        request["picture_ref"] = gallery["photos"]["front"]["picture_ref"]
        if "reference_id" in request:
            request["reference_id"] = gallery["reference"]["id"]
    raw, actual = ask(tag, TOOL, request)
    found = prior.images(raw)
    need(raw.get("isError", False) == error and actual["status"] == body["status"] and
         [v["sha256"] for v in found] == [v["sha256"] for v in images] and not actual.get("writes", 0),
         "The ordinary App did not reproduce the native read, coverage or original PNGs")
    # Opaque identifiers bind to this App session, while measured values must agree exactly.
    stable = ("classification", "diagnosis", "layer", "cause", "layers", "coverage", "reason", "edit_eligible", "eligible_texels")
    fields = {field: actual[field] for field in stable if field in actual}
    need(all(fields[k] == body.get(k) for k in fields), "Ordinary App changed an independently witnessed measurement")
    return actual, {"label": key, "native_receipt": lane[key], "app_receipt": pin(leaf / (tag + ".json")),
                    "status": actual["status"], "fields": fields, "media": found}


def action(value, operation):
    need(isinstance(value, dict) and value.get("tool", TOOL) == TOOL, "Expected genuine executable next request")
    arguments = value.get("arguments", value)
    need(arguments.get("op") == operation, "Returned ordinary operation is not the intended action")
    return arguments


def qualify_positive(leaf, lane, ask, owner, assessment):
    before = texture(leaf, owner, lane["object_name"], "BEFORE_APP_COLOUR_TRIAL")
    args = action(assessment["next_requests"]["try_colour"], PREVIEW)
    raw, preview = ask("ACTUAL_COLOUR_TRIAL", TOOL, args)
    _, old_error, old_preview, _ = real_receipt(lane["native_preview"])
    need(not raw["isError"] and not old_error and preview["status"] == old_preview["status"],
         "The actual App did not perform the independently proven colour trial")
    trial = texture(leaf, owner, lane["object_name"], "ACTIVE_APP_COLOUR_TRIAL")
    need(trial["all_scene_state"] != before["all_scene_state"] and trial["materials"] != before["materials"] and
         trial["geometry_and_normals"] == before["geometry_and_normals"], "The visible texture trial did not actually change just the edit layer")
    ident = preview["preview_ref"]
    scope = {"session_id": lane["session"], "preview_ref": ident}
    raw, view = ask("ACTUAL_COLOUR_FOUR_IMAGES", TOOL, {"op": "view_preview", "view_set": "decision", **scope})
    need(not raw["isError"] and view["preview_ref"] == ident, "Received another colour draft's view")
    files = {row["role"]: pin(Path(row["path"])) for row in view["originals_delivery"]["files"] if row["role"] in ROLES}
    arrived = prior.images(raw)
    need(set(files) == ROLES and all(any(prior.same_bytes(item, image) for image in arrived) for item in files.values()),
         "Actual App did not receive all four genuine same-draft PNGs")
    raw, reviewed = ask("ACTUAL_COLOUR_REVIEW", TOOL, {"op": "review", **scope})
    need(not raw["isError"] and reviewed["preview_ref"] == ident, "Actual App review did not preserve draft identity")
    _, old_error, old_revert, _ = real_receipt(lane["native_revert"])
    raw, restored = ask("ACTUAL_COLOUR_REVERT", TOOL, {"op": "revert", **scope})
    after = texture(leaf, owner, lane["object_name"], "AFTER_APP_COLOUR_REVERT")
    need(not raw["isError"] and not old_error and restored["status"] == old_revert["status"]
         and before == after, "Actual App revert failed to restore original colours and native state")
    return {"actual_reversible_trial": True, "preview_ref": ident, "images": files,
            "original_native": before, "active_native": trial, "reverted_native": after}


def execute(leaf, lane, formal, ready=None, plan=None):
    lane = mount(lane)
    owner = {}
    inherited = prior.inherited
    attachments = []
    dispatch = inherited.carrier.dispatch
    base_route = inherited.relay089.command
    grant_module = inherited.relay.stock.m6.existing.baseline.prior.earlier
    base_grant_check = grant_module.permitted

    def configure(folder, private, *args):
        owner["private"] = private
        return prior.actual_config(folder, private, *args)

    def qualify(folder, item, ask, **_):
        discovery, gallery = replay(folder, item, ask, "gallery", "ACTUAL_COLOUR_GALLERY")
        assessment, measured = replay(folder, item, ask, "assessment", "ACTUAL_LAYER_ASSESSMENT", discovery)
        need(all(any(prior.same_bytes(photo, found) for found in gallery["media"])
                 for photo in item["photos"].values()), "Real App photo gallery omitted current originals")
        result = {"ordinary_readonly_replays": [gallery, measured]}
        if item["positive"]:
            result["ordinary_draft_lifecycle"] = qualify_positive(folder, item, ask, owner["private"], assessment)
        else:
            need(not assessment.get("next_requests", {}).get("try_colour"), "The registered confusion control received a texture trial")
        return result

    def catalog(table, item):
        need(len(table) == 7 and TOOL in table, "The real seven ordinary tools were not returned")
        schema = table[TOOL]["inputSchema"]["properties"]["op"]
        need(set(item["operations"]) <= set(schema.get("enum", [schema.get("const")])),
             "The ordinary catalogue omitted its actual colour operations")

    def stage(folder, item):
        front, note = prior.stage_attachments(folder, item)
        attachments.extend(note["files"])
        return front, note

    def dispatch_two_originals(folder, app, opened, table, ledger, private, result, questions, lock, meter, image):
        send = app.send_request

        def send_exact(method, params):
            if method == "turn/start":
                first, second = attachments
                need(params["input"][-1] == {"type": "localImage", "path": first["path"]},
                     "The actual App did not attach the frozen current front")
                params = {**params, "input": [*params["input"], {"type": "localImage", "path": second["path"]}]}
                put(CONSUMER / f"FORMAL_CLAIM_{lane['slot']}.json",
                    {"slot": lane["slot"], "approval": plan, "single_dispatch": True,
                     "post_intent_ns": perf_counter_ns()})
            return send(method, params)

        with patch.object(app, "send_request", send_exact):
            return dispatch(folder, app, opened, table, ledger, private, result, questions, lock, meter, image)

    def route(work, config, python, server, mode):
        wire = base_route(work, config, python, server, mode)
        wire["args"][4] = str(HERE / "relay094.py")
        return wire

    def grant_check(packet, operations):
        if packet.get("name") == TOOL:
            return local_args(packet.get("arguments"), operations, editable=True)
        return base_grant_check(packet, operations)

    with (patch.multiple(prior, ROOT=ROOT, PROMPT=PROMPT),
          patch.multiple(inherited, ROOT=ROOT, BRIDGE={**inherited.BRIDGE, "cycle_id": CYCLE},
                         configure=configure, qualify=qualify, stage_front=stage, PROMPTS=(PROMPT, "")),
          patch.object(inherited.prior, "scope", lambda _: set(lane["operations"])),
          patch.object(inherited.MODE.old.prior, "check_catalog", lambda table, _: catalog(table, lane)),
          patch.object(inherited.carrier, "dispatch", dispatch_two_originals),
          patch.object(inherited.relay089, "command", route),
          patch.object(grant_module, "permitted", grant_check),
          patch.object(inherited.old_app, "submitted", lambda folder, row, *_:
                       prior.check_submit(folder, row.get("opened"), attachments, formal)),
          patch.object(inherited.MODE, "actual_attachment",
                       lambda folder, _: prior.actual_model_user_images(folder, attachments))):
        result = carrier_execute(inherited, leaf, "holdout", lane, "formal" if formal else "preflight", ready, plan, texture)
    if formal:
        from cost079 import tally as cost_tally
        from receipt086 import tally as stock_tally

        if (leaf / "BUDGET.sqlite").is_file():
            put(leaf / "FORMAL_STOCK_AND_CLOCKS.json", stock_tally(leaf, result))
            put(leaf / "COSTS.json", cost_tally(leaf))
    return result


def gate(path, digest, lane_path, lane):
    approval = read(owned(path))
    need(pin(path)["sha256"] == digest and approval["plan"] == pin(lane_path) and
         approval["slot"] == lane["slot"] and approval["formal_questions"] == 1 and approval["prompt"] == PROMPT,
         "This precise frozen case and ordinary model turn lacks its authenticated GO")
    need(not (CONSUMER / f"FORMAL_CLAIM_{lane['slot']}.json").exists(),
         "This actual natural case already reached the send boundary")
    proof = checked(approval["independent_gate"])
    need(bool(read(proof)["natural_eligible"]) and dict(read(proof)["native_receipt"]) == lane["native_receipt"],
         "The same native ordinary study has no independent App candidacy")
    result_file = owned(checked(approval["app_preflight"]))
    result = read(result_file)
    need(result["status"] == "client_preflight_pass" and result["candidate"] == lane["product"] and
         result["count_actual_turns"] == 0 and not result.get("submission_audit_failed") and
         read(result_file.parent / "OWNED_INPUT.json")["cases"]["holdout"] == mount(lane) and
         prior.was_closed(result_file.parent, result), "This exact new App lane has not qualified without a model")
    return result, pin(path)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=tuple(SLOTS), required=True)
    cli.add_argument("--plan", type=Path, required=True)
    cli.add_argument("--go", type=Path)
    cli.add_argument("--approved-go-sha256")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Some other case would overwrite its real App records")
    lane = load_lanes(args.plan)["lanes"][args.slot]
    formal = args.phase == "formal"
    ready, order = gate(args.go, args.approved_go_sha256, args.plan, lane) if formal else (None, None)
    leaf = CONSUMER / args.generation / args.slot
    actual = execute(leaf, lane, formal, ready, order)
    return int(not (actual["status"] == ("turns_completed" if formal else "client_preflight_pass") and
                   actual["count_actual_turns"] == int(formal) and not actual.get("submission_audit_failed") and
                   prior.was_closed(leaf, actual)))


if __name__ == "__main__":
    raise SystemExit(main())
