"""Qualify the copied 003 scene through both actual ordinary host profiles."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

from runtime_r1 import (CONTRACT, HERE, ORIGINAL, PUBLIC, RUNTIME, check, helper, need, now, old, pin, prepare_scope,
                        public_fixture, read, save)


INSPECT = """
import bpy,hashlib,json,os
from pathlib import Path

obj,=[obj for obj in bpy.context.view_layer.objects if obj.type=='MESH' and len(obj.data.vertices)==28318 and obj.visible_get()]
images=[]
for image in bpy.data.images:
    packed=image.packed_file
    if packed is None:
        if image.source=='FILE':
            images.append({'name':image.name,'filepath':image.filepath,'resolved':bpy.path.abspath(image.filepath),'packed':None})
        continue
    images.append({'name':image.name,'filepath':image.filepath,'resolved':bpy.path.abspath(image.filepath),
        'packed':len(packed.data),'packed_sha256':hashlib.sha256(packed.data).hexdigest(),
        'paths':[entry.filepath for entry in image.packed_files]})
print('KNOWN='+json.dumps({'pid':os.getpid(),'filepath':bpy.data.filepath,'mesh':obj.data.name,'object_name':obj.name,
    'vertices':len(obj.data.vertices),'materials':[slot.material.name for slot in obj.material_slots],
    'uv_layers':list(obj.data.uv_layers.keys()),'images':images,'texts':list(bpy.data.texts.keys()),
    'libraries':list(bpy.data.libraries.keys()),'scene_custom_properties':[list(x.keys()) for x in bpy.context.scene.objects]},
    ensure_ascii=False))
