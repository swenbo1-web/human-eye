"""Exercise the ordinary reconstruction with the original protected editor and real Blender."""
from __future__ import annotations

import argparse
from base64 import b64decode
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
import traceback
from uuid import uuid4

import numpy as np

from fixture066 import ROOT, CONTRACT, need, pin, put, read, worker

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_repair_022"))
import run_022 as older


SESSION = "eye-surface-066"
INTENT = "reconstruct_eye"
base, r1 = older.base, older.r1


def export_product(commit, destination):
    head = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", commit + "^{commit}"], text=True).strip()
    need(commit == head, "Supply the complete fixed product commit")
    destination.mkdir(parents=True, exist_ok=False)
    archive = destination / "source.tar"
    subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", "-o", str(archive), head,
                    "human_eye_plugin", "human_eye_module1_operators", "pyproject.toml", "README.md",
                    "human_eye_foveated_renderer.py", "human_eye_hook.py", "module_2_low_token_mcp_scene_bridge.py",
                    "module_3_1_mcp_protocol_ipc_engine.py", "module_3_2_vlm_grounding_closed_loop_agent.py",
                    "module_3_3_closed_loop_control_engine.py", "native_3d_spatial_scratchpad.py"], check=True)
    output = destination / "src"
    output.mkdir()
    subprocess.run(["tar", "-xf", str(archive), "-C", str(output)], check=True)
    set_source(output)
    product = older.verify_product(head)
    return put(destination / "PRODUCT.json", {"product": product, "archive": pin(archive), "path": str(output)})


def set_source(source):
    base.ROOT = r1.ROOT = older.ROOT = ROOT
    base.SOURCE = r1.SOURCE = older.SOURCE = source
    base.SESSION = r1.SESSION = older.SESSION = SESSION


def checked(reference):
    path = Path(reference["path"])
    need(pin(path) == reference, "Pinned file differs")
    return path


@dataclass
class Slot:
    leaf: Path
    rpc: base.Client

    def ask(self, tag, operation, **arguments):
        value, response = r1.raw_call(self.rpc, operation, **arguments)
        sequence = self.rpc.sequence
        clock = read(self.rpc.folder / f"{sequence:03}_CLOCK.json")
        put(self.leaf / (tag + ".json"), {"args": {"op": operation, **arguments},
             "value": value, "is_error": response["isError"], "clock": clock,
             "image_blocks": sum(part["type"] == "image" for part in response["content"])})
        return value, response

    def views(self, draft, views):
        ref = draft["preview_ref"]
        body, message = self.ask(views.upper(), "view_preview", preview_ref=ref, view_set=views)
        need(not message["isError"] and body["status"] == "preview_view" and body["preview_ref"] == ref
             and body["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"], "Ordinary image delivery failed")
        records = {}
        for image in body["images"]:
            block = message["content"][image["content_index"]]
            data = b64decode(block["data"], validate=True)
            dim = r1.read_dimensions(data)
            need(block["mimeType"] == "image/png" and dim == [image["width"], image["height"]],
                 "Ordinary image lost format or resolution")
            out = self.leaf / f"{image['role']}.png"
            with out.open("xb") as stream:
                stream.write(data)
            stamp = pin(out)
            expected = draft["base_geometry_sha256" if image["state"] == "before" else "evaluated_geometry_sha256"]
            need(stamp["sha256"] == image["sha256"] and len(data) == image["bytes"]
                 and image["evaluated_geometry_sha256"] == expected, "Image changed or belongs to another draft")
            records[image["role"]] = {"file": stamp, "dimensions": dim, "camera": image["camera"],
                                      "geometry": expected}
        required = ("closeup",) if views == "closeup" else ("front", "target_angle", "portrait")
        need(set(records) == {name + suffix for name in required for suffix in ("_before", "_preview")}
             and all(records[name+"_before"]["camera"] == records[name+"_preview"]["camera"] for name in required),
             "Ordinary pictures failed exact same optics or role proof")
        return records


