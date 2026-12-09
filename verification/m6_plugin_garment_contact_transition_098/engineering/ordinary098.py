"""Exercise the 098 repair through private Blender, native TCP and production stdio."""
from argparse import ArgumentParser
from copy import deepcopy
from functools import partial
from pathlib import Path
import sys

import numpy as np


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_garment_repair_fixed_cloth_097/engineering"))
import ordinary097 as previous


CYCLE = "M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098"
ROOT = previous.ROOT.with_name(CYCLE)
PREVIOUS = previous.PUBLIC
PUBLIC = ROOT / "fixture/release_001/PUBLIC.json"
A = "0b7731ed924c2bfec612c9b71688ab5b332e863a"
BASE_METHOD = "fixed_cloth_conditioned"
RELEASE_CELLS = (49.6365966796875, 49.63671875)
old = previous.old
ensure, pin, put, read = old.ensure, old.pin, old.put, old.read


def stage():
    previous_manifest = read(PREVIOUS)
    old_foreground = previous.ROOT / "fixture/anchor_001/PUBLIC.json"
    if not PUBLIC.exists():
        staged = {label: previous.copy_case(case, label, PUBLIC.parent)
                  for label, case in previous_manifest["cases"].items()}
        anchor = read(old_foreground)["cases"]["anchor_bend"]
        staged["anchor_bend"] = previous.copy_case(anchor, "anchor_bend", PUBLIC.parent)
        scope = previous.verified_copy(previous_manifest["edit_scope"], PUBLIC.with_name("EDIT_SCOPE.json"))
        put(PUBLIC, {"cases": staged, "edit_scope": scope, "shared_097_manifest": pin(PREVIOUS),
                     "shared_097_anchor": pin(old_foreground)})
    packet = read(PUBLIC)
    ensure(packet["shared_097_manifest"] == pin(PREVIOUS) and packet["shared_097_anchor"] == pin(old_foreground),
           "Prior public source moved")
    return packet


def run(generation, case_name, product, revision, drive, *, method=None, manifest=None, extra_guards=False):
    fixed = stage()
    if manifest is None:
        case = fixed["cases"][case_name]
    else:
        case = deepcopy(read(manifest)["cases"][case_name])
        local = ROOT / "fixture/owned_registration" / case_name
        origin = case["registration"]
        case["registration"] = previous.verified_copy(origin, local / Path(origin["path"]).name)
        for frame, photos in case["photos"].items():
            for role, photo in photos.items():
                photo.update(previous.verified_copy(photo, local / f"{frame}_{role}.png"))
    cfg = old.registration(case)
    if method:
        lo, _, hi = case["schedule"]
        ensure(lo + 1 == hi and lo == int(lo), "Registered editable interval invalid")
        scope = case["edit_scope"] if manifest is not None else fixed["edit_scope"]
        cfg["repair"] = {"edit_scope": {key: scope[key] for key in ("path", "sha256")},
                         "interval": [int(lo), int(hi)], "reserved_frames": [lo + .34375, lo + .65625], "method": method}
    if extra_guards:
        cfg["schedule"] = sorted(set(cfg["schedule"]) | set(old.NEAR))
    old.ROOT = ROOT
    return old.run(generation, case_name, ROOT / product / "PRODUCT.json", case, drive, revision, cfg)


