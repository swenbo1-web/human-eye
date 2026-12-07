"""Build true fresh registered 090 same-material foreground and tie controls."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import os
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare090 import A_PRODUCT, BOOK, PAIRS, ROOT, ensure, exact, pin, put, read, stage
from fixture089 import renderer
from native037 import _mesh_data


CONTROLS={
    "current_front":("current","object","front"),
    "current_behind":("current","object","behind"),
    "historical_scene_front":("historical","object","front"),
    "historical_scene_behind":("historical","object","behind"),
    "historical_shell_front":("historical","shell","front"),
    "historical_shell_behind":("historical","shell","behind"),
    "historical_shell_tie":("historical","shell","tie"),
}
TARGET=36316
SCRIPT=Path(__file__).resolve()


def apertures(job,modules):
    _,_,coarse=modules
    from importlib import import_module

    native=import_module(coarse.__package__+".local_refine_material_correspondence")
    guided=import_module(coarse.__package__+".local_refine_guided_reference_native")
    sources=job["sources"]
    arrays={}
    for alias,row in sources.items():
        with np.load(exact(row["native"]),allow_pickle=False) as load:
            arrays[alias]={k:load[k] for k in ("world","triangles","polygons","material_slots")}
    cur,old=(arrays[k] for k in ("current","historical"))
    frames=job["actual_camera_frames"]
    cams=[coarse.Camera({**frames[role],"crop":None}) for role in ("front","oblique")]
    index=native.MaterialIndex(cur["world"],cur["triangles"],cur["material_slots"],old["world"],old["triangles"],
                               old["material_slots"],1000.,lambda:None)
    hist=int(index.corners[TARGET])
    ensure(hist==54448,"Actual diagnostic donor corner does not belong to original parent")
    native_spec=guided._history(sources["historical"])
    samples={"current":[],"historical":[]}
    margin=[]
    old_probes=[]
    start=old["world"][hist]
    for p in np.flatnonzero((cur["triangles"]==TARGET).any(axis=1)):
        ids=cur["triangles"][p]
        parent,children=index.patch(int(p))
        probe=.985*start+.015*parent.mean(axis=0)
        hit,msg=guided._historic(native_spec,sources["historical"]["skin_material_slots"],*cams,cams[0].pixels(probe),.008/1000.)
        old_probes.append((int(p),bool(hit),msg))
        for cid in sorted(children):
            if hist not in old["triangles"][cid]:
                continue
            tile=old["world"][old["triangles"][cid]]
            q=.985*start+.015*tile.mean(axis=0)
            coeff=np.linalg.lstsq((parent[1:]-parent[0]).T,q-parent[0],rcond=None)[0]
            point=np.r_[1.-coeff.sum(),coeff]@cur["world"][ids]
            samples["current"].append({"world":point.tolist(),"expected_polygon":int(cur["polygons"][p])})
            samples["historical"].append({"world":q.tolist(),"expected_polygon":int(old["polygons"][cid])})
            residue=[]
            for cam in cams:
                vertices=cam.pixels(tile)
                uv=cam.pixels(q)
                for a,b in zip(vertices,np.roll(vertices,-1,axis=0)):
                    edge=b-a
                    t=np.clip(np.dot(uv-a,edge)/np.dot(edge,edge),0.,1.)
                    residue.append(float(np.linalg.norm(uv-a-t*edge)))
            margin.append(min(residue))
    ensure(len(old_probes)==5 and not any(row[1] for row in old_probes) and len(margin)==10 and min(margin)>.008,
           (old_probes,margin))
    out={}
    for alias,vertex in (("current",TARGET),("historical",hist)):
        arr=arrays[alias]
        incident=np.flatnonzero((arr["triangles"]==vertex).any(axis=1))
        out[alias]={"native_vertex":vertex,"exact_point":arr["world"][vertex].tolist(),
                    "incident_polygons":arr["polygons"][incident].tolist(),
                    "same_material_interior_witnesses":samples[alias],"target_triangle":int(incident[0])}
    return out,old_probes,margin


def captured(scene,obj):
    import bpy

    graph=bpy.context.evaluated_depsgraph_get()
    arrays={}
    for leaf in sorted((candidate for candidate in scene.objects if candidate.type=="MESH" and
                         candidate.visible_get(view_layer=bpy.context.view_layer)),key=lambda item:item.name):
        evaluated=leaf.evaluated_get(graph)
        arrays[leaf.name]=_mesh_data(evaluated.data,np.asarray(evaluated.matrix_world,dtype=np.float64))
    ensure(obj.name in arrays,"No actual target mesh captured")
    return arrays


def plate_mesh(scene,obj,points,mode,slot):
    import bpy

    tri=np.array([[0,1,2],[0,2,3]],dtype=np.int32)
    if mode=="object":
        mesh=bpy.data.meshes.new("Independent same-slot patch surface")
        mesh.from_pydata(points.tolist(),[],tri.tolist())
        mesh.materials.append(obj.data.materials[slot])
        mesh.update(calc_edges=True)
        ob=bpy.data.objects.new("M6 090 Independent same-slot patch",mesh)
        scene.collection.objects.link(ob)
        return ob.name
    old=obj.data
    ensure(not old.shape_keys and not old.uv_layers,"Unexpected decorated mesh would lose authored data")
    before=_mesh_data(old,np.asarray(obj.matrix_world))
    ensure(np.array_equal(before["matrix"],np.eye(4)) and len(old.polygons)==len(before["triangles"]),
           "Private scene must preserve rows exactly while adding the disconnected shell")
    pts=np.concatenate((before["local"],points.astype(np.float32)))
    rows=np.concatenate((before["triangles"],tri+len(before["local"])))
    poly_material=before["material_slots"]
    smooth=np.empty(len(old.polygons),dtype=np.bool_)
    old.polygons.foreach_get("use_smooth",smooth)
    new=bpy.data.meshes.new("Registered surface and independent same-slot patch")
    new.vertices.add(len(pts))
    new.vertices.foreach_set("co",pts.ravel())
    new.loops.add(rows.size)
    new.loops.foreach_set("vertex_index",rows.ravel())
    new.polygons.add(len(rows))
    new.polygons.foreach_set("loop_start",np.arange(0,rows.size,3,dtype=np.int32))
    for previous in old.materials:
        new.materials.append(previous)
    new.polygons.foreach_set("material_index",np.r_[poly_material,slot,slot].astype(np.int32))
    new.polygons.foreach_set("use_smooth",np.r_[smooth,False,False])
    new.update(calc_edges=True)
    ensure(not new.validate(verbose=False),"Actual Blender rejected shell mesh")
    obj.data=new
    ensure(not old.users,"Private shell must stay distinct from original hidden geometry")
    bpy.data.meshes.remove(old)
    return obj.name


def actual_rays(scene,cams,obj,control):
    import bpy

    graph=bpy.context.evaluated_depsgraph_get()
    exact_world=control["exact_point"]
    points=[(exact_world,set(control["incident_polygons"])),*(
        (sample["world"],{sample["expected_polygon"]}) for sample in control["same_material_interior_witnesses"])]
    trace=[]
    for world,faces in points:
        pair=[]
        x=np.asarray(world)
        for cam in cams:
            ok,hit,normal,polygon,owner,_=cam.ray(scene,graph,cam.pixels(x))
            distance=float(np.linalg.norm(np.asarray(hit)-x)*1000.) if ok else None
            normal_dot=float(np.asarray(normal)@cam.back) if ok else None
            name=owner.original.name if ok else None
            pair.append({"object":name,"polygon":int(polygon) if ok else None,"world_error_mm":distance,
                         "front_facing_cos":normal_dot,"expected_original_first":bool(ok and name==obj.name and
                         polygon in faces and distance<=.008 and normal_dot>.15)})
        trace.append(pair)
    return {"exact_point":trace[0],"nearby_witnesses":trace[1:],
            "both_views_clear_interior":sum(all(ray["expected_original_first"] for ray in row) for row in trace[1:])}


def compress_arrays(path,values):
    with path.open("xb") as stream:
        np.savez_compressed(stream,**values)
    return pin(path)


def write_full(folder,arrays):
    world,triangles,polygons,materials,obj_index=[],[],[],[],[]
    vertices=0
    identity={}
    for i,(name,mesh) in enumerate(arrays.items()):
        v,f=mesh["world"],mesh["triangles"]
        identity[str(i)]={"name":name,"vertex_offset":vertices,"vertices":len(v),"triangles":len(f)}
        world.append(v)
        triangles.append(f+vertices)
        polygons.append(mesh["polygons"])
        materials.append(mesh["material_slots"])
        obj_index.append(np.full(len(f),i,dtype=np.int32))
        vertices+=len(v)
    full=compress_arrays(folder/"FULL_SCENE.npz",{"world":np.concatenate(world),"triangles":np.concatenate(triangles),
        "polygons":np.concatenate(polygons),"material_slots":np.concatenate(materials),"object_index":np.concatenate(obj_index)})
    return full,identity


def rebuild(job,base_folder,modules):
    import bpy

    _,_,coarse=modules
    frozen,old_probes,margin=apertures(job,modules)
    sources=job["sources"]
    frames=job["actual_camera_frames"]
    cams=[coarse.Camera({**frames[key],"crop":None}) for key in ("front","oblique")]
    proof={"old_parent_centroid_probes":old_probes,"interior_edge_clearance_min_px":min(margin),"positions":frozen}
    builds={}
    for name,(alias,style,depth) in CONTROLS.items():
        leaf=base_folder/name
        leaf.mkdir()
        source=sources[alias]
        point=np.asarray(frozen[alias]["exact_point"])
        observed=frozen[alias]
        ensure(bpy.ops.wm.open_mainfile(filepath=str(exact(source["source"])),load_ui=False,use_scripts=False)==
               {"FINISHED"},source["source"])
        scene=bpy.context.scene
        obj=scene.objects[source["object_name"]]
        if obj.mode!="OBJECT":
            bpy.context.view_layer.objects.active=obj
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.preferences.filepaths.save_version=0
        bpy.context.view_layer.update()
        clean=actual_rays(scene,cams,obj,observed)
        ensure(clean["both_views_clear_interior"]==10 and
              all(row["expected_original_first"] for row in clean["exact_point"]),(name,clean))
        size=job["fixed_square_width_by_source_mm"][alias]/2000.
        basis=[cams[0].right.copy(),cams[0].up.copy()]
        depth_mm=(.004 if depth=="front" else -.004 if depth=="behind" else 0.)
        at=point+depth_mm*cams[0].back/1000.
        if depth=="tie":
            actual=captured(scene,obj)[obj.name]
            tile=actual["world"][actual["triangles"][observed["target_triangle"]]]
            normal=np.cross(tile[1]-tile[0],tile[2]-tile[0])
            normal/=np.linalg.norm(normal)
            # Use the same authored tangent plane, but no shared vertex identity.
            basis[0]-=normal*np.dot(normal,basis[0])
            basis[0]/=np.linalg.norm(basis[0])
            basis[1]=np.cross(normal,basis[0])
        pts=np.array([at+size*(x*basis[0]+y*basis[1]) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))])
        name_new=plate_mesh(scene,obj,pts,style,0)
        bpy.context.view_layer.update()
        changed=actual_rays(scene,cams,obj,observed)
        if depth=="front":
            ensure(not changed["exact_point"][0]["expected_original_first"] and
                   changed["exact_point"][1]["expected_original_first"] and
                   changed["both_views_clear_interior"]==10,(name,changed))
        elif depth=="behind":
            ensure(changed["both_views_clear_interior"]==10 and
                   all(row["expected_original_first"] for row in changed["exact_point"]),(name,changed))
        capture=captured(scene,obj)
        archive=capture[obj.name]
        original_native=exact(source["native"])
        with np.load(original_native,allow_pickle=False) as old:
            ensure(np.array_equal(archive["world"][:len(old["world"])],old["world"]) and
                   np.array_equal(archive["triangles"][:len(old["triangles"])],old["triangles"]) and
                   np.array_equal(archive["material_slots"][:len(old["triangles"])],old["material_slots"]),
                   "Private control changed original skin geometry or material assignment")
        complete,identities=write_full(leaf,capture)
        arrays_pin=compress_arrays(leaf/"SNAPSHOT.npz",archive)
        written=leaf/"CONTROL.blend"
        ensure(bpy.ops.wm.save_as_mainfile(filepath=str(written),copy=True,compress=True,relative_remap=False)==
               {"FINISHED"},written)
        solver=compress_arrays(leaf/"HISTORY_WORLD.npz",{"world_mm":archive["world"]*1000.,
                              "faces":archive["triangles"]}) if alias=="historical" else None
        before_reopen=pin(written)
        ensure(bpy.ops.wm.open_mainfile(filepath=str(exact(before_reopen)),load_ui=False,use_scripts=False)==
               {"FINISHED"},written)
        reread_obj=bpy.context.scene.objects[source["object_name"]]
        disclosed=captured(bpy.context.scene,reread_obj)
        ensure(set(disclosed)==set(capture) and all(np.array_equal(disclosed[name][field],mesh[field])
               for name,mesh in capture.items() for field in ("world","triangles","material_slots")),
               "Independent ordinary fixture admission changed on reopen")
        observation={"placement":name,"relative_to":alias,"geometry":style,"physical_state":depth,
            "actual_point_ray_before":clean,"actual_point_ray_control":changed,
            "state_keeps_original_skin_rows":True,"exact_endpoint_world":point.tolist(),"layer_owner":name_new,
            "layer_slot":0,"nominal_depth_shift_mm":depth_mm,"plate_world_vertices":pts.tolist(),
            "expected_same_projected_contact_without_shared_vertex":depth=="tie",
            "complete_native_arrays":complete,"native_object_name_by_id":identities,"fixed_cameras":frames,
            "actual_saved_reopened":True,"persisted_fixture":before_reopen,"native_reference_file":arrays_pin}
        put(leaf/"SCENE_PROOF.json",observation)
        builds[name]={"alias":alias,"style":style,"depth":depth,"scene":before_reopen,"snapshot":arrays_pin,
            "fixture_truth":pin(leaf/"SCENE_PROOF.json"),"actual_ordinary_solver_donor":solver}
    put(base_folder/"BUILT.json",{"pid":os.getpid(),"development_geometry_validation_only":proof,"cases":builds})


def worker(job,folder):
    renderer.WORKTREE=Path(job["stock_source"])
    modules=renderer._modules()
    if job["phase"]=="build":
        rebuild(job,folder,modules)
        return
    args={"modules":modules,"observation":job["observation"],"part":job["render_part"]}
    registered,_=renderer._source(args,folder,job["camera_frames"])
    put(folder/"RENDER_ONE.json",{"pid":os.getpid(),"rendered":registered})


def provision(generation):
    stage()
    pair=read(PAIRS)["pairs"]["dev"]
    old=read(exact(pair["gallery"]))["cases"]["artec"]
    sources=old["sources"]
    reference_program=renderer._config()["artec"]["observation"]
    cameras={key:{k:sources["current"]["views"][key][k] for k in ("world_camera","scale","full_resolution")}
             for key in ("front","oblique")}
    job_folder=ROOT/"gallery"/generation
    job_folder.mkdir(parents=True,exist_ok=False)
    controls=job_folder/"private_inputs"
    controls.mkdir()
    expected=read(BOOK)["blender_read_only_and_disposable_foreground"]["actual_surfaces"]
    stock=read(A_PRODUCT)["path"]
    builder=renderer._run_blender(renderer.BLENDER,{"phase":"build","source":sources["current"]["source"],
        "sources":sources,"actual_camera_frames":cameras,"stock_source":stock,
        "fixed_square_width_by_source_mm":{alias:expected[alias]["square_width_mm"] for alias in expected}},
        controls,155,worker=SCRIPT,required_result="BUILT.json")
    materials=read(controls/"BUILT.json")
    cases={}
    for name,data in materials["cases"].items():
        alias=data["alias"]
        leaf=job_folder/name
        leaf.mkdir()
        gallery_job={"phase":"render","source":data["scene"],"stock_source":stock,"observation":reference_program,
                     "camera_frames":cameras,"render_part":{"source":data["scene"],"origin":
                         "Private source registered with its actual visible scene","readback":data["snapshot"],
                         "array_fields":["world","triangles"],"millimetre_arrays":False}}
        proc=renderer._run_blender(renderer.BLENDER,gallery_job,leaf,65,worker=SCRIPT,required_result="RENDER_ONE.json")
        rendered=read(leaf/"RENDER_ONE.json")["rendered"]
        source_pair={**sources,alias:rendered}
        put(leaf/"GALLERY.json",{"cases":{"artec":{"sources":source_pair}},"coordinates":renderer.ORIGIN,
                                 "ordinary_source_capture":proc})
        cases[name]={"gallery":pin(leaf/"GALLERY.json"),"case":"artec","continuity_from_builder":True,
                     "history_solver":data["actual_ordinary_solver_donor"] or pair["history_solver"],
                     "actual_full_fixture_truth":data["fixture_truth"],
                     "expected_exact_vertex_blocked":data["depth"] in ("front","tie"),
                     "archive_separate_occluder_present":alias=="historical" and data["style"]=="object"}
    put(job_folder/"PAIR_INDEX.json",{"pairs":cases,"construction":pin(controls/"BUILT.json"),"private_builder":builder})
    print(job_folder/"PAIR_INDEX.json",flush=True)


if __name__=="__main__":
    if "--" in sys.argv:
        idx=sys.argv.index("--")
        job_dir,dest=map(Path,sys.argv[idx+1:])
        worker(read(job_dir),dest)
    else:
        p=ArgumentParser(description=__doc__)
        p.add_argument("generation")
        a=p.parse_args()
        provision(a.generation)