def configure(leaf, owner, support, source, identity, reg, optics, target, visible_only):
    output = leaf / "delivery"
    output.mkdir()
    native_source = pin(owner.workspace / "input.blend")
    active = {"workspace": str(leaf), "session_id": SESSION, "input_blend": native_source["path"],
              "input_sha256": native_source["sha256"], "output_root": str(output),
              "registration": reg, "visual": optics, "eye_surface": target,
              "trial_limits": {"strengths": ["moderate"], "attempts": 1},
              "reopen": {"blender_path": support["blender"]["path"], "blender_sha256": support["blender"]["sha256"]}}
    if visible_only:
        active["eye_surface_visible_only"] = True
    data = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False, "project_root": str(source),
            "state_file": str(leaf / "STATE.json"), "audit_file": str(leaf / "AUDIT.jsonl"),
            "quad_size": 128, "max_sessions": 4, "request_budget_s": 95.,
            "expected_identity": {"source_sha256": identity["source_sha256"]},
            "blender": {"host": owner.host, "port": owner.port, "timeout_s": 90.}, "local_refine": active}
    path = leaf / "LIVE_EDITABLE.json"
    put(path, data)
    return path


def bind(slot, reg):
    observed = slot.rpc.call("human_eye_scene_observe",
        {"session_id": SESSION, "response_detail": "full", "include_image": False,
         "query": {"mode": "source_region", "region": {"object": {"name": reg["object_name"]},
                   "source_triangle_indices": [reg["source_triangle"]]},
                   "reference": {"name": reg["object_name"]}, "requested_facts": ["surface_proximity"]}})
    put(slot.leaf / "REAL_REGION.json", observed)
    reference = observed["region_ref"]
    offered = observed.get("next_actions", {}).get("bind_" + INTENT)
    expected = {**base.scope_request(reference, reg), "goal": INTENT}
    need(offered is not None and offered["tool"] == older.TOOL
         and offered["arguments"] == {"session_id": SESSION, "op": "bind", **expected},
         "Actual scene observation did not offer its registered ordinary binding")
    value, response = slot.ask("BOUND", "bind", **expected)
    need(not response["isError"] and value["status"] == "bound", "Ordinary native bind did not succeed")
    return value


def drive(leaf, rpc, owner, reg, lane, case, result, foreground):
    slot = Slot(leaf, rpc)
    name = reg["object_name"]
    tools = rpc.rpc("tools/list", {})["tools"]
    schema, = [row for row in tools if row["name"] == older.TOOL]
    need(schema["inputSchema"]["properties"]["goal"]["enum"] == [INTENT], "Reconstruction is absent in tools/list")
    put(leaf / "TOOLS.json", tools)
    original = base.probe(owner, leaf, "BEFORE_NATIVE", name)
    bound = bind(slot, reg)
    preview, reply = slot.ask("PREVIEW", "preview", scope_ref=bound["scope_ref"],
                              edit=INTENT, strength=lane["strength"])
    result["preview"] = preview
    if reply["isError"] or preview.get("status") != "previewed":
        need(base.probe(owner, leaf, "UNCHANGED_AFTER_REFUSAL", name) == original
             and not list((leaf / "delivery").glob("*.blend")), "Refusal did not restore the original native state")
        result.update(status="safe_refusal", cause=preview.get("reason", preview.get("status")))
        return
    proof = preview["deformation_visibility"]
    need(proof["phase"] == "actual_endpoints" and proof["status"] == "clear"
         and all(proof[end]["status"] == "clear" for end in ("before", "after")),
         "Preview not covered by strict actual before/after native face proof")
    live = base.probe(owner, leaf, "LIVE_PREVIEW_NATIVE", name)
    need(live["evaluated"] != original["evaluated"] and live["base"] == original["base"],
         "No real editable deformation")
    ref = preview["preview_ref"]
    review, envelope = slot.ask("REVIEW_PREVIEW", "review", preview_ref=ref)
    need(not envelope["isError"] and review["preview_ref"] == ref, "Failed actual same preview review")
    result["review"] = review
    if review["checks"]["status"] != "pass" or case == "face_normal" or foreground:
        reverted, envelope = slot.ask("REVERT_UNQUALIFIED", "revert", preview_ref=ref)
        need(not envelope["isError"] and reverted["base_evaluated_geometry_exact"]
             and base.probe(owner, leaf, "RESTORE_UNQUALIFIED", name) == original,
             "Unqualified trial did not restore the original")
        status = ("unexpected_normal_trial_reverted" if case == "face_normal" else
                  "foreground_trial_reverted_without_saving" if foreground else "contact_or_guard_failed_reverted")
        result.update(status=status)
        return
    result["pictures"] = slot.views(preview, "complete") | slot.views(preview, "closeup")
    need(base.probe(owner, leaf, "AFTER_SAME_DRAFT_PHOTOS", name) == live, "Same-state pictures changed the draft")
    reviewed, envelope = slot.ask("REVIEW_AFTER_PHOTOS", "review", preview_ref=ref)
    need(not envelope["isError"] and reviewed["checks"]["status"] == "pass", "Viewed draft failed final review")
    operation = "eye-066-" + uuid4().hex
    save, envelope = slot.ask("SAVE_SELECTED", "commit", **base.commit_request(preview, reviewed, operation))
    need(not envelope["isError"] and save["status"] == "saved" and save["preview_ref"] == ref
         and save["evaluated_geometry_sha256"] == preview["evaluated_geometry_sha256"],
         "Product did not save the exact qualified selectable draft")
    blend = Path(save["path"])
    need(blend.parent == leaf / "delivery" and save["saved_sha256"] == pin(blend)["sha256"]
         and list((leaf / "delivery").glob("*.blend")) == [blend], "Delivery file is outside the one owned slot")
    result.update(status="saved", save=save, delivery=pin(blend), live_native=live, baseline_native=original)


