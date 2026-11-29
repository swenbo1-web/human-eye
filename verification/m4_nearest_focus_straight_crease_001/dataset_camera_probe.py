"""Diagnostic camera construction for undeformed, parallel rectangular sections.
Inputs for proposing a direction are the selected source triangle, the current
shell mesh, and the two mouth loops already found in the unmodified A run.
"""
from collections import defaultdict
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from crease_holdouts import HERE,harness
from crease_certificates import old
from exact_surfaces import read,sub,dot,cross

def propose(shell,target,path):
    axis=tuple(map(Q,path["normal_world"]))
    along,=[i for i,x in enumerate(axis) if abs(x)==1]
    dims=[i for i in range(3) if i!=along]
    assert all(axis[d]==0 for d in dims)
    av=[tuple(map(Q,p)) for p in shell["vertices"]]
    tri=[tuple(map(Q,target["vertices"][i])) for i in target["faces"][0]]
    origin=tri[0]
    assert all(dot(sub(p,origin),axis)==0 for p in tri)
    rows=old.walls(shell,path["near_vertex_indices"],path["far_vertex_indices"])
    layers=defaultdict(list);checked=set()
    for j in {v for i in rows for v in shell["faces"][i]}:layers[dot(sub(av[j],origin),axis)].append(j)
    strict=[];relaxed=[];prior=None
    for z,ids in sorted(layers.items()):
        assert z>0 and len(ids)==4
        bounds=[(min(av[j][d] for j in ids),max(av[j][d] for j in ids)) for d in dims]
        corners={tuple(int(av[j][d]==high) for d,(lo,high) in zip(dims,bounds)):j for j in ids}
        assert set(corners)==set(product((0,1),repeat=2))
        assert all(all(av[j][d] in b for d,b in zip(dims,bounds)) for j in ids)
        if prior:
            for a,b in (((0,0),(1,0)),((1,0),(1,1)),((1,1),(0,1)),((0,1),(0,0))):
                quad={prior[a],prior[b],corners[a],corners[b]}
                pair={i for i in rows if set(shell["faces"][i])<=quad}
                assert len(pair)==2 and not checked&pair
                union=set().union(*(shell["faces"][i] for i in pair))
                assert union==quad
                p,q,s,t=[av[j] for j in (prior[a],prior[b],corners[b],corners[a])]
                assert dot(cross(sub(q,p),sub(s,p)),sub(t,p))==0
                checked.update(pair)
        prior=corners
        full=[];any_pt=[]
        for dim,(lo,high) in zip(dims,bounds):
            pmin,pmax=min(p[dim] for p in tri),max(p[dim] for p in tri)
            full.extend(((lo-pmin)/z,(high-pmax)/z))
            any_pt.extend(((lo-pmax)/z,(high-pmin)/z))
        strict.append(full);relaxed.append(any_pt)
    assert checked==rows
    bounds=lambda levels:[(max if i%2==0 else min)(v[i] for v in levels) for i in range(4)]
    whole,necessary=bounds(strict),bounds(relaxed)
    outcome={"sections_recovered":len(layers),"inner_sections":len(layers)-2,"wall_faces_verified":len(rows),
             "slope_axes_world":dims,"full_face_bounds":list(map(str,whole)),"any_point_necessary_bounds":list(map(str,necessary))}
    if any(necessary[i]>necessary[i+1] for i in (0,2)):
        return None,outcome|{"status":"incompatible_for_any_target_point"}
    if any(whole[i]>=whole[i+1] for i in (0,2)):return None,outcome|{"status":"unknown"}
    direction=list(axis)
    for i,d in enumerate(dims):direction[d]=(whole[2*i]+whole[2*i+1])/2
    return direction,outcome|{"status":"interior_of_whole_face_cone","direction_world_rational":list(map(str,direction))}
def main(site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.source_region as prod
    assert Path(prod.__file__).resolve().is_relative_to(site)
    out={}
    for where,k in ((HERE,"h13"),(HERE/"critical_section","v72")):
        h=harness(where)
        data=read(where/"holdout_inputs"/(k+".json"))
        prodrow=read(where/"holdout_runs/A"/k/"PRODUCER.json")
        path,=prodrow["stages"]["focus_view_direction_selection"]["channel_throat"]["paths"]
        assert path["state"]=="section_limit"
        mesh=data["capture"]["meshes"]
        direction,proof=propose(mesh[path["object_index"]],mesh[0],path)
        proof["software_rasters"]=0
        if direction is not None:
            folder=HERE/"camera_probe"/k;folder.mkdir(parents=True,exist_ok=False)
            # Calibrator accepts an explicit pose. The proposer above did not
            # receive the fixture's sections, clear-direction label, or any image.
            h.runner.calibrate(dict(data,clear_direction_world=list(map(float,direction))),folder)
            rec=read(folder/"CALIBRATION.json");fr=rec["frame"];pixel=rec["sample"]["sampled_pixel"]
            ij=[pixel["row"],pixel["column"]]
            checked=h.checks.verify_frame(folder,data["capture"],fr,"Piece",0,ij)
            assert checked["selected_pixels"]==rec["sample"]["selected_surface_pixels"]>=16
            checked["ordered_crossings"]=h.check_section_hits(data,fr,ij);proof["raster"]=checked
            proof["software_rasters"]=rec["work"]["raster_completed"];assert proof["software_rasters"]==1
        out[k]=proof
    assert out["h13"]["status"]=="interior_of_whole_face_cone" and out["v72"]["status"]=="incompatible_for_any_target_point"
    h.runner.write(HERE/"MESH_CAMERA_PROBE.json",out)
    print([(k,x["status"],x.get("raster",{}).get("selected_pixels")) for k,x in out.items()])
if __name__=="__main__":main(Path(sys.argv[1]))
