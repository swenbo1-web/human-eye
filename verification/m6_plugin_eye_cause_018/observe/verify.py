"""Offline independent source-hit and grouped/atom equivalence checks for an 018 pair."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    payload=path.read_bytes()
    return {"path":str(path),"bytes":len(payload),"sha256":sha256(payload).hexdigest()}


def rgb(path):
    with Image.open(path) as source:
        return np.asarray(source.convert("RGB"))


def project(cam,pixel):
    matrix = np.asarray(cam["matrix_world"],dtype=np.float64)
    width,height = cam["resolution"]
    unit = cam["ortho_scale"] / width
    x,y = pixel
    start = matrix[:3,3] + unit*((x+.5-width/2)*matrix[:3,0]+(height/2-y-.5)*matrix[:3,1])
    return start, -matrix[:3,2]


def first_depth(arrays,prefix,origin,direction):
    world=arrays[prefix+"world"]
    triangles=arrays[prefix+"triangles"]
    if not len(triangles):
        return np.empty(0)
    a,b,c=world[triangles].transpose(1,0,2)
    ab,ac=b-a,c-a
    cross=np.cross(direction,ac)
    eps=1e-11
    divisor=np.einsum("ij,ij->i",ab,cross)
    reciprocal=np.divide(1,divisor,out=np.zeros_like(divisor),where=np.abs(divisor)>eps)
    delta=origin-a
    u=np.einsum("ij,ij->i",delta,cross)*reciprocal
    w=np.cross(delta,ab)
    v=(w @ direction)*reciprocal
    d=np.einsum("ij,ij->i",ac,w)*reciprocal
    valid=(reciprocal!=0)&(u>=-1e-7)&(v>=-1e-7)&(u+v<=1+1e-7)&(d>0)
    return np.where(valid,d,np.inf)


def orientation(hit,data,prefix):
    tri=hit["source_triangle"]
    pts=data[prefix+"world"][data[prefix+"triangles"][tri]]
    bary=np.asarray(hit["barycentric"])
    native_n=data[prefix+"corner_world"][data[prefix+"loops"][tri]]
    normal=np.cross(pts[1]-pts[0],pts[2]-pts[0])
    shade=bary @ native_n
    assert np.array_equal(data[prefix+"triangles"][tri],hit["source_vertices"])
    assert np.array_equal(data[prefix+"loops"][tri],hit["source_corner_loops"])
    assert int(data[prefix+"polygons"][tri])==hit["source_polygon"]
    assert np.max(np.abs(normal/np.linalg.norm(normal)-hit["geometric_normal_world"]))<1e-10
    assert np.max(np.abs(shade/np.linalg.norm(shade)-hit["interpolated_shading_normal_world"]))<1e-10
    assert abs(bary.sum()-1.)<1e-10 and np.min(bary)>=-1e-4
    return float(np.linalg.norm(bary @ pts - hit["point_world"]))


def audit_witnesses(group):
    native=read(group/"NATIVE.json")
    rays=native["native_witnesses"]
    comparable=[]
    for ray in rays:
        if ray["status"]=="paired_visible_main_surface":
            comparable.append(ray)
        else:
            assert "current" not in ray and "reference" not in ray
    distances=[]
    normals=[]
    for archive in native["native_archives"]:
        file=group/archive["file"]
        with np.load(file,allow_pickle=False) as raw:
            # Load compressed NPZ arrays once for the repeated ray audit.
            arrays={key:raw[key] for key in raw.files}
        for ray in comparable:
            side=ray[archive["role"]]
            origin,direction=project(native["camera"],ray["pixel"])
            prefix=f"{archive['subject_archive_index']:02d}_"
            true=[first_depth(arrays,f"{i:02d}_",origin,direction) for i in range(archive["mesh_count"])]
            closest=min(np.min(d) for d in true if len(d))
            # mathutils BVH uses float32 camera and faces; NumPy independently preserves the float64 registration.
            source_d=true[archive["subject_archive_index"]][side["source_triangle"]]
            distances.append(max(abs(source_d-closest),abs(source_d-side["depth_world"])))
            normals.append(orientation(side,arrays,prefix))
    assert max(distances,default=0.)<=1.0e-5
    assert max(normals,default=0.)<=4.0e-6
    for ray in comparable:
        measured=native["world_unit_to_m"]*(ray["current"]["depth_world"]-ray["reference"]["depth_world"])
        assert abs(measured-ray["current_minus_reference_view_depth_m"])<1e-12
    return {"registered_pixels":len(rays),"paired_first_hits":len(comparable),
            "recomputed_actual_native_rays":len(distances),"max_original_depth_error_world":max(distances,default=0.),
            "max_named_barycentric_position_error_world":max(normals,default=0.)}


def audit_pair(grouped, atoms):
    b=read(grouped/"NATIVE.json")
    a={key:read(path/"NATIVE.json") for key,path in atoms.items()}
    assert all(q["native_witnesses"]==b["native_witnesses"] and q["camera"]==b["camera"] for q in a.values())
    assert sum(q["render_count"] for q in a.values())==b["render_count"]
    assert all(q["current_scene_restored"] and q["read_case_owned"] for q in (*a.values(),b))
    assert all(q["native_archives"]==b["native_archives"] for key,q in a.items() if key in ("normals","surface"))
    frames=[]
    for key,value in a.items():
        for role,image in value["frames"].items():
            assert b["frames"][role]["geometry"]==image["geometry"] and b["frames"][role]["lighting"]==image["lighting"]
            before,after=grouped/b["frames"][role]["file"],atoms[key]/image["file"]
            p,q=rgb(before),rgb(after)
            assert np.array_equal(p,q),role
            frames.append({"role":role,"decoded_rgb_equal":True,"B":pin(before),"A":pin(after),
                           "decoded_rgb_sha256":sha256(p.tobytes()).hexdigest()})
    return {"status":"pass","grouped":{"native":pin(grouped/"NATIVE.json"),"wall_ns":b["wall_ns"],"native_cpu_ns":b["cpu_ns"]},
            "atoms":{key:{"native":pin(path/"NATIVE.json"),"wall_ns":a[key]["wall_ns"],"native_cpu_ns":a[key]["cpu_ns"]}
                     for key,path in atoms.items()},
            "decoded_frames":frames,"shared_evidence":audit_witnesses(grouped),"raw_mcp_models":0}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path)
    cli.add_argument("receipt",type=Path)
    args=cli.parse_args()
    root=args.directory.resolve(strict=True)
    proof=audit_pair(root/"B-all",{key:root/f"A-{key}" for key in ("appearance","lighting","surface","normals")})
    with args.receipt.open("x",encoding="utf8",newline="\n") as dest:
        json.dump(proof,dest,ensure_ascii=False,allow_nan=False)
        dest.write("\n")
    print(proof["status"])