def qa_native_array(folder, owner, case, tag, frames):
    target = folder / f"{tag}_ARRAYS.npz"
    subject = case["object_name"]
    rig = case["rig"]
    qa = old.ordinary.qa(owner, folder, f"{tag}_ARRAYS", f"""
import bpy,json,numpy as np
from math import floor
from pathlib import Path
scene=bpy.context.scene
obj=scene.objects[{subject!r}]
rig=scene.objects[{rig!r}]
frames={tuple(frames)!r}
original=(scene.frame_current,scene.frame_subframe)
xyz, world, weights, seen = [], [], [], []
try:
    for f in frames:
        scene.frame_set(floor(f),subframe=f-floor(f))
        bpy.context.view_layer.update()
        graph=bpy.context.evaluated_depsgraph_get()
        evaluated=obj.evaluated_get(graph)
        values=np.empty((len(evaluated.data.vertices),3),dtype='<f4')
        evaluated.data.vertices.foreach_get('co',values.ravel())
        xyz.append(values)
        world.append(np.asarray(evaluated.matrix_world,dtype='<f8'))
        weights.append([k.value for k in obj.data.shape_keys.key_blocks])
        seen.append(scene.frame_current_final)
finally:
    scene.frame_set(original[0],subframe=original[1])
    bpy.context.view_layer.update()
assert tuple(seen) == frames
target=Path({str(target)!r})
with target.open('xb') as out:
    np.savez_compressed(out, points=np.asarray(xyz), matrices=np.asarray(world),
                        weights=np.asarray(weights), frames=np.asarray(seen))
print(json.dumps(dict(path=str(target), vertex_count=len(xyz[0]), observed_frames=seen,
                      scene_frame=[scene.frame_current,scene.frame_subframe],
                      action=rig.animation_data.action.name,
                      native_keys=[k.name for k in obj.data.shape_keys.key_blocks])))
""")
    ensure(qa["path"] == str(target) and qa["observed_frames"] == list(frames), "Probe sampled the wrong real poses")
    return {"archive": pin(target), "qa": qa}


def summarize_arrays(before, after):
    with np.load(before["archive"]["path"], allow_pickle=False) as first, np.load(
            after["archive"]["path"], allow_pickle=False) as second:
        ensure(np.array_equal(first["frames"], second["frames"]) and
               np.array_equal(first["matrices"], second["matrices"]), "Different sample or camera scene transform")
        xs, ys = first["points"], second["points"]
        pose = []
        for frame, p, q, world in zip(first["frames"], xs, ys, first["matrices"], strict=True):
            changed = np.flatnonzero(np.any(p != q, axis=1))
            delta = (q[changed].astype(np.float64) - p[changed].astype(np.float64)) @ world[:3, :3].T
            rows = {str(int(vertex)): float(np.linalg.norm(d) * 1000) for vertex, d in zip(changed, delta, strict=True)}
            pose.append({"frame": float(frame), "changed": rows, "peak_mm": max(rows.values(), default=0.0)})
    return pose


