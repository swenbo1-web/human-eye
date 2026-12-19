"""Compare bounded planning with one fixed replacement on the same current traces.

The exhaustive family covers all 128 subsets of blocked poses. A second
family puts unrelated obstacles at continuously random bearings and radii.
No generated positions, budgets or masks are sent to the planner.
"""
from collections import Counter
from hashlib import sha256
import json
from math import sin, cos, pi, radians, tan
from pathlib import Path
import random
import sys
from time import perf_counter

import numpy as np


SEED = 119647
TURNS = (45, -45, 90, -90, 135, -135, 180)


def rotation(index, t):
    a, b = (index + 1) % 3, (index + 2) % 3
    R = np.eye(3)
    R[a,a] = R[b,b] = cos(t)
    R[a,b], R[b,a] = -sin(t), sin(t)
    return R


def carrier(rng, k, masks):
    from verification.test_reference_strip import specimen
    meshes, sources, cameras, _ = specimen()
    mesh, src = meshes["current"], sources["current"]
    src["units_m"] = 1
    # The front line is x in [-.002, .002], at -0.9 mm on this plane.
    middle = np.array([0., -.0009, 0.])
    shelf = []
    def add(center, r):
        # Front-parallel, possibly back-facing. Registration is independent
        # of the rotation and displacement applied to the entire scene below.
        tri = np.array([[-r, -r, 0.], [r, -r, 0.], [0., r, 0.]])
        tri = tri @ rotation(2, rng.uniform(-pi, pi)).T
        shelf.append(center + (tri if rng.choice([1,0]) else tri[::-1]))

    yaw, roll = [rng.uniform(-pi, pi) for _ in range(2)]
    pitch = radians(rng.uniform(23., 66.))
    def side(phase):
        return rotation(2, yaw+radians(phase)) @ rotation(1, pitch) @ rotation(2, roll)

    def occlude(turn, gap):
        here = middle + [(.001 * (gap+rng.uniform(.22,.78)-2)),0.,0.]
        radius = 10**rng.uniform(-7.7, -4.45)
        add(here + side(turn)[:,2]*rng.uniform(.025,.033), radius)

    # At least one gap in the original view, even for the free-angle family.
    for gap in rng.sample(range(4), 1+k%4):
        occlude(0, gap)
    if masks:
        for i, turn in enumerate(TURNS):
            if k & (1 << i):
                occlude(turn, rng.randrange(4))
    else:
        # Only one explicitly targeted direction above. Other obstacles
        # are sampled on a full cone independently of the seven allowed turns.
        for _ in range(rng.randint(4, 28)):
            radius = rng.uniform(.00025,.0024)
            d = rng.uniform(.006,.012)
            a = rng.uniform(-pi, pi)
            add(middle+[cos(a)*d, sin(a)*d, d/tan(pitch)], radius)
    for i, tri in enumerate(shelf):
        mesh["triangles"] = np.vstack((mesh["triangles"], np.arange(4+3*i,7+3*i)))
        mesh["triangle_loops"] = np.vstack((mesh["triangle_loops"], np.arange(7+3*i,10+3*i)))
        mesh["polygons"] = np.append(mesh["polygons"], 6+i)
        mesh["material_slots"] = np.append(mesh["material_slots"], 1)
    axes = rotation(2, rng.uniform(-pi, pi)) @ rotation(0, rng.uniform(-1.5, 1.5))
    offset = np.array([rng.uniform(-2.,2.) for _ in range(3)])
    mesh["world"] = np.vstack((mesh["world"], *shelf)) @ axes.T + offset
    def pose(rotation, center):
        m = np.eye(4)
        m[:3,:3] = axes @ rotation
        m[:3,3] = offset + axes @ center
        return m.tolist()
    front, oblique = src["views"]["front"], src["views"]["oblique"]
    front["world_camera"] = pose(np.eye(3), [0.,0.,.2])
    oblique["world_camera"] = pose(side(0), .2*side(0)[:,2])
    # Form every candidate directly from yaw/pitch/roll, with a noncentral
    # orbit pivot. Do not ask the runtime to calculate any reference pose.
    reference = {}
    for a in TURNS:
        c = .2*side(a)[:,2] + middle - rotation(2, radians(a)) @ middle
        reference[a] = dict(oblique, world_camera=pose(side(a), c))
    return mesh, src, cameras["current"], reference


