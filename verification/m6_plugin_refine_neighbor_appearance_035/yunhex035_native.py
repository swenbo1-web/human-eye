"""Read and rerender one exact archived 019 Yunhex condition in an owned background Blender."""
from collections import defaultdict, deque
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


sys.dont_write_bytecode=True


def pin(path):
    file=Path(path).resolve(strict=True)
    with file.open("rb") as handle:
        digest=file_digest(handle,"sha256").hexdigest()
    return {"path":str(file),"bytes":file.stat().st_size,"sha256":digest}


def checked(expected):
    observed=pin(expected["path"])
    if observed!=expected:
        raise ValueError("Archived 019 bytes changed")
    return Path(observed["path"])


def require(test, detail):
    if not test:
        raise ValueError(detail)


def read(file):
    return json.loads(file.read_bytes())


def put(path, body):
    with path.open("x",encoding="utf8",newline="\n") as handle:
        json.dump(body,handle,indent=2,ensure_ascii=False,allow_nan=False)
        handle.write("\n")


def connected_same_material(mesh, polygons, vertex_rows, anchor):
    index=np.array([p.material_index for p in mesh.polygons])
    if anchor>=len(vertex_rows):
        raise ValueError("Frozen anchor triangle exceeds the exact native source")
    valid=index[polygons]==index[polygons[anchor]]
    links=defaultdict(list)
    for face in np.flatnonzero(valid):
        a,b,c=(int(i) for i in vertex_rows[face])
        for v,w in ((a,b),(b,c),(c,a)):
            links[min(v,w),max(v,w)].append(face)
    graph=defaultdict(list)
    for members in links.values():
        if len(members)==2:
            a,b=members
            graph[a].append(b)
            graph[b].append(a)
    known=np.zeros(len(vertex_rows),dtype=bool)
    known[anchor]=True
    queue=deque([anchor])
    while queue:
        i=queue.popleft()
        for neighbor in graph[i]:
            if not known[neighbor]:
                known[neighbor]=True
                queue.append(neighbor)
    return known


def read_window(scene,camera,subject,world,faces,polys,window,subpixels,tolerance,folder,role,occluded):
    planned=window["camera"]
    observed={"matrix_world":[list(r) for r in camera.matrix_world],"ortho_scale":camera.data.ortho_scale,
              "resolution":[scene.render.resolution_x,scene.render.resolution_y]}
    require(observed==planned and scene.render.resolution_percentage==100 and camera.data.type=="ORTHO"
            and scene.render.pixel_aspect_x==scene.render.pixel_aspect_y==1,
            "Archived ordinary camera, pixel scaling, or pose disagrees with checked 019")
    tick=perf_counter_ns()
    graph=bpy.context.evaluated_depsgraph_get()
    width,height=planned["resolution"]
    inverse=(camera.calc_matrix_camera(graph,x=width,y=height)@camera.matrix_world.inverted()).inverted()
    toward=camera.matrix_world.to_3x3()@Vector((0,0,-1))
    spatial=BVHTree.FromPolygons(world.tolist(),faces.tolist(),all_triangles=True)
    component=None if occluded else connected_same_material(subject.data,polys,faces,window["anchor_triangle"])
    x0,y0,x1,y1=window["rect_xyxy_half_open"]
    xy=np.asarray([(x,y) for y in range(y0,y1) for x in range(x0,x1)],dtype=np.int32)
    prep=perf_counter_ns()
    shape=(len(xy),len(subpixels))
    hits=np.full(shape,-1,dtype=np.int32)
    polygons=np.full(shape,-1,dtype=np.int32)
    owners=np.full(shape,"",dtype="U64")
    scene_depth=np.full(shape,np.nan)
    registration_error=np.full(shape,np.nan)
    for i,(x,y) in enumerate(xy):
        for j,(s,t) in enumerate(subpixels):
            ndc=Vector((2*(int(x)+s)/width-1,1-2*(int(y)+t)/height,-1,1))
            native=inverse@ndc
            origin=native.xyz/native.w
            got,where,_,poly,owner,_=scene.ray_cast(graph,origin,toward)
            resolved,_,face,depth=spatial.ray_cast(origin,toward)
            if not got:
                continue
            owners[i,j]=owner.original.name
            polygons[i,j]=poly
            scene_depth[i,j]=(where-origin).length
            if (component is None or owner.original!=subject or face is None or int(polys[face])!=poly
                    or not component[face]):
                continue
            discrepancy=(resolved-where).length*scene.unit_settings.scale_length
            registration_error[i,j]=discrepancy
            if discrepancy<=tolerance:
                hits[i,j]=face
    rays=perf_counter_ns()
    output=folder/(role+"_RAYS.npz")
    with output.open("xb") as handle:
        np.savez_compressed(handle,xy=xy,hits=hits,owners=owners,polygons=polygons,
                            scene_depth_m=scene_depth*scene.unit_settings.scale_length,
                            registration_error_m=registration_error)
    written=perf_counter_ns()
    overlay=folder/(role+"_NATIVE.png")
    scene.render.filepath=str(overlay)
    require(bpy.ops.render.render(write_still=True)=={"FINISHED"},"True same-state render did not produce the frozen view")
    alive=perf_counter_ns()
    roles, counts=np.unique(owners,return_counts=True)
    return {"camera":observed,"window":window,"witness":pin(output),"rendered_png":pin(overlay),
            "owners":dict(zip(roles.tolist(),counts.tolist(),strict=True)),
            "total_rays":int(hits.size),"registered_ray_count":int(np.count_nonzero(hits>=0)),
            "same_face_per_pixel":int(np.count_nonzero((hits[:,0]>=0)&(hits==hits[:,:1]).all(axis=1))),
            "topology_proven_same_component_faces":int(component.sum()) if component is not None else None,
            "timing_ns":{"projection_and_bvh":prep-tick,"ray_and_owner_validation":rays-prep,
                         "save_raw_rays":written-rays,"actual_render":alive-written}}


