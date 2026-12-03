"""Run one ordinary source-region read on the fixed, unopened-for-write Yanyite copy."""
from __future__ import annotations

from pathlib import Path
from time import perf_counter_ns
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_transition_guide_046"))
import run046 as old

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060")
PUBLIC = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite/public")
SOURCE = ROOT.with_name("M6-PLUGIN-REFINE-PREFERENCE-DRAFT-CHOICE-059") / "candidate_B/src"
COMMIT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
SOURCE_SHA = "29757569e15d910fae4ce1b6af8ac92e124349b620c4a0bdcfd8008a9dd6fdac"
CONTRACT = "aef670ccdf3279d4768683b866a38e7fad61f6c8:docs/M6_PLUGIN_REFINE_YANYITE_PATCH_060_TASK.md"
BLOB = "a62ade2dac140bd069f414d92fe519febab362dc"
SESSION = "local-refine-060"
need, read, put, pin, checked = old.need, old.read, old.put, old.pin, old.checked


def headers():
    a = read(PUBLIC/"PUBLIC.json")
    selected, = [case for case in a["slots"] if case["id"] == "p043ea1f0bbf2"]
    current, reference = (selected[name] for name in ("current","reference"))
    need(current["sha256"] == "afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"
         and reference["sha256"] == "3345bce2f270058293df9259b5743f4f25a702814b864185f631859a6315dd98"
         and all(checked(item).is_relative_to(PUBLIC.resolve()) for item in (current,reference)),
         "The exact approved public current and reference changed")
    return selected


def selected_source():
    old.ROOT, old.CONTRACT, old.CONTRACT_BLOB, old.SESSION = ROOT, CONTRACT, BLOB, SESSION
    source = old.select(SOURCE)
    need(source["commit"] == COMMIT and source["identity"]["source_sha256"] == SOURCE_SHA,
         "Ordinary process did not load the identical 059 production source")
    return source


def main():
    stage = ROOT/"intake/ordinary_anchor_001"
    result = {"status":"failed", "models":0, "scene_writes":0, "authorization":None}
    owner = None
    began = perf_counter_ns()
    try:
        selected = headers()
        source = selected_source()
        name = selected["subject_name"]
        anchor = read(PUBLIC/"SKIN_ANCHOR_001.json")["principal_anchor"]
        tri = anchor["reference"]["source_triangle"]
        row = {"id":"yanyite_060_source_read", "asset":selected["current"], "session":SESSION}
        gui = old.BASE.load_owner()
        gui.ASSET_SHAS = {row["asset"]["sha256"]: row["id"]}
        support = gui.prepare()
        owner = old.prior.boot(stage,row,source,support,gui)
        old.REPAIR.prepare_owner(owner,stage,name)
        config = old.REPAIR.configure(stage, owner, {"object_name": name}, {}, source["identity"], support, editable=False)
        request = {"session_id": SESSION, "response_detail":"full", "include_image": False, "query": {
                    "mode":"source_region", "region":{"object":{"name":name},"source_triangle_indices":[tri]},
                    "reference":{"name":name},"requested_facts":["surface_proximity"]}}
        with old.REPAIR.r1.client(stage/"ordinary",config,source["identity"]) as client:
            tools = client.rpc("tools/list",{})
            put(stage/"TOOLS.json",tools)
            result["tool_names"] = [tool["name"] for tool in tools["tools"]]
            observed, message = old.native.tool(client,stage,"PUBLIC_ANCHOR", "human_eye_scene_observe",request)
        ref = observed["region_ref"]
        need(not message["isError"] and ref["source_triangle_indices"] == [tri] and ref["capture_generation"],
             "Normal read did not bind the requested current native triangle")
        native_file = old.native.capture_native(owner,stage,"after_anchor",{"object_name":name})
        opened = ROOT/"intake/public_open_001/current"
        with np.load(native_file,allow_pickle=False) as gui_arrays, np.load(opened/"NATIVE.npz",allow_pickle=False) as cold:
            need(all(np.array_equal(gui_arrays[key],cold[key]) for key in ("world","local","triangles","matrix")),
                 "Actual ordinary source did not match independent native source read")
        result.update(status="pass",ordinary_anchor=pin(stage/"PUBLIC_ANCHOR.json"),region_reference=ref,
                      exact_actual_gui_array=pin(native_file),exact_cold_read=pin(opened/"NATIVE.json"),
                      real_readonly_config=pin(config),source=source)
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        stage.mkdir(parents=True,exist_ok=True)
        if owner is not None:
            closed = old.REPAIR.r1.closed_owner(owner)
            put(stage/"OWNER_EXIT.json",closed)
            result["owner_exit"] = pin(stage/"OWNER_EXIT.json")
            if closed["status"]!="pass":
                result["status"]="failed"
        result.update(wall_ns=perf_counter_ns()-began,cost=old.wire_cost(stage))
        put(stage/"RESULT.json",result)
    return result["status"]=="pass"


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

