"""M4: choose at most one new ray direction for a blocked, observed trace.

This is geometry on the bound current mesh. It never acquires a photograph,
moves a Blender camera or substitutes another material point for the target.
"""
from hashlib import sha256
import math
import os
from pathlib import Path
import time

import numpy as np

from ._focus_geometry import _proof
from ._observation_line import _intervals, _material
from ._strip_geometry import Projection, Unproved, Work, blend, mix, require, xy_to_uv
from .reference_snapshot import Image, RESOLUTION_MM, digest


# Orbit the registered side basis around the front optical axis at the primary.
# Prefer the least change; a consistent tie break makes a decision reproducible.
_TURNS = (45, -45, 90, -90, 135, -135, 180)


def _alternate(surface, pivot, degrees):
    axis = surface.front.axis
    x, y, z = axis
    skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    radians = math.radians(degrees)
    turn = np.eye(3) + math.sin(radians)*skew + (1.-math.cos(radians))*(skew @ skew)
    side = surface.source["views"]["oblique"]
    pose = np.array(side["world_camera"], dtype=float)
    pose[:3, :3] = turn @ pose[:3, :3]
    pose[:3, 3] = pivot + turn @ (pose[:3, 3] - pivot)
    return dict(world_camera=pose.tolist(), scale=side["scale"],
                full_resolution=side["full_resolution"], clip=surface.side.clip)


def _angle(a, b):
    return math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), np.dot(a, b)))


def _target(front, xy, face):
    actual, w = front.first(xy_to_uv(xy, front.scale, front.n))
    require(face == actual, "trace_point_changed")
    return face, w


def _sample(surface, projection, image, view, target, role, key):
    """Both exact projection and the published binary64 ray must agree."""
    face, weights = target
    point = _proof(projection, None, face, weights)
    pixel = point["pixel"]
    i, w, _ = image.first(pixel)
    require(i == face and math.dist(w, weights) <= 1.e-7, "near_tie")
    world = list(map(float, mix(weights, projection.world_triangle(face))))
    matrix = np.asarray(view["world_camera"], dtype=float)
    z = matrix[:3, 2]
    uv = (np.asarray(pixel) - image.n/2)*image.step*[1, -1]
    start = (matrix[:3, 3] + matrix[:3, :2] @ uv) - image.clip[0]*z
    ray = [*start.tolist(), *(-image.axis).tolist(),
           float((image.clip[1] - image.clip[0])*np.linalg.norm(z))]
    require(all(math.isfinite(q) and abs(q) <= 1.e6 for q in ray), "unsupported_ray")
    return dict(role=role, index=key, ray=ray, point=point, world_m=world,
                polygon=int(surface.mesh["polygons"][i]), vertices=surface.faces[i].tolist(),
                loops=surface.mesh["triangle_loops"][i].tolist(), material=int(surface.slots[i]))


def _blocked(surface, front, side, proof):
    """Bind each private 118 diagnosis to one front point and a *different* old side point."""
    gaps = [i for i, state in enumerate(proof["intervals"]) if state == "occluded"]
    require(gaps and [x["gap"] for x in proof["witnesses"]] == gaps, "missing_blocker")
    anchors, initial = [], []
    for item in proof["witnesses"]:
        key = item["gap"]
        require(item["status"] == "two_distinct_hits", "ambiguous_blocker")
        trace, block = item["trace_front"], item["obstacle_oblique"]
        target = face, w = _target(front, trace["pixel"], item["trace_face"])
        views = surface.source["views"]
        original = _sample(surface, front, surface.front, views["front"], target, "front", key)
        tri, depths = side.tri(face)
        obstacle, hit = side.first(mix(w, tri))
        require(obstacle != face and obstacle == block["triangle"] and
                math.dist(hit, block["barycentric"]) <= 1.e-7, "different_blocker")
        lead = float(blend(w, depths) - blend(hit, side.tri(obstacle)[1]))
        require(lead*1000 > RESOLUTION_MM and
                abs(lead-item["oblique_depth_lead_m"]) < 1.e-9, "uncertain_lead")
        other = _sample(surface, side, surface.side, views["oblique"],
                        (obstacle, hit), "old_blocker", key)
        initial.extend((original, other))
        anchors.append((key, target))
    return anchors, initial


def _project(surface, view, work):
    return Projection(surface.world, surface.faces, view, view["clip"], work)


