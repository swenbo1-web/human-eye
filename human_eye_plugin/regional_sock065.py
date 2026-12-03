"""Separate actual lower-leg boundaries from coincident split-index seams."""

from collections import Counter, defaultdict
from math import degrees
from time import perf_counter_ns

import numpy as np


def _guard(deadline):
    if perf_counter_ns() >= deadline:
        raise TimeoutError("regional_sock_diagnostic_deadline_exceeded")


def _region(world, bounds):
    membership={}
    for leg in bounds:
        a,b=(np.asarray(leg[key],dtype=np.float64) for key in ("above_ankle","above_knee"))
        axis=b-a
        t=(world-a)@axis/(axis@axis)
        closest=a+np.clip(t,0.,1.)[:,None]*axis
        membership[leg["character_side"]]=np.linalg.norm(world-closest,axis=1)<=leg["radius_m"]
    return membership


def _components(graph):
    done=set()
    for root in sorted(graph):
        if root in done:
            continue
        stack=[root]
        found=set()
        while stack:
            vertex=stack.pop()
            if vertex in found:
                continue
            found.add(vertex)
            stack.extend(graph[vertex]-found)
        done.update(found)
        yield found


def _cycle(graph, vertices):
    if len(vertices)<3 or any(len(graph[i])!=2 for i in vertices):
        return None
    first=min(vertices)
    order=[first,min(graph[first])]
    while True:
        following,=graph[order[-1]]-{order[-2]}
        if following==first:
            return order if len(order)==len(vertices) else None
        if len(order)==len(vertices):
            return None
        order.append(following)


def _profile(points, leg, closed):
    knee=np.asarray(leg["knee_joint_rest_world"],dtype=np.float64)
    ankle=np.asarray(leg["ankle_joint_rest_world"],dtype=np.float64)
    span=float(np.linalg.norm(knee-ankle))
    axis=(knee-ankle)/span
    basis=np.cross(axis,[0.,1.,0.])
    basis/=np.linalg.norm(basis)
    across=np.cross(axis,basis)
    offset=points-ankle
    height=offset@axis
    x,y=offset@basis,offset@across
    radii=np.sqrt(x*x+y*y)
    winding=None
    if closed and min(radii)>0.:
        theta=np.arctan2(y,x)
        winds=(np.roll(theta,-1)-theta+np.pi)%(2*np.pi)-np.pi
        winding=abs(degrees(float(winds.sum())))
    width=float(np.linalg.norm(np.ptp(points,axis=0)))
    return {"center_z_m":float(points.mean(axis=0)[2]),"size_mm":1000.*width,
            "extent_relative_to_lower_leg":width/span,"winding_degrees":winding,
            "height_spread_to_diameter":float(np.ptp(height)/(2*max(float(np.median(radii)),1e-12)))}


