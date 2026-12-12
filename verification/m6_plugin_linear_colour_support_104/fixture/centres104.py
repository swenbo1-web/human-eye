"""Trace the zero-padding interior witness and independently bound its native UV reconstruction error."""
import sys
import json
from pathlib import Path
from hashlib import sha256
from time import perf_counter

import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from full104 import FIX, REGISTERED, run, save, decode, Q, proof_ray


def measure(root,entry,character):
    import bpy
    import footprint102 as fp
    start=perf_counter()
    support=FIX/"ORDER_001"/(character+"_Linear.json")
    frozen=json.loads(support.read_bytes())
    model=decode(entry["blend"])
    assert entry["blend"]==frozen["registration"]["input"]
    bpy.ops.wm.open_mainfile(filepath=str(model),load_ui=False)
    owner=bpy.context.scene.objects[entry["object_name"]]
    mesh=owner.data
    graph=bpy.context.evaluated_depsgraph_get()
    faces=fp.column(mesh.polygons,"vertices")
    points=fp.column(mesh.vertices,"co")
    matrix=np.asarray(owner.matrix_world)
    size=fp.SIZE=frozen["registration"]["dimension"]
    fp.EPS=Q(1,2)
    uv=fp.column(mesh.uv_layers.active.uv,"vector").astype(float).reshape(-1,3,2)*size
    rows=[]
    rejected=set(map(tuple,frozen["rejected"]))
    maximum_error=0.
    minimum_weight=1.
    for piece in frozen["parts"]:
        f=piece["face"]
        x,y=piece["texel_top"]
        native=fp.clipping(uv[f],x,size-1-y)
        row=dict(texel_top=[x,y],face=f,rays={},issues=[])
        if not native:
            row["issues"].append("guard_only")
        else:
            bary=tuple(sum(c)/len(native) for c in zip(*native))
            tri=fp.exact_face(points,matrix,faces[f])
            centre=fp.evaluate(tri,bary)
            aim=np.asarray(bary,float)@uv[f]
            row.update(centre=list(map(float,centre)),uv_bottom=aim.tolist(),barycentric=list(map(str,bary)))
            for label,camera in entry["views"].items():
                r=proof_ray(fp,owner,graph,camera,centre,f,np.asarray(tri,float),uv[f],x,size-1-y,True)
                row["rays"][label]=r
                if r["reason"] is not None:
                    row["issues"].append(r["reason"])
                if "target_weight" in r:
                    delta=float(np.abs(aim-r["uv_bottom"]).max())/size
                    maximum_error=max(maximum_error,delta)
                    minimum_weight=min(minimum_weight,r["target_weight"])
                    r["uv_Linf"]=delta
                    if delta>2**-20:
                        row["issues"].append("native_uv_over_margin")
        if row["issues"]:
            rejected.add((x,y))
        rows.append(row)
    proof={"geometry":sha256(support.read_bytes()).hexdigest(),"character":character,
           "max_uv_Linf":maximum_error,"min_weight":minimum_weight,"rejected":sorted(rejected),
           "n":len(rows),"elapsed_s":perf_counter()-start}
    print(proof)
    save(root/(character+".json"),{**proof,"observations":rows})


if __name__=="__main__":
    if "--" in sys.argv:
        job=Path(sys.argv[sys.argv.index("--")+1])
        book=json.loads(decode(json.loads(job.read_bytes())).read_bytes())
        for name,key in (("artec","cases"),("lee","lee")):
            measure(job.parent,book[key]["texture"],name)
    else:
        root=(FIX/sys.argv[1]).resolve()
        assert root.parent==FIX
        root.mkdir()
        job=root/"JOB.json"
        save(job,dict(path=str(REGISTERED),sha256=sha256(REGISTERED.read_bytes()).hexdigest()))
        run(root,Path(__file__).resolve(),[job])
