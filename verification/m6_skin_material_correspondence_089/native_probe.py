"""Independent collection on four archived Blender files. Only temporary meshes are created."""
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np


def sha(x):
    return hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()


def main():
    job=json.loads(Path(sys.argv[-1]).read_bytes())
    out={}
    for row in job["sources"]:
        bpy.ops.wm.open_mainfile(filepath=row["path"],load_ui=False,use_scripts=False)
        obj=bpy.data.objects[row["object"]]
        m=obj.data; m.calc_loop_triangles()
        info=dict(vertices=len(m.vertices),triangles=len(m.loop_triangles),uv=[a.name for a in m.uv_layers],
                  materials=[s.material.name if s.material else None for s in obj.material_slots])
        out[row["role"]]=info
        if row["role"]!="artec/historical":
            continue
        xyz=np.empty(len(m.vertices)*3,np.float32); m.vertices.foreach_get("co",xyz); xyz=xyz.reshape(-1,3)
        faces=np.empty(len(m.loop_triangles)*3,np.int32); m.loop_triangles.foreach_get("vertices",faces); faces=faces.reshape(-1,3)
        assert np.allclose(np.array(obj.matrix_world),np.eye(4),atol=1e-12)
        assert sha(faces)==job["original_faces_sha256"]
        ids=np.array(job["to_split"]); mask=np.ones(len(faces),dtype=bool);mask[ids]=False
        for name,split in [("reordered",False),("retessellated",True)]:
            # The harness owns all construction maps. No persistent ID, oracle UV or new attribute is attached to either mesh.
            rng=np.random.default_rng(589013 if split else 589012)
            if split:
                v=np.concatenate((xyz,xyz[faces[ids]].astype(float).mean(axis=1).astype(np.float32)))
                center=np.arange(len(xyz),len(v));f=faces[ids]
                children=[np.stack((f[:,i],f[:,(i+1)%3],center),axis=1) for i in range(3)]
                tris=np.concatenate([faces[mask],*children])
            else:
                v=xyz;tris=faces
            order=rng.permutation(len(v)); inverse=np.empty_like(order); inverse[order]=np.arange(len(v))
            tr=inverse[tris[rng.permutation(len(tris))]].astype(np.int32)
            tr=tr[np.arange(len(tr))[:,None],(np.arange(3)+rng.integers(0,3,(len(tr),1)))%3]
            temp=bpy.data.meshes.new("089 private historical re-tessellation")
            temp.vertices.add(len(v));temp.vertices.foreach_set("co",np.ascontiguousarray(v[order]).ravel())
            temp.loops.add(3*len(tr));temp.loops.foreach_set("vertex_index",tr.ravel())
            temp.polygons.add(len(tr));temp.polygons.foreach_set("loop_start",np.arange(0,3*len(tr),3,dtype=np.int32))
            temp.update(calc_edges=True);temp.materials.append(m.materials[0]);obj.data=temp
            try:
                assert not temp.validate(verbose=False)
                bpy.context.view_layer.update()
                evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
                evaluated.calc_loop_triangles()
                points=np.empty(len(evaluated.vertices)*3,np.float32);evaluated.vertices.foreach_get("co",points)
                tri=np.empty(len(evaluated.loop_triangles)*3,np.int32);evaluated.loop_triangles.foreach_get("vertices",tri)
                mat=np.empty(len(tri)//3,np.int32);evaluated.loop_triangles.foreach_get("material_index",mat)
                assert np.array_equal(points.reshape(-1,3),v[order]) and np.array_equal(tri.reshape(-1,3),tr)
                assert np.all(mat==0) and not evaluated.uv_layers
                # Geometry only, disposable input for the independent parent-side qualification.
                np.savez(Path(job["temp"])/(name+".npz"),xyz=points.reshape(-1,3),tri=tri.reshape(-1,3))
                info[name]=dict(vertices=len(points)//3,triangles=len(tri)//3,subdivided_parents=len(ids) if split else 0,
                                changed_corner_and_face_order=not np.array_equal(tri.reshape(-1,3),faces),
                                vertices_sha256=sha(points),triangles_sha256=sha(tri),uv_layers=0)
            finally:
                obj.data=m;bpy.data.meshes.remove(temp)
    print("M6_089_PRIVATE_READ "+json.dumps(out,sort_keys=True))


if __name__=="__main__":
    main()
