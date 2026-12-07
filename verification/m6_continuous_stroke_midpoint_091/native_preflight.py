"""Fresh Blender, read-only. Check persisted coordinates and four registered rays."""
import hashlib
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True

import bpy
from mathutils import Vector
import numpy as np


def world(coords, matrix):
    return (coords.astype(np.float64) @ matrix[:3,:3].T + matrix[:3,3])*1000.


def coordinates(data):
    result=np.empty(3*len(data),np.float32)
    data.foreach_get("co",result)
    return result.reshape(-1,3)


def open_source(info):
    file=Path(info["path"])
    assert hashlib.sha256(file.read_bytes()).hexdigest()==info["sha256"]
    bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False,use_scripts=False)
    assert Path(bpy.data.filepath).resolve()==file.resolve()
    return bpy.data.objects["Registered surface"]


def read():
    task=json.loads(Path(sys.argv[-1]).read_bytes())
    sys.path.insert(0,task["source_parent"])
    from baseline.local_refine_continuous import fold_evidence, MAX_FOLD_INCREASE_DEG, ROUNDING_RESERVE_DEG
    assert MAX_FOLD_INCREASE_DEG==8. and ROUNDING_RESERVE_DEG==.005
    result={"read_only_blender":list(bpy.app.version),"reconstructed_fields":{},"frozen_holdout_rays":{}}
    for tag,info in task["known_drafts"].items():
        obj=open_source(info["pin"])
        keys=obj.data.shape_keys
        stroke=keys.key_blocks["Human Eye · Local Lift"]
        assert keys.use_relative and stroke.value==1. and not stroke.mute and stroke.relative_key==keys.reference_key
        start=coordinates(stroke.relative_key.data)
        final=coordinates(stroke.data)
        evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=evaluated.data
        assert np.array_equal(coordinates(mesh.vertices),final)
        mesh.calc_loop_triangles()
        matrix=np.asarray(evaluated.matrix_world)
        tri=np.empty(3*len(mesh.loop_triangles),np.int32)
        mesh.loop_triangles.foreach_get("vertices",tri)
        tri=tri.reshape(-1,3)
        base=world(start,matrix)
        with np.load(info["arrays"],allow_pickle=False) as pin:
            assert np.array_equal(base,pin["zero_mm"]) and np.array_equal(world(final,matrix),pin["world_mm"])
            assert np.array_equal(tri,pin["faces"])
        delta=final.astype(float)-start.astype(float)
        moved=(delta!=0).any(1)
        rows=[]
        for s in info["scales"]:
            local=(start.astype(float)+delta*(s/info["stored_scale"])).astype(np.float32)
            trial=world(local,matrix)
            assert np.array_equal((local!=start).any(1),moved) and not (trial-base)[:,:2].any()
            proof=fold_evidence(base,trial,tri,moved)
            assert proof["status"] in {"fail","pass"}
            rows.append({"scale":s,"actual_saved_scale":s==info["stored_scale"],"moved":int(moved.sum()),
                         "total_motion_mm":float(np.linalg.norm(trial-base,axis=1).sum()),
                         "max_added_fold_deg":proof["max_increase_deg"],"edges_over_8_deg":proof["new_fold_edges"],
                         "accepted_by_existing_fold_test":proof["status"]=="pass" and proof["max_increase_deg"]<=7.995,
                         "worst_edge":proof["worst_edge"],"affected_faces":proof["affected_triangles"]})
            if s==info["midpoint"]:
                np.save(Path(task["out"]).parent/(tag+"-mid.npy"),trial,allow_pickle=False)
        result["reconstructed_fields"][tag]=rows
        assert hashlib.sha256(Path(info["pin"]["path"]).read_bytes()).hexdigest()==info["pin"]["sha256"]
    for role,info in task["holdout"].items():
        obj=open_source(info["pin"])
        graph=bpy.context.evaluated_depsgraph_get()
        mesh=obj.evaluated_get(graph).data
        mesh.calc_loop_triangles()
        tri=mesh.loop_triangles[info["triangle"]]
        assert list(tri.vertices)==info["vertices"]
        matrix=np.asarray(obj.matrix_world)
        points=world(np.array([mesh.vertices[i].co[:] for i in tri.vertices]),matrix)/1000.
        chosen=np.asarray(info["barycentric"])@points
        assert np.linalg.norm(chosen-info["world_m"])*1000<.008
        views={}
        for view,cam in info["views"].items():
            m=np.asarray(cam)
            direction=m[:3,2].copy()
            direction/=np.linalg.norm(direction)
            start=chosen+direction*np.dot(m[:3,3]-chosen,direction)
            ok,hit,normal,idx,owner,_=bpy.context.scene.ray_cast(graph,Vector(start),Vector(-direction),distance=25.)
            distance=float(np.linalg.norm(np.array(hit)-chosen)*1000.)
            assert ok and owner.original==obj and idx==tri.polygon_index and distance<.008
            views[view]={"visible_object":owner.original.name,"triangle":tri.index,"polygon":idx,
                         "slot":mesh.polygons[idx].material_index,"point_error_mm":distance}
        result["frozen_holdout_rays"][role]=views
        assert hashlib.sha256(Path(info["pin"]["path"]).read_bytes()).hexdigest()==info["pin"]["sha256"]
    Path(task["out"]).write_text(json.dumps(result,allow_nan=False),encoding="utf-8")


read()
