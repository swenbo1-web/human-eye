"""Replay the exact snapshot with a separately supplied historical travel limit.

Evidence only. Does not call a service or involve another current capture.
"""
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import sys
import time


def verified(pin):
    raw = Path(pin["path"]).read_bytes()
    if len(raw) != pin["bytes"] or sha256(raw).hexdigest() != pin["sha256"]:
        raise ValueError("changed input")
    return raw


def replay(parent, limit):
    lock = json.loads((parent/"PLAN_LOCK.json").read_bytes())
    plan = json.loads(verified(lock["plans"]["profile"]))
    home = parent/"profile/workspace"
    installation = json.loads(verified(plan["installation"]))
    site = Path(installation["installation"])
    for line in installation["members"]:
        if sha256((site/line["path"]).read_bytes()).hexdigest() != line["sha256"]:
            raise ValueError("changed runtime")
    sys.path.insert(0, str(site))
    from human_eye_plugin.reference_footprint import Scope
    from human_eye_plugin.reference_snapshot import digest
    from human_eye_plugin.reference_surface_plan import ReferenceIntent, study_registered_surface
    ref = plan["reference"]
    full = Scope(**{k:tuple(v) if k in ("region","licensed","held") else v for k,v in ref["scope"].items()})
    intent = ReferenceIntent(**ref["intent"])
    pins = json.loads((home/"m4_actual/OWNER_STDOUT.json").read_bytes())
    prof = (home/"PROFILE.json").read_bytes()
    obs = verified(pins["observation"])
    native = verified(json.loads(obs)["current"]["native"])
    live = verified(pins["live"])
    source = dict(profile=prof, profile_sha256=sha256(prof).hexdigest(), observation=obs, live=live,
                  native=native, live_sha256=pins["live"]["sha256"], region_xyxy_px=plan["region"],
                  binding_sha256=json.loads(live)["binding_sha256"])
    prior = json.loads((home/"STUDY.json").read_bytes())
    if not (prior["source_scope_sha256"] == ref["scope_sha256"] == digest(asdict(full))
            and prior["binding_sha256"] == source["binding_sha256"] and 0 < limit < full.total_mm):
        raise ValueError("not the locked snapshot")
    rows = {}
    def test(name, scope=full, *, reject=True, **kwargs):
        args = dict(snapshot=source, scope=scope, scope_sha256=digest(asdict(scope)),
                    intent=intent, registration=ref["registration"], deadline=time.perf_counter()+25)
        start = time.perf_counter()
        answer = study_registered_surface(**dict(args, **kwargs))
        if not (answer["writes"] == 0 and not answer["trial_authorized"]
                and not answer["geometry_edit_authorized"] and answer["read_only"]
                and (answer["candidate"] is None) == reject):
            raise ValueError("control failed " + name)
        rows[name] = dict(seconds=time.perf_counter()-start, result=answer)
    test("budget", replace(full, total_mm=limit), reject=False)
    test("wrong_binding", snapshot=dict(source, binding_sha256="f"*64))
    test("wrong_file", registration=dict(ref["registration"], sha256="e"*64))
    test("changed_intent", intent=replace(intent, semantic_target="other"))
    test("stale_limit", replace(full,total_mm=limit), scope_sha256=ref["scope_sha256"])
    test("other_history", replace(full,historical_sha256="c"*64))
    test("deadline", deadline=time.perf_counter()-1)
    test("missing_licensed", replace(full,licensed=tuple(i for i in full.licensed
                                                        if i != prior["report"]["vertices"][0])))
    return dict(runtime=installation["source_sha256"], scope=ref["scope_sha256"], limit_mm=limit,
                profile_sha256=source["profile_sha256"], results=rows, business_calls=0, writes=0)


if __name__ == "__main__":
    result = replay(Path(sys.argv[1]), float(sys.argv[2]))
    with Path(sys.argv[3]).open("x",encoding="ascii") as out:
        json.dump(result, out, indent=2, allow_nan=False)
    print(json.dumps({k:v["result"].get("reason",v["result"]["status"]) for k,v in result["results"].items()}))
