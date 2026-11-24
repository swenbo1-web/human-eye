"""Read-only GUI custody and original resident counters, outside any business timer."""
import hashlib
import json
import os
import sys
import threading

import bpy
import numpy as np


def packed(values, dtype):
    return hashlib.sha256(np.asarray(values, dtype=dtype).tobytes(order="C")).hexdigest()


def entry(mesh, matrix, scale):
    vertices = np.empty(3*len(mesh.vertices), dtype=np.float32)
    mesh.vertices.foreach_get("co", vertices)
    vertices = vertices.reshape((-1,3)).astype(np.float64)
    m = np.asarray(matrix, dtype=np.float64)
    world = (((vertices[:,0,None]*m[None,:3,0]+vertices[:,1,None]*m[None,:3,1])
              +vertices[:,2,None]*m[None,:3,2])+m[None,:3,3])*scale
    mesh.calc_loop_triangles()
    faces = np.empty(3*len(mesh.loop_triangles), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces)
    return {"vertices":len(vertices),"triangles":len(faces)//3,
            "local_sha256":packed(vertices,"<f8"),"world_sha256":packed(world,"<f8"),"triangles_sha256":packed(faces,"<i4")}


def snapshot():
    scene = bpy.context.scene
    layer = bpy.context.view_layer
    graph = bpy.context.evaluated_depsgraph_get()
    scale = scene.unit_settings.scale_length
    rows = {}
    for obj in sorted(scene.objects, key=lambda item:item.name):
        evaluated = obj.evaluated_get(graph)
        matrix = [list(row) for row in evaluated.matrix_world]
        row = {"type":obj.type,"matrix":matrix,"instance":str(obj.session_uid),
               "visible":obj.visible_get(view_layer=layer),"hide_render":obj.hide_render,
               "material_slots":[s.material.name if s.material else None for s in obj.material_slots]}
        if obj.type=="MESH":
            mesh=evaluated.to_mesh()
            try:
                row.update(entry(mesh,matrix,scale))
            finally:
                evaluated.to_mesh_clear()
        rows[obj.name]=row
    hosts={}
    for module in list(sys.modules.values()):
        state=getattr(module,"__dict__",{})
        host=state.get("_mcp_resident_host")
        if host is not None and id(host) not in hosts:
            resident=getattr(host,"_residency",None)
            resource_counts={str(resource_id):{"revision":r["revision"],
                "vertices":len(r["vertices_local"]),"faces":len(r["faces"])}
                for resource_id,r in (resident.resources.items() if resident else ())}
            hosts[id(host)]={"work":host.residency_work(),"lease":getattr(host,"_private_source_region_lease",None),
                "resource_generation":{"instance_id":resident.instance_id,"epoch":resident.epoch,
                                       "revision":resident.revision} if resident else None,
                "resources":resource_counts}
    return {"geometry":rows,"resident":list(hosts.values()),"frame":scene.frame_current,
            "subframe":scene.frame_subframe,"scale":scale,"scene":scene.name,"layer":layer.name,
            "asset":bpy.data.filepath,"pid":os.getpid(),"background":bpy.app.background,
            "main_thread":threading.current_thread() is threading.main_thread()}


print("M6_036_SNAPSHOT:"+json.dumps(snapshot(),sort_keys=True,allow_nan=False,separators=(",",":")))
