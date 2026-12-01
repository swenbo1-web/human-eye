"""Rebind the accepted 017 Fengchi witness and independently register hard protection."""
from __future__ import annotations

from hashlib import file_digest
import json
from pathlib import Path
import shutil
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017").resolve()
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021").resolve()
OPENING = OLD / "wind/fixture/generation_001/working/current.blend"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
SOURCE_SHA = "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"
MANIFEST_SHA = "f5742a43ca62c319689c9e105473987df4d1ad810fbe5ac31a6869cd6d75305f"
VIEW_SIZE = 720
SEED = (458, 419)
MIN_MAIN_NORMAL_DOT = 0.25

sys.path.insert(0, str(HERE.parent / "m6_plugin_scene_find_local_pull_017/wind"))
from wind_boundary_audit import components, surface_hits


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return pin(path)


def expected(path, manifest):
    resolved = path.resolve(strict=True)
    current = pin(resolved)
    source = manifest[resolved.relative_to(OLD).as_posix()]
    if current["sha256"] != source["sha256"] or current["bytes"] != source["bytes"]:
        raise ValueError(f"Archived source changed: {resolved}")
    return current


def image_xy(world, frame):
    view = np.asarray(frame["world_camera"], dtype=np.float64)
    eye = (world - view[:3,3]) @ view[:3,:3]
    pixel = frame["scale"]/VIEW_SIZE
    return np.stack((VIEW_SIZE/2 + eye[:,0]/pixel,VIEW_SIZE/2 - eye[:,1]/pixel),axis=-1)


def keys(mask):
    return np.flatnonzero(mask).tolist()


