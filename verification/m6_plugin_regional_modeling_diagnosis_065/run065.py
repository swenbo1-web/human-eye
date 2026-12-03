"""Run the existing coarse-region observation and the fixed diagnosis on real product stdio."""

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from uuid import uuid4


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_active_draft_review_064"))
import run064 as previous


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065")
CONTRACT = "53f5043ec13e1806ed020c03f171acb3de57116a:docs/M6_PLUGIN_REGIONAL_MODELING_DIAGNOSIS_065_TASK.md"
SOURCES = {"A": ROOT.with_name("M6-PLUGIN-REFINE-ACTIVE-DRAFT-REVIEW-064") / "candidate_B/src",
           "B": ROOT / "candidate_B_003/src"}
COMMITS = {"A": "9d4f62e0250a81d656786c0ff23fe1e20be3b521", "B": "4b27f8dff29aa17cfdfa1a3a8f84446a116b3547"}
SESSION = "regional-modeling-065"
qa, close_owner = previous.OLD.BASE, previous.OLD.REPAIR.r1.closed_owner
need, read, put, pin = previous.need, previous.read, previous.put, previous.pin


def configured(leaf, owner, source, identity, case_id, case, *, candidate):
    output = leaf / "delivery"
    output.mkdir()
    local = owner.workspace / "input.blend"
    config = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
              "project_root": str(source), "state_file": str(leaf / "LIVE_STATE.json"),
              "audit_file": str(leaf / "LIVE_AUDIT.jsonl"), "quad_size": 128, "max_sessions": 4,
              "request_budget_s": 95., "expected_identity": {"source_sha256": identity},
              "blender": {"host": owner.host, "port": owner.port, "timeout_s": 90.}}
    if candidate:
        config["regional_modeling"] = {"workspace": str(leaf), "input_blend": str(local),
                                       "input_sha256": pin(local)["sha256"], "output_root": str(output),
                                       "session_id": SESSION, "cases": {case_id: case}}
    target = leaf / "CONFIG.json"
    put(target, config)
    return target


def request(client, leaf, tag, name, args):
    reply = client.rpc("tools/call", {"name": name, "arguments": args})
    texts = [block["text"] for block in reply["content"] if block.get("type") == "text"]
    need(len(texts) == 1, "Ordinary diagnosis must return one structured body")
    body = json.loads(texts[0])
    put(leaf / (tag + ".json"), {"name": name, "arguments": args, "body": body,
                                 "is_error": reply["isError"], "image_parts": len(reply["content"]) - 1})
    return body, reply["isError"]


def apply_light_only_control(owner, leaf, name):
    qa.gui_qa(owner, "PHYSICAL_LIGHT_ONLY", "import bpy,json\n"
              "scene=bpy.context.scene\ncam=scene.camera\npose=cam.matrix_world.copy()\n"
              f"target=pose.translation.copy()\ntarget.z=scene.objects[{name!r}].matrix_world.translation.z\n"
              "right,up,back=pose.to_3x3().col[:]\n"
              "for lamp in list(scene.objects):\n"
              " if lamp.type=='LIGHT': lamp.hide_render=True\n"
              "emitted=[]\n"
              "for x,y,power in ((.35,.40,600),(-.50,.20,210)):\n"
              " data=bpy.data.lights.new('065 alternate comparison lamp',type='AREA')\n"
              " data.energy=power;data.shape='DISK';data.size=.85\n"
              " lamp=bpy.data.objects.new(data.name,data)\n"
              " scene.collection.objects.link(lamp)\n"
              " lamp.location=target+back*.7+right*x+up*y\n"
              " lamp.rotation_euler=(target-lamp.location).to_track_quat('-Z','Y').to_euler()\n"
              " emitted.append({'location':list(lamp.location),'power':data.energy})\n"
              "bpy.context.view_layer.update()\nprint(json.dumps({'actual_lights':emitted}))\n", leaf)


def prepare_current_object(owner, leaf, name):
    qa.gui_qa(owner, "OPERATOR_OBJECT_MODE", "import bpy,json\n"
              f"obj=bpy.context.scene.objects[{name!r}]\nprior=obj.mode\n"
              "if prior!='OBJECT':\n"
              " assert bpy.context.view_layer.objects.active == obj and tuple(bpy.context.objects_in_mode)==(obj,)\n"
              " bpy.ops.object.mode_set(mode='OBJECT')\n"
              "print(json.dumps({'before':prior,'after':obj.mode,'object':obj.name,'vertices':len(obj.data.vertices)}))\n", leaf)


