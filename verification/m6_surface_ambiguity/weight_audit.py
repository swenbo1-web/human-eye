"""Test extra weights after saving. No edits, resampling or retuning at this step."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from reserves import m, HERE, need, GridCheck, Chart, EXTRA, fingerprint
from carrier import fingerprint as file_hash


def check(root):
    lock = json.loads((root/"LOCK.json").read_bytes())
    need(lock["files"] == fingerprint())
    w = np.asarray(EXTRA, "f")
    records = json.loads((root/"WEIGHTS.json").read_bytes())
    prior = json.loads((root/"run"/"open.json").read_bytes())["objects"]
    need(set(records) == set(prior))
    result = []
    for k, before in prior.items():
        sc = m.make(lock["seed"], int(k.split()[-1]), 13)
        points = np.asarray(before["basis"])
        z = points[:, 2].astype("f")
        ch = Chart(points[:, :2]*1000., sc.chart.faces, sc.chart.free)
        need(before["faces"] == ch.faces.tolist())
        question = m.offer(ch, sc.family)["question"]
        gate = GridCheck(ch.xy, ch.faces, ch.free, sc.family)
        record = records[k]
        need(set(record) == set(before["keys"]))
        common = (np.asarray([b for _, b in record["Common"]])-z)*1000.
        for key, layer in record.items():
            tip = np.asarray(before["keys"][key]["stored"], "f")
            need([t for t, _ in layer] == w.tolist())
            actual = np.asarray([b for _, b in layer])
            need(np.array_equal(z+w[:, None]*(tip-z), actual))
            need(np.array_equal(z, actual[-1]))
            seq = (actual-z)*1000.
            if key == "Common":
                group = "common"
                sel = np.ones(len(sc.family), bool)
                base = np.zeros_like(common)
            else:
                topic, group = key.split("-")
                sel = m.OPTIONS[:, m.QUESTIONS.index(question)] == (1 if topic == "plus" else -1)
                base = common
            bad = m.failures(gate, seq, sel, base)
            result.append(dict(label=k, key=key, group=group, flags=bad))
    summary = {}
    for group in ("common", "line", "reserve"):
        subset = [v["flags"] for v in result if v["group"] == group]
        summary[group] = dict(keys=len(subset), failed=sum(any(row) for row in subset),
                              positions=sum(bool(x) for row in subset for x in row),
                              observations=len(subset)*len(w),
                              flags=dict(Counter(y for seq in subset for x in seq for y in x)))
    return dict(weights=w.tolist(), summary=summary, detail=result)


def run(root, binary, verify=False):
    path = root/"run"/"controlled.blend"
    original = file_hash(path)
    primary = json.loads((root/"run"/"RUN.json").read_bytes())
    need(original == primary["files"]["open"][0])
    if not verify:
        m.write(root/"EXTRA.json", EXTRA)
        args = [str(binary), "--background", "--factory-startup", "--disable-autoexec",
                "-t", "2", str(path), "--python-exit-code", "17", "-P", str(HERE/"weights_blender.py"),
                "--", str(root)]
        env = dict(os.environ, BLENDER_USER_CONFIG=str(root/"config"),
                   BLENDER_USER_SCRIPTS=str(root/"scripts"), TEMP=str(root), TMP=str(root))
        t = time.perf_counter()
        with (root/"weight.log").open("xb") as f, sp.Popen(
                args, cwd=root, env=env, stdin=sp.DEVNULL, stdout=f, stderr=sp.STDOUT,
                creationflags=getattr(sp, "CREATE_NO_WINDOW", 0)) as p:
            try:
                code = p.wait(timeout=120)
            except sp.TimeoutExpired:
                p.terminate()
                p.wait()
                raise
            need(code == 0)
        m.write(root/"EXTRA_CLOSE.json", dict(pid=p.pid, code=code, seconds=time.perf_counter()-t,
                sha256=original, readback_sha256=file_hash(root/"WEIGHTS.json")))
    need(original == file_hash(path))
    result = check(root)
    if verify:
        need(result == json.loads((root/"OTHER_WEIGHTS.json").read_bytes()))
    else:
        m.write(root/"OTHER_WEIGHTS.json", result)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dir", type=Path)
    p.add_argument("binary", type=Path)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    run(args.dir.resolve(), args.binary.resolve(), args.verify)
