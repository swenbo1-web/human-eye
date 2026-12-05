"""Run fixed 082 first-photo and additive M4 qualified ordinary App sessions."""
from argparse import ArgumentParser
from base64 import b64decode
from contextlib import contextmanager, nullcontext
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_prepare_selected_reference_081" / "consumer"))
import app081 as prior
from replay082 import ROOT, public_casebook
import meter078
import relay082 as relay

old, production = prior.old, prior.old.old
need, pin, put, read, checked, cleaned = prior.need, prior.pin, prior.put, prior.read, prior.checked, prior.cleaned
NATIVE, M4, TOOL = relay.NATIVE, relay.COMPANION, old.TOOL
CAP, WINDOW_NS = relay.CAP, prior.WINDOW_NS
BASELINE = ROOT / "product_081/PRODUCT.json"
GALLERY = ROOT / "fixture/GALLERY.json"
ENVIRONMENT = {key: "1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}
BASE_AUDIT = relay.inherited.audit_ledger
CASEBOOK = json.loads(public_casebook())
ORDER = tuple(CASEBOOK["slot_order"])
QUESTIONS = {key: tuple(questions) for key, questions in CASEBOOK["natural_questions"].items()}


def photo_pin():
    public = CASEBOOK["m6_first_user_image_artec_both_arms"]
    path = Path(public["path"])
    actual = pin(path)
    need(all(actual[k] == public[k] for k in ("sha256", "bytes")), "Frozen user photo bytes changed")
    with Image.open(path) as img:
        need(img.format == "PNG" and list(img.size) == public["size"] == [1440, 1440], "Frozen user photo optics changed")
        img.load()
    return actual


def intake(slot):
    case = "wind" if slot == "wind_readonly" else "artec"
    asset = old.lane(case, "B" if slot.endswith("_B") or case == "wind" else "A", BASELINE, pin(GALLERY))
    expected = CASEBOOK["source_files"][case]["current"]
    need(all(asset["asset"][key] == expected[key] for key in ("sha256", "bytes"))
         and Path(expected["path"]).resolve() == Path(asset["asset"]["path"]), "Candidate ordinary scene differs from public casebook")
    return {**asset, "operator_m4": slot == "artec_B"}


def make_routes(leaf, work, source, product, config, ops, owner, asset, stage_m4, companion):
    wire = leaf / "service_wire"
    wire.mkdir()
    ledger = production.APP.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", leaf.name, CAP)
    relay.initialize(ledger)
    python = production.ARCHIVE.scene.product.BASE.PYTHON
    m6 = {"server": NATIVE, "root": str(wire), "ledger": str(ledger), "cwd": str(source),
          "downstream": [str(python), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server", "--config", str(config)],
          "environment": ENVIRONMENT, "read_only_operations": sorted(ops)}
    staged = stage_m4(owner, leaf, source, config, asset, m4_owner=companion) if asset["operator_m4"] else None
    routes = {}
    if staged:
        m6.update(staged["m6"])
    for server, values in ((NATIVE, m6), (M4, staged["m4"] if staged else None)):
        if values is None:
            continue
        location = leaf / ("SERVICE_WIRE.json" if server == NATIVE else "M4_SERVICE_WIRE.json")
        spec = {"server": server, "root": str(wire), "ledger": str(ledger), **values}
        if staged:
            spec["stock_downstream"] = spec["downstream"]
            spec["downstream"] = [str(python), "-I", "-B", "-X", "utf8", str(HERE / "stock_pipe082.py"), str(location)]
        put(location, spec)
        routes[server] = relay.command(work, location, python, server)
    need((M4 in routes) == asset["operator_m4"], "Actual App did not stage the fixed service lane")
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": routes, "ordinary": product, "scope": str(leaf), "config": pin(config)})
    return binding, ledger


def state_audit(ledger):
    return relay.audit(ledger, BASE_AUDIT)


@contextmanager
def ordinary(leaf, owner, source, product, config, asset, result, stage_m4, companion, phase):
    def common_route(folder, work, product_source, product_identity, connector, operations):
        return make_routes(folder, work, product_source, product_identity, connector, operations, owner, asset, stage_m4, companion)

    operations = {"reference_gallery"} if phase == "proof" else prior.phase_scope(asset)
    with patch.object(production, "route", common_route), patch.object(relay.inherited, "audit_ledger", state_audit):
        with production.ordinary(leaf, source, product, config, operations, result) as (ask, app, opened, _, ledger):
            catalog = read(checked(opened["catalog"]))
            need(set(catalog) == ({NATIVE, M4} if asset["operator_m4"] else {NATIVE}), "App exposed unexpected provider names")
            old.prior.check_catalog(catalog[NATIVE], {**asset, "arm": "B"})
            if asset["operator_m4"]:
                need(set(catalog[M4]) == {relay.M4_TOOL}, "App leaked unrelated M4 tools")

            def ask_m4(tag, args):
                need(asset["operator_m4"], "Inactive M4 provider")
                grant = relay.exact_m4_grant(ledger, relay.M4_TOOL, args)
                raw = production.ARCHIVE.APP.old.invoke(app, opened, M4, relay.M4_TOOL, args, result["calls"])
                body = production.decode(raw)
                put(leaf / (tag + ".json"), {"request": args, "grant": grant, "reply": raw, "body": body})
                return raw, body

            yield ask, ask_m4, app, opened, catalog, ledger


def stage_attachment(leaf):
    original = checked(photo_pin())
    path = leaf / "work/front.png"
    with path.open("xb") as stream:
        stream.write(original.read_bytes())
    copied = pin(path)
    need(copied["bytes"] == photo_pin()["bytes"] and copied["sha256"] == photo_pin()["sha256"],
         "Local App attachment did not copy the same source PNG")
    return copied


def submitted(leaf, opened, questions, image=None):
    tx = leaf / "app_protocol/TX.jsonl"
    frames = [row for _, row in production.stream(tx)] if tx.is_file() else []
    need(not any(row.get("method") == "turn/steer" for row in frames), "Formal prompts were supplemented")
    submissions = [row["params"] for row in frames if row.get("method") == "turn/start"]
    need(len(submissions) <= len(questions), "Formal question repeated")
    for i, (question, actual) in enumerate(zip(questions, submissions)):
        want = [{"type": "text", "text": question, "text_elements": []}]
        if i == 0 and image:
            want.append({"type": "localImage", "path": image["path"]})
        need(actual["threadId"] == opened["thread_id"] and actual["input"] == want and
             actual["model"] == production.model.MODEL and actual["effort"] == production.model.EFFORT,
             "Actual App turn changed frozen text, model, attachment or thread")
    return len(submissions)


def actual_attachment(leaf, image):
    if not (leaf / "turn_1/TURN.json").is_file():
        return None
    first = read(leaf / "turn_1/TURN.json")
    rx = leaf / "app_protocol/RX.jsonl"
    times = {row["offset"]: row["at_ns"] for _, row in production.stream(rx.with_name("RX_TIMES.jsonl"))}
    matches = []
    for offset, frame in production.stream(rx):
        params = frame.get("params") or {}
        item = params.get("item") or {}
        if frame.get("method") != "rawResponseItem/completed" or item.get("role") != "user" or params.get("turnId") != first["turn_id"]:
            continue
        for part in item.get("content", ()):
            if part.get("type") != "input_image":
                continue
            kind, encoded = part["image_url"].split(",", 1)
            binary = b64decode(encoded, validate=True)
            need(kind == "data:image/png;base64" and binary == checked(image).read_bytes(),
                 "Actual user model image was altered by its App carrier")
            matches.append({"actual_model_raw": str(rx), "offset": offset, "at_ns": times[offset], "images": [image],
                            "turn_id": first["turn_id"], "present_before_first_mcp": False})
    if not matches:
        return None
    match, = matches
    calls = [times[offset] for offset, frame in production.stream(rx)
             if frame.get("method") == "item/started" and (frame.get("params") or {}).get("turnId") == first["turn_id"]
             and ((frame.get("params") or {}).get("item") or {}).get("type") == "mcpToolCall"]
    match["present_before_first_mcp"] = not calls or match["at_ns"] <= min(calls)
    need(match["present_before_first_mcp"], "Photo first reached the model after an MCP action")
    return put(leaf / "ACTUAL_MODEL_USER_FRONT.json", match)


def dispatch(leaf, app, opened, catalog, ledger, owner, result, questions, lock, meter, image, window):
    start = perf_counter_ns()
    deadline = start + window
    need(deadline + 20_000_000_000 < owner.deadline_ns, "Private owner cannot hold original absolute deadline")
    relay.counter.bind_thread(ledger, opened["thread_id"])
    relay.prepare_questions(ledger)
    production.APP.arm(ledger, start, deadline)
    app.counter_bound = True
    put(leaf / "MODEL_WINDOW.json", {"begin_ns": start, "absolute_deadline_ns": deadline,
         "both_questions_share_limit": CAP, "thread_id": opened["thread_id"]})
    send = app.send_request
    first_photo_pending = bool(image)

    def ordered_send(method, params):
        nonlocal first_photo_pending
        with lock:
            if method == "turn/start" and first_photo_pending:
                need(params["input"] == [{"type": "text", "text": questions[0], "text_elements": []}],
                     "Only the first frozen Artec question accepts the original attachment")
                params = {**params, "input": [*params["input"], {"type": "localImage", "path": image["path"]}]}
                first_photo_pending = False
            sent = send(method, params)
            if method == "turn/start" and params["input"] == [
                    {"type": "text", "text": questions[1], "text_elements": []}]:
                relay.allow_second_question(ledger, sent[1])
                receipt = {"turn_start_transport_id": sent[0], "posted_ns": sent[1], "same_deadline_ns": deadline}
                put(leaf / "SECOND_QUESTION_WRITE_WINDOW.json", receipt)
                meter.posted(receipt)
            return sent

    relay.inherited.transition(ledger, "setup", "formal")
    try:
        with patch.object(meter078, "QUESTIONS", questions), patch.object(app, "send_request", ordered_send):
            for n, question in enumerate(questions, 1):
                if perf_counter_ns() >= deadline:
                    break
                turn = production.APP.ordinary_turn(app, opened["thread_id"], leaf, n, question, deadline,
                                                      {k: set(v) for k, v in catalog.items()})
                result["turns"].append({"number": n, "status": turn["status"], "receipt": pin(leaf / f"turn_{n}/TURN.json")})
                if turn["status"] != "pass":
                    break
                if n == 1:
                    put(leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json", {"receipt": result["turns"][0]["receipt"],
                         "visible": turn["visible"], "recorded_ns": perf_counter_ns(), "answer": turn["final"]["artifact"],
                         "front_attachment": image})
    finally:
        relay.inherited.transition(ledger, "formal", "post")


def initial_preflight(leaf, asset, ask, attachment):
    session = asset["session"]
    data = {"front_attachment": attachment}
    if attachment:
        img = CASEBOOK["m6_first_user_image_artec_both_arms"]
        args = {"op": "reference_gallery", "session_id": session, "image_refs": [img["image_ref"]]}
        reply, body = ask("ORDINARY_FRONT_ORIGINAL", TOOL, args)
        blocks = [part for part in reply["content"] if part["type"] == "image"]
        first, = blocks
        need(not reply["isError"] and body["images"][0]["image_ref"] == img["image_ref"] and
             b64decode(first["data"], validate=True) == checked(attachment).read_bytes(),
             "Ordinary App and shared attached Artec front differ")
        data["ordinary_original"] = pin(leaf / "ORDINARY_FRONT_ORIGINAL.json")
    else:
        query, expected = prior.expected_examples(asset)
        raw, body = ask("ORDINARY_WIND_CONTROLS", TOOL, query)
        need(body["repair_direction"]["status"] == "unknown" and body["writes"] == 0,
             "Actual Wind read-only proof lost unknown restoration direction")
        data["wind_paired_originals"] = prior.last.check_images(raw, body, set(expected), expected)
    return data


def qualify_m4(leaf, ask_m4, ask_m6, asset, hook):
    current = read(checked(asset["gallery"]))["cases"]["artec"]["sources"]["current"]
    request = {"include_image": True, "response_detail": "full", "query": {"mode": "native_appearance"}}
    raw, native = ask_m4("APP_M4_ACTUAL_FRONT", request)
    need(not raw.get("isError") and hook.front_alignment(native, current) is not None,
         "The ordinary App did not receive a registered native M4 source of the measured camera")
    card, = [row for row in native["registered_frame_pick"]
            if row["frame"]["image_ref"].startswith("native-appearance-image:")]
    pixel = {"column": 668, "row": 375, "width": 960, "height": 960}
    query = {"include_image": False, "response_detail": "full",
             "query": {"mode": "registered_frame_pick", "frame": card["frame"], "pixel": pixel}}
    raw, picked = ask_m4("APP_M4_REAL_CONTROL_PICK", query)
    candidate = hook.native_current_point(picked, current)
    need(not raw.get("isError") and candidate, "The ordinary M4 App could not locate the requested calibration material point")
    args = {"op": "compare_reference", "session_id": asset["session"], "target": candidate, "reference": candidate,
            "feature": "horizontal_relief", "preserve": ["lower_lid", "contralateral_eye", "other_skin"]}
    raw, compared = ask_m6("APP_M6_READ_ACTUAL_M4_SELECTED_POINT", TOOL, args)
    need(not raw.get("isError") and compared["status"] == "reference_compared" and compared["writes"] == 0 and
         compared["target"]["triangle"] == picked["hit"]["source_triangle_index"],
         "The actual ordinary M6 App did not resolve the same native M4 material point")
    receipt = leaf / "m4_runtime/BINDING.json"
    route = read(receipt)
    editor = route["editing"]
    owner_deadline = route["owned_deadline_ns"]
    name = current["object_name"]
    mutate = f"""import bpy
mesh = bpy.context.scene.objects[{name!r}].data
ns = bpy.app.driver_namespace
assert 'm6_082_stale_app_control' not in ns
ns['m6_082_stale_app_control'] = mesh.vertices[0].co.copy()
mesh.vertices[0].co.z += 0.00001
mesh.update()
bpy.context.view_layer.update()
print('actual private M6 edit injected')
"""
    restore = f"""import bpy
mesh = bpy.context.scene.objects[{name!r}].data
mesh.vertices[0].co = bpy.app.driver_namespace.pop('m6_082_stale_app_control')
mesh.update()
bpy.context.view_layer.update()
print('actual private M6 edit exactly restored')
"""
    hook.qa(receipt, "app_external_m6_change", editor, mutate, owner_deadline)
    try:
        denied, stale = ask_m4("APP_PRIOR_M4_FRAME_AFTER_REAL_M6_EDIT", query)
        need(denied["isError"] and stale["reason"] == "paired_private_optics_or_deadline"
             and "no longer match between the two private owners" in stale["detail"] and stale["writes"] == 0,
             "An old M4 reference remained usable while the separate real editor changed")
    finally:
        hook.qa(receipt, "app_external_m6_restore", editor, restore, owner_deadline)
    raw, restored = ask_m4("APP_PRIOR_M4_FRAME_AFTER_EXACT_RESTORE", query)
    need(not raw["isError"] and restored["status"] == "observed" and restored["hit"] == picked["hit"],
         "Exact restored geometry did not recover the actual old M4 frame witness")
    return {"status": "passed", "operator_control_only": True, "actual_triangle": compared["target"]["triangle"],
            "stale_denied": pin(leaf / "APP_PRIOR_M4_FRAME_AFTER_REAL_M6_EDIT.json"),
            "restored_observation": pin(leaf / "APP_PRIOR_M4_FRAME_AFTER_EXACT_RESTORE.json"),
            "m4_front": pin(leaf / "APP_M4_ACTUAL_FRONT.json"), "m4_pick": pin(leaf / "APP_M4_REAL_CONTROL_PICK.json"),
            "m6_compare": pin(leaf / "APP_M6_READ_ACTUAL_M4_SELECTED_POINT.json")}


def execute_cell(leaf, slot, asset, phase, hook, ready=None, plan=None, questions=None):
    start = perf_counter_ns()
    leaf.mkdir(exist_ok=False, parents=True)
    prompts = questions if questions is not None else QUESTIONS[asset["case"]] if phase == "formal" else ()
    result = {"status": "failed", "phase": phase, "slot": slot, "case": asset["case"], "arm": asset["arm"],
              "candidate": asset["product"], "plan": plan, "turns": [], "count_actual_turns": 0}
    intake_file = leaf / "OWNED_INPUT.json"
    put(intake_file, {"cases": {slot: asset}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=asset["session"], configure=old.configure)
    servers = {NATIVE, M4} if asset["operator_m4"] else {NATIVE}
    lock = RLock()
    meter = meter078.SecondTurnObserver(leaf, lambda db, stamp, frame: relay.app_observe(db, stamp, frame, servers))

    def observe(ledger, stamp, event):
        with lock:
            meter(ledger, stamp, event)

    try:
        with patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", engine), \
             patch.multiple(old.host, SLOTS={"s01": slot}, CAP=CAP), \
             patch.multiple(production, relay=relay.m6, CAP=CAP), patch.multiple(relay.counter, CAP=CAP, observe=observe), \
             old.host.owned(leaf, "s01", checked(asset["product"]), intake_file) as (owner, source, actual, config, subject):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            ownership = hook.owned_m4(leaf, owner, asset) if asset["operator_m4"] else nullcontext()
            with ownership as companion:
                with ordinary(leaf, owner, source, actual["product"], config, asset, result, hook.stage_m4, companion, phase) as (
                        ask, ask_m4, app, opened, catalog, ledger):
                    if ready:
                        need(read(checked(opened["catalog"])) == read(checked(ready["opened"]["catalog"])),
                             "Actual formal App differs from zero-model App catalogue")
                    image = stage_attachment(leaf) if asset["case"] == "artec" else None
                    if image:
                        result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", {"asset": image, "original": photo_pin(),
                               "frame": CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"], "submitted_first_turn_only": True})
                    if phase == "preflight":
                        result["preflight"] = initial_preflight(leaf, asset, ask, image)
                        if asset["operator_m4"]:
                            result["preflight"]["m4"] = qualify_m4(leaf, ask_m4, ask, asset, hook)
                    else:
                        dispatch(leaf, app, opened, catalog, ledger, owner, result, prompts, lock, meter, image, WINDOW_NS)
                        if phase == "formal":
                            old.prior.settle_after_turn(leaf, ask, asset, result)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            if not result.get("model_saved"):
                need(result["native_before"] == result["native_after"] and not list((leaf / "delivery").glob("*.blend")),
                     "Unselected or read-only App slot changed its owned native geometry or delivered a file")
        result["status"] = ("client_preflight_pass" if not prompts else
                            "turns_completed" if len(result["turns"]) == 2 and all(t["status"] == "pass" for t in result["turns"])
                            else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            if result.get("front_attachment"):
                image = read(checked(result["front_attachment"]))["asset"]
            else:
                image = None
            result["count_actual_turns"] = submitted(leaf, result.get("opened"), prompts, image)
            if image and result["count_actual_turns"]:
                result["actual_model_user_front"] = actual_attachment(leaf, image)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - start
        put(leaf / "RESULT.json", result)
        print(slot, result["status"], result.get("failure", ""), flush=True)
    return result


def no_m4(*_):
    raise ValueError("M4 staging not admitted for this App run")


def baseline(args):
    slot = args.slot
    hook = SimpleNamespace(stage_m4=no_m4)
    if slot == "artec_B":
        sys.path.insert(0, str(HERE.parent))
        import m4_runtime as hook
    result = execute_cell(ROOT / "consumer" / args.generation / slot, slot, intake(slot), "preflight", hook)
    return result["status"] == "client_preflight_pass" and cleaned(ROOT / "consumer" / args.generation / slot, result)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--slot", default="artec_A", choices=ORDER)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation must not escape its evidence root")
    raise SystemExit(0 if baseline(args) else 1)
