"""Fresh Blender scene first-hit checks at native vertices and face centroids; no write to scene files."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

job=json.loads(Path(sys.argv[-1]).read_bytes())
bpy.ops.wm.open_mainfile(filepath=job["file"],load_ui=False,use_scripts=False)
ob=bpy.data.objects["Registered surface"]
key=ob.data.shape_keys.key_blocks["Human Eye · Local Lift"]
assert key.value==1. and not key.mute
out={}
ii=np.asarray(job["vertices"],int)
ff=np.asarray(job["rows"],int)
for state,val in (("before",0.),("after",1.)):
    key.value=val
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    eo=ob.evaluated_get(dg)
    me=eo.data
    me.calc_loop_triangles()
    assert len(me.polygons)==len(me.loop_triangles)==300000
    co=np.empty(len(me.vertices)*3,np.float32)
    tri=np.empty(len(me.polygons)*3,np.int32)
    me.vertices.foreach_get("co",co)
    me.loop_triangles.foreach_get("vertices",tri)
    tri=tri.reshape(-1,3)
    m=np.asarray(eo.matrix_world)
    w=co.reshape(-1,3).astype(float)@m[:3,:3].T+m[:3,3]
    points=np.vstack((w[ii],w[tri[ff]].mean(1)))
    out[state+"points"]=points
    for role,cam in job["cameras"].items():
        m=np.asarray(cam["world_camera"])
        back=m[:3,2]
        assert abs(np.linalg.norm(back)-1)<1.e-6
        rows=[]
        for p in points:
            start=p+back*np.dot(m[:3,3]-p,back)
            hit,q,_,i,obj,_=bpy.context.scene.ray_cast(dg,Vector(start),Vector(-back))
            assert hit and obj is not None
            delta=float(np.dot(np.asarray(q)-p,back)*1000.)
            rows.append((int(obj.name==ob.name),int(i),delta))
        out[state+role]=np.asarray(rows)
np.savez(job["out"],**out)
