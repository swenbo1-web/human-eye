"""Build the single preregistered open-sheet case and its isolated public inputs."""

from collections import defaultdict, deque
import hashlib
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from engine import artifact, build, read_blend, edit, render
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

CYCLE = "M6-CONSTRAINED-REPAIR-015"
BASE = "d42bd2a8a5f30474236297fe4ec70854031eb5a7"
PRIVATE = HERE / "private"
ACQ = PRIVATE / "acquisition"
TRUTH = PRIVATE / "truth"
ARCHIVE_SHA = "6b77ac6105b8e86460bd50b02dca304d2ff2671aaa9ad79ba6a4602df8013e37"
OBJ_SHA = "6241aea14b0aa371023e5212fe50dba6a2200e2d7b6815d02319f7b0e6b260be"
CAMERA_KEYS = ("specification","camera_matrix_world","world_to_image_affine_2_by_3",
               "world_to_image_offset","pixel_convention")
VIEW_NAMES = ("near_normal", "oblique")
STRUCTURE = ("source_ids","faces","matrix_world","poly_offsets","poly_vertices","triangle_polygon_ids")
FIXTURE = dict(marker_angle_deg=40., marker_min_boundary_hops=5,
    context_face_radius_over_source_edge_mean=6., minimum_face_dot=0.5,
    minimum_inward_halfplane_over_source_edge_mean=-.15,
    editable_min_boundary_hops=2, coarse_ROI_extra_graph_rings=2,
    center_inward_over_clean_local_ell=2.25,
    compact_geodesic_radius_over_clean_local_ell=1.95, dent_peak_over_clean_local_ell=.30,
    camera_scale_over_coarse_world_bbox_diagonal=1.35, resolution=[640,640])


def require(ref):
    path=(HERE / ref["path"]).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("015_input_outside_its_own_study")
    q=artifact(path)
    if any(q[k]!=ref[k] for k in ("bytes","sha256")):
        raise ValueError("changed_registered_artifact_"+path.name)
    return path


def fresh(path, value):
    p=HERE / path
    if p.exists():
        raise FileExistsError("keep_existing_015_artifact_"+p.name)
    write(p,value)


def store_npz(path, **arrays):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    return artifact(path)


