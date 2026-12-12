"""Extra module controls for closed boundaries, non-square atlases, empty masks, and chunk cancellation."""
from bisect import bisect_left, bisect_right
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
from time import perf_counter_ns
import json
import sys
import types

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102")
pkg = types.ModuleType("human_eye_plugin")
pkg.__path__ = [str(HERE.parents[1] / "human_eye_plugin")]
sys.modules[pkg.__name__] = pkg
from human_eye_plugin import local_refine_colour_footprint as footprint


def check(size):
    start = perf_counter_ns()
    w,h = size
    n = 16385
    rng = np.random.default_rng(102)
    grid = np.arange(n*3).reshape((n,3))
    uv = rng.integers((0,0),(w+1,h+1),size=(n*3,2)).astype(float)
    cells = sorted(set([(0,0),(w-1,0),(w-1,h-1),(0,h-1),(w//2,h//2)]))
    guard = np.array([w,h])*float(footprint._UV_GUARD)
    uv[grid[[0,8192,16384]]] = np.array([[[0,0]],[[w,h]],[[w//2+1,h//2+1]+guard]])
    rows = range(n)
    checks = []
    expected = np.empty((n,len(cells)),dtype=bool)
    for i,cell in enumerate(cells):
        expected[:,i] = ((uv[grid].min(1) <= cell+guard+1) & (uv[grid].max(1) >= cell-guard)).all(1)
    results = {}
    for mask in ([],cells[:1],cells[-1:],cells[2:3],cells):
        envelope = (np.min(mask,axis=0),np.max(mask,axis=0)+1) if mask else ((0,0),(0,0))
        out = []
        indices = {y:np.array(sorted(x for x,v in mask if v==y),dtype=np.uint16) for _,y in mask}
        for i,lo,hi in footprint._bounds(rows, uv, grid, guard, lambda: checks.append(True), envelope):
            x0,y0=[ceil(v)-1 for v in lo]
            x1,y1=[floor(v) for v in hi]
            for y,xx in sorted(indices.items()):
                if y0<=y<=y1:
                    out.extend((i,y,int(x)) for x in xx[bisect_left(xx,x0):bisect_right(xx,x1)])
        reference = sorted((int(i),y,x) for x,y in mask for i in np.where(expected[:,cells.index((x,y))])[0])
        assert reference==out
        results[str(mask)] = {"pairs":len(out),"ordered_sha256":sha256(str(out).encode()).hexdigest()}
    assert len(checks)==15
    def cancel():
        if len(checks) == 16:
            raise TimeoutError
        checks.append(True)
    try:
        list(footprint._bounds(rows,uv,grid,guard,cancel,envelope))
        raise AssertionError
    except TimeoutError:
        pass
    return {"size":size,"triangles":n,"closed":results,"cancelled_second_chunk":True,"wall_ns":perf_counter_ns()-start}


if __name__=="__main__":
    samples=[check(s) for s in ((4096,4096),(127,2048),(19,37))]
    out=ROOT/"intake"
    out.mkdir(exist_ok=True)
    with (out/"INDEX.json").open("x") as fh:
        json.dump({"tests":samples,"source":sha256(Path(footprint.__file__).read_bytes()).hexdigest()},fh,indent=2)
    print("closed cell order and cooperative cancellation checked", len(samples))
