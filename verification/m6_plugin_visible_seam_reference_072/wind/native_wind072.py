"""Measure source-side material and two diagnostic triangulations at the actual camera."""
from collections import defaultdict
from contextlib import contextmanager
import importlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import bpy
from mathutils import Vector
import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_coarse_eye_cause_071"/"wind"))
from native_wind071 import array, block_rays, factor_field, pin, put, raw_normals, scene_state


def load(path):
    if isinstance(path,dict):
        assert pin(path["path"]) == path
        path = path["path"]
    return json.loads(Path(path).read_bytes())


def unit(vec):
    return vec / np.linalg.norm(vec)


def lamp_state(scene):
    return {lamp.name_full:{"position":list(lamp.location),"rotation":list(lamp.rotation_euler),
                            "type":lamp.data.type,"colour":list(lamp.data.color),"energy":float(lamp.data.energy),
                            "size":getattr(lamp.data,"size",None),"shape":getattr(lamp.data,"shape",None)}
            for lamp in scene.objects if lamp.type=="LIGHT"}


def angle(a,b):
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b))))


def polygon_triangles(mesh):
    mesh.calc_loop_triangles()
    groups = defaultdict(list)
    for tri in mesh.loop_triangles:
        groups[tri.polygon_index].append((int(tri.index),tuple(tri.vertices),tuple(tri.loops)))
    return groups


def cyclic(a,b):
    return any(tuple(a) == tuple(b[i:]+b[:i]) for i in range(len(b)))


def read_history(mesh,plan,polygon_tris):
    history = load(plan["project_history"])
    reverse = {int(b):int(a) for a,b in history["mirrored_vertices"].items()}
    kept = {int(old):new for new,old in enumerate(history["kept_original_faces"])}
    pairs = {len(kept)+i:kept[old] for i,old in enumerate(history["mirrored_source_faces"])}
    for target,source in pairs.items():
        assert cyclic([reverse[row] for row in mesh.polygons[target].vertices],list(mesh.polygons[source].vertices)[::-1])
    records = {}
    primary_uv = mesh.uv_layers[0].uv
    for target in plan["target_roles"]:
        source = pairs[target]
        tp,sp = mesh.polygons[target],mesh.polygons[source]
        assert len(tp.vertices)==len(sp.vertices)==4
        donor_to_target = {reverse[row]:row for row in tp.vertices}
        source_uv = {v:np.asarray(primary_uv[j].vector) for v,j in zip(sp.vertices,sp.loop_indices,strict=True)}
        target_uv = {v:np.asarray(primary_uv[j].vector) for v,j in zip(tp.vertices,tp.loop_indices,strict=True)}
        assert all(np.linalg.norm(target_uv[v]-source_uv[reverse[v]]) < plan["fixed_thresholds"]["uv_epsilon"]
                   for v in tp.vertices)
        original = [rows for _,rows,_ in polygon_tris[target]]
        changed = [tuple(donor_to_target[v] for v in corners[::-1]) for _,corners,_ in polygon_tris[source]]
        assert {tuple(sorted(row)) for row in original} != {tuple(sorted(row)) for row in changed}
        records[target] = {"target":target,"donor":source,"native_vertices":list(tp.vertices),
                           "donor_vertices":list(sp.vertices),"original":original,"alternate":changed}
    return pairs,records