def analyze(coordinates, posed, triangles, material, settings, *, deadline_ns, alternate=None):
    """Inspect a real native triangle table using the registered broad leg region."""
    rest=np.asarray(settings["rest_matrix_world"],dtype=np.float64)
    rest_world=coordinates.astype(np.float64)@rest[:3,:3].T+rest[:3,3]
    _,representatives,geometric=np.unique(coordinates,axis=0,return_index=True,return_inverse=True)
    world=rest_world[representatives]
    regions=_region(world,settings["bounds"])
    area=np.linalg.norm(np.cross(rest_world[triangles[:,1]]-rest_world[triangles[:,0]],
                                 rest_world[triangles[:,2]]-rest_world[triangles[:,0]]),axis=1)
    native=defaultdict(list)
    welded=defaultdict(list)
    for index,corners in enumerate(triangles):
        if index%2048==0:
            _guard(deadline_ns)
        a,b,c=map(int,corners)
        for p,q in ((a,b),(b,c),(c,a)):
            g,h=int(geometric[p]),int(geometric[q])
            if g==h or area[index]==0.:
                continue
            row=(index,p,q,g,h)
            native[tuple(sorted((p,q)))].append(row)
            welded[tuple(sorted((g,h)))].append(row)
    _guard(deadline_ns)
    inside=lambda edge: any(mask[edge[0]] or mask[edge[1]] for mask in regions.values())
    count_native=sum(len(rows)==1 and inside(rows[0][3:]) for rows in native.values())
    genuine={key:rows[0] for key,rows in welded.items() if len(rows)==1}
    free_count=sum(inside(edge) for edge in genuine)
    graph=defaultdict(set)
    for a,b in genuine:
        graph[a].add(b)
        graph[b].add(a)
    groups=[]
    for component in _components(graph):
        _guard(deadline_ns)
        indices=sorted(component)
        counts={k:int(mask[indices].sum()) for k,mask in regions.items()}
        if not max(counts.values()):
            continue
        leg=max(counts,key=counts.get)
        order=_cycle(graph,component)
        vertices=indices if order is None else order
        shape=_profile(world[vertices],next(row for row in settings["bounds"] if row["character_side"]==leg),order is not None)
        resolution=settings["discovery_frozen_rules"]
        if counts[leg]!=len(vertices):
            classification="truncated_or_crosses_scope"
        elif order is None:
            classification="open_chain_or_branch_unknown"
        elif ((shape["winding_degrees"] or 0.)>=resolution["natural_opening_min_winding_degrees"]
              and shape["height_spread_to_diameter"]<=resolution["natural_opening_max_transverse_spread_ratio"]):
            classification="circumferential_opening_protect"
        elif shape["extent_relative_to_lower_leg"]<=resolution["local_loop_max_relative_to_calf"]:
            classification="local_open_contour_inspect_missing_surface"
        else:
            classification="other_boundary_needs_layer_evidence"
        edges=[tuple(sorted((a,b))) for a in component for b in graph[a] if a<b]
        incidents=sorted({genuine[key][0] for key in edges})
        lengths=np.linalg.norm(world[[a for a,b in edges]]-world[[b for a,b in edges]],axis=1)
        groups.append({"classification":classification,"character_side":leg,"closed":order is not None,
                       "region_supported_vertices":counts[leg],"vertices":len(vertices),"edges":len(edges),
                       "perimeter_mm":float(lengths.sum()*1000),"centroid_world":world[vertices].mean(axis=0).tolist(),
                       "incident_material_slots":sorted(set(map(int,material[incidents]))),
                       "native_incident_triangles":incidents,"exact_position_cluster_rows":vertices,**shape})
    priority={"local_open_contour_inspect_missing_surface":0,"other_boundary_needs_layer_evidence":1,
              "open_chain_or_branch_unknown":2,"circumferential_opening_protect":3,"truncated_or_crosses_scope":4}
    groups.sort(key=lambda group:(priority[group["classification"]],group["extent_relative_to_lower_leg"],-group["perimeter_mm"],
                                  group["exact_position_cluster_rows"][0]))
    pairs=[]
    collisions=0
    distinct_sources=0
    for key,rows in welded.items():
        if len(rows)==2:
            x,y=rows
            if not inside(key) or tuple(sorted(x[1:3]))==tuple(sorted(y[1:3])):
                continue
            distinct_sources+=1
            if x[3]!=y[4] or x[4]!=y[3]:
                continue
            joints=((x[1],y[2]),(x[2],y[1]))
            residual=[max(float(np.linalg.norm(pose[j]-pose[k]))*1000 for j,k in joints)
                      for pose in (posed,) if pose is not None]
            if alternate is not None:
                residual.append(max(float(np.linalg.norm(alternate[j]-alternate[k]))*1000 for j,k in joints))
            if max(residual,default=np.inf)<=settings["discovery_frozen_rules"]["seam_pose_residual_max_mm"]:
                pairs.append({"native_halfedges":[list(x[1:3]),list(y[1:3])],
                              "triangles":[x[0],y[0]],"pose_max_gap_mm":residual})
        elif len(rows)>2 and inside(key):
            collisions+=1
    _guard(deadline_ns)
    counts=dict(Counter(group["classification"] for group in groups))
    return {"status":"diagnosed","geometric_boundary_candidates":groups,"counts":counts,
            "native_single_face_edges_in_scope":count_native,"exact_position_single_face_edges_in_scope":free_count,
            "split_index_oppositely_oriented_skin_pairs":len(pairs),"split_edge_samples":pairs[:20],
            "paired_by_position_distinct_native_edges_in_scope":distinct_sources,"nonmanifold_position_edges_in_scope":collisions,
            "geometry_only_exact_coordinate_groups":len(world),"alternate_pose_checked":alternate is not None,
            "native_degenerate_triangles":int(np.count_nonzero(area==0.)),"authored_layer": "requires_independent_support",
            "writes":0,"repair_ready":False}


def _positions(values):
    array=np.empty((len(values),3),dtype=np.float32)
    values.foreach_get("co",array.ravel())
    return array


def diagnose(spec):
    """Qualify one actual live pose without changing animation, source or topology."""
    import bpy

    started=perf_counter_ns()
    case=spec["case"]
    settings=case["settings"]
    scene=bpy.context.scene
    obj=scene.objects.get(case["object_name"])
    frame=scene.frame_current
    if (obj is None or obj.type!="MESH" or not obj.visible_get() or scene.unit_settings.scale_length!=1.
            or frame not in settings["pose_frames"] or scene.frame_subframe!=0.
            or not np.array_equal(np.asarray(obj.matrix_world),settings["rest_matrix_world"])):
        raise ValueError("regional_sock_source_pose_or_native_scope_not_established")
    native=obj.data
    posed=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    native.calc_loop_triangles()
    posed.data.calc_loop_triangles()
    triangles=np.asarray([tuple(face.vertices) for face in native.loop_triangles],dtype=np.int32)
    actual=np.asarray([tuple(face.vertices) for face in posed.data.loop_triangles],dtype=np.int32)
    if len(native.vertices)!=len(posed.data.vertices) or not np.array_equal(triangles,actual):
        raise ValueError("regional_sock_evaluated_source_index_mapping_unproven")
    world=np.asarray(posed.matrix_world,dtype=np.float64)
    evaluated=_positions(posed.data.vertices).astype(np.float64)@world[:3,:3].T+world[:3,3]
    result=analyze(_positions(native.vertices),evaluated,triangles,
                   np.asarray([p.material_index for p in native.loop_triangles],dtype=np.int32),settings,
                   deadline_ns=spec["deadline_ns"])
    result.update(actual_frame=frame,object=obj.name,native_triangles=len(triangles),
                  actual_material_names=[m.material.name if m.material else None for m in obj.material_slots],
                  actual_uv_layers=[uv.name for uv in native.uv_layers],runtime_ns=perf_counter_ns()-started)
    return result
