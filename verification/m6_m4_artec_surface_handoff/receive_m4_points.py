"""Read two frozen M4 surface points through the unchanged 081 production server."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
import traceback
from zipfile import ZipFile

import numpy as np


RUNS = Path("D:/HumanEye/runs")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
CYCLE = RUNS / "M6-M4-ARTEC-CURRENT-SURFACE-RECEIVER-001"
ADMIN = RUNS / "M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001/review_admin"
OLD = RUNS / "M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081"
GALLERY = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/GALLERY.json"
ASSET = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input"
COMMIT = "aba88a2f5a6509f25032e525fed75e7abd6e4929"
SEALS = {
    "PRIMARY": "f94db8eb566ff7e58e45df7aad98761b9143393b59eec242e6471d7de1b8abb9",
    "PROTECTED": "ed2d20bb62606a8c74d2548dccb3b15e03c02d95a3bae3148d20ed27d7e8a0a6",
}
sys.path.insert(0, str(REPO / "verification/m6_plugin_refine_prepare_selected_reference_081/engineering"))
import check081 as harness


def same(condition, message):
    if not condition:
        raise ValueError(message)


def export_product(folder, expected):
    names = [entry["path"] for entry in expected["identity"]["source_files"]] + ["pyproject.toml"]
    same(len(set(names)) == expected["module_count"] and expected["commit"] == COMMIT, "Product manifest")
    archive = subprocess.check_output(["git", "-C", str(REPO), "archive", "--format=zip", COMMIT, "--", *names])
    with ZipFile(BytesIO(archive)) as bundle:
        for name in names:
            dest = (folder / name).resolve()
            same(dest.is_relative_to(folder.resolve()), "Invalid product path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = bundle.read(name)
            if dest.exists():
                same(dest.read_bytes() == data, "Previously staged source differs")
            else:
                dest.write_bytes(data)


def current_and_historical_addresses(sources, points):
    addresses = {}
    snapshots = {}
    for role, spec in sources.items():
        native = spec["native"]
        same(harness.pin(native["path"]) == native, role + " native archive")
        with np.load(native["path"], allow_pickle=False) as data:
            snapshots[role] = {k: data[k] for k in data.files}
    current, history = snapshots["current"], snapshots["historical"]
    for name in ("triangles", "polygons", "triangle_loops", "material_slots"):
        same(np.array_equal(current[name], history[name]), "Cross-version face organization: " + name)
    front = sources["historical"]["views"]["front"]
    for label, m4 in points.items():
        face = m4["face"]
        ids = current["triangles"][face]
        same(list(map(int, ids)) == m4["ordered_vertices"], label + " M4 order")
        a, b, c = current["world"][ids]
        uv = np.linalg.lstsq(np.stack((b-a, c-a), axis=1), np.asarray(m4["world_m"])-a, rcond=None)[0]
        bary = np.array([1-uv.sum(), *uv])
        same(np.max(np.abs(bary - m4["barycentric"])) < 1e-6, label + " M4 barycentric")
        world = bary @ history["world"][ids]
        cam = np.linalg.solve(np.asarray(front["world_camera"]), [*world, 1])
        w, h = front["full_resolution"]
        pixel = [(0.5+cam[0]/front["scale"])*w, (0.5-cam[1]/front["scale"])*h]
        addresses[label] = {"target": m4["ordinary_m6_current_address"],
                            "historical": {"image_ref": front["image_ref"], "pixel": pixel},
                            "ordered_vertices": list(map(int, ids)), "current_barycentric": bary.tolist(),
                            "historical_world_m": world.tolist()}
    return addresses


def observe_live_faces(owner, leaf, subject, faces):
    code = f"""import bpy,json
scene=bpy.context.scene
o=scene.objects[{subject!r}].evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh=o.to_mesh()
try:
    mesh.calc_loop_triangles()
    rows={{}}
    for face in {faces!r}:
        tri=mesh.loop_triangles[face]
        rows[str(face)]=dict(polygon=tri.polygon_index, material_slot=tri.material_index, vertices=list(tri.vertices),
            loops=list(tri.loops), world_m=[list(o.matrix_world @ mesh.vertices[v].co) for v in tri.vertices])
    print("SOURCE_ORDER="+json.dumps(dict(object=o.name, frame=[scene.frame_current,scene.frame_subframe],
        unit_scale=scene.unit_settings.scale_length, vertex_count=len(mesh.vertices), triangles=len(mesh.loop_triangles), rows=rows)))
finally:
    o.to_mesh_clear()
