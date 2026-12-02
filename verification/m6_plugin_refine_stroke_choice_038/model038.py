"""Run the fixed five 038 cells using the ordinary App and private product stdio."""
from __future__ import annotations

import argparse
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
from time import process_time_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import run038 as run
from audit023 import clean_relay
from budget import arm, close, snapshot
from turns020 import run as ordinary_turn

ROOT, SERVICE = run.ROOT, run.SERVICE
need, put, read, pin, now, checked = run.need, run.put, run.read, run.pin, run.now, run.checked
MODEL, EFFORT = SERVICE.SETUP.MODEL, SERVICE.SETUP.EFFORT
TOOL, OBSERVE = SERVICE.TOOL, "human_eye_scene_observe"
TOOLS = (OBSERVE, TOOL)
PREVIOUS, APP = SERVICE.PREVIOUS, SERVICE.APP
CAP, WINDOW = SERVICE.SETUP.CAP, SERVICE.SETUP.DURATION_NS
ORDER = ("s01", "s02", "s03", "s04", "s05")
CONTROLS = {"A": "s01", "B": "s02"}
IMAGES = {f"{view}_{state}" for view in ("front", "target_angle", "portrait")
          for state in ("before", "preview")}
SOURCE_FIELDS = ("name", "description", "inputSchema")


