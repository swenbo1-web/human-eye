"""A two-block, read-only comparison of protected axial proposals. Never opens Blender."""
from pathlib import Path
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (HERE,need,loaded,read,verify,pin,save,sources_lock,verify_sources,ensure_isolated,hashed)
from stroke import (original,Problem,encode,evaluate,admissible,area,angle,normals,mass_error)
import trajectory
import cones
import duality
import intake

FILES = ('STROKE_PLAN.md','stroke.py','cones.py','duality.py','trajectory.py',
         'stroke_run.py','stroke_tests.py','paths.py','intake.py')
ROLES = ('base','split','smooth')


def method():
    return sources_lock(HERE/f for f in FILES)


def lock(root,dependencies):
    engine = cones.runtime(dependencies)
    entries = {}
    for name,folder in (('G',root),('H',root/'transfer')):
        entries[name] = pin(folder/'trial01/LOCK.json')
    return save(root/'FORMULA.json',dict(files=method(),source_blocks=entries,
          roles=ROLES,solver=engine.Highs().version(),numpy=np.__version__,
          interpreter=sys.version,dependencies=cones.INSTALL,
          development="G, with G13 as the first case",test="H registration only, not yet read",
          primary="base",hard_guards="additional experimental protection, no authority from observation"))


def prepare(root,record):
    """Reload the authenticated base evidence in the original, isolated runtime."""
    from human_eye_plugin.reference_snapshot import open_snapshot
    row = loaded(record)
    capture = loaded(row["measurement"])
    info,snap = intake.inspect(root/"base",capture["receipts"]["base"])
    need(info==row["receipt"]["base"])
    if snap is None:
        need(not row["study"] and not info["estimate"])
        return None,None,None,None
    current,_ = open_snapshot(**snap)
    plans = loaded(capture["plans"])["pairs"]
    mid = read(root/'base/workspace/PROFILE.json')["profile"]["stations"][2]["point"]
    return current,snap,plans,mid


def load_problem(row,meta,mid):
    job = original(row,meta)
    job.anchor = mid["triangle"],np.array(mid["barycentric"])
    need(np.all(job.anchor[1]>=0.) and abs(job.anchor[1].sum()-1)<1.e-10)
    return job


def unsafe(job,candidate):
    """No file produced for these hypothetical unguarded motions."""
    out = {}
    for name,mask in (("original",job.moving),("held_coordinates",~job.protected)):
        t = job.demand*mask*candidate["fraction"]
        coords = job.mm.copy()
        coords[:,2] += job.sign*t
        new = normals(coords,job.tri)
        angles = angle(new[job.risk],job.all_normal[job.risk])
        rms = mass_error(job.demand-t,job.patch,job.areas)
        if name=="original":
            need(abs(rms-candidate["after_rms_mm"])<1e-9)
        out[name] = dict(would_move_protected=int(np.count_nonzero(t[job.protected])),
             would_tilt_protected=int(np.count_nonzero(angles>1e-8)),
             max_protected_angle_deg=float(angles.max(initial=0.)),rms_mm=rms,total_mm=float(t.sum()))
    return out


def endpoint(job,current,key):
    from human_eye_plugin.reference_snapshot import Surface
    from human_eye_plugin.reference_footprint import visible_faces,Unproved
    xyz = job.xyz.copy()
    xyz[:,2] = evaluate(xyz[:,2],key)
    try:
        moved = Surface(dict(current.mesh,world=xyz),current.source,current.cameras)
        counts = visible_faces(moved,job.support.tolist(),time.perf_counter()+30.)
        return dict(ok=True,counts=counts)
    except Unproved as err:
        return dict(ok=False,error=str(err))


def summary(job,key,a):
    result = job.statistics(key)
    x = job.motion(key)
    old = job.motion(a)
    residual = job.demand-x
    larger = x>old
    smaller = x<old
    exact_rms = mass_error(residual,job.patch,job.areas)
    need(abs(result['rms_mm']-exact_rms)<1e-12)
    result.update(key_sha=hashed(key.astype("<f4").tobytes()),
           per_vertex_more_than_A=int(larger.sum()),per_vertex_less_than_A=int(smaller.sum()),
           max_point_loss_vs_A_mm=float((old-x).max(initial=0.)),
           below_repeat_limit=bool(result["rms_mm"]<=.021),
           gain_vs_A_mm=job.statistics(a)["rms_mm"]-exact_rms)
    return result


def admissible_ramp(job):
    failures = []
    for k in range(64,-1,-1):
        key = encode(job,job.hi*(k/64))
        s = job.statistics(key)
        if not admissible(s):
            failures.append(dict(k=k,peak=s["peak_mm"],total=s["total_mm"],bend=s["max_added_deg"],
                                 orientation=s["closest_orientation_cos"]))
            continue
        audit = trajectory.proof(job,key)
        if audit["ok"]:
            return key,k,audit,failures
        failures.append(dict(k=k,audit=audit))
    raise ValueError("unchanged endpoint refused")


def verify_candidate(job,a,key,mode):
    s = summary(job,key,a)
    q = dict(proposal=s,accepted=False)
    if not cones.physical_caps(job,key,a,mode):
        q["reason"]="post_storage_constraints"
    elif s["gain_vs_A_mm"]<0. and mode!="old_jump":
        q["reason"]="worse_rms"
    else:
        audit = trajectory.proof(job,key)
        q["interval"]=audit
        if not audit["ok"]:
            q["reason"]="trajectory_not_proved"
        else:
            q["accepted"]=True
    return q


