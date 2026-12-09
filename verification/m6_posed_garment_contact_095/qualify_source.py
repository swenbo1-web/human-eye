"""Read the archived Richie sleeve and bare-arm surfaces at five native animation frames."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import time

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


HERE = Path(__file__).resolve().parent
PROJECT = Path("D:/Projects/fps")
ROOT = PROJECT / "SourceArt/Characters/Richie/Refinement"
SOURCE = ROOT / "ShoulderEnvelope-v11/RichieShoulderEnvelope.blend"
BOUNDARY = ROOT / "SleeveRebuild-v15/boundary.json"
LABELS = PROJECT / "Scripts/Characters/Probe-RichieShoulderSurface-v13.py"
MAPPING = PROJECT / "Scripts/Characters/Build-RichieSleeveRebuild-v15.py"
FRAMES = (1, 25, 50, 75, 101)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def coords(obj):
    arr = np.empty(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get("co", arr)
    transform = np.array(obj.matrix_world)
    return arr.reshape(-1, 3).astype(float) @ transform[:3, :3].T + transform[:3, 3]


def bvh(points, triangles):
    subset, mapped = np.unique(triangles.ravel(), return_inverse=True)
    return BVHTree.FromPolygons(points[subset].tolist(), mapped.reshape(-1, 3).tolist(), all_triangles=True)


def edge_through(face, other):
    # A transverse edge hit inside a triangle, with explicit margins; touching does not pass this proof.
    ab, ac = other[1] - other[0], other[2] - other[0]
    normal = np.cross(ab, ac)
    length = np.linalg.norm(normal)
    if length < 1e-13:
        return None
    signed = (face - other[0]) @ (normal / length)
    for i in range(3):
        j = (i + 1) % 3
        if max(signed[i], signed[j]) <= 1e-7 or min(signed[i], signed[j]) >= -1e-7:
            continue
        t = signed[i] / (signed[i] - signed[j])
        hit = face[i] + (face[j] - face[i]) * t
        b, c = np.linalg.lstsq(np.column_stack((ab,ac)), hit-other[0], rcond=None)[0]
        bary = np.array([1-b-c,b,c])
        if bary.min() > 1e-5:
            return dict(edge=[i,j], t=float(t), endpoint_signed_mm=(1000*signed[[i,j]]).tolist(),
                        barycentric=bary.tolist(), world_m=hit.tolist())
    return None


def registered_source():
    sys.dont_write_bytecode = True
    initial = sha(SOURCE)
    assert initial == "509320907ba6bfdc464279522388cff04446f017c6a3a76a861f10a87cf51279"
    assert sha(BOUNDARY) == "0e9986fe8248c14819a78eb4b16cd56ec8ee9c1a2c126563b1c86eba349a3f81"
    assert sha(LABELS) == "1076bd9eadffe078940af7fdf6177a0ba47e178023c15e5a1a7b60e331fc9726"
    assert sha(MAPPING) == "a249c881b9bc6938b3e75f10135e0899243cd9d81aaeed73500c3fa77314b93d"
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
    scene = bpy.context.scene
    helpers = runpy.run_path(str(LABELS), run_name="read_archived_label_helpers")
    v11, model, rig_units = helpers["libraries"]()
    skin = scene.objects[v11["MODEL"]]
    rig = scene.objects["JUMP_Richie"]
    rest = model["points_cm"](skin, rig, rig_units)
    components, _, provenance, original_ids = helpers["shoulder_labels"](skin, rest, v11, model, return_ids=True)
    tris = model["triangles"](skin)
    mapper = runpy.run_path(str(MAPPING), run_name="read_archived_mapping")
    boundary = mapper["read_boundary"](model)
    context = dict(v=v11, m=model, obj=skin, source_ids=original_ids, points=rest)
    with np.load(v11["WORK"] / "ue_export/export_reference.npz", allow_pickle=False) as archive:
        original_faces = archive["loop_vertices"].reshape(-1,3)
    required = {int(i) for b in boundary.values() for i in original_faces[b["patch_face_ids"]].ravel()}
    mapped, keys, old_faces = mapper["source_mapping"](context, required)
    native_faces = mapper["check_source_faces"](boundary, keys, old_faces, model)
    sleeve = np.array(native_faces["l"]["shell"], dtype=int)
    archived = old_faces[boundary["left"]["shell_face_ids"]]
    assert np.array_equal(np.sort(mapped[tris[sleeve]], axis=1), np.sort(archived, axis=1))
    with np.load(v11["WORK"] / "rig_pass/binding_data.npz", allow_pickle=False) as archive:
        assert (archive["components"][archived] == 2).all()
    arms = np.flatnonzero(np.isin(components[tris], [12, 13]).all(1))
    assert len(arms) and not np.intersect1d(sleeve, arms).size
    assert not np.intersect1d(tris[sleeve], tris[arms]).size
    return scene, skin, rig, model, tris, sleeve, arms, provenance, initial


def run():
    scene, skin, rig, model, tris, sleeve, arms, provenance, initial = registered_source()
    original_frame, fraction = scene.frame_current, scene.frame_subframe
    active_action = rig.animation_data.action
    assert active_action is not None
    frames = {}
    positions = {}
    samples = []
    for frame in FRAMES:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        evaluated = skin.evaluated_get(bpy.context.evaluated_depsgraph_get())
        assert np.array_equal(tris, model["triangles"](evaluated))
        world = coords(evaluated)
        local = world[np.unique(tris[sleeve])]
        samples.append(local)
        pairs = bvh(world, tris[sleeve]).overlap(bvh(world, tris[arms]))
        witnesses = []
        exact_ids = set()
        for i, j in sorted(pairs):
            sa, ba = int(sleeve[i]), int(arms[j])
            a, b = world[tris[sa]], world[tris[ba]]
            proof = edge_through(a, b)
            edge_owner = "sleeve"
            if proof is None:
                proof = edge_through(b, a)
                edge_owner = "bare_arm"
            if proof is not None:
                exact_ids.add((sa, ba))
                if len(witnesses) < 3:
                    witnesses.append(dict(sleeve=sa, bare_arm=ba, edge_owner=edge_owner, **proof))
        frames[frame] = dict(bvh_pairs=len(pairs), strict_cross_pairs=len(exact_ids), examples=witnesses,
                             unresolved_candidates=len(pairs)-len(exact_ids), sleeve_sha256=hashlib.sha256(local.tobytes()).hexdigest(),
                             max_sleeve_motion_from_frame1_mm=float(np.linalg.norm(local-samples[0],axis=1).max()*1000))
        positions[frame] = exact_ids
    scene.frame_set(original_frame, subframe=fraction)
    assert sha(SOURCE) == initial
    assert len({v["sleeve_sha256"] for v in frames.values()}) > 1
    transient = set.union(*[positions[k] for k in FRAMES[1:-1]]) - positions[FRAMES[0]] - positions[FRAMES[-1]]
    return dict(stage="read_only_source_qualification", source=str(SOURCE), sha256=initial,
                skeleton=rig.name, action=active_action.name, scene_fps=scene.render.fps / scene.render.fps_base,
                scene_frame_range=[scene.frame_start,scene.frame_end], native_mesh=skin.name,
                source_units_metres=scene.unit_settings.scale_length, frames=frames,
                material_provenance=dict(boundary=str(BOUNDARY), labels=str(LABELS), boundary_sha256=sha(BOUNDARY),
                                         labels_sha256=sha(LABELS), mapping=str(MAPPING), mapping_sha256=sha(MAPPING),
                                         vertex_order_independent_native_face_mapping=True,
                                         component_source_inputs=provenance.get("inputs", [])),
                sleeve_faces=len(sleeve), both_bare_arms_faces=len(arms), frame1_and_final_absent_middle_witness_pairs=len(transient),
                scope="Five sampled native poses. A transverse sheet crossing is a local intersection; signed solid depth, thickness, first contact time and whole-interval clearance are unverified.")


if __name__ == "__main__":
    start = time.monotonic()
    result = run()
    result["elapsed_seconds"] = round(time.monotonic() - start, 3)
    (HERE / "SOURCE.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
