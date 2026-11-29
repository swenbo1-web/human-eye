"""Verify rays using only current meshes and ordered mouth edges, including partially visible sources."""
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path
from time import perf_counter_ns
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from channel_holdouts import HERE, ROOT, prev, packed, twice_area
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin"))
from certificate_recheck import walls, closed_pairs
from exact_surfaces import read, sub, dot, cross

def clip(poly, a, b, c):
    """Intersect a convex 2D polygon with the closed half plane a*x+b*y<=c."""
    if not poly:return []
    result=[]
    p=poly[-1];h=c-a*p[0]-b*p[1]
    for q in poly:
        k=c-a*q[0]-b*q[1]
        if (h<0)!=(k<0):
            result.append(tuple(x+h/(h-k)*(y-x) for x,y in zip(p,q)))
        if k>=0:result.append(q)
        p,h=q,k
    return list(dict.fromkeys(result))

def project(window,target,dim):
    # A polygon in (point coordinate, camera slope). Keep every section as a half plane.
    p0,p1=min(p[dim] for p in target),max(p[dim] for p in target)
    z, (l,h)=window[0][0],window[0][dim+1]
    d0,d1=(l-p1)/z,(h-p0)/z
    poly=[(p0,d0),(p1,d0),(p1,d1),(p0,d1)]
    max_vertices=4
    for r in window:
        z,(l,h)=r[0],r[dim+1]
        poly=clip(clip(poly,1,z,h),-1,-z,-l)
        max_vertices=max(max_vertices,len(poly))
        if not poly:break
    return (min(p[0] for p in poly),max(p[0] for p in poly)) if poly else None,max_vertices

def pane(old, current, faces, used, incidence):
    for a,b in closed_pairs([(0,0),(1,0),(1,1),(0,1)]):
        cyclic=[old[a],old[b],current[b],current[a]]
        corners=set(cyclic)
        matches={j for v in corners for j in incidence[v] if set(faces[j])<=corners}
        assert len(matches)==2 and not matches&used
        one,two=(set(faces[j]) for j in matches)
        shared=one&two
        assert one|two==corners and shared in ({cyclic[0],cyclic[2]},{cyclic[1],cyclic[3]})
        used.update(matches)

def camera(target,shell,path):
    verts=[tuple(map(F,p)) for p in shell["vertices"]]
    tri=[tuple(map(F,target["vertices"][i])) for i in target["faces"][0]]
    ref=tri[0]
    near,far=path["near_vertex_indices"],path["far_vertex_indices"]
    assert len(near)==len(far)==4
    a,b,opposite,d=[verts[i] for i in near]
    e,f=sub(b,a),sub(d,a)
    assert sub(opposite,a)==tuple(i+j for i,j in zip(e,f))
    n=cross(e,f)
    if dot(n,sub(verts[far[0]],a))<0:n=tuple(-v for v in n)
    n2=dot(n,n);det=dot(e,e)*dot(f,f)-dot(e,f)**2
    assert n2>0 and det>0
    def coords(p):
        v=sub(p,ref);ve,vf=dot(v,e),dot(v,f)
        return ((ve*dot(f,f)-vf*dot(e,f))/det,(vf*dot(e,e)-ve*dot(e,f))/det,dot(v,n)/n2)
    ts=[coords(p) for p in tri]
    assert all(p[2]==0 for p in ts)
    target2=[p[:2] for p in ts]
    area=twice_area(target2)
    assert area>0
    rows=walls(shell,near,far)
    incidence=defaultdict(set)
    for i in rows:
        for j in shell["faces"][i]:incidence[j].add(i)
    by_depth=defaultdict(dict)
    for j in incidence:
        x,y,z=coords(verts[j])
        assert (x,y) not in by_depth[z]
        by_depth[z][x,y]=j
    levels=sorted(by_depth)
    assert 0<levels[0] and len(levels)<=96
    assert set(near)==set(by_depth[levels[0]].values()) and set(far)==set(by_depth[levels[-1]].values())
    used=set();prior=None;window=[]
    for z in levels:
        ring=by_depth[z]
        xs,ys=[sorted({p[k] for p in ring}) for k in (0,1)]
        assert len(xs)==len(ys)==2 and len(ring)==4
        corners={(i,j):ring[x,y] for i,x in enumerate(xs) for j,y in enumerate(ys)}
        if prior:pane(prior,corners,shell["faces"],used,incidence)
        prior=corners
        window.append((z,xs,ys))
    assert used==rows
    slope=[];patch=target2.copy();projections=[];peaks=[]
    for dim in (0,1):
        p0,p1=min(p[dim] for p in target2),max(p[dim] for p in target2)
        slope.append((max((r[dim+1][0]-p0)/r[0] for r in window),min((r[dim+1][1]-p1)/r[0] for r in window)))
        projection,peak=project(window,target2,dim)
        projections.append(projection);peaks.append(peak)
        if projection:
            l,h=projection
            dx,dy=int(dim==0),int(dim==1)
            patch=clip(clip(patch,dx,dy,h),-dx,-dy,-l)
        else:patch=[]
    share=twice_area(patch)/area if patch else F(0)
    whole=all(lo<hi for lo,hi in slope)
    result=dict(class_name="whole_face" if whole else ("partial_face" if share else "closed"),
        face_fraction=share,layers=len(levels),strips_checked=len(used),orthogonal=dot(e,f)==0,
        maximum_polygon_vertices=peaks,projected_source_intervals=projections,
        source_patch_coordinate_frame=[e,f,n],full_slope_intervals=slope)
    if share==0:return None,packed(result)
    c=[sum(p[i] for p in patch)/len(patch) for i in (0,1)]
    if not whole:
        slope=[(max((r[i+1][0]-c[i])/r[0] for r in window),min((r[i+1][1]-c[i])/r[0] for r in window)) for i in (0,1)]
    assert all(l<h for l,h in slope)
    u,v=[(l+h)/2 for l,h in slope]
    ray=tuple(k+u*x+v*y for k,x,y in zip(n,e,f))
    # Visible-source fraction for this particular direction, before unrelated external occluders.
    fixed=target2.copy()
    for z,xb,yb in window:
        fixed=clip(clip(fixed,1,0,xb[1]-z*u),-1,0,z*u-xb[0])
        fixed=clip(clip(fixed,0,1,yb[1]-z*v),0,-1,z*v-yb[0])
    fixed_share=twice_area(fixed)/area
    assert 0<fixed_share<=share
    result.update(direction_world=ray,source_fraction_this_direction=fixed_share)
    return ray,packed(result)

