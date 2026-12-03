"""Run the frozen 067 damage rule through ordinary editable Human Eye stdio."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from uuid import uuid4

from fixture067 import HERE, PRIOR_DIR, ROOT, PRIOR, CONTRACT, need, pin, put, read

sys.path.insert(0, str(PRIOR_DIR))
import run066 as old


SESSION = "eye-damage-067"
BASE_NATIVES = {case: PRIOR / "ordinary" / stage / case / "geometry/RESULT.json"
                for case, stage in (("face_normal", "physical_002"), ("face_tight", "physical_002"),
                                    ("face_wide", "physical_002"), ("wind", "physical_003"))}


def pair_comparator(case, lane):
    previous = BASE_NATIVES.get(case)
    if previous is None:
        return None
    inputs = previous.parent / "PLAN.json"
    old_plan = read(inputs)
    need(old_plan["public_asset"] == lane["asset"] and old_plan["same_explicit_local_protection"] == lane["registration"]
         and old_plan["same_matched_optics"] == lane["visual"] and lane["strength"] == "moderate",
         "A fixed 066 actual comparator differs in source, optics, permission or dose rule")
    return {"ordinary": pin(previous), "plan": pin(inputs),
            "slot": old_plan.get("explicit_visible_only")}


def product_setup(source):
    old.ROOT = ROOT
    old.SESSION = SESSION
    old.set_source(source)


def apply_lamp_control(owner, leaf):
    """Change the private normal fixture's illumination without touching any geometry."""
    cmd = ("import bpy,json\n"
           "s=bpy.context.scene\n"
           "camera=s.camera\n"
           "assert camera and camera.type=='CAMERA'\n"
           "for lamp in list(s.objects):\n"
           " if lamp.type=='LIGHT': lamp.hide_render=True\n"
           "right,up,back=camera.matrix_world.to_3x3().col[:]\n"
           "target=camera.matrix_world.translation-back*.60\n"
           "added=[]\n"
           "for x,y,power in ((.35,.4,600.),(-.5,.2,210.)):\n"
           " d=bpy.data.lights.new('067 fixed alternate light',type='AREA');d.energy=power;d.size=.85\n"
           " o=bpy.data.objects.new(d.name,d);s.collection.objects.link(o)\n"
           " o.location=target+back*.7+right*x+up*y;o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler()\n"
           " added.append({'name':o.name,'position':list(o.location),'power':power})\n"
           "bpy.context.view_layer.update()\nprint(json.dumps(added))")
    old.base.gui_qa(owner, "PHYSICAL_LAMP_CONTROL", cmd, leaf)


def configure(leaf, owner, support, source, identity, reg, optics, target, visible_only):
    need("learned" not in target, "The 066 held model must not enter the discrimination comparison")
    original = old.configure(leaf, owner, support, source, identity, reg, optics, target, visible_only)
    current = read(original)
    current["local_refine"]["eye_damage_discrimination"] = True
    path = leaf / "ARMED_DISCRIMINATOR.json"
    put(path, current)
    return path


def drive(leaf, rpc, owner, reg, lane, case, result):
    slot = old.Slot(leaf, rpc)
    tools = rpc.rpc("tools/list", {})["tools"]
    tool, = [row for row in tools if row["name"] == old.older.TOOL]
    need("assess_eye_damage" in tool["inputSchema"]["properties"]["op"]["enum"],
         "Read-only discrimination is missing from ordinary tools/list")
    put(leaf / "TOOLS.json", tools)
    read_original = old.base.probe(owner, leaf, "BEFORE_NATIVE", reg["object_name"])
    if case == "face_light":
        apply_lamp_control(owner, leaf)
        need(old.base.probe(owner, leaf, "LIGHT_NATIVE", reg["object_name"]) == read_original,
             "Only-light control changed source geometry or shape keys")
    bound = old.bind(slot, reg)
    strength = lane["strength"]
    assessment, a_envelope = slot.ask("READONLY_DAMAGE_ASSESSMENT", "assess_eye_damage",
                                     scope_ref=bound["scope_ref"], strength=strength)
    need(not a_envelope["isError"] and assessment["status"] == "assessed" and assessment["writes"] == 0
         and assessment["scope_ref"] == bound["scope_ref"]
         and assessment["evaluated_geometry_sha256"] == bound["base_geometry_sha256"],
         "Ordinary assessment was not tied to the same original current binding")
    need(old.base.probe(owner, leaf, "AFTER_READONLY_ASSESSMENT", reg["object_name"]) == read_original,
         "Read-only assessment changed native data")
    result["assessment"] = assessment
    preview, envelope = slot.ask("PREVIEW", "preview", scope_ref=bound["scope_ref"],
                                 edit=old.INTENT, strength=strength)
    result["preview"] = preview
    if envelope["isError"] or preview.get("status") != "previewed":
        need(old.base.probe(owner, leaf, "AFTER_PREVIEW_REFUSAL", reg["object_name"]) == read_original
             and not list((leaf/"delivery").glob("*.blend")), "Refusal changed the native fixture")
        result["status"] = "safe_refusal" if not envelope["isError"] else "ordinary_error_without_write"
        return
    changed = old.base.probe(owner, leaf, "LIVE_PREVIEW_NATIVE", reg["object_name"])
    need(assessment["draft_eligibility"] == "proposal_only" and changed["base"] == read_original["base"]
         and changed["evaluated"] != read_original["evaluated"]
         and preview["deformation_visibility"]["status"] == "clear", "Actual preview lacks native safety or current assessment")
    prior = assessment["surface_estimate"]
    now = preview["surface_estimate"]
    need(prior["damage_discrimination"] == now["damage_discrimination"]
         and prior["proposed_native_vertices"] == now["proposed_native_vertices"],
         "The actual preview did not reproduce the same preread damage proposal")
    selected = preview["preview_ref"]
    review, r_envelope = slot.ask("REVIEW_CURRENT", "review", preview_ref=selected)
    need(not r_envelope["isError"] and review["preview_ref"] == selected, "Actual draft was not reviewed")
    result["review"] = review
    normal = case in {"face_normal", "face_light"}
    if normal or review["checks"]["status"] != "pass":
        restored, receiver = slot.ask("REVERT_REJECTED", "revert", preview_ref=selected)
        need(not receiver["isError"] and restored["base_evaluated_geometry_exact"]
             and old.base.probe(owner, leaf, "RESTORED_NATIVE", reg["object_name"]) == read_original,
             "Ineligible preview did not roll back")
        result["status"] = "normal_control_false_write_reverted" if normal else "required_checks_refused"
        return
    result["pictures"] = slot.views(preview, "complete") | slot.views(preview, "closeup")
    reviewed, receiver = slot.ask("REVIEW_AFTER_PHOTOS", "review", preview_ref=selected)
    need(not receiver["isError"] and reviewed["checks"]["status"] == "pass", "Reviewed visual shape lost its binding")
    need(old.base.probe(owner, leaf, "ACTIVE_AFTER_PHOTOS", reg["object_name"]) == changed,
         "Photographs or checks changed the actual preview")
    save, receipt = slot.ask("SAVE_SELECTED", "commit",
                            **old.base.commit_request(preview, reviewed, "eye-damage-067-" + uuid4().hex))
    need(not receipt["isError"] and save["status"] == "saved" and save["preview_ref"] == selected,
         "No ordinary saved file")
    output = Path(save["path"]).resolve(strict=True)
    published = pin(output)
    need(output.parent == leaf/"delivery" and published["sha256"] == save["saved_sha256"]
         and list(output.parent.glob("*.blend")) == [output], "Saved generation or file identity changed")
    result.update(status="saved", save=save, delivery=published, live_native=changed, baseline_native=read_original)


