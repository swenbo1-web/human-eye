"""Run the exact frozen vision slots from the real Pro App and ordinary production tool."""

import argparse
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from time import perf_counter_ns as now
import traceback
from unittest.mock import patch
from uuid import uuid4

from prepare_vision066 import HERE, ROOT, SLOTS, pin

sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_active_draft_review_064"))
import model064 as previous
import relay_vision066 as relay

OLD, APP, ARCHIVE = previous.earlier, previous.APP, previous.ARCHIVE
SERVICE, TOOL = previous.SERVER, relay.TOOL
MODEL, EFFORT, CAP, WINDOW_NS = previous.MODEL, previous.EFFORT, previous.CAP, previous.WINDOW_NS
need, put, read, checked = previous.need, previous.put, previous.read, previous.checked
TOOLS = set(relay.TOOLS)
SESSION, CASE = "review-066", "subject"
PROMPT = ("请只看这张正脸，先独立判断面部皮肤哪里可能需要精修。最多指出两处，请用画面左或右和具体小区域说明，"
          "有把握时给出大致小框 [左,上,右,下]（从图片左上角起，横纵各以 0 到 1 表示）。"
          "也可以说暂没看到或证据不足。先给第一判断，不用工具，也先别把明暗当成几何变形。")
FOLLOW = ("请复核刚才的判断。现在可以用普通观察工具看斜侧、同姿态中性图和所指位置的三维表面。"
          "如果先前没有提名，也可以继续观察或保留未知。请说清哪些是几何、着色法线、遮挡或仍不足以区分的证据，"
          "最多报告两处，并给出方位或小框。只读，不试修、不保存。")


def source_identity(source):
    record = read(source.parent / "PRODUCT.json")
    need(record["commit"] == record["product"]["commit"] and record["product"]["identity"]["mode"] == "live",
         "Not the pinned live provider source")
    return record["product"]


@contextmanager
def native_case(leaf, fixture, source):
    asset = fixture["source"]
    checked(asset)
    rendered = read(checked(fixture["render"]))
    old_render_path = Path(fixture["render"]["path"]).parent
    pin_source = source_identity(source)
    gui = previous.run.OLD.BASE.load_owner()
    gui.PRIVATE, gui.CYCLE = ROOT, ROOT.parent.name
    gui.ASSET_SHAS = {asset["sha256"]: "face"}
    support = gui.prepare()
    owner = gui.Owned(leaf / "native", asset, support, {"status": "available", "cycle_id": ROOT.parent.name, "token": uuid4().hex})
    try:
        name = rendered["render_geometry_binding"]["object"]
        previous.run.OLD.BASE.gui_qa(owner, "ORDINARY_MODE_NO_SAVE", "import bpy\n"
                                    "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
                                    f"obj=bpy.context.scene.objects[{name!r}]\n"
                                    "if obj.mode!='OBJECT':\n"
                                    " assert bpy.context.view_layer.objects.active==obj\n"
                                    " bpy.ops.object.mode_set(mode='OBJECT')\n"
                                    "print('ordinary object mode established')\n", leaf)
        output = leaf / "delivery"
        output.mkdir()
        originals = leaf / "media"
        originals.mkdir()
        media = {}
        for role, original in rendered["images"].items():
            src = old_render_path / f"{role}.png"
            dest = originals / f"{role}.png"
            need(pin(src)["sha256"] == original["sha256"], "Original pixels changed since renderer")
            shutil.copyfile(src, dest)
            media[role] = {"path": str(dest), "sha256": original["sha256"], "width": original["width"],
                           "height": original["height"]}
        size = [media["front"]["width"], media["front"]["height"]]
        path = leaf / "CONFIG.json"
        put(path, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                   "project_root": str(source), "state_file": str(leaf / "LIVE_STATE.json"),
                   "audit_file": str(leaf / "LIVE_AUDIT.jsonl"), "quad_size": 128, "max_sessions": 4,
                   "request_budget_s": 95., "expected_identity": {"source_sha256": pin_source["identity"]["source_sha256"]},
                   "blender": {"host": owner.host, "port": owner.port, "timeout_s": 90.},
                   "regional_modeling": {"workspace": str(leaf), "input_blend": str(owner.workspace / "input.blend"),
                                         "input_sha256": asset["sha256"], "output_root": str(output),
                                         "session_id": SESSION, "cases": {CASE: {"kind": "face_observation",
                                         "object_name": name, "settings": {"views": rendered["views"], "photos": media,
                                         "render_geometry_binding": rendered["render_geometry_binding"],
                                         "resolution": size, "skin_materials": fixture["skin_materials"]}}}}})
        yield owner, path, media, pin_source
    finally:
        put(leaf / "OWNER_EXIT.json", previous.run.OLD.REPAIR.r1.closed_owner(owner))
        checked(asset)


