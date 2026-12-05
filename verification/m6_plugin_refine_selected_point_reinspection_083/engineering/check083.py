"""Run actual ordinary 083 native engineering with pinned source and distinct owners."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

import numpy as np

from prepare083 import A_PRODUCT, GALLERY, ROOT, inherited, prepare
from check082 import address, load_originals, request, verify_point
from candidate081 import fail, held_wind, native_arrays, prepare as prepare_trial, score_trial
from paired082 import m4
from project078 import first, project


ensure, follow, host = inherited.ensure, inherited.follow, inherited.host
invoke, pin, prior, put, read = inherited.invoke, inherited.pin, inherited.prior, inherited.put, inherited.read
TOOL = inherited.TOOL
OP = "reinspect_reference_point"


def points(sources, leaf):
    calibration = ROOT / "engineering_inputs/POINT_CALIBRATION.json"
    expected = read(ROOT / "engineering_inputs/CASEBOOK.json")["engineering_only"]["sha256"]
    ensure(pin(calibration)["sha256"] == expected, "Engineering calibration pin changed")
    shape = sources["current"]["native"]
    ensure(pin(shape["path"]) == shape and shape["sha256"] == read(calibration)["native_sha256"], shape)
    view = sources["current"]["views"]["front"]
    selected = {}
    with np.load(shape["path"], allow_pickle=False) as native:
        faces, vertices = native["triangles"], native["world"]
        screen = project(vertices, view)[faces]
        for name, data in read(calibration)["points"].items():
            triangle, bary = first(screen, data["original_xy"])
            ids = faces[triangle]
            world = np.asarray(bary) @ vertices[ids]
            ensure(triangle == data["original_triangle"] and
                   np.linalg.norm(world - np.array(data["original_world_m"])) < .00000001, data)
            exact = {"face": triangle, "ordered_vertices": ids.tolist(), "world_m": world.tolist(), "barycentric": bary}
            addresses, _ = address(sources, exact)
            addresses["current"] = {"image_ref": view["image_ref"], "pixel": data["original_xy"]}
            selected[name] = {"source_pick": exact, "addresses": addresses, "original_xy": data["original_xy"],
                              "expected_calibrated_parent": data["front"]}
    put(leaf / "ENGINEERING_ORIGINAL_POINTS.json", {"input_calibration": pin(calibration), "points": selected})
    return selected


def deliverable_pins(leaf):
    return [pin(path) for path in sorted((leaf / "delivery").rglob("*")) if path.is_file()]


def exact_trial(rpc, leaf, session, owner, subject, before, cases, *, reinspection):
    choice = cases["artec_B/explicit_second"]
    face = choice["source_pick"]["face"]
    measured = verify_point(rpc, leaf, session, "ORIGINAL_EXPLICIT_TRIAL_POINT", choice["addresses"], face)
    inputs = {**request(session, choice["addresses"]), "op": "prepare_reference_trial", "strength": "moderate"}
    output_before = deliverable_pins(leaf)
    ready = prepare_trial(rpc, leaf, "ONE_REAL_PREPARATION", inputs)
    ensure(ready["selection"]["target"]["triangle"] == measured["target"]["triangle"] == face and
           ready["selection"]["target"]["pixel"] == choice["original_xy"] and
           ready["selection"]["reference"]["source"] == "historical", ready)
    output_after = deliverable_pins(leaf)
    ensure(output_before == output_after and before == host.base.probe(owner, leaf, "PREPARATION_HAS_ZERO_NATIVE_MOVEMENT", subject),
           "Preparation changed the native source or preexisting original photos")
    put(leaf / "PREPARATION_PUBLICATION_COMPARISON.json", {"before": output_before, "after": output_after,
         "unchanged_existing_originals": True, "preparation_generated_no_file": True})
    source = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_BEFORE")
    step = ready["next_actions"]["preview"]
    preview = follow(rpc, leaf, "TRIAL_VIA_EXACT_RETURNED_ACTION", step)
    ensure(preview["status"] == "previewed" and preview["surface_estimate"]["same_side_history"]
           ["guided_reference_relation_ref"] == step["arguments"]["relation_ref"], preview)
    ref = preview["preview_ref"]
    try:
        score = score_trial(leaf, owner, subject)
        actual = host.base.probe(owner, leaf, "ACTUAL_ACTIVE_DRAFT", subject)
        ensure(actual["evaluated"] != before["evaluated"] and actual["keys"] != before["keys"], actual)
        if reinspection:
            fail(rpc, leaf, "ORIGINAL_TICKET_REFUSED_AFTER_ACTUAL_PREVIEW", {"op": OP, "session_id": session,
                 "target": choice["addresses"]["current"]}, "guided_reference_original_image_expired_after_geometry_change")
            ensure(host.base.probe(owner, leaf, "ACTUAL_DRAFT_UNCHANGED_AFTER_EXPIRED_POINT", subject) == actual,
                   "Expired reinspection modified the active draft")
        png = invoke(rpc, leaf, "SAME_DRAFT_NEUTRAL_ORIGINALS", {"op":"view_preview", "session_id":session,
                     "preview_ref":ref, "view_set":"decision"})
        ensure(png["status"] == "preview_view" and png["preview_ref"] == ref and len(png["images"]) == 8, png)
        review = invoke(rpc, leaf, "ACTUAL_PROTECTION_AND_REVIEW", {"op":"review", "session_id":session, "preview_ref":ref})
        ensure(review["checks"]["status"] == "pass" and review["checks"]["contact_and_face_orientation"]["status"] == "pass", review)
    finally:
        reverted = invoke(rpc, leaf, "ACTUAL_ROLLBACK", {"op":"revert", "session_id":session, "preview_ref":ref})
        ensure(reverted["base_evaluated_geometry_exact"], reverted)
        restored = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_RESTORED")
        with np.load(source, allow_pickle=False) as a, np.load(restored, allow_pickle=False) as b:
            ensure(all(np.array_equal(a[key], b[key]) for key in ("world_mm", "faces")), reverted)
    return {"original_current_address": choice["addresses"]["current"], "ordinary_preparation": ready,
            "preview": ref, "score": score, "review": review, "originals_delivery": png["originals_delivery"], "reverted_exactly":True}


def configured_m4(owner, leaf, source, config, sources, original):
    companion = type(owner)(leaf / "m4_native", original, owner.support,
                            {"cycle_id": ROOT.name, "status": "available", "token": leaf.name + "-m4"},
                            deadline_ns=owner.deadline_ns)
    try:
        host.base.gui_qa(companion, "M4_SCENE_ADMISSION", "import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint('private M4 source')", leaf)
        selected = {"gallery": pin(GALLERY), "case": "artec"}
        return companion, m4.stage_m4(owner, leaf, source, config, selected, m4_owner=companion)
    except Exception:
        host.r1.closed_owner(companion)
        raise


def cycle(generation, arm, case, product_path, third_only=False):
    started = perf_counter_ns()
    prepare()
    product = read(product_path)
    runtime, source = product["product"]["identity"], Path(product["path"])
    prior.ROOT, prior.GALLERY = ROOT, GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(product["product"]["commit"]) == product["product"], "Runtime pin changed")
    sources = read(GALLERY)["cases"][case]["sources"]
    original = sources["current"]["source"]
    leaf = ROOT / "engineering" / generation / (arm + "_" + case)
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "started", "arm": arm, "case": case, "current": original, "product": pin(product_path)}
    owner = companion = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]: "point-reinspection-" + case}
        owner = launcher.Owned(leaf / "native", original, launcher.prepare(),
                              {"cycle_id": ROOT.name, "status": "available", "token": generation})
        subject = sources["current"]["object_name"]
        host.base.gui_qa(owner, "SCENE_ADMISSION", f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode=='SCULPT' and bpy.context.view_layer.objects.active==obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""", leaf)
        config, session = prior.settings(leaf, runtime, owner, case, "B", source)
        if case == "artec":
            companion, routes = configured_m4(owner, leaf, source, config, sources, original)
            if arm == "B":
                from candidate083 import configure
                config = configure(leaf, config, routes)
        before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
        result["host_ready_ns"] = perf_counter_ns() - started
        with host.r1.client(leaf / "stdio", config, runtime) as rpc:
            tools = rpc.rpc("tools/list", {})["tools"]
            result["stdio_ready_ns"] = perf_counter_ns() - started
            put(leaf / "TOOLS.json", tools)
            ops = next(tool for tool in tools if tool["name"] == TOOL)["inputSchema"]["properties"]["op"]["enum"]
            ensure(len(tools) == 7 and "compare_reference" in ops and (OP in ops) == (arm == "B" and case == "artec"), ops)
            if case == "wind":
                result["engineering"] = held_wind(rpc, leaf, session, sources)
            else:
                cases = points(sources, leaf)
                if arm == "A":
                    from manual083 import manual
                    load_originals(rpc, leaf, session, sources, ("front",))
                    result["engineering"] = manual(rpc, leaf, session, sources, routes, cases, third_only=third_only)
                else:
                    from candidate083 import candidate
                    result["engineering"] = candidate(rpc, leaf, session, sources, routes, cases, owner, subject, before,
                                                      third_only=third_only)
                result["engineering"]["exact_original_trial"] = exact_trial(rpc, leaf, session, owner, subject, before, cases,
                                                                            reinspection=arm == "B")
            native_after = host.base.probe(owner, leaf, "SOURCE_AFTER", subject)
            ensure(native_after == before, "Native source not exactly restored")
        result["status"] = "passed"
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    finally:
        if companion is not None:
            result["m4_closed"] = host.r1.closed_owner(companion)
        if owner is not None:
            result["closed"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(original["path"]) == original
        result["wall_ns"] = perf_counter_ns() - started
        put(leaf / "RESULT.json", result)
    print(leaf, result["status"], result["wall_ns"] / 1e9, flush=True)
    return result["status"] == "passed"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--arm", choices=("A", "B"), default="A")
    cli.add_argument("--case", choices=("artec", "wind"), default="artec")
    cli.add_argument("--product", type=Path)
    cli.add_argument("--third-only", action="store_true")
    args = cli.parse_args()
    if args.arm == "B" and args.product is None:
        cli.error("B needs the exact product pin")
    if args.third_only and args.case != "artec":
        cli.error("The third point recovery uses one original Artec case")
    raise SystemExit(0 if cycle(args.generation, args.arm, args.case, args.product or A_PRODUCT, args.third_only) else 1)
