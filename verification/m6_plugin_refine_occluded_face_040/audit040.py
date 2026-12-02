"""Independent exact witnesses and fixed physical panels for 040.

The inputs are finite binary Blender coordinates. Fraction checks are independent
of the candidate's clipping/ordering implementation and do not open Blender.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PLANNING = "fe1d81b1df977f0130194f32089d2bb4d21e5835"
PROOF_OBJECT = PLANNING + ":verification/m6_ordinary_intent_039_review/RESULTS.json"
PRIOR = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-ORDINARY-INTENT-039")
FACE_SHA = "a0d2c95d87b5187060df2b2d0a03acbddeebcb847b66087afa2b15e934ceeb6e"
WIND_HIDDEN = (50579, None)
WIND_STILL = (49913, [27782, 27778, 27700])
FACE_HIDDEN = (13391, [6882, 6741, 6740])


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def exact(row):
    return tuple(Fraction(float(x)) for x in row)


def affine(rows, coefficients):
    return tuple(sum(w * v for w, v in zip(coefficients, col, strict=True))
                 for col in zip(*rows, strict=True))


def cross(a, b, c):
    return (b[0]-a[0]) * (c[1]-a[1]) - (b[1]-a[1]) * (c[0]-a[0])


def bary(triangle, point):
    a, b, c = triangle
    area = cross(a, b, c)
    if area == 0:
        return None
    return (cross(b, c, point)/area, cross(c, a, point)/area, cross(a, b, point)/area)


class Projector:
    def __init__(self, direction):
        self.direction = exact(direction)
        self.axis = max(range(3), key=lambda i: abs(self.direction[i]))
        self.other = [i for i in range(3) if i != self.axis]
        self.step = self.direction[self.axis]
        assert self.step
        self.slope = tuple(self.direction[i]/self.step for i in self.other)

    def project(self, point):
        return tuple(point[i] - point[self.axis] * ratio
                     for i, ratio in zip(self.other, self.slope, strict=True))

    def matching_ray_origin(self, registered_origin, point):
        # Position translated in the camera plane so the finite line reaches point.
        origin = exact(registered_origin)
        t = (origin[self.axis]-point[self.axis])/self.step
        return tuple(p+t*d for p,d in zip(point,self.direction,strict=True))

    def meters_forward(self, a, b, meter_per_unit):
        direction_norm = sum(float(x)**2 for x in self.direction)**0.5
        return float((b[self.axis]-a[self.axis])/self.step) * direction_norm * meter_per_unit


class SkinEndpoint:
    def __init__(self, xyz, triangles, camera):
        self.triangles = triangles
        self.camera = camera
        self.world = tuple(exact(row) for row in xyz)
        self.screen = tuple(camera.project(row) for row in self.world)
        rounded = np.array(self.screen, dtype=np.float64)
        faces = rounded[triangles]
        # Round-to-nearest is monotone. Inclusive tests against the rounded
        # bounding box cannot exclude any exact contained point.
        self.lo, self.hi = faces.min(axis=1), faces.max(axis=1)

    def triangle(self, face):
        return [self.world[v] for v in self.triangles[face]]

    def front(self, point):
        rounded = np.array(point, dtype=np.float64)
        ids = np.flatnonzero(((self.lo<=rounded) & (rounded<=self.hi)).all(axis=1))
        ranked = []
        for face in ids:
            corners = self.triangles[face]
            weights = bary([self.screen[v] for v in corners], point)
            if weights is None or min(weights)<0:
                continue
            actual = affine([self.world[v] for v in corners],weights)
            ranked.append((actual[self.camera.axis]/self.camera.step,int(face),weights,actual))
        ranked.sort()
        assert ranked and min(ranked[0][2])>0
        assert len(ranked)==1 or ranked[0][0]<ranked[1][0], "No unique strictly internal first skin"
        return ranked[0][1:]


def _inside_panel(projected, point, *, strict=False):
    for rows in ((0,1,2),(0,2,3)):
        w=bary([projected[i] for i in rows],point)
        assert w is not None
        if min(w)>0 if strict else min(w)>=0:
            return True
    return False


def _box_gap(rect, triangle):
    # Positive result proves disjointness before any narrow phase. It is not a
    # Euclidean distance and must not be used to rank occluders.
    return max(max(min(p[k] for p in rect)-max(p[k] for p in triangle),
                   min(p[k] for p in triangle)-max(p[k] for p in rect)) for k in range(2))


def _point(x):
    return {"float": [float(p) for p in x],"rational":[str(p) for p in x]}


def _continuity_fixture(fixture, world0, world1, triangles, plate, changed, moved):
    begin = perf_counter_ns()
    camera = Projector(fixture["registered_ray"]["direction_world"])
    endpoints = [SkinEndpoint(v,triangles,camera) for v in (world0,world1)]
    shape = [exact(p) for p in plate]
    projected = [camera.project(p) for p in shape]
    panel_center = affine(shape,(Fraction(1,4),)*4)
    sample = camera.project(panel_center)
    face = fixture["skin_face"]
    assert triangles[face].tolist() == fixture["skin_face_vertices"], "Wrong frozen source face"
    skin_material = [affine(endpoint.triangle(face),
                            tuple(Fraction(x) for x in fixture["material_weights"])) for endpoint in endpoints]
    conditions, fixed_rays, gaps = [], [], []
    ray = fixture["registered_ray"]
    scale = fixture["units_m"]
    for endpoint, material in zip(endpoints,skin_material,strict=True):
        face_tri = [camera.project(v) for v in endpoint.triangle(face)]
        assert all(min(bary(face_tri,p))>0 for p in projected)
        point_under = endpoint.front(sample)
        assert point_under[0]==face
        # Planning's locked samples confirm the same layer. Between these
        # samples, only the moving face's geometric projection is certified.
        assert all(endpoint.front(q)[0]==face for q in projected)
        assert _inside_panel(projected,camera.project(material))
        origin = camera.matching_ray_origin(ray["origin_world"],panel_center)
        eye_from_panel = camera.meters_forward(origin,panel_center,scale)
        eye_from_skin = camera.meters_forward(origin,point_under[2],scale)
        assert 0<min(eye_from_panel,eye_from_skin) <= max(eye_from_panel,eye_from_skin)<ray["max_distance_world"]*scale
        behind = (eye_from_skin-eye_from_panel)*1000
        conditions.append((behind,eye_from_panel*1000,eye_from_skin*1000))
        fixed_rays.append({"skin_face":point_under[0],"weights":_point(point_under[1]),
                           "skin_point":_point(point_under[2]),"panel_in_front_of_skin_mm":behind})
        under=[int(v) for v in moved if _inside_panel(projected,endpoint.screen[v])]
        assert not under, "A moved vertex, rather than only face interior, entered the fixture"
        if fixture["condition"]=="still":
            for i in changed:
                gaps.append(_box_gap(projected,[endpoint.screen[v] for v in triangles[i]]))
    if fixture["condition"]=="still":
        assert face not in changed and skin_material[0]==skin_material[1]
        assert gaps and min(gaps)>0
    else:
        assert face in changed and skin_material[0]!=skin_material[1]
    if fixture["condition"]=="behind":
        assert all(row[0]<0 for row in conditions)
    else:
        assert all(row[0]>0 for row in conditions)
    displacement = tuple(y-x for x,y in zip(*skin_material,strict=True))
    motion_outward = -camera.meters_forward(*skin_material,scale)*1000
    return {"condition":fixture["condition"],"skin_face":face,"skin_vertices":triangles[face].tolist(),
            "changed_faces":len(changed),"moved_vertices":len(moved),
            "registered_direction":list(ray["direction_world"]),
            "finite_ray_origin_plane_and_length_verified":True,
            "foreground_quad_world":np.asarray(plate,dtype=float).tolist(),
            "four_corners_strictly_inside_skin_projection_at_both_endpoints":True,
            "sampled_first_skin_corners_and_center":5,
            "moved_vertices_inside_panel_projection":0,
            "native_skin_material_points_world":[_point(p) for p in skin_material],
            "same_material_motion_xyz_m":_point(tuple(Fraction(scale)*x for x in displacement)),
            "same_material_point_outward_delta_mm":motion_outward,
            "fixed_registered_rays":fixed_rays,
            "front_panel_skin_distance_mm_before_after":[row[0] for row in conditions],
            "stationary_panel_min_projected_aabb_gap_mm":None if not gaps else float(min(gaps))*scale*1000,
            "independent_wall_ns":perf_counter_ns()-begin}


def certify(fixture, before_npz, after_npz, actual_plate=None):
    with np.load(before_npz, allow_pickle=False) as before, np.load(after_npz, allow_pickle=False) as after:
        t = before["triangles"]
        assert np.array_equal(t,after["triangles"]) and np.array_equal(before["matrix"],after["matrix"])
        a,b = before["world"],after["world"]
        moved = np.flatnonzero(np.any(a!=b,axis=1))
        changes = np.flatnonzero(np.isin(t,moved).any(axis=1))
    if fixture["condition"]=="clear":
        return {"condition":"clear","changed_faces":len(changes),"moved_vertices":len(moved),
                "same_native_topology":True,"before":pin(before_npz),"current":pin(after_npz)}
    plate = fixture["plate_world"] if actual_plate is None else actual_plate
    # Native mesh vertices passed to bpy are single-precision. Compare the
    # actual host's readback with the frozen representable input before using it.
    assert np.array_equal(np.asarray(plate,dtype=np.float32),
                          np.asarray(fixture["plate_world"],dtype=np.float32)), "Wrong or moved QA plate"
    report = _continuity_fixture(fixture,a,b,t,plate,changes,moved)
    return {**report,"before":pin(before_npz),"current":pin(after_npz)}


def _single_precision(x):
    return np.asarray(x,dtype=np.float32).astype(float).tolist()


def _rectangle(center, depth_axis, units_per_meter, depth_offset):
    center=np.asarray(center,dtype=float)
    center[depth_axis]+=depth_offset*units_per_meter
    plane=[i for i in range(3) if i!=depth_axis]
    vertices=[]
    for s,t in ((-1,-1),(1,-1),(1,1),(-1,1)):
        point=center.copy()
        point[plane[0]]+=s*.00002*units_per_meter
        point[plane[1]]+=t*.000035*units_per_meter
        vertices.append(point)
    return _single_precision(vertices)


def _arm(family, lane, positive_plate, face_lock, prescribed_weights):
    src=PRIOR/"engineering/ordinary_004"/lane
    before,after=src/"NATIVE_BEFORE.npz",src/"NATIVE_SUBTLE.npz"
    reg=read(src/"LIVE_PROFILE_039.json")["local_refine"]["registration"]
    axis=Projector(reg["visibility_ray"]["direction_world"]).axis
    direction=Projector(reg["visibility_ray"]["direction_world"])
    with np.load(before,allow_pickle=False) as data:
        face=face_lock[0]
        vertex_ids=data["triangles"][face].tolist()
        assert face_lock[1] is None or vertex_ids==face_lock[1]
        corners=[exact(row) for row in data["world"][vertex_ids]]
        if prescribed_weights is None:
            plate_center=affine([exact(v) for v in positive_plate],(Fraction(1,4),)*4)
            fixed_axis=Projector([-1.,0,0])
            weights=bary([fixed_axis.project(v) for v in corners],fixed_axis.project(plate_center))
        else:
            weights=tuple(Fraction(x) for x in prescribed_weights)
        assert weights is not None and min(weights)>0
        skin=affine(corners,weights)
        source_point=tuple(float(x) for x in skin)
        # Translate along the actual registered direction; this exactly
        # preserves the pre-storage projection. Float32 host quantization is
        # explicitly measured on the rear control below.
        behind_axis=skin[axis]+Fraction(.004/reg["units_m"])*np.sign(float(direction.step))
        behind_delta=Fraction(float(behind_axis))-exact(positive_plate[0])[axis]
        behind_plate=_single_precision([
            [float(p+behind_delta*di/direction.step) for p,di in zip(exact(q),direction.direction,strict=True)]
            for q in positive_plate])
        common={"family":family,"skin_face":face,"skin_face_vertices":vertex_ids,
                "skin_material_center_world":list(source_point),"material_weights":[str(w) for w in weights],
                "registered_face":reg["source_triangle"],"registered_face_vertices":reg["source_vertices"],
                "registered_anchor_world":reg["point_world"],"registered_ray":reg["visibility_ray"],
                "units_m":reg["units_m"],"frame":reg["frame"],"plate_nominal_size_mm":[0.040,0.070]}
        cases={name:{**common,"condition":name,"plate_world":value}
               for name,value in (("front",positive_plate),("behind",behind_plate),("clear",None))}
        if family=="wind":
            stationary_face,stationary_ids = WIND_STILL
            assert data["triangles"][stationary_face].tolist()==stationary_ids
            stationary_center=affine([exact(row) for row in data["world"][stationary_ids]],(Fraction(1,3),)*3)
            plate=_rectangle([float(c) for c in stationary_center],axis,1/reg["units_m"],.004)
            cases["still"]={**common,"condition":"still","skin_face":stationary_face,
                            "skin_face_vertices":stationary_ids,"skin_material_center_world":[float(c) for c in stationary_center],
                            "material_weights":["1/3"]*3,"plate_world":plate}
    for name,case in cases.items():
        case["proof"]=certify(case,before,after)
        if name=="still":
            clear=PRIOR/"engineering/ordinary_004"/"B_wind"
            case["light_proof"]=certify(case,clear/"NATIVE_BEFORE.npz",clear/"NATIVE_LIGHT.npz")
    rear = cases["behind"]
    a,b=([direction.project(exact(point)) for point in cases[name]["plate_world"]] for name in ("front","behind"))
    rear["largest_projected_corner_change_due_to_f32_m"] = max(float(abs(x-y))*reg["units_m"]
                                                               for a,b in zip(a,b) for x,y in zip(a,b))
    return {"family":family,"source_archive":pin(src/"LIVE_PROFILE_039.json"),"conditions":cases}


def freeze(destination):
    # Selected before any 040 run or product implementation.
    planning=json.loads(subprocess.check_output(["git","show",PROOF_OBJECT],cwd=REPO))
    archived=read(PRIOR/"engineering/ordinary_004/B_midgap/FIRST_HITS.json")
    wind_plate=archived["foreground_mesh"]["world_vertices"]
    face=planning["prospective_face_control"]
    assert face["asset_sha256"]==FACE_SHA
    assert (face["moving_face"],face["vertices"])==FACE_HIDDEN
    wind = _arm("wind","B_midgap",wind_plate,WIND_HIDDEN,None)
    face = _arm("face","B_face",_single_precision(face["plate_front_world_m_xyz"]),FACE_HIDDEN,face["material_center_weights"])
    assert abs(wind["conditions"]["front"]["proof"]["same_material_point_outward_delta_mm"]-.2091996)<.000002
    assert abs(face["conditions"]["front"]["proof"]["same_material_point_outward_delta_mm"]-.16806896)<.00000002
    result={"planning_proof_object":PROOF_OBJECT,"recorded_wind_foreground":pin(
        PRIOR/"engineering/ordinary_004/B_midgap/FIRST_HITS.json"),"face_asset_sha256":FACE_SHA,
        "cases":{"wind":wind,"face":face},
        "audit_scope":"independent finite registered ray and actual binary endpoint triangles; not a full surface solver",
        "still_policy":"fixed source row center 49913; exact screen AABB proof against every moved child's face at both doses"}
    write(destination,result)
    return result


def write_stationary(panels, destination):
    case=read(panels)["cases"]["wind"]["conditions"]["still"]
    write(destination,{"fixture":{"triangle":case["skin_face"],"vertices":case["skin_face_vertices"],
        "front":case["plate_world"],"name":"QA · 040 stationary-skin plate","axis":0,
        "native_center":case["skin_material_center_world"]},
        "proof":case["proof"],"light_proof":case["light_proof"],"fixed":pin(panels)})


def material_panel_distances(fixture, proof, plate):
    """Compute the distance from the panel to one unchanged material point."""
    camera=Projector(fixture["registered_ray"]["direction_world"])
    corners = [exact(p) for p in plate]
    footprint = [camera.project(p) for p in corners]
    result=[]
    for value in proof["native_skin_material_points_world"]:
        point=tuple(Fraction(v) for v in value["rational"])
        for indices in ((0,1,2),(0,2,3)):
            w=bary([footprint[i] for i in indices],camera.project(point))
            if min(w)>=0:
                intersect=affine([corners[i] for i in indices],w)
                result.append(camera.meters_forward(intersect,point,fixture["units_m"])*1000)
                break
        else:
            raise AssertionError("Same material point left the locked projected panel")
    return result


def actual_baseline(panels, baseline, destination):
    cases=read(panels)["cases"]
    outcomes={}
    for family in ("wind","face"):
        path=Path(baseline)/(family+"_front_subtle")
        case=cases[family]["conditions"]["front"]
        trial=path/"NATIVE_TRIAL.npz"
        before=path/"NATIVE_BEFORE.npz"
        cold=path/"cold_scene/NATIVE.npz"
        before_rays, after_rays=map(read,(path/"FIRST_LAYER_BEFORE.json",path/"FIRST_LAYER_AFTER.json"))
        witness=before_rays["plate_world"]
        cold_meta=read(path/"cold_scene/NATIVE.json")
        skin=before_rays["source_object"]
        name=before_rays["plate_name"]
        for endpoint in (before_rays,after_rays):
            assert endpoint["plate_world"]==witness and endpoint["plate_name"]==name
            assert endpoint["rays"]["anchor"]["hit_owner"]==skin
            assert endpoint["rays"]["panel_midpoint"]["hit_owner"]==name
            assert endpoint["target"]["native_row"]==case["skin_face"]
            assert endpoint["target"]["vertex_ids"]==case["skin_face_vertices"]
            assert endpoint["frame"]==case["frame"]
            assert all(data["hit_owner"]!=name for key,data in endpoint["rays"].items()
                       if key.startswith("native_corner_"))
        assert cold_meta["frame"]==case["frame"] and cold_meta["registered_triangle"]==case["registered_face"]
        assert cold_meta["status"]=="captured" and not cold_meta["uncaptured_surface_reasons"]
        panel_rows=[k for k,v in cold_meta["occluder_arrays"].items() if v["source"]==name]
        assert len(panel_rows)==1 and cold_meta["occluder_arrays"][panel_rows[0]]["triangle_count"]==2
        with np.load(cold,allow_pickle=False) as saved, np.load(trial,allow_pickle=False) as active, np.load(
                before,allow_pickle=False) as original:
            assert np.array_equal(saved["world"],active["world"])
            assert np.array_equal(saved["triangles"],active["triangles"])
            assert np.array_equal(saved["local"],active["local"])
            cold_plate=saved[panel_rows[0]+"__world"].tolist()
            assert cold_plate==witness
            moved=np.flatnonzero(np.any(original["world"]!=saved["world"],axis=1)).tolist()
        registration=read(path/"LIVE_PROFILE_039.json")["local_refine"]["registration"]
        hard=set().union(*registration["hard_regions"].values())
        assert not hard.intersection(moved) and set(moved)<=set(registration["transition_vertices"])
        active_proof=certify(case,before,trial,witness)
        cold_proof=certify(case,before,cold,cold_plate)
        for proof in (active_proof,cold_proof):
            proof["same_material_point_behind_panel_mm_before_after"]=material_panel_distances(case,proof,witness)
        review=read(path/"ORDINARY_REVIEW.json")["body"]
        submit=read(path/"ACTUAL_DIRECT_COMMIT.json")["body"]
        connector=read(path/"INDEPENDENT_REOPEN.json")["result"]
        reopened=read(path/"cold_scene/NATIVE_REOPEN.json")
        assert review["checks"]["status"]=="pass" and submit["status"]=="saved"
        assert submit["preview_ref"]==review["preview_ref"] and connector["verified"] is True
        assert pin(Path(submit["path"]))["sha256"]==submit["saved_sha256"]
        assert reopened["key_exercise"]["restored_geometry_exact"] and reopened["pid"]==cold_meta["pid"]
        outcomes[family]={"status":"actual_ordinary_save_with_confirmed_occluded_moving_face",
            "actual_trial":active_proof,"cold_reopen":cold_proof,
            "same_local_and_world_vertices":True,"hard_and_outside_positions_exact":True,
            "shape_key_restores_reopened_geometry":True,
            "official_native_rays":[pin(path/f"FIRST_LAYER_{phase}.json") for phase in ("BEFORE","AFTER")],
            "trial_review":pin(path/"ORDINARY_REVIEW.json"),"actual_save":pin(path/"ACTUAL_DIRECT_COMMIT.json"),
            "delivery":pin(submit["path"]),"reopened_native":pin(path/"cold_scene/NATIVE.json"),
            "independent_connector_reopen":pin(path/"INDEPENDENT_REOPEN.json")}
    write(destination,{"status":"pass","frozen_fixture":pin(panels),"actual_front_pair":outcomes})

def open_overlap(leaf, destination):
    """Audit the discovered native overlap using independent edge intersections."""
    leaf = Path(leaf)
    ray = read(leaf / "LIVE_PROFILE_039.json")["local_refine"]["registration"]["visibility_ray"]
    camera = Projector(ray["direction_world"])
    target, cover = 49991, 49994
    paths = [leaf / f"NATIVE_{tag}.npz" for tag in ("BEFORE", "TRIAL")]
    states = []
    for path in paths:
        with np.load(path, allow_pickle=False) as native:
            states.append((native["world"], native["triangles"]))
    assert np.array_equal(states[0][1], states[1][1])
    corner_ids = [states[0][1][i].tolist() for i in (target, cover)]
    assert not set(corner_ids[0]) & set(corner_ids[1])

    shared_weights = None
    phases, same_material, material_depth = [], [], []
    for xyz, topology in states:
        surface = SkinEndpoint(xyz, topology, camera)
        t, c = [[surface.screen[v] for v in ids] for ids in corner_ids]
        # For this fixed pair the intersection is a triangle. Enumerate its
        # corners from triangle vertices and independent edge equations.
        retained = []
        for a,b in ((t,c),(c,t)):
            retained.extend(p for p in a if min(bary(b,p)) >= 0)
        for start,end in zip(t,t[1:] + t[:1],strict=True):
            for first,last in zip(c,c[1:] + c[:1],strict=True):
                sign0,sign1 = cross(first,last,start),cross(first,last,end)
                if sign0 == sign1:
                    continue
                u = sign0 / (sign0-sign1)
                if 0 <= u <= 1:
                    p = affine((start,end),(1-u,u))
                    if min(bary(c,p)) >= 0:
                        retained.append(p)
        corners = sorted(set(retained))
        assert len(corners) == 3 and all(min(bary(t,p))>=0 and min(bary(c,p))>=0 for p in corners)

        def intersect(point, tri, row):
            return affine(surface.triangle(row),bary(tri,point))

        def gap(point):
            a,b = intersect(point,t,target),intersect(point,c,cover)
            return (a[camera.axis]-b[camera.axis])/camera.step

        closer, = [v for v in corners if gap(v)>0]
        f = gap(closer)
        zero = []
        for farther in (v for v in corners if gap(v)<0):
            g = gap(farther)
            crossing = affine((closer,farther),(-g/(f-g),f/(f-g)))
            assert not gap(crossing)
            zero.append(crossing)
        assert len(zero)==2
        inside = affine((closer,*zero),(Fraction(1,3),)*3)
        w = bary(t,inside)
        assert min(w)>0 and min(bary(c,inside))>0
        a,b = intersect(inside,t,target),intersect(inside,c,cover)
        origin = camera.matching_ray_origin(ray["origin_world"],a)
        assert surface.front(inside)[0]==cover
        assert 0 < camera.meters_forward(origin,b,1) < camera.meters_forward(origin,a,1) < ray["max_distance_world"]

        if shared_weights is None:
            shared_weights=w
        material = affine(surface.triangle(target),shared_weights)
        assert surface.front(camera.project(material))[0]==cover
        first = intersect(camera.project(material),c,cover)
        same_material.append(material)
        material_depth.append(camera.meters_forward(first,material,1)*1000)
        phases.append({"intersection_vertices":[_point(p) for p in corners],
                       "positive_depth_polygon":[_point(v) for v in (closer,*zero)],
                       "positive_projected_area_mm2":float(abs(cross(closer,*zero))/2)*1e6,
                       "ray_origin_world":_point(origin),"material_target_world":_point(a),
                       "near_surface_world":_point(b),"covers_face":cover,"moves_face":target,
                       "unique_first_skin":True,"weights_target":_point(w),
                       "weights_cover":_point(bary(c,inside)),
                       "distance_near_to_target_mm":camera.meters_forward(b,a,1)*1000})
    motion = -camera.meters_forward(*same_material,1)*1000
    assert motion>0 and all(gap>0 for gap in material_depth)
    cold = leaf/"cold_scene/NATIVE.npz"
    with np.load(cold,allow_pickle=False) as saved:
        assert np.array_equal(saved["world"],states[1][0])
        materials = saved["material_slots"][[target,cover]].tolist()
    reopened = read(leaf/"cold_scene/NATIVE.json")
    assert not reopened["occluder_arrays"] and not reopened["uncaptured_surface_reasons"]
    write(destination,{"status":"independently_confirmed_native_self_occlusion",
                       "actual_A_before_and_trial":[pin(p) for p in paths],
                       "independent_reopened_mesh":pin(cold),"source_face_and_cover":[target,cover],
                       "disjoint_native_vertex_ids":corner_ids,"native_material_slots":materials,
                       "registered_ray":ray,"endpoints":phases,
                       "fixed_material":{"before_weights":_point(shared_weights),
                           "world_before_after":[_point(v) for v in same_material],
                           "outward_motion_mm":motion,
                           "further_than_first_skin_by_mm_before_after":material_depth},
                       "scope":"one pose, finite parallel registered view, strictly positive projected area and depth"})

def actual_controls(panels, frozen, candidates, destination):
    """Verify delivered controls from their original and independent Blender arrays."""
    cases=read(panels)["cases"]
    spec=read(frozen)["registered_fixture"]
    outcome={}
    for leaf in map(Path,candidates):
        family, mode, dose=leaf.name.split("_")
        condition="clear" if mode=="open" else mode
        selected=dict(cases[family]["conditions"][condition])
        if mode=="behind":
            parent=spec[family]
            selected["plate_world"]=_single_precision([
                [parent["native_center"]-.004 if i==parent["axis"] else x
                 for i,x in enumerate(vertex)] for vertex in parent["front"]])
        record=read(leaf/"CASE.json")
        assert record["status"]=="pass" and record["ordinary_commit_status"]=="saved"
        assert not record["motion"]["protection_broken"]
        host0,host1=map(read,(leaf/"FIRST_LAYER_BEFORE.json",leaf/"FIRST_LAYER_AFTER.json"))
        plate=host0["plate_world"]
        assert plate==host1["plate_world"] and host0["frame"]==host1["frame"]==selected["frame"]
        assert (plate is None)==(mode=="open")
        native0,native1=leaf/"NATIVE_BEFORE.npz",leaf/"NATIVE_TRIAL.npz"
        cold=leaf/"cold_scene/NATIVE.npz"
        readback=read(leaf/"cold_scene/NATIVE.json")
        assert not readback["uncaptured_surface_reasons"]
        with np.load(native1,allow_pickle=False) as trial, np.load(cold,allow_pickle=False) as reopened:
            assert all(np.array_equal(trial[key],reopened[key]) for key in ("world","local","matrix","triangles"))
            if mode=="open":
                primitive=None
                assert not readback["occluder_arrays"]
            else:
                raw,=[k for k,v in readback["occluder_arrays"].items() if v["source"]==host0["plate_name"]]
                primitive=reopened[raw+"__world"].tolist()
                assert primitive==plate
        if mode=="behind":
            for end in (host0,host1):
                hit=end["rays"]["panel_midpoint"]
                assert hit["hit_owner"]==end["source_object"] and hit["hit_native_polygon"]==end["target"]["polygon"]
        if mode=="still":
            for end in (host0,host1):
                assert end["target"]["native_row"]==selected["skin_face"]
                assert end["rays"]["panel_midpoint"]["hit_owner"]==end["plate_name"]
        trial_evidence=certify(selected,native0,native1,plate)
        cold_evidence=certify(selected,native0,cold,primitive)
        for evidence in (trial_evidence,cold_evidence):
            if plate is not None:
                evidence["same_material_point_behind_panel_mm_before_after"] = material_panel_distances(
                    selected,evidence,plate)
        outcome[leaf.name]={"status":"pass","family":family,"condition":condition,"strength":dose,
                          "first_layer_endpoints":[pin(leaf/f"FIRST_LAYER_{x}.json") for x in ("BEFORE","AFTER")],
                          "actual_trial":trial_evidence,"independent_reopen":cold_evidence,
                          "exact_geometry_readback":True,
                          "cold_object_proof":pin(leaf/"cold_scene/NATIVE.json")}
    write(destination,{"status":"pass","frozen_fixture":pin(frozen),"cases":outcome})

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_subparsers(dest="command",required=True)
    prepare=actions.add_parser("freeze")
    prepare.add_argument("destination",type=Path)
    prepare.add_argument("--still",type=Path)
    baseline=actions.add_parser("actual-baseline")
    for name in ("panels","baseline","destination"):
        baseline.add_argument(name,type=Path)
    native=actions.add_parser("open-overlap")
    native.add_argument("leaf",type=Path)
    native.add_argument("destination",type=Path)
    controls=actions.add_parser("actual-controls")
    for key in ("panels","frozen","destination"):
        controls.add_argument(key,type=Path)
    controls.add_argument("cases",type=Path,nargs="+")
    witness=actions.add_parser("certify")
    witness.add_argument("intake",type=Path)
    witness.add_argument("family",choices=("wind","face"))
    witness.add_argument("condition",choices=("front","behind","clear","still"))
    witness.add_argument("before",type=Path)
    witness.add_argument("after",type=Path)
    witness.add_argument("destination",type=Path)
    witness.add_argument("--plate",type=Path,help="Optional exact native plate vertices JSON or fixture ray witness.")
    opts=parser.parse_args()
    if opts.command=="freeze":
        freeze(opts.destination)
        if opts.still:
            write_stationary(opts.destination,opts.still)
        return
    if opts.command=='actual-baseline':
        actual_baseline(opts.panels,opts.baseline,opts.destination)
        return
    if opts.command=="open-overlap":
        open_overlap(opts.leaf,opts.destination)
        return
    if opts.command=="actual-controls":
        actual_controls(opts.panels,opts.frozen,opts.cases,opts.destination)
        return
    plate=read(opts.plate) if opts.plate else None
    if isinstance(plate,dict):
        plate=plate["plate_world"] if "plate_world" in plate else plate["foreground_mesh"]["world_vertices"]
    prepared=read(opts.intake)["cases"][opts.family]["conditions"][opts.condition]
    write(opts.destination,certify(prepared,opts.before,opts.after,plate))


if __name__=="__main__":
    main()