def run(masks):
    from human_eye_plugin._focus_geometry import focus_in_region
    from human_eye_plugin._observation_line import verify_trace
    from human_eye_plugin.assisted_focus import GRID_POLICY
    from human_eye_plugin._reobserve import plan
    from human_eye_plugin.reference_snapshot import Surface, Unproved
    from independent import audit
    rng = random.Random(SEED if masks else SEED+1)
    decisions, availability, nchecks = Counter(), Counter(), Counter()
    claimed = Counter()
    rows, elapsed = [], []
    for k in range(128):
        mesh, source, cameras, candidates = carrier(rng,k,masks)
        views = source["views"]
        s = Surface(mesh, source, {v:dict(q, **cameras[v]) for v,q in views.items()})
        obs = focus_in_region(mesh,source,cameras,[35,57,165,161],policy=GRID_POLICY,anchor=(6,6))
        if obs["status"] != "observed":
            if masks:
                raise ValueError((k,"missing_input"))
            decisions["front_or_primary_unconfirmed"] += 1
            rows.append([k,obs["reason"]])
            continue
        try:
            known = all(s.dual_hit(p["pixel"])[0] == p["triangle"] for p in obs["profile"]["stations"])
        except Unproved as exc:
            if str(exc) != "oblique_disagrees":
                raise
            known = False
        if not known:
            if masks:
                raise ValueError((k,"missing_station"))
            decisions["incomplete_original_stations"] += 1
            rows.append([k,"missing_station"])
            continue
        line = verify_trace(s,obs,deadline=None)
        initial = audit(mesh,views,cameras,obs)
        if initial["intervals"] != line["intervals"] or line["status"]!="occluded":
            raise ValueError((k,"original_disagreement"))
        begin = perf_counter()
        out = plan(s,obs,line,deadline=begin+4)
        elapsed.append(perf_counter()-begin)
        if out["reason"] not in ("pending_native_check","no_supported_direction"):
            raise ValueError((k,"unsupported",out["reason"]))
        truth = {angle:audit(mesh,dict(views,oblique=cam),cameras,obs)["intervals"]
                 for angle,cam in candidates.items()}
        clear = [a for a in TURNS if truth[a]==["visible"]*4]
        if masks and clear != [a for i,a in enumerate(TURNS) if not k & (1 << i)]:
            raise ValueError((k,"designed_mask_invalid",clear))
        eligible = len(clear)
        choice = clear[0] if clear else None
        attempts = out["attempts"]
        if [step["turn_degrees"] for step in attempts] != list(TURNS[:TURNS.index(choice)+1] if clear else TURNS):
            raise ValueError((k,"nonminimal_search"))
        for step in attempts:
            if step.get("intervals") != truth[step["turn_degrees"]]:
                raise ValueError((k,"different_interval",step))
        if choice is None:
            if out["alternative"] is not None or out["samples"]:
                raise ValueError((k,"false_success"))
            decisions["all_blocked"] += 1
        else:
            if (not out["alternative"] or
                    not np.allclose(out["alternative"]["world_camera"],
                                    candidates[choice]["world_camera"],rtol=0,atol=1.e-13) or
                    len(out["samples"]) != 5+3*initial["intervals"].count("occluded")):
                raise ValueError((k,"wrong_output"))
            decisions["adaptive"] += 1
        for angle in clear:
            claimed[angle] += 1
        nchecks[len(attempts)] += 1
        availability[eligible] += 1
        rows.append([k,initial["intervals"],truth,choice])
    return dict(total=len(rows), planned=len(elapsed), decisions=decisions, safe_by_fixed_turn=claimed,
                clear_direction_count=availability, checked_turns=nchecks,
                oracle_pose_count=7*len(elapsed), runtime_pose_count=sum(i*v for i,v in nchecks.items()),
                peak_seconds=max(elapsed),median_seconds=float(np.median(elapsed)),
                decisions_sha256=sha256(json.dumps(rows,separators=(",",":")).encode()).hexdigest())


if __name__=="__main__":
    installed, destination = map(Path,sys.argv[1:])
    here = Path(__file__).resolve()
    sys.path[:0] = [str(installed),str(here.parents[2]),str(here.parents[1]/"m4_observation_118")]
    import human_eye_plugin
    if Path(human_eye_plugin.__file__).resolve().parents[1]!=installed.resolve(strict=True):
        raise RuntimeError("wrong_import")
    record = dict(seed=SEED,mask=run(True),free=run(False))
    with destination.open("x",encoding="utf8") as f:
        json.dump(record,f,indent=2,allow_nan=False)
    print(json.dumps(record))
