"""Decide if one question can change achievable quality, on declared hypotheses.

This research function consumes two pre-evaluated responses per question.
No calls, geometry, rights, paths or choice of a reference are accepted here.
Rows are dimensionless choices. Every gain and cost must use the same units.
"""
from math import isfinite


def check(x):
    if type(x) not in (float, int) or not isfinite(x):
        raise ValueError("finite number required")
    return float(x)


def decide(best, common, offers, *, wrong_upper, cost=0., tie=1e-9):
    """Compare the no-question envelope to guaranteed branches.

    offers maps a name to a sequence of (correct,wrong) certified lower
    gains for each target. Refusal retains all hypotheses. wrong_upper
    is a sensitivity parameter, never estimated from an agent's words.
    """
    rho, cost, tie, prior = map(check, (wrong_upper, cost, tie, common))
    if (not 0 <= rho <= 1 or min(cost, tie, prior) < 0 or not best
            or not isinstance(offers, dict)):
        raise ValueError("missing or invalid study values")
    best = tuple(map(check, best))
    if min(best) < prior-tie:
        raise ValueError("individual optimum inconsistent")
    base = max(best)-prior
    by_name = {}
    for name, row in offers.items():
        if type(name) is not str or not name or len(row) != len(best):
            raise ValueError("incomplete comparison")
        bounds = []
        for (a, b), limit in zip(row, best):
            a, b = check(a), check(b)
            if min(a, b) < prior-tie or a > limit+tie:
                raise ValueError("conditional protection missing")
            # Lower bound on expected gain for any p in [0,rho].
            bounds.append(a-rho*max(a-b, 0.))
        by_name[name] = max(o-v for o, v in zip(best, bounds))
    # Fixed input order for numerical ties. Do not ask at break-even.
    best_value = min(by_name.values(), default=base)
    key = next((k for k, v in by_name.items() if v <= best_value+tie*.01), None)
    margin = max(0., base-by_name[key]) if key else 0.
    chosen = key if margin > cost+tie else None
    return dict(question=chosen, margin_mm=margin, other_regret_mm=by_name,
                common_regret_mm=base, net_regret_mm=base if chosen is None else by_name[chosen]+cost,
                baseline_on_refusal=True, can_write=False, authorizes_trial=False)
