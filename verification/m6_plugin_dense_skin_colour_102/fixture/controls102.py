"""Enumerate all other actual UV users and actual blocking pieces in cold source copies."""
from pathlib import Path
from hashlib import sha256
import sys
import json

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from check102 import FIX,ROOT,run,save


def open_scope(case,entry,truth):
    import bpy
    import numpy as np
    import footprint102 as fp

    source=entry["blend"]
    assert sha256(Path(source["path"]).read_bytes()).hexdigest()==source["sha256"]
    bpy.ops.wm.open_mainfile(filepath=source["path"],load_ui=False)
    scene=bpy.context.scene
    skin=scene.objects[entry["object_name"]]
    graph=bpy.context.evaluated_depsgraph_get()
    mesh=skin.data
    matrix=np.asarray(skin.matrix_world)
    points=fp.column(mesh.vertices,"co")
    faces=fp.column(mesh.polygons,"vertices")
    uv=fp.column(mesh.uv_layers.active.uv,"vector").reshape(-1,3,2).astype(float)
    base_faces,base_uv=fp.raw()
    assert np.array_equal(faces,base_faces)
    changed=np.flatnonzero(np.any(uv!=base_uv,axis=(1,2)))
    if case=="wrong_uv":
        assert changed.size==1 and np.array_equal(np.roll(uv[changed],1,axis=1),base_uv[changed]) or (
            changed.size==1 and np.array_equal(np.roll(uv[changed],-1,axis=1),base_uv[changed]))
        return dict(source=source,misbound=changed.tolist(),actual=uv[changed].tolist(),
                    raw_uv=base_uv[changed].tolist(),all_other_loops_equal=True)
    assert not changed.size
    uv=uv*fp.SIZE
    main_mat=mesh.materials[entry["material_slot"]]
    users=[o for o in scene.objects if o.type=="MESH" and o!=skin]
    assert len(users)==1
    other=users[0]
    extra_mesh=other.data
    extra_mesh.calc_loop_triangles()
    image_user=main_mat in list(extra_mesh.materials)
    extra_points=fp.column(extra_mesh.vertices,"co")
    extra_matrix=np.asarray(other.matrix_world)
    extra_triangles=np.array([list(t.vertices) for t in extra_mesh.loop_triangles])
    world_points=extra_points.astype(float)@extra_matrix[:3,:3].T+extra_matrix[:3,3]
    assert len(extra_triangles)==2
    cameras=json.loads((fp.HIST/"INPUT.json").read_bytes())["expression_repair"]["observation"]["cameras"]
    cells=sorted({(x,fp.SIZE-1-y) for x,y in [r["texel_top"] for r in truth["pieces"]]})
    common=dict(blend=source,other=other.name,second_atlas_owner=image_user,extra_vertices=world_points.tolist(),
                extra_triangles=extra_triangles.tolist())
    if case=="shared":
        assert image_user
        indices=np.array([list(t.loops) for t in extra_mesh.loop_triangles])
        mapped=fp.column(extra_mesh.uv_layers.active.uv,"vector").astype(float)[indices]*fp.SIZE
        touched=sorted({(x,fp.SIZE-1-y) for k,y,x in fp.all_pairs(mapped,cells) if fp.clipping(mapped[k],x,y)})
        assert len(touched)==len(cells)
        return dict(common,uv_mapped=mapped.tolist(),shared_cells=touched)

    assert not image_user
    records={}
    for key,camera in cameras.items():
        back=np.asarray(camera["world_camera"])[:3,2]
        project=fp.frame(fp.exact(back))
        blockers=[list(map(project,fp.exact_face(extra_points,extra_matrix,t))) for t in extra_triangles]
        overlaps=[]
        casts=[]
        for row in truth["pieces"]:
            f=row["face"]
            tri=fp.exact_face(points,matrix,faces[f])
            poly=[fp.evaluate(tri,tuple(fp.Q(v) for v in b)) for b in row["barycentric"]]
            d=[project(z) for z in poly]
            p,q,r=map(project,tri)
            den=fp.det(p,q,r)
            for index,b in enumerate(blockers):
                actual_overlap=fp.intersection(b,d)
                if not actual_overlap:
                    continue
                delta=[z[2]-fp.dot([fp.det(q,r,z),fp.det(r,p,z),fp.det(p,q,z)],(p[2],q[2],r[2]))/den for z in actual_overlap]
                if max(delta)>0:
                    overlaps.append(dict(texel=row["texel_top"],face=f,occluder_triangle=index,corners=len(delta),
                                         min_depth_projected=float(min(delta)),max_depth_projected=float(max(delta))))
            x,y=row["texel_top"]
            casts.append(fp.verify_ray(skin,graph,camera,row["centre"],f,np.asarray(tri,dtype=float),uv[f],x,fp.SIZE-1-y))
        missed=[o for o in casts if o["owner"]!=skin.name]
        records[key]=dict(blocking_pieces=overlaps,occluded_centres=missed,total_centre_rays=len(casts))
    front={tuple(t["texel"]) for t in records["front"]["blocking_pieces"]}
    assert len(front)==1 and not records["oblique"]["blocking_pieces"] and not any(
        v["occluded_centres"] for v in records.values()),records
    return dict(common,views=records,blocked_top_left=sorted(front))


if __name__=="__main__":
    if "--" in sys.argv:
        import bpy
        folder=Path(sys.argv[sys.argv.index("--")+1]).parent
        truth=json.loads((FIX/"ORDER_001/TRUTH.json").read_bytes())
        controls=json.loads((ROOT/"source/controls_001/PUBLIC.json").read_bytes())["cases"]
        for name in ("shared","foreground","wrong_uv"):
            save(folder/(name+".json"),open_scope(name,controls[name],truth))
    else:
        folder=(FIX/sys.argv[1]).resolve()
        assert folder.parent==FIX
        folder.mkdir()
        job=folder/"JOB.json"
        save(job,dict(procedure="independent_additional_owners_and_layer_order",
                      order_sha256=sha256((FIX/"ORDER_001/TRUTH.json").read_bytes()).hexdigest()))
        run(folder,Path(__file__).resolve(),[job])
