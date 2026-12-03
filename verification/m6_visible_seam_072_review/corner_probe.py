"""Read only the published native nominations and the current mesh in a separate Blender."""
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072")


def read(p):
    return json.loads(p.read_bytes())


def vectors(mesh):
    v=np.empty((len(mesh.corner_normals),3),np.float32)
    mesh.corner_normals.foreach_get("vector",v.ravel())
    return v.astype(float)


def digest(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()


def angles(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),(a*b).sum(axis=1)))


def compare(case,original,copy_path,config):
    assert digest(copy_path)==original["sha256"]
    bpy.ops.wm.open_mainfile(filepath=str(copy_path),load_ui=False,use_scripts=False)
    scene=bpy.context.scene
    obj=scene.objects[config["object_name"]]
    mesh=obj.data
    mesh.calc_loop_triangles()
    tri=np.array([tuple(t.vertices) for t in mesh.loop_triangles])
    polygon=np.array([t.polygon_index for t in mesh.loop_triangles])
    verts=np.array([tuple(v.co) for v in mesh.vertices])
    transform=np.asarray(obj.matrix_world)
    world=(verts@transform[:3,:3].T+transform[:3,3])*1000.
    assert np.allclose(transform,np.eye(4),atol=1e-8)
    authored=vectors(mesh)
    detached=mesh.copy()
    try:
        attr=detached.attributes.get("custom_normal")
        if attr is not None: detached.attributes.remove(attr)
        detached.update()
        automatic=vectors(detached)
    finally:
        bpy.data.meshes.remove(detached)
    loop_vertex=np.array([x.vertex_index for x in mesh.loops])
    loop_face=np.empty(len(mesh.loops),dtype=int)
    for poly in mesh.polygons: loop_face[list(poly.loop_indices)]=poly.index
    centres=np.array([np.mean(world[list(poly.vertices)],axis=0) for poly in mesh.polygons])
    smooth=np.array([poly.use_smooth and poly.material_index in config["skin_material_slots"] for poly in mesh.polygons])
    graph=bpy.context.evaluated_depsgraph_get()
    cameras=[np.asarray(cam["world_camera"])[:3,2] for cam in config["cameras"].values()]
    def common_visible(loop):
        vertex=loop_vertex[loop]
        face=loop_face[loop]
        sample=Vector((.8*world[vertex]+.2*centres[face])/1000)
        for vector in cameras:
            back=Vector(vector)
            hit,pos,normal,n,owner,_=scene.ray_cast(graph,sample+.45*back,-back,distance=.9)
            if not (hit and owner.original==obj and n==face and (pos-sample).length*1000<=.003 and normal.dot(back)>=.32):
                return False
        return True
    def rotation(index):
        u,_,v=np.linalg.svd(automatic[index].T@authored[index])
        return u@np.diag([1.,1.,np.sign(np.linalg.det(u@v))])@v
    nominations=read(ROOT/f"ordinary/ordinary_002/{case}/ORIGINAL_RULES_071.json")["value"]["candidates"]
    reports=[]
    for nomination in nominations:
        seed=nomination["source_triangle"]
        assert polygon[seed]==nomination["source_polygon"]
        center=world[tri[seed]].mean(axis=0)
        offsets=world[loop_vertex]-center
        distances=np.linalg.norm(offsets,axis=1)
        ring=np.array([i for i in np.flatnonzero((distances>=3.5)&(distances<=7.5)&smooth[loop_face]) if common_visible(i)],int)
        quarters=(offsets[ring,0]>=0).astype(int)+2*(offsets[ring,1]>=0)
        counts=np.bincount(quarters,minlength=4)
        row={"seed":seed,"ring_quarter_counts":counts.tolist(),"proposed_readonly_corners":[]}
        if len(ring)>=24 and min(counts)>=4:
            errors=[]
            for q in range(4):
                check=ring[quarters==q]
                errors.extend(angles(automatic[check]@rotation(ring[quarters!=q]),authored[check]))
            p90=float(np.quantile(errors,.9))
            search=np.flatnonzero((distances<3.5)&smooth[loop_face])
            residual=angles(automatic[search]@rotation(ring),authored[search])
            possible=search[residual>5.]
            row.update(ring_p90_deg=p90,inside_angular_outliers=len(possible))
            if p90<=5.:
                row["proposed_readonly_corners"]=[int(i) for i in possible if common_visible(i)]
        reports.append(row)
    assert np.array_equal(authored,vectors(mesh)) and digest(copy_path)==original["sha256"]
    return {"asset_sha256":original["sha256"],"current_corner_normals_preserved":True,"nominations":reports,
            "raw_scene_unchanged":True,"editing_authority":False}


if __name__=="__main__":
    import shutil
    import tempfile
    out=Path(sys.argv[sys.argv.index("--")+1])
    cfg=read(ROOT/"independent/fixture_001/public/APPROVED.json")
    negative=read(ROOT/"independent/negative_001/IMAGE_SOURCES.json")
    healthy=read(Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/rank/face_capture_003/FACE_PUBLIC.json"))["case_current"]["f01"]["asset"]
    results={}
    with tempfile.TemporaryDirectory(prefix="humaneye-072-review-") as temp:
        for case,source in (("face",cfg["asset"]),("healthy",healthy),("light",negative["current"])):
            src=Path(source["path"])
            copy=Path(temp)/(case+".blend")
            shutil.copyfile(src,copy)
            results[case]=compare(case,source,copy,cfg)
            assert digest(src)==source["sha256"]
        bpy.ops.wm.read_factory_settings(use_empty=True)
    out.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8",newline="\n")
