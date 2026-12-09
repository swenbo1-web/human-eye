"""Read native trajectories and test a bounded, removable sleeve correction on a temporary copy."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parent/"m6_posed_garment_contact_095_review"))
from cold import SOURCES, digest, evaluated
from geometry import contacts, strict_cross

DOSES = (.25,.5,.75,1.)
CHECK_TIMES = [49+i/8 for i in range(9)]
KEY = "Local sleeve correction · qualification"


def open_source(case):
    spec = SOURCES[case]
    file = spec["blend"]
    assert digest(file["path"]) == file["sha256"]
    bpy.ops.wm.open_mainfile(filepath=file["path"])
    scene = bpy.context.scene
    mesh = scene.objects[spec["object_name"]]
    with np.load(spec["registration"]["path"], allow_pickle=False) as data:
        parts = (data["sleeve_polygons"],data["arm_polygons"])
    return scene, mesh, parts


def inspect_poses(scene, mesh, parts, times):
    rows = []
    for frame in times:
        points, tris = evaluated(scene, mesh, frame)
        crossing, gap = contacts(points, tris, *parts)
        rows.append(dict(frame=frame, gap_mm=gap, crossing_pairs=len(crossing)))
    return rows


def corner_prediction(ref, mid, ring, vertex):
    a, b = ref[ring], mid[ring]
    u, _, vt = np.linalg.svd((a-a.mean(0)).T@(b-b.mean(0)))
    sign = np.diag([1.,1.,np.sign(np.linalg.det(u@vt))])
    return (ref[vertex]-a.mean(0)) @ (u@sign@vt) + b.mean(0)


def other_crossings(points, tris, vertex):
    moving = np.flatnonzero((tris==vertex).any(1))
    all_faces = points[tris]
    low, high = all_faces.min(1), all_faces.max(1)
    found = set()
    for i in moving:
        possible = ((high >= low[i]) & (low <= high[i])).all(1)
        possible &= ~np.isin(tris,tris[i]).any(1)
        for j in np.flatnonzero(possible):
            if strict_cross(all_faces[i],all_faces[j]):
                found.add((int(i),int(j)))
    return found


def verify_field(scene, mesh, parts, originals, vertex, before_other, before_positions):
    rows = []
    for f, before in originals.items():
        world, tris = evaluated(scene,mesh,f)
        crossings, minimum = contacts(world,tris,*parts)
        changed = np.flatnonzero(np.any(world != before,axis=1))
        assert set(changed) <= {vertex} and np.array_equal(before[tris[parts[1]]],world[tris[parts[1]]])
        assert f not in (49,50) or len(changed)==0
        current_other = other_crossings(world,tris,vertex)
        rows.append(dict(frame=f, crossing_pairs=len(crossings), gap_mm=minimum,
                         displacement_mm=float(np.linalg.norm(world[vertex]-before[vertex])*1000),
                         added_nonadjacent_crossings=sorted(current_other-before_other[f]),
                         mesh_sha256=hashlib.sha256(world.tobytes()).hexdigest()))
    assert all(not r["added_nonadjacent_crossings"] for r in rows)
    for f, expected in before_positions.items():
        current, _ = evaluated(scene,mesh,f)
        assert np.array_equal(expected, current)
    return rows


def qualify(profile):
    scene, mesh, parts = open_source("original")
    real = inspect_poses(scene,mesh,parts,range(1,102))
    minimum_real = min(real, key=lambda x:x["gap_mm"])
    real_near = [r for r in real if not r["crossing_pairs"] and 0 < r["gap_mm"] <= 1.]
    scene, mesh, parts = open_source("midpose")
    trajectory = inspect_poses(scene,mesh,parts,[49+i/32 for i in range(33)])
    near = [r for r in trajectory if not r["crossing_pairs"] and .1 <= r["gap_mm"] <= .9]
    assert near, "No certified same-character close pose in the controlled interval"
    compact=profile!="broad"
    times = [49+i/64 for i in range(65)] if compact else CHECK_TIMES
    if profile=="sampled":
        times=[49+i/128 for i in range(129)]
    inputs = {f:evaluated(scene,mesh,f)[0] for f in times}
    unedited = {f:evaluated(scene,mesh,f)[0] for f in (1,25,48,51,75,101)}
    mid,tris=evaluated(scene,mesh,49.5)
    crossing,_ = contacts(mid,tris,*parts)
    face_ids = np.unique([pair[0] for pair in crossing])
    common = set(tris[face_ids[0]])
    for i in face_ids[1:]:
        common.intersection_update(tris[i])
    assert len(common)==1
    v=int(common.pop())
    ring=np.setdiff1d(tris[(tris==v).any(1)],v)
    predictions=[corner_prediction(inputs[t],mid,ring,v) for t in (49,50)]
    target=np.mean(predictions,axis=0)
    agreement=float(np.linalg.norm(predictions[0]-predictions[1])*1000)
    current=mid[v]
    attempts=[]
    for dose in DOSES:
        trial=mid.copy()
        trial[v]=current+dose*(target-current)
        cuts,gap=contacts(trial,tris,*parts)
        attempts.append(dict(dose=dose,crossing_pairs=len(cuts),gap_mm=gap))
    feasible=[r for r in attempts if not r["crossing_pairs"] and r["gap_mm"] > .01]
    assert feasible
    dose=feasible[0]["dose"]
    chosen=current+dose*(target-current)
    before_other={f:other_crossings(x,tris,v) for f,x in inputs.items()}
    if compact:
        anchors=near
        if profile=="sampled":
            anchors=[r for r in inspect_poses(scene,mesh,parts,[49+i/64 for i in range(65)])
                     if not r["crossing_pairs"] and r["gap_mm"]>0]
        left=max(r["frame"] for r in anchors if r["frame"]<49.5)
        right=min(r["frame"] for r in anchors if r["frame"]>49.5)
        width=min(49.5-left,right-49.5)

    # A separate driver leaves the old action and its authored curves intact.
    key=mesh.shape_key_add(name=KEY,from_mix=False)
    key.value=1
    orig=np.array(key.data[v].co)
    derivative=np.empty((3,3))
    for i in range(3):
        probe=np.zeros(3)
        probe[i]=.1
        key.data[v].co=orig+probe
        mesh.data.shape_keys.update_tag()
        observed,_=evaluated(scene,mesh,49.5)
        derivative[:,i]=(observed[v]-current)/.1
    assert np.linalg.cond(derivative)<100
    key.data[v].co=orig+np.linalg.solve(derivative,chosen-current)
    if compact:
        expression=f"max(0.0, 1.0-((frame-49.5)/{width})**4)**2"
    else:
        expression="max(0.0, 1.0-4.0*(frame-49.5)**2)**2"
    key.driver_add("value").driver.expression=expression
    scene.frame_set(49)
    stage=verify_field(scene,mesh,parts,inputs,v,before_other,unedited)
    retained_close=[]
    clear_moved=[]
    for row in stage:
        old_pairs,_=contacts(inputs[row["frame"]],tris,*parts)
        if not old_pairs and row["displacement_mm"]>0:
            clear_moved.append(dict(frame=row["frame"],displacement_mm=row["displacement_mm"]))
    if compact:
        for r in near:
            row=next(x for x in stage if x["frame"]==r["frame"])
            assert row["displacement_mm"]==0 and row["gap_mm"]==r["gap_mm"]
            retained_close.append(row["frame"])
    name=mesh.name
    with tempfile.TemporaryDirectory(prefix="m6-096-planning-") as temporary:
        file=Path(temporary)/"planning.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(file),copy=True,compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(file))
        scene=bpy.context.scene
        mesh=scene.objects[name]
        reopened=verify_field(scene,mesh,parts,inputs,v,before_other,unedited)
        assert reopened==stage
        key=mesh.data.shape_keys.key_blocks[KEY]
        key.mute=True
        for f,expected in inputs.items():
            world,_=evaluated(scene,mesh,f)
            assert np.array_equal(world,expected)
        key.mute=False
        assert stage==verify_field(scene,mesh,parts,inputs,v,before_other,unedited)
    assert all(digest(SOURCES[c]["blend"]["path"])==SOURCES[c]["blend"]["sha256"] for c in ("original","midpose"))
    return dict(original_integer_frames=101, original_minimum=minimum_real, original_near_frames=real_near,
                original_input=SOURCES["original"]["blend"], controlled_input=SOURCES["midpose"]["blend"],
                controlled_near_poses=near, controlled_trajectory=trajectory, source_crossing_faces=face_ids.tolist(),
                vertex_from_evaluated_crossing=v, native_neighbour_count=len(ring), endpoint_prediction_disagreement_mm=agreement,
                estimated_full_offset_mm=float(np.linalg.norm(target-current)*1000), tested_doses=attempts, selected_dose=dose,
                native_trial=stage, temporal_profile=expression, clear_samples_with_motion=clear_moved,
                retained_near_poses=retained_close, unrelated_poses_bitwise=list(unedited), held_arms_and_every_other_vertex=True,
                cold_on_off_on_same_process=True, stored_trial=False,
                scope="Planning feasibility on an artificial same-character crossing; only discrete frames checked; one vertex and one rig. No production call.")


if __name__=="__main__":
    start=time.monotonic()
    profile="sampled" if "--sampled" in sys.argv else "compact" if "--compact" in sys.argv else "broad"
    outcome=qualify(profile)
    outcome["seconds"]=round(time.monotonic()-start,3)
    name={"sampled":"SAMPLED_CONTROL.json","compact":"TEMPORAL_CONTROL.json","broad":"QUALIFICATION.json"}[profile]
    (HERE/name).write_text(json.dumps(outcome,indent=2)+"\n",encoding="utf-8",newline="\n")
