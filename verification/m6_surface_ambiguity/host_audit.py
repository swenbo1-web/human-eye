"""Recompute offline on a new host_lab run. No live session or reusable authority."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json
import sys
import time
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from human_eye_plugin.reference_snapshot import Surface, open_snapshot
from human_eye_plugin.reference_surface_plan import study_registered_surface, _previous
from human_eye_plugin.reference_footprint import Scope, pair_delta, visible_faces
from human_eye_plugin.surface_reference import ReferenceIntent
from human_eye_plugin.reference_residual import excess_area_mm2
from host_lab import CASES, load
from surface import Chart, solve, witness, directional_caps
from path_bound import line, rational_path
from hinge import solve_hinge
from independent import score, path_check


def require(ok, message):
    if not ok:
        raise ValueError(message)


def raw(pin):
    data = Path(pin["path"]).read_bytes()
    require(len(data) == pin["bytes"] and sha256(data).hexdigest() == pin["sha256"], "evidence drift")
    return data


def inspect_slot(folder, jobs, run, name):
    job = json.loads(raw(jobs[name]))
    receipt = json.loads(raw(run["cases"][name]))
    public = load(folder/"PAGES.json")["summary"]
    lines = json.loads(raw(receipt["response"]))
    w = folder/"workspace"
    require(public["calls"] == receipt["calls"] == lines["calls"] and not public["trial_authorized"]
            and public["health"] == "unknown" and not receipt["writes"]
            and not any((w/"delivery").iterdir()) and not (w/"STATE.json").exists(), "not read only")
    before, after, exit_record = [load(folder/(s+".json")) for s in ("BEFORE", "AFTER", "BLENDER_CLOSED")]
    require(not exit_record["forced"] and exit_record["exit_code"] == 0 and
            exit_record["pid"] == before["pid"] and after == dict(before, requests=receipt["requests"]),
            "scene changed")
    owner = load(w/"m4_actual"/"OWNER_STDOUT.json")
    obs = json.loads(raw(owner["observation"]))
    live = json.loads(raw(owner["live"]))
    seal = json.loads(raw(owner["seal"]))
    require(seal["live"] == owner["live"] and seal["observation"] == owner["observation"],
            "mismatched receipts")
    for obj in (public, lines, live, obs):
        require(obj["read_only"] is True and obj["geometry_edit_authorized"] is False
                and obj["writes"] == 0, "unsafe receipt")
    facts = dict(calls=receipt["calls"], primary=public["primary"], reference=public["reference"],
                 estimate=public["estimate"], closed=True, writes=0,
                 geometry_edit_authorized=False, trial_authorized=False,
                 slot_seconds=receipt["elapsed_s"], read_seconds=receipt["review_s"])
    if name == "skip":
        require(obs["status"] == "unknown" and not public["primary"] and not public["estimate"]
                and facts["calls"]["m6"] == 0, "unexpected fallback")
        return facts, None
    current = obs["current"]
    profile = (w/"PROFILE.json").read_bytes()
    snap = dict(profile=profile, profile_sha256=sha256(profile).hexdigest(),
                live=raw(owner["live"]), live_sha256=owner["live"]["sha256"],
                region_xyxy_px=job["region"], binding_sha256=live["binding_sha256"],
                observation=raw(owner["observation"]), native=raw(current["native"]))
    surface, points = open_snapshot(**snap)
    pair = job["reference"]
    if pair is None:
        require(not public["estimate"] and not public["reference"], "invented reference")
        return facts, None
    pair["scope"] = Scope(**{k: tuple(v) if k in ("region", "licensed", "held") else v
                            for k, v in pair["scope"].items()})
    pair["intent"] = ReferenceIntent(**pair["intent"])
    study = study_registered_surface(snapshot=snap, deadline=time.perf_counter()+30,
                                     include_numbers=True, **pair)
    require(study == load(w/"STUDY.json"), "nonreproducible study")
    facts["reason"] = study.get("reason")
    if name in ("wrong_current", "stale_scope"):
        require(study["status"] == "unknown" and not public["estimate"], "invalid pair accepted")
        return facts, None
    require(study["status"] == "bounded_estimate" and study["candidate"]
            and set(study["report"]["proof"]) == {"current", "historical", "estimated"},
            "incomplete comparison")
    scope = pair["scope"]
    old = _previous(pair["registration"], pair["intent"], scope, surface, live)
    return facts, (surface, old, points[2], scope, study)


def comparison(rows):
    """Retrospective numerical comparison on the same synthetic immutable input only.

    Never compose live identifiers or claim two sessions shared a token.
    """
    cur, _, primary, scope, study = rows[0]
    ids = set(study["report"]["vertices"])
    settings = lambda sc: {k: v for k, v in asdict(sc).items()
                           if k not in ("pair_sha256", "historical_sha256")}
    for other, _, pt, sc, item in rows:
        require(other.source == cur.source and other.cameras == cur.cameras
                and all(np.array_equal(other.mesh[k], v) for k, v in cur.mesh.items())
                and settings(sc) == settings(scope) and pt == primary, "unrelated current input")
        ids &= set(item["report"]["vertices"])
    free = np.zeros(len(cur.world), dtype=bool)
    free[sorted(ids)] = True
    touched = np.flatnonzero(free[cur.faces].any(axis=1))
    require(len(touched) > 0 and all(set(touched) <= set(row[4]["report"]["affected_faces"])
                                     for row in rows), "unsupported footprint")
    ch = Chart(cur.world[:, :2]*1000, cur.faces, free, peak=scope.peak_mm, total=scope.total_mm)
    q = np.stack([pair_delta(cur, old) for _, old, *_ in rows])
    z = cur.world[:, 2]*1000
    fields = {"joint_lp": solve(ch, q)}
    sign = int(np.sign(q[0, list(ids)[0]]))
    if np.all(sign*q[:, free] > 0):
        fields["joint_line"] = line(ch, z, directional_caps(ch, q, sign, 0.))
    fields["joint_hinge"] = solve_hinge(ch, z, q)
    for k, v in enumerate(rows):
        old, item = v[1], v[4]
        step_ids = item["report"]["vertices"]
        world = cur.world.copy()
        world[step_ids] += item["candidate"]["fraction"]*(old.world[step_ids]-world[step_ids])
        fields["original_"+str(k)] = 1000*(world[:, 2]-cur.world[:, 2])
    out = {}
    for key, b in fields.items():
        joint = key.startswith("joint_")
        # Single-target controls can use their original whole patch. They
        # are outside the intersection and never joint proposals.
        ii = touched if joint else np.array(rows[int(key[-1])][4]["report"]["affected_faces"])
        world = cur.world.copy()
        world[:, 2] += b*.001
        candidate = Surface(dict(cur.mesh, world=world), cur.source, cur.cameras)
        visible_faces(candidate, ii.tolist(), time.perf_counter()+25.)
        step = pair_delta(cur, candidate)
        xyz = world[:, 2]*1000
        verified, pairs = rational_path(ch.xy, ch.faces, z, xyz)
        path = path_check(ch, z, step)
        gap, harm = witness(ch, q, step)
        if joint:
            require(max(gap, harm) < 1e-9 and not path["fixed_moves"]
                    and path["peak_mm"] <= scope.peak_mm+1e-9 and path["total_mm"] <= scope.total_mm+1e-9
                    and verified and path["added_deg"] <= 8.+1e-9, "joint field outside bounds")
        primary_delta = -np.asarray(primary["barycentric"]) @ step[ch.faces[primary["triangle"]]]
        stats = []
        for j, row in enumerate(rows):
            old = row[1]
            faces = ch.faces[ii]
            v = old.world[faces]*1000
            area = np.linalg.norm(np.cross(v[:, 1]-v[:, 0], v[:, 2]-v[:, 0]), axis=1)*.5
            met = score(faces, area, q[j], step)
            met["excess_mm2"] = excess_area_mm2((q[j]-step)[faces], area)
            if met["face"] >= 0:
                met["face"] = int(ii[met["face"]])
            if key == "original_"+str(j):
                expected = row[4]["candidate"]
                require(abs(met["rms_mm"]-expected["after_rms_mm"]) < 1e-9 and
                        abs(primary_delta-row[4]["report"]["sample_projection"]["depth_change_mm"][2])
                        < 1e-8, "old estimate does not reproduce")
            stats.append(met)
        out[key] = dict(eligible_as_joint=joint, faces=len(ii), verified=verified,
                        pairs=pairs, primary_depth_change_mm=float(primary_delta),
                        gap_mm=gap, harm_mm=harm, comparisons=stats, **path)
    return dict(shared_vertices=len(ids), shared_faces=len(touched),
                references=len(rows), analytical_only=True, trial_authorized=False, fields=out)


def run(root):
    jobs = load(root/"plans"/"LOCK.json")["jobs"]
    run = load(root/"RUN.json")
    slots, inputs = {}, {}
    for name in CASES:
        slots[name], inputs[name] = inspect_slot(root/"slots"/name, jobs, run, name)
    require(all(slots[name]["primary"] == slots["current"]["primary"] for name in
                ("toward", "milder", "away")), "different primary")
    groups = {"single": ["toward"], "compatible": ["toward", "milder"],
              "opposite": ["toward", "away"]}
    return dict(slots=slots, groups={k: comparison([inputs[n] for n in group])
                                   for k, group in groups.items()})


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve(strict=True)), indent=2))
