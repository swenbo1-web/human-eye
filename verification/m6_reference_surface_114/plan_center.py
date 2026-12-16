"""Make three pre-committed, separate cold sessions on the same analytic input."""
from pathlib import Path
import json
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paired_plan import BOX, internal_case, pin, store


def prepare(parent, index, deployment, binary):
    data = json.loads(index.read_bytes())
    product = json.loads(deployment.read_bytes())
    parent.mkdir(exist_ok=False)
    current = data["carrier"]
    plans = {}
    for key, target in (("none", None), ("toward", "higher"), ("away", "deeper")):
        pair = None
        if target:
            pair = internal_case(parent/(key+"_registration"), key, current, data[target])
        job = dict(profile=True, blender=pin(binary), current=current, region=BOX, reference=pair,
                   **{k: product[k] for k in ("kit", "kit_sha256", "installation")})
        plans[key] = store(parent/(key+".json"), job)
    files = {f: pin(HERE/f)["sha256"] for f in
             ["CENTRE_CONTROL.md", "live_center.py", "paired_plan.py", "plan_center.py"]}
    result = dict(plans=plans, created=time.time_ns(), runtime=product, controls=files)
    print(json.dumps(store(parent/"PLAN_LOCK.json", result)))


if __name__ == "__main__":
    prepare(*(Path(p).resolve() for p in sys.argv[1:]))
