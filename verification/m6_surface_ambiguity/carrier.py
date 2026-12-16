"""New synthetic carrier in a blank factory session. No user scene or ticket.

A spatial patch is reconstructed from the pinned numerical study. No previously
saved scene is edited. It can be verified separately against the full chart.
"""
from pathlib import Path
from hashlib import sha256
import json
import os
import subprocess as sp
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from matched import basis, original, propose, triangle_quality
from regularity import normal_change, with_normal_guard
from ring import refine
from representation import metric
from certificate import INPUT_SHA256
from surface import Chart

NAME = "M6 synthetic patch"
KEY = "Depth study"
LIMITS = dict(peak=.53891, total=15.933, degrees=4.029, turn=7.026)


def proposal():
    base, _ = original()
    data, cuts, parents, route = refine(base, min_angle_deg=15., steps=32)
    domain = basis(data, **LIMITS)
    guarded = with_normal_guard(domain, divisions=20, reserve=.00002)
    lift = propose(guarded)
    evidence = dict(route=route, min_shape=triangle_quality(data), upper=LIMITS,
                    unrounded=metric(data, lift), normal=normal_change(data, lift))
    return data, cuts, parents, lift, evidence


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as fp:
        json.dump(value, fp, separators=(",", ":"), allow_nan=False, sort_keys=True)
        fp.write("\n")


def create(binary, root, manifest):
    root.mkdir(parents=True, exist_ok=False)
    write(root/"build.json", manifest)
    files = {}
    runs = []
    scene = root/"controlled.blend"
    commands = ("make", "open")
    for mode in commands:
        args = [str(binary), "--background", "--factory-startup", "--disable-autoexec", "-t", "2"]
        if mode == "open":
            args.append(str(scene))
        args.extend(["--python-exit-code", "17", "-P", str(HERE/"native_blender.py"),
                     "--", str(root), mode])
        local = dict(os.environ, BLENDER_USER_CONFIG=str(root/"config"),
                     BLENDER_USER_SCRIPTS=str(root/"scripts"), TEMP=str(root), TMP=str(root))
        with (root/(mode+".log")).open("xb") as log:
            started = time.perf_counter()
            with sp.Popen(args, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT, shell=False,
                          env=local, cwd=root, creationflags=getattr(sp, "CREATE_NO_WINDOW", 0)) as proc:
                try:
                    result = proc.wait(timeout=90)
                except sp.TimeoutExpired:
                    proc.terminate()
                    proc.wait()
                    raise
                runs.append(dict(mode=mode, pid=proc.pid, status=result, seconds=time.perf_counter()-started))
            if result:
                raise RuntimeError("isolated Blender failed "+mode)
        files[mode] = fingerprint(scene), fingerprint(root/(mode+".json"))
    if files["make"] != files["open"]:
        raise ValueError("cold data mismatch")
    write(root/"RUN.json", dict(files=files, runs=runs))


def score(data, base, raw, cuts, parents, evidence, root):
    before, original = base
    x, f, active, count = data
    entry = raw["objects"][NAME]
    stored = entry["keys"][KEY]
    xy0 = np.asarray(entry["basis"], float)*1000.
    actual = np.column_stack((xy0, x[:, 2]+x[:, 3]-xy0[:, 2])), f, active, count
    drift = np.linalg.norm(xy0-x[:, :3], axis=1)
    if entry["faces"] != f.tolist() or drift[:len(original)].any() or drift.max() >= .000001:
        raise ArithmeticError("source drift")
    if not np.all(actual[0][len(original):, 3] > 0):
        raise ArithmeticError("new fixed point became nonpositive")
    values, capture = [], []
    for weight, coords in stored["evaluated"]:
        z = np.asarray(coords, float)*1000.
        b = z-xy0[:, 2]
        if (weight == 0 and b.any()) or (weight == 1 and coords != stored["stored"]):
            raise ArithmeticError("unexpected stored vs evaluated state")
        stats = metric(actual, b, verify=(weight == 1))
        change = normal_change(actual, b)
        if (stats["harm_mm"] or stats["outside_mm"] or stats["fixed_moves"]
                or stats["added_deg"] > 4.0292 or stats["rotation_deg"] > 7.0269
                or stats["peak_mm"] > .538918 or stats["total_mm"]+drift.sum() > 15.93323
                or change["regressed_mm2"] or change["final_shape"]["min_angle_deg"] < 15.):
            raise ArithmeticError(("encoded limits exceeded", weight, stats, change))
        values.append(dict(key=weight, stats=stats, normal=change))
        capture.append([weight, coords])
    baseline = metric(before, original)
    endpoint = values[4]["stats"]
    if (not endpoint["verified"] or any(endpoint[k] > baseline[k]
                                         for k in ("rms_mm", "mae_mm", "excess_mm2"))):
        raise ArithmeticError("no matched improvement")
    # A portable subset sufficient for exact reinspection. No source path or private token.
    certificate = dict(input_sha256=INPUT_SHA256, version=raw["version"], basis_m=entry["basis"],
                       z_m=capture, faces=entry["faces"], count=count, parents=parents,
                       cuts=[[i, j, n, t] for (i, j), (n, t) in cuts.items()],
                       file_sha256=fingerprint(root/"controlled.blend"),
                       snapshot_sha256=fingerprint(root/"open.json"))
    write(root/"CAPTURE.json", certificate)
    out = dict(algorithm=evidence, blender=raw["version"], source=baseline,
               baseline_normal=normal_change(before, original), base_shape=triangle_quality(before),
               max_added_rest_drift_mm=float(drift.max()), sum_added_rest_drift_mm=float(drift.sum()),
               samples=values, sha256=fingerprint(root/"CAPTURE.json"))
    write(root/"VERIFIED.json", out)
    return out


def encode(base, wanted):
    """One experiment with relative keys. Demand a verified fixed point.

    The first controlled file used the requested float directly. In that file
    four coordinates differed from actual full-weight evaluation. Do not assume
    this formula applies to a different Blender, transform or key configuration.
    """
    a, b = [np.asarray(v, dtype=np.float32) for v in (base, wanted)]
    display = a+(b-a)
    if not np.isfinite(display).all() or not np.array_equal(a+(display-a), display):
        raise ArithmeticError("could not certify a binary32 fixed point")
    return display.astype(float)


def run(binary, root):
    data, cuts, parents, lift, evidence = proposal()
    x, f, _, _ = data
    wanted = (x[:, 2]+lift)/1000.
    actual = encode(x[:, 2]/1000., wanted)
    evidence["reencoded"] = int(np.count_nonzero(actual != wanted.astype("f")))
    model = {NAME: dict(base=(x[:, :3]/1000.).tolist(), faces=f.tolist(),
                        keys={KEY: actual.tolist()})}
    create(binary, root, model)
    report = score(data, original(), json.loads((root/"open.json").read_bytes()),
                   cuts, parents, evidence, root)
    print(json.dumps(report["samples"][4], indent=2))


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve())