def solve(job,current,row,folder):
    started = time.perf_counter()
    result = dict(moving=int(job.moving.sum()),protected=int(job.protected.sum()),
          free=len(job.free),halo=int((job.locked & ~job.protected).sum()),faces=len(job.support),
          length=len(job.tri),edges=len(job.edges),active_faces=len(job.actual_faces),
          site_station=2,reference_anchor=row["report"]["anchor"],sign_z=job.sign,
          initial_mm=job.initial,area_mm2=float(job.areas.sum()),unguarded=unsafe(job,row["candidate"]))
    need(abs(job.initial-row["report"]["before_rms_mm"])<1.e-9)
    blank = job.xyz[:,2].astype(np.float32)
    result['unchanged'] = summary(job,blank,blank)
    if not len(job.free):
        return dict(result,status="no_free_vertices")
    a,k,audit,failures = admissible_ramp(job)
    when = time.perf_counter()
    vis = endpoint(job,current,a)
    result["A"] = dict(stats=summary(job,a,a),audit=audit,step=k,failures=failures,
            calculation_s=when-started,endpoint=vis,endpoint_s=time.perf_counter()-when)
    if not vis["ok"]:
        return dict(result,status="guarded_scalar_visibility_unproved")
    if not k or not result["A"]["stats"]["changed_vertices"]:
        return dict(result,status="no_proved_scalar_progress")
    keys = dict(A=a)
    for mode in cones.MODES:
        when = time.perf_counter()
        key,reason = cones.proposal(job,a,mode)
        proposal = time.perf_counter()
        out = dict(accepted=False,reason=reason) if key is None else verify_candidate(job,a,key,mode)
        checked = time.perf_counter()
        if out["accepted"]:
            if np.array_equal(key,a):
                out['endpoint'] = dict(ok=True,identical_to="A")
            else:
                out['endpoint'] = endpoint(job,current,key)
                if not out["endpoint"]["ok"]:
                    out.update(accepted=False,reason="unproved_endpoint")
        out.update(propose_s=proposal-when,check_s=checked-proposal,endpoint_s=time.perf_counter()-checked)
        if out["accepted"] or mode!="old_jump":
            final = key if out["accepted"] else a
            keys[mode] = final
            out.update(stats=summary(job,final,a),fallback=not out["accepted"])
        result[mode]=out
    before = time.perf_counter()
    result["upper_scalar"] = trajectory.uniform_limit(job,k)
    lower,proof = duality.certify(job,a,keys["B"],result["upper_scalar"])
    result.update(lower=lower,multipliers=proof,lower_s=time.perf_counter()-before)
    need(lower["physical_rms_lower_mm"]<=min(result[q]["stats"]["rms_mm"] for q in keys)+1.e-11)
    need(result["B"]["stats"]["per_vertex_less_than_A"]==0)
    path = folder.with_suffix('.npz')
    with path.open("xb") as f:
        np.savez_compressed(f,vertices=job.free.astype('<i4'),
                            **{q:key[job.free].astype("<f4") for q,key in keys.items()})
    result.update(keys=pin(path),status="guarded",elapsed_s=time.perf_counter()-started)
    return result


def experiment(trial,out,key,measurement):
    item = loaded(measurement)
    t0 = time.perf_counter()
    current,snapshot,plans,station = prepare(trial/key,measurement)
    rows = {}
    for name in ROLES:
        if current is None:
            info = item["receipt"]["base"]
            rows[name] = dict(status="no_profile",cause=info["reason"])
            continue
        pair,row = loaded(plans[name]),loaded(item['study'][name])
        again,t = intake.estimate(snapshot,pair)
        need(again==row,"original estimate not reproduced")
        repeat = dict(input=plans[name],request=item['study'][name],reassess_s=t)
        if row['status']!='bounded_estimate':
            need(row['status']=='unknown' and row['candidate'] is None and not row['writes'])
            rows[name] = dict(repeat,status="not_issued",cause=row["reason"])
            continue
        job = load_problem(row,pair,station)
        need(np.array_equal(job.xyz,current.world) and np.array_equal(job.tri,current.faces))
        result = solve(job,current,row,out/f'{key}-{name}')
        result.update(repeat)
        rows[name] = result
    return dict(key=key,source=measurement,plans=rows,elapsed_s=time.perf_counter()-t0,
                writes_to_source=0,trial_authorized=False)


def run(root,dep,group,analysis,output,formula):
    stamp = pin(root/'FORMULA.json')
    need(stamp["sha256"]==formula)
    meta = loaded(stamp)
    need(meta["files"]==method() and meta["dependencies"]==cones.INSTALL)
    cones.runtime(dep)
    folder = root if group=='G' else root/'transfer'
    trial = folder/'trial01'
    inp = pin(trial/analysis/'RESULTS.json')
    block = loaded(inp)
    need(block['index']['lock']==meta['source_blocks'][group])
    verify_sources(loaded(block['index']['lock'])['files'])
    intake.install(loaded(block['index']['deployment']))
    out = folder/output
    out.mkdir()
    keys = [f'{group}{s}{k}' for s in range(1,7) for k in range(1,4)]
    need(sorted(block["issued"])==keys)
    cases = {}
    for key in keys:
        row = experiment(trial,out,key,block["issued"][key])
        cases[key] = save(out/(key+'.json'),row)
        value = row["plans"]["base"]
        marks = [round(value[m]["stats"]["rms_mm"],5) for m in ("A","B","E")] if value["status"]=="guarded" else []
        print(key,value["status"],*marks,round(row["elapsed_s"],2),flush=True)
    verify_sources(meta["files"])
    return save(out/'RESULTS.json',dict(formula=stamp,group=group,index=inp,applications=cases))


if __name__=="__main__":
    ensure_isolated()
    root,dep = [Path(p).resolve(strict=True) for p in sys.argv[1:3]]
    print(lock(root,dep) if len(sys.argv)==3 else run(root,dep,*sys.argv[3:]))
