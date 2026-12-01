"""Audit recovered 024 Wind crop bytes, unchanged shape state and real external edit guard."""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

import run024 as run


ROOT = run.ROOT


def sample(path):
    with path.open("rb") as wire:
        for row in map(json.loads,wire):
            got=row.get("result")
            if not got or not got.get("content"):
                continue
            body=run.body(got)
            if body.get("status")=="impact_view" and len(body["images"])==2:
                return body,got["content"]
    raise ValueError("Recovered wire lacks the actual crop pair")


def audit():
    old=ROOT/"wind_guard_diag_001"
    new=ROOT/"wind_guard_diag_002"
    tool, wire=sample(new/"replay_ordinary/RX.jsonl")
    seen={}
    for p in (new/"delivery/.local_refine_views").glob("**/portrait_full.png"):
        seen[run.pin(p)["sha256"]]=p
    frames=[]
    for metadata in tool["images"]:
        src=metadata["native_full_render"]
        crop=metadata["camera"]["crop"]
        original=seen[src["sha256"]]
        block=wire[metadata["content_index"]]
        raw=b64decode(block["data"],validate=True)
        run.need(block["type"]=="image" and block["mimeType"]=="image/png" and
                 sha256(raw).hexdigest()==metadata["sha256"],"Recovered crop typed PNG or hash invalid")
        with Image.open(original) as p, Image.open(BytesIO(raw)) as got:
            expected=p.crop(crop)
            run.need(expected.size==got.size and expected.mode==got.mode and expected.tobytes()==got.tobytes(),
                     "Actual recovered crop does not match original pixels")
        frames.append({"role":metadata["role"],"source_full":run.pin(original),
                       "crop":crop,"effective_geometry":metadata["evaluated_geometry_sha256"],
                       "wire_sha256":metadata["sha256"],"byte_count":len(raw),"exact_rgb":True})
    first_before,first_after=[run.read(old/f"05_{label}.json") for label in ("BEFORE","AFTER")]
    fixed_before,fixed_after=[run.read(new/f"05_{label}.json") for label in ("BEFORE","AFTER")]
    invariants=("frame_same","manifest_same","key_list_same","active_index_same","native_geometry_same")
    run.need(all(state[k] for state in (first_before,first_after,fixed_before,fixed_after) for k in invariants),
         "Geometric invariants in a specific diagnostic step are dirty")
    run.need(not first_before["dirty"] and first_after["dirty"] and not fixed_before["dirty"] and not fixed_after["dirty"]
             and first_before["native_geometry"]==fixed_after["native_geometry"],
             "Failed to reproduce the original graph-only state invalidation")
    assert all(run.read(new/f"{i:02}_CALL.json")["mcp_error"] is False for i in range(3,9))
    deliberate=ROOT/"wind_guard_external_002/RESULT.json"
    saved=ROOT/"wind_guard_reopen_001/RESULT.json"
    run.need(run.read(deliberate)["status"]=="pass" and run.read(saved)["status"]=="verified",
             "External fail-closed or not reopened")
    out=ROOT/"WIND_GUARD_RECOVERY_AUDIT.json"
    run.put(out,{"status":"pass","result_scope":"Engineering recovery only. Never resubmits the consumed Wind model turn.",
         "original_bound_sources":run.pin(old/"PINNED_ORIGINAL_SEQUENCE.json"),
         "first_impact":run.pin(old/"05_CALL.json"),"actual_scope_dirtied":True,
         "initial_graph_events":run.pin(old/"DEPGRAPH.jsonl"),"initial_before":first_before,"initial_after":first_after,
         "recovery_before":fixed_before,"recovery_after":fixed_after,"positive_operations":[
             run.pin(new/f"{i:02}_CALL.json") for i in range(3,9)],
         "exact_actual_impact_frames":frames,"product_source":run.pin(new/"PRODUCT_BINDING.json"),
         "focus_png_checks":run.pin(ROOT/"wind_png_fidelity_001/RESULT.json"),
         "actual_external_change_blocked":run.pin(deliberate),"independent_reopen":run.pin(saved)})
    print(run.pin(out))


if __name__=="__main__":
    audit()
