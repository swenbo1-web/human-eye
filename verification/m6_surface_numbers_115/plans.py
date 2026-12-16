"""Create fixed owner plans for fresh 115 fixtures only, never from an agent request."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_reference_surface_114"))
from paired_plan import internal_case, pin, store, checked, need

BOX = [144, 144, 496, 496]
NARROW = [270, 269, 370, 371]
EMPTY = [0, 0, 24, 24]
# name -> (observed graph, designated target or None)
CASES = dict(current=("current", None), toward=("current", "target"),
             away=("current", "deeper"), default=("current", "target"),
             single=("current", "target"), mild=("mild", "target"),
             same=("target", "target"), strict=("current", "target"),
             material=("current", "target"), stale=("current", "target"),
             tiny_limit=("current", "target"), empty=("current", "target"),
             front=("front", "rear_target"), rear=("clear", "rear_target"),
             old_front=("clear", "hidden_target"), v1=("current", None))


def seal(sources, deployment, root):
    config = json.loads(deployment.read_bytes())
    installation = config["installation"]
    checked(installation)
    root.mkdir(exist_ok=False)
    inputs = root / "sources"
    inputs.mkdir()
    sys.path.insert(0, config["kit"])
    from commission_current import commission
    closed = pin(sources / "CLOSED.json")
    binary = json.loads(checked(closed))["binary"]
    checked(binary)
    index = {}
    for name in sorted({part for tup in CASES.values() for part in tup if part}):
        folder = sources / name
        source = json.loads((folder / "SOURCE.json").read_bytes())
        owner = commission(inputs / name, source, capture=pin(folder / "CAPTURE.json"), closed=closed,
                           installation=installation, focus_policy="horizontal_center")
        index[name] = json.loads(checked(owner))["registration"]
    jobs = {}
    refs = {}
    for name, (now, old) in CASES.items():
        region = EMPTY if name == "empty" else NARROW if name in ("strict", "material") else BOX
        pair = None
        if old is not None:
            if (now, old) not in refs:
                refs[now, old] = internal_case(root / ("pair_"+name), name, index[now], index[old])
            pair = dict(refs[now, old])
            scope = dict(pair["scope"], region=region,
                         extent="registered_material" if name == "material" else "inside_box")
            if name == "tiny_limit":
                scope["peak_mm"] = .0001
            pair["scope"] = scope
            encoded = json.dumps(scope, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
            pair["scope_sha256"] = "0"*64 if name == "stale" else sha256(encoded).hexdigest()
        job = dict(current=index[now], reference=pair, blender=binary, region=region,
                   profile=name != "single", numbers=name != "default",
                   mode=None if name == "v1" else "horizontal_center",
                   **{k:config[k] for k in ("kit", "kit_sha256", "installation")})
        jobs[name] = store(root / (name+".json"), job)
    lock = store(root / "LOCK.json", dict(order=list(CASES), jobs=jobs, commit=config["commit"],
                 generation=pin(HERE / "generate.py"), driver=pin(HERE / "live_numbers.py"),
                 construction=pin(Path(__file__).resolve()), package=config["package"]))
    print(json.dumps(lock))


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 4,
         "python -IB plans.py SOURCES_DIRECTORY DEPLOYMENT_JSON NEW_PLANS_DIRECTORY")
    seal(*(Path(arg).resolve() for arg in sys.argv[1:]))
