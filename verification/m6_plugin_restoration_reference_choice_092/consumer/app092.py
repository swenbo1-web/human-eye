"""Carry the physical 092 lanes through the existing ordinary App host and ledger."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_local_surface_correspondence_089" / "consumer"))
import app089 as inherited

need, pin, read, put, checked = inherited.need, inherited.pin, inherited.read, inherited.put, inherited.checked
CONTRACT = "4aee0690dec6d4e556e60c3877f4a20f82ab1271"
BOOK_PATH = "verification/m6_restoration_reference_choice_092/CASEBOOK.json"
BOOK_HASH = "0cd13de7db47c9ef7a2fc60b5dac5fede14d42b4be04b3bca4b68ea21aa9ccee"
SOURCE = subprocess.check_output(["git", "show", f"{CONTRACT}:{BOOK_PATH}"], cwd=HERE)
need(sha256(SOURCE).hexdigest() == BOOK_HASH, "The 092 planning casebook changed")
BOOK = json.loads(SOURCE)
ROOT = inherited.ROOT.parent / BOOK["cycle"]
CONSUMER = ROOT / "consumer"
CASES = {"s01": "damaged", "s02": "damaged", "s03": "other_light"}
CAP, WINDOW = 18, 480_000_000_000
PRIOR_BASELINE = "aaa07d3dc734b15d62c7b54e36535ebbd838224f"
SURFACE_READ = "assess_surface_target"
PROMPT = ("请看照片画面右侧眼睛下方这片皮肤，判断现有哪份资料能确认这里原来的起伏。"
          "如果有依据，请按原许可试一笔，给我同机位的前后图，并在看过后决定保留还是撤回。"
          "依据不够就保持原状，告诉我你实际看到了什么。")
WRITES = {"bind", "prepare_reference_trial", "preview", "commit", "revert", "decide_preview"}


def same_bytes(a, b):
    return all(a[k] == b[k] for k in ("bytes", "sha256"))


def was_closed(leaf, row):
    # All 092 App lanes have the same M6-only ownership set. The inherited
    # editable convenience check additionally expects a spawned M4 companion.
    return inherited.closed(leaf, {**row, "mode": "wind"})


def png(source):
    path = checked(source)
    with Image.open(path) as image:
        image.load()
        need(image.format == "PNG" and image.size == (1440, 1440), "Original dimensions or format changed")
    return path


def intake(slot, source):
    need(slot in CASES, "Use one frozen 092 scene")
    spec = read(source)
    expected = BOOK["lee_public_inputs"][CASES[slot]]
    need(spec["slot"] == slot and spec["product"] == pin(checked(spec["product"])) and
         same_bytes(pin(checked(spec["asset"])), expected["scene"]),
         "The scene is not the frozen Lee asset")
    need(type(spec["editable"]) is bool and (not spec["editable"] or slot == "s01"),
         "Only the same-side positive can edit an isolated copy")
    need(all(same_bytes(pin(png(spec["photos"][view])), expected["photos"][p])
             for view, p in (("front", "front"), ("oblique", "right"))), "The two real current PNGs changed")
    template = read(checked(spec["configuration"]))
    local = template["local_refine"]
    need(local["input_sha256"] == expected["scene"]["sha256"] and bool(local["session_id"]) and
         (("expression_repair" in local) == spec["editable"]), "Native readonly/editable scope drifted")
    if spec["editable"]:
        need(local["trial_limits"] == {"attempts": 1, "strengths": ["moderate"]},
             "Existing one-medium native permission is required")
    else:
        need(not set(spec["operations"]) & WRITES, "Readonly prototype grants actual model write authority")
    if slot == "s02":
        need("guided_reference" not in local and spec["operations"] == [SURFACE_READ],
             "Opposite-only control must never register or expose the withdrawn history")
    if slot == "s03":
        need("expression_repair" not in local, "Relit control acquired an editor")
    for row in spec["reads"]:
        checked(row["receipt"])
    return {**spec, "case": "artec" if spec["editable"] else "wind", "specimen": "holdout",
            "session": f"review-092-{slot}", "registration": {"object_name": "Registered surface"},
            "arm": "B", "operator_m4": False, "reinspection": False,
            "reviewed_draft_decision": spec["editable"], "continuation_actions": False,
            "observation_to_trial": spec["editable"], "new_strokes": int(spec["editable"]),
            "window_ns": WINDOW, "cap": CAP}


def actual_config(leaf, owner, support, source, identity, lane):
    settings = read(checked(lane["configuration"]))
    local = settings["local_refine"]
    copy = pin(owner.workspace / "input.blend")
    need(same_bytes(copy, lane["asset"]), "Actual App opened other native bytes")
    delivery = leaf / "delivery"
    delivery.mkdir()
    local.update(input_blend=copy["path"], input_sha256=copy["sha256"], workspace=str(ROOT),
                 output_root=str(delivery), session_id=lane["session"])
    if "review_originals_root" in local:
        material = leaf / "open_originals"
        material.mkdir()
        local["review_originals_root"] = str(material)
    if "guided_reference" in local:
        prior = checked(local["guided_reference"]["manifest"])
        gallery = leaf / "sources.json"
        with gallery.open("xb") as out:
            out.write(prior.read_bytes())
        need(same_bytes(pin(gallery), pin(prior)), "Parsed gallery changed during fresh workspace binding")
        local["guided_reference"]["manifest"] = pin(gallery)
    # A prior trial's configuration must never carry its operation ledger, socket or scope into this session.
    settings.update(project_root=str(source), state_file=str(leaf / "STATE.json"), audit_file=str(leaf / "AUDIT.jsonl"),
                    expected_identity={"source_sha256": identity["source_sha256"]},
                    blender={**settings["blender"], "host": owner.host, "port": owner.port})
    path = leaf / "ARMED_APP.json"
    put(path, settings)
    return path


def stage_attachments(leaf, lane):
    copies = []
    for index, view in enumerate(("front", "oblique"), 1):
        record = lane["photos"][view]
        source = png(record)
        target = leaf / "work" / f"view-{index:02d}.png"
        with target.open("xb") as sink:
            sink.write(source.read_bytes())
        copied = pin(target)
        need(same_bytes(copied, record), "Original PNG bytes changed in the stable App mount")
        copies.append(copied)
    return copies[0], {"files": copies, "originals": lane["photos"]}


def admitted_tools(catalog, lane):
    need(len(catalog) == 7 and inherited.TOOL in catalog, "The full ordinary tool directory was not returned")
    schema = catalog[inherited.TOOL]["inputSchema"]["properties"]["op"]
    operations = set(schema.get("enum", [schema.get("const")]))
    need(set(lane["operations"]) <= operations and bool(operations & WRITES) == lane["editable"],
         "Ordinary product catalogue does not match the real native authority")
    if "guided_reference" not in read(checked(lane["configuration"]))["local_refine"]:
        need("reference_gallery" not in operations, "Readonly-only tool unexpectedly exposes a different gallery")


def images(reply):
    all_images = []
    for item in reply.get("content", ()):
        if item.get("type") != "image":
            continue
        blob = b64decode(item["data"], validate=True)
        with Image.open(BytesIO(blob)) as image:
            image.load()
            need(item["mimeType"] == "image/png" and image.format == "PNG", "Live App changed original format")
            all_images.append({"sha256": sha256(blob).hexdigest(), "bytes": len(blob), "size": list(image.size)})
    return all_images


def readonly_replay(leaf, lane, ask):
    evidence = []
    for index, row in enumerate(lane["reads"], 1):
        old = read(checked(row["receipt"]))
        request = {**old["request"], "session_id": lane["session"]}
        reference = old["value"]
        need(request["op"] in lane["operations"] and request["op"] not in WRITES,
             "Qualification can only replay an admitted real read")
        began = perf_counter_ns()
        raw, item = ask(f"ACTUAL_READ_{index:02d}", inherited.TOOL, request)
        need(not raw.get("isError", True) and item is not None and not old.get("is_error") and
             item.get("status") == reference.get("status") and item.get("writes", 0) == 0 and
             not item.get("geometry_edit_authorized", False), "Actual App did not retain exact ordinary read semantics")
        fetched = images(raw)
        need([item["sha256"] for item in fetched] == [item["sha256"] for item in old["images"]],
             "Actual App image response differs from the native ordinary comparison")
        evidence.append({"label": row.get("label", f"read_{index:02d}"), "native_receipt": row["receipt"],
                         "app_receipt": pin(leaf / f"ACTUAL_READ_{index:02d}.json"),
                         "wall_ns": perf_counter_ns() - began, "status": item.get("status"),
                         "required_current_media": row.get("requires_current_media", False), "media": fetched,
                         "tool_text_utf8_bytes": len(raw["content"][0]["text"].encode("utf-8"))})
        if row.get("requires_current_media"):
            for source in lane["photos"].values():
                need(any(same_bytes(photo, source) for photo in fetched), "Expected exact current original was absent in actual App reply")
    need(evidence, "No actual zero-model App operation witnessed")
    return evidence


def check_submit(leaf, opened, attach, formal):
    tx = leaf / "app_protocol/TX.jsonl"
    rows = [row for _, row in inherited.production.stream(tx)] if tx.is_file() else []
    need(not any(row.get("method") in {"turn/steer", "thread/inject_items"} for row in rows),
         "Inherited carrier supplied extra model instructions")
    starts = [row["params"] for row in rows if row.get("method") == "turn/start"]
    need(len(starts) <= int(formal), "A model started in zero-model preflight, or a formal slot was repeated")
    if starts:
        actual, = starts
        expected = [{"type": "text", "text": PROMPT, "text_elements": []},
                    *[{"type": "localImage", "path": p["path"]} for p in attach]]
        need(actual["input"] == expected and actual["threadId"] == opened["thread_id"] and
             actual["model"] == inherited.production.model.MODEL and actual["effort"] == "medium",
             "Formal model, inputs or context differs")
    return len(starts)


def actual_model_user_images(leaf, attachments):
    row = read(leaf / "turn_1/TURN.json")
    rx = leaf / "app_protocol/RX.jsonl"
    times = {item["offset"]: item["at_ns"] for _, item in inherited.production.stream(rx.with_name("RX_TIMES.jsonl"))}
    calls, actual = [], []
    for offset, frame in inherited.production.stream(rx):
        p = frame.get("params") or {}
        if p.get("turnId") != row["turn_id"]:
            continue
        event, message = frame.get("method"), p.get("item") or {}
        if event == "item/started" and message.get("type") == "mcpToolCall":
            calls.append(times[offset])
        if event != "rawResponseItem/completed" or message.get("role") != "user":
            continue
        payload = [part["image_url"].split(",", 1) for part in message.get("content", ())
                   if part.get("type") == "input_image"]
        for kind, data in payload:
            binary = b64decode(data, validate=True)
            need(kind == "data:image/png;base64", "Unexpected model carrier format")
            actual.append({"bytes": len(binary), "sha256": sha256(binary).hexdigest(),
                           "offset": offset, "arrived_ns": times[offset]})
    ordered = {}
    for item in actual:
        ordered.setdefault(item["sha256"], item)
    first = list(ordered.values())
    need(len(first) == len(attachments) == 2 and all(same_bytes(one, other)
         for one, other in zip(first, attachments, strict=True)) and
         all(not calls or item["arrived_ns"] <= min(calls) for item in first),
         "Both exact original current views must be received before the first MCP call")
    return put(leaf / "ACTUAL_MODEL_USER_IMAGES.json", {"attachments": attachments, "actual_app_rx": pin(rx),
                                                        "ordered_model_content": first, "model_user_image_events": len(actual),
                                                        "turn_id": row["turn_id"]})

def preflight_preview(leaf, lane, ask, owner, source):
    trial = lane["trial"]
    engineering = read(checked(trial["native_result"]))
    independent = read(checked(trial["independent_gate"]))
    need(engineering["source_unchanged"] and independent["passed"] is True and
         independent["product"] == lane["product"] and independent["native_result"] == trial["native_result"],
         "No Lee App trial without actual ordinary, independently accepted Lee repair evidence")
    before = inherited.old.host.proof(owner, source, "Registered surface", leaf, "APP_BEFORE_PREPARE")
    request = {**read(checked(trial["native_prepare"]))["request"], "session_id": lane["session"]}
    need(request["op"] == "prepare_reference_trial" and request["strength"] == "moderate", "Wrong positive authorization")
    raw, prepared = ask("APP_ACTUAL_PREPARE", inherited.TOOL, request)
    need(not raw["isError"] and prepared["status"] == "prepared" and prepared["writes"] == 0 and
         prepared["trial_attempts_remaining"] == 1 and before == inherited.old.host.proof(
             owner, source, "Registered surface", leaf, "APP_AFTER_ZERO_WRITE_PREPARE"),
         "Actual App preparation was not a reversible zero-write preparation")
    action = prepared["next_actions"]["preview"]["arguments"]
    raw, drafted = ask("APP_ACTUAL_PREVIEW", inherited.TOOL, action)
    need(not raw["isError"] and drafted["status"] == "previewed", "Actual App did not form a Lee preview")
    draft = drafted["preview_ref"]
    scope = {"session_id": lane["session"], "preview_ref": draft}
    raw, looked = ask("APP_ACTUAL_IMAGES", inherited.TOOL, {"op": "view_preview", **scope, "view_set": "decision"})
    need(not raw["isError"] and looked.get("preview_ref") == draft, "Wrong same-draft original receipt")
    found = images(raw)
    originals = looked["originals_delivery"]["files"]
    required = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}
    linked = {row["role"]: pin(Path(row["path"])) for row in originals if row["role"] in required}
    need(set(linked) == required and all(any(same_bytes(pinrow, img) for img in found) for pinrow in linked.values()),
         "Actual App did not receive all four exact same-draft PNGs")
    raw, reviewed = ask("APP_ACTUAL_REVIEW", inherited.TOOL, {"op": "review", **scope})
    need(not raw["isError"] and reviewed["checks"]["status"] == "pass", "Actual ordinary protection blocked the draft")
    revert = looked["reviewed_draft"]["choices"]["revert_and_verify"]["arguments"]
    need(revert["op"] == "decide_preview" and revert["decision"] == "revert" and revert["preview_ref"] == draft,
         "Unexpected app draft or choice")
    raw, restored = ask("APP_ACTUAL_REVERT", inherited.TOOL, revert)
    after = inherited.old.host.proof(owner, source, "Registered surface", leaf, "APP_AFTER_REAL_REVERT")
    need(not raw["isError"] and restored["status"] == "reverted" and restored["current_state"]["exact"] and
         restored["current_state"]["trial_attempts_used"] == 1 and before == after,
         "Actual App withdrawal did not precisely restore the only trial")
    return {"actual_reversible_trial": True, "images": linked, "native_before": before, "native_after": after,
            "draft": draft, "trial_gate": trial["independent_gate"]}


def execute(leaf, lane, formal, ready=None, plan=None):
    attachments = []
    context = {}
    common_dispatch = inherited.carrier.dispatch
    relay_script = HERE / "relay092.py"
    original_command = inherited.relay089.command

    def configure(owner_leaf, owner, support, source, identity, slot):
        context.update(owner=owner, source=source)
        return actual_config(owner_leaf, owner, support, source, identity, slot)

    def stage(target, slot):
        front, note = stage_attachments(target, slot)
        attachments.extend(note["files"])
        return front, note

    def dispatch(root, app, opened, catalog, ledger, owner, result, questions, lock, meter, image):
        send = app.send_request
        def two_originals(method, params):
            if method == "turn/start":
                need(len(attachments) == 2 and params["input"][-1] == {"type": "localImage", "path": attachments[0]["path"]},
                     "Only the one frozen App user question accepts these pictures")
                params = {**params, "input": [*params["input"], {"type": "localImage", "path": attachments[1]["path"]}]}
                put(CONSUMER / f"FORMAL_CLAIM_{lane['slot']}.json",
                    {"slot": lane["slot"], "approval": plan, "single_dispatch": True, "post_intent_ns": perf_counter_ns()})
            return send(method, params)
        with patch.object(app, "send_request", two_originals):
            return common_dispatch(root, app, opened, catalog, ledger, owner, result, questions, lock, meter, image)

    def command(work, config, python, server, mode):
        route = original_command(work, config, python, server, mode)
        route["args"][4] = str(relay_script)
        return route

    def qualify(target, slot, ask):
        records = {"ordinary_readonly_replays": readonly_replay(target, slot, ask)}
        if slot["editable"] and slot.get("trial"):
            records["ordinary_draft_lifecycle"] = preflight_preview(target, slot, ask, **context)
        return records

    with (patch.multiple(inherited, ROOT=ROOT, BRIDGE={**inherited.BRIDGE, "cycle_id": BOOK["cycle"]},
                         configure=configure, qualify=qualify, stage_front=stage, ORDER=("holdout",),
                         PROMPTS=(PROMPT, "")),
          patch.object(inherited.prior, "scope", lambda _: set(lane["operations"])),
          patch.object(inherited.MODE.old.prior, "check_catalog", lambda catalogue, _: admitted_tools(catalogue, lane)),
          patch.object(inherited.carrier, "dispatch", dispatch),
          patch.object(inherited.relay089, "command", command),
          patch.object(inherited.old_app, "submitted",
                       lambda leaf, result, *_: check_submit(leaf, result.get("opened"), attachments, formal)),
          patch.object(inherited.MODE, "actual_attachment",
                       lambda leaf, _: actual_model_user_images(leaf, attachments))):
        return inherited.execute(leaf, "holdout", lane, "formal" if formal else "preflight", ready, plan)


def cli():
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("phase", choices=("preflight", "formal"))
    arg.add_argument("generation")
    arg.add_argument("--slot", choices=tuple(CASES), required=True)
    arg.add_argument("--lane", type=Path, required=True)
    arg.add_argument("--go", type=Path)
    arg.add_argument("--approved-go-sha256")
    opts = arg.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", opts.generation), "Work in a fresh owned generation")
    lane = intake(opts.slot, opts.lane)
    leaf = CONSUMER / opts.generation / opts.slot
    formal, ready, plan = opts.phase == "formal", None, None
    if formal:
        need(opts.go and opts.approved_go_sha256 and opts.go.resolve(strict=True).is_relative_to(CONSUMER.resolve()),
             "Formal 092 requires an explicit, local, fixed GO")
        plan = pin(opts.go)
        approval = read(opts.go)
        need(plan["sha256"] == opts.approved_go_sha256 and approval["slot"] == opts.slot and
             approval["prompt"] == PROMPT and approval["lane"] == pin(opts.lane) and approval["formal_questions"] == 1,
             "Formal approval does not bind this exact original receipt")
        ready_path = checked(approval["real_app_preflight"])
        ready = read(ready_path)
        need(ready["status"] == "client_preflight_pass" and ready["candidate"] == lane["product"] and
             ready["count_actual_turns"] == 0 and was_closed(ready_path.parent, ready) and
             bool(ready["preflight"].get("ordinary_readonly_replays")), "No matching actual baseline App qualification")
        if lane["editable"]:
            need(ready["preflight"].get("ordinary_draft_lifecycle", {}).get("actual_reversible_trial") and
                 lane.get("trial") and checked(lane["trial"]["independent_gate"]), "No Lee positive without checked editable draft")
        else:
            need(opts.slot != "s01", "The positive lane should remain formally unsubmitted without genuine trial qualification")
        need(not (CONSUMER / f"FORMAL_CLAIM_{opts.slot}.json").exists(),
             "This formal slot already reached the sole sending boundary")
    result = execute(leaf, lane, formal, ready=ready, plan=plan)
    passed = (result["status"] == ("turns_completed" if formal else "client_preflight_pass") and
              result["count_actual_turns"] == int(formal) and not result.get("submission_audit_failed") and
              was_closed(leaf, result))
    if formal and (leaf / "BUDGET.sqlite").is_file() and (leaf / "PHASE_AND_BUDGET.json").is_file():
        from receipt086 import tally as stock_tally
        from cost079 import tally as cost_tally

        clocks = stock_tally(leaf, result)
        total = cost_tally(leaf)
        total["combined_original_limit"] = CAP
        total["new_auxiliary_model_turns"] = 0
        put(leaf / "FORMAL_STOCK_AND_CLOCKS.json", clocks)
        put(leaf / "COSTS.json", total)
    print(opts.slot, "qualified" if passed else "failed", flush=True)
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(cli())
