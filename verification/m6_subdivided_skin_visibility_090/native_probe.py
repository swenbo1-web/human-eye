"""Short-lived Blender process. Read registered private inputs and construct only disposable visibility controls."""
import json
from pathlib import Path
import sys
import types

import bpy
import numpy as np

sys.dont_write_bytecode = True


def read_npz(f):
    with np.load(f,allow_pickle=False) as n:
        return tuple(n[k] for k in ("world","triangles","polygons","material_slots"))


def scene_hits(s, cameras, points):
    scene=bpy.context.scene
    graph=bpy.context.evaluated_depsgraph_get()
    out=[]
    for p, rows in points:
        pair=[]
        for cam in cameras:
            ok, hit, norm, pol, obj, _=cam.ray(scene,graph,cam.pixels(p))
            name=obj.original.name if ok else None
            dist=float(1000*np.linalg.norm(np.asarray(hit,dtype=float)-p)) if ok else None
            pair.append(dict(object=name,polygon=int(pol) if ok else None,distance_mm=dist,
                             expected_first=bool(ok and name==s["object_name"] and pol in rows and dist<=.008 and np.asarray(norm)@cam.back>.15)))
        out.append(pair)
    return out


def get_mesh_state(name):
    import hashlib
    mesh=bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    v=np.empty(3*len(mesh.vertices),dtype=np.float32)
    mesh.vertices.foreach_get("co",v)
    f=np.empty(3*len(mesh.loop_triangles),dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices",f)
    return [hashlib.sha256(a.tobytes()).hexdigest() for a in (v,f)]


def plate(s, camera, vertex, radius, shift_mm):
    mesh=bpy.data.meshes.new("090 temporary foreground mesh")
    center=vertex+camera.back*(shift_mm/1000)
    # Align to the camera, identical skin material, distinct independently identified object.
    mesh.from_pydata([center+radius*(x*camera.right+y*camera.up) for x,y in
                      ((-1.,-1.),(1.,-1.),(1.,1.),(-1.,1.))],[],[(0,1,2),(0,2,3)])
    obj=bpy.data.objects.new("090 temporary foreground",mesh)
    mesh.materials.append(bpy.data.objects[s["object_name"]].material_slots[0].material)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj,mesh


def run():
    job=json.loads(Path(sys.argv[-1]).read_bytes())
    # Import the original isolated modules. The user add-on is never registered or installed.
    package=types.ModuleType("human_eye_plugin")
    package.__path__=[str(Path(job["fixed_source"])/"human_eye_plugin")]
    sys.modules["human_eye_plugin"]=package
    from human_eye_plugin import local_refine_guided_reference_native as guided
    from human_eye_plugin import local_refine_expression_native as shape
    from human_eye_plugin.local_refine_material_correspondence import MaterialIndex
    sc,sh=job["sources"]
    c,cf,cp,cm=read_npz(sc["native"]["path"])
    h,hf,hp,hm=read_npz(sh["native"]["path"])
    index=MaterialIndex(c,cf,cm,h,hf,hm,1000.,lambda:None)
    v=job["diagnostic_corner"]
    hid=int(index.corners[v])
    cams=shape._cameras(job["config"])
    cur, hist=[],[]
    old_probes=[]
    archive=guided._history(sh)
    metadata=[]
    for fi in np.flatnonzero((cf==v).any(axis=1)):
        parent, children=index.patch(int(fi))
        old_sample=.985*h[hid]+.015*parent.mean(axis=0)
        ob, why=guided._historic(archive,sh["skin_material_slots"],*cams,cams[0].pixels(old_sample),.008/1000.)
        old_probes.append({"parent":int(fi),"matched":ob is not None,"reason":why})
        for child in sorted(children):
            if hid not in hf[child]:
                continue
            tr=h[hf[child]]
            # Each truly incident child supplies one sample strictly inside its original material.
            p=.985*h[hid]+.015*tr.mean(axis=0)
            coeff=np.linalg.lstsq((parent[1:]-parent[0]).T,p-parent[0],rcond=None)[0]
            q=np.r_[1.-coeff.sum(),coeff]@c[cf[fi]]
            cur.append((q,[int(cp[fi])]))
            hist.append((p,[int(hp[child])]))
            ob,why=guided._historic(archive,sh["skin_material_slots"],*cams,cams[0].pixels(p),.008/1000.)
            # Express margin as distance to the finite child edges in each registered image.
            margins=[]
            for cam in cams:
                uv=cam.pixels(tr)
                sample=cam.pixels(p)
                ds=[]
                for a,b in zip(uv,np.roll(uv,-1,axis=0)):
                    e=b-a
                    t=np.clip(np.dot(sample-a,e)/np.dot(e,e),0.,1.)
                    ds.append(float(np.linalg.norm(sample-a-t*e)))
                margins.append(min(ds))
            metadata.append(dict(current_parent=int(fi),historical_child=int(child),child_margin_px=margins,
                                 strict_old_bvh_observation=bool(ob is not None and ob[0]==child and
                                 np.linalg.norm(ob[3]-p)*1000<=.008),reason=why))
    assert len(metadata)==10 and all(not r["matched"] for r in old_probes)
    records={}
    for role,s,point,ids,near in (("current",sc,c[v],cp[(cf==v).any(axis=1)],cur),
                                  ("historical",sh,h[hid],hp[(hf==hid).any(axis=1)],hist)):
        bpy.ops.wm.open_mainfile(filepath=s["source"]["path"],load_ui=False,use_scripts=False)
        assert [obj.name for obj in bpy.context.scene.objects if obj.type=="MESH" and obj.visible_get()]==[s["object_name"]]
        before=get_mesh_state(s["object_name"])
        points=[(point,set(map(int,ids))),*near]
        def sample():
            hits=scene_hits(s,cams,points)
            return {"vertex":hits[0],"strictly_interior_both_views":sum(all(k["expected_first"] for k in pair) for pair in hits[1:]),
                    "all_interior_first_hits":hits[1:]}
        clear=sample()
        distances=[np.max(abs(cams[0].pixels(p)-cams[0].pixels(point)))*cams[0].world_per_pixel for p,_ in near]
        radius=float(min(distances)*.25)
        assert radius>0 and clear["strictly_interior_both_views"]==len(metadata)
        controls={}
        for which,shift in (("foreground",.004),("behind",-.004)):
            obj,mesh=plate(s,cams[0],point,radius,shift)
            try:
                controls[which]=sample()
                assert obj.material_slots[0].material==bpy.data.objects[s["object_name"]].material_slots[0].material
                if which=="foreground":
                    assert controls[which]["vertex"][0]["object"]==obj.name
                else:
                    assert controls[which]["vertex"][0]["object"]==s["object_name"]
                assert controls[which]["strictly_interior_both_views"]==len(metadata)
            finally:
                bpy.data.objects.remove(obj,do_unlink=True)
                bpy.data.meshes.remove(mesh)
                bpy.context.view_layer.update()
        assert before==get_mesh_state(s["object_name"]) and clear==sample()
        records[role]=dict(native_vertex=v if role=="current" else hid,eligible_adjacent_polygons=sorted(set(map(int,ids))),
                           square_width_mm=radius*2000.,foreground_depth_mm=.004,
                           clean=clear,controls=controls,restored_mesh_sha256=before)
    r=dict(old_probes=old_probes,interior_samples=metadata,actual_surfaces=records,source_files_saved=0,
           geometry_strokes=0,production_client_calls=0)
    Path(job["output"]).write_bytes((json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2)+"\n").encode())


run()
