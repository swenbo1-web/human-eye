"""Exercise actual Blender and product stdio with separate isolated 080 sessions."""
from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile
from time import perf_counter_ns
import traceback

from prepare080 import A_PRODUCT, GALLERY, ROOT, VERIFY, prepare, inherited


ensure, follow, host = inherited.ensure, inherited.follow, inherited.host
invoke, pin, prior, put, read = inherited.invoke, inherited.pin, inherited.prior, inherited.put, inherited.read
TOOL = inherited.TOOL


def selection(version, view, bounds, sources=None):
    identity = ({"source": version, "view": view} if sources is None else
                {"image_ref": sources[version]["views"][view]["image_ref"]})
    box = dict(zip(("x1", "y1", "x2", "y2"), bounds))
    return {**identity, "box": box}


def boxes(session, case, sources=None):
    target, donor = inherited.inputs(case)["B_TWO_BOXES"]
    return {"op": "compare_reference", "session_id": session,
            "target": selection(*target, sources=sources), "reference": selection(*donor, sources=sources),
            "feature": "cheekward_slope" if case == "wind" else "horizontal_relief"}


def denied(rpc, leaf, label, args, reason):
    value = invoke(rpc, leaf, label, args, expect_error=True)
    ensure(reason in value["error"] and value["host_mutation_started"] is False, value)
    return value


def cold_baseline(rpc, leaf, session, case, sources):
    by_alias = boxes(session, case)
    by_id = {**boxes(session, case, sources), "preserve": prior.PRESERVE}
    denied(rpc, leaf, "COLD_REF_ALIASES", {**by_alias, "preserve": prior.PRESERVE},
           "guided_reference_pixel_arguments_invalid")
    denied(rpc, leaf, "COLD_REF_IDS", by_id, "guided_reference_read_exact_original_images_first")
    role = "front" if case == "artec" else "oblique"
    inherited.gallery(rpc, leaf, session, roles=(role,))
    warm = invoke(rpc, leaf, "WARM_REF_IDS", by_id)
    ensure(warm["status"] == "regional_reference_compared" and warm["writes"] == 0, warm)
    detailed = invoke(rpc, leaf, "EXPLICIT_POINTS", {**by_id, "measurement_detail": "points"})
    for side in ("target", "reference"):
        ensure(warm[side]["sample_grid"] == detailed[side]["sample_grid"], detailed)
    return {"legacy_two_boxes_with_originals_first": True}


def private_gallery(leaf, case):
    bundle = read(GALLERY)
    record = bundle["cases"][case]["sources"]["historical"]["views"]["front"]["file"]
    original = Path(record["path"])
    private = leaf / "BAD_ORIGINAL_REPLICA.png"
    copyfile(original, private)
    pin_before = pin(private)
    ensure(pin_before["sha256"] == record["sha256"], pin_before)
    record["path"] = str(private)
    manifest = leaf / "PRIVATE_ORIGINAL_MANIFEST.json"
    put(manifest, bundle)
    # A publisher pinned this full PNG. This separate private copy now has its final 4096 bytes missing.
    with private.open("r+b") as stream:
        stream.truncate(private.stat().st_size - 4096)
    put(leaf / "PRIVATE_ORIGINAL_DAMAGE_PROOF.json", {"required": pin_before, "actual": pin(private),
                                                     "frozen_original": pin(original)})
    return manifest, (private, original)


def cycle(generation, product_path, arm, case, *, save=False, damaged=False):
    started = perf_counter_ns()
    packet = read(product_path)
    runtime, source = packet["product"]["identity"], Path(packet["path"])
    prior.ROOT, prior.GALLERY = ROOT, GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(packet["product"]["commit"]) == packet["product"], "Wrong product identity")
    sources = read(GALLERY)["cases"][case]["sources"]
    original = sources["current"]["source"]
    label = "save" if save else ("damaged_original" if damaged else case)
    leaf = ROOT / "engineering" / generation / (arm + "_" + label)
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "started", "arm": arm, "case": case, "product": pin(product_path), "current": original}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]: "concise-reference-" + case}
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
        restores = None
        if damaged:
            prior.GALLERY, restores = private_gallery(leaf, case)
        config, session = prior.settings(leaf, runtime, owner, case, "B", source)
        before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
        result["host_ready_ns"] = perf_counter_ns() - started
        with host.r1.client(leaf / "stdio", config, runtime) as rpc:
            listing = rpc.rpc("tools/list", {})["tools"]
            result["stdio_ready_ns"] = perf_counter_ns() - started
            put(leaf / "TOOLS.json", listing)
            tool = next(row for row in listing if row["name"] == TOOL)
            ensure(len(listing) == 7 and "compare_reference" in tool["inputSchema"]["properties"]["op"]["enum"],
                   "Unqualified production catalogue")
            if arm == "A":
                result["engineering"] = cold_baseline(rpc, leaf, session, case, sources)
            else:
                from candidate080 import exercise, damaged_original
                result["engineering"] = (damaged_original(rpc, leaf, session, case, *restores)
                    if restores else exercise(rpc, leaf, session, case, sources, owner, subject, before, save=save))
            after = host.base.probe(owner, leaf, "SOURCE_AFTER", subject)
            expected_live = result["engineering"]["live_native"] if save else before
            ensure(expected_live == after, "Live state differs from its accepted geometry or rollback")
        result["status"] = "passed"
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(original["path"]) == original
        result["wall_ns"] = perf_counter_ns() - started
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
    parser.add_argument("--damaged-original", action="store_true")
    args = parser.parse_args()
    if (args.save or args.damaged_original) and (args.arm, args.case) != ("B", "artec"):
        parser.error("The fixed save and corrupt original slots use B Artec")
    if args.save and args.damaged_original:
        parser.error("Use independent slots for the save and corrupt original controls")
    if args.arm == "B" and args.product is None:
        parser.error("B requires an exact product pin")
    product = args.product or prepare()
    raise SystemExit(0 if cycle(args.generation, product, args.arm, args.case,
                                save=args.save, damaged=args.damaged_original) else 1)
