"""Package the small numeric contrast without credentials, paths or private files.

Reconstruct every actual wire message, check two-view hits separately on the
complete new surfaces, and export only the local, artificial numerical data.
"""
import base64
import json
from collections import Counter
from hashlib import sha256
from math import dist
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from host_lab import load, save, pin
from integer_surface import need


def digest(b):
    return sha256(b).hexdigest()


def checked(record):
    data = Path(record["path"]).read_bytes()
    need(len(data) == record["bytes"] and digest(data) == record["sha256"])
    return data


def verify_wire(folder):
    w = load(folder/"WIRE.json")
    need(w["eof"] and len(w["records"]) == 8)
    received, ready = [], None
    for i, m in enumerate(w["records"], 1):
        d = folder/("rpc-%02d" % i)
        tx = (d/"TX.bin").read_bytes()
        rx = (d/"RX.bin").read_bytes()
        if "png" in m:
            rx = rx.replace(b"<ORIGINAL_PNG_BASE64>", base64.b64encode(checked(m["png"])))
        for name, data in (("tx", tx), ("rx", rx)):
            need(digest(data) == m[name] and len(data) == m[name+"_size"])
        call, res = json.loads(tx), json.loads(rx)
        need(call["id"] == res["id"] == m["id"] == i)
        if i < 3:
            continue
        args = call["params"]["arguments"]
        need(args["op"] == "measure_current_reference_point")
        value = json.loads(res["result"]["content"][0]["text"])
        need(value["read_only"] and value["writes"] == 0 and not value["geometry_edit_authorized"])
        if i % 2:
            need(ready is None and value["status"] == "photo_ready" and "png" in m)
            ready = value
        else:
            need(ready is not None and args["photo_ref"] == ready["photo_ref"]
                 and args["pixel"] == value["pixel"] and value["binding_sha256"] == ready["binding_sha256"])
            received.append(value)
            ready = None
    for name in ("M6_CLOSED", "BLENDER_CLOSED"):
        closed = load(folder/(name+".json"))
        need(not closed["forced"] and closed["exit_code"] == 0)
    need(load(folder/"AFTER.json") == dict(load(folder/"BEFORE.json"), requests=11))
    need(not any((folder/"delivery").iterdir()) and not (folder/"STATE.json").exists())
    return received


def ray(source, view, vertices, faces, point):
    """Ray/plane intersections on every real input triangle, then a 3D edge test."""
    cam = source["views"][view]
    mat = np.array(cam["world_camera"])
    n = cam["full_resolution"][0]
    pixel = np.array(point[view]["pixel"])
    xy = (pixel-n/2)*[1., -1.]*cam["scale"]/n
    v = mat[:3, 3]+mat[:3, :2]@xy
    axis = mat[:3, 2]/np.linalg.norm(mat[:3, 2])
    tri = vertices[faces]
    a, b, c = tri.transpose(1, 0, 2)
    h = np.cross(b-a, c-a)
    h /= np.linalg.norm(h, axis=1)[:, None]
    denom = h@axis
    need(abs(denom).min() > .1)
    t = np.einsum("ij,ij->i", h, v-a)/denom
    q = v-np.outer(t, axis)
    edges = np.roll(tri, -1, axis=1)-tri
    inside = np.einsum("ijk,ik->ij", np.cross(edges, q[:, None, :]-tri), h).min(axis=1) >= -1e-14
    visible = np.flatnonzero(inside & (t > 0))
    need(len(visible))
    j = visible[np.argmin(t[visible])]
    need(j == point["triangle"] == point[view]["triangle"])
    need(dist(q[j], point["world_m"]) < 1e-9)
    need(abs(t[j]-point[view]["depth_m"]) < 1e-9)
    return 1000*dist(q[j], point["world_m"])


