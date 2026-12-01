"""Freeze two near-contact safety fixtures on the separate Yunhex QA copy."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from run029 import ROOT, need, pin, put, read
from score029 import decoded


def freeze():
    proof=ROOT/"scoring/holdout/QUALITY.json"
    native=read(proof)
    stage=ROOT/"engineering/live_002/holdout/STAGE.json"
    endpoint=read(stage)
    origin=decoded(native["baseline_native"])
    end=decoded(native["actual_evaluated"])
    before,after=origin["world"],end["world"]
    mapped=origin["triangles"]
    eligible=np.any(np.any(before[mapped]!=after[mapped],axis=2),axis=1)
    watched=endpoint["candidate_prediction"]["target_evidence"]["points"]
    active=endpoint["current"]["target_evidence"]["points"]
    markers=tuple(np.asarray(p["current_world"]) for p in (*watched,*active))
    eyes=tuple(np.asarray(endpoint["candidate_prediction"]["target_evidence"]["cameras"][v]["world_camera"])[:3,2]
               for v in ("front","target_angle"))
    best=None
    for row in np.flatnonzero(eligible):
        idx=mapped[row]
        post=after[idx]
        pre=before[idx]
        ctr=post.mean(axis=0)
        a,b=post[1:]-post[0]
        n=np.cross(a,b)
        n0=np.cross(pre[1]-pre[0],pre[2]-pre[0])
        if min(np.linalg.norm(n),np.linalg.norm(n0))<=1e-10:
            continue
        n/=np.linalg.norm(n)
        n0/=np.linalg.norm(n0)
        rise=abs(float((ctr-pre[0])@n0))
        edge_lengths=[np.linalg.norm(post[i]-post[j]) for i,j in ((0,1),(1,2),(2,0))]
        altitude=np.linalg.norm(np.cross(a,b))/max(edge_lengths)
        gap=min(np.linalg.norm(np.cross(ctr-p,axis)) for p in markers for axis in eyes)
        d=min(rise/4,altitude/12,gap/10,.00005)
        q=(d,gap,rise,-int(row))
        if best is None or q>best[0]:
            best=(q,ctr,a/np.linalg.norm(a),n)
    need(best is not None and best[0][0] > 5e-7,"No separated physical stress geometry")
    (d,gap,rise,nrow),center,tangent,normal=best
    physical={"penetration": [center-d*tangent-d*normal,center+d*tangent-d*normal,center+d*normal],
              "unknown_contact": [center,center,center]}
    dst=ROOT/"physical_controls_001"
    dst.mkdir(exist_ok=False)
    scripts={}
    for name,coords in physical.items():
        positions=[x.tolist() for x in coords]
        script=dst/(name+".py")
        with script.open("x",encoding="utf8",newline="\n") as out:
            out.write("import bpy,json\n"
                      "scene=bpy.context.scene\n"
                      "mesh=bpy.data.meshes.new('QA029 endpoint witness')\n"
                      f"mesh.from_pydata({positions!r},[],[[0,1,2]])\n"
                      "mesh.update()\n"
                      "obj=bpy.data.objects.new('QA029 endpoint witness',mesh)\n"
                      "scene.collection.objects.link(obj)\n"
                      "bpy.context.view_layer.update()\n"
                      "print(json.dumps([list(v.co) for v in mesh.vertices]))\n")
        scripts[name]=pin(script)
    put(dst/"FROZEN.json",{"generated":scripts,"source":pin(proof),"positive_endpoint":pin(stage),
         "changed_face":-nrow,"center":center.tolist(),"primitive_radius_m":d,
         "visible_marker_ray_clearance_m":gap,"separation_from_original_face_plane_m":rise,
         "construction":"First maximize supported radius then ray clearance, original separation and lowest original face index. "
                        "Signed transverse triangle through this changed face for penetration. Repeated native coordinates "
                        "at the same location for degenerate unknown-contact. No changes to positive inputs."})


if __name__=="__main__":
    freeze()
