"""Test observability inside the binary32 rounding cell at the three unresolved poses."""
from fractions import Fraction as Q
from itertools import product
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from qualify import frozen_source, take_pose
from profiles import load_context
from cold import contacts


def determinant(points):
    a,b,c,p=[[Q(float(s)) for s in row] for row in points]
    u,v,w=[[j-i for i,j in zip(a,t)] for t in (b,c,p)]
    return (u[1]*v[2]-u[2]*v[1])*w[0]+(u[2]*v[0]-u[0]*v[2])*w[1]+(u[0]*v[1]-u[1]*v[0])*w[2]


def orientation4(pts):
    a,b,c,p=pts
    u,v,w=[[x-y for x,y in zip(q,a)] for q in (b,c,p)]
    return (u[1]*v[2]-u[2]*v[1])*w[0]+(u[2]*v[0]-u[0]*v[2])*w[1]+(u[0]*v[1]-u[1]*v[0])*w[2]


def interval_control(local,ids,transform,hit,ctx):
    stored=local[ids].astype(np.float32)
    base=stored.astype(float)
    endpoints=[(base+np.nextafter(stored,d).astype(float))*.5 for d in (np.float32(-np.inf),np.float32(np.inf))]
    grid=max(float(x).as_integer_ratio()[1] for layer in endpoints for x in layer.flat)
    corners=[]
    for i in range(4):
        corners.append([tuple(int(endpoints[bit][i,j]*grid) for j,bit in enumerate(bits))
                        for bits in product(range(2),repeat=3)])
    ranges=[(orientation4(ps),ps) for ps in product(*corners)]
    low,high=min(ranges),max(ranges)
    readings=[]
    for value,corner in (low,high):
        inside=base+.99*(np.asarray(corner,dtype=float)/grid-base)
        assert np.array_equal(inside.astype(np.float32),stored)
        w=hit["coordinates"].copy()
        w[ids]=inside@transform[:3,:3].T+transform[:3,3]
        pairs,gap=contacts(w,hit["tri"],ctx[3]["sleeve"],ctx[3]["arm"])
        readings.append(dict(closed_cell_extremum=str(Q(value,grid**3)),interior_sign=int(np.sign(float(determinant(inside)))),
                             registered_crossings=len(pairs),gap_mm=gap))
    return dict(exact_extremal_cases=len(ranges),same_orientation_for_all_four_rounding_cells=bool(low[0]*high[0]>0),
                interior_witnesses=readings)


def run():
    from human_eye_plugin import posed_garment_contact_native as native
    from human_eye_plugin.posed_garment_repair_skin import world_maps
    spec,ctx,rig,packet,v=load_context()
    source=json.loads((HERE/"PROFILES.json").read_bytes())
    rows=[]
    for t in source["known_marginal"]:
        hit=take_pose(ctx,t)
        meshes,_,_=native._pose(ctx[1],ctx[2])
        mesh=meshes["sleeve"]
        transform=mesh["matrix"]
        local=mesh["points"]
        original=local[v].astype(np.float32)
        assert np.array_equal(original,local[v])
        arm_ids={w["arm"]["triangle"] for w in hit["witnesses"] if w["relation"]=="numerically_marginal_intersection"}
        arm_triangle,=arm_ids
        tri=mesh["triangles"][arm_triangle]
        face=hit["coordinates"][tri]
        d=world_maps(ctx[1]["sleeve"],rig,{v})[v]@np.array(packet["proposal"]["displacements"][str(v)])
        normal=np.cross(face[1]-face[0],face[2]-face[0])
        normal/=np.linalg.norm(normal)
        if normal@d<0:
            normal=-normal
        grad=normal@transform[:3,:3]
        versions={}
        for sign,label in ((0,"as_stored"),(1,"outward_in_cell"),(-1,"inward_in_cell")):
            infinity=np.where(sign*grad>=0,np.inf,-np.inf).astype(np.float32)
            step=np.nextafter(original,infinity).astype(float)-original
            local_p=original.astype(float)+(.49 if sign else 0.)*step
            assert local_p.astype(np.float32).tobytes()==original.tobytes()
            new=hit["coordinates"].copy()
            new[v]=local_p@transform[:3,:3].T+transform[:3,3]
            pairs,gap=contacts(new,hit["tri"],ctx[3]["sleeve"],ctx[3]["arm"])
            exact=determinant([*local[tri],local_p])
            versions[label]=dict(signed_mm=float((new[v]-face[0])@normal)*1000,
                                 displacement_mm=float(np.linalg.norm(new[v]-hit["coordinates"][v]))*1000,
                                 native_plane_determinant=str(exact),pairs=len(pairs),gap_mm=gap)
        interval=interval_control(local,np.array([*tri,v]),transform,hit,ctx)
        rows.append(dict(frame=t,arm_triangle=arm_triangle,vertex=v,encoded_native_xyz_little_endian=original.tobytes().hex(),
                         same_binary32_for_all=True,versions=versions,four_vertex_orientation=interval))
    return dict(source_sha256=spec["blend"]["sha256"],rows=rows,
                scope="Alternative real positions within the same storage rounding cell. Evidence about numerical sensitivity only. Bytes uniquely specify the actual evaluated digital surface.")


if __name__=="__main__":
    with frozen_source():
        report=run()
    (HERE/"ROUNDING.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