def start(generation, product_ref, public, case):
    began = perf_counter_ns()
    input_index = read(public)
    lane = input_index["lanes"][case]
    reg, optics = (read(old.checked(lane[key])) for key in ("registration", "visual"))
    match = pair_comparator(case, lane)
    frozen = read(old.checked(input_index["settings"]))
    key = case if case in {"wind", "chipow"} else "face"
    owned = ROOT / "ordinary" / generation / case
    owned.mkdir(parents=True, exist_ok=False)
    product = read(product_ref)
    source = Path(product["path"])
    product_setup(source)
    ident = product["product"]["identity"]
    need(old.older.verify_product(product["product"]["commit"]) == product["product"], "Runtime export changed")
    src = old.checked(lane["asset"])
    put(owned/"PLAN.json", {"contract": CONTRACT, "runtime": pin(product_ref), "public": pin(public),
          "case": case, "asset": lane["asset"], "scope": lane["registration"], "optics": lane["visual"],
          "same_input_comparator": match, "frozen_066_weights_unused": pin(PRIOR/"learning/fit_001/MODEL.json")})
    result = {"case": case, "variant": "discriminate", "status": "incomplete"}
    owner = None
    try:
        gui = old.base.load_owner()
        gui.ASSET_SHAS = {lane["asset"]["sha256"]: case}
        support = gui.prepare()
        owner = gui.Owned(owned/"native", lane["asset"], support,
                          {"cycle_id": ROOT.name, "status": "available", "token": uuid4().hex})
        old.base.gui_qa(owner, "HOST_ADMISSION", f"import bpy\no=bpy.context.scene.objects[{reg['object_name']!r}]\n"
            "if o.mode!='OBJECT':\n assert o==bpy.context.view_layer.objects.active\n bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(o.mode)\n", owned)
        config = configure(owned, owner, support, source, ident, reg, optics, deepcopy(frozen[key]), case == "wind")
        with old.r1.client(owned/"production", config, ident) as rpc:
            drive(owned, rpc, owner, reg, lane, case, result)
    except Exception:
        result.update(status="driver_failure", exception=traceback.format_exc())
    finally:
        if owner is not None:
            try:
                result["owned_close"] = old.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failure", close_failure=traceback.format_exc())
        if result["status"] == "saved":
            try:
                result["reopen"] = old.reopened(owned, config, ident, reg, result, owner)
                result["status"] = "saved_verified"
            except Exception:
                result.update(status="saved_but_unverified", reopen_failure=traceback.format_exc())
        need(pin(src) == lane["asset"], "Original source bytes changed")
        result["wall_ns"] = perf_counter_ns() - began
        put(owned/"RESULT.json", result)
    print({"case":case,"status":result["status"],"s":result["wall_ns"]/1e9,"folder": str(owned)}, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="action", required=True)
    exp = modes.add_parser("export")
    exp.add_argument("commit")
    exp.add_argument("destination", type=Path)
    run = modes.add_parser("run")
    run.add_argument("generation")
    run.add_argument("product", type=Path)
    run.add_argument("public", type=Path)
    run.add_argument("cases", nargs="+")
    args = cli.parse_args()
    if args.action == "export":
        old.export_product(args.commit, args.destination)
    else:
        for case in args.cases:
            start(args.generation, args.product, args.public, case)
