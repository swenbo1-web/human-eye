"""Run actual native 081 reference preparation and its six-call 080 control."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

from prepare081 import GALLERY, ROOT, inherited, prepare
from check080 import boxes


ensure, follow, host = inherited.ensure, inherited.follow, inherited.host
invoke, pin, prior, put, read = inherited.invoke, inherited.pin, inherited.prior, inherited.put, inherited.read
TOOL = inherited.TOOL
ACTION = "prepare_reference_trial"


def selected(leaf, rpc, session):
    rendered = invoke(rpc, leaf, "TWO_BOX_ORIGINALS", boxes(session, "artec"))
    ensure(rendered["status"] == "regional_reference_compared" and len(rendered["originals"]) == 2 and
           all(isinstance(row["content_index"], int) for row in rendered["originals"]), rendered)
    return rendered["next_actions"]["inspect_changed_reference_material_point"]


def legacy(rpc, leaf, action, owner, subject, before, *, label="LEGACY"):
    pick = action["compare_these_points_if_selected"]
    first = follow(rpc, leaf, label + "_01_COMPARE", pick)
    located = follow(rpc, leaf, label + "_02_LOCATE", first["next_actions"]["locate"])
    region = follow(rpc, leaf, label + "_03_NATIVE_REGION", located["next_read"])
    bound = follow(rpc, leaf, label + "_04_BIND", region["next_actions"]["bind_reconstruct_eye"])
    fresh = follow(rpc, leaf, label + "_05_RECOMPARE", bound["next_actions"]["recompare_selected_points"])
    proof = follow(rpc, leaf, label + "_06_ASSESS", fresh["next_actions"]["assess"])
    ready = proof["trial_readiness"]
    ensure(first["transfer"] == fresh["transfer"] == "supported" and
           first["relation_ref"] != fresh["relation_ref"] and bound["status"] == "bound" and
           ready["can_start_reversible_preview"] and ready["moved_vertex_count"] == 0 and
           ready["trial_attempts_remaining"] == 1, proof)
    ensure(host.base.probe(owner, leaf, label + "_AFTER_READS", subject) == before, "Legacy preparation changed geometry")
    names = ("01_COMPARE", "02_LOCATE", "03_NATIVE_REGION", "04_BIND", "05_RECOMPARE", "06_ASSESS")
    receipts = [read(leaf / (label + "_" + name + ".json")) for name in names]
    return {"scope_ref": bound["scope_ref"], "selection": pick["arguments"], "before_binding": first["relation_ref"],
            "after_binding": fresh["relation_ref"], "assessment": proof,
            "phases": [{"name": name, "elapsed_wall_ns": r["wall_ns"], "text_utf8_bytes": r["text_utf8_bytes"]}
                       for name, r in zip(names, receipts, strict=True)],
            "elapsed_six_calls_ns": sum(r["wall_ns"] for r in receipts),
            "six_text_bytes": sum(r["text_utf8_bytes"] for r in receipts)}


def private_solver(leaf, config):
    spec = read(config)
    row = spec["local_refine"]["expression_repair"]["references"][0]
    target = leaf / "PRIVATE_SOLVER_HISTORY_WORLD.npz"
    original = Path(row["path"])
    inherited.stage(original, target)
    row["path"] = str(target)
    sealed = leaf / "ARMED_PRIVATE_SOLVER.json"
    put(sealed, spec)
    return sealed, (target, original)


def cycle(generation, product_path, arm, case, *, save=False, legacy_only=False, reuse_controls=None):
    begin = perf_counter_ns()
    packet = read(product_path)
    runtime, source = packet["product"]["identity"], Path(packet["path"])
    prior.ROOT, prior.GALLERY = ROOT, GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(packet["product"]["commit"]) == packet["product"], "Wrong control source")
    sources = read(GALLERY)["cases"][case]["sources"]
    original = sources["current"]["source"]
    label = "save" if save else ("legacy" if legacy_only else case)
    leaf = ROOT / "engineering" / generation / (arm + "_" + label)
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "started", "arm": arm, "case": case, "product": pin(product_path), "current": original}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]: "reference-preparation-" + case}
        support = launcher.prepare()
        owner = launcher.Owned(leaf / "native", original, support,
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
        solver = None
        if arm == "B" and case == "artec" and not save and not legacy_only and reuse_controls is None:
            config, solver = private_solver(leaf, config)
        before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
        result["host_ready_ns"] = perf_counter_ns() - begin
        with host.r1.client(leaf / "stdio", config, runtime) as rpc:
            listing = rpc.rpc("tools/list", {})["tools"]
            result["stdio_ready_ns"] = perf_counter_ns() - begin
            put(leaf / "TOOLS.json", listing)
            ops = next(x for x in listing if x["name"] == TOOL)["inputSchema"]["properties"]["op"]["enum"]
            ensure(len(listing) == 7 and "compare_reference" in ops and
                   (ACTION in ops) == (arm == "B" and case == "artec"), "Ordinary tools do not match authority")
            if arm == "A" or legacy_only:
                result["engineering"] = legacy(rpc, leaf, selected(leaf, rpc, session), owner, subject, before)
                if legacy_only:
                    from candidate081 import ALTERNATE_078, fail, prepare as prepare_trial, prepare_args
                    where = result["engineering"]
                    unrelated = prepare_args(read(ALTERNATE_078)["request"])
                    fail(rpc, leaf, "MANUAL_BOUND_SCOPE_CANNOT_BE_REPLACED", unrelated,
                         "guided_reference_preparation_different_bound_point")
                    reused = prepare_trial(rpc, leaf, "PREPARE_REUSES_EXISTING_LEGALLY_BOUND_SCOPE",
                                           prepare_args(where["selection"]))
                    ensure(reused["scope_ref"] == where["scope_ref"] and
                           reused["preparation"]["reused_bound_scope"] is True, reused)
                    where["already_bound_reused"] = reused
            else:
                from candidate081 import exercise
                result["engineering"] = exercise(rpc, leaf, session, case, sources, owner, subject, before, solver,
                                                  save=save, reuse_controls=reuse_controls)
            after = host.base.probe(owner, leaf, "SOURCE_AFTER", subject)
            expected = result["engineering"]["live_native"] if save else before
            ensure(expected == after, "Source/native state differs from final action")
        result["status"] = "passed"
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(original["path"]) == original
        result["wall_ns"] = perf_counter_ns() - begin
        put(leaf / "RESULT.json", result)
    print(leaf, result["status"], result["wall_ns"] / 1e9, flush=True)
    return result["status"] == "passed"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--product", type=Path)
    parser.add_argument("--arm", choices=("A", "B"), default="A")
    parser.add_argument("--case", choices=("artec", "wind"), default="artec")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--legacy-only", action="store_true")
    parser.add_argument("--reuse-controls", type=Path)
    args = parser.parse_args()
    if args.save and (args.arm, args.case) != ("B", "artec") or args.arm == "A" and args.case != "artec":
        parser.error("A uses Artec; save uses only B Artec")
    if args.legacy_only and (args.arm, args.case, args.save) != ("B", "artec", False):
        parser.error("The legacy control uses independent B Artec")
    if args.reuse_controls is not None and (args.arm, args.case, args.save, args.legacy_only) != ("B", "artec", False, False):
        parser.error("Only the Artec rollback lane can reuse the earlier completed negative controls")
    if args.arm == "B" and args.product is None:
        parser.error("B requires the exact product package pin")
    product = args.product or prepare()
    raise SystemExit(0 if cycle(args.generation, product, args.arm, args.case,
                                save=args.save, legacy_only=args.legacy_only, reuse_controls=args.reuse_controls) else 1)
