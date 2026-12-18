"""Trusted owner-only indexing. No photo or evidence handle is reused between processes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import (BOX, HOST, need, pin, verify, read, loaded, save, ensure_isolated, hashed, encoded)


def declare(folder, tag, current, old, sc):
    folder.mkdir()
    two = dict(current=loaded(current), historical=loaded(old))
    need(two["current"]["closed"] == two["historical"]["closed"])
    objects = {k:v["current"] for k,v in two.items()}
    pair = save(folder/"PAIR.json",dict(cases={"registered":dict(sources=objects)}))
    info = save(folder/"INPUT.json",dict(case=tag,pair=pair,sources=objects,
                                      files={k:v["files"] for k,v in two.items()}))
    reg = save(folder/"REGISTRATION.json",dict(schema="m4.reference_registration.v1",case=tag,
          input=info,capture={k:v["capture"] for k,v in two.items()},closed=two["current"]["closed"]))
    cur = objects["current"]
    limits = dict(pair_sha256=pair["sha256"],current_sha256=cur["source"]["sha256"],
                  historical_sha256=objects["historical"]["source"]["sha256"],region=BOX,
                  licensed=sc["licensed"],held=sc["held"],radius_mm=15.,peak_mm=.6,total_mm=16.,
                  repeat_mm=.021,extent="inside_box")
    intent = dict(provenance=pair["sha256"],semantic_target=cur["object_name"],
                 correspondence="same_index_from_owned_copy")
    return dict(registration=reg, scope=limits, scope_sha256=hashed(encoded(limits)), intent=intent)


def setup(site, seal):
    src, folder = site/"sources", site/"plans"
    path = src/"BUILD_PLAN.json"
    need(pin(path)["sha256"] == seal)
    build, sc = read(path), read(src/"SCOPE.json")
    conf = loaded(build["deployment"])
    sys.path.insert(0, conf["kit"])
    from commission_current import commission
    folder.mkdir()
    current, pairs, jobs = {}, {}, {}
    closed = pin(src/"CLOSED.json")
    need(loaded(closed)["binary"] == conf["blender"])
    for k in build["shapes"]:
        source = read(src/k/"SOURCE.json")
        owner = commission(folder/("reg_"+k), source, capture=pin(src/k/"CAPTURE.json"),
                           closed=closed, installation=conf["installation"])
        current[k] = loaded(owner)["registration"]
    for target in build["shapes"]:
        if target in ("current","behind","front"):
            continue
        now = target.split("_")[0] if "_" in target else "current"
        pairs[target] = save(folder/(target+".json"),
                              declare(folder/("pair_"+target), target, current[now], current[target], sc))
    for target in ("base","front_base","behind_base"):
        if target not in pairs:
            continue
        now = target.split("_")[0] if "_" in target else "current"
        job = dict(name="toward", current=current[now], reference=loaded(pairs[target]),
                   blender=conf["blender"], region=BOX, profile=True, mode="assisted_horizontal",
                   selection="center", **{k:conf[k] for k in ("kit","kit_sha256","installation")})
        jobs[target] = save(folder/("job_"+target+".json"), job)
    save(folder/"INDEX.json",dict(order=list(jobs), current=current, pairs=pairs, jobs=jobs,
                              scope=pin(src/"SCOPE.json"), runner=pin(HOST/"live.py")))


if __name__ == "__main__":
    ensure_isolated()
    setup(Path(sys.argv[1]).resolve(strict=True), sys.argv[2])