def candidate(folder, owner, client, case, result, tools, *, reproduce):
    lo, mid, hi = case["schedule"]
    kept = (lo - 1, lo, lo + .34375, mid, lo + .65625, hi, hi + 1)
    copied = tuple(sorted(set(kept) | {frame + lo - 49 for frame in RELEASE_CELLS}))
    stamps = old.pose_fingerprints(owner, folder, case, "BEFORE", kept)
    result["initial"] = put(folder / "NATIVE_BEFORE.json", stamps)
    first = qa_native_array(folder, owner, case, "PREVIEW_BEFORE_QA", copied)
    result["readback_before"] = first
    original = old.observe(folder, client, "CONTACT", (lo, mid, hi))
    ensure([row["crossing_pairs"] for row in original["value"]["samples"]] == [0, 7, 0],
           "Registered source did not reproduce the same original control")
    result["contact"] = pin(folder / "CONTACT.json")
    prep = old.use(folder, client, "PREPARE", old.REPAIR, observation_ref=original["value"]["observation_ref"])
    result["prepare"] = pin(folder / "PREPARE.json")
    ensure(old.capture(owner, folder, "AFTER_PREPARE", case) == stamps["current"], "Preparation wrote before explicit trial")
    request = prep["value"].get("next_request")
    if prep["is_error"] or not request:
        result.update(status="trial_prepare_refused", restored=True)
        return
    refused = old.use(folder, client, "WITHOUT_AUTHORITY", old.PREVIEW, plan_ref=request["plan_ref"], authorize=False)
    ensure(refused["is_error"] and not refused["value"]["host_mutation_started"], "Unapproved preview was not stopped")
    ensure(old.capture(owner, folder, "AFTER_WITHHELD", case) == stamps["current"], "Withheld preview changed scene")
    actual = old.call(client, folder, "PREVIEW", old.ordinary.REFINE, request)
    body = actual["value"]
    result.update(preview=pin(folder / "PREVIEW.json"), preview_state=body.get("status"),
                  preview_reason=body.get("reason"), preview_phase=body.get("stopped_phase"))
    if actual["is_error"] or body.get("status") != "garment_trial_previewed":
        frozen = old.pose_fingerprints(owner, folder, case, "AFTER_REFUSAL", kept)
        back = qa_native_array(folder, owner, case, "PREVIEW_REFUSED_QA", copied)
        ensure(frozen == stamps and not any(row["changed"] for row in summarize_arrays(first, back)),
               "Refused preview did not restore measured native scene")
        ensure(not list((folder / "delivery").glob("*.blend")), "Refused preview created a delivery")
        result.update(status="trial_preview_refused", restored=True, refused_native=back,
                      refusal_copy=put(folder / "NATIVE_AFTER_REFUSAL.json", frozen))
        return
    active = old.pose_fingerprints(owner, folder, case, "ACTIVE", kept)
    result["active"] = put(folder / "NATIVE_ACTIVE.json", active)
    second = qa_native_array(folder, owner, case, "PREVIEW_ACTIVE_QA", copied)
    result["readback_active"] = second
    result["qa_only_preview_copy"] = previous.qa_preview_copy(folder, owner, case, body)
    measuring = summarize_arrays(first, second)
    result["measured_native_delta"] = measuring
    if reproduce:
        distances = {row["frame"]: row["peak_mm"] for row in measuring}
        ensure(distances[mid] > 2.9 and all(distances[frame] > 0 for frame in RELEASE_CELLS),
               "A did not reproduce the measured release-tail failures")
    undone = old.use(folder, client, "REVERT", old.REVERT, preview_ref=body["preview_ref"])
    revert = old.pose_fingerprints(owner, folder, case, "AFTER_REVERT", kept)
    restored = qa_native_array(folder, owner, case, "AFTER_REVERT_QA", copied)
    ensure(not undone["is_error"] and revert == stamps and not list((folder / "delivery").glob("*.blend"))
           and not any(row["changed"] for row in summarize_arrays(first, restored)),
           "Explicit revert did not restore the original complete measured mesh")
    result.update(status="trial_preview_and_revert_observed", restored=True, readback_reverted=restored,
                  revert=pin(folder / "REVERT.json"), native_after_revert=put(folder / "NATIVE_AFTER_REVERT.json", revert))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("phase", choices=("a", "near", "ref_controls", "b", "editable_guards"))
    cli.add_argument("--product")
    cli.add_argument("--revision")
    cli.add_argument("--case", default="midpose")
    cli.add_argument("--manifest", type=Path)
    cli.add_argument("--method")
    args = cli.parse_args()
    if args.phase == "a":
        result = run(args.generation, "midpose", "product_A", A, partial(candidate, reproduce=True), method=BASE_METHOD)
        raise SystemExit(int(result["status"] != "trial_preview_and_revert_observed"))
    if args.phase == "near":
        rows = [run(args.generation, name, "product_near", previous.NEAR_BASE, old.near)
                for name in ("near", "reverse_near")]
        raise SystemExit(int(any(row["status"] != "near_ordinary_qualified" for row in rows)))
    if args.phase == "ref_controls":
        rows = [run(args.generation, name, "product_A", A, previous.stock_controls)
                for name in ("touch", "foreground")]
        rows.append(run(args.generation, "original", "product_A", A, previous.original_control))
        raise SystemExit(int(any(row["status"] == "driver_failure" for row in rows)))
    ensure(args.product and args.revision and args.method, "Specify a frozen new candidate and trusted method")
    drive = old.editable_guards if args.phase == "editable_guards" else partial(candidate, reproduce=False)
    row = run(args.generation, args.case, args.product, args.revision, drive, method=args.method,
              manifest=args.manifest, extra_guards=args.phase == "editable_guards")
    raise SystemExit(int(row["status"] == "driver_failure"))
