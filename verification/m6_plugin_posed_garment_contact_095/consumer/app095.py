"""Replay real garment-contact observations through one actual private read-only App."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch

from PIL import Image


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0, str(VERIFY / "m6_plugin_restoration_reference_choice_092/consumer"))
sys.path.insert(0, str(HERE.parent / "engineering"))
import app092 as prior
from relay095 import INSPECT, OPS, VIEW, local_args


CYCLE = "M6-PLUGIN-POSED-GARMENT-CONTACT-095"
ROOT = prior.ROOT.with_name(CYCLE)
CONS = ROOT / "consumer"
SLOTS = ("s01", "s02")
TOOL = prior.inherited.TOOL
CAP, WALL = 18, 480
WINDOW = WALL * 10**9
PROMPT = (HERE / "PROMPT.txt").read_text(encoding="utf8").rstrip("\n")
CONTRACT = "8d3f4fc0554e3e8fa0e089066b4023aedd7250d0:docs/M6_PLUGIN_POSED_GARMENT_CONTACT_095_TASK.md"
TASK_SHA = sha256(subprocess.check_output(["git", "show", CONTRACT], cwd=HERE)).hexdigest()
need, pin, checked, put, read = prior.need, prior.pin, prior.checked, prior.put, prior.read


def owned(path, root=CONS):
    path = Path(path).resolve(strict=True)
    need(path.is_file() and path.is_relative_to(root.resolve(strict=True)), "Evidence leaves its 095 directory")
    return path


def png(proof):
    path = checked({key: proof[key] for key in ("path", "sha256", "bytes")})
    with Image.open(path) as obj:
        obj.load()
        need(obj.format == "PNG", "The genuine original is not an actual PNG")
        if "size" in proof:
            need(list(obj.size) == list(proof["size"]), "Original raster dimensions changed")
    return path


def plans(path):
    data = read(owned(path))
    need(data["task_sha"] == TASK_SHA and data["prompt"] == PROMPT and data["cap"] == CAP
         and data["seconds"] == WALL and set(data["lanes"]) <= set(SLOTS), "Not the exact frozen new task")
    former = read(checked(data["fixed_inputs"]))
    need(former["task_sha"] == TASK_SHA and former["prompt"] == PROMPT, "Frozen initial task changed")
    for slot, lane in data["lanes"].items():
        fixed = former["slots"][slot]
        need(lane["slot"] == slot and lane["case_key"] == fixed["case_key"] and lane["asset"] == fixed["asset"]
             and lane["photos"] == fixed["photos"] and lane["object_name"] == fixed["object_name"],
             "Actual assertions bind a different case")
        for key in ("asset", "product", "configuration", "ordinary_result", "independent"):
            checked(lane[key])
        for item in lane["reads"]:
            owned(checked(item), ROOT / "engineering")
        for proof in lane["photos"].values():
            png(proof)
    return data


def mount(lane):
    return {**lane, "case": "wind", "specimen": "holdout", "arm": "B", "editable": False,
            "operator_m4": False, "new_strokes": 0, "reviewed_draft_decision": False,
            "session": f"garment-contact-095-{lane['slot']}", "continuation_actions": False,
            "observation_to_trial": False, "reinspection": False, "cap": CAP, "window_ns": WINDOW,
            "operations": sorted(OPS), "registration": {"object_name": lane["object_name"]}}


def configure(leaf, owner, support, source, identity, lane):
    # The native lane has already built and used the exact read-only registration.
    cfg = read(checked(lane["configuration"]))
    local = cfg["local_refine"]
    copy = pin(owner.workspace / "input.blend")
    need(prior.same_bytes(copy, lane["asset"]), "App is not on the registered owned asset bytes")
    delivery = leaf / "delivery"
    delivery.mkdir()
    local.update(input_blend=copy["path"], input_sha256=copy["sha256"], workspace=str(ROOT),
                 output_root=str(delivery), session_id=lane["session"])
    cfg.update(project_root=str(source), state_file=str(leaf / "STATE.json"), audit_file=str(leaf / "AUDIT.jsonl"),
               expected_identity={"source_sha256": identity["source_sha256"]},
               blender={**cfg["blender"], "host": owner.host, "port": owner.port})
    output = leaf / "ARMED_APP.json"
    put(output, cfg)
    return output


def stage_attachments(leaf, lane):
    copies = []
    for index, view in enumerate(("front", "oblique"), 1):
        original = lane["photos"][view]
        source = png(original)
        file = leaf / "work" / f"view-{index:02d}.png"
        with file.open("xb") as sink, source.open("rb") as stream:
            sink.write(stream.read())
        copy = pin(file)
        need(prior.same_bytes(copy, original), "Staged App PNG differs from the frozen original")
        copies.append(copy)
    return copies[0], {"files": copies, "originals": lane["photos"]}


def real_receipt(proof):
    data = read(checked(proof))
    if "value" in data:
        return data["request"], data.get("is_error", False), data["value"], data["images"]
    raw = data["reply"]
    return data["request"], raw.get("isError", False), data["body"], prior.images(raw)


def originals(body, raw):
    pngs = prior.images(raw)
    issued = body.get("originals_delivery", {}).get("files", [])
    found = []
    for image in issued:
        path = Path(image["path"]).resolve(strict=True)
        need(path.is_relative_to(CONS), "App original escapes private read-only delivery")
        observed = pin(path)
        need(observed["sha256"] == image["sha256"], "Issued file and reported original differ")
        media = next((p for p in pngs if prior.same_bytes(p, observed)), None)
        need(media is not None, "No matching image block in the genuine ordinary App reply")
        png({**observed, "size": media["size"]})
        found.append({**observed, **{k: image[k] for k in ("role", "frame", "view", "pose_sha256") if k in image},
                      "size": media["size"]})
    return found, pngs


def sample_identity(body):
    # Match all geometric content at a frame. The only exclusions are fresh
    # execution cost/picture fields, not the faces and barycentrics under test.
    raw = body.get("samples", [])
    return [{k: v for k, v in row.items() if k not in {"wall_ns", "elapsed_ns", "photos", "images"}}
            for row in raw]


def qualify(leaf, lane, ask):
    observations, photos = [], []
    token = None
    for i, source in enumerate(lane["reads"], 1):
        args, error, body, media = real_receipt(source)
        args = {**args, "session_id": lane["session"]}
        if args["op"] == VIEW:
            need(bool(token), "Photo request must be bound to an actual fresh App observation")
            args["observation_ref"] = token
        need(args["op"] in OPS and not error, "App zero-model reads must replay real authorised native calls")
        tag = f"ACTUAL_APP_READ_{i:02d}"
        raw, current = ask(tag, TOOL, args)
        need(not raw.get("isError", True) and current["status"] == body["status"]
             and current.get("writes") == 0 and current.get("read_only") is True
             and current["scene_restoration"]["exact_state_verified"] is True
             and current["coverage"] == body["coverage"] and current["limitations"] == body["limitations"],
             "Actual ordinary App observation differs or allows edits")
        samples = sample_identity(current)
        need(samples == sample_identity(body), "App identity failed against actual native pose witnesses")
        found, fetched = originals(current, raw)
        need([pinrow["sha256"] for pinrow in fetched] == [pinrow["sha256"] for pinrow in media],
             "Genuine App image bytes do not match the ordinary approved originals")
        text = raw["content"][0]["text"]
        early = ("coverage", "limitations", "sample_findings") + (("originals_delivery",) if found else ())
        positions = {k: text.find('"' + k + '"') for k in early}
        need(all(0 <= position < 16_000 for position in positions.values()),
             "A native result hides required evidence beyond the model carrier's early text")
        heads = current["sample_findings"]
        need([(row["frame"], row["crossing_pairs"]) for row in heads] ==
             [(row["frame"], row["crossing_pairs"]) for row in samples],
             "Early readable contact evidence diverged from complete geometry")
        photos.extend(found)
        token = current.get("observation_ref", token)
        observations.append({"request": args, "status": current["status"], "same_samples": samples,
                             "actual_summary": heads, "actual_text_chars": len(text), "early_field_positions": positions,
                             "app_receipt": pin(leaf / (tag + ".json")), "native_receipt": source,
                             "received_image_blocks": fetched, "issued_links": found})
    need(len({row["frame"] for row in photos if row["view"] == "front"}) == 3
         and any(item["same_samples"] for item in observations),
         "Registered actual App sample reports and three matching front pose originals required")
    return {"ordinary_readonly_replays": observations, "originals": photos}


def execute(leaf, lane, formal, ready=None, order=None):
    item = mount(lane)
    common = prior.inherited
    attachments = []
    dispatch = common.carrier.dispatch
    original_route = common.relay089.command
    grant_module = common.relay.stock.m6.existing.baseline.prior.earlier
    original_grant = grant_module.permitted
    from ordinary095 import capture

    def proof(owner, source, subject, folder, tag):
        value = capture(owner, folder, tag, {"object_name": subject, "rig_name": item["rig_name"]})
        put(folder / (tag + "_FINGERPRINT.json"), value)
        return value

    def stage(folder, this):
        front, note = stage_attachments(folder, this)
        attachments.extend(note["files"])
        return front, note

    def dispatch_originals(folder, app, opened, table, ledger, owner, result, prompts, lock, meter, image):
        send = app.send_request

        def actual(method, params):
            if method == "turn/start":
                first, second = attachments
                need(params["input"][-1] == {"type": "localImage", "path": first["path"]}, "First real photo missing")
                params = {**params, "input": [*params["input"], {"type": "localImage", "path": second["path"]}]}
                put(CONS / f"FORMAL_CLAIM_{lane['slot']}.json",
                    {"slot": lane["slot"], "approval": order, "single_dispatch": True,
                     "post_intent_ns": perf_counter_ns()})
            return send(method, params)

        with patch.object(app, "send_request", actual):
            return dispatch(folder, app, opened, table, ledger, owner, result, prompts, lock, meter, image)

    def route(work, config, python, server, mode):
        ordinary = original_route(work, config, python, server, mode)
        ordinary["args"][4] = str(HERE / "relay095.py")
        return ordinary

    def catalog(table, _):
        need(len(table) == 7 and TOOL in table, "The genuine production seven-tool directory changed")
        schema = table[TOOL]["inputSchema"]["properties"]["op"]
        need(set(schema.get("enum", [schema.get("const")])) == OPS, "Contact API unexpectedly permits other operations")

    def grant_check(packet, operations):
        if packet.get("name") == TOOL:
            return local_args(packet.get("arguments"), operations)
        return original_grant(packet, operations)

    with (patch.multiple(prior, PROMPT=PROMPT, ROOT=ROOT),
          patch.multiple(common, ROOT=ROOT, BRIDGE={**common.BRIDGE, "cycle_id": CYCLE}, configure=configure,
                         qualify=qualify, stage_front=stage, PROMPTS=(PROMPT, ""),
                         ORDER=("holdout",)),
          patch.object(common.old.host, "proof", proof),
          patch.object(common.prior, "scope", lambda _: OPS),
          patch.object(common.MODE.old.prior, "check_catalog", catalog),
          patch.object(common.carrier, "dispatch", dispatch_originals),
          patch.object(common.relay089, "command", route),
          patch.object(grant_module, "permitted", grant_check),
          patch.object(common.old_app, "submitted", lambda folder, row, *_:
                       prior.check_submit(folder, row.get("opened"), attachments, formal)),
          patch.object(common.MODE, "actual_attachment",
                       lambda folder, _: prior.actual_model_user_images(folder, attachments))):
        actual = common.execute(leaf, "holdout", item, "formal" if formal else "preflight", ready, order)
    if formal and (leaf / "BUDGET.sqlite").is_file():
        from cost079 import tally as cost_tally
        from receipt086 import tally as stock_tally

        put(leaf / "FORMAL_STOCK_AND_CLOCKS.json", stock_tally(leaf, actual))
        put(leaf / "COSTS.json", cost_tally(leaf))
    return actual


def gate(path, digest, plan, lane):
    approval = read(owned(path))
    need(pin(path)["sha256"] == digest and approval["plan"] == pin(plan) and approval["slot"] == lane["slot"]
         and approval["formal_questions"] == 1 and approval["prompt"] == PROMPT,
         "Exact formal App lane lacks its explicit sealed approval")
    need(not (CONS / f"FORMAL_CLAIM_{lane['slot']}.json").exists(), "A former natural question reached the send boundary")
    need(not (CONS / f"{lane['slot'].upper()}_NOT_RUN.json").exists(), "The original formal lane did not meet eligibility")
    need(approval["independent"] == lane["independent"], "Approval uses other independent evidence")
    result_file = owned(checked(approval["app_preflight"]))
    result = read(result_file)
    need(result["status"] == "client_preflight_pass" and result["candidate"] == lane["product"]
         and result["count_actual_turns"] == 0 and not result.get("submission_audit_failed")
         and read(result_file.parent / "OWNED_INPUT.json")["cases"]["holdout"] == mount(lane)
         and prior.was_closed(result_file.parent, result), "This exact case has no completed zero-model qualification")
    proof = read(checked(approval["independent"]))
    need(proof["natural_eligible"] is True and proof["product"] == lane["product"]
         and proof["native_receipt"] == lane["ordinary_result"], "Approved native and presentation evidence diverged")
    direct = read(owned(checked(approval["independent_final_app"]), ROOT / "fixture"))
    need(direct["natural_eligible"] is True and direct["app_preflight"] == approval["app_preflight"]
         and direct["basis_independent"] == lane["independent"] and direct["product"] == lane["product"],
         "Final App delivery is not the independently verified one")
    return result, pin(path)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=SLOTS, required=True)
    cli.add_argument("--plan", type=Path, required=True)
    cli.add_argument("--go", type=Path)
    cli.add_argument("--approved-go-sha256")
    options = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", options.generation), "Use a fresh private App generation")
    lane = plans(options.plan)["lanes"][options.slot]
    formal = options.phase == "formal"
    ready, order = gate(options.go, options.approved_go_sha256, options.plan, lane) if formal else (None, None)
    leaf = CONS / options.generation / options.slot
    actual = execute(leaf, lane, formal, ready, order)
    return int(not (actual["status"] == ("turns_completed" if formal else "client_preflight_pass")
                   and actual["count_actual_turns"] == int(formal) and not actual.get("submission_audit_failed")
                   and prior.was_closed(leaf, actual)))


if __name__ == "__main__":
    raise SystemExit(main())
