"""Small independent exact controls; never imports/calls the product kernel."""
from __future__ import annotations

import argparse
import copy
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path
import sys
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import exact_certificate as exact


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    opt = parser.parse_args()
    opt.output.mkdir(parents=True, exist_ok=False)
    receipt = dict(schema="m6-045-independent-proof-controls-v1", started_ns=time.perf_counter_ns(),
                   verifier=compare.artifact(exact.__file__), controller=compare.artifact(compare.__file__),
                   test=compare.artifact(__file__), product_kernel_calls=0, failures=[], checks=[])
    compare.save(opt.output/"INTENT.json", receipt)
    m3 = compare.import_file("_m6_control_frozen_045", compare.M3)

    def check(name, callback, raises=False):
        started = time.perf_counter_ns()
        try:
            callback()
            if raises:
                raise AssertionError("expected rejection")
        except (ValueError, KeyError):
            if not raises:
                receipt["failures"].append(dict(name=name, traceback=traceback.format_exc()))
        except BaseException:
            receipt["failures"].append(dict(name=name, traceback=traceback.format_exc()))
        receipt["checks"].append(dict(name=name, wall_ns=time.perf_counter_ns()-started,
                                      passed=not any(x["name"] == name for x in receipt["failures"])))

    def equal(a, b):
        if a != b:
            raise AssertionError((a, b))

    a = ((0.,0.,0.), (1.,0.,0.), (0.,1.,0.))
    b = ((0.,0.,2.), (1.,0.,2.), (0.,1.,2.))
    far = ((0.,0.,8.), (1.,0.,8.), (0.,1.,8.))
    faces = ((0,1,2),)
    task = dict(task_id="actual_upper_control", expected_result=dict(measurement_valid=True, _exact_distance_sq=[4,1,0]),
                integer_witness=dict(origin=[0,0,0], factor=1, points=[[0,0,0],[0,0,2]]),
                native_tree_returns=[dict(native_pair=[0,0])])
    cert = exact.certify_upper(task, a, faces, b, faces)
    check("actual_native_upper_norm", lambda: equal(cert["upper"], Q(4)))
    check("exact_axis_primitive", lambda: equal(exact.primitive_axis(cert["points"]), (0,0,1)))
    check("triangle_closed_edge", lambda: equal(exact.triangle_membership((Q(1,2),Q(1,2),0), a), (0,Q(1,2),Q(1,2))))
    check("triangle_outside", lambda: exact.triangle_membership((1,1,0), a), raises=True)
    check("triangle_off_plane", lambda: exact.triangle_membership((0,0,Q(1,2)), a), raises=True)
    check("segment_hull", lambda: equal(exact.triangle_membership((Q(1,2),0,0), ((0,0,0),(1,0,0),(1,0,0)))[0], Q(1,2)))
    check("point_hull", lambda: equal(exact.triangle_membership((1,2,3), ((1,2,3),)*3), (1,0,0)))
    check("point_outside", lambda: exact.triangle_membership((1,2,4), ((1,2,3),)*3), raises=True)
    check("bad_exact_key", lambda: exact.key_fraction([1,0,0]), raises=True)
    check("negative_exact_key", lambda: exact.key_fraction([-1,1,0]), raises=True)
    check("dyadic_key_negative_exponent", lambda: equal(exact.key_fraction([3,5,-3]), Q(3,40)))
    check("bounds_are_lower_not_distance", lambda: equal(exact.independent_bound(a,faces,far,faces)[0], Q(64)))
    from types import SimpleNamespace
    entries = [compare.prepare_entry(SimpleNamespace(vertices=v,faces=faces), m3) for v in (a,b,far)]
    noop = lambda stage: None
    equality_aabb = m3.check_pretree_root_aabb_exclusion(entries[0], entries[1], [4,1,0], noop)
    equality_axis = m3.check_pretree_root_axis_exclusion(entries[0], entries[1], (0,0,1), [4,1,0], noop)
    check("strict_equality_aabb_retained", lambda: equal(equality_aabb["excluded"], False))
    check("strict_equality_axis_retained", lambda: equal(equality_axis["excluded"], False))
    proof = m3.check_pretree_root_axis_exclusion(entries[0],entries[2],(0,0,1),[4,1,0],noop)
    far_task = dict(task_id="far_control", expected_result=dict(_exact_distance_sq=[64,1,0]))
    check("independent_axis_receipt", lambda: equal(exact.audit_exclusion(far_task,(a,faces),(far,faces),proof,cert)["valid"], True))
    box_proof = m3.check_pretree_root_aabb_exclusion(entries[0],entries[2],[4,1,0],noop)
    check("independent_box_receipt", lambda: equal(exact.audit_exclusion(far_task,(a,faces),(far,faces),box_proof,cert)["valid"], True))
    forged = copy.deepcopy(proof);forged["proof_receipt"]["gap_int"] += 1
    check("forged_gap_rejected", lambda: exact.audit_exclusion(far_task,(a,faces),(far,faces),forged,cert), raises=True)
    forged = copy.deepcopy(proof);forged["proof_receipt"]["axis_norm_sq"] += 1
    check("forged_norm_rejected", lambda: exact.audit_exclusion(far_task,(a,faces),(far,faces),forged,cert), raises=True)
    forged = copy.deepcopy(task);forged["expected_result"]["_exact_distance_sq"] = [5,1,0]
    check("upper_rank_mismatch_rejected", lambda: exact.certify_upper(forged,a,faces,b,faces), raises=True)
    forged = copy.deepcopy(task);forged["integer_witness"]["points"][1]=[0,0,3]
    check("upper_native_membership_rejected", lambda: exact.certify_upper(forged,a,faces,b,faces), raises=True)
    # Binary64 one-ULP strict boundary, not a decimal approximation.
    import math
    ulp = math.nextafter(2., math.inf)
    shifted = tuple((x,y,ulp) for x,y,z in b)
    shifted_entry = compare.prepare_entry(SimpleNamespace(vertices=shifted,faces=faces),m3)
    check("one_ulp_larger_strict_exclusion", lambda: equal(m3.check_pretree_root_axis_exclusion(entries[0],shifted_entry,(0,0,1),[4,1,0],noop)["excluded"], True))
    check("zero_axis_defers", lambda: equal(m3.check_pretree_root_axis_exclusion(entries[0],entries[2],(0,0,0),[4,1,0],noop)["excluded"], False))
    check("axis_sign_symmetry", lambda: equal(m3.check_pretree_root_axis_exclusion(entries[0],entries[2],(0,0,-1),[4,1,0],noop)["excluded"], True))
    cancelled=[]
    def stop(stage):
        cancelled.append(stage)
        raise ValueError("control callback")
    check("original_proof_callback_propagates", lambda: m3.check_pretree_root_aabb_exclusion(entries[0],entries[2],[4,1,0],stop), raises=True)
    receipt.update(ended_ns=time.perf_counter_ns(), status="pass" if not receipt["failures"] else "fail",
                   checks_count=len(receipt["checks"]), original_callback_stages=cancelled,
                   numerical_scope="synthetic exact proof validation only; no runtime performance or production admission claim")
    receipt["wall_ns"]=receipt["ended_ns"]-receipt["started_ns"]
    compare.save(opt.output/"RESULT.json", receipt)
    print(json.dumps(dict(status=receipt["status"],checks_count=receipt["checks_count"],wall_ns=receipt["wall_ns"])))
    return int(bool(receipt["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
