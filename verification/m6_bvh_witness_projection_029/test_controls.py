"""029 independent synthetic correctness and same-source product regressions.

No Blender or archived business case is launched. Attempts and raw subprocess
outputs are created exclusively; a failed attempt is never replaced.
"""
from __future__ import annotations

import argparse
import ast
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction as Q
import hashlib
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from types import ModuleType, SimpleNamespace
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
SOURCE_COMMIT = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
REGRESSION_TESTS = (
    "verification/m4_surface_scan_001/tests/test_surface_scan.py",
    "verification/test_surface_scan_host.py",
    "verification/test_surface_scope_regression.py",
    "verification/test_selected_task_query.py",
    "verification/test_selected_task_host.py",
    "verification/test_source_region_display_host.py",
    "verification/test_task_query.py",
    "verification/test_original_triangle_witness.py",
    "verification/test_surface_proximity_001.py",
    "verification/test_surface_proximity_pruning_001.py",
)
SEMANTIC_FIELDS = (
    "measurement_valid", "distance_m", "point_a_world", "point_b_world", "direction_a_to_b",
    "witness_status", "direction_status", "reason", "witness_reason", "direction_reason",
    "witness_triangle_indices", "exact_witness_triangles", "method", "topology", "_exact_distance_sq",
)


def now():
    return datetime.now(timezone.utc).isoformat()


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def save(path, value):
    path = Path(path)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False, ensure_ascii=False)
        stream.write("\n")
    return artifact(path)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def engines():
    result = {}
    for arm in ("A", "O", "D"):
        alias = "_projection029_" + arm
        package = ModuleType(alias)
        package.__path__ = [str(PRIVATE / "runtime" / arm / "repo/human_eye_plugin")]
        sys.modules[alias] = package
        result[arm] = {name: importlib.import_module(alias + "." + name)
                       for name in ("surface_proximity", "scene_cache", "scene_residency")}
    return result


class Mesh:
    def __init__(self, name, vertices, faces):
        self.object_id = name
        self.name = name
        self.vertices = [tuple(map(float, p)) for p in vertices]
        self.faces = [tuple(map(int, face)) for face in faces]

    def to_dict(self):
        return dict(object_id=self.object_id, name=self.name, vertices=self.vertices, faces=self.faces)


def mesh(name, values):
    return Mesh(name, [p for tri in values for p in tri],
                [(3*i, 3*i+1, 3*i+2) for i in range(len(values))])


def point(p):
    return (p, p, p)


def fixtures():
    plane = ((0, 0, 0), (1, 0, 0), (0, 1, 0))
    moved = lambda tri, delta: tuple(tuple(x+y for x, y in zip(p, delta)) for p in tri)
    rows = [
        ("positive_point", [point((0, 0, 0))], [point((1, 0, 0))]),
        ("zero_point", [point((0, 0, 0))], [point((0, 0, 0))]),
        ("zero_crossing", [((-1,-1,0),(1,-1,0),(0,1,0))], [((0,0,-1),(0,0,1),(0,0,1))]),
        ("degenerate_segments", [((0,0,0),(2,0,0),(1,0,0))], [((1,1,0),(1,1,2),(1,1,1))]),
        ("rational_feature_3_over_2", [point((0,0,0))], [((1,0,1),(0,1,1),(0,1,1))]),
        ("rational_feature_9_over_5", [point((0,0,0))], [((1,0,1),(0,2,1),(0,2,1))]),
        ("narrow_slanted", [((0,0,0),(1,0,1),(0,1,1))],
            [moved(((0,0,0),(1,0,1),(0,1,1)),(-2**-38,-2**-38,2**-38))]),
        ("one_ULP_below", [point((0,0,0))], [point((math.nextafter(1.,0.),0,0))]),
        ("one_ULP_above", [point((0,0,0))], [point((math.nextafter(1.,math.inf),0,0))]),
        ("huge_origin", [moved(plane,(2**48,2**48,2**48))], [moved(plane,(2**48,2**48,2**48+.125))]),
        ("negative_direction", [plane], [moved(plane,(0,0,-.25))]),
        ("tree_289_equal_nonzero", [plane]*17, [moved(plane,(0,0,1))]*17),
        ("tree_narrow_slanted", [((0,0,0),(1,0,1),(0,1,1))]*17,
            [moved(((0,0,0),(1,0,1),(0,1,1)),(-2**-38,-2**-38,2**-38))]*17),
        ("tree_degenerate_oblique_pruning", [((-1,1,0),(1,-1,0),(0,0,0))]*17,
            [moved(((-1,1,0),(1,-1,0),(0,0,0)),(.125,.125,0))]+
            [moved(((-1,1,0),(1,-1,0),(0,0,0)),(.25,.25,0))]*16),
        ("tree_late_earlier_witness", [((-1,1,0),(1,-1,0),(0,0,0))],
             [moved(((-1,1,0),(1,-1,0),(0,0,0)),(.125,.125,0))]+
             [moved(((-1,1,0),(1,-1,0),(0,0,0)),(-.125,-.125,0))]*256),
        ("tree_zero", [plane]*17, [plane]*17),
    ]
    return [(name, mesh("left", a), mesh("right", b)) for name, a, b in rows]


