"""Synthetic 061 surface overlay, score and lineage controls. No case files opened."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as Q
from math import isclose, sqrt
from pathlib import Path

import numpy as np

from material061 import SIMPLEX, child_map, flat, pair_tiles, require, strict_parent_exclusion
from metrics061 import all_domains, summarize
from synthetic060 import surface
from score046 import pin, put

HERE=Path(__file__).resolve().parent
PRIVATE=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061-PRIVATE-SCORE")


def ring(surface, row, lift):
    source=surface.raw_face(row)
    physical=surface.loop_xyz(source.loops)
    basis=tuple((1-u-v,u,v) for u,v in SIMPLEX)
    middle=(Q(1,3),)*3
    homothetic=Q(11,20)
    rings=tuple(tuple(z+homothetic*(u-z) for u,z in zip(corner,middle,strict=True)) for corner in basis)
    bary=(*basis,*rings,middle)
    world=np.array([[float(a) for a in x] for x in bary])@physical
    world[3:,2]+=lift
    triangles=[]
    for i in range(3):
        j=(i+1)%3
        triangles.extend(((i,j,j+3),(i,j+3,i+3),(i+3,j+3,6)))
    readback={"world":world,"triangles":np.asarray(triangles,dtype=np.int32)}
    lineage=[{"parent_face":row,"parent_loops":list(source.loops),"parent_vertices":surface.triangles[row].tolist(),
              "children":[{"triangle_row":idx,"node_indices":list(face),
                           "barycentric":[list(map(str,bary[n])) for n in face]}
                          for idx,face in enumerate(triangles)]}]
    return readback,lineage


def no_overlap_controls(before,readback,rows):
    proof={}
    attempts=[
        ("gap", lambda child: child.pop()),
        ("wrong_native_child",lambda child: child[0]["node_indices"].reverse()),
        ("flipped_material",lambda child: child[3]["barycentric"].reverse()),
        ("overlap_at_equal_total_area",lambda child: child[-1].update(barycentric=deepcopy(child[2]["barycentric"]))),
    ]
    for name,mutator in attempts:
        broken=deepcopy(rows)
        mutator(broken[0]["children"])
        try:
            child_map(before,readback,{0},broken)
        except ValueError as error:
            proof[name]=str(error)
        else:
            raise ValueError("Malformed synthetic child map was not refused: "+name)
    return proof


def controls():
    # All coordinates in this analytic example are already expressed in millimeters.
    truth=surface(world=((0,0,0),(1,0,0),(1,1,0),(0,1,0)))
    original=surface(world=((0,0,-.4),(1,0,-.4),(1,1,-.4),(0,1,-.4)))
    actual,lineage=ring(original,0,.35)
    saved=child_map(original,actual,{0},lineage)
    mark=flat((Q(1,3),)*3)
    pieces={0:[((Q(0),Q(0)),(Q(1,5),Q(1,5)))]}
    tiles,unknown,_=pair_tiles(original,truth,actual,saved,[0,1],{0:[mark]},pieces,{1},1.)
    result=all_domains(tiles,{0},strict_parent_exclusion(original,[0,1],[0],[]),1.,0.,[0,0,1])
    main=result["primary_excluding_input_parent_faces"]["assessment"]
    complete=result["point_and_line_punctured_area"]
    require(complete["known_scope_both_metrics_pass"] and not complete["entire_domain_comparable"]
            and isclose(complete["known_joint_domain"]["area_mm2"] if "known_joint_domain" in complete else
                        complete["before"]["known_joint_domain"]["area_mm2"],.5)
            and complete["known_crossing_out_of_excess_mm2"][0]>0.
            and complete["known_crossing_into_excess_mm2"]==[0.,0.],
            "Ring correction, known area or paired threshold control failed")
    require(main["before"]["full_fixed_denominator"]["area_mm2"]==main["before"]["full_fixed_denominator"]["unknown_area_mm2"]==.5
            and main["known_rms_gain_mm"] is None and not main["known_scope_both_metrics_pass"],
            "Primary direct parent exclusion wrongly released unknown-only area")
    require(len(saved[0])==9 and unknown=={1:"frozen_visibility_unverified"} and all(
        xyz.tolist()==original.world[i].tolist() for i,xyz in enumerate(actual["world"][:3])),
        "Native original nodes or unknown denominator were modified")
    # Healthy underlying alternate quad split: score integration still uses
    # the physically proper original healthy surface, even away from a child.
    d,h=surface(),surface(True)
    split_read,split_map=ring(d,0,0.)
    split_saved=child_map(d,split_read,{0},split_map)
    split_tiles,_,overlay=pair_tiles(d,h,split_read,split_saved,[0],{},{},set(),1.,changed_polygon=0)
    metrics=summarize(split_tiles,1.,0.,[0,0,1])
    require(isclose(metrics["before"]["known_joint_domain"]["rms_mm"],.5/sqrt(6.))
            and abs(metrics["known_rms_gain_mm"])<1e-12 and
            metrics["known_crossing_out_of_excess_mm2"][0]==0. and
            metrics["known_crossing_into_excess_mm2"][0]==0.,
            "Zero writing under child refinement changed analytic original metric")
    return {"status":"pass","synthetic_only":True,"case_file_reads":0,"metric_sources":[
        pin(HERE/name) for name in ("material061.py","metrics061.py","synthetic061.py")],
        "native_nine_child_polygon_mapping":no_overlap_controls(original,actual,lineage),
        "known_positive_synthetic_rms_gain_mm":complete["known_rms_gain_mm"],
        "known_positive_synthetic_min_area_reduction_mm2":complete["proven_known_excess_area_reduction_mm2"],
        "input_and_unknown_domain_control":main,"different_native_quad_control":overlay,
        "known_as_subdivided_zero_rms_gain_mm":metrics["known_rms_gain_mm"]}


if __name__=="__main__":
    output=PRIVATE/"method/SYNTHETIC_001.json"
    output.parent.mkdir(parents=True,exist_ok=True)
    put(output,controls())