"""


def verify_from_gui(facts, owner):
    loaded = owner.workspace / "input.blend"
    need(Path(facts["filepath"]).resolve(strict=True) == loaded and facts["pid"] == owner.pid
         and facts["vertices"] == 28318 and facts["mesh"] == "Character mesh"
         and facts["materials"] == [f"Material {i:02}" for i in range(1, 6)]
         and not facts["texts"] and not facts["libraries"] and not any(facts["scene_custom_properties"]),
         "The true native source, display metadata or history scope differs")
    images = facts["images"]
    need(len(images) == 4 and all(item["packed"] > 0 and len(item["packed_sha256"]) == 64 and item["paths"]
                                 for item in images), "Only the four original packed textures may appear")
    for item in images:
        hints = [item["filepath"], *item["paths"]]
        resolved = Path(item["resolved"]).resolve()
        paths = [hint.replace("\\", "/") for hint in hints]
        need(all(hint.startswith("//textures/") and (owner.workspace / hint[2:]).resolve() == resolved
                 for hint in paths) and resolved.is_relative_to(owner.workspace / "textures"),
             "A true loaded texture fallback escaped its current private instance")


def exercise(app, opened, owner, folder, arm, actions):
    def call(tool, args, server=old.NATIVE):
        return old.invoke(app, opened, server, tool, args, actions)

    status = helper.json_line(call("get_addon_status", {}))
    need(status.get("telemetry_consent") is False, "Native tool telemetry did not remain disabled")
    facts = helper.json_line(call("execute_blender_code", {"code": INSPECT}), "KNOWN")
    verify_from_gui(facts, owner)
    before = helper.native_snapshot(owner, folder, "before_optional_observer")
    observation = None
    if arm == "B":
        response = call(old.OBSERVATION_TOOL, {}, old.OBSERVE)
        observation = helper.actual_observation(folder, "current_eye_region", response)
        body = observation["body"]
        native_file, = (folder / "observer").glob("*/*/NATIVE_OBSERVED.json")
        native = read(native_file)
        need(body["source_object"] == facts["object_name"] and body["file_basename"] == "input.blend"
             and body["mode"] == "material" and body["render_count"] == 3 and native["pid"] == owner.pid
             and all(native[key] == body[key] for key in ("source_object", "mode", "render_count", "live_version_sha256"))
             and native["same_native_geometry_normals_material_bindings_and_view_state"],
             "The actual B read did not return the expected live eyes and restored native state")
        observation["native"] = pin(native_file)
    after = helper.native_snapshot(owner, folder, "after_optional_observer")
    helper.same_source(before, after)
    result = helper.json_line(call("execute_blender_code", {"code": helper.SAVE_CODE}), "KNOWN")
    saved = pin(owner.workspace / "result.blend")
    need(Path(result["saved"]).resolve(strict=True) == check(saved) and result["finished"] == ["FINISHED"]
         and result["pid"] == owner.pid, "Actual ordinary save did not produce the owned R1 file")
    return {"native_status": status, "inspected": facts, "saved": saved, "save_stdout": result,
            "before_observation": before, "after_observation": after, "observed": observation}


def once(folder, fixture, gui, support, arm):
    folder.mkdir(parents=True, exist_ok=False)
    owner = app = None
    actions = []
    result = {"status": "fail", "arm": arm, "started_ns": now()}
    try:
        work, owner, guide = old.prepare_cell(folder, fixture, gui, support)
        result.update(owned_blender_pid=owner.pid, native_ready_ns=now(), owned_input=pin(owner.workspace / "input.blend"))
        need(result["owned_input"]["sha256"] == fixture["current_blend"]["sha256"], "Wrong private copied bytes")
        result["guard"] = old.isolated_blender(owner)
        binding = old.configure(folder, work, owner, arm)
        app = old.ctl.r1.App(folder, work.resolve(), binding)
        opened = result["opened"] = old.open_app(app, binding, guide.resolve())
        result["status_gate"] = exercise(app, opened, owner, folder, arm, actions)
        result["status"] = "pass"
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if app:
            try:
                closed = result["app_close"] = app.close()
                need(not closed["forced"] and not closed["pids"] and closed["exit_code"] == 0 and closed["readers_joined"],
                     "App Job or reader did not close")
                result["connectors"] = old.launcher_receipts(folder, closed, owner.identity_tools)
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner:
            try:
                close = result["gui_close"] = owner.close()
                need(close["process_reaped"] and not close["released_port"]["any_listener"]
                     and close["source_unchanged"] and close["owned_copy_unchanged"], "Private owner state not recovered")
                tmp = owner.workspace / "temp/quit.blend"
                result["ordinary_private_quit_cache"] = pin(tmp) if tmp.is_file() else None
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        elif (folder / "native").exists():
            receipt = old.core.recovered_gui_startup(folder / "native", gui, support)
            result["known_reaped_startup_failure" if receipt else "gui_cleanup_failure"] = receipt or "Missing owned close"
        result["calls"] = actions
        transmissions = old.ctl.prior.observed_transmit(folder)
        result["model_submissions"] = len(transmissions)
        result["ended_ns"] = now()
        if transmissions:
            result["status"] = "fail"
        save(folder / "RESULT.json", result)
        print(arm, result["status"], result.get("error", ""), result.get("app_cleanup_failure", ""), flush=True)
    return result


def comparable(one, two):
    normalize = lambda x: [{k: v for k, v in image.items() if k != "resolved"} for image in x["images"]]
    first, second = (row["status_gate"]["inspected"] for row in (one, two))
    peers = set(first) - {"images", "filepath", "pid"}
    return all(first[k] == second[k] for k in peers) and normalize(first) == normalize(second)


def main(generation, reuse_a):
    need(generation.startswith("preflight_") and generation[10:].isdigit(), "Fresh numbered preflight required")
    began = now()
    generated = prepare_scope()
    fixture = public_fixture()
    folder = RUNTIME / generation
    folder.mkdir(exist_ok=False)
    gui, support = old.prepare_gui(fixture)
    sources = [pin(Path(__file__)), pin(HERE / "runtime_r1.py")]
    outcomes, catalogs, receipts = {}, {}, {}
    for arm in "AB":
        if arm == "A" and reuse_a is not None:
            original = check(pin(reuse_a))
            need(original.is_relative_to(RUNTIME.resolve()),
                 "Prior identical A route must remain in the R1 archive")
            baseline = read(original)
            need(baseline["contract"] == CONTRACT and baseline["fixture"] == pin(PUBLIC)
                 and baseline["model_submissions"] == 0 and baseline["auditing_support"] == generated
                 and baseline["native"] == old.actual_native()
                 and pin(original.parent / "PREFLIGHT_SOURCE.py")["sha256"] == baseline["source_files"][0]["sha256"],
                 "Prior A route, source or ready bytes changed")
            prior_receipt = check(baseline["arms"]["A"])
            row = read(prior_receipt)
            need(row["status"] == "pass" and row["owned_input"]["sha256"] == fixture["current_blend"]["sha256"],
                 "Root A readiness is not recoverable")
            receipts[arm] = pin(prior_receipt)
        else:
            row = once(folder / arm, fixture, gui, support, arm)
            receipts[arm] = pin(folder / arm / "RESULT.json")
        outcomes[arm] = row
        if "opened" in row:
            catalogs[arm] = row["opened"]["catalog"]
        if row.get("gui_cleanup_failure") or row.get("app_cleanup_failure") or row["model_submissions"]:
            break
    paired = set(outcomes) == set("AB") and all(row["status"] == "pass" for row in outcomes.values())
    same_native = paired and read(check(catalogs["A"]))[old.NATIVE] == read(check(catalogs["B"]))[old.NATIVE]
    bound = paired and comparable(outcomes["A"], outcomes["B"])
    status = "pass" if same_native and bound else "fail"
    data = {"status": status, "contract": CONTRACT, "fixture": pin(PUBLIC), "prior_formal": pin(ORIGINAL),
            "arms": receipts, "catalogs": catalogs, "unchanged_a_reused": pin(reuse_a) if reuse_a else None,
            "native_catalogs_equal": same_native, "same_native_material_and_local_texture_facts": bound,
            "native": old.actual_native(), "model_submissions": sum(r["model_submissions"] for r in outcomes.values()),
            "wall_ns": now() - began, "source_files": sources, "auditing_support": generated, "gui_support": support}
    save(folder / "RESULT.json", data)
    print(status, pin(folder / "RESULT.json"), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("--reuse-a", type=Path)
    args = cli.parse_args()
    main(args.generation, args.reuse_a)
