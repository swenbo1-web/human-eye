"""Run the frozen 083 prompts with the ordinary App and exact private providers."""
from argparse import ArgumentParser
from base64 import b64decode
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_m4_guided_refine_082" / "consumer"))
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_m4_guided_refine_082"))
import app082 as prior
import m4_runtime as hook
import budget083
import relay083 as relay

old, production = prior.old, prior.production
base_phase_scope = prior.prior.phase_scope
need, pin, put, read, checked, cleaned = prior.need, prior.pin, prior.put, prior.read, prior.checked, prior.cleaned
CAP, WINDOW_NS, NATIVE, M4, TOOL = prior.CAP, prior.WINDOW_NS, prior.NATIVE, prior.M4, prior.TOOL
meter078 = prior.meter078
ROOT = prior.ROOT.parent / "M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083"
CASES_GIT = "eb56793dd8cebce82e0077292f9b8f50646c6fc7:verification/m6_selected_point_reinspection_083/CASEBOOK.json"
CASEBOOK_BYTES = subprocess.check_output(["git", "show", CASES_GIT], cwd=HERE)
CASEBOOK = json.loads(CASEBOOK_BYTES)
ORDER = tuple(row["id"] for row in CASEBOOK["fresh_slots"])
QUESTIONS = {key: tuple(value) for key, value in CASEBOOK["natural_questions"].items()}
BASELINE = ROOT / "product_081/PRODUCT.json"
GALLERY = ROOT / "fixture/GALLERY.json"


def intake(slot, candidate=None):
    case = "wind" if slot == "wind_readonly" else "artec"
    if slot == "artec_B":
        need(candidate is not None, "B requires the frozen candidate product")
    product = candidate if slot == "artec_B" else BASELINE
    asset = old.lane(case, "B" if slot != "artec_A" else "A", product, pin(GALLERY))
    expected = prior.CASEBOOK["source_files"][case]["current"]
    need(all(asset["asset"][key] == expected[key] for key in ("sha256", "bytes"))
         and Path(expected["path"]).resolve() == Path(asset["asset"]["path"]),
         "Private asset differs from inherited 082 source")
    need(prior.photo_pin()["sha256"] == CASEBOOK["inputs_from_082"]["artec_q1_attachment_sha256"],
         "Unmarked first Artec PNG differs from agreed public input")
    if slot != "artec_B":
        need(read(checked(asset["product"]))["product"]["commit"] == CASEBOOK["m6_baseline"]["commit"],
             "Frozen ordinary M6 baseline differs")
    return {**asset, "operator_m4": case == "artec", "reinspection": slot == "artec_B"}