def load_npz(ref):
    with np.load(require(ref),allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def exact(a,b):
    return a.dtype==b.dtype and a.shape==b.shape and a.tobytes()==b.tobytes()


def unit(v):
    length=float(np.linalg.norm(v))
    if not np.isfinite(length) or length<=0:
        raise ValueError("fixture_direction_unavailable")
    return v/length


def source_geometry(path):
    v,f=[],[]
    for line in path.read_text(encoding="utf8").splitlines():
        row=line.split()
        if not row:
            continue
        if row[0]=="v":
            v.append([float(x) for x in row[1:]])
        if row[0]=="f":
            f.append([int(x.split("/")[0])-1 for x in row[1:]])
    vertices,faces=np.asarray(v,dtype=np.float64),np.asarray(f,dtype=np.int64)
    if vertices.shape!=(289,3) or faces.shape!=(512,3) or faces.min()!=0 or faces.max()!=288:
        raise ValueError("fixed_author_geometry_shape_changed")
    return vertices,faces


def mesh_adjacency(faces):
    edges=defaultdict(list)
    neighbors=defaultdict(set)
    for j,(a,b,c) in enumerate(faces.tolist()):
        for u,v in ((a,b),(b,c),(c,a)):
            edges[tuple(sorted((u,v)))].append((j,u<v))
            neighbors[u].add(v)
            neighbors[v].add(u)
    if any(len(m)>2 or len(m)==2 and m[0][1]==m[1][1] for m in edges.values()):
        raise ValueError("source_face_winding_or_open_manifold_invalid")
    return edges,neighbors


def depth_from_boundary(edges,neighbors):
    boundary={v for edge,adj in edges.items() if len(adj)==1 for v in edge}
    depths={v:0 for v in boundary}
    todo=deque(sorted(boundary))
    while todo:
        v=todo.popleft()
        for u in sorted(neighbors[v]):
            if u not in depths:
                depths[u]=depths[v]+1
                todo.append(u)
    if len(boundary)!=64 or len(depths)!=289:
        raise ValueError("fixed_open_source_boundary_changed")
    return depths


def all_rows(initial):
    return initial["vertices_world"],initial["faces"]


def design(initial):
    v,f=all_rows(initial)
    p=FIXTURE
    edges,near=mesh_adjacency(f)
    depth=depth_from_boundary(edges,near)
    spherical=v[f]
    cross=np.cross(spherical[:,1]-spherical[:,0],spherical[:,2]-spherical[:,0])
    n=cross/np.linalg.norm(cross,axis=1)[:,None]
    eligible=[]
    for e,adj in edges.items():
        if len(adj)!=2 or min(depth[i] for i in e)<p["marker_min_boundary_hops"]:
            continue
        x,y=sorted(j for j,_ in adj)
        angle=float(np.degrees(np.arccos(np.clip(n[x]@n[y],-1,1))))
        eligible.append((abs(angle-p["marker_angle_deg"]),e,(x,y),angle))
    if not eligible or sum(len(adj)==2 and min(depth[i] for i in e)>=4 for e,adj in edges.items())!=208:
        raise ValueError("contract_marker_population_changed")
    _,edge,adjacent,angle=min(eligible)
    marker_ids=np.unique(f[list(adjacent)])
    midpoint=v[list(edge)].mean(axis=0)
    tangent=unit(v[edge[1]]-v[edge[0]])
    all_edges=np.asarray(sorted(edges),dtype=np.int64)
    global_ell=float(np.linalg.norm(v[all_edges[:,0]]-v[all_edges[:,1]],axis=1).mean())
    face_neighbor=defaultdict(set)
    for e,adj in edges.items():
        if len(adj)==2 and e!=edge:
            x,y=[j for j,_ in adj]
            face_neighbor[x].add(y)
            face_neighbor[y].add(x)
    side_candidates=[]
    centers=spherical.mean(axis=1)
    for j in adjacent:
        third=next(k for k in f[j] if k not in edge)
        helper=v[third]-midpoint
        inward=unit(helper-(helper@tangent)*tangent)
        diff=centers-midpoint
        eligible_face=(np.linalg.norm(diff,axis=1)<=p["context_face_radius_over_source_edge_mean"]*global_ell) & (
            (diff@inward)>=p["minimum_inward_halfplane_over_source_edge_mean"]*global_ell) & ((n@n[j])>=p["minimum_face_dot"])
        reached={j}
        queue=deque([j])
        while queue:
            x=queue.popleft()
            for y in sorted(face_neighbor[x]):
                if y not in reached and eligible_face[y] and y!=next(h for h in adjacent if h!=j):
                    reached.add(y)
                    queue.append(y)
        context=np.unique(f[sorted(reached)])
        side_candidates.append((-len(context),j,np.asarray(sorted(reached)),context,inward))
    _,side,face_rows,context,inward=min(side_candidates,key=lambda x:x[:2])
    I=np.union1d(np.asarray([k for k in context if depth[k]>=p["editable_min_boundary_hops"]]),marker_ids)
    F=set(context.tolist())|set(marker_ids.tolist())
    for _ in range(p["coarse_ROI_extra_graph_rings"]):
        F |= set().union(*(near[v] for v in F))
    F=np.asarray(sorted(F))
    F_edges=all_edges[np.isin(all_edges,F).all(axis=1)]
    ell=float(np.linalg.norm(v[F_edges[:,0]]-v[F_edges[:,1]],axis=1).mean())
    if not (len(context)>15 and len(I)>15 and np.isin(marker_ids,I).all()):
        raise ValueError("seeded_side_support_or_marker_not_editable")
    nctx=unit(cross[face_rows].sum(axis=0))
    focus=v[context].mean(axis=0)
    span=float(np.linalg.norm(np.ptp(v[F],axis=0))*p["camera_scale_over_coarse_world_bbox_diagonal"])
    direction=(unit(nctx+.30*inward),unit(nctx-.60*tangent))
    distance=float(2*np.linalg.norm(np.ptp(v,axis=0)))
    views=[dict(name=name,location=(focus+distance*d).tolist(),target=focus.tolist(),
                ortho_scale=span,resolution=p["resolution"]) for name,d in zip(VIEW_NAMES,direction,strict=True)]
    side_edges=np.unique(np.sort(np.concatenate([f[face_rows][:,[a,b]] for a,b in ((0,1),(1,2),(2,0))]),axis=1),axis=0)
    center_table=np.setdiff1d(np.intersect1d(context,I),marker_ids)
    target=midpoint+p["center_inward_over_clean_local_ell"]*ell*inward
    center=int(center_table[np.argmin(np.linalg.norm(v[center_table]-target,axis=1))])
    lengths=np.linalg.norm(v[side_edges[:,0]]-v[side_edges[:,1]],axis=1)
    graph=csr_matrix((np.r_[lengths,lengths],(np.r_[side_edges[:,0],side_edges[:,1]],
                    np.r_[side_edges[:,1],side_edges[:,0]])),shape=(len(v),len(v)))
    dist=dijkstra(graph,directed=False,indices=center)
    radius=p["compact_geodesic_radius_over_clean_local_ell"]*ell
    weights=np.maximum(0,1-(dist/radius)**2)**3
    mask=np.isin(np.arange(len(v)),center_table)
    damage_ids=np.flatnonzero(mask&(weights>0))
    if len(damage_ids)<3 or not np.isin(damage_ids,context).all():
        raise ValueError("fixed_compact_dent_support_unavailable")
    damage=-p["dent_peak_over_clean_local_ell"]*ell*weights[damage_ids,None]*nctx
    props=dict(edge=list(edge),faces=list(adjacent),marked_vertex_ids=marker_ids.tolist(),
        unsigned_angle_deg=angle, marker_boundary_hops=[depth[k] for k in edge], eligible_edges=len(eligible),
        side_seed_face=side, side_face_rows=face_rows.tolist(), context_points=len(context),
        I_points=len(I), F_points=len(F), graph_boundary_points=64, clean_ell=ell,
        views=views, camera_direction_rule="current front via chosen side workbench normal plus 0.30 inward; second minus 0.60 hinge axis",
        dent_center_id=center, dent_radius=radius, dent_direction=(-nctx).tolist(),
        dent_requested_support=damage_ids.tolist(), two_faces_held_exact_in_dent=True)
    domains=dict(F_source_ids=F,I_ids=I,context_source_ids=context,context_face_ids=face_rows,
        protected_ids=np.setdiff1d(initial["source_ids"],I),local_edges=F_edges)
    return props,domains,damage_ids,damage


def neutral_render(blend,views,folder,label):
    receipt=render(blend,views,folder/"render",label)
    folder.mkdir(parents=True,exist_ok=True)
    png_folder=folder/"neutral"
    png_folder.mkdir()
    rows=[]
    for item in receipt["views"]:
        raw=require(item["image"]).read_bytes()
        cleaned=neutral_png(raw)
        pixels=read_png_rgb(cleaned)
        if not exact(pixels,read_png_rgb(raw)) or pixels.shape!=(640,640,3):
            raise ValueError("pixel_change_when_neutralizing_Workbench_image")
        name=item["specification"]["name"]
        dest=png_folder/(name+".png")
        dest.write_bytes(cleaned)
        rows.append(dict(role=name,image=artifact(dest),camera={k:item[k] for k in CAMERA_KEYS},
            RGB_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),samples=int(pixels.size)))
    return dict(trace=receipt,views=rows)