def run(arm, case_id, fixture, generation, *, brief=False):
    leaf = ROOT / "ordinary" / generation / case_id / arm
    leaf.mkdir(parents=True, exist_ok=False)
    source = SOURCES[arm]
    verified = read(source.parent / "PRODUCT.json")
    identity = verified["product"]["identity"]["source_sha256"]
    need(verified["commit"] == verified["product"]["commit"] == COMMITS[arm], "Wrong ordinary source")
    frozen_asset, case = fixture["asset"], fixture["case"]
    asset = pin(Path(frozen_asset["path"]))
    need((asset["sha256"], asset["bytes"]) == (frozen_asset["sha256"], frozen_asset["bytes"]),
         "Frozen source input changed")
    put(leaf / "PLAN.json", {"contract": CONTRACT, "source": verified, "asset": asset, "case": case,
                             "region_source": "public_coarse_anatomical_box_no_online_M4_handoff",
                             "world_box_m": fixture["world_box_m"], "model_sessions": 0})
    qa.ROOT = ROOT
    gui = qa.load_owner()
    gui.ASSET_SHAS = {asset["sha256"]: case_id}
    window = {"status": "available", "cycle_id": ROOT.name, "token": uuid4().hex}
    result = {"status": "incomplete", "arm": arm, "case_id": case_id}
    owner = client = None
    start = perf_counter_ns()
    try:
        owner = gui.Owned(leaf / "native", asset, gui.prepare(), window)
        qa.gui_qa(owner, "PRIVATE_AUTOSAVE", "import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\n"
                   "print(not bpy.context.preferences.filepaths.use_auto_save_temporary_files)\n", leaf)
        prepare_current_object(owner, leaf, case["object_name"])
        if case_id == "controlled_face_lighting":
            apply_light_only_control(owner, leaf, case["object_name"])
        config = configured(leaf, owner, source, identity, case_id, case, candidate=arm == "B")
        client = qa.Client(leaf / "ordinary", config, source)
        init = client.initialize()
        put(leaf / "INITIALIZE.json", init)
        need(init["_meta"]["human_eye"]["source_sha256"] == identity, "Actual provider source changed")
        catalog = client.rpc("tools/list", {})
        put(leaf / "TOOLS.json", catalog)
        offer = {row["name"] for row in catalog["tools"]}
        need(("human_eye_regional_modeling" in offer) == (arm == "B"), "Actual provider did not expose its expected route")
        selector = {"name": case["object_name"]}
        ordinary = {"session_id": SESSION, "include_image": False, "query": {
            "mode": "source_region", "region": {"object": selector, "world_box_m": fixture["world_box_m"]},
            "reference": selector, "requested_facts": ["surface_proximity"]}}
        coarse, coarse_error = request(client, leaf, "COARSE_REGION", "human_eye_scene_observe", ordinary)
        result.update(coarse_status=coarse.get("status"), coarse_error=coarse_error)
        if coarse_error:
            directory, _ = request(client, leaf, "ORDINARY_DIRECTORY", "human_eye_scene_observe",
                                   {"session_id": SESSION, "include_image": False, "query": {"mode": "directory"}})
            result["directory_status"] = directory.get("status")
        if arm == "B":
            args = {"session_id": SESSION, "case_id": case_id}
            if not brief:
                args["response_detail"] = "full"
            evidence, error = request(client, leaf, "ACTUAL_DIAGNOSIS", "human_eye_regional_modeling",
                                      args)
            result.update(diagnosis_status=evidence.get("status"), diagnosis_error=error)
            if not error:
                need(evidence["native_binding"]["input_sha256"] == asset["sha256"] and evidence["writes"] == 0,
                     "Actual diagnosis lost its read-only source binding")
        result["status"] = "closed_business" if not result.get("diagnosis_error") else "diagnosis_refused"
    except Exception:
        result.update(status="driver_failed", failure=traceback.format_exc())
    finally:
        try:
            if client is not None:
                result["stdio_exit"] = client.close()
        except Exception:
            result.update(status="cleanup_failed", stdio_failure=traceback.format_exc())
        finally:
            try:
                if owner is not None:
                    result["blender_exit"] = close_owner(owner)
                need(pin(Path(asset["path"])) == asset, "Frozen source changed during the run")
            except Exception:
                result.update(status="cleanup_failed", custody_failure=traceback.format_exc())
            finally:
                result["wall_ns"] = perf_counter_ns() - start
                put(leaf / "RESULT.json", result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("arm", choices=("A", "B"))
    cli.add_argument("generation")
    cli.add_argument("manifest", type=Path)
    cli.add_argument("case_id", nargs="+")
    cli.add_argument("--brief", action="store_true")
    args = cli.parse_args()
    fixtures = read(args.manifest)
    for key in args.case_id:
        print(json.dumps(run(args.arm, key, fixtures[key], args.generation, brief=args.brief), ensure_ascii=False), flush=True)