def reopened(leaf, config, identity, reg, result, owner):
    save = result["save"]
    with r1.client(leaf / "reopen_client", config, identity) as rpc:
        slot = Slot(leaf, rpc)
        verification, response = slot.ask("VERIFY_DELIVERY", "verify_delivery", operation_id=save["operation_id"])
        need(not response["isError"] and verification["status"] == "verified" and verification["verified"]
             and not verification["save_reapplied"], "Product independent reopen failed")
    native = verification["verification"]
    stamp = native["readback"]
    need(native["process"]["pid"] == stamp["pid"] != owner.pid and native["process"]["process_reaped"]
         and stamp["evaluated_geometry_sha256"] == result["preview"]["evaluated_geometry_sha256"]
         and stamp["base_geometry_sha256_from_zero_weight"] == result["preview"]["base_geometry_sha256"]
         and all(stamp["checks"].values()), "Source and editable toggle independent proof differ")
    second, proc = worker(leaf / "native_evaluation", checked(result["delivery"]), "capture",
                          object_name=reg["object_name"], editable_key=save["layer"])
    need(second["pid"] != owner.pid and second["native_point_sha"] == result["live_native"]["evaluated"]
         and second["keys"]["disabled_native_sha"] == result["baseline_native"]["evaluated"], "Independent evaluated coordinates diverge")
    return {"product": verification, "native": second, "native_process": proc}