@contextmanager
def native_reconstruction(obj,mode,records,scene):
    original = obj.data
    changed = mode in {"explicit_original","donor_a","donor_b"}
    if not changed:
        yield {"kind":"stock_evaluated_unchanged"},np.arange(len(original.polygons))
        return
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    vertices = array(evaluated.vertices,"co",3,np.float32)
    original_edges = array(evaluated.edges,"vertices",2,np.int32)
    edge_data = {tuple(sorted(row)):bool(evaluated.edges[i].use_edge_sharp) for i,row in enumerate(original_edges)}
    normals = array(evaluated.corner_normals,"vector",3,np.float32)
    cage,face_map,loop_map = [],[],[]
    replaced = {target:row["alternate" if mode==f"donor_{letter}" else "original"]
                for letter,(target,row) in zip(("a","b"),records.items(),strict=True)}
    for face in evaluated.polygons:
        corners = tuple(face.vertices)
        old_rows = dict(zip(corners,face.loop_indices,strict=True))
        for polygon in replaced.get(face.index,[corners]):
            cage.append(polygon)
            face_map.append(face.index)
            loop_map.extend(old_rows[v] for v in polygon)
    rebuilt = bpy.data.meshes.new("072 diagnostic surface")
    rebuilt.from_pydata(vertices.tolist(),[],cage)
    assert len(rebuilt.loops)==len(loop_map) and array(rebuilt.loops,"vertex_index",1,np.int32).tolist()==[v for row in cage for v in row]
    for mat in original.materials:
        rebuilt.materials.append(mat)
    smooth = array(evaluated.polygons,"use_smooth",1,np.bool_)[face_map]
    slots = array(evaluated.polygons,"material_index",1,np.int32)[face_map]
    rebuilt.polygons.foreach_set("use_smooth",smooth)
    rebuilt.polygons.foreach_set("material_index",slots)
    sharp = np.array([edge_data.get(tuple(sorted(edge.vertices)),False) for edge in rebuilt.edges],np.bool_)
    rebuilt.edges.foreach_set("use_edge_sharp",sharp)
    for uv in evaluated.uv_layers:
        dst = rebuilt.uv_layers.new(name=uv.name,do_init=False)
        expected = array(uv.uv,"vector",2,np.float32)[loop_map]
        dst.uv.foreach_set("vector",expected.ravel())
        assert np.array_equal(array(dst.uv,"vector",2,np.float32),expected)
        dst.active_render = uv.active_render
        if uv.active:
            rebuilt.uv_layers.active = dst
    for attrib in evaluated.color_attributes:
        dest = rebuilt.color_attributes.new(name=attrib.name,type=attrib.data_type,domain=attrib.domain)
        expected = array(attrib.data,"color",4,np.float32)
        if attrib.domain == "CORNER":
            expected = expected[loop_map]
        assert attrib.domain in {"POINT","CORNER"}
        dest.data.foreach_set("color",expected.ravel())
        assert np.array_equal(array(dest.data,"color",4,np.float32),expected)
    if evaluated.color_attributes.active_color is not None:
        rebuilt.color_attributes.active_color_name = evaluated.color_attributes.active_color_name
    rebuilt.update()
    rebuilt.normals_split_custom_set(normals[loop_map].tolist())
    rebuilt.update()
    obj.data = rebuilt
    scene.view_layers[0].update()
    try:
        actual = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        assert np.array_equal(array(actual.vertices,"co",3,np.float32),vertices)
        assert np.array_equal(array(actual.polygons,"material_index",1,np.int32),slots)
        assert np.array_equal(array(actual.polygons,"use_smooth",1,np.bool_),smooth)
        n = array(actual.corner_normals,"vector",3,np.float32).astype(np.float64)
        ref = normals[loop_map].astype(np.float64)
        eps = np.degrees(np.arctan2(np.linalg.norm(np.cross(ref,n),axis=1),np.sum(ref*n,axis=1)))
        face_map = np.asarray(face_map)
        affected = np.repeat(np.isin(face_map,list(records)),array(actual.polygons,"loop_total",1,np.int32))
        maxima = {name:float(np.max(eps[mask])) for name,mask in (("selected",affected),("elsewhere",~affected))}
        tri_map = polygon_triangles(actual)
        proof = {"kind":"local explicit native triangles on otherwise identical evaluated surface",
                  "max_authored_angle_error_deg":maxima,"changed_corners_gt_0p1_deg":int(np.count_nonzero(eps>.1)),
                  "uv_layers_and_vertex_colors_exact":True,"vertex_coordinates_exact":True,
                  "original_mesh_preserved_in_memory":True,"two_target_polygon_rows":{}}
        for original_id,wanted in replaced.items():
            new_faces = np.flatnonzero(face_map==original_id)
            got = [verts for row in new_faces for _,verts,_ in tri_map[row]]
            assert len(got)==2 and all(any(cyclic(list(a),list(b)) for b in got) for a in wanted)
            assert not any(cyclic(list(a)[::-1],list(b)) for a in wanted for b in got)
            proof["two_target_polygon_rows"][original_id] = {"new_polygons":new_faces.tolist(),"new_triangles":got}
        yield proof,face_map
    finally:
        obj.data = original
        scene.view_layers[0].update()
        bpy.data.meshes.remove(rebuilt)


def downstream_signature(mat,shader,visual):
    nodes,links = visual._node_tree(mat.node_tree)
    rows = [[name,kind,props,[socket for socket in inputs if not(name==shader.name and socket[0]=="Base Color")],
             outputs,picture,extras,tree] for name,kind,props,inputs,outputs,picture,extras,tree in nodes]
    wires = sorted(row for row in links if not(row[2]==shader.name and row[3]=="Base Color"))
    return visual._stamp([rows,wires])


