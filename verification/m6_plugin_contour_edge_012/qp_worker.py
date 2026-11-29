"""Bounded strict-convex QP over the 012 source-edge interpolation constraints."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter_ns

MAX_DENSE_CELLS = 8_000_000
MAX_SLSQP_WORKSPACE_BYTES = 512 * 1024 * 1024
MAX_ITERATIONS = 160
SOLVER_FTOL = 1e-10
PRIMAL_TOL_PX = 1e-6
HERE = Path(__file__).resolve().parent
VENDOR = HERE.parent / "m6_shape_pretrain_001/private/deps"
DEPENDENCY_PYTHON = Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")


def fingerprint(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def load_dependencies():
    if sys.version_info[:2] != (3, 12) or not DEPENDENCY_PYTHON.samefile(sys.executable):
        raise ValueError("012 requires the shared 006 CPython 3.12 environment")
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    sys.path.insert(0, str(VENDOR.resolve(strict=True)))

    import numpy as np
    import scipy
    import scipy.optimize._minimize as minimize_routing
    import scipy.optimize._slsqp as slsqp_extension
    import scipy.optimize._slsqp_py as slsqp_wrapper
    from scipy.optimize import minimize

    if (scipy.__version__ != "1.15.3"
            or not Path(slsqp_extension.__file__).resolve().is_relative_to(VENDOR.resolve())):
        raise ValueError("active SLSQP does not come from the existing SciPy 1.15.3 vendor")
    identity = {
        "python": sys.version,
        "executable": fingerprint(sys.executable),
        "numpy_version": np.__version__,
        "numpy_module": fingerprint(np.__file__),
        "scipy_version": scipy.__version__,
        "vendor_record": fingerprint(VENDOR / "scipy-1.15.3.dist-info/RECORD"),
        "minimize_routing": fingerprint(minimize_routing.__file__),
        "slsqp_wrapper": fingerprint(slsqp_wrapper.__file__),
        "slsqp_extension": fingerprint(slsqp_extension.__file__),
        "numeric_threads": 1,
    }
    return np, minimize, identity


def result(reason, **details):
    return {"status": "unknown", "shift": [], "iterations": 0, "max_unmet_px": None,
            "reason": reason, "solver_success": None, **details}


def arrays(payload, np):
    keys = {"count", "cap", "endpoints", "coefficients", "rhs"}
    if not isinstance(payload, dict) or set(payload) != keys:
        raise ValueError("wrong QP envelope")
    count, cap = payload["count"], payload["cap"]
    if type(count) is not int or count < 0:
        raise ValueError("nonnegative integer count required")
    if type(cap) not in (float, int) or not math.isfinite(cap) or cap < 0:
        raise ValueError("finite nonnegative cap required")
    lists = [payload[name] for name in ("endpoints", "coefficients", "rhs")]
    if any(not isinstance(value, list) for value in lists) or len({len(value) for value in lists}) != 1:
        raise ValueError("constraint lists must have the same length")
    if not lists[0]:
        return count, float(cap), None, None, None
    if any(not isinstance(row, list) or len(row) != 2
           or any(type(col) is not int or not -1 <= col < count for col in row)
           for row in lists[0]):
        raise ValueError("endpoint indices must be eligible indices or -1")
    if any(not isinstance(row, list) or len(row) != 2
           or any(type(c) not in (float, int) or not math.isfinite(c) or not 0 <= c <= 1 for c in row)
           for row in lists[1]):
        raise ValueError("two finite unit-interval coefficients per constraint required")
    if any(type(rhs) not in (float, int) or not math.isfinite(rhs) or rhs <= 0 for rhs in lists[2]):
        raise ValueError("strictly positive finite constraint demands required")
    if count * len(lists[0]) > MAX_DENSE_CELLS:
        raise ValueError("dense_coefficient_cell_budget")
    return (count, float(cap), np.asarray(lists[0], dtype=np.int64),
            np.asarray(lists[1], dtype=np.float64), np.asarray(lists[2], dtype=np.float64))


def workspace_bytes(variable_count, inequality_count):
    # Two working arrays in the pinned SciPy 1.15.3 wrapper, with no equality rows.
    n, m = variable_count, inequality_count
    n1 = n + 1
    mineq = m + 2 * n1
    float_count = ((3 * n1 + m) * (n1 + 1) + (n1 + 1) * (mineq + 2) + 2 * mineq
                   + (n1 + mineq) * n1 + n1 + n1 * n // 2 + 2 * m + 3 * n + 3 * n1 + 1)
    return 8 * (float_count + mineq)


def solve(payload, np, minimize):
    """Minimize half the squared inward pixel movement subject to A x >= rhs."""
    started = perf_counter_ns()
    try:
        # Apply the same storage cap to the unconstrained result vector.
        if (isinstance(payload, dict) and type(payload.get("count")) is int
                and payload["count"] > MAX_DENSE_CELLS):
            raise ValueError("dense_coefficient_cell_budget")
        count, cap, endpoints, coefficients, rhs = arrays(payload, np)
    except (TypeError, ValueError, OverflowError) as exc:
        return result("invalid_or_over_budget_qp", detail=str(exc))
    if rhs is None:
        return {
            **result("no_positive_constraints", variable_count=count, constraint_count=0),
            "status": "solved", "shift": [0.0] * count, "max_unmet_px": 0.0,
            "max_bound_violation_px": 0.0, "objective_half_squared_px": 0.0,
        }
    constraints = len(rhs)
    dense_cells = constraints * count
    details = {"variable_count": count, "constraint_count": constraints, "dense_cells": dense_cells,
               "cap_px": cap, "primal_tolerance_px": PRIMAL_TOL_PX,
               "solver_ftol": SOLVER_FTOL, "solver_max_iterations": MAX_ITERATIONS}
    eligible = endpoints >= 0
    coefficient_at_cap = np.sum(coefficients * eligible, axis=1) * cap
    feasible_cap_deficit = rhs - coefficient_at_cap
    if count == 0 or np.any(feasible_cap_deficit > PRIMAL_TOL_PX):
        row = int(np.argmax(feasible_cap_deficit))
        return {**result("infeasible_under_cap", **details),
                "max_unmet_px": float(max(0, feasible_cap_deficit[row])), "most_unmet_row": row}

    expanded_bytes = workspace_bytes(count, constraints)
    details.update(slsqp_workspace_bytes=expanded_bytes,
                   slsqp_workspace_bound_bytes=MAX_SLSQP_WORKSPACE_BYTES)
    if expanded_bytes > MAX_SLSQP_WORKSPACE_BYTES:
        return result("slsqp_workspace_budget", **details)

    A = np.zeros((constraints, count), dtype=np.float64)
    rows, terms = np.nonzero(eligible)
    np.add.at(A, (rows, endpoints[rows, terms]), coefficients[rows, terms])
    prepared = perf_counter_ns()
    optimize = minimize(
        lambda x: float(.5 * (x @ x)), np.full(count, cap, dtype=np.float64),
        method="SLSQP", jac=lambda x: x, bounds=[(0., cap)] * count,
        constraints=({"type": "ineq", "fun": lambda x: A @ x - rhs, "jac": lambda _: A},),
        options={"maxiter": MAX_ITERATIONS, "ftol": SOLVER_FTOL, "disp": False},
    )
    solved_at = perf_counter_ns()
    diagnostic = {
        **result("slsqp_did_not_succeed", **details),
        "iterations": int(optimize.nit),
        "solver_success": bool(optimize.success),
        "solver_status": int(optimize.status),
        "solver_message": str(optimize.message),
        "setup_ns": prepared - started,
        "solve_ns": solved_at - prepared,
    }
    x = np.asarray(optimize.x, dtype=np.float64)
    if x.shape != (count,) or not np.isfinite(x).all():
        return {**diagnostic, "reason": "nonfinite_or_malformed_solver_iterate"}
    bound_error = float(max(0., -x.min(), x.max() - cap))
    # Clip any floating tolerance excursion so the returned vector stays in its box.
    x = x.clip(0., cap)
    lhs = np.sum(np.append(x, 0.)[endpoints] * coefficients, axis=1)
    residual = rhs - lhs
    row = int(np.argmax(residual))
    unmet = float(max(0., residual[row]))
    diagnostic.update({
        "max_unmet_px": unmet, "max_bound_violation_px": bound_error, "most_unmet_row": row if unmet else None,
        "objective_half_squared_px": float(.5 * (x @ x)), "primal_check_ns": perf_counter_ns() - solved_at,
    })
    if unmet > PRIMAL_TOL_PX or bound_error > PRIMAL_TOL_PX:
        diagnostic["reason"] = "solver_iterate_primal_check_failed"
        return diagnostic
    if not optimize.success:
        return diagnostic
    return {**diagnostic, "status": "solved", "reason": "slsqp_success_and_explicit_primal_check",
            "shift": x.tolist()}


def self_test(np, minimize):
    def request(count, cap, endpoints, coefficients, rhs):
        return dict(count=count, cap=cap, endpoints=endpoints, coefficients=coefficients, rhs=rhs)
    controls = [
        ("identical_weight_minimum", request(2, 3., [[0, 1]], [[.5, .5]], [2.]), [2., 2.]),
        ("unequal_weight_minimum", request(2, 5., [[0, 1]], [[.25, .75]], [3.]), [1.2, 3.6]),
        ("upper_bound_active", request(2, 3., [[0, 1]], [[.25, .75]], [2.75]), [2., 3.]),
        ("locked_endpoint", request(2, 3., [[-1, 1]], [[.75, .25]], [.5]), [0., 2.]),
        ("same_endpoint_twice", request(1, 3., [[0, 0]], [[.25, .75]], [1.]), [1.]),
        ("empty_constraints", request(3, 1., [], [], []), [0., 0., 0.]),
        ("all_locked", request(2, 3., [[-1, -1]], [[.25, .75]], [1.]), "infeasible_under_cap"),
        ("cap_infeasible", request(2, 1., [[0, 1]], [[.5, .5]], [2.]), "infeasible_under_cap"),
        ("allocation_limit", request(4_000_001, 5., [[0, 1], [0, 1]], [[.5, .5], [.5, .5]], [2., 3.]),
         "invalid_or_over_budget_qp"),
        ("skinny_internal_workspace_limit", request(10_000, 3., [[0, 1]], [[.5, .5]], [2.]),
         "slsqp_workspace_budget"),
    ]
    receipts = {}
    for name, data, expected in controls:
        actual = solve(data, np, minimize)
        if isinstance(expected, list):
            assert actual["status"] == "solved", (name, actual)
            assert np.allclose(actual["shift"], expected, rtol=0, atol=2e-6), (name, actual)
            assert actual["max_unmet_px"] <= PRIMAL_TOL_PX, (name, actual)
        else:
            assert actual["status"] == "unknown" and actual["reason"] == expected and not actual["shift"], (name, actual)
        receipts[name] = actual
    return {"status": "passed", "count": len(receipts), "controls": receipts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    ready_start = perf_counter_ns()
    try:
        np, minimize, identity = load_dependencies()
        ready_ns = perf_counter_ns() - ready_start
        outcome = self_test(np, minimize) if args.self_test else solve(json.load(sys.stdin), np, minimize)
        outcome.update({"dependency": identity, "dependency_ready_ns": ready_ns,
                        "worker_wall_ns": perf_counter_ns() - ready_start})
    except Exception as exc:
        outcome = result("worker_exception", detail=f"{type(exc).__name__}: {exc}",
                         worker_wall_ns=perf_counter_ns() - ready_start)
    print(json.dumps(outcome, ensure_ascii=True, separators=(",", ":"), allow_nan=False))
    return 0 if not args.self_test or outcome["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