def measure(kernel, left, right, *, checkpoint=None, prepared_pair=None, prepared_trees=None):
    holder, trace = {}, []
    def check(stage):
        trace.append(stage)
        if checkpoint is not None:
            checkpoint(stage, holder)
    value = kernel.measure_surface_proximity(left, right, check, retain_exact_rank=True,
        retain_witness_triangles=True, _prepared_pair=prepared_pair, _prepared_trees=prepared_trees,
        _prepared_holder=holder)
    return value, holder, trace


def semantic(value):
    return {key: value[key] for key in SEMANTIC_FIELDS if key in value}


def binary(value):
    if isinstance(value, float):
        return {"binary64": value.hex()}
    if isinstance(value, dict):
        return {key: binary(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [binary(item) for item in value]
    return value


def exact_key(key):
    n, d, exponent = key
    return Q(n, d) * Q(2)**exponent


def validate(value, holder, left, right, truth, oracle):
    assert value["measurement_valid"] is True, value
    assert exact_key(value["_exact_distance_sq"]) == truth["distance_squared"]
    pair = tuple(value.get("witness_triangle_indices") or value.get("exact_witness_triangles", {})["indices"])
    assert pair == tuple(truth["input_pair"]), (pair, truth["input_pair"])
    origin, factor = holder["pair"][2:4]
    selected = tuple(tuple(origin[k] + Q(p[k], factor) for k in range(3))
                     for p in holder["witness_points"])
    assert sum((a-b)**2 for a,b in zip(*selected)) == truth["distance_squared"]
    assert value["distance_m"] == oracle.nearest_float_sqrt(truth["distance_squared"])
    for side, obj in enumerate((left, right)):
        tri = [tuple(map(Q,obj.vertices[row])) for row in obj.faces[pair[side]]]
        # Independent degenerate closed-hull distance proves exact point membership.
        assert oracle.triangle_distance([selected[side]]*3, tri)[0] == 0
    return dict(distance_squared=str(truth["distance_squared"]), input_pair=list(pair),
                exact_selected_points=[[str(q) for q in p] for p in selected],
                public=binary(semantic(value)))


def numerical_controls(loaded, oracle):
    rows = []
    for label, left, right in fixtures():
        truth = oracle.exhaustive(left, right)
        records = {}
        for arm, modules in loaded.items():
            value, holder, trace = measure(modules["surface_proximity"], left, right)
            records[arm] = dict(proof=validate(value, holder, left, right, truth, oracle), work=value["work"],
                                projection_stages=sorted({s for s in trace if "witness_projection" in s}))
        assert records["A"]["proof"]["public"] == records["O"]["proof"]["public"] == records["D"]["proof"]["public"], label
        d = records["D"]["work"]
        if label == "tree_289_equal_nonzero":
            assert d["witness_projection_completed_exact"] == 289
            assert d["witness_projection_tests"] > 0 and d.get("witness_projection_pruned_pairs",0) == 0
        if label in ("positive_point", "tree_zero"):
            assert d.get("witness_projection_direction_builds", 0) == 0
        if label == 'tree_degenerate_oblique_pruning':
            assert d.get('witness_projection_pruned_pairs',0)>0
        rows.append(dict(fixture=label, full_pair_count=truth["full_pair_count"], arms=records))
    return dict(status="PASS", fixtures=rows)


class Stopped(RuntimeError):
    pass


def projection_controls(kernel):
    """Independently prove each direction, interval and strict inequality."""
    states = []
    descriptors = [
        (1, 1, ('points', (0,0,0), (1,0,0))),
        (1, 1, ('points', (0,0,0), (-1,0,0))),
        (1, 1, ('face', (0,0,1), (0,0,1), 1, 1, False)),
        (1, 1, ('face', (0,0,1), (0,0,1), 1, 1, True)),
        (Q(9,5).numerator, Q(9,5).denominator,
            ('edge', (0,0,0), (1,0,1), (-1,2,0), 1, 5, False)),
        (2, 1, ('edges', (0,0,0), (0,1,1), (1,0,0), (0,1,0), 0, 0, 1)),
    ]
    triangles = [(((0,0,0),),), (((1,0,0),),), (((2,0,0),),),
                 (((-2,1,0),(1,-3,4),(2,2,-1)),)]
    for best in descriptors:
        budget = kernel._Work(lambda stage: None, {})
        state = kernel._WitnessProjection.from_best(best, budget)
        assert state is not False
        points = kernel._witness(best[2])
        delta = tuple(Q(b)-Q(a) for a,b in zip(*points))
        assert sum(x*x for x in delta) == Q(best[0],best[1])
        # Independence: symbolic product rather than candidate direction helper.
        ratio = next(Q(n)/d for n,d in zip(state.axis,delta) if d)
        assert ratio > 0 and all(Q(n) == ratio*d for n,d in zip(state.axis,delta))
        assert math.gcd(*state.axis) == 1
        assert state.norm_squared == sum(x*x for x in state.axis)
        assert state.cutoff == math.isqrt((state.norm_squared*best[0])//best[1])
        for row, triangle in enumerate(triangles):
            expected = [sum(x*n for x,n in zip(point,state.axis)) for point in triangle[0]]
            assert state.interval(0,row,triangle,budget) == (min(expected),max(expected))
            hits = budget.counts.get('witness_projection_cache_hits',0)
            assert state.interval(0,row,triangle,budget) == (min(expected),max(expected))
            assert budget.counts['witness_projection_cache_hits'] == hits+1
        pair_checks = []
        for i,a in enumerate(triangles):
            for j,b in enumerate(triangles):
                pa=[sum(x*n for x,n in zip(p,state.axis)) for p in a[0]]
                pb=[sum(x*n for x,n in zip(p,state.axis)) for p in b[0]]
                gap=max(min(pa)-max(pb),min(pb)-max(pa),0)
                exact = gap*gap*best[1] > state.norm_squared*best[0]
                assert state.prunes(i,j,a,b,budget) is exact
                pair_checks.append(dict(i=i,j=j,gap=gap,strict_pruned=exact))
        states.append(dict(descriptor=best[2][0], best=[best[0],best[1]], axis=list(state.axis),
                           cutoff=state.cutoff, pair_checks=pair_checks, work=budget.counts))
    budget = kernel._Work(lambda stage: None, {})
    same = kernel._WitnessProjection.from_best((1,1,('points',(0,0,0),(1,0,0))),budget)
    assert same.prunes(0,0,(((0,0,0),),),(((1,0,0),),),budget) is False
    assert same.prunes(1,1,(((0,0,0),),),(((2,0,0),),),budget) is True
    # Rational true current witness: edge closest point is (1/2,1/2,1),
    # its squared distance is 3/2. Axis primitive (1,1,2), not a unit float.
    fractional_best=(3,2,('edge',(0,0,0),(1,0,1),(-1,1,0),1,2,False))
    rational=kernel._WitnessProjection.from_best(fractional_best,budget)
    assert rational.axis == (1,1,2)
    assert rational.cutoff == 3  # sqrt(6*3/2), exact equality.
    assert not rational.prunes(0,0,(((0,0,0),),),(((1,0,1),),),budget)
    # Scalar predicate adversary only: test a rational numerical bound with
    # this axis; this deliberately is not submitted as an actual engine best.
    nonsquare=kernel._WitnessProjection.from_best((3,2,('points',(0,0,0),(1,0,0))),budget)
    assert nonsquare.cutoff==1
    assert not nonsquare.prunes(0,0,(((0,0,0),),),(((1,0,0),),),budget)
    assert nonsquare.prunes(1,1,(((0,0,0),),),(((2,0,0),),),budget)
    fallback=[]
    for label,best in [
        ('zero',(0,1,('contact',(0,0,0)))),
        ('unsupported_descriptor',(1,1,('untrusted',(0,0,0)))),
        ('zero_axis',(1,1,('points',(0,0,0),(0,0,0)))),
        ('primitive_axis_129bits',((1<<256)+1,1,('points',(0,0,0),(1<<128,1,0)))),
        ('descriptor_component_257bits',(1,1,('points',(1<<256,0,0),((1<<256)+1,0,0)))),
        ('bound_numerator_513bits',(1<<512,1,('points',(0,0,0),(1,0,0)))),
        ('bound_denominator_513bits',(1,1<<512,('points',(0,0,0),(1,0,0)))),
    ]:
        work=kernel._Work(lambda stage:None,{})
        assert kernel._WitnessProjection.from_best(best,work) is False,label
        fallback.append(dict(case=label,work=work.counts))
    huge=(((1<<512,0,0),),)
    assert same.interval(0,999,huge,budget) is False
    assert same.prunes(999,999,huge,huge,budget) is False
    # Every representable helper arithmetic operation is checked before expanding.
    cap=kernel.WITNESS_PROJECTION_SCRATCH_BITS
    for func,args in [(kernel._wp_add,((1<<(cap-1)),1,cap,budget)),
                      (kernel._wp_mul,((1<<(cap//2)),(1<<(cap//2)),cap,budget))]:
        try: func(*args)
        except kernel._ProjectionUnavailable: pass
        else: raise AssertionError('local pre-expansion guard did not fall back')
    assert kernel.MAX_BITS == 4096 and kernel._MAX_SCRATCH_BITS == 8193
    return dict(status='PASS',directions_and_exact_interval_checks=states,
                fallback_cases=fallback,strict_equality_retained=True,rational_distance='3/2',
                original_bits_unchanged=[kernel.MAX_BITS,kernel._MAX_SCRATCH_BITS])


def lifecycle_controls(kernel, oracle):
    _,left,right=next(row for row in fixtures() if row[0]=='tree_289_equal_nonzero')
    first,holder,_=measure(kernel,left,right)
    second,again,_=measure(kernel,left,right,prepared_pair=holder['pair'],prepared_trees=holder['trees'])
    assert semantic(first)==semantic(second)
    assert second['work']['shared_trees'] is True
    for key in ('witness_projection_directions','witness_projection_intervals_built','witness_projection_vertex_dots'):
        assert first['work'][key] == second['work'][key] and second['work'][key]>0,key
    # Same row numbers, another query, opposite witness direction. Old maps must
    # never substitute for the new geometry or for a fresh prepared source pair.
    flipped=mesh('right',[((0,0,-1),(1,0,-1),(0,1,-1))]*17)
    reverse,new,_=measure(kernel,left,flipped,prepared_pair=holder['pair'],prepared_trees=holder['trees'])
    validate(reverse,new,left,flipped,oracle.exhaustive(left,flipped),oracle)
    assert reverse['direction_a_to_b'][2] < 0
    assert not reverse['work'].get('shared_preparation',False)
    assert not reverse['work'].get('shared_trees',False)
    _,tieleft,tieright=next(row for row in fixtures() if row[0]=='tree_late_earlier_witness')
    tied,tiedholder,_=measure(kernel,tieleft,tieright)
    assert tuple(tied['witness_triangle_indices'])==(0,0)
    assert tied['work']['witness_projection_invalidations']>0
    return dict(status='PASS',original=first['work'],shared_prepared_next_query=second['work'],
                opposite_direction_new_geometry=reverse['work'],late_earlier_equal_witness=tied['work'],
                caches_query_local=True,actual_witness_replacements_invalidate=True)


def stop_and_invalid_controls(loaded):
    kernel=loaded['D']['surface_proximity']
    _,left,right=next(row for row in fixtures() if row[0]=='tree_289_equal_nonzero')
    _,_,trace=measure(kernel,left,right)
    service=importlib.import_module(kernel.__package__+'.live_service')
    stages=['surface_proximity_admission','surface_proximity_surface_bvh_build',
            'surface_proximity_narrow_phase_pairs','surface_proximity_publish','surface_proximity_complete']
    stages+=sorted({stage for stage in trace if 'witness_projection' in stage})
    stopped=[]
    for stage in stages:
        for kind in ('abort','deadline'):
            marker=Stopped('synthetic cooperative abort') if kind=='abort' else service.RequestBudgetError('expired',stage)
            def checkpoint(actual,holder):
                if actual==stage: raise marker
            try: measure(kernel,left,right,checkpoint=checkpoint)
            except BaseException as exc: assert exc is marker
            else: raise AssertionError('expired/aborted query returned success')
            stopped.append(dict(stage=stage,kind=kind,result_returned=False,
                exception=type(marker).__name__,client_cancellation_token=False))
    # Exhaust exactly the original work quota. Optional proof may fall back on
    # local bit limits, but must never swallow the original work-domain stop.
    budget=kernel._Work(lambda stage:None,{})
    budget.counts['work_units']=kernel.MAX_WORK_UNITS
    try: kernel._WitnessProjection.from_best((1,1,('points',(0,0,0),(1,0,0))),budget)
    except kernel._DomainError as exc: assert str(exc)=='surface_work_budget'
    else: raise AssertionError('projection swallowed original work budget')
    invalid=[]
    cases=[('bad_index',Mesh('bad',[(0,0,0)],[(-1,0,0)])),
           ('nonfinite',mesh('nan',[point((math.inf,0,0))])),
           ('face_limit',mesh('over',[point((0,0,0))]*4096))]
    for label,bad in cases:
        reasons={}
        for arm,modules in loaded.items():
            value,_,_=measure(modules['surface_proximity'],bad,right)
            assert not value['measurement_valid']
            reasons[arm]=value['reason']
        assert len(set(reasons.values()))==1
        invalid.append(dict(case=label,reasons=reasons))
    constants=('MAX_FACES','MAX_TRIANGLE_PAIRS','MAX_NARROW_PHASE_PAIRS','MAX_WORK_UNITS','MAX_BITS','LINEAR_PAIR_LIMIT','_MAX_SCRATCH_BITS')
    assert all(len({getattr(modules['surface_proximity'],key) for modules in loaded.values()})==1 for key in constants)
    return dict(status='PASS',stops=stopped,original_work_budget_propagated=True,invalid_sources=invalid,
                original_limits={key:getattr(kernel,key) for key in constants})


def optional_budget_controls(kernel):
    rows=[]
    for allowance in (kernel.WITNESS_PROJECTION_FIRST_ALLOWANCE,kernel.WITNESS_PROJECTION_TEST_ALLOWANCE):
        for available in (allowance-1,allowance):
            checkpoints=[]
            budget=kernel._Work(checkpoints.append,{})
            budget.counts['work_units']=kernel.MAX_WORK_UNITS-available
            before=budget.counts['work_units']
            accepted=kernel._wp_optional_allowance(budget,allowance)
            assert accepted is (available>=allowance)
            assert budget.counts['work_units']==before and checkpoints==[]
            rows.append(dict(required=allowance,available=available,optional_accepted=accepted,
                             original_budget_unchanged=True))
    # A synthetic quota injection at the original leaf checkpoint exercises
    # the actual tree caller. Exactly two original units precede the optional
    # guard here (leaf visit + AABB), with degenerate point planes skipped.
    _,left,right=next(row for row in fixtures() if row[0]=='tree_late_earlier_witness')
    integration=[]
    for completed,allowance in ((64,kernel.WITNESS_PROJECTION_FIRST_ALLOWANCE),
                                (65,kernel.WITNESS_PROJECTION_TEST_ALLOWANCE)):
        evidence={};injected=False
        def checkpoint(stage,holder):
            nonlocal injected
            if 'work' not in holder:return
            work=holder['work'].counts
            if stage=='surface_proximity_leaf_pair_visits' and work.get('witness_projection_completed_exact')==completed and not injected:
                work['work_units']=kernel.MAX_WORK_UNITS-(allowance+1)
                injected=True
            if stage=='surface_proximity_narrow_phase_pairs' and injected:
                evidence.update(deepcopy(work))
                raise Stopped('optional proof deferred; original exact call resumed')
        try:measure(kernel,left,right,checkpoint=checkpoint)
        except Stopped:pass
        else:raise AssertionError('optional guard tree integration did not resume original exact')
        assert evidence['witness_projection_budget_deferrals']==1
        assert evidence.get('witness_projection_tests',0)==completed-64
        assert evidence.get('witness_projection_direction_builds',0)==completed-64
        integration.append(dict(completed_exact=completed,required_allowance=allowance,
                                work=evidence,original_exact_resumed=True,returned_success=False))
    return dict(status='PASS',boundary_rows=rows,actual_tree_guard=integration,
                fault_injection_scope='synthetic original-work counter injection; no source constants changed')


def gate_controls(kernel):
    label, left, right = next(row for row in fixtures() if row[0] == "tree_289_equal_nonzero")
    rows = []
    for completed in (63, 64, 65):
        evidence = {}
        def checkpoint(stage, holder):
            if stage == "surface_proximity_narrow_phase_pairs":
                work = holder["work"].counts
                if work.get("witness_projection_completed_exact", 0) == completed:
                    evidence.update(deepcopy(work))
                    raise Stopped("stop_after_" + str(completed) + "_successful_exact_calls")
        try:
            measure(kernel, left, right, checkpoint=checkpoint)
        except Stopped:
            pass
        else:
            raise AssertionError("real completed-exact gate was not reached")
        assert evidence["witness_projection_completed_exact"] == completed
        if completed == 63:
            assert evidence.get("witness_projection_direction_builds", 0) == 0
            assert evidence.get("witness_projection_tests", 0) == 0
        else:
            assert evidence["witness_projection_direction_builds"] > 0
            assert evidence["witness_projection_tests"] == completed - 63
        rows.append(dict(completed_exact=completed, pending_call=completed+1, work=evidence,
                         returned_result=False))
    return dict(status="PASS", rows=rows,
                interpretation="D first tests the next eligible pair after 64 successful exact returns")


def prepare_regressions(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    pending, seen, bindings = list(REGRESSION_TESTS), set(), []
    while pending:
        relative = pending.pop(0)
        if relative in seen:
            continue
        seen.add(relative)
        reference = SOURCE_COMMIT + ":" + relative
        raw = subprocess.check_output(["git", "show", reference], cwd=ROOT)
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
        bindings.append(dict(artifact(path), source=reference))
        for node in ast.walk(ast.parse(raw)):
            dependencies = []
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith("verification."):
                    dependencies.append(node.module)
                elif node.module == "verification":
                    dependencies.extend("verification." + alias.name for alias in node.names)
            elif isinstance(node, ast.Import):
                dependencies.extend(alias.name for alias in node.names if alias.name.startswith("verification."))
            for name in dependencies:
                dependency = name.replace(".", "/") + ".py"
                if dependency not in seen and dependency not in pending:
                    pending.append(dependency)
    return save(folder / "MANIFEST.json", dict(source_commit=SOURCE_COMMIT,
        main_tests=list(REGRESSION_TESTS), files=bindings, source_files=len(bindings),
        Blender_started=False, description="unaltered Git test sources and recursively imported verification fixtures"))


def regression_child(arm, folder, output):
    folder, output = Path(folder), Path(output)
    repo = PRIVATE / "runtime" / arm / "repo"
    sys.path.insert(0, str(repo))
    package = ModuleType("verification")
    package.__path__ = [str(folder / "verification")]
    sys.modules["verification"] = package
    class FixtureLoader:
        def __init__(self, original, relative):
            self.original, self.relative = original, relative
        def create_module(self, spec):
            return None
        def exec_module(self, module):
            # Unchanged archived tests intentionally find product files relative
            # to __file__. Point that one metadata field at this arm's checkout;
            # compile/traceback bytes remain the separately bound Git fixture.
            code = self.original.get_code(module.__name__)
            module.__file__ = str(repo / self.relative)
            exec(code, module.__dict__)
    class FixtureFinder(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if not fullname.startswith("verification."):
                return None
            spec = importlib.machinery.PathFinder.find_spec(fullname, path)
            if spec is not None and spec.loader is not None and spec.origin and spec.origin.endswith(".py"):
                relative = Path(spec.origin).resolve().relative_to(folder.resolve())
                spec.loader = FixtureLoader(spec.loader, relative)
            return spec
    sys.meta_path.insert(0, FixtureFinder())
    suite = unittest.TestSuite()
    loaded = []
    for relative in REGRESSION_TESTS:
        name = relative[:-3].replace("/", ".")
        module = importlib.import_module(name)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
        loaded.append(dict(module=name, source=artifact(folder / relative)))
    with (output / "UNITTEST.txt").open("x", encoding="utf8") as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    known_mock_mismatch = (len(result.errors)==1 and not result.failures and
        result.errors[0][0].id().endswith('SurfaceAABBCacheTests.test_algorithm_version_is_distinct_with_fresh_binding_and_zero_hot_work') and
        "recorded() got an unexpected keyword argument 'before_compute'" in result.errors[0][1])
    compatibility=None
    if known_mock_mismatch:
        # Preserve the original failing result. A separate copy changes only
        # its obsolete local mock signature and forwards the real callback.
        relative='verification/test_surface_proximity_pruning_001.py'
        tree=ast.parse((folder/relative).read_bytes())
        changed=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.FunctionDef) and node.name=='recorded':
                node.args.kwonlyargs.append(ast.arg(arg='before_compute'))
                node.args.kw_defaults.append(ast.Constant(value=None))
                for sub in ast.walk(node):
                    if isinstance(sub,ast.Return) and isinstance(sub.value,ast.Call):
                        sub.value.keywords.append(ast.keyword(arg='before_compute',value=ast.Name(id='before_compute',ctx=ast.Load())))
                changed.append('recorded accepts and forwards before_compute')
        assert len(changed)==1
        ast.fix_missing_locations(tree)
        fixed=ModuleType('_029_compatibility_assertion')
        fixed.__file__=str(repo/relative)
        exec(compile(tree,str(folder/relative),'exec'),fixed.__dict__)
        compat_suite=unittest.TestSuite([fixed.SurfaceAABBCacheTests('test_algorithm_version_is_distinct_with_fresh_binding_and_zero_hot_work')])
        with (output/'COMPATIBILITY_UNITTEST.txt').open('x',encoding='utf8') as log:
            compat_result=unittest.TextTestRunner(stream=log,verbosity=2).run(compat_suite)
        compatibility=dict(status='PASS' if compat_result.wasSuccessful() else 'FAIL',tests_run=compat_result.testsRun,
            errors=len(compat_result.errors),failures=len(compat_result.failures),exact_changes=changed,
            scope='separate stale test-double compatibility check; original failure remains declared',
            log=artifact(output/'COMPATIBILITY_UNITTEST.txt'))
    # Capture actual imported product bytes after tests, including delayed modules.
    modules = []
    for name, module in sorted(sys.modules.items()):
        path = getattr(module, "__file__", None)
        if path and Path(path).is_file() and Path(path).resolve().is_relative_to(repo):
            modules.append(dict(module=name, **artifact(path)))
    accepted=result.wasSuccessful() or (known_mock_mismatch and compatibility['status']=='PASS')
    receipt = dict(arm=arm, status="PASS" if accepted else "FAIL", tests_run=result.testsRun,
                   errors=len(result.errors), failures=len(result.failures), skipped=len(result.skipped),
                   expected_failures=len(result.expectedFailures), unexpected_successes=len(result.unexpectedSuccesses),
                   source_commit=SOURCE_COMMIT, unaltered_tests=loaded, executed_product_modules=modules,
                   test_log=artifact(output / "UNITTEST.txt"), Blender_started=False)
    receipt['unaltered_archived_suite_status']='PASS' if result.wasSuccessful() else 'FAIL'
    receipt['known_same_source_stale_mock_signature']=known_mock_mismatch
    receipt['separate_signature_compatibility_assertion']=compatibility
    receipt["test_location_adaptation"] = "__file__ alone points to corresponding isolated product checkout for original source-relative lookups; test code and tracebacks retain SHA-bound Git fixture bytes"
    save(output / "RESULT.json", receipt)
    return 0 if accepted else 1


def regressions(output, folder):
    rows = []
    for arm in ("A", "O", "D"):
        dest = output / arm
        dest.mkdir()
        temporary = dest / "tmp"
        temporary.mkdir()
        env = dict(os.environ, TEMP=str(temporary), TMP=str(temporary), PYTHONDONTWRITEBYTECODE="1")
        command = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--regression-child", "--arm", arm, "--tests-folder", str(folder), "--output", str(dest)]
        begun = time.perf_counter_ns()
        with (dest / "STDOUT.bin").open("xb") as stdout, (dest / "STDERR.bin").open("xb") as stderr:
            process = subprocess.run(command, stdout=stdout, stderr=stderr, env=env, timeout=300, check=False)
        row = dict(arm=arm, returncode=process.returncode, elapsed_ns=time.perf_counter_ns()-begun,
                   stdout=artifact(dest / "STDOUT.bin"), stderr=artifact(dest / "STDERR.bin"))
        if (dest / "RESULT.json").is_file():
            row["result"] = json.loads((dest / "RESULT.json").read_bytes())
        rows.append(row)
    return dict(status="PASS" if all(row["returncode"] == 0 for row in rows) else "FAIL", arms=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prepare-regression", action="store_true")
    parser.add_argument("--regression-child", action="store_true")
    parser.add_argument("--arm", choices=("A", "O", "D"))
    parser.add_argument("--tests-folder", type=Path)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.regression_child:
        raise SystemExit(regression_child(args.arm, args.tests_folder, args.output))
    if args.prepare_regression:
        print(json.dumps(prepare_regressions(args.output), indent=2))
        return
    if args.run:
        args.output.mkdir(parents=True,exist_ok=False)
        begun=time.perf_counter_ns()
        receipt=dict(schema='m6-029-independent-controls-v1',started_at=now(),started_ns=begun,
                     Blender_started=False,archived_business_cases_run=0,sections={},errors=[],
                     source=artifact(__file__),source_commit=SOURCE_COMMIT)
        try:
            loaded=engines()
            oracle=load('_independent029_fraction_oracle',HERE/'oracle.py')
            receipt['oracle_source']=artifact(HERE/'oracle.py')
            receipt['kernel_sources']={arm:artifact(modules['surface_proximity'].__file__) for arm,modules in loaded.items()}
            actions=[('numerical',lambda:numerical_controls(loaded,oracle)),
                     ('trigger',lambda:gate_controls(loaded['D']['surface_proximity'])),
                     ('projection_math',lambda:projection_controls(loaded['D']['surface_proximity'])),
                     ('optional_budget',lambda:optional_budget_controls(loaded['D']['surface_proximity'])),
                     ('lifecycle',lambda:lifecycle_controls(loaded['D']['surface_proximity'],oracle)),
                     ('budget_abort_invalid',lambda:stop_and_invalid_controls(loaded))]
            if args.tests_folder:
                regression_output=args.output/'regressions';regression_output.mkdir()
                actions.append(('same_source_regressions',lambda:regressions(regression_output,args.tests_folder)))
            for name,action in actions:
                mark=time.perf_counter_ns()
                try:
                    value=action();value['elapsed_ns']=time.perf_counter_ns()-mark
                    receipt['sections'][name]=value
                except BaseException as exc:
                    receipt['sections'][name]=dict(status='FAIL',type=type(exc).__name__,message=str(exc),
                        traceback=traceback.format_exc(),elapsed_ns=time.perf_counter_ns()-mark)
                    receipt['errors'].append(name)
        except BaseException as exc:
            receipt['errors'].append(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
        receipt['status']='PASS' if not receipt['errors'] and all(s['status']=='PASS' for s in receipt['sections'].values()) else 'FAIL'
        receipt['elapsed_ns']=time.perf_counter_ns()-begun;receipt['ended_at']=now()
        ref=save(args.output/'RESULT.json',receipt)
        print(json.dumps(dict(status=receipt['status'],result=ref,elapsed_ns=receipt['elapsed_ns']),indent=2))
        raise SystemExit(0 if receipt['status']=='PASS' else 1)
    parser.error("select --prepare-regression, --regression-child or --run")


if __name__ == "__main__":
    main()