def verify_layer_control():
    # Exact elimination by half-plane clipping has an independent brute inequality
    # checker in channel_holdouts.py. Here the rays are recomputed off the mesh.
    declared=read(HERE/"EXACT_RAY_WINDOWS.json")
    report={}
    h=prev.harness(HERE)
    for case in declared:
        data=read(HERE/"holdout_inputs"/(case+".json"))
        p=read(HERE/"holdout_runs/A"/case/"PRODUCER.json")
        paths=p["stages"]["focus_view_direction_selection"].get("channel_throat",{}).get("paths",[])
        if not paths:
            assert p["facts"]["focus"]["sample"]["selected_surface_pixels"]>=16
            report[case]={"state":"other_baseline_direction_already_succeeded"}
            continue
        path,=paths
        t,s=data["capture"]["meshes"][0],data["capture"]["meshes"][path["object_index"]]
        start=perf_counter_ns()
        direction,r=camera(t,s,path)
        r["diagnostic_calculation_ms"]=(perf_counter_ns()-start)/1e6
        assert r["face_fraction"]==declared[case]["feasible_source_area_fraction"]
        assert r["class_name"]==declared[case]["class_name"]
        r["extra_rasters"]=0
        if direction:
            folder=HERE/"mesh_proposed"/case
            folder.mkdir(parents=True,exist_ok=False)
            h.runner.calibrate(dict(data,clear_direction_world=list(map(float,direction))),folder)
            cal=read(folder/"CALIBRATION.json");pix=cal["sample"]["sampled_pixel"];fr=cal["frame"]
            rc=[pix["row"],pix["column"]]
            checked=h.checks.verify_frame(folder,data["capture"],fr,"Piece",0,rc)
            assert checked["selected_pixels"]==cal["sample"]["selected_surface_pixels"]>=16
            assert cal["work"]["raster_completed"]==1
            checked["ray"]=h.check_section_hits(data,fr,rc)
            r["extra_rasters"]=1;r["frame"]=checked
        report[case]=r
    h.runner.write(HERE/"MESH_ONLY_RAYS.json",report)
    print([(k,v.get("class_name"),v.get("frame",{}).get("selected_pixels"),v.get("face_fraction")) for k,v in report.items()])
if __name__=="__main__":
    sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
    import human_eye_plugin.source_region as installed
    assert Path(installed.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())
    verify_layer_control()