def make_routes(leaf, work, source, product, config, ops, owner, asset, stage_m4, companion):
    wire = leaf / "service_wire"
    wire.mkdir()
    ledger = production.APP.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", leaf.name, CAP)
    relay.initialize(ledger)
    python = production.ARCHIVE.scene.product.BASE.PYTHON
    m6 = {"server": NATIVE, "root": str(wire), "ledger": str(ledger), "cwd": str(source),
          "environment": prior.ENVIRONMENT, "read_only_operations": sorted(ops)}
    staged = stage_m4(owner, leaf, source, config, asset, m4_owner=companion) if asset["operator_m4"] else None
    if staged:
        m6.update(staged["m6"])
    if asset["reinspection"]:
        need(staged and hook.SOURCE == CASEBOOK["m4_dense_observer_both_artec_arms"]["source_sha256"],
             "Candidate nested M4 differs from the fixed direct companion")
        nested_spec = leaf / "INTERNAL_M4_SPEC.json"
        meter = {"ledger": str(ledger), "route": str(nested_spec.resolve()), "root": str(leaf / "inside_m4"),
                 "argv": staged["m4"]["downstream"], "cwd": staged["m4"]["cwd"], "environment": staged["m4"]["environment"]}
        put(nested_spec, meter)
        m6["reinspection_route"] = meter["route"]
        configured = read(config)
        configured["local_refine"]["point_reinspection"] = {
            "command": [str(python), "-I", "-B", "-X", "utf8", str(HERE / "inner_m4_083.py"), "--spec", str(nested_spec)],
            "source_sha256": hook.SOURCE,
        }
        config = leaf / "METERED_POINT_REINSPECTION_CONNECTOR.json"
        put(config, configured)
    m6["downstream"] = [str(python), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server", "--config", str(config)]
    routes = {}
    for server, values in ((NATIVE, m6), (M4, staged["m4"] if staged else None)):
        if values is None:
            continue
        location = leaf / ("SERVICE_WIRE.json" if server == NATIVE else "M4_SERVICE_WIRE.json")
        spec = {"server": server, "root": str(wire), "ledger": str(ledger), **values}
        if staged:
            spec["stock_downstream"] = spec["downstream"]
            wrapper = HERE / "stock_pipe083.py" if asset["reinspection"] and server == NATIVE else prior.HERE / "stock_pipe082.py"
            spec["downstream"] = [str(python), "-I", "-B", "-X", "utf8", str(wrapper), str(location)]
        put(location, spec)
        routes[server] = relay.command(work, location, python, server)
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": routes, "ordinary": product, "scope": str(leaf), "config": pin(config)})
    return binding, ledger


def scope(asset):
    ops = base_phase_scope(asset)
    return ops | {relay.REINSPECT} if asset["reinspection"] else ops


def request_m4(leaf, asset, ask_m4, ask):
    return prior.qualify_m4(leaf, ask_m4, ask, asset, hook)


@contextmanager
def owned_m4(leaf, owner, asset):
    companion = type(owner)(leaf / "m4_native", asset["asset"], owner.support,
                            {"cycle_id": CASEBOOK["cycle_id"], "status": "available",
                             "token": leaf.name + "-m4"}, deadline_ns=owner.deadline_ns)
    try:
        yield companion
    finally:
        companion.close()


def confirm_nested_picture(leaf, reply):
    pictures = [b64decode(row["data"], validate=True) for row in reply.get("content", ()) if row.get("type") == "image"]
    need(len(pictures) == 1, "Actual reinspection App reply did not carry one child PNG")
    target = pictures[0]
    found = []
    for file in (leaf / "inside_m4").glob("*/STOCK_RX.jsonl"):
        for offset, row in production.stream(file):
            content = (row.get("result") or {}).get("content") or ()
            if any(block.get("type") == "image" and b64decode(block["data"], validate=True) == target for block in content):
                found.append({"file": pin(file), "response_id": row["id"], "offset": offset})
    need(len(found) == 1, "The real App PNG did not have one exact stock M4 child reply")
    return {"png_sha256": sha256(target).hexdigest(), "png_bytes": len(target), "stock_match": found[0]}


def inspect_new_action(leaf, ask, asset):
    args = {"op": relay.REINSPECT, "session_id": asset["session"], "target": {"pixel": [1000, 560]}}
    raw, body = ask("ORDINARY_REINSPECTION", TOOL, args)
    need(not raw["isError"] and body and body.get("writes") == 0
         and body["status"] == "point_reinspected" and body["requested_original"]["pixel"] == [1000, 560]
         and body["oblique"]["native_validation"]["exact_original_visible_in_child"] and body["current_address"],
         "Ordinary App reinspection did not confirm a read-only actual observation")
    proof = confirm_nested_picture(leaf, raw)
    need(proof["png_sha256"] == body["oblique"]["original_png"]["sha256"],
         "Stock child identity differs from the actual returned original")
    comparison = {"op": "compare_reference", "session_id": asset["session"], "target": body["current_address"],
                  "reference": body["current_address"], "feature": "horizontal_relief",
                  "preserve": ["lower_lid", "contralateral_eye", "other_skin"]}
    invalid, unavailable = ask("CHILD_IMAGE_DOES_NOT_ISSUE_ORDINARY_FRONT", TOOL, comparison)
    need(invalid["isError"] and unavailable and
         "guided_reference_read_exact_original_images_first" in str(unavailable.get("error")),
         "A child-only PNG incorrectly satisfied the existing M6 original image requirement")
    bound = leaf / "m4_runtime/BINDING.json"
    binding = read(bound)
    editor = binding["editing"]
    deadline = binding["owned_deadline_ns"]
    name = binding["object_name"]
    move = f"""import bpy
mesh = bpy.context.scene.objects[{name!r}].data
ns = bpy.app.driver_namespace
assert 'm6_reinspection_app_083' not in ns
ns['m6_reinspection_app_083'] = mesh.vertices[0].co.copy()
mesh.vertices[0].co.z += 0.00001
mesh.update()
bpy.context.view_layer.update()
print('083 actual private M6 external change')
"""
    restore = f"""import bpy
mesh = bpy.context.scene.objects[{name!r}].data
mesh.vertices[0].co = bpy.app.driver_namespace.pop('m6_reinspection_app_083')
mesh.update()
bpy.context.view_layer.update()
print('083 actual private M6 exactly restored')
"""
    hook.qa(bound, "reinspection_app_external_change", editor, move, deadline)
    try:
        stale, reason = ask("ORDINARY_REINSPECTION_STALE_CONTROL", TOOL, args)
        need(stale["isError"] and reason.get("writes") == 0 and reason.get("reason") == "paired_private_optics_or_deadline",
             "Changed private current scene did not refuse the previous front as the paired route")
    finally:
        hook.qa(bound, "reinspection_app_external_restore", editor, restore, deadline)
    return {"status": "passed", "stock_picture": proof,
            "ordinary_app_reinspection": pin(leaf / "ORDINARY_REINSPECTION.json"),
            "ordinary_app_stale_refused": pin(leaf / "ORDINARY_REINSPECTION_STALE_CONTROL.json"),
            "unissued_front_rejected": pin(leaf / "CHILD_IMAGE_DOES_NOT_ISSUE_ORDINARY_FRONT.json"),
            "comparison": comparison}


def dispatch(leaf, app, opened, catalog, ledger, owner, result, questions, lock, meter, image):
    start = perf_counter_ns()
    deadline = start + WINDOW_NS
    need(deadline + 20_000_000_000 < owner.deadline_ns, "Private owner cannot hold original absolute deadline")
    relay.counter.bind_thread(ledger, opened["thread_id"])
    prior.relay.prepare_questions(ledger)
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
            if len(questions) == 2 and method == "turn/start" and params["input"] == [
                    {"type": "text", "text": questions[1], "text_elements": []}]:
                prior.relay.allow_second_question(ledger, sent[1])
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
                if n == 1 and len(questions) == 2:
                    put(leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json", {"receipt": result["turns"][0]["receipt"],
                         "visible": turn["visible"], "recorded_ns": perf_counter_ns(), "answer": turn["final"]["artifact"],
                         "front_attachment": image})
    finally:
        relay.inherited.transition(ledger, "formal", "post")


