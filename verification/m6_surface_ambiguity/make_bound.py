"""Generate dual witnesses from a private synthetic host_lab case. No real asset input."""
from pathlib import Path
from fractions import Fraction as F
from hashlib import sha256
import json
import sys

import highspy as hp
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from certificate import Problem, S, check
from host_audit import inspect_slot, load, pair_delta


def controlled_input(root):
    _, data = inspect_slot(root/"slots"/"toward", load(root/"plans"/"LOCK.json")["jobs"],
                           load(root/"RUN.json"), "toward")
    current, old, _, _, study = data
    active = study["report"]["vertices"]
    used = study["report"]["affected_faces"]
    assert study["candidate"]["numerator"] == 38 and study["candidate"]["denominator"] == 64
    faces, xy = current.faces, current.world[:, :2]*1000
    z, q = current.world[:, 2]*1000, pair_delta(current, old)
    assert np.array_equal(q, old.world[:, 2]*1000-z)
    outer = np.flatnonzero(np.isin(faces, np.unique(faces[used])).sum(axis=1) >= 2)
    subset = used+sorted(set(outer)-set(used))
    vi, idx = np.unique(faces[subset], return_inverse=True)
    return dict(xyzr=np.column_stack((xy, z, q))[vi].tolist(), faces=idx.reshape(-1, 3).tolist(),
                source_vertices=vi.tolist(), source_faces=list(map(int, subset)), footprint_count=len(used),
                free=np.searchsorted(vi, active).tolist())


def search(p, upper, rhs):
    lp = hp.Highs()
    lp.setOptionValue("output_flag", False)
    lp.setOptionValue("threads", 1)
    lp.setOptionValue("solver", "simplex")
    cols = p.indices
    limit = [float(upper[i]) for i in cols]
    lp.addCols(len(cols), np.zeros(len(cols)), np.zeros(len(cols)), limit, 0, [], [], [])
    matrix = np.array([[float(row.get(i, 0.)) for i in cols] for row in p.rows])
    row, col = np.nonzero(matrix)
    starts = np.r_[0, np.cumsum(np.bincount(row, minlength=len(p.rows)))]
    lp.addRows(len(rhs), np.full(len(rhs), -hp.kHighsInf),
               [float(v) for v in rhs], len(col), starts, col, matrix[row, col])
    witnesses = []
    for k in range(len(cols)):
        lp.changeColCost(k, -1.)
        lp.run()
        if lp.getModelStatus() != hp.HighsModelStatus.kOptimal:
            raise ArithmeticError("dual search")
        values = lp.getSolution().row_dual
        witnesses.append([[i, round(-v*S)] for i, v in enumerate(values) if round(-v*S) > 0])
        lp.changeColCost(k, 0.)
    return witnesses


def generate(root):
    data = controlled_input(root)
    digest = sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    doc = dict(input=data, sha256=digest, bounds={})
    for tol in ("0", "1/2000"):
        p = Problem(data, F(tol))
        hi = p.initial
        passes = doc["bounds"][tol] = []
        for _ in range(4):
            rhs = p.right_sides(hi)
            rows = search(p, hi, rhs)
            passes.append(rows)
            hi = p.upper(hi, rhs, rows)
    return doc


if __name__ == "__main__":
    data = generate(Path(sys.argv[1]))
    print(json.dumps(check(data), indent=2))
    with Path(sys.argv[2]).open("x", encoding="utf8") as stream:
        json.dump(data, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")