def setup_route(leaf, work, info):
    # This is the existing pre-forward admission/trace shim, with production
    # bytes passed intact. Geometry and local-refine state live in production.
    need(set(TOOLS) <= set(info["tools"]), "Approved ordinary tools missing")
    wire = leaf / "service_wire"
    wire.mkdir()
    ledger = SERVICE.SETUP.new(leaf / "BUDGET.sqlite", info["row"]["id"], CAP)
    config = leaf / "SERVICE_WIRE.json"
    put(config, {"server": SERVICE.SERVER, "root": str(wire), "ledger": str(ledger),
                 "cwd": str(info["source_dir"]),
                 "downstream": [str(SERVICE.PYTHON), "-B", "-X", "utf8", "-m",
                                "human_eye_plugin.production_server", "--config", str(info["cfg"])],
                 "environment": {name: "1" for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                                                        "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {SERVICE.SERVER: PREVIOUS.command(work, config, TOOLS)},
                  "ordinary": info["source"], "scope": str(info["owner"].workspace),
                  "config": pin(info["cfg"])})
    return binding, ledger


def public_context(value):
    need(set(value) == {"session_id", "object_name", "source_triangle", "protections"}
         and value["source_triangle"] == 50570
         and sorted(value["protections"]) == ["contralateral_eye", "lower_lid"],
         "Different public registration")
    return (
        "共有的当前场景登记。会话 " + value["session_id"] + "。物体「" + value["object_name"] +
        "」，标记眼下区域的 Blender 源三角面 " + str(value["source_triangle"]) +
        "。必须保留下睑缘和对侧眼，登记名 " + "、".join(sorted(value["protections"])) +
        "。本次只能处理该区域在当前场景里已经登记的可编辑皮肤。"
    )


def admitted_app(app, binding, info, leaf, expected_catalog):
    message = public_context(info["public_context"])
    put(leaf / "PUBLIC_CONTEXT.json", {"registration": info["public_context"], "developerInstructions": message})

    def open_thread(client, work):
        params = {"model": MODEL, "modelProvider": "nearest_study_chatgpt", "approvalPolicy": "never",
                  "sandbox": "read-only", "cwd": str(work), "ephemeral": True,
                  "allowProviderModelFallback": False, "experimentalRawEvents": True,
                  "developerInstructions": message}
        opened = client.request("thread/start", params, timeout_s=90)
        need(opened["model"] == MODEL and opened["reasoningEffort"] == EFFORT
             and opened["modelProvider"] == params["modelProvider"]
             and opened["thread"]["ephemeral"] is True and not opened["thread"]["turns"]
             and not opened["instructionSources"], "Raw model, registration or work isolation changed")
        return opened

    with patch.object(PREVIOUS.ctl.r1, "open_cell", open_thread):
        opened = PREVIOUS.open_actual(app, binding, None)
    visible = read(checked(opened["catalog"]))
    ordinary = {tool["name"]: tool for tool in read(leaf / "PRODUCTION_TOOL_LIST.json")["tools"]}
    need(set(visible) == {SERVICE.SERVER} and set(visible[SERVICE.SERVER]) == set(TOOLS)
         and all(all(visible[SERVICE.SERVER][name][key] == ordinary[name][key] for key in SOURCE_FIELDS)
                 for name in TOOLS), "Actual App directory differs from production")
    if expected_catalog is not None:
        need(visible == read(checked(expected_catalog)), "Registered App directory drifted after preflight")
    return opened


def body(reply):
    need(not reply.get("isError"), "Ordinary App tool reply rejected the control")
    return json.loads(next(row["text"] for row in reply["content"] if row["type"] == "text"))


def verify_images(reply, draft, leaf):
    record = body(reply)
    need(record["status"] == "preview_view" and record["view_set"] == "complete"
         and record["preview_ref"] == draft["preview_ref"]
         and record["base_geometry_sha256"] == draft["base_geometry_sha256"]
         and record["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"]
         and {row["role"] for row in record["images"]} == IMAGES
         and len(reply["content"]) == 1 + len(IMAGES), "App did not deliver all same-draft views")
    proofs = {}
    for image in record["images"]:
        media = reply["content"][image["content_index"]]
        raw = b64decode(media["data"], validate=True)
        source = draft["base_geometry_sha256" if image["state"] == "before" else "evaluated_geometry_sha256"]
        need(media["type"] == "image" and media["mimeType"] == "image/png"
             and raw.startswith(b"\x89PNG\r\n\x1a\n") and img_size(raw) == image_size(image)
             and sha256(raw).hexdigest() == image["sha256"] and len(raw) == image["bytes"]
             and image["evaluated_geometry_sha256"] == source and image["preview_ref"] == draft["preview_ref"],
             "App PNG does not bind the original draft, camera and bytes")
        path = leaf / (image["role"] + ".png")
        with path.open("xb") as out:
            out.write(raw)
        proofs[image["role"]] = {**image, "file": pin(path)}
    need(all(proofs[view + "_before"]["camera"] == proofs[view + "_preview"]["camera"]
             for view in ("front", "target_angle", "portrait")), "App pair camera changed")
    return proofs


def img_size(blob):
    return [int.from_bytes(blob[i:i+4], "big") for i in (16, 20)]


def image_size(image):
    camera = image["camera"]
    if crop := camera["crop"]:
        return [crop[2] - crop[0], crop[3] - crop[1]]
    return camera["full_resolution"]


def client_checks(leaf, info, app, opened, calls):
    registration = info["public_context"]
    row = info["row"]
    session = registration["session_id"]
    registered = {"name": registration["object_name"]}
    number = registration["source_triangle"]

    def invoke(tool, args):
        return APP.old.invoke(app, opened, SERVICE.SERVER, tool, {"session_id": session, **args}, calls)

    def refine(op, **args):
        return invoke(TOOL, {"op": op, **args})

    observed = body(invoke(OBSERVE, {"response_detail": "full", "include_image": False,
          "query": {"mode": "source_region", "region": {"object": registered, "source_triangle_indices": [number]},
                    "reference": registered, "requested_facts": ["surface_proximity"]}}))
    ref = observed["region_ref"]
    need(ref["source_triangle_indices"] == [number] and ref["capture_generation"], "App did not capture the allowed surface")
    bound = body(refine("bind", region_ref=ref, evidence_ref=ref["region_id"], layer="shape_key",
                        goal="lift_dent", protect=sorted(registration["protections"])))
    need(bound["status"] == "bound", "Actual App could not bind the current registered surface")
    draft = body(refine("preview", scope_ref=bound["scope_ref"], edit="lift_dent",
                        direction="surface_outward", strength="subtle"))
    need(draft["status"] == "previewed" and draft["evaluated_geometry_sha256"] != draft["base_geometry_sha256"],
         "No real preview in the two-arm App check")
    select = {"preview_ref": draft["preview_ref"]}
    profile = {"profile_detail": "summary"} if row["arm"] == "B" else {}
    checked_reply = body(refine("review", **select, **profile))
    need(checked_reply["status"] == "reviewed" and checked_reply["preview_ref"] == select["preview_ref"]
         and checked_reply["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"]
         and checked_reply["checks"]["status"] == "pass", "Ordinary App could not review its draft")
    section = None
    if row["arm"] == "B":
        report = checked_reply["local_profile"]
        binding = report["binding"]
        section = report["sections"]["horizontal_radius_div_2"]
        need(binding["phase"] == "active_trial" and binding["preview_ref"] == draft["preview_ref"]
             and binding["current_geometry_sha256"] == draft["evaluated_geometry_sha256"]
             and section["status"] == "measured" and section["full_width_mm"] == 7.0
             and .208 <= section["after"]["center_sag_mm"] <= .392
             and report["reference_target_depth_mm"] is None and report["writes"] == 0,
             "Actual App received no honest same-preview numeric section")
    else:
        need("local_profile" not in checked_reply, "Control acquired the added evidence")
    view = refine("view_preview", **select, view_set="complete")
    view_dir = leaf / "APP_IMAGES"
    view_dir.mkdir()
    pictures = verify_images(view, draft, view_dir)
    # Confirm the App received the genuine downstream PNG reply, with no relay
    # translation or substitution. Scope by response id via exact JSON content.
    served = []
    for wire in sorted((leaf / "service_wire").glob("*/OUT.jsonl")):
        count = sum(json.loads(line).get("result") == view for line in wire.read_bytes().splitlines())
        served.extend([pin(wire)] * count)
    need(len(served) == 1, "Complete App PNG reply missing on ordinary production stdio")
    restored = body(refine("revert", **select))
    need(restored["status"] == "reverted" and restored["base_evaluated_geometry_exact"]
         and not list((leaf / "delivery").glob("*.blend")), "App control did not revert its trial")
    return {"preview": select["preview_ref"], "geometry": draft["evaluated_geometry_sha256"],
            "horizontal": section, "images": pictures, "original_wire_at_read": served[0], "restore": restored}


def cleanup_app(app, ledger, result, leaf):
    if ledger is not None:
        try:
            close(ledger)
        except Exception:
            result["budget_cleanup_failure"] = traceback.format_exc()
    if app is not None:
        try:
            created = app.process is not None
            finish = result["app_close"] = app.close()
            need(finish["exit_code"] == (0 if created else None) and not finish["forced"] and not finish["pids"]
                 and finish["readers_joined"], "Actual App cleanup or reader termination unverified")
        except Exception:
            result["app_cleanup_failure"] = traceback.format_exc()
    if ledger is not None:
        try:
            record = snapshot(ledger)
            need(all(r["namespace"] == SERVICE.SERVER and r["tool"] in TOOLS
                     and (r["wire_sent_ns"] is None or
                          record["gate"]["begin_ns"] <= r["wire_sent_ns"] < record["gate"]["deadline_ns"])
                     for r in record["requests"]), "Business call escaped the frozen admission boundary")
            budget = leaf / "BUDGET.json"
            put(budget, record)
            result["budget"] = pin(budget)
            result["relay_shutdown"] = {
                file.parent.name: {"spawn": pin(file), **clean_relay(file.parent, result["app_close"])}
                for file in sorted((leaf / "service_wire").glob("*/SPAWN.json"))
            }
        except Exception:
            result["budget_audit_failure"] = traceback.format_exc()


def run_inside(leaf, info, result, expected_catalog, preflight):
    app = ledger = None
    turns, calls = result["turns"], result["calls"]
    try:
        work = leaf / "work"
        work.mkdir()
        binding, ledger = setup_route(leaf, work, info)
        result["binding"] = pin(binding)
        app = APP.ctl.r1.App(leaf, work, binding)
        opened = result["opened"] = admitted_app(app, binding, info, leaf, expected_catalog)
        result["ready_ns"] = now()
        deadline = result["ready_ns"] + WINDOW
        need(deadline + 11_000_000_000 <= info["owner"].deadline_ns, "Owned native session cannot cover the original budget")
        arm(ledger, result["ready_ns"], deadline)
        if preflight:
            result["app_proof"] = client_checks(leaf, info, app, opened, calls)
            result["status"] = "pass"
        else:
            turn = ordinary_turn(app, opened["thread_id"], leaf, 1, info["row"]["prompt"], deadline,
                                 {SERVICE.SERVER: set(TOOLS)})
            turns.append(pin(leaf / "turn_1/TURN.json"))
            result["status"] = turn["status"]
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        cleanup_app(app, ledger, result, leaf)
        result["app_ended_ns"] = now()
        try:
            actual = APP.ctl.prior.observed_transmit(leaf)
            expected = [read(leaf / "turn_1/PROMPT.json")] if actual else []
            need(len(actual) <= 1 and [item["params"] for item in actual] == expected
                 and (not preflight or not actual), "Different, additional or unregistered model submission")
            if actual:
                need(expected[0]["input"] == [{"type": "text", "text": info["row"]["prompt"], "text_elements": []}]
                     and expected[0]["model"] == MODEL and expected[0]["effort"] == EFFORT,
                     "Frozen task bytes or model route changed")
            result["observed_turn_submissions"] = len(actual)
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()


def unsafe(result):
    post = result.get("post") or {}
    return (SERVICE.unusable(result) or result.get("observed_turn_submissions") is None
            or any(key in result for key in ("post_failure", "gui_cleanup_failure"))
            or bool(post.get("protection_broken"))
            or bool((result.get("delivery") or {}).get("protection_broken")))


def attempt(leaf, slot_id, expected_catalog=None, preflight=False):
    began, cpu = now(), process_time_ns()
    leaf.parent.mkdir(parents=True, exist_ok=True)
    result = {"id": slot_id, "began_ns": began, "status": "fail", "turns": [], "calls": [],
              "observed_turn_submissions": None}
    info = None
    try:
        with run.slot(slot_id, leaf) as info:
            result.update(arm=info["row"]["arm"], asset=info["row"]["asset"],
                          owned_input=pin(info["owner"].workspace / "input.blend"), gui_ready_ns=now())
            try:
                run_inside(leaf, info, result, expected_catalog, preflight)
            finally:
                # The raw App endpoint is already closed. Snapshot actual owner and
                # service evidence before it is reaped and before any following slot.
                put(leaf / "SLOT_APP_RESULT.json", result)
                if not preflight:
                    try:
                        result["post"] = run.post_slot(leaf, info, result)
                    except Exception:
                        result["post_failure"] = traceback.format_exc()
        if not preflight and not unsafe(result):
            at = now()
            try:
                result["delivery"] = run.verify_saved(leaf, info, result)
            except Exception:
                result["delivery"] = {"status": "verification_failed", "failure": traceback.format_exc()}
            result["post_owner_reopen_ns"] = now() - at
    except Exception:
        result["failure"] = traceback.format_exc()
        result["gui_cleanup_failure"] = result["failure"]
    finally:
        leaf.mkdir(exist_ok=True)
        result["ended_ns"] = now()
        result["controller_cpu_ns"] = process_time_ns() - cpu
        put(leaf / "RESULT.json", result)
        print(slot_id, result["status"], result["observed_turn_submissions"],
              "hold" if unsafe(result) else "closed", flush=True)
    return result


def verify_catalogs(catalogs):
    first, candidate = (read(checked(catalogs[arm]))[SERVICE.SERVER] for arm in ("A", "B"))
    copied = deepcopy(candidate)
    schema = copied[TOOL]["inputSchema"]["properties"]
    extra = schema.pop("profile_detail", None)
    need(extra is not None, "Observable candidate profile option is absent")
    # Its only tool change relative to 036 is the read-only profile description
    # and flag. Store the complete arm-native catalog in the preflight receipt.
    need(set(first) == set(copied) == set(TOOLS) and first[OBSERVE] == copied[OBSERVE]
         and first[TOOL]["inputSchema"] == copied[TOOL]["inputSchema"],
         "Model's common tool schema differs outside the added profile")


def new_destination(generation):
    need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", generation), "Invalid generation name")
    leaf = ROOT / "runtime" / generation
    leaf.mkdir(parents=True, exist_ok=False)
    return leaf


def preflight(generation, engine):
    need(read(engine)["status"] == "pass", "Engineering must pass before real App preflight")
    begun = now()
    dst = new_destination(generation)
    outcomes, catalogs = {}, {}
    for side, slot_id in CONTROLS.items():
        leaf = dst / side
        result = attempt(leaf, slot_id, preflight=True)
        outcomes[side] = pin(leaf / "RESULT.json")
        if unsafe(result) or result["status"] != "pass" or result["observed_turn_submissions"] != 0:
            break
        catalogs[side] = result["opened"]["catalog"]
    status = "pass" if set(catalogs) == set(CONTROLS) else "fail"
    receipt = {"status": status, "results": outcomes, "catalogs": catalogs, "engine": pin(engine),
               "model": MODEL, "effort": EFFORT, "tool_cap": CAP, "wall_limit_s": WINDOW / 10**9,
               "model_turns": sum(read(checked(r))["observed_turn_submissions"] or 0 for r in outcomes.values()),
               "controller": pin(Path(__file__)), "wall_ns": now() - begun}
    if status == "pass":
        try:
            verify_catalogs(catalogs)
        except Exception:
            receipt.update(status="fail", catalog_failure=traceback.format_exc())
    put(dst / "RESULT.json", receipt)
    return receipt["status"] == "pass"


def formal(generation, preflight_path):
    need(MODEL == "gpt-5.6-sol" and EFFORT == "medium" and CAP == 30 and WINDOW == 540 * 10**9,
         "Fixed Pro route or admission limit changed")
    flight = read(preflight_path)
    need(flight["status"] == "pass" and flight["model_turns"] == 0 and
         flight["controller"] == pin(Path(__file__)) and read(checked(flight["engine"]))["status"] == "pass",
         "Both actual ordinary release gates are required")
    verify_catalogs(flight["catalogs"])
    dst = new_destination(generation)
    began = now()
    release = ROOT / "runtime" / "FORMAL_CLAIM.json"
    put(release, {"generation": str(dst), "preflight": pin(preflight_path), "slots": ORDER,
                  "model": MODEL, "effort": EFFORT, "tool_cap": CAP, "at_ns": began})
    statuses, held = [], False
    for slot_id in ORDER:
        row_arm = "A" if slot_id == "s01" else "B"
        entry = {"id": slot_id, "arm": row_arm, "status": "unrun_custody", "observed_turn_submissions": 0}
        if not held:
            receipts = []
            for index in (1, 2):
                leaf = dst / (slot_id if index == 1 else slot_id + "_attempt_002")
                result = attempt(leaf, slot_id, expected_catalog=flight["catalogs"][row_arm])
                receipts.append(pin(leaf / "RESULT.json"))
                held = unsafe(result)
                if held or result["observed_turn_submissions"] != 0 or (leaf / "turn_1/SUBMISSION_INTENT.json").exists():
                    break
            entry.update(status=result["status"], observed_turn_submissions=result["observed_turn_submissions"],
                         receipt=receipts[-1], attempts=receipts)
        statuses.append(entry)
        put(dst / (slot_id + "_STATUS.json"), entry)
    put(dst / "RESULT.json", {"status": "held" if held else "complete", "release": pin(release), "slots": statuses,
         "model_sessions": sum(c["observed_turn_submissions"] == 1 for c in statuses),
         "unknown_submissions": sum(c["observed_turn_submissions"] is None for c in statuses),
         "paid_api_calls": 0, "cash_billing_observed": False, "wall_ns": now() - began})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "formal"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--preflight", type=Path)
    args = parser.parse_args()
    SERVICE.APP.ctl.r1.old_app.frozen_settings = PREVIOUS.child_settings
    SERVICE.APP.old.accounting.install(SimpleNamespace(attempt=lambda: None), APP.ctl,
                                       SimpleNamespace(close_owned=lambda *_: None), put)
    if args.stage == "preflight":
        need(args.engine is not None, "Real engineering receipt required")
        raise SystemExit(0 if preflight(args.generation, args.engine) else 1)
    need(args.preflight is not None, "Actual two-arm App preflight required")
    formal(args.generation, args.preflight)


if __name__ == "__main__":
    main()

