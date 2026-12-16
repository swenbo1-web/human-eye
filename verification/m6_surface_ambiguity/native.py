"""Native floating storage experiment on synthetic identity-transform graphs."""
from pathlib import Path
from fractions import Fraction as F
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from storage import Grid
from independent import rational_triangle
from path_bound import rational_path

STEP = 2.**-26  # metres, spacing of binary32 coordinates in [1/8,1/4)
HEIGHT = .1875
CEIL = 13719
FLOOR = math.ceil(.99*CEIL)
EDGES = [(0, 1), (1, 2), (0, 2), (2, 3), (0, 3)]
FACES = [[0, 1, 2], [0, 2, 3]]
COUNTS = dict(coprime=[32771, 30011, -17117, -19101],
              compatible=[32768, 28672, -16384, -20480])


def synthetic():
    jobs, truths = {}, {}
    for ix, (name, r) in enumerate(COUNTS.items()):
        chart = [[x+ix*.021, y, HEIGHT] for x, y in [(0., 0.), (.012, 0.), (.012, .01), (0., .01)]]
        jobs[name] = dict(base=chart, faces=FACES, keys={})
        keys = jobs[name]["keys"]
        keys["per_vertex"] = [HEIGHT + STEP*CEIL*x/r[0] for x in r]
        truths[name] = {}
        for label, s, weights in [("integer", 1, ()), ("knots", 4, ()),
                                  ("rounded", 1, (F(1, 4), F(1, 2), F(3, 4)))]:
            domain = Grid(r, EDGES, [CEIL]*4, stride=s, knots=weights)
            strict = domain.greatest(F(0))
            threshold, m = domain.minimum([FLOOR, 0, 0, 0])
            truths[name][label] = dict(strict_anchor=strict[0], min_units=str(threshold),
                                       min_mm=float(threshold)*STEP*1000)
            keys[label] = [HEIGHT+STEP*(i if x > 0 else -i) for x, i in zip(r, m)]
    return jobs, truths


def check(path):
    original = (path/"make.json").read_bytes()
    cold = (path/"open.json").read_bytes()
    if cold != original:
        raise ValueError("cold read differs")
    records = json.loads(cold)
    plan, truth = synthetic()
    rows = {}
    for name, r in COUNTS.items():
        obj = records["objects"][name]
        basis = np.array(obj["basis"])
        assert obj["faces"] == FACES and np.array_equal(
            np.array(plan[name]["base"], dtype=np.float32), basis)
        assert all(.125 <= HEIGHT+STEP*n < .25 for n in r)
        detail = rows[name] = {}
        for key, entry in obj["keys"].items():
            actual = np.array(entry["stored"])
            assert np.array_equal(actual, np.array(plan[name]["keys"][key], dtype=np.float32))
            ok, pairs = rational_path(basis[:, :2], np.array(FACES), basis[:, 2], actual)
            assert ok and pairs == 1
            samples = []
            for j, (weight, coords) in enumerate(entry["evaluated"]):
                d = [(v-HEIGHT)/STEP for v in coords]
                assert all(x.is_integer() for x in d)
                assert all(0 <= abs(k) <= min(abs(v), CEIL) and k*v >= 0 for v, k in zip(r, d))
                if weight == 0.:
                    assert not any(d)
                if weight == 1.:
                    assert coords == entry["stored"] and FLOOR <= d[0] <= CEIL
                if key == "knots" and j <= 4:
                    assert np.array_equal(d, (actual-HEIGHT)/STEP*weight)
                harm = max(rational_triangle([r[i] for i in face], [d[i] for i in face])[1]
                           for face in FACES)
                samples.append(dict(weight=weight, units=str(harm), harm_mm=float(harm)*STEP*1000,
                                    counts=[int(x) for x in d]))
            final = samples[4]
            if key in ("integer", "knots"):
                assert F(final["units"]) == F(truth[name][key]["min_units"])
            if key == "rounded":
                assert max(F(q["units"]) for q in samples[:5]) == F(truth[name][key]["min_units"])
            for q in samples[:5]:
                assert q["counts"] == [round(k*q["weight"]) for k in final["counts"]]
            detail[key] = dict(final_mm=final["harm_mm"], at_quarters_mm=max(
                s["harm_mm"] for s in samples[:5]), other_two_mm=max(s["harm_mm"] for s in samples[5:7]),
                anchor_mm=STEP*1000*final["counts"][0], eight_deg_pairs=pairs, samples=samples)
    return dict(blender=records["version"], cold_equal=True, steps_m=STEP,
                peak_units=CEIL, floor_units=FLOOR, theory=truth, readback=rows)


def run(blender, directory):
    root = Path(directory).resolve()
    root.mkdir(parents=True, exist_ok=False)
    (root/"build.json").write_text(json.dumps(synthetic()[0], sort_keys=True), encoding="utf8")
    filename = root/"controlled.blend"
    previous = None
    for mode in ("make", "open"):
        command = [str(blender), "--factory-startup", "--background", "--disable-autoexec", "-t", "2"]
        if mode == "open":
            command.append(str(filename))
        command += ["--python-exit-code", "17", "-P", str(HERE/"native_blender.py"),
                    "--", str(root), mode]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # Route factory scripts, scratch files and configuration to the test directory.
        local = dict(os.environ, BLENDER_USER_CONFIG=str(root/"config"),
                     BLENDER_USER_SCRIPTS=str(root/"scripts"), TEMP=str(root), TMP=str(root))
        with (root/(mode+".log")).open("xb") as stream:
            subprocess.run(command, check=True, timeout=90, cwd=root, env=local, shell=False,
                           stdout=stream, stderr=subprocess.STDOUT, creationflags=flags)
        stamp = hashlib.sha256(filename.read_bytes()).hexdigest()
        if previous is not None and stamp != previous:
            raise ValueError("saved file changed on readback")
        previous = stamp
    report = check(root)
    (root/"evidence.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("blender", type=Path)
    parser.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.blender.resolve(), args.new_directory), indent=2))