def stage_foreground(owner, leaf, reg, settings):
    center = np.array(reg["point_world"]) + .002 * np.array(settings["target"]["outer_axis"])
    center += .003 * np.array(reg["view_direction_outward"])
    tangent = np.array(settings["target"]["outer_axis"]) * .00042
    down = np.array(settings["target"]["down_axis"]) * .00036
    points = [(center + x*tangent + y*down).tolist() for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    base.gui_qa(owner, "PHYSICAL_FOREGROUND_CONTROL",
        "import bpy\nm=bpy.data.meshes.new('066 independent foreground fixture')\n"
        f"m.from_pydata({points!r}, [], [(0,1,2),(0,2,3)])\nm.update()\n"
        "o=bpy.data.objects.new('066 independent foreground fixture',m)\n"
        "bpy.context.scene.collection.objects.link(o)\nbpy.context.view_layer.update()\nprint(len(m.polygons))\n", leaf)


def execute(generation, ref, inputs, settings_file, case, variant, prior, visible_only, foreground=False):
    at = perf_counter_ns()
    leaf = ROOT / "ordinary" / generation / case / variant
    leaf.mkdir(parents=True, exist_ok=False)
    asset_manifest = read(inputs)
    lane = asset_manifest["lanes"][case]
    reg = read(checked(lane["registration"]))
    visual = read(checked(lane["visual"]))
    frozen = read(settings_file)
    settings = deepcopy(frozen["wind" if case == "wind" else "face"])
    if variant == "learned":
        need(prior is not None, "Prior missing")
        settings["learned"] = read(prior)
    product = read(ref)
    source, identity = Path(product["path"]), product["product"]["identity"]
    set_source(source)
    need(older.verify_product(product["product"]["commit"]) == product["product"], "The immutable product tree changed")
    use_asset = checked(lane["asset"])
    put(leaf / "PLAN.json", {"contract": CONTRACT, "inputs": pin(inputs), "product": pin(ref),
        "public_settings": pin(settings_file), "prior_model": pin(prior) if prior else None,
        "case": case, "variant": variant, "public_asset": lane["asset"], "explicit_visible_only": visible_only,
        "foreground_control": foreground,
        "same_explicit_local_protection": lane["registration"], "same_matched_optics": lane["visual"]})
    result = {"status": "incomplete", "case": case, "variant": variant}
    owner = None
    try:
        gui = base.load_owner()
        gui.ASSET_SHAS = {lane["asset"]["sha256"]: case}
        support = gui.prepare()
        owner = gui.Owned(leaf / "native", lane["asset"], support, {"cycle_id": ROOT.name,
                          "status": "available", "token": uuid4().hex})
        base.gui_qa(owner, "HOST_ADMISSION", f"import bpy\no=bpy.context.scene.objects[{reg['object_name']!r}]\n"
            "if o.mode != 'OBJECT':\n assert o == bpy.context.view_layer.objects.active\n bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(o.mode)\n", leaf)
        if foreground:
            need(case == "wind" and visible_only, "Foreground here tests only the explicit Wind visible subset path")
            stage_foreground(owner, leaf, reg, settings)
        config = configure(leaf, owner, support, source, identity, reg, visual, settings, visible_only)
        with r1.client(leaf / "production", config, identity) as rpc:
            drive(leaf, rpc, owner, reg, lane, case, result, foreground)
    except Exception:
        result.update(status="driver_failure", exception=traceback.format_exc())
    finally:
        if owner is not None:
            try:
                result["owned_close"] = r1.closed_owner(owner)
            except Exception:
                result["cleanup_failure"] = traceback.format_exc()
                result["status"] = "cleanup_failure"
        try:
            if result["status"] == "saved":
                result["reopen"] = reopened(leaf, config, identity, reg, result, owner)
                result["status"] = "saved_verified"
        except Exception:
            result.update(status="saved_but_unverified", exception=traceback.format_exc())
        need(pin(use_asset) == lane["asset"], "Original source bytes changed")
        result["wall_ns"] = perf_counter_ns() - at
        put(leaf / "RESULT.json", result)
    print({"status": result["status"], "slot": str(leaf), "wall_s": result["wall_ns"] / 1e9}, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="action", required=True)
    export = modes.add_parser("export")
    export.add_argument("commit")
    export.add_argument("destination", type=Path)
    run = modes.add_parser("run")
    run.add_argument("generation")
    run.add_argument("product", type=Path)
    run.add_argument("inputs", type=Path)
    run.add_argument("settings", type=Path)
    run.add_argument("variant", choices=("geometry", "learned"))
    run.add_argument("cases", nargs="+")
    run.add_argument("--prior", type=Path)
    run.add_argument("--visible-only", action="store_true")
    run.add_argument("--foreground", action="store_true")
    opts = cli.parse_args()
    if opts.action == "export":
        print(export_product(opts.commit, opts.destination))
    else:
        for name in opts.cases:
            execute(opts.generation, opts.product, opts.inputs, opts.settings, name, opts.variant,
                    opts.prior, opts.visible_only, opts.foreground)