def register():
    manifest_file = pin(OLD / "RAW_INVENTORY.json")
    if manifest_file["sha256"] != MANIFEST_SHA:
        raise ValueError("Historical fixture inventory no longer matches the planning proof")
    manifest = {x["relative"]: x for x in read(manifest_file["path"])["files"]}
    original = expected(OPENING, manifest)
    if original["sha256"] != SOURCE_SHA:
        raise ValueError("Unexpected v21 neutral asset identity")
    archive = OLD / "wind/engineering_003"
    initial, = (archive/"owned/service").glob("*/001/NATIVE_OBSERVED.json")
    proofs = {tag: expected(path, manifest) for tag,path in {
        "observed": initial, "arrays": initial.with_name("NATIVE_EVALUATED.npz"),
        "independent": archive/"BOUNDARY_AUDIT.json",
        "units_original": OLD/"wind/fixture/acquisition_001/SURVEY.json",
        "reopened_reference": OLD/"wind/fixture/generation_001/audit_reopened/RESULT.json",
        "physical_frame": archive/"owned/native/READY.json",
    }.items()}
    if read(proofs["independent"]["path"])["status"] != "pass":
        raise ValueError("The independent 017 witness was not accepted")
    observed = read(initial)
    witness, = [row for row in observed["witnesses"] if tuple(row["pixel"]) == SEED and row["view"]=="front"]
    if witness["status"] != "principal_transition_observed" or witness["visible_source"] != witness["principal_source"]:
        raise ValueError("The frozen region seed is not a visible principal surface")
    front, = [x for x in observed["frames"] if x["view"]=="front" and x["style"]=="material"]
    source = witness["visible_source"]
    row = source["source_triangle"]
    with np.load(proofs["arrays"]["path"], allow_pickle=False) as mesh:
        tr = mesh["native_triangles"]
        m = mesh["matrix_world"]
        p = mesh["points"] @ m[:3,:3].T + m[:3,3]
        if not np.array_equal(tr[row],source["source_vertices"]) or not np.array_equal(
                mesh["triangle_loops"][row], source["source_corner_loops"]) or mesh["native_polygons"][row] != source["source_polygon"]:
            raise ValueError("Frozen native source rows changed")
        point = np.asarray(source["point_world"])
        rebuilt = np.asarray(source["barycentric"]) @ p[tr[row]]
        if np.linalg.norm(point - rebuilt) > 2.0e-6:
            raise ValueError("Frozen native barycentric witness does not reconstruct")
        camera = np.asarray(front["world_camera"], dtype=np.float64)
        right, up, out = camera[:3,:3].T
        x, y = SEED
        origin = camera[:3,3] + front["scale"]/VIEW_SIZE*((x + .5 - VIEW_SIZE/2)*right + (VIEW_SIZE/2-y-.5)*up)
        hits = surface_hits(p[tr],camera,x,y,front["scale"],VIEW_SIZE)
        principal = components(tr,len(p))
        if not principal[row] or abs(hits[row] - np.min(hits)) > 8.0e-6:
            raise ValueError("Native reconstruction no longer has the same first-visible principal triangle")
        a,b,c = p[tr[row]]
        normal = np.cross(b-a,c-a)
        normal /= np.linalg.norm(normal)
        outward = np.array([1.0, 0.0, 0.0])
        if normal @ outward <= MIN_MAIN_NORMAL_DOT:
            raise ValueError("Frozen lift direction is not outward on the accepted front source")
        pixels = image_xy(p, front)
        target = pixels - np.asarray(front["eyes"]["target"])
        opposite = pixels - np.asarray(front["eyes"]["reference"])
        front_side = p[:,0] > -.56

        # Register a conservative front-facing band encompassing the lower lid and
        # its aperture edge, then lock every corner of incident source faces.
        # This is an intentionally wider hard set than a hand-picked lid loop.
        lid_band = (((target - [0,12]) / [63,25])**2).sum(axis=1) <= 1.0
        lid_band |= (abs(target[:,0]) <= 72) & (target[:,1] >= -28) & (target[:,1] < 28)
        lid_band &= front_side
        hard_lid = lid_band.copy()
        hard_lid[np.unique(tr[lid_band[tr].any(axis=1)])] = True
        hard_opp = (abs(opposite[:,0]) <= 102) & (opposite[:,1] >= -70) & (opposite[:,1]<=113) & front_side
        main_skin = np.zeros(len(p), dtype=bool)
        main_skin[np.unique(tr[principal])] = True
        transition = (abs(target[:,0]) <= 72) & (target[:,1] >= 28) & (target[:,1] <= 97)
        transition &= front_side & main_skin & ~hard_lid & ~hard_opp
        if not transition[tr[row]].all() or np.any(hard_lid & hard_opp):
            raise ValueError("Accepted witness and independent hard region overlap")
        hidden_pixels = [item["pixel"] for item in observed["witnesses"] if item["status"]=="unknown"]
        native_matrix = m.tolist()
        scope_counts = {"source_vertices":len(p), "source_triangles":len(tr), "principal_triangles":int(principal.sum()),
                        "target_lid_band_vertices":int(lid_band.sum()), "protected_lower_lid_and_one_ring":int(hard_lid.sum()),
                        "protected_contralateral_eye":int(hard_opp.sum()),"eligible_transition":int(transition.sum())}
    unit = read(proofs["units_original"]["path"])["unit_scale"]
    old_state = read(proofs["physical_frame"]["path"])
    if float(unit) != 1.0 or old_state["frame"] != 0:
        raise ValueError("Original world units or posed frame changed")
    output = ROOT / "fixture"
    output.mkdir(exist_ok=True, parents=True)
    current = output / "before.blend"
    with OPENING.open("rb") as src, current.open("xb") as dst:
        shutil.copyfileobj(src,dst)
    current_pin = pin(current)
    if original["sha256"] != current_pin["sha256"] or original != pin(OPENING):
        raise ValueError("Exact private copy could not be established")

    contract = {"object_name":observed["source_object"], **{k:source[k] for k in
                ("source_triangle","source_polygon","source_vertices","source_corner_loops","barycentric","point_world")},
                "view_direction_outward":outward.tolist(),
                "visibility_ray":{"origin_world":origin.tolist(),"direction_world":(-out).tolist(),"max_distance_world":8.0},
                "hard_regions":{"lower_lid":keys(hard_lid), "contralateral_eye":keys(hard_opp)},
                "transition_vertices":keys(transition), "max_radius_m":.007,"units_m":unit,"frame":[0,0.0]}
    registration = save(output/"REGISTRATION.json",contract)
    evidence = {"current_blend":current_pin,"archived_working_blend":original,"original_inventory":manifest_file,
                "prior_executed_witness":witness,"recorded_observed_geometry":observed["evaluated_geometry_sha256"],
                "registered_camera":front,"source_native_matrix":native_matrix,"replayed_direction_dot_native_normal":float(normal @ outward),
                "registered_outward_world":outward.tolist(),"world_to_m":unit,"mm_to_world":0.001/unit,
                "native_source_ray_distance":float(hits[row]),"reconstructed_barycentric_error_m":float(np.linalg.norm(point-rebuilt)*unit),
                "registered_proof":registration,"evidence_of_coverage":proofs,
                "known_no_visible_principal_claim_for_other_pixels":hidden_pixels,"scope_counts":scope_counts,
                "hard_coordinate_tolerance_m":0.0,
                "protection_note":"Conservative native-vertex sets including a wider lid aperture band and incident triangle ring. "
                                  "One posed frame, no aesthetic or expression-preservation threshold."}
    print(save(output/"REGISTRATION_EVIDENCE.json",evidence),scope_counts)


if __name__=="__main__":
    register()
