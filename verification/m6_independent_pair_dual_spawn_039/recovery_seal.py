"""Seal only the later recovery records, keeping all original 87 receipts."""
import json
from pathlib import Path

from common import HERE, RAW, pin, read, save
from recovery_run import RECOVERY, check_prior

def write_index(path,value):
    with (HERE/path).open("xb") as file:
        file.write((json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode())

def main():
    check_prior()
    refs={
        "old_87_receipts":pin(RAW/"sealed/RAW_EVIDENCE.json"),
        "operator_request":pin(RECOVERY/"source/USER_RESUME.json"),
        "scope_source_and_schedule":pin(RECOVERY/"source/EXECUTION_CONTEXT.json"),
        "reviewed_collector":pin(RECOVERY/"trace/control/SERVICE_CONFIG.json"),
        "trace_reader_preflight":pin(RECOVERY/"trace/preflight_001/RESULT.json"),
        "one_uac_request_started":pin(RECOVERY/"trace/RUNAS_LAUNCH_T0.json"),
        "uac_final_outcome":pin(RECOVERY/"trace/RUNAS_LAUNCH_RESULT.json"),
        "ownership_after_cancel":pin(RECOVERY/"trace/POST_CANCEL.txt"),
        "arm_and_fault_controls":pin(RECOVERY/"controls/recovery_01/RESULT.json"),
        "qpc_marker_bindings_from_qa":pin(RECOVERY/"verify/runner_binding/RESULT.json"),
        "synthetic_trace_gate":pin(RECOVERY/"verify/synthetic_01/RESULTS.json"),
        "synthetic_schedule_gate":pin(RECOVERY/"schedule_tests/attempt_003/RESULT.json")
    }
    assert read(refs["uac_final_outcome"]["path"])["status"]=="standard_runas_failed"
    assert not (RECOVERY/"trace/control/SERVICE_READY.json").exists()
    assert not (RECOVERY/"trace/slots").exists() and not (RECOVERY/"preflight/PREFLIGHT.json").exists()
    assert not (RECOVERY/"slots").exists()
    verdict={"cycle_id":"M6-039-INDEPENDENT-PAIR-DUAL-SPAWN","state":"blocked_windows_uac_cancelled",
      "original_commit":"1799ca02ffe553604db65f8ddc19ae59d5d4a5e4","old_raw_verified":87,
      "standard_uac_attempts":1,"elevated_collector_started":False,
      "tested":{"fixed_two_call_arm_regression":3,"real_fault_controls":7,"synthetic_trace_fusion":29,"synthetic_schedule":30},
      "real_trace_qualification":"not_run_no_elevation","scientific":{"screening":0,"formal":0,"short_assembly":0,
           "new_Etl":0,"net_speedup":None,"different_core_overlap_ns":None},
      "publication":"no_update_in_this_recovery","refs":refs}
    write_index("RECOVERY_RESULTS.json",verdict)
    files=[]
    for path in sorted(RECOVERY.rglob("*")):
        if path.is_file() and not path.is_relative_to(RECOVERY/"sealed"):
            ref=pin(path)
            assert Path(ref["path"]).is_relative_to(RECOVERY.resolve())
            files.append({"path":path.relative_to(RECOVERY).as_posix(),"bytes":ref["bytes"],"sha256":ref["sha256"]})
    body={"cycle_id":verdict["cycle_id"],"root":str(RECOVERY),"files":files,
          "count":len(files),"bytes":sum(r["bytes"] for r in files),"original_not_overwritten":refs["old_87_receipts"]}
    index=save(RECOVERY/"sealed/RAW_RECOVERY_EVIDENCE.json",body)
    for row in files:
        actual=pin(RECOVERY/row["path"])
        assert actual["sha256"]==row["sha256"] and actual["bytes"]==row["bytes"]
    write_index("RECOVERY_EVIDENCE.json",{"recovery_raw":index,"count":body["count"],"bytes":body["bytes"],
                "old_raw":refs["old_87_receipts"],"report":pin(HERE/"RECOVERY_REPORT.md"),
                "results":pin(HERE/"RECOVERY_RESULTS.json")})
    print(body["count"],index["sha256"])


if __name__=="__main__":
    main()
