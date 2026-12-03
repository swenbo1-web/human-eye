"""Verify native edge continuity between the two locator faces on the old file."""
from collections import Counter, defaultdict, deque
from pathlib import Path

import numpy as np

from native048 import BLENDER, LIMITS, RAW, _run_blender, load, receipt, write

RAYS_WORKER = Path(__file__).resolve().parents[1] / "m6_plugin_refine_local_profile_037/rays037.py"


def reach(start, links, allowed):
    predecessors = {start: None}
    queue = deque([start])
    while queue:
        older = queue.popleft()
        for newer in links[older]:
            if allowed[newer] and newer not in predecessors:
                predecessors[newer] = older
                queue.append(newer)
    return predecessors


def run():
    cfg = load(RAW/"INPUTS.json")
    base = RAW/"native/base"
    record = load(base/"NATIVE.json")
    known = load(RAW/"coarse_blender_002/RAYS.json")["rows"]
    a, b = (known[k]["native"][0]["triangle"] for k in ("reference", "target"))
    assert (a,b) == (16730,50570)
    with np.load(base/"NATIVE.npz", allow_pickle=False) as model:
        triangles, world, material, polygon = (model[x] for x in ("triangles", "world", "material_slots", "polygons"))
    edge_faces = defaultdict(list)
    for face, (one,two,three) in enumerate(triangles.tolist()):
        for first, second in ((one,two), (two,three), (three,one)):
            edge_faces[tuple(sorted((first,second)))].append(face)
    links = defaultdict(list)
    seams = Counter()
    for incident in edge_faces.values():
        if len(incident) != 2:
            continue
        u,v = incident
        links[u].append(v)
        links[v].append(u)
        if material[u] != material[v]:
            seams[tuple(sorted((int(material[u]),int(material[v]))))] += 1
    selected = np.isin(material, [0,4])
    patch = world[triangles]
    bounds = {1: (1.390, 1.445), 2: (1.491, 1.501)}
    band = selected.copy()
    for axis,(lo,hi) in bounds.items():
        band &= ((patch[:,:,axis] > lo) & (patch[:,:,axis] < hi)).all(axis=1)
    connected = reach(a, links, selected)
    local = reach(a, links, band)
    assert b in connected and b in local
    track = [b]
    while local[track[-1]] is not None:
        track.append(local[track[-1]])
    track.reverse()
    edge_witness = [{"faces": [u,v], "edge_vertices": np.intersect1d(triangles[u],triangles[v]).tolist()}
                    for u,v in zip(track[:-1],track[1:],strict=True) if material[u] != material[v]]
    out = RAW/"native_layer_continuity"
    out.mkdir(exist_ok=False)
    case = {"registration": cfg["registration"], "outward": cfg["axes"]["outward"], "limits": LIMITS,
            "ray_front_coordinate": cfg["registered_front_camera"]["world_camera"][0][3],
            "ray_range_world": cfg["registration"]["visibility_ray"]["max_distance_world"]}
    query = [{"native_triangle": f, "native_polygons": [int(polygon[f])],
              "world": patch[f].mean(axis=0).tolist()} for f in track]
    closed = _run_blender(BLENDER, {"source": cfg["inputs"]["base"], "case": case, "queries": query},
                         out, 45, worker=RAYS_WORKER, required_result="RAYS.json")
    rays = load(out/"RAYS.json")["rays"]
    write(out/"RESULT.json", {
        "scope": "diagnostic native shell connection from locator to locator; no bilateral correspondence claim",
        "source_geometry": receipt(base/"NATIVE.json"), "subject_materials": record["material_binding"],
        "materials_tested": [0,4], "component_native_faces": len(connected), "band_native_faces": int(band.sum()),
        "band_world_coordinates": {"y_m": bounds[1], "z_m": bounds[2]},
        "same_edge_native_path": track, "path_cross_material_edges": edge_witness,
        "whole_scene_material_0_4_manifold_seams": seams[(0,4)],
        "actual_blender_front_rays": {"considered": len(rays), "agreed": sum(r["agrees"] for r in rays),
                                       "evidence": receipt(out/"RAYS.json"), "lifecycle": closed},
    })


if __name__ == "__main__":
    run()