"""
    raw = harness.host.base.gui_qa(owner, "SOURCE_ORDER_RAW", code, leaf)
    return json.loads(next(line.removeprefix("SOURCE_ORDER=") for line in raw.splitlines() if line.startswith("SOURCE_ORDER=")))


def run(attempt):
    same(attempt.isascii() and attempt.isalnum(), "Attempt must be an unused alphanumeric name")
    leaf = CYCLE / attempt
    leaf.mkdir(parents=True, exist_ok=False)
    fixture = CYCLE / "fixture"
    fixture.mkdir(exist_ok=True)
    source = CYCLE / "product/src"
    began = perf_counter_ns()
    result = {"status": "started", "commit": COMMIT, "allowed_operations": ["reference_gallery", "compare_reference"]}
    owner = None
    try:
        points = {}
        for label, seal in SEALS.items():
            path = ADMIN / ("M4_" + label + "_TO_M6.json")
            same(sha256(path.read_bytes()).hexdigest() == seal, label + " M4 seal")
            points[label] = harness.read(path)
        expected = harness.read(OLD / "product_081_resident/PRODUCT.json")["product"]
        export_product(source, expected)
        manifest = fixture / "GALLERY.json"
        same(harness.pin(GALLERY)["sha256"] == "4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b", "Gallery identity")
        for original in (GALLERY, ASSET / "HISTORY_WORLD.npz"):
            harness.inherited.stage(original, fixture / original.name)
        harness.prior.ROOT, harness.prior.GALLERY = CYCLE, manifest
        harness.host.ROOT = harness.prior.prior.retained.ROOT = CYCLE
        harness.host.set_source(source)
        same(harness.host.older.verify_product(COMMIT) == expected, "Source differs from the 081 release")
        result["source_sha256"] = expected["identity"]["source_sha256"]
        sources = harness.read(manifest)["cases"]["artec"]["sources"]
        original = sources["current"]["source"]
        addresses = current_and_historical_addresses(sources, points)
        harness.put(leaf / "REQUEST_COORDINATES.json", addresses)
        launcher = harness.host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]: "Artec same-side receiver"}
        owner = launcher.Owned(leaf / "native", original, launcher.prepare(),
                               {"cycle_id": CYCLE.name, "status": "available", "token": attempt})
        subject = sources["current"]["object_name"]
        harness.host.base.gui_qa(owner, "PRIVATE_AUTOSAVE", """import bpy,json
prefs=bpy.context.preferences.filepaths
old=prefs.use_auto_save_temporary_files
prefs.use_auto_save_temporary_files=False
print(json.dumps(dict(before=old,after=prefs.use_auto_save_temporary_files,file=bpy.data.filepath)))
""", leaf)
        cfg, session = harness.prior.settings(leaf, expected["identity"], owner, "artec", "B", source)
        before = harness.host.base.probe(owner, leaf, "BEFORE", subject)
        result["source_order"] = observe_live_faces(owner, leaf, subject, [p["face"] for p in points.values()])
        result["host_ready_ns"] = perf_counter_ns() - began
        with harness.host.r1.client(leaf / "stdio", cfg, expected["identity"]) as rpc:
            listing = rpc.rpc("tools/list", {})["tools"]
            refine = next(t for t in listing if t["name"] == harness.TOOL)
            same("compare_reference" in refine["inputSchema"]["properties"]["op"]["enum"], "Missing ordinary operation")
            result["ordinary_tools"] = [t["name"] for t in listing]
            result["stdio_ready_ns"] = perf_counter_ns() - began

            def read_only(label, op, **kwargs):
                same(op in result["allowed_operations"], op)
                return harness.invoke(rpc, leaf, label, {"op": op, "session_id": session, **kwargs})

            receipt = read_only("GALLERY", "reference_gallery")
            same(receipt["status"] == "gallery_ready", "Gallery was unavailable")
            refs = [sources[k]["views"]["front"]["image_ref"] for k in ("current", "historical")]
            originals = read_only("ORIGINALS", "reference_gallery", image_refs=refs)
            same([img["image_ref"] for img in originals["images"]] == refs, "Wrong front images")
            for role in ("current", "historical"):
                for label, pair in addresses.items():
                    chosen = pair["target"] if role == "current" else pair["historical"]
                    read_only(label + "_" + role.upper(), "compare_reference", target=pair["target"],
                              reference=chosen, feature="horizontal_relief",
                              preserve=["lower_lid", "contralateral_eye", "other_skin"])
        after = harness.host.base.probe(owner, leaf, "AFTER", subject)
        same(before == after, "Native source changed")
        result["before_after"] = {"before": before, "after": after, "equal": before == after}
        result["status"] = "read"
    except Exception:
        result.update(status="failed", error=traceback.format_exc())
    finally:
        try:
            if owner is not None:
                result["closed"] = harness.host.r1.closed_owner(owner)
            result["current_source"] = harness.pin(ASSET / "CURRENT.blend")
            result["historical_source"] = harness.pin(ASSET / "HISTORICAL.blend")
            if (leaf / "delivery").is_dir():
                result["delivery_files"] = [str(p) for p in (leaf / "delivery").rglob("*") if p.is_file()]
        finally:
            result["wall_ns"] = perf_counter_ns() - began
            harness.put(leaf / "RESULT.json", result)
    print(result["status"], result.get("error", ""), flush=True)
    return result["status"] == "read"


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("attempt")
    sys.exit(0 if run(parser.parse_args().attempt) else 1)