def run(job_path):
    begun=perf_counter_ns()
    out=job_path.parent
    job=read(job_path)
    expected=job["expected"]
    source=checked(job["delivery"])
    require(bpy.app.background and Path(bpy.data.filepath).resolve(strict=True)==source
            and job["delivery"]==expected["saved_blend"],"One genuine independently loaded archived state required")
    legacy=checked(job["extractor"])
    sys.path.insert(0,str(legacy.parent))
    from native_yanyite import audited_arrays

    subject=bpy.context.scene.objects["Subject"]
    scene=bpy.context.scene
    old_rig=scene.camera
    old_destination=scene.render.filepath
    require(not bpy.data.texts and not bpy.data.libraries and not subject.data.shape_keys
            and sorted(scene.objects.keys())==expected["object_names"]
            and list(subject.data.materials.keys())==expected["material_names"],
            "Owned old read-only state contains another roster, layer or key state")
    real=audited_arrays(subject)
    with np.load(checked(expected["native_arrays"]),allow_pickle=False) as archived:
        require(set(archived.files)==set(real),"Native arrays changed schema")
        equal={k:(a.dtype==archived[k].dtype and a.shape==archived[k].shape and a.tobytes()==archived[k].tobytes())
               for k,a in real.items()}
    require(all(equal.values()),"Genuine same-state rerender does not share exact archived native pose/topology or normals")
    lights={o.name:{"energy":o.data.energy,"type":o.data.type,"world":[list(row) for row in o.matrix_world]}
            for o in scene.objects if o.type=="LIGHT"}
    images=[{"image":i.name,"relative":i.filepath,"sha256":[sha256(p.packed_file.data).hexdigest()
             for p in i.packed_files]} for i in bpy.data.images if i.source=="FILE" and i.users]
    require(lights==expected["lights"] and images==expected["textures"],
            "Reopened lighting or packed-texture custody differs")
    checked_at=perf_counter_ns()
    exposures={}
    for role,window in job["windows"].items():
        require(perf_counter_ns()<job["deadline_ns"],"Owned Yunhex background deadline elapsed")
        camera=scene.camera=scene.objects[window["camera_name"]]
        bpy.context.view_layer.update()
        exposures[role]=read_window(scene,camera,subject,real["world"],real["triangles"],
             real["polygon_ids"],window,job["subpixels"],job["depth_eps_m"],out,role,job["case"]=="occluded")
    scene.camera=old_rig
    scene.render.filepath=old_destination
    require(checked(job["delivery"])==source and perf_counter_ns()<job["deadline_ns"],"Source bytes changed")
    at=perf_counter_ns()
    put(out/"REOPEN.json",{"pid":os.getpid(),"state":job["state"],"blender":bpy.app.version_string,
        "frozen_inputs":job["freeze"],"same_input_on_disk":True,"geometry_identity":{"all_arrays_exact":all(equal.values()),
          "arrays":equal,"source_vertices":len(real["world"]),"source_triangles":len(real["triangles"]),
          "input_native":expected["native_arrays"],"unit_scale_m":scene.unit_settings.scale_length},
        "views":exposures,"actual_lights":lights,"packed_texture_count":len(images),
        "wall_ns":{"provenance_and_native_readback":checked_at-begun,"total_before_write":at-begun},
        "saved_or_edited_geometry":False})


request,=sys.argv[sys.argv.index("--")+1:]
run(Path(request).resolve(strict=True))
