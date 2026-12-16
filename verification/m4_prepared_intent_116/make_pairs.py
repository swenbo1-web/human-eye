"""Build new owned registrations and separate immutable neutral copies.

The operator explicitly associates the designated original before measurement.
No per-trial change parameters or signs enter the application or owner API.
"""
from copy import deepcopy
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_grounded_choice_116"))
import factory
from factory import capture, prepare, put, pin, check, need


def open_pin(value):
    return json.loads(check(value))


def designate(root, vault, name, original):
    src = {k:open_pin(vault[v]["source"]) for k, v in (("current", name), ("historical", original))}
    records = {k:vault[v] for k, v in (("current", name), ("historical", original))}
    closed = records["current"]["closed"]
    need(closed == records["historical"]["closed"], "capture_generation")
    pair = put(root/"PAIR.json", dict(cases=dict(registered=dict(sources=src))))
    files = {k:dict(native=s["native"], source=s["source"],
                    views={role:v["file"] for role,v in s["views"].items()}) for k,s in src.items()}
    info = put(root/"INPUT.json", dict(case=name, pair=pair, sources=src, files=files))
    registration = put(root/"REGISTRATION.json", dict(schema="m4.reference_registration.v1",
                      case=name, input=info, capture={k:v["capture"] for k,v in records.items()},
                      closed=closed))
    return dict(registration=registration, provenance=pair["sha256"],
                semantic_target=src["current"]["object_name"])


def draw(tags, development):
    if not development:
        return factory.draws(tags+["saddle", "waves", "dome"], random.SystemRandom())
    def dent(x, y, sign):
        v = dict(carrier="dome", meshing=917116, sign=sign)
        if sign:
            v.update(site=dict(xy_mm=[x, y], angle_rad=.4, sigma_mm=[6., 8.]))
        return v
    return dict(P01=dent(-9., 10., 1), P02=dent(0., 0., 0), P03=dent(12., -8., -1))


def generate(root, scans, binary, install, development):
    root.mkdir()
    helpers = root/"registration"
    tags, deps = factory.sources(helpers, scans)
    config = put(root/"LOCATIONS.json", dict(scans=str(scans), helpers=str(helpers)))
    trial = draw(tags, development)
    sources = deepcopy(trial)
    # A separately saved and recaptured neutral for each source. A current
    # unchanged control can never become a designated file for another item.
    originals = {}
    for item in trial.values():
        family = item["carrier"]
        if family not in originals:
            key = "R%02d" % (len(originals)+1)
            originals[family] = key
            sources[key] = dict(carrier=family, meshing=item["meshing"], sign=0)
    owner = put(root/"OWNER_MAP.json", {k:originals[v["carrier"]] for k,v in trial.items()})
    prepare(root/"inputs", binary, install, cases=sources, generator=Path(__file__).resolve(),
            supporting=[config, *deps, pin(factory.__file__), owner])
    vault = open_pin(pin(root/"inputs/CASES.json"))
    ready = put(root/"CURRENT.json", {name:vault[name] for name in trial})
    records = {}
    for k, ref in open_pin(owner).items():
        location = root/"pairs"/k
        location.mkdir(parents=True)
        records[k] = designate(location, vault, k, ref)
    assigned = put(root/"DESIGNATIONS.json", records)
    if development:
        other = root/"pairs"/"different"
        other.mkdir()
        put(root/"DIFFERENT.json", designate(other, vault, "P02", "P03"))
    print(json.dumps(dict(current=ready, pairs=assigned)))


if __name__ == "__main__":
    if "--" in sys.argv:
        folder, key = sys.argv[sys.argv.index("--")+1:]
        home = Path(folder)
        cfg = pin(home/"GENERATION.json")
        need(cfg["sha256"] == key, "wrong_generation")
        plan = open_pin(cfg)
        factory.ARGS = open_pin(plan["dependencies"][0])
        sys.path.insert(0, factory.ARGS["helpers"])
        capture(home, key, generator=Path(__file__).resolve(), build_mesh=factory.shape_mesh)
    else:
        need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==6 and
             sys.argv[-1] in ("development","study"), "arguments")
        generate(*(Path(p).resolve() for p in sys.argv[1:5]), development=sys.argv[-1]=="development")
