"""Verify completed B reopen receipts after removing only the MCP guidance decoration."""
from __future__ import annotations

from pathlib import Path

from run028 import ROOT, checked, need, now, pin, put, read

FIELDS={"guided_refine","next_actions"}


def verify(leaf):
    t0=now()
    outcome=read(leaf/"RESULT.json")
    lane=read(checked(outcome["stage"]))
    captured=read(leaf/"VERIFICATION_FIRST.json")
    proof=captured["body"]
    core={k:v for k,v in lane["save_receipt"].items() if k not in FIELDS}
    need(not captured["actual_tool_error"] and proof["status"]=="verified"
         and proof["verified"] is True and proof["saved"] is True and not proof["save_reapplied"]
         and not proof["verification_cache_hit"] and proof["save_receipt"]==core,
         "The actual first product verifier did not establish the native save and readback")
    independent=proof["verification"]
    data=independent["readback"]
    process=independent["process"]
    departure=outcome["gui_close"]
    reg=read(checked(read(ROOT/"intake"/(leaf.name+".json"))["registration"]))
    preview=lane["preview"]
    need(process["pid"]==data["pid"]!=departure["pid"] and process["exit_code"]==0
         and process["process_reaped"] and process["private_profile_removed"] and not process["forced"]
         and data["object"]==reg["object_name"] and data["layer"]==preview["layer"]
         and data["frame"]==reg["frame"] and data["units_m"]==reg["units_m"]
         and data["evaluated_point_count"]==lane["vertices"] and all(data["checks"].values())
         and data["evaluated_geometry_sha256"]==data["restored_geometry_sha256"]==preview["evaluated_geometry_sha256"]
         and data["base_geometry_sha256_from_zero_weight"]==preview["base_geometry_sha256"]
         and data["shape_key_coordinate_sha256"]==preview["shape_key_coordinate_sha256"],
         "Independent native reopened coordinates or process identity changed")
    need(pin(Path(lane["delivery"]["path"]))==lane["delivery"] and lane["delivery"]["sha256"]==core["saved_sha256"],
         "File differs from original save proof")
    put(leaf/"RECOVERED_PRODUCT_REOPEN.json",proof)
    recheck={**outcome,"status":"saved_verified","reopen":pin(leaf/"RECOVERED_PRODUCT_REOPEN.json"),
             "delivery":lane["delivery"],"original_attempt":pin(leaf/"RESULT.json"),
             "actual_ordinary_first_reopen":pin(leaf/"VERIFICATION_FIRST.json"),"offline_recheck_ns":now()-t0}
    del recheck["error"]
    put(leaf/"RECOVERED_RESULT.json",recheck)


if __name__=="__main__":
    for name in ("holdout","new_config"):
        verify(ROOT/"engineering/guided_b_002"/name)
