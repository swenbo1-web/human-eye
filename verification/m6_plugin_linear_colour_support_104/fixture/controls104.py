"""Independent complete screen coverage for the extra users and the controlled foreground."""
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
import sys
import json
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from full104 import ROOT,FIX,Q,save,run,proof_ray,decode
CONTROLS=ROOT/"source/CONTROLS.json"


def inspect(case,entry,originals):
    import bpy
    import footprint102 as fp

    bpy.ops.wm.open_mainfile(filepath=str(decode(entry["blend"])),load_ui=False)
    scene=bpy.context.scene
    actor=scene.objects[entry["object_name"]]
    extra,=[o for o in scene.objects if o.type=="MESH" and o!=actor]
    current=actor.data
    matrix=np.asarray(actor.matrix_world)
    points=fp.column(current.vertices,"co")
    faces=fp.column(current.polygons,"vertices")
    uv=fp.column(current.uv_layers.active.uv,"vector").reshape(-1,3,2).astype(float)*fp.SIZE
    base=originals["Linear"]["registration"]
    with np.load(decode(base["native"]),allow_pickle=False) as frozen:
        assert np.array_equal(points,frozen["points"]) and np.array_equal(matrix,frozen["world"])
        assert np.array_equal(faces,frozen["faces"]) and np.array_equal(uv.reshape(-1,2),frozen["uv"]*fp.SIZE)
    graph=bpy.context.evaluated_depsgraph_get()
    mesh=extra.data
    mesh.calc_loop_triangles()
    source_mat=current.materials[entry["material_slot"]]
    shares=source_mat in list(mesh.materials)
    assert shares==(case=="shared")
    alt=fp.column(mesh.vertices,"co")
    alt_matrix=np.asarray(extra.matrix_world)
    triangles=[fp.exact_face(alt,alt_matrix,t.vertices) for t in mesh.loop_triangles]
    assert len(triangles)==2
    geometry={"stationary_source_geometry_confirmed":True,"other":extra.name,"shares_material":shares,
              "source":entry["blend"],"other_triangles":[[list(map(float,v)) for v in t] for t in triangles]}
    if shares:
        indices=np.asarray([t.loops[:] for t in mesh.loop_triangles],int)
        atlas=fp.column(mesh.uv_layers.active.uv,"vector").astype(float)[indices]*fp.SIZE
        changed=[(x,fp.SIZE-1-y) for x,y in [row["top_left"] for row in originals["Linear"]["owners"]]]
        fp.EPS=Q(129,256)
        pairs=[(i,x,fp.SIZE-1-y) for i,y,x in fp.all_pairs(atlas,changed) if fp.clipping(atlas[i],x,y)]
        coverage=sorted({(x,y) for i,x,y in pairs})
        assert len(coverage)==len(changed)
        geometry.update(mapped_uv=atlas.tolist(),contributing_extra_pairs=pairs,shared_cells=coverage)
    findings={}
    for assumption,book in originals.items():
        fp.EPS=Q(1,256)+(Q(1,2) if assumption=="Linear" else 0)
        allpieces=[]
        for record in book["parts"]:
            x,y=record["texel_top"]
            face=record["face"]
            clipped=fp.clipping(uv[face],x,fp.SIZE-1-y)
            poly=[fp.evaluate(fp.exact_face(points,matrix,faces[face]),bar) for bar in clipped]
            assert np.array_equal(np.asarray(poly,float),record["xyz"])
            allpieces.append((record,poly))
        views={}
        for label,camera in entry["views"].items():
            project=fp.frame(fp.exact(np.asarray(camera["world_camera"])[:3,2]))
            front=[list(map(project,t)) for t in triangles]
            blocked=[]
            misses=[]
            for record,polygon in allpieces:
                face=record["face"]
                screen=list(map(project,polygon))
                material=fp.exact_face(points,matrix,faces[face])
                a,b,c=map(project,material)
                denominator=fp.det(a,b,c)
                for n,other in enumerate(front):
                    overlap=fp.intersection(other,screen)
                    gaps=[]
                    weights=[]
                    for v in overlap:
                        bary=[fp.det(b,c,v)/denominator,fp.det(c,a,v)/denominator,fp.det(a,b,v)/denominator]
                        depth=v[2]-fp.dot(bary,[a[2],b[2],c[2]])
                        gaps.append(depth)
                        sample=np.asarray(bary,float)@uv[face]
                        x,y=record["texel_top"]
                        weights.append(float(np.prod(np.maximum(0,1-np.abs(sample-[x+.5,fp.SIZE-y-.5])))))
                    if gaps and max(gaps)>=-Q(2e-6):
                        blocked.append(dict(face=face,texel_top=record["texel_top"],triangle=n,
                                            min_forward_m=float(min(gaps)),max_forward_m=float(max(gaps)),
                                            min_linear_weight=float(min(weights)),max_linear_weight=float(max(weights))))
                x,y=record["texel_top"]
                ray=proof_ray(fp,actor,graph,camera,record["centre"],face,np.asarray(material,float),uv[face],
                              x,fp.SIZE-1-y,assumption=="Linear")
                if ray["owner"]!=actor.name:
                    misses.append(dict(face=face,target=record["texel_top"],ray=ray))
            views[label]=dict(tested=len(allpieces),hits_other_at_centre=misses,blocking_fragments=blocked)
        findings[assumption]=views
    covered=sorted({tuple(row["texel_top"]) for report in findings["Linear"].values()
                    for row in report["blocking_fragments"]})
    return {**geometry,"views":findings,"blocked_linear":covered}


if __name__=="__main__":
    if "--" in sys.argv:
        job=Path(sys.argv[sys.argv.index("--")+1])
        cases=json.loads(decode(json.loads(job.read_bytes())).read_bytes())["cases"]
        original={kind:json.loads((FIX/name/("artec_"+kind+".json")).read_bytes()) for name,kind in (
            ("PRE_001","Closest"),("ORDER_001","Linear"))}
        for case in ("foreground","shared"):
            proof=inspect(case,cases[case],original)
            save(job.parent/(case+".json"),proof)
            print(case,proof["blocked_linear"])
            assert not any(v["blocking_fragments"] for v in proof["views"]["Closest"].values())
            assert not any(v["hits_other_at_centre"] for part in proof["views"].values() for v in part.values())
    else:
        folder=(FIX/sys.argv[1]).resolve()
        assert folder.parent==FIX
        folder.mkdir()
        job=folder/"JOB.json"
        save(job,dict(path=str(CONTROLS),sha256=sha256(CONTROLS.read_bytes()).hexdigest()))
        run(folder,Path(__file__).resolve(),[job])