def execute_cell(leaf, slot, asset, phase, ready=None, plan=None):
    start = perf_counter_ns()
    leaf.mkdir(exist_ok=False, parents=True)
    prompts = QUESTIONS[asset["case"]] if phase == "formal" else ()
    result = {"status": "failed", "phase": phase, "slot": slot, "case": asset["case"], "arm": asset["arm"],
              "candidate": asset["product"], "plan": plan, "turns": [], "count_actual_turns": 0}
    intake_file = leaf / "OWNED_INPUT.json"
    put(intake_file, {"cases": {slot: asset}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=asset["session"], configure=old.configure)
    servers = {NATIVE, M4} if asset["operator_m4"] else {NATIVE}
    lock = RLock()
    meter = meter078.SecondTurnObserver(leaf, lambda db, stamp, frame: prior.relay.app_observe(db, stamp, frame, servers))

    def observe(ledger, stamp, event):
        with lock:
            meter(ledger, stamp, event)

    image = None
    try:
        with patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", engine), \
             patch.multiple(old.host, SLOTS={"s01": slot}, CAP=CAP), \
             patch.multiple(production, relay=prior.relay.m6, CAP=CAP), \
             patch.multiple(relay.counter, CAP=CAP, observe=observe), \
             patch.object(prior, "make_routes", make_routes), \
             patch.object(prior, "state_audit", relay.audit), patch.object(prior.prior, "phase_scope", scope), \
             old.host.owned(leaf, "s01", checked(asset["product"]), intake_file) as (owner, source, actual, config, subject):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            ownership = owned_m4(leaf, owner, asset) if asset["operator_m4"] else nullcontext()
            with ownership as companion:
                with prior.ordinary(leaf, owner, source, actual["product"], config, asset, result, hook.stage_m4, companion, phase) as (
                        ask, ask_m4, app, opened, catalog, ledger):
                    metadata = catalog[NATIVE][TOOL]
                    schema = metadata["inputSchema"]["properties"]["op"]
                    operations = set(schema.get("enum", [schema.get("const")]))
                    need((relay.REINSPECT in operations) == asset["reinspection"], "Wrong actual App action exposure")
                    if asset["reinspection"]:
                        need(relay.REINSPECT in metadata["description"], "Published ordinary description lacks selected-point use")
                    if ready:
                        need(read(checked(opened["catalog"])) == read(checked(ready["opened"]["catalog"])),
                             "Actual formal App differs from zero-model App catalogue")
                    image = prior.stage_attachment(leaf) if asset["case"] == "artec" else None
                    if image:
                        result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", {"asset": image, "original": prior.photo_pin(),
                               "frame": prior.CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"], "submitted_first_turn_only": True})
                    if phase == "preflight":
                        reinspection = inspect_new_action(leaf, ask, asset) if asset["reinspection"] else None
                        result["preflight"] = prior.initial_preflight(leaf, asset, ask, image)
                        if reinspection:
                            ready_reply, ready_body = ask("SAME_POINT_RECOGNIZED_AFTER_ORDINARY_FRONT", TOOL, reinspection.pop("comparison"))
                            first = read(checked(reinspection["ordinary_app_reinspection"]))["body"]["original"]
                            need(not ready_reply["isError"] and ready_body["status"] == "reference_compared" and
                                 ready_body["target"]["triangle"] == first["triangle"] and ready_body["writes"] == 0,
                                 "Ordinary M6 did not recognize the same caller point after real front image delivery")
                            reinspection["issued_front_same_point"] = pin(leaf / "SAME_POINT_RECOGNIZED_AFTER_ORDINARY_FRONT.json")
                            result["preflight"]["reinspection"] = reinspection
                        if asset["operator_m4"]:
                            result["preflight"]["m4"] = request_m4(leaf, asset, ask_m4, ask)
                    else:
                        dispatch(leaf, app, opened, catalog, ledger, owner, result, prompts, lock, meter, image)
                        try:
                            old.prior.settle_after_turn(leaf, ask, asset, result)
                        except (OSError, ValueError, TimeoutError) as exc:
                            result["post_turn_followup_failure"] = str(exc)
                            if list((leaf / "delivery").glob("*.blend")):
                                result["post_turn_pending_delivery"] = [pin(p) for p in (leaf / "delivery").glob("*.blend")]
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            if not (result.get("model_saved") or result.get("post_turn_pending_delivery")):
                need(result["native_before"] == result["native_after"] and not list((leaf / "delivery").glob("*.blend")),
                     "Unselected or read-only App slot changed its owned native geometry or delivered a file")
        result["status"] = ("client_preflight_pass" if not prompts else
                            "turns_completed" if len(result["turns"]) == len(prompts) and all(t["status"] == "pass" for t in result["turns"])
                            and not result.get("post_turn_followup_failure") else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = prior.submitted(leaf, result.get("opened"), prompts, image)
            if image and result["count_actual_turns"]:
                result["actual_model_user_front"] = prior.actual_attachment(leaf, image)
            if (leaf / "BUDGET.sqlite").is_file():
                nested = budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = [pin(p) for p in sorted((leaf / "inside_m4").glob("*/*")) if p.is_file()]
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - start
        put(leaf / "RESULT.json", result)
        print(slot, result["status"], result.get("failure", result.get("submission_audit_failed", "")), flush=True)
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--slot", default="artec_A", choices=ORDER)
    cli.add_argument("--candidate", type=Path)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation must stay in the raw tree")
    leaf = ROOT / "consumer" / args.generation / args.slot
    result = execute_cell(leaf, args.slot, intake(args.slot, args.candidate), "preflight")
    raise SystemExit(0 if result["status"] == "client_preflight_pass" and cleaned(leaf, result) else 1)