def copy_views(rows,root,name):
    folder=root/name
    folder.mkdir(parents=True)
    output=[]
    for row in rows:
        dest=folder/(row["role"]+".png")
        dest.write_bytes(require(row["image"]).read_bytes())
        output.append(dict(row,image=artifact(dest)))
    return output


def prepare():
    wall,cpu=time.perf_counter(),time.process_time()
    plan=read("PLAN.json")
    for ref in plan["code"]:
        require(ref)
    require(plan["source"]["archive"])
    obj=require(plan["source"]["mesh"])
    if plan["fixture"]!=FIXTURE:
        raise ValueError("fixture_rules_differ_from_preregistered_rules")
    v,f=source_geometry(obj)
    TRUTH.mkdir()
    seed=store_npz(TRUTH/"source_native_seed.npz",vertices=v,faces=f)
    built=build(require(seed),obj,PRIVATE/"initial/normal/saved","clean_build")
    clean=read_blend(require(built["blend"]),PRIVATE/"initial/normal/reopened","clean_reopen")
    clean_raw=load_npz(clean["readback"])
    if not exact(clean_raw["vertices_local"],v.astype(np.float32)) or not exact(clean_raw["faces"],f):
        raise ValueError("source_builder_coordinates_or_order_changed")
    step=time.perf_counter()
    props,domains,damage_ids,delta=design(clean_raw)
    marker_wall_s=time.perf_counter()-step
    domain_file=store_npz(TRUTH/"fixture_domain.npz",**domains)
    fresh(TRUTH/"FIXTURE.json",dict(props,plan=artifact(HERE/"PLAN.json"),domains=domain_file, marker_wall_s=marker_wall_s))
    # Exactly two neutral reference exposures from the clean mesh, without source UVs.
    ref=neutral_render(require(clean["blend"]),props["views"],TRUTH/"reference","clean_views")
    damage_input=store_npz(TRUTH/"damage_payload.npz",source_ids=damage_ids,displacements_world=delta)
    damaged_built=edit(require(clean["blend"]),require(damage_input),require(domain_file),PRIVATE/"initial/damage/saved","single_dent")
    damaged=read_blend(require(damaged_built["blend"]),PRIVATE/"initial/damage/reopened","damaged_reopen")
    damaged_raw=load_npz(damaged["readback"])
    if any(not exact(clean_raw[key],damaged_raw[key]) for key in STRUCTURE):
        raise ValueError("dent_changed_topology")
    actual_support=np.flatnonzero(np.any(clean_raw["vertices_local"].view(np.uint32)!=damaged_raw["vertices_local"].view(np.uint32),axis=1))
    if not np.array_equal(actual_support,damage_ids) or np.intersect1d(actual_support,props["marked_vertex_ids"]).size:
        raise ValueError("actual_saved_dent_support_or_marker_changed")
    view_damage=neutral_render(require(damaged["blend"]),props["views"],TRUTH/"damage_views","damage_views")
    target=store_npz(TRUTH/"score_target.npz",support_ids=actual_support,F_source_ids=domains["F_source_ids"],
        I_ids=domains["I_ids"],clean_vertices_world=clean_raw["vertices_world"])
    descriptor=TRUTH/"TRUTH.json"
    fresh(descriptor,dict(clean=clean,target=target,fixture=artifact(TRUTH/"FIXTURE.json")))
    cases={}
    for condition,state,cur,frames in (("normal",clean,clean_raw,ref),("damage",damaged,damaged_raw,view_damage)):
        root=PRIVATE/"public"/condition
        data=store_npz(root/"geometry.npz",**cur,**domains)
        refs=copy_views(ref["views"],root,"reference")
        current=copy_views(frames["views"],root,"current")
        if any(a["camera"]!=b["camera"] for a,b in zip(refs,current,strict=True)):
            raise ValueError("public_pair_camera_changed")
        ell=float(np.linalg.norm(cur["vertices_world"][domains["local_edges"][:,0]]-
                                 cur["vertices_world"][domains["local_edges"][:,1]],axis=1).mean())
        marker={k:props[k] for k in ("edge","faces")}
        spec=root/"geometry_spec.json"
        fresh(spec,dict(object_name="surface",unit="source_native",ell=ell,
            max_operation_displacement_m=ell,max_cumulative_displacement_m=ell,world_preservation_tol=1e-6,
            require_scene_preservation=True,geometry_gates={},quality_gate={}))
        public=dict(public_packet=data,spec=artifact(spec),reference=refs,current=current,marker=marker)
        spec_path=root/"INPUT.json"
        fresh(spec_path,public)
        cases[condition]=dict(public,public_entry=artifact(spec_path),initial=state)
    if any(a["image"]["sha256"]!=b["image"]["sha256"] for a,b in zip(cases["normal"]["current"],cases["normal"]["reference"])):
        raise ValueError("normal_comparator_is_not_exact_zero_signal")
    fresh("PREPARED.json",dict(cycle_id=CYCLE,status="prepared_once",cases=cases,
        truth_descriptor=artifact(descriptor),marker=marker,views=props["views"],
        clean_reference_trace=ref["trace"],damaged_current_trace=view_damage["trace"],damage_write=damaged_built,
        marker_geometry_setup_wall_s=marker_wall_s,wall_s=time.perf_counter()-wall,CPU_s=time.process_time()-cpu))
    print(dict(status="prepared",marker=props["edge"],angle=props["unsigned_angle_deg"],
               I_points=props["I_points"],F_points=props["F_points"],context_points=props["context_points"],
               actual_damaged_points=len(actual_support)))


if __name__=="__main__":
    prepare()
