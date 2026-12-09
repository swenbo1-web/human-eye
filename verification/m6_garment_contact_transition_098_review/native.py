"""Re-evaluate the sealed sleeve inputs and rejected stdio curves in a fresh Blender process."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_garment_repair_fixed_cloth_097_review"))
from cold import KEY, digest, open_mesh, read, signature

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098")
EDGES = ((0, 1), (1, 2), (2, 0))


def cross(u, v):
    return (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def sign(x):
    return (x > 0) - (x < 0)


def scaled(points):
    scale = max(float(x).as_integer_ratio()[1] for x in np.asarray(points).flat)
    return [[int(x*scale) for x in row] for row in points]


def rounding_signs(points, ids, memo):
    """The orientation is affine in each input. For each plane corner triple, optimize the fourth box analytically."""
    ids = tuple(ids)
    if ids in memo:
        return memo[ids]
    pos = points[list(ids)]
    lo = (pos.astype(float) + np.nextafter(pos, np.float32(-np.inf)).astype(float))*.5
    hi = (pos.astype(float) + np.nextafter(pos, np.float32(np.inf)).astype(float))*.5
    corners = scaled(np.concatenate([lo, hi]))
    boxes = [list(zip(lower, upper)) for lower, upper in zip(corners[:4], corners[4:])]
    low, high = None, None
    for a, b, c in product(*(product(*box) for box in boxes[:3])):
        n = cross(sub(b,a), sub(c,a))
        shift = dot(n,a)
        vmin = sum(s * cell[int(s < 0)] for s, cell in zip(n,boxes[3])) - shift
        vmax = sum(s * cell[int(s > 0)] for s, cell in zip(n,boxes[3])) - shift
        low = vmin if low is None else min(low,vmin)
        high = vmax if high is None else max(high,vmax)
    result = 1 if low > 0 else -1 if high < 0 else 0
    memo[ids] = result
    return result


def possible(points, triangles, left, right):
    a, b = points[triangles[left]], points[triangles[right]]
    amin, amax, bmin, bmax = a.min(1), a.max(1), b.min(1), b.max(1)
    mask = np.ones((len(a),len(b)), dtype=bool)
    for k in range(3):
        mask &= (amax[:, None, k] >= bmin[None, :, k]) & (amin[:, None, k] <= bmax[None, :, k])
    i, j = np.where(mask)
    return list(zip(left[i].tolist(),right[j].tolist()))


def strict_pairs(points, triangles, sleeve, arm, certify=True):
    candidates = possible(points, triangles, sleeve, arm)
    if not candidates:
        return set(), set()
    ids = np.unique(triangles[np.unique(candidates)])
    coords = dict(zip(ids.tolist(), scaled(points[ids])))
    exact, stable, memo = set(), set(), {}
    for a, b in candidates:
        pair = (a,b)
        for own, other in ((a,b),(b,a)):
            own_ids, other_ids = triangles[own].tolist(), triangles[other].tolist()
            v0,v1,v2 = [coords[i] for i in other_ids]
            normal = cross(sub(v1,v0), sub(v2,v0))
            sides = [dot(normal,sub(coords[i],v0)) for i in own_ids]
            for first, last in EDGES:
                if sides[first]*sides[last] >= 0:
                    continue
                p,q = own_ids[first],own_ids[last]
                direction = sub(coords[q],coords[p])
                lines = [(p,q,other_ids[i],other_ids[j]) for i,j in EDGES]
                inside = [sign(dot(cross(direction,sub(coords[u],coords[p])),sub(coords[v],coords[p]))) for _,_,u,v in lines]
                if not inside[0] or len(set(inside)) != 1:
                    continue
                exact.add(pair)
                if certify:
                    planes = [rounding_signs(points,(*other_ids,i),memo) for i in (p,q)]
                    edges = [rounding_signs(points,edge,memo) for edge in lines]
                    if planes[0]*planes[1] < 0 and edges[0] and len(set(edges)) == 1:
                        stable.add(pair)
                if not certify or pair in stable:
                    break
            if (not certify and pair in exact) or pair in stable:
                break
    return exact, stable


def keys(wire, actor):
    base = actor.data.shape_keys.reference_key
    assert KEY not in actor.data.shape_keys.key_blocks
    trial = actor.shape_key_add(name=KEY,from_mix=False)
    trial.relative_key = base
    for index, delta in wire["proposal"]["displacements"].items():
        v = int(index)
        trial.data[v].co = [x+y for x,y in zip(base.data[v].co,delta)]
    rec = wire["native_driver"]
    f = trial.driver_add("value")
    f.driver.type = "SCRIPTED"
    f.driver.expression = f"(frame - {rec['origin_frame']}) * {rec['driver_scale']}"
    for m in list(f.modifiers):
        f.modifiers.remove(m)
    f.keyframe_points.clear()
    for x,y in rec["points"]:
        f.keyframe_points.insert(x,y,options={"FAST"}).interpolation = "LINEAR"
    f.extrapolation = "CONSTANT"
    f.update()
    actor.data.update()
    assert [list(k.co) for k in f.keyframe_points]==rec["points"]
    return trial


def topology(actor):
    mesh = actor.data
    mesh.calc_loop_triangles()
    data = np.empty(len(mesh.loop_triangles)*3,np.int32)
    mesh.loop_triangles.foreach_get("vertices",data)
    assert len(mesh.polygons)==len(mesh.loop_triangles)
    return data.reshape(-1,3)


def pose(scene,actor,t):
    scene.frame_set(int(t),subframe=t-int(t))
    bpy.context.view_layer.update()
    obj = actor.evaluated_get(bpy.context.evaluated_depsgraph_get())
    p = np.empty(len(obj.data.vertices)*3,np.float32)
    obj.data.vertices.foreach_get("co",p)
    local = p.reshape(-1,3)
    tr = np.array(obj.matrix_world)
    return local, local.astype(float) @ tr[:3,:3].T + tr[:3,3]


def count_poses(table,field):
    return sum(bool(row[field]) for row in table.values())


def signs_at_rejection(local,tri,marginal):
    result, memo = [], {}
    for a,b in marginal:
        for lhs, rhs in ((tri[a],tri[b]), (tri[b],tri[a])):
            signs = [rounding_signs(local, (*lhs, i), memo) for i in rhs]
            if signs[0] and len(set(signs))==1:
                result.append([a,b])
                break
    return result


def run():
    spec = read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["midpose"]
    shifted = read(ROOT/"fixture/shift_001/PUBLIC.json")["cases"]["shifted"]
    cold_a = read(ROOT/"fixture/A_COLD_001/COLD.json")
    cold_b = read(ROOT/"fixture/b_refused_replay_001/cold/COLD.json")
    bpath = ROOT/"engineering/b_transition_current_001/midpose/PREVIEW.json"
    spath = ROOT/"engineering/b_transition_shifted_002/shifted/PREVIEW.json"
    wire, moved = read(bpath)["value"], read(spath)["value"]
    v, = map(int,wire["proposal"]["displacements"])
    assert wire["proposal"]["displacements"] == moved["proposal"]["displacements"]
    source_rows = read(ROOT/"fixture/baseline_001/BASELINE.json")["samples_by_native_source"]
    times = [row["frame"] for row in source_rows]
    with np.load(digest(spec["registration"]),allow_pickle=False) as reg:
        sleeve,arm = reg["sleeve_polygons"],reg["arm_polygons"]
    scene,actor = open_mesh(spec["blend"],spec["object_name"])
    tri = topology(actor)
    original,view = {}, {}
    sleeve_verts = np.unique(tri[sleeve])
    for row in source_rows:
        t = row["frame"]
        local,world = pose(scene,actor,t)
        pairs,stable = strict_pairs(local,tri,sleeve,arm)
        assert pairs == {tuple(p["triangle_rows"]) for p in row["encoded"]}
        assert stable == set(map(tuple,row["finite_certified_pair_ids"]))
        original[t] = dict(fixed=signature(world,v),position=world[v].copy(),pairs=pairs,stable=stable,
                           whole=sha256(world.tobytes()).hexdigest())
        view[t] = world[sleeve_verts]
    baseline = dict(poses=len(times),encoded=count_poses(original,"pairs"),certified=count_poses(original,"stable"))
    scene,actor = open_mesh(cold_a["actual_cold_file"],spec["object_name"])
    assert np.array_equal(topology(actor),tri)
    astats = dict(moved_clear_or_ambiguous=0,remaining=0)
    for row in cold_a["native_pose_rows"]:
        t=row["frame"]
        local,world=pose(scene,actor,t)
        assert original[t]["fixed"] == signature(world,v)
        changed = not np.array_equal(world[v], original[t]["position"])
        if changed:
            astats["moved_clear_or_ambiguous"] += int(not original[t]["stable"])
        pairs = strict_pairs(local,tri,sleeve,arm,False)[0] if changed else original[t]["pairs"]
        astats["remaining"] += bool(pairs)
    outputs,trajectories, first_certified, new_example = {}, {}, None, None
    for name,rel,shift,record in (("original_action",spec,0.,wire),("shifted_action",shifted,8.,moved)):
        scene,actor = open_mesh(rel["blend"],rel["object_name"])
        assert np.array_equal(topology(actor),tri)
        ordinary = {s["frame"]:s for s in record["preview_readback"]["samples"]}
        for t in times:
            _,world = pose(scene,actor,t+shift)
            assert sha256(world.tobytes()).hexdigest() == original[t]["whole"]
        trial=keys(record,actor)
        stats=dict(encoded_residual=0,robust_residual=0,certified_pairs=0,encoded_new_pair_poses=0,
                   robust_new_pair_poses=0,clear_or_unknown_moved=0,max_mm=0.,matching_wire_samples=0)
        for t,expected in zip(times,cold_b["native_pose_rows"]):
            local,world=pose(scene,actor,t+shift)
            old=original[t]
            assert signature(world,v) == old["fixed"]
            dist=1000*float(np.linalg.norm(world[v]-old["position"]))
            if (s:=ordinary.get(t+shift)) is not None:
                assert np.array_equal(s["before_m"][0],old["position"]) and np.array_equal(s["after_m"][0],world[v])
                assert s["weight_readback"]==trial.value
                stats["matching_wire_samples"]+=1
            fixed_sample=sha256(world.tobytes()).hexdigest()
            if shift:
                assert fixed_sample==outputs[t]["digest"]
                continue
            pairs,stable=strict_pairs(local,tri,sleeve,arm) if dist else (old["pairs"],old["stable"])
            assert pairs==set(map(tuple,expected["after_pair_ids"])) and t==expected["frame"]
            added=pairs-old["pairs"]
            stats["encoded_residual"]+=bool(pairs)
            stats["robust_residual"]+=bool(stable)
            stats["certified_pairs"]+=len(stable)
            stats["encoded_new_pair_poses"]+=bool(added)
            stats["robust_new_pair_poses"]+=bool(added & stable)
            stats["clear_or_unknown_moved"]+=bool(dist and not old["stable"])
            stats["max_mm"]=max(stats["max_mm"],dist)
            if stable and first_certified is None:
                first_certified=dict(frame=t,pairs=sorted(stable),weight=trial.value,wire_sample=(t in ordinary),move_mm=dist)
            if added & stable and new_example is None:
                new_example=dict(frame=t,source_pairs=sorted(old["pairs"]),new_certified=sorted(added & stable))
            outputs[t]=dict(digest=fixed_sample)
            trajectories[t]=world[sleeve_verts]
        # Some real producer samples are not part of the independent 860-station grid.
        for t,s in ordinary.items():
            if t-shift not in original:
                _,world=pose(scene,actor,t)
                assert np.array_equal(world[v],s["after_m"][0]) and trial.value==s["weight_readback"]
                trial.mute=True
                _,origin=pose(scene,actor,t)
                assert np.array_equal(origin[v],s["before_m"][0])
                trial.mute=False
                stats["matching_wire_samples"]+=1
        last=list(ordinary.values())[-1]
        local,_=pose(scene,actor,last["frame"])
        reported=last["finite_relation"]["rounding_sensitive_pairs"]
        proved=signs_at_rejection(local,tri,reported)
        assert sorted(proved)==sorted(reported) and not strict_pairs(local,tri,sleeve,arm,False)[0]
        assert stats["matching_wire_samples"]==33
        if not shift:
            bstats=stats
            rejection=dict(frame=last["frame"],ordinary_encoded_pairs=last["finite_relation"]["encoded_contact_pairs"],
                           robustly_separated=proved,move_mm=last["vertex_max_mm"])
    from cold import kinematics
    velocity={str(n):dict(source=kinematics(view,30.,n),replayed=kinematics(trajectories,30.,n)) for n in (256,512)}
    assert bstats["robust_residual"]==174 and bstats["robust_new_pair_poses"]==136
    return dict(baseline=baseline,actual_A=astats,reconstructed_B=bstats,source_and_shifted_matching_world_poses=len(times),
                live_samples_matching_per_reconstruction=33,first_production_rejection=rejection,
                first_certified_residual=first_certified,example_new_pair=new_example,motion=velocity,
                scope="Native in-memory reconstructions of the unmodified ordinary refusal packets. 33 live samples in each branch; other times were never executed in the product.")


if __name__=="__main__":
    result=run()
    (HERE/"NATIVE.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
