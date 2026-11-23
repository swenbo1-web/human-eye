"""Package frozen inputs, quality, complete cost, and the separate historical read."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from runner import CYCLE,HERE,PRIVATE,artifact,fresh,read,verify


def main():
    artifacts=dict(plan=PRIVATE/"PLAN.json",execution_freeze=PRIVATE/"EXECUTION_FREEZE.json",
        inputs=PRIVATE/"inputs/INPUTS.json",backend_equivalence=PRIVATE/"inputs/INPUT_BACKENDS_CHECK.json",
        independent=PRIVATE/"oracle/RESULT.json",oracle_refinement=PRIVATE/"oracle/REFINEMENT.json",
        small_and_application_controls=PRIVATE/"controls/CONTROLS.json",
        correctness=PRIVATE/"correctness/RUN.json",quality=PRIVATE/"QUALITY_GATE.json",
        certificates=PRIVATE/"correctness/01_P/COVERAGE_CERTIFICATES.json",
        disjoint_source_partition=PRIVATE/"correctness/01_P/PARTITION.json",
        exact_integer_frame=PRIVATE/"correctness/01_P/INTEGER_GEOMETRY.json",
        timing=PRIVATE/"timing/RUN.json",paired_costs=HERE/"RESULTS.json")
    links={name:artifact(path) for name,path in artifacts.items()}
    exec_plan=read(verify(links["execution_freeze"]))
    for ref in (*exec_plan["code"],exec_plan["inputs"],exec_plan["plan"]):
        verify(ref)
    source=read(verify(read(artifacts["inputs"])["files"]["source_json"]))
    totals=read(artifacts["paired_costs"])
    quality=read(artifacts["quality"])
    if not quality["quality_gate_passed"] or totals["counts"]["total_queries"]!=1152:
        raise ValueError("complete scored comparison was not recovered")
    historical=dict(scope="original P1 Blender terminal read measured inside historical worker; not a 026 run or MCP roundtrip",
        source=read(artifacts["inputs"])["files"]["source_json"],frame=source["source"]["frame"],
        started_ns=source["started_ns"],display_closed_ns=source["display_read_closed_ns"],
        geometry_closed_ns=source["geometry_read_closed_ns"],
        geometry_closed_from_start_ns=source["geometry_read_closed_ns"]-source["started_ns"])
    output=dict(cycle_id=CYCLE,classification_gate_passed=True,performance_gate_passed=totals["performance_gate_passed"],
        outcome="retain_exact_A_keep_bounded_proxy_as_research",
        full_input_admitted_by_product=False,product_admission_face_limit=4096,
        skipped=["new Blender runs","new live MCP timing","installation or product path change",
            "alternate block sizes or alternative meshes","solid containment or editing authority"],
        activity=dict(new_Blender=0,model_sessions=0,training=0,paid=0,deployment=0),
        timing_validated_counts=totals["counts"],independent_anchor_status=quality["independent_six_status"],
        historical_blender_capture=historical,receipts=links,sources=[artifact(p) for p in sorted(HERE.glob("*.py"))])
    print(fresh(HERE/"EVIDENCE.json",output)["sha256"])


if __name__=="__main__":
    main()