def active_principled(mat):
    active, = [n for n in mat.node_tree.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output]
    surface, = list(active.inputs["Surface"].links)
    assert surface.from_node.type=="BSDF_PRINCIPLED"
    return surface.from_node


@contextmanager
def local_base_color(plan,mode,obj,scene,visual):
    if mode!="local_base_color":
        yield None
        return
    change = plan["base_color_change"]
    reg = load(plan["approved"])
    polygons = set()
    for box in change["front_windows"]:
        captures = block_rays(scene,reg["cameras"]["front"],obj,box,1.5,1000*reg["units_m"])
        polygons.update(int(value) for key in ("polygon","behind_polygon") for value in np.unique(captures[key]) if value>=0)
    mesh = obj.data
    backup = array(mesh.polygons,"material_index",1,np.int32)
    assigned = backup.copy()
    aliases,rows = [],[]
    for slot in change["active_sockets"]:
        affected = np.array(sorted(face for face in polygons if backup[face]==slot),dtype=int)
        assert len(affected)>0
        mat = mesh.materials[slot]
        old_shader = active_principled(mat)
        other = downstream_signature(mat,old_shader,visual)
        alias = mat.copy()
        mesh.materials.append(alias)
        aliases.append(alias)
        shader = active_principled(alias)
        base = shader.inputs["Base Color"]
        source_link, = list(base.links)
        name = [source_link.from_node.name,source_link.from_node.bl_idname,source_link.from_socket.identifier]
        alias.node_tree.links.remove(source_link)
        base.default_value = change["uniform_rgb_linear"]
        new = len(mesh.materials)-1
        assigned[affected] = new
        assert not base.is_linked and downstream_signature(alias,shader,visual)==other
        rows.append({"original_slot":slot,"alias_slot":new,"faces":affected.tolist(),"active_base_wire_removed":name,
                     "other_branches_digest":other,"base_color":list(base.default_value)})
    mesh.polygons.foreach_set("material_index",assigned)
    mesh.update()
    scene.view_layers[0].update()
    try:
        assert np.array_equal(array(mesh.polygons,"material_index",1,np.int32),assigned)
        yield rows
    finally:
        mesh.polygons.foreach_set("material_index",backup)
        for alias in reversed(aliases):
            mesh.materials.pop(index=len(mesh.materials)-1)
            bpy.data.materials.remove(alias)
        mesh.polygons.foreach_set("material_index",backup)
        mesh.update()
        scene.view_layers[0].update()


def projected(camera,world):
    mat = np.array(camera["world_camera"])
    size,_ = camera["full_resolution"]
    local = (world-mat[:3,3]) @ mat[:3,:2]
    return size*(.5 + local*np.array([1.,-1.])/camera["scale"])


def origins(camera,px):
    mat=np.array(camera["world_camera"])
    size,_ = camera["full_resolution"]
    right,up,back = mat[:3,:3].T
    x,y = camera["scale"]*(np.asarray(px)/size-.5)
    return mat[:3,3]+right*x-up*y,-unit(back)


def spot(scene,graph,obj,mesh,mapping,cam,xy,unit_mm):
    start, direction = origins(cam,xy)
    def cast(location,distance):
        hit,p,normal,idx,hit_obj,_ = scene.ray_cast(graph,Vector(location),Vector(direction),distance=distance)
        if not hit:
            return None
        subject = hit_obj.original==obj and idx>=0
        return {"object":hit_obj.original.name_full,"native_polygon":int(mapping[idx]) if subject else None,
                "mesh_polygon":int(idx) if subject else None,"slot":int(mesh.polygons[idx].material_index) if subject else None,
                "world":list(p),"normal":list(normal)}
    front=cast(start,8.)
    behind=cast(np.array(front["world"])+direction*.003/unit_mm,.008) if front else None
    gap = unit_mm*float(np.linalg.norm(np.array(front["world"])-behind["world"])) if behind else None
    return {"xy":np.asarray(xy).tolist(),"first":front,"second":behind,"gap_mm":gap}


def triangle_samples(groups,coords,uv,point=None,texel=None):
    found=[]
    for i,vertices,loops in groups:
        tri = coords[list(vertices)] if texel is None else uv[list(loops)]
        a,b,c = tri
        rhs = point if texel is None else texel
        weights, *_ = np.linalg.lstsq(np.column_stack((b-a,c-a)),rhs-a,rcond=None)
        bary = np.r_[1.-weights.sum(),weights]
        if bary.min()>=-1e-7 and np.linalg.norm(bary@tri-rhs) < (2e-6 if texel is None else 1e-7):
            found.append((i,vertices,loops,bary))
    return found


