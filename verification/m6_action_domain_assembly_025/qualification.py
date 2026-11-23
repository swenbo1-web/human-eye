"""Join independently produced continuous answers before any float projection."""
import argparse
from fractions import Fraction as F
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from driver import CYCLE, PRIVATE, TASK, artifact, fresh, read, verify


def rational(value):
    if isinstance(value,dict):
        return F(value["numerator"],value["denominator"])
    return F(value)


def freeze():
    mark=time.perf_counter()
    source=PRIVATE/"capture/LIVE_SOURCE.json"
    binding=PRIVATE/"source/LIVE_BINDING.json"
    truth=PRIVATE/"oracle/TRUTH.json"
    solver=PRIVATE/"solver/attempt_001/EXECUTION.json"
    controls=PRIVATE/"preview_control/PREVIEW.json"
    exact=read(truth)
    attempts=read(solver)
    pre=read(controls)
    if exact["status"]!="pass" or exact["independent_candidate_imports"]!=0:
        raise ValueError("independent controls did not qualify")
    if attempts["status"]!="PASS" or attempts["actual_solver_invocations"]!=18 or not attempts["A_L_exact_equal"]:
        raise ValueError("independent A/L batch failed")
    point=tuple(map(F,exact["optimum"]["point"]))
    optimum=F(exact["optimum"]["objective"])
    expected_witness=tuple(map(F,TASK["positive_witness"]))
    goal=tuple(map(F,TASK["preferred"]))
    witness_cost=sum((a-b)**2 for a,b in zip(expected_witness,goal,strict=True))
    for arm in "AL":
        out=attempts["nominal"][arm]
        if tuple(map(rational,out["point"]))!=point or rational(out["objective_sq"])!=optimum or not out["straight_reachable"]:
            raise ValueError(f"continuous {arm} differs from independent oracle")
    terminal=attempts["nominal"]["E"]
    if tuple(map(rational,terminal["point"]))!=goal or terminal["straight_reachable"] or rational(terminal["objective_sq"])!=0:
        raise ValueError("endpoint negative control differs from registered failure")
    if not (optimum<witness_cost and pre["geometry_binding"] and len(exact["exclusions"]["excluded"])==25):
        raise ValueError("positive control improvement or full source proof failed")
    preview={key:row["summary"] for key,row in pre["preview"].items()}
    ref=fresh(PRIVATE/"CONTINUOUS_FREEZE.json",dict(cycle_id=CYCLE,status="exact_equal_and_controls",
        evidence=[artifact(p) for p in (binding,truth,solver,controls)],live_source=artifact(source),
        point=list(map(str,point)),objective_sq=str(optimum),positive_objective_sq=str(witness_cost),
        exact_A_L_match_independent=True,preferred_terminal_only_rejected_for_QA=True,
        point_was_not_projected=True,ordinary_preview_on_registered_controls=preview,
        join_verification_wall_s=time.perf_counter()-mark))
    print(ref,flush=True)


def replay_numeric(route,tag):
    """Rerun one frozen numeric arm family in a fresh private evidence folder."""
    if tag is None or Path(tag).name!=tag or tag in (".",".."):
        raise ValueError("a fresh single private output tag is required")
    live=PRIVATE/"capture/LIVE_SOURCE.json"
    binding=read(PRIVATE/"source/LIVE_BINDING.json")
    if binding["status"]!="pass":
        raise ValueError("the frozen and current live sources must bind")
    verify(binding["live_source"])
    folder=PRIVATE/tag
    if route=="solver":
        from binding import load_problem
        from solver import benchmark
        return benchmark(load_problem(live),folder)["status"]
    from oracle import analyze_scene
    folder.mkdir()
    truth=analyze_scene(read(live),dict(TASK,expected_object_count=28,expected_excluded_count=25,
        expected_relevant=["N01","N23"],expected_preferred_blocker_order=["N23","N01"]))
    fresh(folder/"TRUTH.json",truth)
    return truth["status"]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("join","solver","oracle"),default="join",nargs="?")
    parser.add_argument("--tag")
    args=parser.parse_args()
    if args.stage=="join":
        freeze()
    else:
        status=replay_numeric(args.stage,args.tag)
        print(status,flush=True)
        raise SystemExit(0 if str(status).lower()=="pass" else 2)