def run(source, probes, dest):
    inputs = {}
    check = load(probes/"COMPARISON.json")["checks"]
    left = check["first+second"]["verdict"]["effect"]
    right = check["first+distant"]["verdict"]["effect"]
    marker = left["witness"]
    need(right["different_faces"] == 0 and left["above_scale_mm2"] > 0)
    stats, shots = [], []
    for k in ("current", "target", "low", "remote"):
        ref = load(source/"sources"/k/"SOURCE.json")
        with np.load(ref["native"]["path"], allow_pickle=False) as f:
            vs, tri = f["world"], f["triangles"]
        checked(ref["native"])
        if inputs:
            need(np.array_equal(faces, tri) and np.array_equal(vs[:, :2], vertices[:, :2]))
        else:
            faces, vertices = tri, vs
        inputs[k] = vs
        if k == "remote":
            continue
        reads = verify_wire(probes/k)
        result = load(probes/k/"RESULT.json")
        need(reads[1:] == [result["exact"], result["rounded"]])
        for pt in reads:
            need(pt["source_sha256"] == ref["source"]["sha256"] and
                 pt["ordered_vertices"] == faces[pt["triangle"]].tolist())
            for title in ("front", "oblique"):
                stats.append(ray(ref, title, vs, tri, pt))
        shots.append(dict(shape=k, seconds=result["elapsed_s"], wire_sha256=pin(probes/k/"WIRE.json")["sha256"],
                          delta_mm=1000*dist(reads[1]["world_m"], reads[2]["world_m"]),
                          max_reported_error_mm=max(p[v]["native_hit_error_mm"] for p in reads for v in ("front", "oblique")),
                          reads=[{h: pt[h] for h in ("pixel", "triangle", "barycentric", "world_m", "front", "oblique")}
                                 for pt in reads]))
    profile, evidence = None, {}
    ref_ids = {"first": "target", "second": "low", "distant": "remote"}
    for key, kind in ref_ids.items():
        w = source/"slots"/key/"workspace"
        body = load(w/"STUDY.json")
        report = body["report"]
        raw = load(w/"PROFILE.json")["profile"]["stations"]
        pts = [r["point"] for r in raw]
        need(body["candidate"]["fraction"] == 1. and body["writes"] == 0
             and body["geometry_edit_authorized"] is False and body["trial_authorized"] is False)
        shift = report["sample_projection"]["depth_change_mm"]
        lines = [dict(face=x["triangle"], weights=x["barycentric"], pixel=x["pixel"],
                      gap_mm=report["stations"][i]["current_minus_old_mm"], change_mm=shift[i])
                 for i, x in enumerate(pts)]
        item = dict(lines=lines, moving=report["vertices"], domain=report["affected_faces"])
        if profile:
            need(item == profile)
        else:
            profile = item
        evidence[kind] = pin(w/"STUDY.json")["sha256"]
    full = set(profile["domain"]) | {s["face"] for s in profile["lines"]}
    idx = sorted(set(map(int, faces[sorted(full)].ravel())))
    # Packed columns are in millimetres on the fixed front-facing graph.
    rows = [[i, *list(1000*vertices[i]), *[1000*inputs[k][i, 2] for k in ref_ids.values()]]
            for i in idx]
    test = dict(schema="m6.study.off_axis.v1", fixture="analytic", read_only=True, writes=0,
                trial_authorized=False, camera_z_mm=250., front_resolution=640,
                mm_per_pixel=ref["views"]["front"]["scale"]*1000/640, scale_mm=.021,
                columns=["id", "x", "y", "z", "first_z", "second_z", "distant_z"], vertices=rows,
                profile=profile, triangles=[[i, *map(int, faces[i])] for i in sorted(full)],
                slots=evidence, seconds=sum(r["seconds"] for r in shots),
                comparisons={"different": left, "remote": right},
                native=shots, ray_count=len(stats), independent_peak_mm=max(stats),
                outside_changes=int(np.count_nonzero(inputs["target"][:, 2] != inputs["remote"][:, 2])))
    need(test["outside_changes"] > 0 and marker["face"] in full)
    report = save(dest, test)
    print(json.dumps(dict(sha=report["sha256"], rays=len(stats), error_mm=max(stats), bytes=report["bytes"])))


if __name__ == "__main__":
    run(*(Path(v).resolve() for v in sys.argv[1:]))
