"""Development diagnostic on the published Face case. Each prediction uses just one observed mesh."""
import argparse
import heapq
import json
from pathlib import Path

import numpy as np


def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"))


def prediction(world, triangles, registration):
    seeds = np.asarray(registration["source_vertices"])
    anchor = np.asarray(registration["barycentric"]) @ world[seeds]
    shift = (world - anchor) * (1000 * registration["units_m"])
    axis = np.array(registration["view_direction_outward"], float)
    axis /= np.linalg.norm(axis)
    first = np.eye(3)[np.argmin(abs(axis))]
    first -= (first @ axis) * axis
    first /= np.linalg.norm(first)
    x, y, z = (shift @ v for v in (first, np.cross(axis,first), axis))
    allowed = set(registration["transition_vertices"])
    for group in registration["hard_regions"].values():
        allowed.difference_update(group)
    assert set(seeds) <= allowed
    edges = np.unique(np.sort(triangles[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    graph = {i: [] for i in allowed}
    for i, j in edges:
        if i in allowed and j in allowed:
            d = np.linalg.norm(shift[i]-shift[j])
            graph[i].append((j,d))
            graph[j].append((i,d))
    dist = np.full(len(world), np.inf)
    dist[seeds] = np.linalg.norm(shift[seeds], axis=1)
    pending = [(dist[i],i) for i in seeds]
    heapq.heapify(pending)
    while pending:
        d, i = heapq.heappop(pending)
        if d > dist[i]:
            continue
        for j, step in graph[i]:
            if d + step < dist[j]:
                dist[j] = d + step
                heapq.heappush(pending,(dist[j],j))
    radius = 1000 * registration["max_radius_m"]
    octant = np.floor((np.arctan2(y,x)%(2*np.pi))/(np.pi/4)).astype(int) % 8
    u, v = x/radius, y/radius
    design = np.column_stack([np.ones(len(x)),u,v,u*u,u*v,v*v])
    answers = []
    for low, high in ((.60,.90),(.90,1.25),(1.25,1.60)):
        ids = np.flatnonzero((dist >= low*radius)&(dist < high*radius))
        counts = np.bincount(octant[ids],minlength=8)
        fits = []
        for held in [None,*range(8)]:
            train = ids if held is None else ids[octant[ids] != held]
            if len(train) < 6:
                continue
            coef, _, rank, _ = np.linalg.lstsq(design[train], z[train], rcond=None)
            if rank != 6:
                continue
            fits.append({"held_out":held,"predicted_outward_mm":float(coef[0])})
        answers.append({"distance_mm":[low*radius,high*radius],"n":len(ids),"sector_counts":counts.tolist(),
                        "fits":fits,"ids":ids.tolist()})
    return answers


def run(root):
    frozen = read(root / "face_engineering_001/FROZEN.json")["row"]
    registration = read(frozen["registration"]["path"])
    grids = {}
    results = {}
    for name, field in (("damaged","before_native"),("normal_control","scoring_normal_native")):
        with np.load(frozen[field]["arrays"]["path"], allow_pickle=False) as data:
            world, tri = data["world"], data["triangles"]
        grids[name] = world
        # The fitter never receives a second mesh, ground-truth damage labels or target coordinates.
        results[name] = prediction(world,tri,registration)
    diff = np.any(grids["normal_control"]!=grids["damaged"],axis=1)
    for candidate in results.values():
        for row in candidate:
            ids=np.array(row.pop("ids"),dtype=int)
            row["truly_damaged_support_ids_posthoc"] = int(diff[ids].sum())
    return {"scope":"post-hoc development probe; one asset, no writing, no verified healthy input patches",
            "fit":"unweighted quadratic, same-side connected nonprotected registration, distances on native edges",
            "rows":results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("raw",type=Path)
    parser.add_argument("output",type=Path)
    a=parser.parse_args()
    a.output.write_text(json.dumps(run(a.raw),ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