def witnesses(plan,reg,scene,obj):
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(graph).data
    mat=np.asarray(obj.matrix_world)
    coords=array(mesh.vertices,"co",3,np.float32) @ mat[:3,:3].T + mat[:3,3]
    triang = polygon_triangles(mesh)
    uv = array(mesh.uv_layers[0].uv,"vector",2,np.float32)
    groups=[]
    for px in plan["primary_edge_pixels"]+plan["transition_pixels"]:
        cast=spot(scene,graph,obj,mesh,np.arange(len(mesh.polygons)),reg["cameras"]["front"],np.array(px)+.5,1000*reg["units_m"])
        source=cast["first"]
        polygon=source["native_polygon"]
        world=np.array(source["world"])
        hit, = triangle_samples(triang[polygon],coords,uv,point=world)
        index,vertices,loops,bary = hit
        groups.append({"front_pixel":px,"source_polygon":polygon,"native_triangle":index,"triangle_vertices":vertices,
                       "baseline_first":source,"baseline_second":cast["second"],"baseline_gap_mm":cast["gap_mm"],
                       "original_uv":(bary@uv[list(loops)]).tolist(),"original_barycentric":bary.tolist(),
                       "native_four_corners": [{"vertex":v,"loop":l,"world":coords[v].tolist(),"uv":uv[l].tolist()}
                                               for v,l in zip(mesh.polygons[polygon].vertices,mesh.polygons[polygon].loop_indices,strict=True)]})
    assert [row["source_polygon"] for row in groups[:2]]==plan["target_roles"]
    return groups


def matched_at_uv(scene,graph,obj,mesh,mapping,mark,uv,cams,scale):
    rows = np.flatnonzero(mapping==mark["source_polygon"])
    groups=polygon_triangles(mesh)
    mat=np.asarray(obj.matrix_world)
    coords=array(mesh.vertices,"co",3,np.float32) @ mat[:3,:3].T + mat[:3,3]
    found = triangle_samples([tri for p in rows for tri in groups[int(p)]],coords,uv,texel=np.array(mark["original_uv"]))
    if len(found)!=1:
        return {"match_count":len(found),"reason":"source material point ambiguous"}
    i,vertices,loops,bary=found[0]
    p=bary@coords[list(vertices)]
    original=np.array(mark["baseline_first"]["world"])
    dirs = coords[list(vertices)]
    actual_normal=unit(np.cross(dirs[1]-dirs[0],dirs[2]-dirs[0]))
    local_n = array(mesh.corner_normals,"vector",3,np.float32)[list(loops)]
    shading=unit((bary@local_n)@np.linalg.inv(mat[:3,:3]))
    views={}
    for name,cam in cams.items():
        fixed=projected(cam,original)
        followed=projected(cam,p)
        current=spot(scene,graph,obj,mesh,mapping,cam,followed,scale)
        views[name]={"fixed_screen_ray":spot(scene,graph,obj,mesh,mapping,cam,fixed,scale),"followed_uv_ray":current,
                      "shift_px":float(np.linalg.norm(followed-fixed)),
                      "same_source_material_point":bool(current["first"] and current["first"]["native_polygon"]==mark["source_polygon"]
                          and np.linalg.norm(p-np.array(current["first"]["world"]))*scale<=.008)}
    return {"match_count":1,"triangle":i,"vertex_ids":vertices,"corner_normal_world":shading.tolist(),
            "piecewise_normal_world":actual_normal.tolist(),"world":p.tolist(),"shift_mm":float(np.linalg.norm(p-original)*scale),
            "locus":views}


