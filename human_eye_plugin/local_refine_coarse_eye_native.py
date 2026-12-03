"""Read-only coarse eye-band rays from the actual evaluated Blender scene."""
from collections import Counter, defaultdict
from time import perf_counter_ns
from uuid import uuid4

import bpy
from mathutils import Vector
import numpy as np

from . import local_refine_native as native
from . import local_refine_visual as visual


RAY_EPSILON_MM = .008
GRID_ACROSS_EYE = 64
FAR = 25.


def columns(items, name, width, dtype):
    return native.coordinates(items, name, width, dtype)


class Camera:
    def __init__(self, data):
        matrix = np.asarray(data["world_camera"], dtype=np.float64)
        self.position = matrix[:3,3]
        self.right, self.up, self.back = matrix[:3,:3].T
        self.direction = Vector(-self.back)
        self.size = data["full_resolution"][0]
        self.scale = float(data["scale"])
        self.world_per_pixel = self.scale/self.size

    def pixels(self, point):
        local = np.asarray(point)-self.position
        return np.stack((local @ self.right/self.world_per_pixel + self.size/2,
                         self.size/2 - local @ self.up/self.world_per_pixel), axis=-1)

    def origin(self, xy):
        x, y = (np.asarray(xy) - self.size/2) * self.world_per_pixel
        return self.position + x*self.right - y*self.up

    def ray(self, scene, graph, xy):
        return scene.ray_cast(graph, Vector(self.origin(xy)), self.direction, distance=FAR)

    def pose(self, anchor, scale=None):
        return {"target": np.asarray(anchor).tolist(), "position": self.position.tolist(),
                "back": self.back.tolist(), "up": self.up.tolist(),
                "scale": self.scale if scale is None else float(scale), "crop": None}


def eye_band(points, size):
    first, second = np.asarray(points, dtype=np.float64)
    width = abs(second[0] - first[0])
    left = max(0., min(first[0],second[0]) - .1*width)
    right = min(size, max(first[0],second[0]) + .1*width)
    top = max(0., min(first[1],second[1]) - .035*width)
    bottom = min(size, max(first[1],second[1]) + .42*width)
    return (left,top,right,bottom), width, .5*(first[1]+second[1]) + .08*width


def _cells(box, width):
    left,top,right,bottom = box
    pitch = width/GRID_ACROSS_EYE
    x_count = int(np.ceil((right - left)/pitch))
    y_count = int(np.ceil((bottom - top)/pitch))
    xs = np.minimum(left + pitch*np.arange(x_count+1),right)
    ys = np.minimum(top + pitch*np.arange(y_count+1),bottom)
    for i,(a,b) in enumerate(zip(xs[:-1],xs[1:],strict=True)):
        for c,d in zip(ys[:-1],ys[1:],strict=True):
            if b > a and d > c:
                yield (float((a+b)/2),float((c+d)/2)),float((b-a)*(d-c)),i


