"""Rebind private scoring to actual derived Blender topology and authored parent maps."""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
from math import fsum
from pathlib import Path

import numpy as np

from material061 import child_map, evaluate, require
from overlay060 import cyclic_equal


def exact_address(value):
    """Keep only the recorded source's finite, tightly normalized decimal address."""
    weights=tuple(Fraction(str(float(v))) for v in value)
    require(len(weights)==3 and min(weights)>=0 and abs(float(sum(weights))-1.)<=1e-12,
            "A recorded source interpolation is not a barycentric coordinate")
    return tuple(weight/sum(weights) for weight in weights)


def normalize(source, actual, lineage, allowed_parent_rows):
    """Read the evaluator's child order and reconstruct complete original parent declarations."""
    parent_polygon=np.asarray(lineage["parent_polygon"])
    parent_triangle=np.asarray(lineage["parent_triangle"])
    original_loops=np.asarray(lineage["original_loop_ids"])
    bary=np.asarray(lineage["original_loop_weights"])
    actual_loops=np.asarray(actual["triangle_loops"])
    actual_polygon=np.asarray(actual["polygons"])
    require(parent_polygon.shape==parent_triangle.shape==(len(actual["polygon_loop_start"]),)
            and original_loops.shape==bary.shape==(len(actual["loop_vertices"]),3)
            and actual_loops.shape==actual["triangles"].shape
            and actual_polygon.shape==(len(actual_loops),)
            and actual_loops.min()>=0 and actual_loops.max()<len(original_loops)
            and actual_polygon.min()>=0 and actual_polygon.max()<len(parent_triangle)
            and parent_polygon.min()>=0 and parent_polygon.max()<len(source.loop_start)
            and parent_triangle.min()>=-1 and parent_triangle.max()<len(source.triangles)
            and all(arr.dtype.kind in "iu" for arr in (parent_polygon,parent_triangle,original_loops,actual_loops,actual_polygon))
            and all(np.isfinite(value).all() for value in (actual["world"],bary)),
            "Actual readback triangle order does not support the emitted original loop map")
    require(np.array_equal(actual["loop_vertices"][actual_loops],actual["triangles"]),
            "A freshly read Blender triangle differs from its actual child loop corners")
    by_parent=defaultdict(list)
    for row,(p,loops) in enumerate(zip(actual_polygon,actual_loops,strict=True)):
        parent=int(parent_triangle[p])
        polygon=int(parent_polygon[p])
        recorded=original_loops[loops]
        weights=bary[loops]
        if parent<0:
            original=tuple(map(int,recorded[:,0]))
            exact=source.by_triangle.get((polygon,frozenset(original)))
            if exact is None:
                # A new evaluated diagonal in an untouched original polygon
                # has no acceptable whole-parent witness from this run.
                continue
            parent=exact.row
            if parent not in allowed_parent_rows:
                continue
            require(cyclic_equal(original,exact.loops) and np.array_equal(recorded,recorded[:,:1]*np.ones((1,3),dtype=int))
                    and np.array_equal(weights,np.tile((1.,0.,0.),(3,1))),
                    "Untouched source polygon changed original loop identity or orientation")
            exact_bary=[tuple(Fraction(int(index==point)) for index in exact.loops) for point in original]
        else:
            if parent not in allowed_parent_rows:
                continue
            exact=source.raw_face(parent)
            require(polygon==exact.polygon and np.array_equal(recorded,np.tile(exact.loops,(3,1))),
                    "Explicit reduced child lineage has different parent polygon or material corners")
            exact_bary=list(map(exact_address,weights))
        by_parent[parent].append({"triangle_row":row,"node_indices":actual["triangles"][row].tolist(),
                                  "barycentric":[list(map(str,w)) for w in exact_bary]})
    declarations=[{"parent_face":row,"parent_loops":list(source.raw_face(row).loops),
                   "parent_vertices":source.triangles[row].tolist(),"children":children}
                  for row,children in sorted(by_parent.items())]
    return child_map(source,actual,set(allowed_parent_rows),declarations)


def zero_source_error(original,zero,parents,scale_mm,limit=0.002):
    checkpoints=[]
    require(np.array_equal(zero["world"][:len(original.world)],original.world),
            "Zero detail modified actual original control points")
    for row,children in parents.items():
        exact=original.loop_xyz(original.raw_face(row).loops)
        for child in children:
            seen=zero["world"][list(child.nodes)]
            expected=np.stack([evaluate(p,exact) for p in child.bary])
            checkpoints.extend(np.linalg.norm((seen-expected)*scale_mm,axis=1))
    worst=float(max(checkpoints,default=0.))
    require(worst<=limit,"Saved zero amplitude surface does not reproduce the original material geometry")
    return {"positions_checked":len(checkpoints),"maximum_material_position_error_mm":worst,
            "prior_public_coordinate_limit_mm":limit}


def activation_receipt(before,zero,active,restored,selected,scale_mm):
    """Read actual enabled/disabled/restored states, without recomputing the solver."""
    role=(zero,active,restored)
    require(all(np.array_equal(state["triangles"],active["triangles"]) and
                np.array_equal(state["triangle_loops"],active["triangle_loops"]) and
                np.array_equal(state["polygon_material"],active["polygon_material"]) and
                np.array_equal(state["loop_uvs"],active["loop_uvs"]) for state in role),
            "Toggling the detail layer changed actual native mapping or UV coordinates")
    original=len(before.world)
    require(np.array_equal(active["world"][:original],before.world) and
            np.array_equal(zero["world"][:original],before.world) and
            np.array_equal(active["world"],restored["world"]),
            "Original controls moved or restored readback does not match active evaluated coordinates")
    selected=np.asarray(selected)
    require(selected.dtype.kind in "iu" and selected.ndim==1 and len(set(selected))==len(selected)
            and all(original<=j<len(active["world"]) for j in selected),"Frozen local detail controls invalid")
    distance=np.linalg.norm((active["world"]-zero["world"])*scale_mm,axis=1)
    moved=np.flatnonzero(distance>0.)
    require(np.isin(moved,selected).all(),"Actual layer moved a control outside its frozen supported detail")
    return {"original_controls_exact":original,"active_and_restored_world_exact":True,
            "new_detail_controls_measured":len(selected),"nonzero_actually_moved":len(moved),
            "actual_total_mm":fsum(distance),"actual_peak_mm":float(distance.max(initial=0.))}