def scope_proof(plan,reg,obj,marks,pairs):
    current = load(plan["bound_scope"])["value"]
    previous = load(plan["historical_hard_regions"])
    centre = np.array(current["anchor_world"])
    permits = set(current["transition_vertices"])|set(current["core_vertices"])
    hard = {row for group in current["hard_protected_vertices"].values() for row in group}
    hard |= {row for group in previous["hard_regions"].values() for row in group}
    mm = 1000*reg["units_m"]
    proof=[]
    for row in marks:
        polygon = row["source_polygon"]
        corners = row["native_four_corners"]
        point_radius = float(np.linalg.norm(np.array(row["baseline_first"]["world"])-centre)*mm)
        ids = {c["vertex"] for c in corners}
        centre_distances = {c["vertex"]:float(np.linalg.norm(np.array(c["world"])-centre)*mm) for c in corners}
        proof.append({"pixel":row["front_pixel"],"source_polygon":polygon,"point_radius_mm":point_radius,
                      "corners_radius_mm":centre_distances,"current_radius_mm":current["radius_mm"],
                      "by_vertex_permitted":sorted(ids&permits),"original_hard_vertices":sorted(ids&hard),
                      "original_material_source":pairs.get(polygon),"below_point_radius_cap":point_radius<current["radius_mm"],
                      "could_enter_shape_evidence_for_authorized_face":polygon in pairs and ids<=permits and not ids&hard
                           and point_radius<current["radius_mm"] and max(centre_distances.values())<current["radius_mm"]})
    return proof


def donor_witness(obj,scene,reg,marks,pairs):
    graph=bpy.context.evaluated_depsgraph_get()
    mesh=obj.evaluated_get(graph).data
    matrix=np.asarray(obj.matrix_world)
    coord=array(mesh.vertices,"co",3,np.float32)@matrix[:3,:3].T+matrix[:3,3]
    uv=array(mesh.uv_layers[0].uv,"vector",2,np.float32)
    groups=polygon_triangles(mesh)
    mapping=np.arange(len(mesh.polygons))
    scale=1000*reg["units_m"]
    records=[]
    for edge in marks[:2]:
        donor=pairs[edge["source_polygon"]]
        at=triangle_samples(groups[donor],coord,uv,texel=np.array(edge["original_uv"]))
        if len(at)!=1:
            records.append({"target_pixel":edge["front_pixel"],"source_polygon":donor,"unverified_uv_matches":len(at)})
            continue
        _,vertices,_,bary=at[0]
        world=(bary@coord[list(vertices)]).tolist()
        measurement=matched_at_uv(scene,graph,obj,mesh,mapping,{**edge,"source_polygon":donor,
                    "baseline_first":{"world":world}},uv,reg["cameras"],scale)
        orig=matched_at_uv(scene,graph,obj,mesh,mapping,edge,uv,reg["cameras"],scale)
        reflect=matrix[:3,:3]@np.diag([1.,-1.,1.])@np.linalg.inv(matrix[:3,:3])
        records.append({"target_pixel":edge["front_pixel"],"target_native_polygon":edge["source_polygon"],
                        "donor_native_polygon":donor,"four_corners": [{"vertex":int(v),"uv": uv[index].tolist(),
                            "world":coord[v].tolist()} for v,index in zip(mesh.polygons[donor].vertices,
                                mesh.polygons[donor].loop_indices,strict=True)],
                        "current_material_comparison":{k:{"target":orig[k],"donor_after_normal_reflection":
                            unit(reflect@np.array(measurement[k])).tolist(),"angle_deg":angle(np.array(orig[k]),
                            unit(reflect@np.array(measurement[k])))} for k in ("piecewise_normal_world","corner_normal_world")},
                        "donor_measurement":measurement})
    return records


