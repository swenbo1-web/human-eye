"""A finite, owner-specified counterfactual study, independent of the public tools.

Hypotheses are material-depth fields, never model guesses or inferred licences.
No authority is conveyed by any result. n independent patches, not 8*n people.
"""
from dataclasses import dataclass
from itertools import product
import math
import numpy as np

from surface import (Chart, bounds, vertices, separated, signed_rays, check_limits,
                     witness, maximize, solve, abs_integral_mean, uniform)
from independent import integral, path_check, losses, depth_metrics

QUESTIONS = ("centre", "ridge", "fade")
OPTIONS = np.array(list(product((-1, 1), repeat=3)), dtype=int)
EPS = .003  # hypothetical component errors in mm, not measured M6 precision
NUM = 1e-9  # numerical comparison in mm only


@dataclass
class Scene:
    chart: Chart
    height: np.ndarray
    family: np.ndarray
    group: str
    absent: np.ndarray


def grid(size, seed, *, jitter=True):
    """Same footprint and surface function at two densities, different triangulations."""
    rng = np.random.default_rng(seed)
    axis = np.linspace(-9., 9., size)
    xy = np.stack(np.meshgrid(axis, axis), -1).reshape(-1, 2)
    interior = (abs(xy) < 9).all(axis=1)
    if jitter:
        xy[interior] += rng.uniform(-.16, .16, (int(sum(interior)), 2))*18/(size-1)
    faces = []
    for i in range(size-1):
        for j in range(size-1):
            a = i*size+j
            b = a+size
            if rng.integers(2):
                faces.extend([[a, a+1, b+1], [a, b+1, b]])
            else:
                faces.extend([[a, a+1, b], [b, a+1, b+1]])
    return xy, faces


def scene(seed, index, size):
    """All eight target shapes share exactly the same current surface and mask."""
    rng = np.random.default_rng([seed, index])
    xy, faces = grid(size, [seed, index, size])
    a = rng.uniform(-.37, .37)
    ox, oy = rng.uniform(-1., 1., 2)
    u, v = (xy-[ox, oy]).T
    x, y = u*np.cos(a)+v*np.sin(a), -u*np.sin(a)+v*np.cos(a)
    height = .013*x*x-.006*y*y+.017*x*y+.28*np.cos(.52*x)*np.sin(.51*y)
    width = rng.uniform(2.2, 3.9)
    core = np.maximum(0., 1-(x/(width*1.5))**2 - (y/width)**2)**2
    ridge = np.maximum(0., 1-(x/7.1)**2-((y-2.7)/rng.uniform(1.7, 3.4))**2)**2
    fade = np.maximum(0., 1-(x/7.4)**2-((y+3.5)/rng.uniform(2.9, 4.3))**2)**2
    h = np.stack([core, ridge, fade])
    inside = (np.max(abs(xy), axis=1) < 8.2) & ((x/7.6)**2+(y/7.5)**2 < 1.)
    group = ("core", "ridge", "fade", "mixed", "protected", "agreement")[index % 6]
    if group == "protected":
        inside &= y < 1.5
    # Names describe where alternatives differ, without supplying a correct answer.
    # The sets are synthetic, not estimates of how likely any preference is.
    sign = rng.choice([-1., 1.])
    mean = rng.uniform(.16, .41, 3)
    amp = rng.uniform(.025, .115, 3)
    if group in ("core", "ridge", "fade"):
        amp[index % 6] = rng.uniform(.30, .61)
    elif group == "mixed":
        amp = rng.uniform(.22, .51, 3)
    elif group == "protected":
        amp[1] = .68
        amp[0] = .18
    else:
        amp[:] = 0.
    common = .035*np.maximum(0., 1-(x/7.2)**2-(y/7.3)**2)**2
    family = sign*(common[None, :] + (mean+amp*OPTIONS) @ h)
    if group == "agreement":
        # Real differences exist, but entirely on an excluded corner with a buffer.
        family[:, xy[:, 0] == 9.] = OPTIONS[:, :1]*.23
    absent = sign*(common - .38*core + .05*ridge - .17*fade)
    # Constant sum budget deliberately stresses the grid-density dependence.
    ch = Chart(xy, faces, inside, peak=.6, total=16.)
    return Scene(ch, height, family, group, absent)


def area_mean(ch, b):
    return float(np.average(abs_integral_mean(b[ch.faces]), weights=ch.area))


def signed_plan(ch, family, error=EPS):
    q = bounds(ch, family, error)
    rays = signed_rays(ch, q)
    b = maximize(ch, rays, strict=True)
    check_limits(ch, b)
    if max(witness(ch, q, b)) > NUM:
        raise ArithmeticError("uncertified proposal")
    return b


