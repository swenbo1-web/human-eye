"""Deterministic optical stress on newly generated, transformed planar sections.

This checks geometry, not discovery. It uses no Blender or archived assets.
"""
import argparse
from collections import Counter
import json
from math import cos, sin, pi
from pathlib import Path
import random
import sys

import numpy as np


def turn(axis, rad):
    i,j = (axis+1)%3,(axis+2)%3
    mat = np.eye(3)
    mat[i,i] = mat[j,j] = cos(rad)
    mat[i,j], mat[j,i] = -sin(rad),sin(rad)
    return mat


def main(installed):
    import human_eye_plugin
    from human_eye_plugin._focus_geometry import focus_in_region
    from human_eye_plugin._observation_line import verify_trace
    from human_eye_plugin.assisted_focus import GRID_POLICY
    from human_eye_plugin.reference_snapshot import Surface
    from verification.test_reference_strip import specimen
    from independent import audit
    if Path(human_eye_plugin.__file__).resolve().parents[1]!=installed:
        raise RuntimeError("wrong_import")

    seed = 410391
    rand = random.Random(seed)
    counts, gaps = Counter(), Counter()
    widths, error = [], []
    for case in range(256):
        meshes,sources,cameras,_ = specimen()
        mesh,src,cams = meshes["current"],sources["current"],cameras["current"]
        src["units_m"] = 1
        yaw,roll = [rand.uniform(-pi,pi) for _ in range(2)]
        tilt = rand.uniform(22,61)*pi/180
        angle = turn(2,yaw)@turn(1,tilt)@turn(2,roll)
        pose = turn(2,rand.uniform(-pi,pi))@turn(0,rand.uniform(-1.2,1.2))
        center = np.array([rand.uniform(-1.,1.) for _ in range(3)])
        for key,axes in (("front",np.eye(3)),("oblique",angle)):
            mat = np.eye(4)
            mat[:3,:3] = pose@axes
            mat[:3,3] = center+.2*mat[:3,2]
            src["views"][key]["world_camera"] = mat.tolist()
        # A blocker only projects into the oblique section. Its shift in
        # the front image exceeds the length of the entire section.
        ids = [0,1,2,3]
        rand.shuffle(ids)
        count = 1 + case%4
        expected = ["visible"]*4
        for i,gap in enumerate(ids[:count]):
            x = -.002 + (gap+rand.uniform(.25,.75))*.001
            forward = (case//4+i)%2 == 0
            if forward:
                expected[gap] = "occluded"
            displacement = (.023 if forward else -.023) * angle[:,2]
            r = 10**rand.uniform(-8.,-4.4)
            tri = np.array([[-r,-r,0.],[r,-r,0.],[0.,r,0.]])
            if rand.choice((True,False)):
                tri = tri[::-1]
            tri += np.array([x,-.0009,0.]) + displacement
            mesh["world"] = np.vstack((mesh["world"],tri))
            mesh["triangles"] = np.vstack((mesh["triangles"], np.arange(4+3*i,7+3*i)))
            mesh["triangle_loops"] = np.vstack((mesh["triangle_loops"], np.arange(7+3*i,10+3*i)))
            mesh["polygons"] = np.append(mesh["polygons"],6+i)
            mesh["material_slots"] = np.append(mesh["material_slots"], 1)
        mesh["world"] = mesh["world"]@pose.T+center
        surface = Surface(mesh,src,{k:dict(v,**cams[k]) for k,v in src["views"].items()})
        obs = focus_in_region(mesh,src,cams,[35,57,165,161],policy=GRID_POLICY,anchor=(6,6))
        for station in obs["profile"]["stations"]:
            if station["triangle"]!=surface.dual_hit(station["pixel"])[0]:
                raise ValueError("changed_station")
        result = verify_trace(surface,obs,deadline=None)
        other = audit(mesh,src["views"],cams,obs)
        if not expected == result["intervals"] == other["intervals"]:
            raise ValueError(f"case {case} disagreement")
        hits = result["witnesses"]
        if len(hits) != expected.count("occluded"):
            raise ValueError("missing_witness")
        counts.update(expected)
        for w in hits:
            same = [r for r in other["blocked"] if r["gap"]==w["gap"] and
                    r["material_face"]==w["trace_face"] and r["nearer_face"]==w["competing_face"]]
            if (w["status"] != "two_distinct_hits" or len(same)!=1 or
                    w["obstacle_oblique"]["triangle"]!=w["competing_face"] or
                    abs(w["overlap_px"]-same[0]["width_px"])>1.e-9):
                raise ValueError(f"case {case} different_witness")
            gaps[w["gap"]] += 1
            widths.append(w["overlap_px"])
            error.append(abs(1000*w["oblique_depth_lead_m"]-same[0]["separation_mm"]))
    if max(error)>1.e-8:
        raise ValueError("incorrect_depth")
    print(json.dumps(dict(seed=seed,cases=256,intervals=counts,station_pairs=256*5,by_gap=gaps,
                         witness_width_range_px=[min(widths),max(widths)],peak_depth_error_mm=max(error))))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("installed",type=Path)
    args = p.parse_args()
    path = Path(__file__).resolve()
    site = args.installed.resolve(strict=True)
    sys.path[:0] = [str(site),str(path.parents[2]),str(path.parent)]
    main(site)
