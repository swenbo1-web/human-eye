"""Candidate-local and whole-segment policies over the same ten-direction proof."""
from collections import Counter
from dataclasses import dataclass
import time

import numpy as np
from projection import FixedProjection, SegmentProjection


@dataclass(frozen=True)
class Decision:
    separated: bool
    reason: str


class ProjectionPolicy:
    def __init__(self, mode, case, *, require_binary32):
        self.mode = mode
        self.case = case
        self.require_binary32 = require_binary32
        self.native_keys = tuple((int(p),tuple(sorted(map(int,case["source_ids"][face]))))
            for p,face in zip(case["polygon_ids"],case["faces"],strict=True))
        # Both archived geometric domains and analytical samples are exact-validity
        # checked by their own frozen binding before this policy is constructed.
        self.valid_triangles = np.ones(len(self.native_keys),dtype=bool)
        self.point = None
        self.root = None
        self.memo = {}
        self.counts = Counter()
        self.completed_point_tables = []
        self.point_setup_wall_s = 0.0
        self.root_setup_wall_s = 0.0

    def select(self, index, xyz):
        if self.point is not None:
            self.completed_point_tables.append({"version":self.current_index, **self.point.report()})
        self.current_index = index
        self.xyz = xyz
        self.point = None
        self.sample_matches = np.array_equal(xyz.view(np.uint64),self.case["vertices"][index+1].view(np.uint64))
        if self.root is not None:
            self.root.select(index,xyz)

    def _point_certificate(self, i, j):
        if self.point is None:
            start = time.perf_counter()
            self.point = FixedProjection(self.xyz,self.case["faces"],source_ids=self.case["source_ids"],
                native_keys=self.native_keys,valid_triangles=self.valid_triangles,require_binary32=self.require_binary32)
            self.point_setup_wall_s += time.perf_counter()-start
        self.counts["point_queries"] += 1
        return self.point.separate(i,j)

    def _segment_certificate(self, i, j):
        if self.root is None:
            start = time.perf_counter()
            start_xyz,end_xyz = self.case["segment_endpoints"]
            self.root = SegmentProjection(start_xyz,end_xyz,self.case["faces"],source_ids=self.case["source_ids"],
                native_keys=self.native_keys,valid_triangles=self.valid_triangles,actual_samples=self.case["vertices"][1:])
            self.root.select(self.current_index,self.xyz)
            self.root_setup_wall_s = time.perf_counter()-start
        pair = (i,j)
        if pair in self.memo:
            if self.memo[pair]:
                self.counts["segment_inherited"] += 1
                return Decision(True,"inherited_segment")
            self.counts["segment_negative_reused"] += 1
            return None
        decision = self.root.separate(i,j)
        self.memo[pair] = bool(decision.separated)
        self.counts["segment_queries"] += 1
        self.counts["root:"+decision.reason] += 1
        if decision.separated:
            self.counts["segment_first_certified"] += 1
            return Decision(True,"new_segment")
        return None

    def separate(self, i, j):
        if not self.sample_matches:
            return Decision(False,"sample_binding_mismatch")
        if self.mode == "I":
            segment = self._segment_certificate(i,j)
            if segment is not None:
                return segment
        return self._point_certificate(i,j)

    def telemetry(self):
        tables = self.completed_point_tables.copy()
        if self.point is not None:
            tables.append({"version":self.current_index, **self.point.report()})
        return dict(mode=self.mode,counts=dict(self.counts),point_projection_prep_wall_s=self.point_setup_wall_s,
            segment_prep_wall_s=self.root_setup_wall_s,point_tables=tables,segment_pair_memo_entries=len(self.memo),
            segment=None if self.root is None else self.root.report())


def build_policy(mode, case, *, require_binary32=False):
    if mode not in ("P","I"):
        raise ValueError("P or I policy required")
    return ProjectionPolicy(mode,case,require_binary32=require_binary32)
