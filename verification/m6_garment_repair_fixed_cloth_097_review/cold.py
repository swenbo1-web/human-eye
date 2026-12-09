"""Independently score the ordinary 097 snapshot with its real key on, off and restored."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_posed_garment_contact_095_review"))
from geometry import contacts
sys.path.insert(0, str(HERE.parent / "m6_posed_garment_contact_095"))
from qualify_source import coords

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097")
KEY = "Human Eye Pose-local Sleeve Trial"


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(record):
    from hashlib import file_digest
    path = Path(record["path"])
    with path.open("rb") as handle:
        assert file_digest(handle,"sha256").hexdigest() == record["sha256"], path
    return path


def open_mesh(record, name):
    bpy.ops.wm.open_mainfile(filepath=str(digest(record)))
    scene = bpy.context.scene
    return scene, scene.objects[name]


def geometry(scene, cloth, frame):
    scene.frame_set(int(frame), subframe=frame-int(frame))
    bpy.context.view_layer.update()
    obj = cloth.evaluated_get(bpy.context.evaluated_depsgraph_get())
    obj.data.calc_loop_triangles()
    data = np.empty(3*len(obj.data.loop_triangles),dtype=np.int32)
    obj.data.loop_triangles.foreach_get("vertices",data)
    return coords(obj), data.reshape(-1,3)


def signature(world, vertex):
    h = sha256(world[:vertex].tobytes())
    h.update(world[vertex+1:].tobytes())
    return h.hexdigest()


def kinematics(rows, fps, step):
    track = np.stack([rows[49+i/step] for i in range(step+1)])
    velocity = np.diff(track,axis=0)*fps*step
    acceleration = np.diff(velocity,axis=0)*fps*step
    return dict(peak_velocity_m_s=float(np.max(np.linalg.norm(velocity,axis=2))),
                peak_acceleration_m_s2=float(np.max(np.linalg.norm(acceleration,axis=2))))


def run():
    release = read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["midpose"]
    given = read(ROOT/"fixture/oracle_b_physical_003/COLD_READBACK.json")
    ordinary = read(ROOT/"engineering/b_physical_001/midpose/PREVIEW.json")["value"]
    vertex, = map(int,ordinary["proposal"]["displacements"])
    training = {r["frame"] for r in ordinary["baseline_samples"]}
    published = {r["frame"]:r for r in given["source_frame_receipts"]}
    times = sorted(published)
    with np.load(digest(release["registration"]),allow_pickle=False) as reg:
        sleeve, arm = reg["sleeve_polygons"],reg["arm_polygons"]
    scene, cloth = open_mesh(release["blend"],release["object_name"])
    _, topo = geometry(scene,cloth,49.)
    sleeve_vertices = np.unique(topo[sleeve])
    original, before_sleeve = {}, {}
    for t in times:
        world, tris = geometry(scene,cloth,t)
        assert np.array_equal(tris,topo)
        pairs, gap = contacts(world,tris,sleeve,arm)
        expected = [(w["sleeve_triangle"],w["arm_triangle"]) for w in published[t]["original_strict_pairs"]]
        assert pairs == sorted(expected) and abs(gap-published[t]["before_gap_mm"]) < .000002,(t,pairs,expected,gap)
        original[t] = dict(digest=sha256(world.tobytes()).hexdigest(), fixed=signature(world,vertex),
                           vertex=world[vertex], pairs=pairs, gap=gap)
        before_sleeve[t] = world[sleeve_vertices]

    scene,cloth = open_mesh(given["ordinary_save"],release["object_name"])
    key = cloth.data.shape_keys.key_blocks[KEY]
    curve, = [x for x in key.id_data.animation_data.drivers if x.data_path == key.path_from_id("value")]
    knots = [list(k.co) for k in curve.keyframe_points]
    native = ordinary["native_driver"]
    assert knots == native["points"] and len(knots) == len(training)
    times_weights = [[native["origin_frame"]+x/native["driver_scale"],y] for x,y in knots]
    assert times_weights == given["actual_native_knots"]
    failures, trial_hash, after_sleeve = [], {}, {}
    flipped = 0
    remaining = []
    max_move = 0.
    incident = topo[(topo==vertex).any(axis=1)]
    indexes = np.searchsorted(sleeve_vertices,incident)
    for t in times:
        world, tris = geometry(scene,cloth,t)
        old = original[t]
        assert np.array_equal(tris,topo) and signature(world,vertex) == old["fixed"]
        move = 1000*float(np.linalg.norm(world[vertex]-old["vertex"]))
        max_move = max(move,max_move)
        after_sleeve[t] = world[sleeve_vertices]
        new_faces,old_faces = world[incident],before_sleeve[t][indexes]
        n1,n0 = [np.cross(f[:,1]-f[:,0],f[:,2]-f[:,0]) for f in (new_faces,old_faces)]
        flipped += int(np.count_nonzero(np.sum(n1*n0,axis=1) <= 0.))
        if move:
            pairs,gap = contacts(world,tris,sleeve,arm)
        else:
            pairs,gap = old["pairs"],old["gap"]
        assert abs(gap-published[t]["after_gap_mm"]) < .000002 and abs(move-published[t]["peak_displacement_mm"]) < .000002
        if pairs:
            remaining.append(t)
        if not old["pairs"] and move:
            failures.append(dict(frame=t, original_gap_mm=old["gap"], corrected_gap_mm=gap,
                                 vertex_move_mm=move, native_weight=key.value, used_by_fit=t in training))
        if t==49.5:
            middle=dict(frame=t,baseline_pairs=old["pairs"],corrected_pairs=pairs,corrected_gap_mm=gap,move_mm=move)
        trial_hash[t] = sha256(world.tobytes()).hexdigest()
    for mute in (True,False):
        key.mute = mute
        for t in times:
            world,tria = geometry(scene,cloth,t)
            assert np.array_equal(tria,topo)
            assert sha256(world.tobytes()).hexdigest() == (original[t]["digest"] if mute else trial_hash[t])
    motion = {}
    fps = scene.render.fps/scene.render.fps_base
    for step in (256,512):
        motion[step] = dict(source=kinematics(before_sleeve,fps,step),trial=kinematics(after_sleeve,fps,step))
    assert [r["frame"] for r in failures] == given["violations"]["changed_clear_or_protected_pose"]
    assert not remaining and not flipped and len(failures)==2
    return dict(ordinary_snapshot=given["ordinary_save"],source=release["blend"],scene=release["scene"],frames=len(times),
                original_crossing_poses=sum(bool(o["pairs"]) for o in original.values()),
                production_samples=len(training), novel_scoring_poses=sum(bool(r["independent_novel_holdout"]) and r["frame"] not in training for r in published.values()),
                permitted_count=len(read(digest(release["edit_scope"]))["sleeve_interior_vertices"]), moved_vertex=vertex,
                max_displacement_mm=max_move,middle=middle,remaining_crossing_frames=remaining,protected_coordinate_changes=0,
                incident_face_reversals=flipped,changed_originally_clear=failures,actual_curve_points=len(knots),
                off_equals_original=len(times),on_again_equals_trial=len(times),sleeve_motion=motion,scope="Registered poses on the controlled rig, no production repair delivery.")


if __name__ == "__main__":
    result=run()
    (HERE/"COLD.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
