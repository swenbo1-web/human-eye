"""Bound the independent 049 assembly leave-out using its existing six cold reads."""
from hashlib import file_digest
from fractions import Fraction
from pathlib import Path
from statistics import median
import json

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001")
OLD = RAW.parent/"M6-049-R3-FINAL-REPLACEMENT"
B02 = OLD/"g60_b02/B02/main_001"
FIXTURES = HERE.parent/"scale_diag_001/build_fixtures.py"


def ref(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as f:
        sha=file_digest(f,"sha256").hexdigest()
    return {"path":str(path),"sha256":sha,"bytes":path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, body):
    with Path(path).open("x",encoding="utf-8",newline="\n") as out:
        json.dump(body,out,ensure_ascii=False,indent=2)
        out.write("\n")


def main():
    old_matrix=read(B02/"RESULTS.json")
    candidate=read(OLD/"candidate/PINS.json")
    assert old_matrix["status"]=="complete" and old_matrix["actual_hosts"]==6
    assert candidate["source_sha256"]=="7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
    plan={"scope":"archived ordinary B02 nearest only; scan budget cannot lend work to nearest",
          "pin":ref(B02/"RESULTS.json"),"candidate":ref(OLD/"candidate/PINS.json"),"source":ref(__file__),
          "sources":[ref(path) for path in sorted(B02.glob("*/F/CELL.json"))],
          "family_generator":ref(FIXTURES),"max_savings_rule":"At most half the whole nearest reducer wall can be removed through ideal pair concurrency if all other phases stay serial. Real pair work is a subset. This bound applies to the archived spans and excludes startup costs.",
          "required_relative":0.20,"required_groups":5}
    assert len(plan["sources"])==6
    save(RAW/"ARCHIVE_SCREEN_PLAN.json",plan)
    rows=[]
    for source in plan["sources"]:
        item=read(source["path"])
        row,=[r for r in item["rows"] if r["step"]=="nearest"]
        assert item["valid"] and item["arm"]=="F" and row["result"]["status"]=="complete"
        assert row["result"]["binding"]["runtime_source_sha256"]==candidate["source_sha256"]
        work=row["observe"]["task_work"]
        assert work["pair_calls"]==work["kernel_calls"]==10 and not work["cache_hits"]
        stages=row["telemetry"]["spans"]
        reducer,=[x for x in stages if x["name"]=="observation.surface_nearest"]
        capture,=[x for x in stages if x["name"]=="host.capture"]
        duration=row["body_decoded_ns"]-row["timing"]["started_ns"]
        assert 0<reducer["duration_ns"]<duration and 0<capture["duration_ns"]<duration
        bound=Fraction(reducer["duration_ns"],2*duration)
        rows.append({"group":Path(source["path"]).parent.parent.name,
                     "source":source,"native_candidates":row["result"]["coverage"]["targets_excluding_focal"],
                     "solved_pairs":work["kernel_calls"],"outside_original_retained":row["result"]["coverage"]["strictly_excluded"],
                     "full_request_ns":duration,"inclusive_reducer_ns":reducer["duration_ns"],
                     "host_capture_ns":capture["duration_ns"],"optimistic_max_fraction":float(bound),
                     "strict_20_percent_necessary_budget":bound>=Fraction(1,5)})
    result=dict(status="complete",same_family_controls=["G508","D48","G60","G4092","D192"],independent_candidate="B02_24_object_assembly",
         archive_scope="six actual 049 F cold first reads; no 001 remeasurement or future time prediction",
         rows=rows,median_optimistic_max_fraction=median(r["optimistic_max_fraction"] for r in rows),
         slots_even_ideally_reaching_twenty=sum(r["strict_20_percent_necessary_budget"] for r in rows),
         decision="do_not_select_B02_as_second_heavy_family",other_family_selected=None)
    assert result["median_optimistic_max_fraction"]<.20 and result["slots_even_ideally_reaching_twenty"]==3
    save(RAW/"ARCHIVE_SCREEN.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"}))


if __name__=="__main__":
    main()