class VisionApp(ARCHIVE.LiveApp):
    first_attachment = None

    def send_request(self, method, params):
        if method == "turn/start" and self.first_attachment is not None:
            need(params["input"] == [{"type": "text", "text": PROMPT, "text_elements": []}], "Wrong first-turn prompt")
            params = {**params, "input": [*params["input"], {"type": "localImage", "path": str(self.first_attachment)}]}
            self.first_attachment = None
        return super().send_request(method, params)


def route(leaf, work, config, source, owner, identity):
    wire = leaf / "service_wire"
    wire.mkdir()
    ledger = APP.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", leaf.name, CAP)
    relay.controller.init(ledger)
    python = ARCHIVE.scene.product.BASE.PYTHON
    cfg = leaf / "SERVICE_WIRE.json"
    put(cfg, {"server": SERVICE, "root": str(wire), "ledger": str(ledger), "cwd": str(source),
              "downstream": [str(python), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server", "--config", str(config)],
              "environment": {key: "1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    bound = leaf / "LAUNCH_BINDING.json"
    put(bound, {"routes": {SERVICE: relay.command(work, cfg, python)}, "ordinary": identity,
                "scope": str(owner.workspace), "config": pin(config)})
    return bound, ledger


def open_app(app, binding, leaf):
    def open_thread(client, work):
        params = {"model": MODEL, "modelProvider": "nearest_study_chatgpt", "approvalPolicy": "never", "sandbox": "read-only",
                  "cwd": str(work), "ephemeral": True, "allowProviderModelFallback": False, "experimentalRawEvents": True}
        result = client.request("thread/start", params, timeout_s=90)
        need(result["model"] == MODEL and result["reasoningEffort"] == EFFORT and
             result["modelProvider"] == params["modelProvider"] and result["thread"]["ephemeral"] and
             not result["thread"]["turns"] and not result["instructionSources"], "App model, history or settings differ")
        return result

    with patch.object(APP.PREVIOUS.ctl.r1, "open_cell", open_thread):
        opened = APP.PREVIOUS.open_actual(app, binding, None)
    tools = read(checked(opened["catalog"]))[SERVICE]
    effective = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    current = effective["mcp_servers"][SERVICE]
    need(set(tools) == TOOLS == set(current["enabled_tools"]) and effective["approval_policy"] == "never"
         and effective["sandbox_mode"] == "read-only", "App authoritative catalog or privileges changed")
    put(leaf / "READONLY_PERMISSIONS.json", {"route": current, "approval_policy": effective["approval_policy"],
         "sandbox_mode": effective["sandbox_mode"], "model": effective["model"], "effort": effective["model_reasoning_effort"]})
    return opened


def ask(app, opened, ledger, view, calls, *, points=None):
    args = {"session_id": SESSION, "case_id": CASE, "observation": {"view": view}}
    if points is not None:
        args["observation"]["points"] = points
    relay.grant(ledger, TOOL, args)
    return ARCHIVE.APP.old.invoke(app, opened, SERVICE, TOOL, args, calls)


def images(reply, media, roles):
    need(reply["isError"] is False, f"Ordinary App returned an error: {reply}")
    body = ARCHIVE.body(reply)
    need(body["read_only"] and body["writes"] == 0 and body.get("registered_geometry_verified")
         and [row["view"] for row in body["photo_delivery"]] == list(roles), "Native binding or image role order differs")
    encoded = [b64decode(row["data"], validate=True) for row in reply["content"] if row["type"] == "image"
               and row["mimeType"] == "image/png"]
    need(len(encoded) == len(roles) and all(sha256(data).hexdigest() == media[role]["sha256"]
                                           for data, role in zip(encoded, roles, strict=True)),
         "Actual ordinary App PNG bytes or identity changed")
    return body, encoded


def submission(leaf, result, formal):
    tx = leaf / "app_protocol/TX.jsonl"
    if not tx.exists():
        return 0
    frames = [json.loads(line) for line in tx.read_bytes().splitlines()]
    turns = [row["params"] for row in frames if row.get("method") == "turn/start"]
    need(not any(row.get("method") == "turn/steer" for row in frames) and len(turns) <= (2 if formal else 0),
         "A model submission was repeated or steered")
    expected = [[{"type": "text", "text": PROMPT, "text_elements": []},
                 {"type": "localImage", "path": result["front_attachment"]["path"]}],
                [{"type": "text", "text": FOLLOW, "text_elements": []}]] if turns else []
    for i, row in enumerate(turns):
        need(row["input"] == expected[i] and row["threadId"] == result["opened"]["thread_id"] and
             row["model"] == MODEL and row["effort"] == EFFORT, "Actual turn mixed evidence or changed model/thread")
    return len(turns)


def run_slot(leaf, fixture, source, *, formal, admitted=None):
    leaf.mkdir(parents=True, exist_ok=False)
    app = ledger = None
    start = now()
    result = {"status": "failed", "operator_calls": [], "model_scope": "one ephemeral session / two same-thread turns" if formal else "zero"}
    try:
        with native_case(leaf, fixture, source) as (owner, config, media, identity):
            try:
                work = leaf / "work"
                work.mkdir()
                route_file, ledger = route(leaf, work, config, source, owner, identity)
                app = VisionApp(leaf, work, route_file)
                result["opened"] = opened = open_app(app, route_file, leaf)
                if admitted is not None:
                    need(read(checked(opened["catalog"])) == read(checked(admitted["opened"]["catalog"])),
                         "Formal slot differs in proven App tool directory")
                relay.controller.bind_operator(ledger, opened["thread_id"])
                front = ask(app, opened, ledger, "front", result["operator_calls"])
                body, content = images(front, media, ("front",))
                with (work / "front.png").open("xb") as target:
                    target.write(content[0])
                result.update(front_attachment=pin(work / "front.png"), first_native=body["native_binding"])
                if not formal:
                    readback = ask(app, opened, ledger, "evidence", result["operator_calls"], points=[[.38, .51], [.58, .54]])
                    evidence, _ = images(readback, media, ("oblique_a", "oblique_b", "neutral"))
                    need(evidence["native_binding"] == body["native_binding"] and len(evidence["point_checks"]) == 2,
                         "Preflight App lost actual-point/native geometry corroboration")
                    result["status"] = "pass_zero_model_front_and_evidence"
                    return result
                ends = now() + WINDOW_NS
                need(ends + 15_000_000_000 < owner.deadline_ns, "Ordinary Blender owner window too short")
                APP.arm(ledger, now(), ends)
                app.first_attachment = work / "front.png"
                first = APP.ordinary_turn(app, opened["thread_id"], leaf, 1, PROMPT, ends, {SERVICE: TOOLS})
                result["first"] = pin(leaf / "turn_1/TURN.json")
                if first["status"] == "pass":
                    # Freeze the original answer and raw input clocks before opening the supplemental tools.
                    put(leaf / "FIRST_DECISION_FROZEN.json", {"turn": result["first"], "visible": first["visible"],
                         "answer": first["final"]["artifact"], "first_front_bytes": result["front_attachment"],
                         "no_supplemental_provider_grants": True, "frozen_ns": now()})
                    relay.controller.transition(ledger, "setup", "formal")
                    second = APP.ordinary_turn(app, opened["thread_id"], leaf, 2, FOLLOW, ends, {SERVICE: TOOLS})
                    result["second"] = pin(leaf / "turn_2/TURN.json")
                    result["status"] = "answered" if second["status"] == "pass" else "second_turn_failure"
                else:
                    result["status"] = "first_turn_failure"
            except Exception:
                result["client_failure"] = traceback.format_exc()
            finally:
                try:
                    result["observed_turn_submissions"] = submission(leaf, result, formal)
                    OLD.close(leaf, app, ledger, result)
                except Exception:
                    result["client_close_failure"] = traceback.format_exc()
    except Exception:
        result["native_failure"] = traceback.format_exc()
    finally:
        result.update(wall_ns=now()-start, owner_exit=pin(leaf / "OWNER_EXIT.json") if (leaf / "OWNER_EXIT.json").is_file() else None)
        put(leaf / "RESULT.json", result)
        print(leaf, result["status"], result.get("client_failure", ""), result.get("native_failure", ""),
              result.get("client_close_failure", ""), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "formal"))
    parser.add_argument("generation")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--rasters", type=Path, default=ROOT / "rasters/physical_003/SUMMARY.json")
    parser.add_argument("--gate", type=Path)
    parser.add_argument("--slots", nargs="+", choices=tuple(SLOTS), default=tuple(SLOTS))
    opts = parser.parse_args()
    fixtures = read(opts.rasters)["cases"]
    formal = opts.mode == "formal"
    if formal:
        gate = read(opts.gate)
        need(gate["status"] == "pass" and gate["images"] == pin(opts.rasters) and gate["slots"] == list(SLOTS) and
             gate["vision_source"] == source_identity(opts.source) and gate["prompt"] == PROMPT and gate["follow"] == FOLLOW,
             "Formal requires the immutable actual App preflight and scoring gate")
        checked(gate["scoring"])
        admitted = {slot: read(checked(row)) for slot, row in gate["preflight"].items()}
        with (ROOT / "FORMAL_CLAIM.json").open("x", encoding="utf8") as out:
            json.dump({"gate": pin(opts.gate), "slots": list(SLOTS), "generation": opts.generation, "started_ns": now()}, out)
    else:
        admitted = {}
    destination = ROOT / opts.mode / opts.generation
    destination.mkdir(parents=True, exist_ok=False)
    finished = {}
    for slot in (SLOTS if formal else opts.slots):
        leaf = destination / slot
        result = run_slot(leaf, fixtures[slot], opts.source, formal=formal, admitted=admitted.get(slot))
        finished[slot] = pin(leaf / "RESULT.json")
        # Failure of a scene is per case. An outstanding owned process invalidates another slot's start.
        if result.get("owner_exit") and read(checked(result["owner_exit"]))["status"] != "pass":
            break
    put(destination / "SUMMARY.json", {"slots": finished, "models_allowed": 4 if formal else 0,
                                        "source": source_identity(opts.source), "mode": opts.mode})
    return True


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
