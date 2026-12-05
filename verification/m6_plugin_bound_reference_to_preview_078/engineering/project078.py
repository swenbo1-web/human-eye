"""Verify a near-view pick against all frozen native triangles, outside model inputs."""
from pathlib import Path

import numpy as np

from check078 import ensure, pin, put, read, prior


def camera(view):
    matrix=np.asarray(view["world_camera"],dtype=float)
    side=view["full_resolution"][0]
    return matrix[:3,3],matrix[:3,:3],side,float(view["scale"])/side


def project(world, view):
    origin,rotation,side,mm_per_pixel=camera(view)
    projected=(world-origin) @ rotation
    return np.column_stack((side/2+projected[:,0]/mm_per_pixel,
                            side/2-projected[:,1]/mm_per_pixel,
                            -projected[:,2]))


def first(points, pixel):
    x0,y0,z0=points[:,0].T
    ax,ay,az=(points[:,1]-points[:,0]).T
    bx,by,bz=(points[:,2]-points[:,0]).T
    dx,dy=np.asarray(pixel)[:,None]-points[:,0,:2].T
    den=ax*by-ay*bx
    with np.errstate(divide="ignore",invalid="ignore"):
        s=(dx*by-dy*bx)/den
        t=(ax*dy-ay*dx)/den
    depth=z0+np.where(np.isfinite(s),s,0)*az+np.where(np.isfinite(t),t,0)*bz
    selected=np.where((abs(den)>1e-14)&(s>=-1e-8)&(t>=-1e-8)&(s+t<=1+1e-8)&(depth>0),
                      depth,np.inf)
    face=int(np.argmin(selected))
    ensure(np.isfinite(selected[face]),"No independently visible triangle")
    return face,[float(1-s[face]-t[face]),float(s[face]),float(t[face])]


def pair(leaf, sources, initial):
    surfaces={}
    for alias,gallery in sources.items():
        raw=gallery["native"]
        ensure(pin(Path(raw["path"]))==raw,"Frozen native source changed")
        with np.load(raw["path"],allow_pickle=False) as data:
            world=data["world"]
            tris=data["triangles"]
            surfaces[alias]={"world":world,"tris":tris,"front":project(world,gallery["views"]["front"])[tris],
                             "near":project(world,gallery["views"]["right_near"])[tris]}
    original_triangle, _=first(surfaces["current"]["front"],initial)
    expression=read(prior.PAST/"artec_input/INPUT.json")["expression_repair"]
    licensed=set(expression["licensed"])
    selected={}
    offsets=((5,-4),(6,0),(0,5),(-5,2),(8,-6),(9,0),(0,9),(-9,0))
    for dx,dy in offsets:
        pixel=[initial[0]+dx,initial[1]+dy]
        current, bc=first(surfaces["current"]["front"],pixel)
        history, ref_bc=first(surfaces["historical"]["front"],pixel)
        if current==original_triangle or not set(surfaces["current"]["tris"][current])<=licensed:
            continue
        pairs={}
        for label,face,weights in (("current",current,bc),("historical",history,ref_bc)):
            item=surfaces[label]
            p=np.asarray(weights)@item["world"][item["tris"][face]]
            near_pixel=project(p[None,:],sources[label]["views"]["right_near"])[0,:2].tolist()
            near_face,near_bc=first(item["near"],near_pixel)
            near_world=np.asarray(near_bc)@item["world"][item["tris"][near_face]]
            copied_face,copied_bc=first(item["near"],pixel)
            copied_world=np.asarray(copied_bc)@item["world"][item["tris"][copied_face]]
            if face!=near_face or float(np.linalg.norm(near_world-p))>.000002:
                break
            pairs[label]={"front_pixel":pixel,"near_pixel":near_pixel,"triangle":face,"world":p.tolist(),
                          "native_vertices":item["tris"][face].tolist(),"barycentric":weights,
                          "copied_pixel_wrong_triangle":copied_face,
                          "copied_pixel_error_mm":float(np.linalg.norm(copied_world-p))*1000}
        if len(pairs)==2:
            selected=pairs
            break
    ensure(len(selected)==2,"No licensed additional near-view pair")
    put(leaf/"INDEPENDENT_MULTI_VIEW_PICK_QA_ONLY.json",{
        "purpose":"Isolated engineering; not model input",
        "method":"Independent nearest positive intersection over all frozen native triangles after projecting each actual view",
        "original_triangle":original_triangle,"different_selected_material_points":selected,
        "sources":{name:data["native"] for name,data in sources.items()}})
    return selected
