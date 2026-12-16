"""Use the same generated subjects with a separate installation and session-local operator choices."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from plans import checked, pin, store, need

SELECTIONS = {"current": ("current", [1, 1]), "toward": ("toward", [1, 1]),
              "away": ("away", [1, 1]), "skip": ("toward", "skip"),
              "offset": ("current", [0, 2])}


def seal(lock, key, deployment, directory):
    source = pin(lock)
    need(source["sha256"] == key, "invalid_source")
    original = json.loads(checked(source))
    config = json.loads(deployment.read_bytes())
    checked(config["installation"])
    directory.mkdir(exist_ok=False)
    jobs = {}
    for name, (case, choice) in SELECTIONS.items():
        job = json.loads(checked(original["jobs"][case]))
        job.update(mode="assisted_horizontal", selection=choice,
                   **{k: config[k] for k in ("kit", "kit_sha256", "installation")})
        jobs[name] = store(directory/(name+".json"), job)
    index = dict(order=list(SELECTIONS), jobs=jobs, commit=config["commit"], parent=source,
                 driver=pin(HERE/"live_numbers.py"), construction=pin(Path(__file__).resolve()),
                 package=config["package"])
    print(json.dumps(store(directory/"LOCK.json", index)))


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 5,
         "python -IB assisted_plans.py ORIGINAL_LOCK SHA256 JOINT_DEPLOYMENT NEW_PLANS_DIRECTORY")
    seal(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
