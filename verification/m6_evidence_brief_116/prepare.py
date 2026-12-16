"""Seal fresh owner-only 116 development cases before issuing a measurement."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_reference_surface_114"))
from paired_plan import internal_case, pin, store, checked, need

BOX = [144, 144, 496, 496]
NARROW = [288, 288, 352, 352]
COMMON = ("current", "target")
CASES = dict(default=COMMON, numbers=COMMON, current=("current", None),
             toward=COMMON, away=("current", "deeper"), neighbour=("edge", "target"),
             mild=("mild", "target"), same=("current", "current"),
             strict=COMMON, material=COMMON, tiny_limit=COMMON, stale_scope=COMMON,
             wrong_current=("mild", "target"), single=COMMON, skip=COMMON,
             front=("blocked", "back"), rear=("clear", "back"), old_front=("clear", "old_blocked"),
             v1=("current", None), fixed=COMMON)
JOINT = ("current", "toward", "away", "neighbour", "skip", "wrong_current", "offset")


def prepare(sources, deployment, root, version):
    need(version in ("v3", "v4"), "expected_assisted_policy")
    conf = json.loads(deployment.read_bytes())
    checked(conf["installation"])
    sys.path.insert(0, conf["kit"])
    from commission_current import commission
    closed = pin(sources / "CLOSED.json")
    binary = json.loads(checked(closed))["binary"]
    checked(binary)
    root.mkdir()
    current, pairs, jobs = {}, {}, {}
    cases = CASES if version == "v3" else {k: CASES.get(k, COMMON) for k in JOINT}
    for name in sorted({part for pair in cases.values() for part in pair if part}):
        folder = sources / name
        source = json.loads((folder / "SOURCE.json").read_bytes())
        owner = commission(root / ("source_"+name), source, capture=pin(folder / "CAPTURE.json"),
                           closed=closed, installation=conf["installation"])
        current[name] = json.loads(checked(owner))["registration"]
    for name, (now, past) in cases.items():
        box = NARROW if name in ("strict", "material") else BOX
        pair = None
        if past:
            key = COMMON if name == "wrong_current" else (now, past)
            if key not in pairs:
                a, b = key
                pairs[key] = internal_case(root / ("pair_"+name), name, current[a], current[b])
            pair = dict(pairs[key])
            scope = dict(pair["scope"], region=box,
                         extent="registered_material" if name == "material" else "inside_box")
            if name == "tiny_limit":
                scope["peak_mm"] = .0001
            pair["scope"] = scope
            raw = json.dumps(scope, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            pair["scope_sha256"] = "0"*64 if name == "stale_scope" else sha256(raw).hexdigest()
        mode = "assisted_horizontal" if version == "v3" else "assisted_grid"
        if name in ("single", "fixed"):
            mode = "horizontal_center"
        if name == "v1":
            mode = None
        job = dict(name=name, current=current[now], reference=pair, blender=binary, region=box,
                   profile=name != "single", mode=mode, selection="skip" if name == "skip" else
                   "offset" if name == "offset" else "center", **{k: conf[k] for k in
                   ("kit", "kit_sha256", "installation")})
        jobs[name] = store(root / (name+".json"), job)
    lock = store(root / "LOCK.json", dict(order=list(cases), jobs=jobs, deployment=pin(deployment),
                 generation=pin(HERE / "generate.py"), driver=pin(HERE / "live.py"),
                 preparation=pin(Path(__file__).resolve()), package=conf["package"]))
    print(json.dumps(lock))


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 5,
         "python -IB prepare.py SOURCES DEPLOYMENT NEW_PLANS v3|v4")
    prepare(*(Path(arg).resolve() for arg in sys.argv[1:4]), sys.argv[4])