def offer(ch, family, error=EPS):
    """No numerical UI command. No target or incomplete answers never unlock editing."""
    if family is None:
        return dict(status="no_comparison", question=None, estimate_mm=None,
                    allowed_to_edit=False, trials=0)
    if np.shape(family) != (8, ch.n):
        raise ValueError("requires the complete declared eight-way design")
    bounds(ch, family, error)
    all_ids = np.arange(len(family))
    lookup = {}

    def plan(idx):
        k = tuple(idx)
        if k not in lookup:
            b = signed_plan(ch, family[idx], error)
            lookup[k] = (b, area_mean(ch, b))
        return lookup[k]

    common, u0 = plan(all_ids)
    own = np.array([plan([j])[1] for j in all_ids])
    effects = {}
    for c, label in enumerate(QUESTIONS):
        u = np.empty(len(family))
        answers = {}
        for side in (-1, 1):
            idx = all_ids[OPTIONS[:, c] == side]
            b, gain = plan(idx)
            u[idx] = gain
            answers[side] = b
        if np.any(u < u0-NUM) or np.any(own < u-NUM):
            raise ArithmeticError("nested family violated")
        # Equal-sized partitions. Peak disagreement and integrated energy
        # are measured ONLY on free vertices, before motion constraints.
        delta = family[OPTIONS[:, c] == 1].mean(0)-family[OPTIONS[:, c] == -1].mean(0)
        delta = np.where(ch.free, delta, 0.)
        effects[label] = dict(conditional=answers, gain=u, regret_mm=float(max(own-u)),
                              peak=float(abs(delta).max()), energy=float((delta*delta)@ch.lumped))
    ru = float(max(own-u0))
    # Fixed ordering breaks numerical ties. Abstain if no strict minimax benefit.
    label = min(QUESTIONS, key=lambda q: round(effects[q]["regret_mm"], 10))
    q = label if ru-effects[label]["regret_mm"] > NUM else None
    return dict(status="conditional_study", allowed_to_edit=False, trials=0, question=q,
                estimate_mm=u0, common=common, effects=effects, own=own, regret_mm=ru)


def evaluate(seed, index, size):
    sc = scene(seed, index, size)
    ch, r = sc.chart, sc.family
    q = bounds(ch, r, EPS)
    proposal = offer(ch, r)
    common = proposal["common"]
    choices = proposal["effects"]
    oracle = proposal["own"]
    which = proposal["question"]
    controls = {"none": None, "centre": QUESTIONS[0],
                "max_peak": max(QUESTIONS, key=lambda k: choices[k]["peak"]),
                "max_energy": max(QUESTIONS, key=lambda k: choices[k]["energy"]),
                "minimax": which}
    for label in QUESTIONS:
        controls[label] = label
    # A question receives a truthful binary response here. Refusal keeps all
    # possibilities. A wrong answer and a missing hypothesis are separate attacks.
    old = np.array([depth_metrics(ch.faces, ch.area, h)[1] for h in r])
    rows = {}
    for label in (None, *QUESTIONS):
        table = []
        for ix in range(8):
            if label is None:
                b = common
            else:
                side = OPTIONS[ix, QUESTIONS.index(label)]
                b = choices[label]["conditional"][side]
            # Independent triangle integration, not the optimizer objective.
            da, dr = depth_metrics(ch.faces, ch.area, r[ix]-b)
            ma, _ = depth_metrics(ch.faces, ch.area, r[ix])
            gain = ma-da
            expected = proposal["estimate_mm"] if label is None else choices[label]["gain"][ix]
            if abs(gain-expected) > NUM:
                raise ArithmeticError("integrated improvement mismatch")
            table.append([gain, float(old[ix]-dr), float(oracle[ix]-gain)])
        t = np.array(table)
        rows[label] = dict(worst_regret=float(t[:, 2].max()), gain=float(t[:, 0].mean()),
                           rms_gain=float(t[:, 1].mean()), worst_rms=float(t[:, 1].min()),
                           moved_answers=int((t[:, 0] > NUM).sum()))
    answers = {k: dict(choice=v, **rows[v]) for k, v in controls.items()}
    answers["balanced_random"] = {k: float(np.mean([rows[l][k] for l in QUESTIONS]))
                                  for k in rows[None]}
    review = path_check(ch, sc.height, common)
    for data in [review] + [path_check(ch, sc.height, v) for row in choices.values()
                            for v in row["conditional"].values()]:
        assert data["added_deg"] < ch.bend+1e-8 and not data["fixed_moves"]
    # Two deliberately insufficient baselines, solved under the same slope budget.
    vertex = maximize(ch, separated(vertices(ch, q)), strict=False)
    mean = solve(ch, r.mean(axis=0)[None, :], error_mm=EPS)
    mono = max([solve(ch, r, error_mm=EPS, direction=d) for d in (-1, 1)],
               key=lambda b: area_mean(ch, b))
    strict_extreme = signed_rays(ch, q).extreme
    global_scale = uniform(ch, strict_extreme)
    controls = {}
    for name, b in (("mean", mean), ("vertex", vertex), ("single", mono),
                    ("uniform", global_scale), ("coupled", common)):
        check_limits(ch, b)
        gap, harm = witness(ch, q, b)
        # Nonzero harm for at least one target, not the sum of overlapping areas.
        controls[name] = dict(peak=harm, passes=max(harm, gap) <= NUM, effort=area_mean(ch, b),
                              worst_gain=min(float(np.average(
                                  abs_integral_mean(h[ch.faces])-abs_integral_mean((h-b)[ch.faces]),
                                  weights=ch.area)) for h in r))
    if not all(controls[k]["passes"] for k in ("uniform", "coupled", "single")):
        raise ArithmeticError("strict failure")
    wrong = 0.
    if which:
        k = QUESTIONS.index(which)
        wrong = max(witness(ch, bounds(ch, r[OPTIONS[:, k] != side], EPS), b)[1]
                    for side, b in choices[which]["conditional"].items())
    missing = witness(ch, sc.absent[None], common)[1]
    return dict(case=index, size=size, family=sc.group, question=which,
                oracle=float(oracle.mean()), answers=answers, controls=controls, wrong=wrong,
                absent=missing, protected=review["fixed_moves"], added_deg=review["added_deg"])