def main():
    jobpath = Path(sys.argv[sys.argv.index("--")+1])
    job = load(jobpath)
    plan=load(job["plan"])
    reg,mode=load(plan["approved"]),job["phase"]
    source=pin(bpy.data.filepath)
    assert source["sha256"]==reg["asset"]["sha256"]
    assert pin(plan["renderer"]["path"])==plan["renderer"]
    package = types.ModuleType("_wind072_renderer")
    package.__path__=[str(Path(plan["renderer"]["path"]).parent)]
    sys.modules[package.__name__]=package
    visual=importlib.import_module(package.__name__+".local_refine_visual")
    scene=bpy.context.scene
    obj=scene.objects[reg["object_name"]]
    if obj.mode!="OBJECT":
        assert bpy.context.view_layer.objects.active==obj
        bpy.ops.object.mode_set(mode="OBJECT")
    assert [scene.frame_current,scene.frame_subframe]==reg["frame"] and scene.unit_settings.scale_length==reg["units_m"]
    paired_donors,swaps=read_history(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data,plan,
                        polygon_triangles(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data))
    scope_marks=witnesses(plan,reg,scene,obj)
    bounds=scope_proof(plan,reg,obj,scope_marks,paired_donors)
    before = scene_state(obj)
    meshes, _, _ = visual.context(scene,obj,"wind072_fixed_scene")
    output=jobpath.parent
    ms=perf_counter_ns()
    if mode=="donor_witness":
        paired=donor_witness(obj,scene,reg,scope_marks,paired_donors)
        assert scene_state(obj)==before and pin(bpy.data.filepath)==source
        put(output/"ACTUAL.json",{"phase":mode,"raw_source":source,"witnesses":paired,"native_restored":True,
            "saved_blend_files":0,"work_ns":perf_counter_ns()-ms})
        return
    optics = plan["optics"]
    if plan.get("use_actual_scene_lighting"):
        optics={"size":reg["cameras"]["front"]["full_resolution"][0],"views":{},"coarse_current_scene":True}
        for name,role in plan["roles"].items():
            view=reg["cameras"][name]
            cm=np.array(view["world_camera"])
            optics["views"][role]={"target":list(obj.matrix_world.translation),"position":cm[:3,3].tolist(),
                    "back":cm[:3,2].tolist(),"up":cm[:3,1].tolist(),"scale":view["scale"],"crop":None}
    normals = raw_normals(obj.data) if mode=="no_custom_normal" else None
    with factor_field(obj,mode,normals),local_base_color(plan,mode,obj,scene,visual) as changed_color, \
            native_reconstruction(obj,mode,swaps,scene) as (rebuilt,mapping):
        evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        uv=array(evaluated.uv_layers[0].uv,"vector",2,np.float32)
        evidence=[]
        actual_cameras,imgs={},{}
        with visual._studio(optics,scene,meshes) as (rig,camera), single_light(rig,mode,plan):
            lamps=lamp_state(rig)
            for name,role in plan["roles"].items():
                actual=visual._set_camera(rig,camera,optics["views"][role],optics["size"])
                expected=plan.get("direct_ordinary_cameras",reg["cameras"])[name]
                assert {key:actual[key] for key in expected}==expected,(name,actual,expected)
                actual_cameras[name]=actual
                path=output/(name+".png")
                rig.render.filepath=str(path)
                begun=perf_counter_ns()
                assert bpy.ops.render.render(write_still=True,scene=rig.name)=={"FINISHED"}
                imgs[name]={"png":pin(path),"render_ns":perf_counter_ns()-begun}
            with bpy.context.temp_override(scene=rig,view_layer=rig.view_layers[0]):
                graph=bpy.context.evaluated_depsgraph_get()
                mesh=obj.evaluated_get(graph).data
                for row in scope_marks:
                    evidence.append({"original":row,"evaluated":matched_at_uv(rig,graph,obj,mesh,mapping,row,uv,
                                  reg["cameras"],1000*reg["units_m"])})
                first_box=plan["front_core_box"]
                u0,v0,u1,v1=first_box
                camera_basis=reg["cameras"]["oblique"]
                line=np.asarray([projected(camera_basis,np.array(row["baseline_first"]["world"])) for row in scope_marks[:2]])
                mx,my=np.rint(line.mean(axis=0)).astype(int)
                boxes={"front":[u0-10,v0-10,u1+10,v1+10],"oblique":[int(mx)-30,int(my)-25,int(mx)+31,int(my)+26]}
                for name,box in boxes.items():
                    data=block_rays(rig,reg["cameras"][name],obj,box,1.5,1000*reg["units_m"])
                    for label in ("polygon","behind_polygon"):
                        hit=data[label]>=0
                        data[label][hit]=mapping[data[label][hit]]
                    with (output/(name+"_rays.npz")).open("xb") as raw:
                        np.savez_compressed(raw,**data,box=box)
    assert scene_state(obj)==before and pin(bpy.data.filepath)==source
    put(output/"ACTUAL.json",{"phase":mode,"raw_source":source,"images":imgs,"cameras":actual_cameras,"lamps":lamps,
         "first_and_alternate":swaps,"material_intervention":changed_color,"triangulation_readback":rebuilt,
         "point_records":evidence,"authorized_scope_audit":bounds,"native_restored" :True,
         "saved_blend_files":0,"work_ns":perf_counter_ns()-ms})


@contextmanager
def single_light(rig,mode,plan):
    if mode!="light_shift":
        yield
        return
    modification=plan["actual_lighting_control"]
    lamp=rig.objects[modification["lamp"]]
    assert lamp.type=="LIGHT" and lamp.parent is None and not lamp.constraints
    before=lamp.location.copy()
    lamp.location+=Vector(modification["translation_world"])
    rig.view_layers[0].update()
    try:
        yield
    finally:
        lamp.location=before
        rig.view_layers[0].update()


if __name__=="__main__":
    main()
