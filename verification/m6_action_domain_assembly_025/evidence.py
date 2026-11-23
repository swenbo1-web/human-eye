"""Package the actual checkpoints, retained failure, and delivered outcomes."""
from fractions import Fraction as F
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from driver import ASSET, ASSET_HASH, ARCHIVE, ARCHIVE_HASH, CYCLE, HERE, PRIVATE, SETUP, artifact, fresh, read, verify, verify_setup


def collect():
    setup=verify_setup()
    names=dict(plan="setup/PLAN.json",qa_source="setup/QA_SOURCE_ADDENDUM.json",capture="capture/INITIAL.json",
        archived_source="source/ARCHIVE_SEAL.json",actual_binding="source/LIVE_BINDING.json",
        swept_prequalification="source/GEOMETRY_QUALIFICATION.json",old_cold_wire_binding="source/COLD_PACKET_BINDING.json",
        oracle="oracle/TRUTH.json",oracle_process="oracle/EXECUTION.json",
        solver_attempt="solver/attempt_001/ATTEMPT_PLAN.json",solver="solver/attempt_001/EXECUTION.json",
        solver_raw="solver/attempt_001/trials/RESULT.json",solver_timing="solver/attempt_001/SUMMARY.json",
        exact_agreement="CONTINUOUS_FREEZE.json",projection="PROJECTION.json",
        control_preview="preview_control/PREVIEW.json",optimized_preview="preview_optimized/PREVIEW.json",
        positive_first_verification_error="qa_positive/LIFECYCLE.json",positive_recovery="qa_positive/RECOVERY.json",
        A="qa_A/LIFECYCLE.json",L="qa_L/LIFECYCLE.json")
    receipts={k:artifact(PRIVATE/v) for k,v in names.items()}
    truth=read(verify(receipts["oracle"]))
    agreement=read(verify(receipts["exact_agreement"]))
    solver=read(verify(receipts["solver"]))
    if truth["status"]!="pass" or agreement["status"]!="exact_equal_and_controls":
        raise ValueError("sealed continuous proof incomplete")
    routes={}
    for key in ("positive","A","L"):
        raw=read(PRIVATE/("qa_"+key)/"LIFECYCLE.json")
        approved=read(verify(receipts["positive_recovery"])) if key=="positive" else raw
        proof=read(verify(approved["independent_proof"]))
        if (approved["status"]!="verified" or not proof["qualified"] or raw["formal_action_sent"]
                or raw["write_process"]["pid"]==raw["reopen_process"]["pid"]):
            raise ValueError("saved and independently reopened route did not qualify")
        asset=verify(raw["output"])
        reopened=read(verify(raw["reopened"]))
        if reopened["source"]["asset_sha256"]!=raw["output"]["sha256"] or reopened["source"]["pid"]!=raw["reopen_process"]["pid"]:
            raise ValueError("owned output bytes do not bind the reread")
        verify(raw["source_after"])
        margin=proof["exact_readback"]["robust_path_margin"]["tightest_axis"]
        if F(margin["minimum_axis_gap"])<F(9,10000):
            raise ValueError("full readback motion was not certified at the frozen floor")
        routes[key]=dict(status="verified",asset=artifact(asset),reopened=raw["reopened"],
            proof=approved["independent_proof"],readback_translation=proof["exact_readback"]["actual_translation"],
            robust_clearance_m=margin["minimum_axis_gap"],margin_witness=margin["name"],
            writer_pid=raw["write_process"]["pid"],reopen_pid=raw["reopen_process"]["pid"],
            offset_squared_m2=proof["exact_readback"]["matrix_offset_squared"],wall_s=raw["wall_s"])
    if routes["A"]["readback_translation"]!=routes["L"]["readback_translation"]:
        raise ValueError("the two delivered paths do not bind the same projection")
    if artifact(ASSET)["sha256"]!=ASSET_HASH or artifact(ARCHIVE)["sha256"]!=ARCHIVE_HASH:
        raise ValueError("original source changed")
    record=dict(cycle_id=CYCLE,status="geometry_qualified_on_one_assembly",
        compiled_reference="A",incremental_L_expansion_qualified=False,L_faster_pairs=solver["L_faster_pairs_of_six"],
        actions=dict(formal_transforms_sent=0,qa_saved_routes=3,formal_write_endpoint_calls=0,
            Blender_owned_processes=9,training=0,model_consumer_sessions=0,paid_calls=0,deployed=0),
        frozen_task=setup["task"],point=agreement["point"],objective_sq=agreement["objective_sq"],routes=routes,
        excluded_names=[x["name"] for x in truth["exclusions"]["excluded"]],
        receipts=receipts,source=[artifact(path) for path in sorted(HERE.glob("*.py"))])
    print(fresh(HERE/"EVIDENCE.json",record)["sha256"])


if __name__=="__main__":
    collect()
