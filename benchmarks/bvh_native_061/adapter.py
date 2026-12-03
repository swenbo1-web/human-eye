"""Research adapter for one bounded SAH split; Python retains the budget and recursion."""
from ctypes import CDLL, POINTER, c_int32, c_int64, c_void_p
from pathlib import Path

import numpy as np


class PrepaidRoot:
    def __init__(self, budget, amount):
        self.budget = budget
        self.amount = amount

    def consume(self, amount, stage):
        if self.amount is None:
            self.budget.consume(amount, stage)
        elif self.amount == amount and stage == 'surface_bvh_build':
            self.amount = None
        else:
            raise ValueError('unexpected prepaid root work')

    def checkpoint(self, stage):
        self.budget.checkpoint(stage)


class NativeSplit:
    def __init__(self, dll):
        from human_eye_plugin import surface_geometry
        self.geometry = surface_geometry
        self.original = surface_geometry._bvh_from_flat_bounds
        self.library = CDLL(str(Path(dll).resolve(strict=True)))
        self.split = self.library.sah_split
        self.split.argtypes = [c_void_p, c_int32, POINTER(c_int32), c_int32, POINTER(c_int32), POINTER(c_int64)]
        self.split.restype = c_int32
        self.splits = self.wide = 0

    def build(self, flat_bounds, budget, ids=None, *, leaf_size=4):
        g = self.geometry
        n = len(flat_bounds)
        if ids is not None or n <= max(leaf_size,g._SAH_MIN_N) or n >= 512 or leaf_size < 1:
            return self.original(flat_bounds,budget,ids,leaf_size=leaf_size)
        budget.consume(n+1,'surface_bvh_build')
        indices = list(range(n))
        try:
            rows = np.asarray(flat_bounds, dtype=np.int64, order='C')
        except OverflowError:
            self.wide += 1
            return self.original(flat_bounds,PrepaidRoot(budget,n+1),leaf_size=leaf_size)
        if rows.shape != (n,9):
            raise ValueError('incorrect packed bounds')
        data = rows.ctypes.data
        def visit(items, depth):
            size = len(items)
            if size <= max(leaf_size,g._SAH_MIN_N) or depth >= g._SAH_MAX_DEPTH:
                return g._build_sah_bvh(flat_bounds,budget,items,leaf_size,depth)
            if depth:
                budget.consume(size+1,'surface_bvh_build')
            source = (c_int32*size)(*items)
            order = (c_int32*size)()
            bounds = (c_int64*6)()
            mid = self.split(data,n,source,size,order,bounds)
            if mid == -2:
                self.wide += 1
                return g._build_sah_bvh(flat_bounds,PrepaidRoot(budget,size+1),items,leaf_size,depth)
            if not 0 < mid < size:
                raise ValueError('malformed native partition')
            self.splits += 1
            return (tuple(bounds[:3]), tuple(bounds[3:]), size, None,
                    visit(order[:mid],depth+1), visit(order[mid:],depth+1))
        return visit(indices,0)