def _candidate(surface, view, work, front, trace, stations, anchors, log):
    image = Image(surface.mesh, view, view)
    angle = _angle(surface.front.axis, image.axis)
    move = _angle(surface.side.axis, image.axis)
    log.update(angle_from_front=angle, angle_from_oblique=move)
    require(20 <= angle <= 75 and move >= 10, "insufficient_baseline")
    # A candidate may not obtain visibility by clipping away a nearer object.
    new = _project(surface, view, work)
    nums, denominator = new.axes[2]
    require(min(nums) > new.near*denominator and max(nums) < new.far*denominator,
            "scene_clipped")
    ids = [face for _, _, face in trace[2]]
    a,b,c = surface.world[surface.faces[ids]].transpose(1,0,2)
    normals = np.cross(b-a, c-a)
    require(np.all(normals @ image.axis > .15*np.linalg.norm(normals, axis=1)),
            "grazing_trace")
    # It is insufficient to miss the original blocker if this view introduces
    # another hidden interval, even one too narrow for all five stations.
    states, _ = _intervals(front, new, trace, diagnose=False)
    log["intervals"] = states
    require(states == ["visible"]*4, "incomplete_trace")
    samples = [_sample(surface, new, image, view, target, "station", i)
               for i, target in enumerate(stations)]
    samples.extend(_sample(surface, new, image, view, target, "recovered", gap)
                   for gap, target in anchors)
    return samples


def plan(surface, obs, proof, *, deadline):
    """Bounded search. Clear, ambiguous and unsupported observations never issue rays."""
    work = Work(deadline)
    out = dict(attempts=[], work=work.counts, alternative=None, samples=[])
    if proof["status"] == "visible":
        return dict(out, reason="already_visible")
    if "unknown" in proof["intervals"] or proof["status"] != "occluded":
        return dict(out, reason="unconfirmed_interval")
    def registered(role):
        return _project(surface, dict(surface.source["views"][role],
                                      clip=surface.cameras[role]["clip"]), work)
    try:
        work.use("box_queries", 0, 4096)
        front, side = registered("front"), registered("oblique")
        trace = _material(front, surface.mesh, obs)
        stations = [_target(front, p["pixel"], p["triangle"]) for p in obs["profile"]["stations"]]
        anchors, old = _blocked(surface, front, side, proof)
        pivot = np.array(obs["point"]["world_m"], dtype=float)
        for turn in _TURNS:
            work.use("box_queries", 0, 4096)
            row = {"turn_degrees": turn}
            out["attempts"].append(row)
            view = _alternate(surface, pivot, turn)
            try:
                samples = _candidate(surface, view, work, front, trace, stations, anchors, row)
            except Unproved as exc:
                row.update(reason=str(exc))
                if str(exc) == "budget_exceeded":
                    raise
                continue
            work.use("box_queries", 0, 4096)
            row["reason"] = "whole_trace_visible"
            return dict(out, reason="pending_native_check", alternative=view,
                        samples=old+samples, gaps=[gap for gap,_ in anchors])
    except Unproved as exc:
        return dict(out, reason=str(exc))
    return dict(out, reason="no_supported_direction")


def observe_native(root, port, binding, rays):
    """Same resident Blender only. A missing or changed reader cannot be bootstrapped."""
    from .blender_mcp_host import BlenderMCPHost
    path_hash = sha256(os.fsencode(os.path.normcase(str((root/"input.blend").resolve(strict=True))))).hexdigest()
    host = BlenderMCPHost(Path(__file__).resolve().parents[1], port=port, timeout_s=5.)
    try:
        with host.observation_transaction():
            return host.reobserve_registered_trace(path_hash, binding, rays,
                                                   time.perf_counter_ns() + 5_000_000_000)
    finally:
        host.close()


def validate_hits(samples, binding, reply):
    """Native support is all-or-nothing. Never turn a nearby hit into the requested face."""
    rays = [s["ray"] for s in samples]
    require(type(reply) is dict and set(reply) == {"schema","binding_sha256","rays_sha256",
            "hits","state_checks","read_only","execution_authority","writes"}
            and reply.get("schema") == "m4.trace_hits.v1"
            and reply.get("binding_sha256") == binding and reply.get("rays_sha256") == digest(rays)
            and reply.get("read_only") is True and reply.get("execution_authority") is False
            and type(reply.get("writes")) is int and reply["writes"] == 0
            and type(reply.get("state_checks")) is int and reply["state_checks"] == 2
            and type(reply.get("hits")) is list and len(reply["hits"]) == len(samples)
            and len(samples) in (8,11,14,17), "different_native_readback")
    deltas = []
    for expect, hit in zip(samples, reply["hits"]):
        if hit is None:
            return dict(confirmed=False, reason="native_miss")
        require(type(hit) is dict and set(hit) == {"polygon","vertices","loops","material","world_m"}
                and type(hit["world_m"]) is list and len(hit["world_m"]) == 3 and
                all(type(x) in (int,float) and math.isfinite(x) for x in hit["world_m"]),
                "malformed_native_hit")
        if any(digest(hit[tag]) != digest(expect[tag]) for tag in ("polygon","vertices","loops","material")):
            return dict(confirmed=False, reason="native_face_mismatch")
        error = 1000*math.dist(hit["world_m"], expect["world_m"])
        if error > RESOLUTION_MM:
            return dict(confirmed=False, reason="native_point_mismatch")
        deltas.append(error)
    return dict(confirmed=True, reason="native_confirmed", native_error_mm=deltas)
