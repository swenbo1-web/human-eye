"""Run the exact private 082 M6 engine through the ordinary production stdio."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

import numpy as np

from prepare082 import GALLERY, ROOT, M6_COMMIT, inherited, prepare
from candidate081 import held_wind, prepare as prepare_trial, preview_finish


ensure, follow, host = inherited.ensure, inherited.follow, inherited.host
invoke, pin, prior, put, read = inherited.invoke, inherited.pin, inherited.prior, inherited.put, inherited.read
TOOL = inherited.TOOL
JOINT = Path("D:/HumanEye/runs/M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001/review_admin")
SEALS = {"PRIMARY": "f94db8eb566ff7e58e45df7aad98761b9143393b59eec242e6471d7de1b8abb9",
         "PROTECTED": "ed2d20bb62606a8c74d2548dccb3b15e03c02d95a3bae3148d20ed27d7e8a0a6"}


def projected(view, point):
    width, height = view["full_resolution"]
    camera = np.asarray(view["world_camera"], dtype=float)
    transformed = np.linalg.solve(camera, [*point, 1.])
    scale = float(view["scale"])
    return [(0.5 + transformed[0] / scale) * width, (0.5 - transformed[1] / scale) * height]


def frozen_points(sources):
    points = {}
    for name, checksum in SEALS.items():
        filename = JOINT / ("M4_" + name + "_TO_M6.json")
        actual = pin(filename)
        ensure(actual["sha256"] == checksum, "Original handoff coordinates changed")
        data = read(filename)
        ensure(data["source"] == sources["current"]["source"] and data["frame"] == sources["current"]["frame"], data)
        points[name] = {"source_file": actual, "record": data}
    return points


def address(sources, seed, role="front"):
    face = seed["face"]
    bary = np.asarray(seed["barycentric"], dtype=float)
    ensure(bary.shape == (3,) and (bary >= 0.).all() and abs(float(bary.sum())-1.) < 1e-8, seed)
    result = {}
    captured = {}
    for name, source in sources.items():
        record = source["native"]
        ensure(pin(record["path"]) == record, record)
        with np.load(record["path"], allow_pickle=False) as scene:
            ids = scene["triangles"][face]
            ensure(ids.tolist() == seed["ordered_vertices"], seed)
            point = bary @ scene["world"][ids]
            if name == "current":
                ensure(float(np.linalg.norm(point - np.asarray(seed["world_m"]))) < 1e-8, seed)
            view = source["views"][role]
            result[name] = {"image_ref": view["image_ref"], "pixel": projected(view, point)}
            captured[name] = {"native": record, "world_m": point.tolist(), "polygon": int(scene["polygons"][face]),
                              "loops": scene["triangle_loops"][face].tolist(), "material": int(scene["material_slots"][face])}
    for key in ("polygon", "loops", "material"):
        ensure(captured["current"][key] == captured["historical"][key], captured)
    return result, captured


def request(session, point, *, same=False):
    return {"op": "compare_reference", "session_id": session, "feature": "horizontal_relief",
            "preserve": prior.PRESERVE, "target": point["current"],
            "reference": point["current" if same else "historical"]}


def load_originals(rpc, leaf, session, sources, view_roles, *, prefix="ORIGINALS_"):
    for role in view_roles:
        images = [sources[version]["views"][role] for version in ("current", "historical")]
        arguments = {"op": "reference_gallery", "session_id": session, "image_refs": [row["image_ref"] for row in images]}
        label = prefix + role.upper()
        result = invoke(rpc, leaf, label, arguments)
        wire = read(leaf / (label + ".json"))["images"]
        ensure(result["status"] == "gallery_ready" and len(wire) == 2 and
               [row["image_ref"] for row in images] == [row["image_ref"] for row in result["images"]] and
               [row["file"]["sha256"] for row in images] == [row["sha256"] for row in wire], result)


def verify_point(rpc, leaf, session, label, pick, face, *, transferable=True):
    own = invoke(rpc, leaf, label + "_CURRENT_ON_CURRENT", request(session, pick, same=True))
    exact = invoke(rpc, leaf, label + "_CURRENT_ON_HISTORY", request(session, pick))
    ensure(own["transfer"] == "unchanged" and own["target"]["triangle"] == face and
           own["target"]["world"] == own["reference"]["world"], own)
    ensure(exact["target"]["triangle"] == exact["reference"]["triangle"] == face and exact["writes"] == 0,
           exact)
    if transferable:
        ensure(exact["transfer"] == "supported", exact)
    else:
        ensure(exact["transfer"] == "unknown" and "assess" not in exact["next_actions"] and
               "locate" not in exact["next_actions"], exact)
    return exact


def native_a(rpc, leaf, session, sources, owner, subject, before):
    homes = frozen_points(sources)
    load_originals(rpc, leaf, session, sources, ("front",))
    results = {}
    for tag, entry in homes.items():
        exact, native = address(sources, entry["record"])
        results[tag] = {"qa_only_source": entry["source_file"], "address": exact, "native": native,
                        "readback": verify_point(rpc, leaf, session, tag, exact, entry["record"]["face"],
                                                 transferable=tag == "PRIMARY")}
    main = results["PRIMARY"]
    arguments = {**request(session, main["address"]), "op": "prepare_reference_trial", "strength": "moderate"}
    ready = prepare_trial(rpc, leaf, "ONE_REAL_PREPARATION", arguments)
    ensure(ready["selection"]["target"]["triangle"] == main["readback"]["target"]["triangle"], ready)
    trial = preview_finish(rpc, leaf, session, owner, subject, before, arguments, ready, False)
    return {"readbacks": results, "engineering_trial": trial, "route": "M6 only"}


def cycle(generation, arm, case):
    began = perf_counter_ns()
    product_path = prepare()
    packet = read(product_path)
    runtime, source = packet["product"]["identity"], Path(packet["path"])
    prior.ROOT, prior.GALLERY = ROOT, GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(M6_COMMIT) == packet["product"], "081 runtime source changed")
    sources = read(GALLERY)["cases"][case]["sources"]
    original = sources["current"]["source"]
    leaf = ROOT / "engineering" / generation / (arm + "_" + case)
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "started", "arm": arm, "case": case, "product": pin(product_path), "current": original}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]: "m4-m6-guide-" + case}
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
        before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
        result["host_ready_ns"] = perf_counter_ns() - began
        with host.r1.client(leaf / "stdio", config, runtime) as rpc:
            listing = rpc.rpc("tools/list", {})["tools"]
            result["stdio_ready_ns"] = perf_counter_ns() - began
            put(leaf / "TOOLS.json", listing)
            ops = next(tool for tool in listing if tool["name"] == TOOL)["inputSchema"]["properties"]["op"]["enum"]
            ensure(len(listing) == 7 and "compare_reference" in ops and
                   ("prepare_reference_trial" in ops) == (case == "artec"), "M6 ordinary authority changed")
            if case == "wind":
                result["engineering"] = held_wind(rpc, leaf, session, sources)
            elif arm == "A":
                result["engineering"] = native_a(rpc, leaf, session, sources, owner, subject, before)
            else:
                from paired082 import native_b
                result["engineering"] = native_b(rpc, leaf, session, sources, owner, subject, before)
            after = host.base.probe(owner, leaf, "SOURCE_AFTER", subject)
            ensure(after == before, "Source/native state differs after the planned checks")
        result["status"] = "passed"
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"] = host.r1.closed_owner(owner)
        result["source_unchanged"] = pin(original["path"]) == original
        result["wall_ns"] = perf_counter_ns() - began
        put(leaf / "RESULT.json", result)
    print(leaf, result["status"], result["wall_ns"] / 1e9, flush=True)
    return result["status"] == "passed"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--arm", choices=("A", "B"), default="A")
    cli.add_argument("--case", choices=("artec", "wind"), default="artec")
    args = cli.parse_args()
    raise SystemExit(0 if cycle(args.generation, args.arm, args.case) else 1)
