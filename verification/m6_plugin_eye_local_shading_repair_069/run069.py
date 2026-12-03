"""Freeze the registered sources and exercise the scoped shading operations over ordinary stdio."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069")
BASE = ROOT.with_name("M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068")
SESSION = "eye-local-shading-069"
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_surface_reconstruction_066"))
import run066 as old
from fixture066 import need, pin, put, read


def reg(source, guide, permit, slot, *, halfspan=3.5, kind="historical_same_skin"):
    return {"triangle": source["source_triangle"], "polygon": source["source_polygon"],
            "corners": source["source_vertices"], "anchor_loops": source["source_corner_loops"],
            "barycentric": source["barycentric"], "material_slot": slot,
            "geometry_axis": [0., 1., 0.], "geometry_halfspan_mm": halfspan,
            "reference": {"id": "registered-skin-style", "source_sha256": guide["sha256"], "kind": kind,
                          "directions": guide["rows"]},
            "permission": None if permit is None else {"id": "private-skin-shading", "loops": permit}}


def freeze(destination):
    destination.mkdir(parents=True, exist_ok=False)
    source_wind = BASE / "presentation/wind_001/open_images/open/01.blend"
    photographs = ROOT / "appearance/wind_001/PREIMAGE_PLAN.json"
    source_wind_visual = read(photographs)
    product_preflight = ROOT / "native/product_001/WRITE_RESULT.json"
    planned = read(product_preflight)["plan"]
    guide = [{"loop": i, "normal": v} for i,v in zip(planned["loops"], planned["target_normals"], strict=True)]
    past = read(BASE / "method/wind_001/SOURCE_RELEASE.json")["v22"]
    award = read(BASE / "intake/frozen_001/INPUTS.json")["lanes"]["wind"]
    wind_reg = read(old.checked(award["registration"]))
    optics = read(old.checked(award["visual"]))
    primary = reg(wind_reg, {"sha256": past["sha256"], "rows": guide}, list(planned["loops"]), 4)
    protected = source_wind_visual["anchors"]["protected"]
    old_info = read(BASE / "appearance/factorial_001/read_v22/NATIVE.json")
    wind_state = read(BASE / "presentation/wind_001/WIND_COMPARISON.json")["actual_candidate_native"]
    with np.load(old.checked(wind_state), allow_pickle=False) as mesh, np.load(old.checked(old_info["native"])) as historical:
        side = int(protected["triangle"])
        loops = mesh["loops"][side].tolist()
        tags = {"source_triangle": side, "source_polygon": int(mesh["polygons"][side]),
                "source_vertices": mesh["faces"][side].tolist(), "source_corner_loops": loops,
                "barycentric": protected["barycentric"]}
        extra = reg(tags, {"sha256": past["sha256"], "rows": [
            {"loop": i, "normal": historical["normal"][i].tolist()} for i in loops]},
                    None, int(mesh["material"][side]))
    disk = ROOT / "yunhex/fixture_002"
    references = read(disk / "FROZEN_INPUTS.json")
    guide_config = read(disk / "public/GUIDE.json")
    other_reg = read(disk / "public/REGISTRATION.json")
    other_visual = read(disk / "public/VISUAL.json")
    for view in ("front", "target_angle"):
        if other_visual["views"][view]["crop"] is None:
            other_visual["views"][view]["crop"] = [0, 0, other_visual["size"], other_visual["size"]]
    other = reg(other_reg, {"sha256": references["approved_reference"]["sha256"], "rows": guide_config["guide"]},
                guide_config["allowed_loops"], guide_config["approved_skin_material_indices"][0], kind="approved_same_pose")
    cases = {"wind": {"asset": pin(source_wind), "registration": wind_reg, "visual": optics, "patches": [primary,extra]}}
    for label, asset in references["sources"].items():
        cases["yunhex_" + label] = {"asset": asset, "registration": other_reg, "visual": other_visual, "patches": [other]}
    cases["yunhex_after_assess_foreground"] = deepcopy(cases["yunhex_normal_only"])
    cases["yunhex_after_review_foreground"] = deepcopy(cases["yunhex_normal_only"])
    cases["yunhex_after_review_light"] = deepcopy(cases["yunhex_normal_only"])
    return put(destination / "INPUTS.json", {"contract": "ba6de27b27406bd99d28caeff41c51912a824045",
               "same_renderer_wind": pin(photographs), "historical_design_wind": past,
               "current_wind": pin(source_wind), "normal_preflight": pin(product_preflight),
               "yunhex_public_reference": pin(disk / "public/GUIDE.json"), "cases": cases,
               "limits": {"allowed_displacements_mm": 0, "maximum_angle_deg": 60,
                          "read_models": 0, "runs": "two physical trials for each qualified candidate, one delivery",
                          "mathematical_policy": "full triangles from approved corners, both registered ortho directions"}})


def configure(leaf, owner, support, source, identity, lane):
    ordinary = old.configure(leaf, owner, support, source, identity, lane["registration"], lane["visual"], {}, False)
    config = read(ordinary)
    editor = config["local_refine"]
    for field in ("eye_surface", "trial_limits"):
        del editor[field]
    editor["eye_shading"] = {"patches": lane["patches"]}
    path = leaf / "ARMED.json"
    put(path, config)
    return path


def call_assess(slot, tag, reg, face):
    observed = slot.rpc.call("human_eye_scene_observe", {
        "session_id": SESSION, "response_detail": "full", "include_image": False,
        "query": {"mode": "source_region", "region": {"object": {"name": reg["object_name"]},
                  "source_triangle_indices": [face]}, "reference": {"name": reg["object_name"]},
                  "requested_facts": ["surface_proximity"]}})
    put(slot.leaf / (tag + "_SOURCE.json"), observed)
    return slot.ask(tag, "assess_shading", region_ref=observed["region_ref"])


def photographs(slot, title, current, phase):
    folder = slot.leaf / title
    folder.mkdir()
    recorder = old.Slot(folder, slot.rpc)
    draft = {"preview_ref": current["preview_ref"], "base_geometry_sha256": phase["base_sha256"],
             "evaluated_geometry_sha256": current["checks"]["state_sha256"]}
    return recorder.views(draft, "complete") | recorder.views(draft, "closeup")


def blocker(owner, leaf, reg):
    before = np.asarray(reg["point_world"])
    normal = np.asarray(reg["view_direction_outward"])
    at = before + normal * (.002 / reg["units_m"])
    delta = .0003 / reg["units_m"]
    coords = [(at + np.array((0, y * delta, z * delta))).tolist()
              for y,z in ((-1,-1),(1,-1),(1,1),(-1,1))]
    old.base.gui_qa(owner, "AFTER_ASSESS_FOREGROUND",
        "import bpy\nm=bpy.data.meshes.new('069 visibility control')\n"
        f"m.from_pydata({coords!r}, [], [(0, 1, 2), (0, 2, 3)])\nm.update()\n"
        "o=bpy.data.objects.new('069 visibility control',m)\n"
        "bpy.context.scene.collection.objects.link(o)\nbpy.context.view_layer.update()\nprint(o.name)\n", leaf)


def drive(case, leaf, owner, client, lane, result):
    slot = old.Slot(leaf, client)
    reg = lane["registration"]
    subject = reg["object_name"]
    listed = client.rpc("tools/list", {})["tools"]
    tool, = [row for row in listed if row["name"] == old.older.TOOL]
    need(len(listed) == 7 and "assess_shading" in tool["inputSchema"]["properties"]["op"]["enum"], "No ordinary shading tool")
    put(leaf/"TOOLS.json", listed)
    before = old.base.probe(owner, leaf, "NATIVE_BEFORE", subject)
    available, _ = slot.ask("DISCOVER", "assess_shading")
    need(len(available.get("next_observations", [])) == len(lane["patches"]), "Missing ordinary discovery")
    if case == "wind":
        protected, envelope = call_assess(slot, "PROTECTED", reg, lane["patches"][1]["triangle"])
        need(not envelope["isError"] and protected["reason"] == "protection_allows_observation_only"
             and "next_requests" not in protected, "Protected area received a write action or no diagnosis")
        refused, envelope = slot.ask("PROTECTED_WRITE_REFUSED", "preview_shading", assessment_ref="protected-observation",
                                    reference_id="registered-skin-style")
        need(envelope["isError"], "Protected observation served as a writable reference")
        result["protected_shading"] = protected
        result["protected_preview_rejection"] = refused
    assessed, response = call_assess(slot, "ASSESS", reg, lane["patches"][0]["triangle"])
    result["assessed"] = assessed
    if response["isError"] or assessed["status"] != "assessed":
        restored = old.base.probe(owner, leaf, "NATIVE_KEPT", subject)
        result.update(status="safe_custody_refusal" if before == restored else "control_geometry_changed",
                      expected_control=case not in {"wind","yunhex_normal_only"},
                      reached_read_only_measurement=not response["isError"], input_unchanged=before == restored)
        return
    need(case not in {"yunhex_normal", "yunhex_lighting_only", "yunhex_occluded"}, "Unsafe positive in a frozen control")
    args = {k:v for k,v in assessed["next_requests"]["try_shading"].items() if k not in {"session_id","op"}}
    if case == "yunhex_after_assess_foreground":
        blocker(owner, leaf, reg)
        stopped, reply = slot.ask("STALE_PREVIEW_DENIED", "preview_shading", **args)
        restored = old.base.probe(owner, leaf, "NATIVE_KEPT_WITH_FOREGROUND", subject)
        need(reply["isError"] and restored == before and not list((leaf/"delivery").glob("*.blend")),
             "Occluded existing assessment permitted a write")
        result.update(status="stale_prewrite_refused", refusal=stopped)
        return
    trial, envelope = slot.ask("FIRST_PREVIEW", "preview_shading", **args)
    result["first_preview"] = trial
    need(not envelope["isError"] and trial["checks"]["status"] == "pass", "Ordinary first draft failed")
    review, envelope = slot.ask("FIRST_REVIEW", "review", preview_ref=trial["preview_ref"])
    need(not envelope["isError"] and review["checks"]["status"] == "pass", "Ordinary first review failed")
    if case == "wind":
        draft_digest = trial["checks"]["state_sha256"]
        invalid, envelope = slot.ask("ACTIVE_PROTECTED_WRITE_REFUSED", "preview_shading",
                                     assessment_ref="protected-observation", reference_id="registered-skin-style")
        need(envelope["isError"], "Protected preview supplanted active authorized preview")
        reread, envelope = slot.ask("ACTIVE_DRAFT_RETAINED", "review", preview_ref=trial["preview_ref"])
        need(not envelope["isError"] and reread["checks"]["state_sha256"] == draft_digest,
             "Protected refusal changed prior draft")
    reverted, envelope = slot.ask("REVERT", "revert", preview_ref=trial["preview_ref"])
    need(not envelope["isError"] and reverted["exact_baseline_restored"]
         and before == old.base.probe(owner, leaf, "NATIVE_AFTER_REVERT", subject), "Failed precise reverting")
    result["reverted"] = reverted
    current, envelope = slot.ask("RECREATED_PREVIEW", "preview_shading", **args)
    need(not envelope["isError"] and current["checks"] == trial["checks"], "Did not reproduce the same draft")
    result["preview"] = current
    ref = current["preview_ref"]
    result["pictures"] = photographs(slot, "selected", current, assessed)
    review, envelope = slot.ask("SELECTED_REVIEW", "review", preview_ref=ref)
    need(not envelope["isError"] and review["checks"]["status"] == "pass", "Missing exact selected review")
    result["review"] = review
    args = {"preview_ref": ref, "review_ref": review["review_ref"], "operation_id": "shading-069-" + case,
            "delivery": "save_copy_and_reopen"}
    refused, envelope = slot.ask("WRONG_REVIEW_REFUSED", "commit", **{**args, "review_ref": "different-shading-draft"})
    need(envelope["isError"] and not list((leaf/"delivery").glob("*.blend")), "Inexact prior review could save")
    if case.startswith("yunhex_after_review"):
        if case.endswith("foreground"):
            blocker(owner, leaf, reg)
        else:
            old.base.gui_qa(owner, "LATE_EXTERNAL_LIGHT_EDIT",
                "import bpy\nl=next(o for o in bpy.context.scene.objects if o.type=='LIGHT')\n"
                "l.data.energy*=1.5\nprint(l.data.energy)\n", leaf)
        refused, envelope = slot.ask("STALE_SAVE_DENIED", "commit", **args)
        need(envelope["isError"] and not list((leaf/"delivery").glob("*.blend")), "Stale draft could save")
        restored, envelope = slot.ask("REVERT_STALE_DRAFT", "revert", preview_ref=ref)
        need(not envelope["isError"] and restored["external_reobserve_required"]
             and before == old.base.probe(owner, leaf, "NATIVE_KEPT_WITH_EXTERNAL_EDIT", subject),
             "Stale rollback erased external state or changed the subject")
        result.update(status="stale_save_refused_then_removed", refusal=refused, stale_reverted=restored)
        return
    saved, envelope = slot.ask("SAVE_SELECTED", "commit", **args)
    need(not envelope["isError"] and saved["status"] == "saved" and saved["preview_ref"] == ref,
         "Ordinary selected save failed")
    result.update(status="saved", save=saved, delivery=pin(Path(saved["path"])))
    repeated, envelope = slot.ask("SAVE_RECEIPT_REUSED", "commit", **args)
    need(not envelope["isError"] and repeated == saved and len(list((leaf/"delivery").glob("*.blend"))) == 1,
         "Matched operation could repeat the actual save")


def launch(generation, candidate, public, case):
    begin = perf_counter_ns()
    product = read(candidate)
    old.ROOT, old.SESSION = ROOT, SESSION
    source = Path(product["path"])
    old.set_source(source)
    need(old.older.verify_product(product["product"]["commit"]) == product["product"], "Pinned product changed")
    lane = read(public)["cases"][case]
    asset = old.checked(lane["asset"])
    leaf = ROOT / "ordinary" / generation / case
    leaf.mkdir(parents=True, exist_ok=False)
    put(leaf / "PLAN.json", {"cycle": ROOT.name, "case": case, "source": pin(asset), "inputs": pin(public),
                            "product": pin(candidate)})
    result = {"case": case, "status": "pending"}
    owner = None
    config = None
    identity = product["product"]["identity"]
    try:
        gui = old.base.load_owner()
        gui.ASSET_SHAS = {lane["asset"]["sha256"]: case}
        support = gui.prepare()
        owner = gui.Owned(leaf/"native", lane["asset"], support, {"cycle_id": ROOT.name, "status": "available", "token": generation})
        subject = lane["registration"]["object_name"]
        old.base.gui_qa(owner, "HOST_ADMISSION", f"import bpy\no=bpy.context.scene.objects[{subject!r}]\n"
            "if o.mode != 'OBJECT':\n assert o==bpy.context.view_layer.objects.active\n bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(o.mode)\n", leaf)
        config = configure(leaf, owner, support, source, identity, lane)
        with old.r1.client(leaf/"production", config, identity) as client:
            drive(case, leaf, owner, client, lane, result)
    except Exception:
        result["exception"] = traceback.format_exc()
        if result["status"] != "saved":
            result["status"] = "driver_failure"
    finally:
        if owner is not None:
            result["owned_close"] = old.r1.closed_owner(owner)
        if result["status"] == "saved":
            try:
                with old.r1.client(leaf/"independent_client", config, identity) as client:
                    receipt, envelope = old.Slot(leaf, client).ask("VERIFY_DELIVERY", "verify_delivery",
                                                                  operation_id=result["save"]["operation_id"])
                result["reopen"] = receipt
                result["status"] = "saved_verified" if not envelope["isError"] and receipt["verified"] else "saved_unverified"
            except Exception:
                result.update(status="saved_unverified", reopen_failure=traceback.format_exc())
        need(pin(asset) == lane["asset"], "Immutable native asset changed")
        result["wall_ns"] = perf_counter_ns() - begin
        put(leaf/"RESULT.json", result)
    print(case, result["status"], result["wall_ns"]/1e9, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    ops = cli.add_subparsers(dest="op", required=True)
    pins = ops.add_parser("freeze")
    pins.add_argument("destination", type=Path)
    export = ops.add_parser("export")
    export.add_argument("commit")
    export.add_argument("destination", type=Path)
    run = ops.add_parser("run")
    run.add_argument("generation")
    run.add_argument("candidate", type=Path)
    run.add_argument("public", type=Path)
    run.add_argument("cases", nargs="+")
    args = cli.parse_args()
    if args.op == "freeze":
        print(freeze(args.destination))
    elif args.op == "export":
        print(old.export_product(args.commit, args.destination))
    else:
        for label in args.cases:
            launch(args.generation, args.candidate, args.public, label)
