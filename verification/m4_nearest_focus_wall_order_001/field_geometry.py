"""Check the saved Blender mesh, ordered rims and actual rays in this batch."""
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PRIOR=ROOT.parent/"M4-NEAREST-FOCUS-OBLIQUE-CHANNEL-001"/"review/admin"
assert sha256((PRIOR/"native_proof.py").read_bytes()).hexdigest()=="c2908a505bab21cb03d70fd2dbb8ddae23df4a7a497ea0d0933321baf01a9090"
sys.path.insert(0,str(PRIOR))
from native_proof import read,mesh_triangles,centroid,hit,vec,topology,cyclic,ears,lattice,prove_witness,pixel_crossings
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-SIDE-CHANNEL-001/review/admin"))
from INDEPENDENT_ORACLE import prove_missing_notch,load_kernel

def native_geometry():
    fixture=ROOT/"preflight/fixture"
    objects={o["name"]:o for o in read(fixture/"CURRENT_SOURCE.json")["objects"]}
    assert all(o["native"]==o["evaluated"] for o in objects.values())
    triangles={n:mesh_triangles(o) for n,o in objects.items()}
    cert=read(fixture/"TRUTH.json")["cases"]
    geom={}
    for q in read(fixture/"REQUESTS.json"):
        label=q["label"]
        case="s3" if label in ("s3_WARM","s3_NO_IMAGE") else label
        query=q["arguments"]["query"]
        target=query["objects"][0]["name"]
        ref=query["focus"]["task_region"]["reference"]["name"]
        faces=triangles[target]
        reference,=triangles[ref]
        axis,=(i for i in range(3) if len({p[i] for p in reference})==1 and all(len({p[i] for p in f})==1 for f in faces))
        offsets=[reference[0][axis]-f[0][axis] for f in faces]
        assert abs(offsets[0])==Q(1,4)<abs(offsets[1])
        unit=tuple((1 if offsets[0]>0 else -1) if i==axis else 0 for i in range(3))
        assert hit(centroid(reference),tuple(-s for s in unit),faces[0])==Q(1,4)
        obstacles=[(n,i,t) for n,fs in triangles.items() if objects[n]["visible"] for i,t in enumerate(fs) if (n,i)!=(target,0)]
        g=geom[label]={"target":target,"reference":ref,"axis":axis,"unit":unit,"triangles":triangles,"obstacles":obstacles,"sections":[]}
        if case not in ("s3","s3_REVERSED","k5"):
            continue
        orig=read(fixture/"sealed_holdout"/(case+".json"))
        raw_shell=orig["capture"]["meshes"][2]
        shell=target.replace("Piece","Shell")
        for m in orig["capture"]["meshes"]:
            current=objects[target.replace("Piece",m["name"])]
            measured=current["evaluated"]
            verts=np.asarray(m["vertices"],np.float32).astype(float)
            matrix=np.asarray(current["matrix_world"])
            assert np.array_equal(verts,measured["vertices_local_m"]) and m["faces"]==measured["triangles"]
            assert np.array_equal(verts@matrix[:3,:3].T+matrix[:3,3],measured["vertices_world"])
        local=(np.asarray(raw_shell["vertices"])-orig["origin"])@orig["rotation"]
        actual=objects[shell]["evaluated"]["vertices_world"]
        edges=topology(raw_shell)
        actual_local_rings=[]
        for section in orig["sections"]:
            indices=[]
            for p in section["local_ring_xyz"]:
                ix,=np.where(np.max(np.abs(local-p),axis=1)<1e-11)[0]
                indices.append(int(ix))
            assert all(tuple(sorted(edge)) in edges for edge in cyclic(indices))
            ring=[vec(actual[i]) for i in indices]
            g["sections"].append({"source_ids":indices,"points":ring,"faces":ears(ring,axis)})
            assert np.array_equal(matrix[:3,:3],np.eye(3))
            reverted=(np.asarray([actual[i] for i in indices])-matrix[:3,3]-orig["origin"])@orig["rotation"]
            actual_local_rings.append([vec(p) for p in reverted])
        diagnostic=cert[case]["independent_nominal_direction"]
        if diagnostic:
            d=vec(diagnostic)
            g["calibrated_clear"]=sum(all(hit(p,d,t) is None for _,_,t in obstacles) for p in lattice(faces[0]))
            assert g["calibrated_clear"]>=1
        if case=="k5":
            kernel=load_kernel(PRIOR.parents[1]/"public/INDEPENDENT_WALL_PROBE.py")
            g["blocked"]=prove_missing_notch(kernel,actual_local_rings)
    return geom

if __name__=="__main__":
    data=native_geometry()
    print([(n,v.get("calibrated_clear"),v.get("blocked")) for n,v in data.items()])