def _subject(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    mesh.calc_loop_triangles()
    if (len(mesh.vertices) > 160_000 or len(mesh.loop_triangles) > 360_000 or len(mesh.loops) > 720_000):
        raise ValueError("coarse_eye_source_mesh_budget_exceeded")
    positions = columns(mesh.vertices,"co",3,np.float32)
    matrix = np.asarray(evaluated.matrix_world,dtype=np.float64)
    if not np.isfinite(matrix).all() or abs(np.linalg.det(matrix[:3,:3])) <= 1e-10:
        raise ValueError("coarse_eye_source_transform_unverified")
    triangles = columns(mesh.loop_triangles,"vertices",3,np.int32)
    loops = columns(mesh.loop_triangles,"loops",3,np.int32)
    polygons = columns(mesh.loop_triangles,"polygon_index",1,np.int32)
    material = columns(mesh.polygons,"material_index",1,np.int32)
    world = positions @ matrix[:3,:3].T + matrix[:3,3]
    normals = columns(mesh.corner_normals,"vector",3,np.float32) @ np.linalg.inv(matrix[:3,:3])
    n = np.linalg.norm(normals,axis=1)
    normals /= np.maximum(n,1e-12)[:,None]
    return {"world": world, "triangles": triangles, "polygons": polygons, "loops": loops,
            "slots": material[polygons], "normals": normals[loops],
            "geometry": native.arrays_digest(positions,triangles,loops,polygons,matrix),
            "subject_state": native.arrays_digest(positions,triangles,loops,polygons,matrix,normals,material)}


def _triangle(point, indices, mesh, numbers):
    for row in indices:
        a,b,c = mesh["world"][mesh["triangles"][row]]
        u,v,w = b-a,c-a,point-a
        uu,uv,vv = u @ u,u @ v,v @ v
        denom = uu*vv-uv*uv
        if denom <= (numbers*1e-5)**4:
            continue
        wb,wc = (vv*(w @ u)-uv*(w @ v))/denom,(uu*(w @ v)-uv*(w @ u))/denom
        wa = 1.-wb-wc
        if min(wa,wb,wc) >= -1e-5 and np.linalg.norm(wa*a+wb*b+wc*c-point) <= numbers:
            return int(row), (float(wa),float(wb),float(wc))
    return None


def _other_view(obj, scene, graph, camera, sample, mat_owner, eps):
    px = camera.pixels(sample)
    if not np.all((px >= 0) & (px < camera.size)):
        return False, "outside_registered_oblique_frame", px.tolist()
    hit, location, normal, polygon, owner, _ = camera.ray(scene, graph, px)
    if not hit or owner.original != obj:
        return False, "oblique_first_surface_differs", px.tolist()
    if polygon != mat_owner or np.linalg.norm(np.asarray(location)-sample) > eps:
        return False, "oblique_first_native_face_differs", px.tolist()
    if np.asarray(normal) @ camera.back <= .15:
        return False, "oblique_grazing_or_backfacing", px.tolist()
    return True,"same_native_skin_point",px.tolist()


def capture(obj, config, *, guard=lambda:None):
    """Return one shared features input and capture custody for both budget arms."""
    began = perf_counter_ns()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    units = float(scene.unit_settings.scale_length)
    if [scene.frame_current, scene.frame_subframe] != config["frame"] or units != config["units_m"]:
        raise ValueError("coarse_eye_frame_or_unit_changed")
    mesh = _subject(obj)
    front, oblique = (Camera(config["cameras"][key]) for key in ("front","oblique"))
    eps = RAY_EPSILON_MM/(1000*units)
    polys = defaultdict(list)
    for idx, polygon in enumerate(mesh["polygons"]):
        polys[int(polygon)].append(idx)
    material, by_eye, samples, seeds = set(config["skin_material_slots"]), {}, [], []
    for side, points in config["eyes"].items():
        points_grouped, area_by_class = defaultdict(list), Counter()
        box, width, lid = eye_band(points, front.size)
        for pixel, area, column in _cells(box,width):
            if column % 4 == 0:
                guard()
            hit, at, normal, polygon, owner, _ = front.ray(scene,graph,pixel)
            index, bary = None,None
            if not hit:
                kind = "front_no_surface"
            elif owner.original != obj:
                kind = "front_other_object"
            elif np.asarray(normal) @ front.back <= .15:
                kind = "front_grazing_or_backfacing"
            elif polygon not in polys or int(mesh["slots"][polys[polygon][0]]) not in material:
                kind = "front_different_material_or_layer"
            else:
                point = np.asarray(at,dtype=np.float64)
                identified = _triangle(point,polys[polygon],mesh,eps)
                if identified is None:
                    kind = "front_native_triangle_unverified"
                else:
                    kind = "skin"
                    index,bary = identified
                    points_grouped[index].append((pixel,area,point,bary))
            area_by_class[kind] += area
            samples.append({"xy": pixel, "side": side, "area_px2": area, "state": kind, "native_triangle": index,
                            "native_polygon": int(polygon) if hit else None,
                            "material_slot": int(mesh["slots"][polys[polygon][0]]) if hit and owner.original == obj and polygon in polys else None})
        oblique_unknown, paired = Counter(),0.
        for row, observed in points_grouped.items():
            center = mesh["world"][mesh["triangles"][row]].mean(axis=0)
            pixel, _, sample, bary = min(observed,key=lambda probe:float(np.linalg.norm(probe[2]-center)))
            polygon = int(mesh["polygons"][row])
            visible, note, other = _other_view(obj,scene,graph,oblique,sample,polygon,eps)
            area = sum(value[1] for value in observed)
            if visible:
                paired += area
            else:
                oblique_unknown[note] += area
            seeds.append({"row": row,"side": side,"front_visible": True,"oblique_visible": visible,"area_px2": area,
                          "projected_face_fraction": None,"eye_width_mm": width*front.world_per_pixel*units*1000,
                          "protected": bool(pixel[1] <= lid),"first_hit_px": list(pixel),"oblique_xy": other,
                          "hit_world_mm": (sample*units*1000).tolist(),"barycentric": list(bary),
                          "source_polygon": polygon,"source_corners": mesh["triangles"][row].tolist(),
                          "sample_count": len(observed),"second_view_reason": note,"coverage": note})
        by_eye[side] = {"front_extent_px": list(box),"front_area_by_first_hit_px2": dict(area_by_class),
                        "front_visible_skin_px2": area_by_class["skin"],"paired_skin_px2": paired,
                        "oblique_unknown_px2": dict(oblique_unknown),"front_skin_triangles": len(points_grouped)}
    guard()
    return {"rank_input": {"points_world_mm": mesh["world"]*units*1000,"triangles": mesh["triangles"],
                           "triangle_corner_normals_world": mesh["normals"],"material_index": mesh["slots"],
                           "screen_xy": front.pixels(mesh["world"]),"seeds": seeds},
            "coverage": by_eye,"samples": samples,"source_geometry_sha256": mesh["geometry"],
            "source_state_sha256": mesh["subject_state"],"capture_ns": perf_counter_ns()-began}


def _cause_summary(patch):
    """Interpret measurements as support to investigate, leaving absolute diagnosis open."""
    row = patch.get("evidence", {})
    # Different mechanisms can create either signal on healthy skin.
    return {"evidence": row, "decision": "read_only_review",
            "lighting_material_and_true_dent": "require_same_locus_factor_or_healthy_comparison",
            "geometry_edit_authorized": False, "shading_edit_authorized": False}


def _read_action(spec, subject, triangle):
    return {"tool":"human_eye_scene_observe","arguments":{
        "session_id":spec["session_id"],"include_image":False,"response_detail":"full",
        "query":{"mode":"source_region","region":{"object":{"name":subject},"source_triangle_indices":[int(triangle)]},
                 "reference":{"name":subject},"requested_facts":["surface_proximity"]}}}


def _target_context(config, selected, obj):
    """Two same-layer rings and leave-one-sector-out estimates at one visible centre."""
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    front, oblique = (Camera(config["cameras"][key]) for key in ("front","oblique"))
    units = config["units_m"]
    point = np.array(selected["hit_world_mm"], dtype=np.float64)/(units*1000)
    initial = np.asarray(selected["first_hit_px"])
    side_box, eye_width, _ = eye_band(config["eyes"][selected["side"]],front.size)
    material_slot = int(selected["material_slot"])
    estimates, support, residuals = [],[],[]
    for radius in (.14,.2):
        admitted, heights = [],[]
        want = radius*eye_width
        for step in range(12):
            angle = step*np.pi/6
            a,b = np.cos(angle),np.sin(angle)
            xy = initial + np.array([a,b])*want
            if not (side_box[0] <= xy[0] <= side_box[2] and side_box[1] <= xy[1] <= side_box[3]):
                continue
            hit, at, normal, polygon, owner, _ = front.ray(scene,graph,xy)
            if (not hit or owner.original != obj or not 0 <= polygon < len(obj.data.polygons)
                    or obj.data.polygons[polygon].material_index != material_slot
                    or np.asarray(normal) @ front.back < .25):
                continue
            sky = _other_view(obj,scene,graph,oblique,np.asarray(at),int(polygon),RAY_EPSILON_MM/(units*1000))
            if not sky[0]:
                continue
            admitted.append((a,b,step//3))
            heights.append(float((np.asarray(at)-point) @ front.back * units * 1000))
        support.append({"radius_mm": want*front.world_per_pixel*units*1000, "visible_same_layer_samples": len(admitted),
                        "planned_samples": 12, "angular_sectors": len({group for _,_,group in admitted})})
        if len(admitted) < 10 or len({group for _,_,group in admitted}) < 4:
            continue
        a,b,sector = np.asarray(admitted,dtype=float).T
        # A single ring constrains an affine plane, not quadratic radial curvature.
        features = np.column_stack((np.ones(len(a)),a,b))
        h = np.asarray(heights)
        for held in (None,0,1,2,3):
            keep = (np.ones(len(a),dtype=bool) if held is None else sector != held)
            if np.linalg.cond(features[keep]) > 8.:
                continue
            solved = np.linalg.lstsq(features[keep],h[keep],rcond=None)[0]
            estimates.append(float(solved[0]))
            if held is not None:
                residuals.extend(np.abs(features[~keep] @ solved - h[~keep]).tolist())
    if len(estimates) != 10 or not residuals:
        return {"status":"unknown","two_same_skin_ring_samples":support,"target_geometry_authorized":False,
                "reason":"complete_same_layer_boundary_or_direction_unverified"}
    envelope = max(max(residuals),RAY_EPSILON_MM)
    return {"status":"conditional_boundary_fit", "two_same_skin_ring_samples":support,
            "centre_outward_difference_interval_mm":[min(estimates)-envelope,max(estimates)+envelope],
            "maximum_held_sector_error_mm":envelope,"target_geometry_authorized":False,
            "reference":"same-side visible skin plane models only; central curvature is not uniquely constrained"}


def _frames(spec, obj, config, chosen, key):
    start = perf_counter_ns()
    front, oblique = (Camera(config["cameras"][role]) for role in ("front","oblique"))
    units = config["units_m"]
    target = np.asarray(obj.matrix_world @ Vector(tuple(sum(values) / 8. for values in zip(*obj.bound_box,strict=True))))
    normal_oblique = oblique.pose(target)
    if chosen is not None:
        area = np.array(chosen["hit_world_mm"])/(units*1000)
        width = chosen["eye_width_mm"]/(units*1000)
        # The detail keeps the same fixed oblique direction and current source/lighting.
        area_xy = oblique.pixels(area)
        camera_position = oblique.origin(area_xy)
        normal_oblique = oblique.pose(area, min(oblique.scale,max(width*.58,.002)))
        normal_oblique["position"] = camera_position.tolist()
    recipe = {"size":front.size,"views":{"portrait":front.pose(target),"front":front.pose(target),
                "target_angle":normal_oblique},"coarse_current_scene":True}
    scene = bpy.context.scene
    native_mesh = native.mesh_read(obj)
    geometry = native_mesh.geometry()
    _, appearance, _ = visual.context(scene,obj,geometry)
    folder = visual._visual_root(spec["output_root"])
    slot = folder / ("coarse-" + uuid4().hex)
    slot.mkdir()
    frames, worker = visual._owned_snapshot(recipe,scene,obj,geometry,appearance,slot,
                                           ("portrait","target_angle"),spec["deadline_ns"])
    return [{**value,"observation_sha256":key,"view":role,"role":role,"original_crop":chosen is not None and role=="target_angle"}
            for role,value in frames.items()], {"render_wall_ns":perf_counter_ns()-start,"worker":worker}


def _appearance(scene, obj, geometry):
    """Bind the photo request to the observed material, light and display state."""
    _, surface, _ = visual.context(scene,obj,geometry)
    lights = [(lamp.name_full, visual._properties(lamp.data), visual._node_tree(lamp.data.node_tree))
              for lamp in sorted(scene.objects,key=lambda item:item.name_full)
              if lamp.type == "LIGHT" and not lamp.hide_render]
    world = scene.world
    world_inputs = None if world is None else [visual._properties(world),visual._node_tree(world.node_tree)]
    return visual._stamp([surface,lights,world_inputs,visual._properties(scene.view_settings)])


def dispatch(spec, host=None):
    if spec["op"] == "plan_expression_geometry":
        from .local_refine_expression_native import plan
        return plan(spec)
    if spec["op"] == "diagnose_visible_seam":
        from .local_refine_visible_seam_native import dispatch as seam_dispatch
        return seam_dispatch(spec)
    from .local_refine_coarse_eye_rank import prepare_eye, rank_prepared

    native.guard_deadline(spec)
    original, _ = native.isolated_file(spec)
    source_hash = native.file_hash(original)
    native.require(source_hash == spec["expected_input_sha256"], "coarse_eye_armed_source_file_changed")
    config = spec["coarse_eye"]
    scene = bpy.context.scene
    obj = scene.objects.get(config["object_name"])
    native.require(obj is not None and obj.type == "MESH" and obj.visible_get(), "coarse_eye_subject_unavailable")
    started = perf_counter_ns()
    acquired = capture(obj,config,guard=lambda:native.guard_deadline(spec))
    prepared = prepare_eye(acquired["rank_input"])
    result = rank_prepared(prepared,config.get("weights") if config["arm"] == "learned" else None)
    selected = result["candidates"]
    geometry = acquired["source_state_sha256"]
    try:
        appearance = _appearance(scene,obj,geometry)
    except ValueError:
        appearance = None
    signature = native.fingerprint([source_hash,geometry,config,acquired["coverage"],selected,appearance,
                                    native.frame_identity(scene),native.scene_manifest(scene)])
    ref = "coarse-eye:" + signature
    native.require(spec.get("observation_ref",ref) == ref,"coarse_eye_observation_expired_rescan")
    for index, patch in enumerate(selected,1):
        patch.update(index=index, decision_evidence=_cause_summary(patch),
                     next_read=_read_action(spec,obj.name,patch["source_triangle"]),
                     close_view={"op":"diagnose_coarse_eye","session_id":spec["session_id"],"pictures":"detail",
                                 "observation_ref":ref,"candidate_index":index})
    evaluated = _target_context(config,selected[0],obj) if selected else {"status":"unknown","reason":"no_qualified_visible_candidate"}
    public = {"status":"examined","observation_ref":ref,"armed_source_file_sha256":source_hash,"writes":0,
              "arm": config["arm"],"source_object":obj.name,"frame":config["frame"],"source_geometry_sha256":acquired["source_geometry_sha256"],
              "coverage":acquired["coverage"],"candidates":selected,"area_budget":result["area_budget"],
              "coverage_measure":"projected front sample cells; oblique evidence verifies a representative point per native triangle",
              "boundary_shape_evidence":evaluated,"capture_ns":acquired["capture_ns"],
              "overview": ({"op":"diagnose_coarse_eye","session_id":spec["session_id"],"pictures":"overview"}
                           if appearance is not None else None),
              "current_photo_state": "bound" if appearance is not None else "unverified_render_inputs",
              "current_cause_limitation":"Static geometry and resolved normal differences prioritize a closer look, with lighting/material and multiple causes still possible.",
              "work_ns":perf_counter_ns()-started}
    if spec.get("pictures","none") != "none":
        native.require(appearance is not None,"coarse_eye_current_photo_inputs_unverified")
        index = spec.get("candidate_index")
        native.require(index is None or index <= len(selected),"coarse_eye_current_candidate_not_available")
        public["_coarse_eye_images"],public["image_work"] = _frames(spec,obj,config,selected[index-1] if index else None,signature)
    native.guard_deadline(spec)
    native.require(native.file_hash(original) == source_hash,"coarse_eye_armed_source_file_changed")
    return public
